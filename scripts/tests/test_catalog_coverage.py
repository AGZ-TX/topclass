import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from catalog_coverage import coverage_report, mapped, has_program_role


class CatalogCoverageTests(unittest.TestCase):
    def test_unknown_nested_prerequisites_and_missing_roles_stay_unmapped(self):
        self.assertFalse(mapped(["Not mapped"]))
        self.assertFalse(mapped({"text": "not-mapped"}))
        self.assertFalse(has_program_role({"program_roles": [{"program": "MSc",
                                                               "requirement_group": "core",
                                                               "source_url": "https://example.edu"}]}))

    def rows(self):
        return [
            {"course_key": "mit:1", "institution": "MIT", "title": "Biology",
             "academic_areas": [{"id": "science", "label": "Science"}],
             "classification_status": "candidate", "description": "Cell biology",
             "catalog_year": "2026-27", "prerequisites": "Permission of instructor",
             "source_records": [{"inventory": "catalog", "catalog_year": "2026-27"}],
             "course_materials": {"status": "searched-no-book-evidence", "materials": []}},
            {"course_key": "mit:2", "institution": "Massachusetts Institute of Technology",
             "classification_status": "needs-review", "academic_areas": [],
             "source_records": [{"inventory": "catalog"}],
             "course_materials": {"status": "source-access-limited", "materials": []}},
        ]

    def test_keeps_unknown_denominators_and_evidence_states(self):
        report = coverage_report(self.rows(), {"academic_areas": [{"id": "science", "label": "Science"}]},
                                 [{"inventory": "catalog", "scope": "Partial catalog", "checked_on": "2026-09-28"}],
                                 as_of="2026-10-01")
        mit = next(row for row in report["institutions"] if row["institution_id"] == "mit")
        self.assertEqual(mit["course_identities"], 2)
        self.assertIsNone(mit["official_course_denominator"])
        self.assertEqual(mit["materials_status_counts"],
                         {"searched-no-book-evidence": 1, "source-access-limited": 1})
        self.assertEqual(mit["prerequisites_mapped"], 1)
        self.assertEqual(mit["program_roles_mapped"], 0)
        self.assertEqual(report["sources"][0]["age_days"], 3)
        self.assertFalse(report["complete_university_coverage"])

    def test_includes_unrepresented_institutions_and_subject_cells(self):
        report = coverage_report([], {"academic_areas": [{"id": "science", "label": "Science"}]}, [])
        self.assertEqual(len(report["institutions"]), 12)
        self.assertEqual(len(report["subject_matrix"]), 12)
        self.assertTrue(all(row["state"] == "not-observed-in-map" for row in report["subject_matrix"]))
        self.assertTrue(all(row["applicability"] == "not-established" for row in report["subject_matrix"]))

    def test_duplicate_course_keys_are_not_a_coverage_gain(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            coverage_report(self.rows() + [self.rows()[0]], {"academic_areas": []}, [])

    def test_research_actions_are_prioritized_without_claiming_no_materials(self):
        report = coverage_report(self.rows(), {"academic_areas": []}, [])
        actions = {row["action"] for row in report["research_queue"]}
        self.assertIn("review-classifications", actions)
        self.assertIn("map-prerequisites", actions)
        self.assertIn("map-program-requirements", actions)
        self.assertIn("resolve-source-access", actions)
        self.assertIn("verify-official-scope", actions)


if __name__ == "__main__":
    unittest.main()
