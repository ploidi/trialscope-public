import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import asdict, replace

from trialscope.core import Dataset, analyze, initialize, publish
from trialscope.demo import demo_studies, earlier_demo_studies
from trialscope.history import compare_snapshots, list_snapshots


class HistoryTests(unittest.TestCase):
    def setUp(self):
        connection = closing(sqlite3.connect(":memory:"))
        self.db = self.enterContext(connection)
        self.demo = Dataset("Synthetic demo", "demo-v1")

    def test_compares_status_only_for_shared_studies(self):
        publish(self.db, self.demo, earlier_demo_studies())
        publish(self.db, self.demo, demo_studies())
        newer, older = list_snapshots(self.db)
        result = compare_snapshots(self.db, older["id"], newer["id"])
        self.assertEqual(result["counts"], {"Status changed": 2, "Unchanged": 9, "Baseline only": 1, "Later only": 1})
        self.assertEqual(result["transitions"], {("NOT_YET_RECRUITING", "RECRUITING"): 1, ("RECRUITING", "COMPLETED"): 1})
        self.assertEqual([row["nct_id"] for row in result["studies"]], ["DEMO-001", "DEMO-002", "DEMO-012", "DEMO-013"])
        self.assertIsNone(result["studies"][-1]["after"])
        self.assertEqual(analyze(self.db)["total"], 12)

    def test_identical_refresh_is_idempotent_but_new_registry_version_is_captured(self):
        record = demo_studies()[0]
        record["protocolSection"]["identificationModule"]["nctId"] = "NCT00000001"
        dataset = Dataset("ClinicalTrials.gov", "Asthma", "2.0.5", "2026-01-15T10:00:00", 200)
        first = publish(self.db, dataset, [record])
        self.assertEqual(publish(self.db, dataset, [record, record]), first)
        self.assertEqual(len(list_snapshots(self.db)), 1)
        fresh = replace(dataset, source_timestamp="2026-01-16T10:00:00")
        publish(self.db, fresh, [record])
        newer, older = list_snapshots(self.db)
        self.assertEqual(compare_snapshots(self.db, older["id"], newer["id"])["counts"], {"Unchanged": 1})
        with self.assertRaisesRegex(ValueError, "older than"):
            publish(self.db, dataset, [record])
        self.assertEqual(len(list_snapshots(self.db)), 2)

    def test_latest_report_and_archive_roll_back_together(self):
        previous = publish(self.db, self.demo, earlier_demo_studies())
        self.db.executescript("""
            CREATE TRIGGER reject_insert BEFORE INSERT ON study
            BEGIN
                SELECT RAISE(ABORT, 'Injected publication failure');
            END;
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Injected"):
            publish(self.db, self.demo, demo_studies())
        self.assertEqual(len(list_snapshots(self.db)), 1)
        self.assertEqual(analyze(self.db)["dataset"], previous)

    def test_legacy_current_cohort_is_captured_on_first_refresh(self):
        initialize(self.db)
        self.db.executescript("DROP TABLE snapshot_study; DROP TABLE snapshot;")
        metadata = {**asdict(self.demo), "retrieved_at_utc": "2026-01-15T10:00:01+00:00"}
        self.db.execute("INSERT INTO dataset VALUES (1, ?)", (json.dumps(metadata),))
        self.db.execute("INSERT INTO study VALUES ('DEMO-001', 'Fictional study 01', 'NOT_YET_RECRUITING', NULL, NULL)")
        self.db.commit()
        self.assertEqual(list_snapshots(self.db), [])
        publish(self.db, self.demo, demo_studies())
        newer, older = list_snapshots(self.db)
        self.assertEqual(older["retrieved_at_utc"], metadata["retrieved_at_utc"])
        self.assertEqual(compare_snapshots(self.db, older["id"], newer["id"])["counts"]["Status changed"], 1)

    def test_different_record_limits_and_reversed_pairs_are_rejected(self):
        first = Dataset("ClinicalTrials.gov", "Asthma", "2.0.5", "2026-01-15T10:00:00", 100)
        publish(self.db, first, [])
        publish(self.db, replace(first, record_limit=200), [])
        newer, older = list_snapshots(self.db)
        with self.assertRaisesRegex(ValueError, "same source"):
            compare_snapshots(self.db, older["id"], newer["id"])
        with self.assertRaisesRegex(ValueError, "chronological"):
            compare_snapshots(self.db, newer["id"], older["id"])
