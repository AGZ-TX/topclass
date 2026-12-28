import json
import contextlib
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jev_classify_facets
from jev_classify_map import LifetimeBudgetReached
from provider_runtime import ProviderDeferred


class FacetRunnerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.input = self.root / "courses.json"
        self.taxonomy = self.root / "taxonomy.json"
        self.database = self.root / "runtime.db"
        self.taxonomy.write_text(json.dumps({"academic_areas": [{"id": "computing", "label": "Computing"}]}))
        self.courses = [{"course_key": "course:1", "title": "Algorithms", "readings": [{"title": "Algorithm Design", "course_key": "course:1"}]}]
        self.write_input()
        self.requests = []

    def write_input(self):
        self.input.write_text(json.dumps({"courses": self.courses}))

    def runtime(self, path, profile):
        requests = self.requests
        class Runtime:
            def request(self, provider, model, operation, payload, **options):
                requests.append((payload, options))
                answers = {}
                for name, question in payload["questions"].items():
                    if question["type"] == "noul":
                        answers[name] = {"type": "noul", "noul": .99 if name.endswith("course_support") else .1}
                    else:
                        criteria = question["criteria"]
                        choice = "course_title"
                        answers[name] = {"type": "choice", "choice": choice, "confidence": .99,
                                         "probabilities": {key: 1. if key == choice else 0. for key in criteria}}
                return {"model": model, "answers": answers}
            def usage(self):
                return {"attempts": len(requests)}
            def close(self):
                pass
        return Runtime()

    def run_runner(self, **options):
        with patch("jev_classify_facets.budgeted_runtime", side_effect=self.runtime), contextlib.redirect_stdout(io.StringIO()):
            return jev_classify_facets.run(self.input, self.taxonomy, self.database, {"daily_cost_cap": 4}, **options)

    def test_one_course_request_preserves_readings_and_bound_resume(self):
        first = self.run_runner()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0][0]["state"]["readings"][0]["title"], "Algorithm Design")
        self.assertEqual(first["summary"]["valid_answers"], 1)
        self.assertEqual(first["summary"]["remaining"], 0)
        self.assertFalse(first["records"][0]["decision"]["task_fit_verified"])
        second = self.run_runner()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(second["records"], first["records"])

    def test_reading_or_source_change_invalidates_result_cache(self):
        self.run_runner()
        self.courses[0]["readings"][0]["title"] = "New Algorithms"
        self.write_input()
        self.run_runner()
        self.courses[0]["source_year"] = "2008"
        self.write_input()
        self.run_runner()
        self.assertEqual(len(self.requests), 3)

    def test_taxonomy_change_invalidates_result_cache(self):
        self.run_runner()
        taxonomy = json.loads(self.taxonomy.read_text())
        taxonomy["version"] = "new"
        self.taxonomy.write_text(json.dumps(taxonomy))
        self.run_runner()
        self.assertEqual(len(self.requests), 2)

    def test_batch_limit_leaves_true_remaining_then_resumes(self):
        self.courses.append(self.courses[0] | {"course_key": "course:2",
                                             "readings": [{"title": "Algorithm Design", "course_key": "course:2"}]})
        self.write_input()
        first = self.run_runner(batch_limit=1)
        self.assertEqual(first["summary"]["remaining"], 1)
        self.assertEqual(first["summary"]["saved_results"], 1)
        second = self.run_runner()
        self.assertEqual(second["summary"]["remaining"], 0)
        self.assertEqual(len(self.requests), 2)

    def test_lifetime_budget_stops_without_claiming_completion(self):
        class Runtime:
            def request(self, *args, **kwargs):
                raise LifetimeBudgetReached("Lifetime budget reached")
            def usage(self):
                return {}
            def close(self):
                pass
        with patch("jev_classify_facets.budgeted_runtime", return_value=Runtime()):
            result = jev_classify_facets.run(self.input, self.taxonomy, self.database, {"daily_cost_cap": 4})
        self.assertEqual(result["summary"]["remaining"], 1)
        self.assertEqual(result["summary"]["valid_answers"], 0)
        self.assertTrue(result["summary"]["budget_stopped"])

    def test_missing_readings_or_invalid_limits_fail_before_provider(self):
        for options in ({"workers": True}, {"workers": 0}, {"batch_limit": -1}, {"batch_limit": True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_runner(**options)
        self.courses[0].pop("readings")
        self.write_input()
        with self.assertRaises(ValueError):
            self.run_runner()
        self.assertFalse(self.requests)

    def test_borrowed_readings_and_duplicate_sources_fail_before_provider(self):
        self.courses[0]["readings"][0]["course_key"] = "another-course"
        self.write_input()
        with self.assertRaises(ValueError):
            self.run_runner()
        self.courses[0]["readings"][0]["course_key"] = "course:1"
        self.courses.append(dict(self.courses[0]))
        self.write_input()
        with self.assertRaises(ValueError):
            self.run_runner()
        self.assertFalse(self.requests)

    def test_forged_saved_decision_fails_before_provider(self):
        self.run_runner()
        with sqlite3.connect(self.database) as connection:
            row = connection.execute("SELECT result FROM jev_facet_results").fetchone()
            record = json.loads(row[0])
            record["decision"]["task_fit_verified"] = True
            connection.execute("UPDATE jev_facet_results SET result=?", (json.dumps(record),))
        with patch("jev_classify_facets.budgeted_runtime") as provider, self.assertRaises(ValueError):
            jev_classify_facets.run(self.input, self.taxonomy, self.database, {})
        provider.assert_not_called()

    def test_short_deferral_retries_inline_but_long_and_budget_deferrals_do_not(self):
        taxonomy = json.loads(self.taxonomy.read_text())
        runtime = self.runtime(None, {})
        response = runtime.request("typesafe", "jev-1.13.0", "systemone",
                                   {"questions": jev_classify_facets.facet_request(self.courses[0], self.courses[0]["readings"], taxonomy)["questions"]})
        for delay, reason, retry in ((30, "rate limit", True), (61, "rate limit", False), (1, "daily cost cap", False)):
            with self.subTest(delay=delay, reason=reason):
                with patch.object(runtime, "request", side_effect=[ProviderDeferred(1000 + delay, reason), response]) as request, patch("jev_classify_facets.time.time", return_value=1000), patch("jev_classify_facets.time.sleep") as sleep:
                    if retry:
                        result = jev_classify_facets.classify_course(runtime, self.courses[0], taxonomy, "jev-1.13.0")
                        self.assertEqual(result["course_key"], "course:1")
                        sleep.assert_called_once_with(delay)
                        self.assertEqual(request.call_count, 2)
                    else:
                        with self.assertRaises(ProviderDeferred):
                            jev_classify_facets.classify_course(runtime, self.courses[0], taxonomy, "jev-1.13.0")
                        sleep.assert_not_called()
                        self.assertEqual(request.call_count, 1)

    def test_invalid_answer_stays_auditable_and_does_not_count_as_valid(self):
        runtime = self.runtime(None, {})
        original = runtime.request
        def invalid_request(*args, **kwargs):
            response = original(*args, **kwargs)
            response["answers"]["computing__course_support"]["noul"] = "certain"
            response["answers"]["computing__anchor"]["confidence"] = "certain"
            return response
        with patch.object(runtime, "request", side_effect=invalid_request), patch("jev_classify_facets.budgeted_runtime", return_value=runtime), contextlib.redirect_stdout(io.StringIO()):
            result = jev_classify_facets.run(self.input, self.taxonomy, self.database, {})
        self.assertEqual(result["summary"]["saved_results"], 1)
        self.assertEqual(result["summary"]["valid_answers"], 0)
        self.assertEqual(result["summary"]["invalid_answers"], 1)
        self.assertEqual(result["summary"]["not_validly_classified"], 1)
        self.assertEqual(result["records"][0]["decision"]["accepted_facets"], [])


if __name__ == "__main__":
    unittest.main()
