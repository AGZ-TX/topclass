import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery
from education_selection import education_plan
from subject_strength import load_subject_strength


class SubjectStrengthSelectionTest(unittest.TestCase):
    def catalog(self, bookless=False):
        rows = [{"course_key": key, "institution": school, "title": "Software Development", "description": "Software development methods."}
                for key, school in (("a-stanford", "Stanford"), ("z-mit", "MIT"))]
        materials = [{"course_key": row["course_key"], "status": "found", "materials": [{"title": "Software methods", "authors": "A. Author", "resource_type": "book", "assignment_role": "required"}]} for row in rows
                     if not bookless or row["institution"] != "MIT"]
        return CatalogDiscovery.from_records(rows, materials)

    def test_strength_changes_primary_and_its_required_books(self):
        plan = education_plan(self.catalog(), {"specialties": ["software development"]}, per_specialty=1)
        self.assertEqual(plan["must_have_courses"][0]["course"]["id"], "course:z-mit")
        self.assertEqual({assignment["course_id"] for book in plan["materials_to_supply"] for assignment in book["assignments"]}, {"course:z-mit"})

    def test_custom_evidence_drives_choice_without_entering_brief(self):
        index = copy.deepcopy(load_subject_strength())
        for record in index["records"]:
            if record["subject_id"] == "computer-science" and "Stanford" in record["institution"]:
                record["rank_band"] = {"low": 1, "high": 1, "tied": False}
        plan = education_plan(self.catalog(), {"specialties": ["software development"]}, per_specialty=1, subject_strength=index)
        self.assertEqual(plan["must_have_courses"][0]["course"]["id"], "course:a-stanford")
        self.assertNotIn("subject_strength", plan["brief"])

    def test_strength_never_selects_bookless_course(self):
        plan = education_plan(self.catalog(bookless=True), {"specialties": ["software development"]}, per_specialty=1)
        self.assertEqual(plan["must_have_courses"][0]["course"]["id"], "course:a-stanford")


if __name__ == "__main__":
    unittest.main()
