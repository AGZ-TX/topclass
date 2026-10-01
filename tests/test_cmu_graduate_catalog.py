import hashlib
import json
import lzma
import unittest
from pathlib import Path

from scripts.cmu_graduate_catalog import (
    _course_identity,
    normalize_code,
    parse_table_source,
    schedule_course_code,
    schedule_rows,
)


class CMUGraduateCatalogTests(unittest.TestCase):
    def test_normalizes_display_and_compact_cmu_course_numbers(self):
        self.assertEqual(normalize_code("12-635"), "12-635")
        self.assertEqual(normalize_code("06623"), "06-623")
        self.assertEqual(normalize_code("42611"), "42-611")
        self.assertEqual(schedule_course_code("93703"), "93-703")

    def test_cee_catalog_table_preserves_academic_year_and_term_pattern(self):
        page = {"parser": "table", "school_id": "cmu-graduate", "school": "College of Engineering",
                "department": "Civil and Environmental Engineering", "url": "https://cee.engineering.cmu.edu/education/graduate/courses.html",
                "source_scope": "2026-27 graduate course list", "academic_year": "2026-27",
                "level_basis": "Graduate course page", "record_scope": "graduate-course-listing",
                "program_role": "graduate-course-listing"}
        html = ('<h1>Graduate courses</h1><h2>2026-2027</h2><table><tr>'
                '<td>12-635</td><td>Structural Analysis</td><td>Pittsburgh</td><td>9</td><td>Fall</td>'
                '</tr></table>')
        rows, count = parse_table_source(page, html)
        self.assertEqual(count, 1)
        self.assertEqual(rows[0]["code"], "12-635")
        self.assertEqual(rows[0]["title"], "Structural Analysis")
        self.assertEqual(rows[0]["term_pattern"], "Fall")

    def test_bme_one_cell_catalog_cards_and_preapproved_list_parse_separately(self):
        page = {"parser": "bme-cards", "school_id": "cmu-graduate", "school": "College of Engineering",
                "department": "Biomedical Engineering", "url": "https://www.cmu.edu/bme/Academics/graduate-programs/Resources/catalog.html",
                "source_scope": "graduate course catalog", "academic_year": "not-stated-by-source",
                "level_basis": "Graduate Course Catalog", "record_scope": "graduate-course-listing",
                "program_role": "graduate-course-listing"}
        html = ('<h3>Graduate courses offered by CMU Biomedical Engineering</h3>'
                '<table><tr><td><div><strong>42611 | Biomaterials | Spring</strong></div>'
                '<div>A biomaterials description.</div></td></tr></table>'
                '<p><strong>Graduate courses offered by other CMU departments</strong></p>'
                '<p><strong>02601 | Programming for Scientists</strong> A science programming course.</p>')
        rows, count = parse_table_source(page, html)
        self.assertEqual(count, 2)
        self.assertEqual(rows[0]["code"], "42-611")
        self.assertEqual(rows[0]["term_pattern"], "Spring")
        external = next(row for row in rows if row["code"] == "02-601")
        self.assertEqual(external["source_section"], "Graduate courses offered by other CMU departments")
        self.assertIn("science programming", external["description"])

    def test_schedule_rows_are_separate_term_offering_facts(self):
        html = ('<h4 class="department-title">College of Engineering</h4>'
                '<table id="search-results-table"><tr><th>Course</th></tr>'
                '<tr><td>12635</td><td>Structural Analysis</td><td>9</td><td>Lec 1</td><td></td>'
                '<td>TR</td><td>08:00AM</td><td>09:20AM</td><td>Pittsburgh, Pennsylvania</td>'
                '<td>In-person Expectation</td></tr></table>')
        rows = schedule_rows(html, "F26")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source_course_code"], "12-635")
        self.assertEqual(rows[0]["semester"], "Fall 2026")
        self.assertEqual(rows[0]["department"], "College of Engineering")

    def test_baseline_crosswalk_reuses_only_unique_exact_code_title_matches(self):
        key = "cmu:15-610:baseline"
        unique = _course_identity("15-610", "A Graduate Course",
                                  {("15-610", "a graduate course"): [{"course_key": key}]}, {})
        self.assertEqual(unique[0], key)
        self.assertEqual(unique[3], "exact-match-unique")

        multiple = _course_identity("15-610", "A Graduate Course",
                                    {("15-610", "a graduate course"): [
                                        {"course_key": "cmu:first"}, {"course_key": "cmu:second"}]}, {})
        self.assertEqual(multiple[3], "ambiguous-exact-match")
        self.assertNotIn(multiple[0], {"cmu:first", "cmu:second"})

        conflict = _course_identity("15-610", "Changed Title",
                                    {}, {"15-610": [{"course_key": key}]})
        self.assertEqual(conflict[3], "code-title-conflict")
        self.assertNotEqual(conflict[0], key)

    def test_persisted_inventory_has_unique_keys_and_keeps_term_catalog_scope(self):
        folder = Path(__file__).resolve().parents[1] / "data" / "expansion" / "cmu-graduate-catalog-2026-27"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        compressed = (folder / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["courses"]
        self.assertEqual(len(rows), entry["records"])
        self.assertEqual(len({row["course_key"] for row in rows}), len(rows))
        self.assertEqual(manifest["term_schedule_terms_imported"], ["F26"])
        self.assertEqual(manifest["Fall_2026_offering_rows"], 1669)
        self.assertEqual(manifest["graduate_identities_overlapping_undergraduate_snapshot"], 533)
        self.assertTrue(any(row["catalog_years"] == ["2026-27"] for row in rows))
        term_only = next(row for row in rows if row["code"] == "02-601" and row["term_offerings"])
        self.assertEqual(term_only["catalog_year"], "not-stated-by-source")
        self.assertEqual(term_only["source_academic_years"], ["2026-27"])
        self.assertEqual(term_only["catalog_term_labels"], ["Fall 2026"])
        self.assertTrue(all("term-offering-listing" in row["record_scopes_present"]
                            for row in rows if row["term_offerings"]))


if __name__ == "__main__":
    unittest.main()
