"""Normalize registry records and query one atomically published cohort."""

import json
import re
import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime

from . import history

DIMENSIONS = ("country", "condition", "phase")
SCHEMA = """
CREATE TABLE IF NOT EXISTS dataset (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    metadata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS study (
    nct_id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    sponsor TEXT,
    updated TEXT
);
CREATE TABLE IF NOT EXISTS study_label (
    nct_id TEXT NOT NULL REFERENCES study(nct_id) ON DELETE CASCADE,
    dimension TEXT NOT NULL CHECK (dimension IN ('country', 'condition', 'phase')),
    label TEXT NOT NULL CHECK (label <> ''),
    PRIMARY KEY (nct_id, dimension, label)
);
CREATE INDEX IF NOT EXISTS study_label_lookup ON study_label(dimension, label, nct_id);
"""


@dataclass(frozen=True)
class Dataset:
    source: str
    query: str
    api_version: str | None = None
    source_timestamp: str | None = None
    record_limit: int | None = None
    truncated: bool = False


@dataclass(frozen=True)
class Filter:
    country: tuple[str, ...] = ()
    condition: tuple[str, ...] = ()
    phase: tuple[str, ...] = ()
    sponsor: tuple[str, ...] = ()
    status: tuple[str, ...] = ()


@dataclass(frozen=True)
class Study:
    nct_id: str
    title: str
    status: str
    sponsor: str | None
    updated: str | None
    country: tuple[str, ...]
    condition: tuple[str, ...]
    phase: tuple[str, ...]


def object_at(record, *keys):
    for key in keys:
        record = record.get(key, {})
        if not isinstance(record, dict):
            raise ValueError(f"{key} must be an object")
    return record


def text_value(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Expected a text value")
    return value.strip() or None


def array_at(record, key):
    values = record.get(key, [])
    if not isinstance(values, list):
        raise ValueError(f"{key} must be an array")
    return values


def labels(values):
    return tuple(sorted({label for value in values if (label := text_value(value)) is not None}))


def normalize(record, *, synthetic=False):
    if not isinstance(record, dict):
        raise ValueError("Expected a study object")
    protocol = object_at(record, "protocolSection")
    identity = object_at(protocol, "identificationModule")
    status = object_at(protocol, "statusModule")
    nct_id = text_value(identity.get("nctId"))
    title = text_value(identity.get("briefTitle"))
    overall_status = text_value(status.get("overallStatus"))
    pattern = r"DEMO-[0-9]{3}" if synthetic else r"NCT[0-9]{8}"
    if not nct_id or not re.fullmatch(pattern, nct_id) or not title or not overall_status:
        raise ValueError("Study requires a valid identifier, title and overall status")
    updated = text_value(object_at(status, "lastUpdatePostDateStruct").get("date"))
    if updated and date.fromisoformat(updated).isoformat() != updated:
        raise ValueError("Last update posted must use YYYY-MM-DD")
    sponsor = object_at(protocol, "sponsorCollaboratorsModule", "leadSponsor")
    locations = array_at(object_at(protocol, "contactsLocationsModule"), "locations")
    if any(not isinstance(location, dict) for location in locations):
        raise ValueError("Each location must be an object")
    return Study(
        nct_id, title, overall_status, text_value(sponsor.get("name")), updated,
        labels(location.get("country") for location in locations),
        labels(array_at(object_at(protocol, "conditionsModule"), "conditions")),
        labels(array_at(object_at(protocol, "designModule"), "phases")),
    )


def initialize(db):
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA + history.SCHEMA)


def metadata(db):
    row = db.execute("SELECT metadata FROM dataset WHERE id = 1").fetchone()
    return json.loads(row[0]) if row else None


