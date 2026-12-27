import contextlib
import io
import sqlite3
import unittest
from argparse import Namespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from trialscope.__main__ import execute
from trialscope.core import Dataset, analyze, publish
from trialscope.demo import demo_studies
from trialscope.registry import RegistryError, fetch_cohort, request_json

VERSION = {"apiVersion": "2.0.5", "dataTimestamp": "2026-01-15T10:00:00"}


class RegistryTests(unittest.TestCase):
    def test_request_retries_transient_failure_and_stops_after_three_attempts(self):
        with patch("trialscope.registry.urlopen", side_effect=TimeoutError("Timed out")) as request:
            with patch("trialscope.registry.sleep") as wait:
                with self.assertRaisesRegex(RegistryError, "Timed out"):
                    request_json("version")
        self.assertEqual(request.call_count, 3)
        self.assertEqual([call.args for call in wait.call_args_list], [(1,), (2,)])

    def test_request_does_not_retry_permanent_http_error(self):
        error = HTTPError("https://clinicaltrials.gov/api/v2/studies", 400, "Bad Request", None, None)
        with patch("trialscope.registry.urlopen", side_effect=error) as request:
            with patch("trialscope.registry.sleep") as wait:
                with self.assertRaisesRegex(RegistryError, "400"):
                    request_json("studies")
        request.assert_called_once()
        wait.assert_not_called()

    def test_pagination_provenance_and_truncation(self):
        fetch = Mock(side_effect=[
            VERSION, {"studies": [{"id": 1}], "nextPageToken": "abc"},
            {"studies": [{"id": 2}, {"id": 3}]}, VERSION,
        ])
        dataset, records = fetch_cohort("Asthma", 2, fetch=fetch)
        self.assertEqual(records, [{"id": 1}, {"id": 2}])
        self.assertEqual(fetch.call_args_list[2].args[1]["pageToken"], "abc")
        self.assertEqual(fetch.call_args_list[1].args[1]["query.cond"], "Asthma")
        self.assertEqual(dataset.source_timestamp, VERSION["dataTimestamp"])
        self.assertTrue(dataset.truncated)

    def test_source_refresh_mid_read_is_rejected(self):
        fetch = Mock(side_effect=[
            VERSION, {"studies": []}, {**VERSION, "dataTimestamp": "2026-01-16T10:00:00"},
        ])
        with self.assertRaisesRegex(RegistryError, "refreshed during retrieval"):
            fetch_cohort("Asthma", 2, fetch=fetch)

    def test_repeated_page_token_is_rejected(self):
        page = {"studies": [{"id": 1}], "nextPageToken": "abc"}
        fetch = Mock(side_effect=[VERSION, page, page])
        with self.assertRaisesRegex(RegistryError, "did not advance"):
            fetch_cohort("Asthma", 3, fetch=fetch)

    def test_network_failure_reports_last_successful_dataset(self):
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            record = demo_studies()[0]
            record["protocolSection"]["identificationModule"]["nctId"] = "NCT00000001"
            dataset = Dataset("ClinicalTrials.gov", "Asthma", "2.0.5", VERSION["dataTimestamp"])
            saved = publish(db, dataset, [record])
            args = Namespace(command="refresh", condition="Asthma", limit=5)
            stderr = io.StringIO()
            with patch("trialscope.__main__.fetch_cohort", side_effect=RegistryError("Offline")):
                with contextlib.redirect_stderr(stderr):
                    self.assertEqual(execute(args, db), 1)
            self.assertIn(saved["retrieved_at_utc"], stderr.getvalue())
            self.assertIn(VERSION["dataTimestamp"], stderr.getvalue())
            self.assertEqual(analyze(db)["dataset"], saved)
