import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery
from education_selection import education_plan, match_requirement
from expert_education import course_review_packet


class ReviewTaskCandidatesTests(unittest.TestCase):
    def catalog(self, courses):
        return CatalogDiscovery.from_records(courses, [
            {"course_key": course["course_key"], "status": "found", "materials": [
                {"title": "Documented Reading", "material_type": "book"}]}
            for course in courses])

    def test_review_can_find_calibration_without_claiming_coverage(self):
        catalog = self.catalog([
            {"course_key": "chemistry", "title": "Physical Organic Chemistry", "institution": "MIT"},
            {"course_key": "devices", "title": "Physical Sensors", "institution": "MIT"},
            {"course_key": "measurements", "title": "Experimental Projects", "institution": "MIT",
             "description": "Once a measurement device is selected, it must be calibrated."}])
        brief = {"capabilities": [{"id": "calibration", "description": "calibrate physical sensors",
                                    "priority": "essential", "search_terms": []}]}
        packet = course_review_packet(catalog, brief, max_candidates=2)
        self.assertEqual({course["course_id"] for course in packet["courses"]}, {'course:measurements', 'course:devices'})
        plan = education_plan(catalog, brief)
        self.assertEqual(plan["requirement_coverage"][0]["status"], "partial-candidate-match")
        self.assertFalse(plan["must_have_courses"])

    def test_selection_action_forms_are_equivalent_and_compound_remains_partial(self):
        match = match_requirement("choose sensors and actuators", [("description", "Sensor selection criteria")])
        self.assertIsNotNone(match)
        self.assertLess(match["coverage_fraction"], 1)
        self.assertIn("actuators", match["missing_terms"])
        self.assertIn("selection", match["matched_terms"])

    def test_modifier_only_source_stays_pending_without_field_exceptions(self):
        match = match_requirement("calibrate physical sensors", [("title", "Physical Chemistry")],
                                  allow_single_term=True)
        self.assertTrue(match["context_review_needed"])
        self.assertTrue(match["relation_review_needed"])
        self.assertLess(match["coverage_fraction"], 1)

    def test_physical_design_remains_a_real_task(self):
        self.assertEqual(match_requirement("physical design", [("description", "Physical design of integrated circuits.")])["coverage_fraction"], 1)


if __name__ == "__main__":
    unittest.main()
