"""CSV serialization shared by the CLI and dashboard."""

import csv
import json

MODIFICATIONS = (
    "Selected registry fields; trimmed whitespace; deduplicated studies and study labels; "
    "omitted blank labels; represented multiple labels in JSON arrays."
)


def write_csv(report, output):
    columns = (
        "nct_id", "title", "status", "sponsor", "updated", "source_url",
        "country", "condition", "phase", "source", "source_timestamp",
        "api_version", "retrieved_at_utc", "query", "truncated", "modifications",
    )
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for study in report["studies"]:
        row = {
            **report["dataset"],
            **{key: json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value
               for key, value in study.items()},
            "modifications": MODIFICATIONS,
        }
        writer.writerow({
            key: "'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r"))
            else value
            for key in columns
            for value in (row.get(key),)
        })
