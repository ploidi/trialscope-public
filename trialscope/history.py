"""Immutable cohort captures and comparisons by study identity."""

import json
from collections import Counter
from hashlib import sha256

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
    id INTEGER PRIMARY KEY,
    metadata TEXT NOT NULL,
    fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshot_study (
    snapshot_id INTEGER NOT NULL REFERENCES snapshot(id),
    nct_id TEXT NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, nct_id)
);
"""


def scope(details):
    return details["source"], details["query"], details["record_limit"]


def list_snapshots(db):
    exists = db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'snapshot'"
    ).fetchone()
    if not exists:
        return []
    return [
        {"id": snapshot_id, **json.loads(details), "total": total}
        for snapshot_id, details, total in db.execute("""
            SELECT s.id, s.metadata,
                   (SELECT COUNT(*) FROM snapshot_study AS ss WHERE ss.snapshot_id = s.id)
            FROM snapshot AS s ORDER BY s.id DESC
        """)
    ]


def archive(db, details, records):
    """Store a capture, returning False for an exact repeat of the current one."""
    serialized = sorted(
        (record["nct_id"], json.dumps(record, sort_keys=True, ensure_ascii=False))
        for record in records
    )
    source_metadata = {key: val for key, val in details.items() if key != "retrieved_at_utc"}
    fingerprint = sha256(
        json.dumps([source_metadata, serialized], sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    previous = db.execute("SELECT fingerprint FROM snapshot ORDER BY id DESC LIMIT 1").fetchone()
    if previous and previous[0] == fingerprint:
        return False
    snapshot_id = db.execute(
        "INSERT INTO snapshot(metadata, fingerprint) VALUES (?, ?)",
        (json.dumps(details, ensure_ascii=False), fingerprint),
    ).lastrowid
    db.executemany(
        "INSERT INTO snapshot_study VALUES (?, ?, ?)",
        ((snapshot_id, nct_id, record) for nct_id, record in serialized),
    )
    return True


def compare_snapshots(db, baseline_id, later_id):
    snapshots = {
        snapshot_id: json.loads(details)
        for snapshot_id, details in db.execute(
            "SELECT id, metadata FROM snapshot WHERE id IN (?, ?)", (baseline_id, later_id)
        )
    }
    if baseline_id >= later_id or len(snapshots) != 2:
        raise ValueError("Select two existing snapshots in chronological order")
    if scope(snapshots[baseline_id]) != scope(snapshots[later_id]):
        raise ValueError("Compare snapshots with the same source, condition query and record limit")

    rows = db.execute("""
        WITH earlier AS (
            SELECT nct_id, record FROM snapshot_study WHERE snapshot_id = ?
        ), later AS (
            SELECT nct_id, record FROM snapshot_study WHERE snapshot_id = ?
        )
        SELECT COALESCE(earlier.nct_id, later.nct_id),
               COALESCE(later.record ->> '$.title', earlier.record ->> '$.title'),
               earlier.record ->> '$.status', later.record ->> '$.status'
        FROM earlier FULL OUTER JOIN later USING (nct_id)
        ORDER BY 1
    """, (baseline_id, later_id))

    counts = Counter()
    transitions = Counter()
    differences = []
    for nct_id, title, old_status, new_status in rows:
        if old_status is None:
            category = "Later only"
        elif new_status is None:
            category = "Baseline only"
        elif old_status != new_status:
            category = "Status changed"
            transitions[(old_status, new_status)] += 1
        else:
            counts["Unchanged"] += 1
            continue
        counts[category] += 1
        differences.append({
            "nct_id": nct_id, "title": title, "before": old_status, "after": new_status, "category": category,
        })
    return {"counts": counts, "transitions": transitions, "studies": differences}
