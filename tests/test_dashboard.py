import csv
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from trialscope.charts import country_map, geography
from trialscope.core import Dataset, Filter, analyze, publish
from trialscope.demo import demo_studies
from trialscope.export import write_csv

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"


class DashboardTests(unittest.TestCase):
    def run_demo(self):
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("TRIALSCOPE_DB", None)
        return AppTest.from_file(str(APP), default_timeout=20).run()

    def test_filters_update_charts_metrics_table_and_reset(self):
        app = self.run_demo()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "12")
        self.assertEqual(len(app.get("plotly_chart")), 5)
        app.multiselect(key="filter_country").set_value(["Türkiye", "Germany"])
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "3")
        self.assertEqual(app.metric[2].value, "2")
        map_trace = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]
        self.assertEqual(dict(zip(map_trace["locations"], map_trace["z"])), {"DEU": 2, "TUR": 2})
        app.multiselect(key="filter_phase").set_value(["PHASE2"]).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Study ID"].tolist(), ["DEMO-001"])
        self.assertEqual(app.metric[0].value, "1")
        self.assertEqual(app.get("download_button")[0].proto.label, "Download filtered CSV")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "12")

    def test_empty_filter_combination_recovers(self):
        app = self.run_demo()
        app.multiselect(key="filter_country").set_value(["Germany"])
        app.multiselect(key="filter_phase").set_value(["PHASE4"])
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "0")
        self.assertIn("No studies match", app.info[0].value)
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "12")

    def test_snapshot_view_shows_transitions_and_membership_differences(self):
        app = self.run_demo()
        app.radio(key="dashboard_view").set_value("Snapshot comparison").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="baseline_snapshot").value, 1)
        self.assertEqual(app.selectbox(key="later_snapshot").value, 2)
        self.assertEqual({metric.label: metric.value for metric in app.metric},
                         {"Status changed": "2", "Unchanged": "9", "Baseline only": "1", "Later only": "1"})
        self.assertEqual(app.dataframe[0].value["Difference"].tolist(),
                         ["Status changed", "Status changed", "Later only", "Baseline only"])

    def test_registry_file_shows_provenance_and_record_link(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.sqlite"
            record = demo_studies()[0]
            record["protocolSection"]["identificationModule"]["nctId"] = "NCT00000001"
            dataset = Dataset("ClinicalTrials.gov", "Asthma", "2.0.5", "2026-01-15T10:00:00", 1, True)
            with closing(sqlite3.connect(path)) as db:
                publish(db, dataset, [record])
            with patch.dict(os.environ, {"TRIALSCOPE_DB": str(path)}):
                app = AppTest.from_file(str(APP), default_timeout=20).run()
            self.assertFalse(app.exception)
            self.assertIn("1-record cap", app.warning[0].value)
            self.assertEqual(app.dataframe[0].value["Registry"].tolist(),
                             ["https://clinicaltrials.gov/study/NCT00000001"])


class DashboardDataTests(unittest.TestCase):
    def test_map_deduplicates_country_aliases_and_accounts_for_missing_boundaries(self):
        studies = [{"country": ["Turkey (Türkiye)", "Türkiye", "Germany", "Unknown place"]}, {"country": []}]
        result = geography(studies)
        self.assertEqual(result.counts, {"TUR": 1, "DEU": 1})
        self.assertEqual(result.unmapped, {"Unknown place": 1})
        self.assertEqual(result.missing, 1)
        self.assertEqual(geography(studies, ("Türkiye", "")).counts, {"TUR": 1})
        trace = country_map(result.counts).data[0]
        self.assertEqual(dict(zip(trace.locations, trace.z)), {"DEU": 1, "TUR": 1})

    def test_csv_serializes_only_filtered_rows_with_provenance(self):
        with closing(sqlite3.connect(":memory:")) as db:
            studies = demo_studies()
            studies[0]["protocolSection"]["identificationModule"]["briefTitle"] = "=1+1"
            publish(db, Dataset("Synthetic demo", "demo-v1"), studies)
            report = analyze(db, Filter(country=("Türkiye",), phase=("PHASE2",)))
        output = io.StringIO()
        write_csv(report, output)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual([row["nct_id"] for row in rows], ["DEMO-001"])
        self.assertEqual(rows[0]["source"], "Synthetic demo")
        self.assertEqual(json.loads(rows[0]["country"]), ["Germany", "Türkiye"])
        self.assertTrue(rows[0]["title"].startswith("'="))