def publish(db, dataset, records):
    studies = {}
    revisions = {}
    for record in records:
        study = normalize(record, synthetic=dataset.source == "Synthetic demo")
        revision = (study.nct_id, study.updated)
        if revision in revisions and study != revisions[revision]:
            raise ValueError(f"Conflicting records for {study.nct_id} with the same posted date")
        revisions[revision] = study
        current = studies.get(study.nct_id)
        if current is None or (study.updated or "") > (current.updated or ""):
            studies[study.nct_id] = study

    initialize(db)
    db.execute("BEGIN IMMEDIATE")
    with db:
        previous = metadata(db)
        if previous and previous["source"] != dataset.source:
            raise ValueError("Use separate database files for synthetic and registry datasets")
        if previous and previous["source_timestamp"] and dataset.source_timestamp:
            if datetime.fromisoformat(dataset.source_timestamp) < datetime.fromisoformat(previous["source_timestamp"]):
                raise ValueError("The incoming registry snapshot is older than the saved snapshot")
        if previous and not db.execute("SELECT 1 FROM snapshot LIMIT 1").fetchone():
            legacy = analyze_snapshot(db)["studies"]
            history.archive(db, previous, (
                {key: value for key, value in record.items() if key != "source_url"} for record in legacy
            ))
        details = {**asdict(dataset), "retrieved_at_utc": datetime.now(UTC).isoformat()}
        if not history.archive(db, details, (asdict(study) for study in studies.values())):
            return previous
        db.execute("DELETE FROM study")
        for study in studies.values():
            db.execute(
                "INSERT INTO study VALUES (?, ?, ?, ?, ?)",
                (study.nct_id, study.title, study.status, study.sponsor, study.updated),
            )
            db.executemany(
                "INSERT INTO study_label VALUES (?, ?, ?)",
                [
                    (study.nct_id, dimension, label)
                    for dimension in DIMENSIONS
                    for label in getattr(study, dimension)
                ],
            )
        db.execute(
            "INSERT INTO dataset VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET metadata = excluded.metadata",
            (json.dumps(details),),
        )
    return details


def select_studies(db, filters):
    predicates = []
    parameters = []
    for dimension in (*DIMENSIONS, "sponsor", "status"):
        values = getattr(filters, dimension)
        if not values:
            continue
        populated = tuple(value for value in values if value)
        choices = ", ".join("?" for _ in populated)
        alternatives = []
        if dimension in DIMENSIONS:
            relation = "SELECT 1 FROM study_label WHERE nct_id = s.nct_id AND dimension = ?"
            if populated:
                alternatives.append(f"EXISTS ({relation} AND label IN ({choices}))")
                parameters.extend((dimension, *populated))
            if "" in values:
                alternatives.append(f"NOT EXISTS ({relation})")
                parameters.append(dimension)
        else:
            if populated:
                alternatives.append(f"s.{dimension} IN ({choices})")
                parameters.extend(populated)
            if "" in values:
                alternatives.append(f"s.{dimension} IS NULL")
        predicates.append("(" + " OR ".join(alternatives) + ")")

    projections = [
        "(SELECT json_group_array(label ORDER BY label) FROM study_label "
        f"WHERE nct_id = s.nct_id AND dimension = '{dimension}')"
        for dimension in DIMENSIONS
    ]
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    return db.execute(
        "SELECT s.*, " + ", ".join(projections) + " FROM study s" + where + " ORDER BY s.nct_id",
        parameters,
    )


def analyze(db: sqlite3.Connection, filters=Filter()):
    initialize(db)
    db.execute("BEGIN")
    with db:
        return analyze_snapshot(db, filters)


def analyze_snapshot(db: sqlite3.Connection, filters=Filter()):
    """Report from an initialized database inside the caller's read transaction."""
    snapshot = metadata(db)
    rows = select_studies(db, filters)
    studies = []
    breakdowns = {key: Counter() for key in (*DIMENSIONS, "sponsor", "status")}
    for nct_id, title, status, sponsor, updated, *groups in rows:
        record = {"nct_id": nct_id, "title": title, "status": status, "sponsor": sponsor, "updated": updated}
        for dimension, group in zip(DIMENSIONS, groups, strict=True):
            record[dimension] = json.loads(group)
            selected = getattr(filters, dimension)
            values = record[dimension] or [""]
            breakdowns[dimension].update(value for value in values if not selected or value in selected)
        breakdowns["sponsor"][sponsor or ""] += 1
        breakdowns["status"][status] += 1
        record["source_url"] = f"https://clinicaltrials.gov/study/{nct_id}" if nct_id.startswith("NCT") else None
        studies.append(record)
    return {"dataset": snapshot, "total": len(studies), "breakdowns": breakdowns, "studies": studies}
