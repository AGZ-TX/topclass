import unittest

from scripts.yale_professional_catalog import (
    merge_and_deduplicate,
    normalize_row,
    parse_law_heading,
    parse_prefixed_title,
    source_rows,
)


class YaleProfessionalCatalogTests(unittest.TestCase):
    def test_parses_courseleaf_codes_with_parentheses_and_term_markers(self):
        self.assertEqual(
            parse_prefixed_title("DRAM 3(05)a, Foundations of Anti-Oppressive New Play Development")[:4],
            ("DRAM 3(05)a", [], "Foundations of Anti-Oppressive New Play Development", "parsed"),
        )
        self.assertEqual(
            parse_prefixed_title("CBIO 635a / ENAS 5180a / MB&B 6350a, Quantitative Methods")[:4],
            ("CBIO 635a", ["ENAS 5180a", "MB&B 6350a"], "Quantitative Methods", "parsed"),
        )

    def test_preserves_bracketed_source_marker_without_interpreting_it(self):
        self.assertEqual(
            parse_prefixed_title("[ DRAM 529b, Theater Planning Seminar ]"),
            ("DRAM 529b", [], "Theater Planning Seminar", "parsed", "bracketed"),
        )

    def test_splits_explicit_law_seminar_and_fieldwork_codes(self):
        self.assertEqual(
            parse_law_heading("Access to Law School: Seminar (20615) and Fieldwork (20617)"),
            [("Access to Law School: Seminar", "20615"),
             ("Access to Law School: Fieldwork", "20617")],
        )

    def test_parses_public_management_listing_without_inventing_description(self):
        page = {"url": "https://catalog.yale.edu/management/courses/elective-courses/",
                "school_id": "management", "school": "Yale School of Management",
                "department": "Elective Courses", "source_scope": "public course listings",
                "parser": "paragraph", "source_section": "Elective Courses",
                "record_scope": "catalog-description"}
        html = ('<h2>Fall Term</h2><p class="hangindent"><strong>MGT 502, Foundations of Accounting and Valuation'
                '</strong> 4 units. Example Faculty</p>')
        rows, count = source_rows(page, html)
        self.assertEqual(count, 1)
        row = normalize_row(rows[0], page, "2026-09-27")
        self.assertEqual(row["code"], "MGT 502")
        self.assertEqual(row["title"], "Foundations of Accounting and Valuation")
        self.assertEqual(row["description"], "")
        self.assertEqual(row["catalog_term_labels"], ["Fall"])
        self.assertEqual(row["program_role_listing"], "elective-listing")

    def test_divinity_additional_course_titles_remain_uncoded_references(self):
        page = {"url": "https://catalog.yale.edu/div/areas-courses-study/additional-courses-offered/",
                "school_id": "divinity", "school": "Yale Divinity School",
                "department": "Additional Courses Offered", "source_scope": "areas and course categories",
                "parser": "divinity-title-list", "source_section": "Additional Courses Offered",
                "record_scope": "title-only-course-reference"}
        rows, count = source_rows(page, '<h2>Area I</h2><p class="hangindent">A title-only course</p>')
        self.assertEqual(count, 1)
        row = normalize_row(rows[0], page, "2026-09-27")
        self.assertEqual(row["code"], "")
        self.assertEqual(row["record_scope"], "title-only-course-reference")
        self.assertEqual(row["parse_status"], "title-only-reference")
        self.assertEqual(row["program_or_category"], ["Area I"])
        self.assertTrue(row["course_key"].startswith("yale-professional:divinity:"))

    def test_deduplicates_only_when_code_title_description_scope_and_term_match(self):
        page = {"url": "https://catalog.yale.edu/ysph/course-descriptions/biostatistics/",
                "school_id": "public-health", "school": "Yale School of Public Health",
                "department": "Biostatistics", "source_scope": "course descriptions",
                "parser": "courseleaf", "source_section": "Biostatistics",
                "record_scope": "catalog-description"}
        source = {"raw_title": "BIS 505, Biostatistics in Public Health II",
                  "description": "Model course description", "listing_text": "", "section_heading": "",
                  "aria_label": ""}
        first = normalize_row(source, page, "2026-09-27")
        duplicate_page = dict(page, url="https://catalog.yale.edu/ysph/course-descriptions/epidemiology-public-health/",
                              department="Public Health")
        second = normalize_row(source, duplicate_page, "2026-09-27")
        different_description = normalize_row(dict(source, description="Different text"), duplicate_page, "2026-09-27")
        fall_page = dict(page, record_scope="term-offering-listing", source_section="Fall 2026")
        fall = normalize_row(source, fall_page, "2026-09-27")
        rows = merge_and_deduplicate([first, second, different_description, fall])
        self.assertEqual(len(rows), 3)
        merged = next(row for row in rows if len(row["source_urls"]) == 2)
        self.assertIn(duplicate_page["url"], merged["source_urls"])
        self.assertEqual(len(merged["dedup_evidence"]), 1)


if __name__ == "__main__":
    unittest.main()
