import sqlite3
import unittest

from trialscope.core import Dataset, Filter, analyze, publish
from trialscope.demo import demo_studies


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.studies = demo_studies()
        self.metadata = Dataset(source="Synthetic demo", query="demo-v1")

    def test_multiple_locations_do_not_inflate_country_counts(self):
        publish(self.db, self.metadata, [self.studies[0]])
        report = analyze(self.db, Filter(country=("Türkiye", "Germany")))
        self.assertEqual(report["total"], 1)
        self.assertEqual(report["breakdowns"]["country"], {"Germany": 1, "Türkiye": 1})
        self.assertEqual(report["breakdowns"]["phase"], {"PHASE1": 1, "PHASE2": 1})

    def test_reimport_preserves_unique_studies(self):
        for _ in range(2):
            publish(self.db, self.metadata, [*self.studies, self.studies[0]])
        self.assertEqual(analyze(self.db)["total"], 12)

    def test_missing_phase_is_distinct_from_not_applicable(self):
        publish(self.db, self.metadata, self.studies)
        self.assertEqual(analyze(self.db, Filter(phase=("",)))["total"], 1)
        self.assertEqual(analyze(self.db, Filter(phase=("NA",)))["total"], 1)

    def test_dimensions_combine_and_share_same_denominator(self):
        publish(self.db, self.metadata, self.studies)
        report = analyze(self.db, Filter(
            country=("Türkiye", "Germany"), phase=("PHASE2",),
            condition=("Type 2 diabetes",), sponsor=("Example University",),
            status=("RECRUITING",),
        ))
        self.assertEqual(report["total"], 1)
        self.assertEqual(report["studies"][0]["nct_id"], "DEMO-001")
        self.assertEqual(report["breakdowns"]["status"], {"RECRUITING": 1})

    def test_revision_replaces_stale_relationships(self):
        publish(self.db, self.metadata, [self.studies[0]])
        revised = self.studies[0]
        revised["protocolSection"]["contactsLocationsModule"]["locations"] = [{"country": "France"}]
        publish(self.db, self.metadata, [revised])
        self.assertEqual(analyze(self.db)["breakdowns"]["country"], {"France": 1})

    def test_invalid_refresh_preserves_previous_snapshot(self):
        publish(self.db, self.metadata, self.studies)
        before = analyze(self.db)
        with self.assertRaises(ValueError):
            publish(self.db, self.metadata, [self.studies[0], {"protocolSection": {}}])
        self.assertEqual(analyze(self.db), before)

    def test_conflicting_duplicate_fails_without_using_input_order(self):
        revised = demo_studies()[0]
        revised["protocolSection"]["statusModule"]["overallStatus"] = "COMPLETED"
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            publish(self.db, self.metadata, [self.studies[0], revised])
