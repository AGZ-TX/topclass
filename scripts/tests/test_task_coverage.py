import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph, import_curriculum
from education_selection import education_plan, match_requirement


class TaskCoverageTest(unittest.TestCase):
    def test_measurement_alias_cannot_close_physical_sensor_calibration(self):
        match = match_requirement("calibrate physical sensors", [("description", "Measurement uncertainty and instrumentation")], search_terms=["measurement"])
        self.assertIsNotNone(match)
        self.assertEqual(match["lexical_fit_fraction"], 1)
        self.assertEqual(match["coverage_fraction"], 0)
        self.assertEqual(match["support_level"], "supporting")
        self.assertEqual(set(match["missing_terms"]), {"calibration", "physical", "sensor"})

    def test_sensor_alias_cannot_close_sensor_and_actuator_choice(self):
        match = match_requirement("choose sensors and actuators", [("description", "Sensor architectures and signal conditioning")], search_terms=["sensors"])
        self.assertIsNotNone(match)
        self.assertLess(match["coverage_fraction"], 1)
        self.assertIn("selection", match["missing_terms"])
        self.assertIn("actuators", match["missing_terms"])
        self.assertEqual(match["support_level"], "partial")

    def test_exact_requirement_remains_direct(self):
        match = match_requirement("sensor calibration", [("description", "Sensor calibration and measurement uncertainty")], search_terms=["measurement"])
        self.assertEqual(match["coverage_fraction"], 1)
        self.assertEqual(match["support_level"], "direct")

    def test_original_requirement_support_ranks_before_alias_overlap(self):
        match = match_requirement("physical sensor calibration", [("title", "Measurement"), ("description", "Physical sensor calibration methods")], search_terms=["measurement"])
        self.assertEqual(match["coverage_fraction"], 1)
        self.assertEqual(match["evidence"][0]["field"], "description")

    def review_fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        catalog = Graph(Path(temp.name) / "education.db")
        self.addCleanup(catalog.close)
        course = {"course_key": "hardware", "title": "Hardware", "institution": "MIT", "description_variants": [
            {"description": "Evaluate sensor accuracy and uncertainty.", "source_url": "https://example.edu/sensors", "locator": "section 2", "source_version": "2026"},
            {"description": "Select motors using torque and speed constraints.", "source_url": "https://example.edu/motors", "locator": "section 3", "source_version": "2026"}]}
        import_curriculum(catalog, [course], [{"course_key": "hardware", "status": "found", "materials": [{"title": "Hardware Reference", "resource_type": "book"}]}], "anchors-test")
        requirement = "choose sensors and actuators"
        review = {"course_id": "course:hardware", "requirement": requirement, "decision": "essential", "field": "description_variants", "quote": "Evaluate sensor accuracy and uncertainty.", "rationale": "Sensor evaluation and motor constraints jointly support hardware choice.", "supporting_evidence": [{"field": "description_variants", "quote": "Select motors using torque and speed constraints."}]}
        return catalog, {"capabilities": [{"id": "hardware", "description": requirement, "priority": "essential", "search_terms": []}], "course_reviews": [review]}

    def test_independent_review_quotes_and_lineage_survive_selection(self):
        catalog, brief = self.review_fixture()
        plan = education_plan(catalog, brief)
        evidence = plan["courses"][0]["matches"][0]["evidence"]
        self.assertEqual(len(evidence), 2)
        self.assertEqual([item["source_lineage"][0]["locator"] for item in evidence], ["section 2", "section 3"])
        self.assertEqual(evidence[1]["source_lineage"][0]["source_version"], "2026")

    def test_invalid_supporting_review_evidence_is_rejected(self):
        cases = [None, {}, [None], [{"field": "description_variants", "quote": 5}],
                 [{"field": "description_variants", "quote": " "}],
                 [{"field": "description_variants", "quote": "fabricated"}],
                 [{"field": "academic_areas", "quote": "Sensor"}],
                 [{"field": "description_variants", "quote": "Evaluate sensor accuracy and uncertainty.", "extra": True}],
                 [{"field": "description_variants", "quote": "Evaluate sensor accuracy and uncertainty."}] * 21]
        for anchors in cases:
            with self.subTest(anchors=anchors):
                catalog, brief = self.review_fixture()
                brief["course_reviews"][0]["supporting_evidence"] = anchors
                with self.assertRaises(ValueError):
                    education_plan(catalog, brief)

    def test_source_review_can_confirm_task_paraphrase(self):
        course = {"course_key": "instrument", "title": "Instrumentation", "description": "Measurement uncertainty and instrumentation", "institution": "MIT"}
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        catalog = Graph(Path(temp.name) / "education.db")
        self.addCleanup(catalog.close)
        import_curriculum(catalog, [course], [{"course_key": "instrument", "status": "found", "materials": [{"title": "Instrument Reference", "resource_type": "book"}]}], "task-test")
        requirement = "calibrate physical sensors"
        brief = {"capabilities": [{"id": "calibration", "description": requirement, "priority": "essential", "search_terms": ["measurement"]}]}
        candidate = education_plan(catalog, brief)
        self.assertEqual(candidate["requirement_coverage"][0]["status"], "partial-candidate-match")
        self.assertEqual(candidate["courses"][0]["selection_role"], "supplemental")
        brief["course_reviews"] = [{"course_id": "course:instrument", "requirement": requirement, "decision": "essential", "field": "description", "quote": course["description"], "rationale": "Explicit local review records the task relevance of this source passage."}]
        reviewed = education_plan(catalog, brief)
        self.assertEqual(reviewed["requirement_coverage"][0]["status"], "candidate-match")
        self.assertEqual(reviewed["courses"][0]["selection_role"], "must-have")


if __name__ == "__main__":
    unittest.main()
