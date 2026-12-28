import contextlib
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jev_classify_map
from jev_course_classification import BATCH_VERSION, batch_record, course_state, state_fingerprint
from processing_jobs import connect
from provider_runtime import ProviderDeferred


class JevClassifyMapTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.database = self.root / "runtime.sqlite"
        self.now = [1790812800.]
        self.profile = {"provider": "typesafe", "project_id": "independent-test", "account_mode": "paid",
                        "enabled": True, "rpm": 100, "tpm": 100000, "rpd": 1000,
                        "daily_cost_cap": 1., "cost_rates": {"jev-test": {"input_per_million": 1000.}},
                        "pricing_date": "2026-10-01"}
        self.taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing"}]}
        self.course = {"course_key": "example:1", "title": "Algorithms", "code": "CS1"}
        self.answer = {"type": "choice", "choice": "computing", "confidence": .99,
                       "probabilities": {"computing": 1., "unknown": 0.}}

    def runtime(self, transport):
        return jev_classify_map.budgeted_runtime(self.database, self.profile, transport=transport,
                                                 clock=lambda: self.now[0])

    def seed(self, runtime, records):
        with connect(self.database) as connection:
            connection.execute("CREATE TABLE jev_course_results (course_key TEXT NOT NULL,input_hash TEXT NOT NULL,taxonomy_hash TEXT NOT NULL,model TEXT NOT NULL,version TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(course_key,input_hash,taxonomy_hash,model,version))")
            for record in records:
                connection.execute("INSERT INTO jev_course_results VALUES (?,?,?,?,?,?)",
                                   (record["course_key"], record["state_fingerprint"], record["taxonomy_fingerprint"],
                                    "jev-test", BATCH_VERSION, json.dumps(record)))

    def resume(self, runtime, courses, **options):
        input_path, taxonomy_path = self.root / "courses.json", self.root / "taxonomy.json"
        input_path.write_text(json.dumps(courses))
        taxonomy_path.write_text(json.dumps(self.taxonomy))
        with mock.patch.object(jev_classify_map, "budgeted_runtime", return_value=runtime), contextlib.redirect_stdout(io.StringIO()):
            return jev_classify_map.run(input_path, taxonomy_path, self.database, self.profile,
                                       model="jev-test", **options)

    def test_lifetime_budget_survives_date_change_and_runtime_restart(self):
        calls = []
        transport = lambda *args: calls.append(args) or {"model": "jev-test", "answers": {}}
        runtime = self.runtime(transport)
        payload = {"request": 1}
        runtime.request("typesafe", "jev-test", "systemone", payload, estimated_tokens=600)
        self.now[0] += 86400
        restarted = self.runtime(transport)
        with self.assertRaises(jev_classify_map.LifetimeBudgetReached):
            restarted.request("typesafe", "jev-test", "systemone", {"request": 2}, estimated_tokens=600)
        restarted.request("typesafe", "jev-test", "systemone", payload, estimated_tokens=600)
        self.assertEqual(len(calls), 1)
        with connect(self.database) as connection:
            spent = connection.execute("SELECT SUM(MAX(COALESCE(estimated_cost,0),COALESCE(usage_cost_estimate,0))) FROM provider_attempts").fetchone()[0]
        self.assertAlmostEqual(spent, .6)

    def test_concurrent_reservations_cannot_exceed_remaining_lifetime_budget(self):
        calls, lock = [], threading.Lock()

        def transport(*args):
            with lock:
                calls.append(args)
            return {"model": "jev-test", "answers": {}}

        runtime = self.runtime(transport)
        runtime.request("typesafe", "jev-test", "systemone", {"prior": True}, estimated_tokens=300)
        self.now[0] += 86400
        barrier = threading.Barrier(8)

        def request(index):
            barrier.wait(timeout=5)
            try:
                runtime.request("typesafe", "jev-test", "systemone", {"request": index}, estimated_tokens=300)
                return True
            except (ProviderDeferred, jev_classify_map.LifetimeBudgetReached):
                return False

        with ThreadPoolExecutor(max_workers=8) as pool:
            accepted = list(pool.map(request, range(8)))
        self.assertLessEqual(sum(accepted), 2)
        self.assertEqual(len(calls), 1 + sum(accepted))
        with connect(self.database) as connection:
            spent = connection.execute("SELECT SUM(MAX(COALESCE(estimated_cost,0),COALESCE(usage_cost_estimate,0))) FROM provider_attempts").fetchone()[0]
        self.assertLessEqual(spent, 1.)

    def test_invalid_cached_answer_clears_previously_asserted_area(self):
        runtime = self.runtime(lambda *args: self.fail("No provider call is needed"))
        record = batch_record(self.course, self.taxonomy, self.answer, "jev-test")
        record["answer"]["choice"] = []
        self.seed(runtime, [record])
        result = self.resume(runtime, [self.course])
        saved = result["records"][0]
        self.assertEqual(saved["status"], "invalid-answer")
        self.assertEqual(saved["classification_status"], "needs-review")
        self.assertEqual(saved["primary_academic_area"], "other-academic-subject")
        self.assertNotIn("answer", saved)
        self.assertEqual(result["summary"]["not_validly_classified"], 1)

    def test_old_metadata_row_cannot_shadow_current_cached_result(self):
        runtime = self.runtime(lambda *args: self.fail("No provider call is needed"))
        old = self.course | {"title": "Previous title"}
        records = [batch_record(course, self.taxonomy, self.answer, "jev-test") for course in [self.course, old]]
        self.seed(runtime, records)
        with mock.patch.object(jev_classify_map, "classify_batch") as classify:
            result = self.resume(runtime, [self.course])
        classify.assert_not_called()
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["state_fingerprint"], state_fingerprint(course_state(self.course)))

    def test_identical_metadata_new_identity_reuses_saved_answer(self):
        runtime = self.runtime(lambda *args: self.fail("No provider call is needed"))
        self.seed(runtime, [batch_record(self.course, self.taxonomy, self.answer, "jev-test")])
        other = self.course | {"course_key": "example:2", "offering_status": "bookstore-listed/registrar-unverified"}
        with mock.patch.object(jev_classify_map, "classify_batch") as classify:
            result = self.resume(runtime, [self.course, other])
        classify.assert_not_called()
        records = {record["course_key"]: record for record in result["records"]}
        self.assertEqual(set(records), {"example:1", "example:2"})
        self.assertFalse(records["example:1"]["identity_warning"])
        self.assertTrue(records["example:2"]["identity_warning"])

    def test_changed_current_identity_warning_is_recomputed(self):
        runtime = self.runtime(lambda *args: self.fail("No provider call is needed"))
        self.seed(runtime, [batch_record(self.course, self.taxonomy, self.answer, "jev-test")])
        current = self.course | {"source_records": [{"offering_status": "bookstore-listed/registrar-unverified"}]}
        result = self.resume(runtime, [current])
        self.assertTrue(result["records"][0]["identity_warning"])

    def test_changed_source_and_taxonomy_never_export_old_answers(self):
        runtime = self.runtime(lambda *args: self.fail("No provider call is needed"))
        self.seed(runtime, [batch_record(self.course, self.taxonomy, self.answer, "jev-test")])
        result = self.resume(runtime, [self.course | {"description": "Changed actual source"}], batch_limit=0)
        self.assertEqual(result["records"], [])
        self.assertEqual(result["summary"]["remaining"], 1)
        self.taxonomy["version"] = "changed"
        result = self.resume(runtime, [self.course], batch_limit=0)
        self.assertEqual(result["records"], [])

    def test_one_invalid_answer_does_not_discard_valid_batch_neighbor(self):
        runtime = mock.Mock()
        runtime.request.return_value = {"model": "jev-test", "answers": {"course_0": None, "course_1": self.answer}}
        second = self.course | {"course_key": "example:2"}
        records = jev_classify_map.classify_batch(runtime, [self.course, second], self.taxonomy, "jev-test")
        self.assertEqual(records[0]["status"], "invalid-answer")
        self.assertEqual(records[1]["classification_status"], "candidate")


if __name__ == "__main__":
    unittest.main()
