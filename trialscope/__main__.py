"""Command line entry point for demo data, live refresh and filtered reports."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import fields
from pathlib import Path

from .core import Dataset, Filter, analyze, initialize, metadata, publish
from .demo import demo_studies
from .export import write_csv
from .history import list_snapshots
from .registry import RegistryError, fetch_cohort


def execute(args, db):
    if args.command == "demo":
        result = publish(db, Dataset("Synthetic demo", "demo-v1"), demo_studies())
    elif args.command == "history":
        result = list_snapshots(db)
    elif args.command == "refresh":
        try:
            dataset, records = fetch_cohort(args.condition, args.limit)
            result = publish(db, dataset, records)
        except (RegistryError, ValueError) as error:
            initialize(db)
            previous = metadata(db)
            saved_at = previous["retrieved_at_utc"] if previous else "No saved dataset"
            source_at = previous["source_timestamp"] if previous else None
            print(f"{error}\nLast saved retrieval: {saved_at}\nSaved registry timestamp: {source_at or 'Unavailable'}",
                  file=sys.stderr)
            return 1
    else:
        filters = Filter(**{field.name: tuple(getattr(args, field.name)) for field in fields(Filter)})
        result = analyze(db, filters)
        if args.csv:
            write_csv(result, sys.stdout)
            return 0
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser(prog="python -m trialscope")
    parser.add_argument("--db", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="Publish the fictional study cohort")
    commands.add_parser("history", help="List captured cohorts and source timestamps")
    refresh = commands.add_parser("refresh", help="Fetch and publish a bounded registry cohort")
    refresh.add_argument("--condition", required=True)
    refresh.add_argument("--limit", type=int, default=200)
    report = commands.add_parser("report", help="Print a filtered report")
    for field in fields(Filter):
        report.add_argument(f"--{field.name}", action="append", default=[],
                            help="Repeat to select multiple values. Pass an empty string for missing values.")
    report.add_argument("--csv", action="store_true", help="Export matching study rows")
    args = parser.parse_args()

    try:
        with closing(sqlite3.connect(args.db)) as db:
            return execute(args, db)
    except (OSError, sqlite3.Error, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
