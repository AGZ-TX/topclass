import unittest

from scripts.penn_yale_materials import build_ledger, catalog_description_evidence


class PennYaleMaterialsTests(unittest.TestCase):
    def test_explicit_catalog_statements_are_evidence_not_a_syllabus_claim(self):
        course = {
            "course_key": "penn:DISG 2500:test",
            "institution": "University of Pennsylvania",
            "code": "DISG 2500",
            "title": "Race, Place, and Space",
            "description": "No textbook is required. All course information is available on CANVAS.",
            "source_url": "https://catalog.upenn.edu/courses/disg/",
            "parse_status": "parsed",
        }
        evidence = catalog_description_evidence(course, "2026-09-27")
        self.assertEqual(len(evidence), 1)
        self.assertIn("No textbook is required", evidence[0]["evidence_excerpt"])
        self.assertEqual(evidence[0]["evidence_scope"], "catalog_description_only; a term syllabus/adoption record was not accessed")
        self.assertFalse(evidence[0]["recurrence_eligible"])

    def test_assigned_reading_excerpt_keeps_the_citation_text_without_expanding_titles(self):
        course = {
            "course_key": "yale:IBIO 5370a:test",
            "institution": "Yale University",
            "code": "IBIO 5370a",
            "title": "Immunobiology Seminar",
            "description": "Assigned readings include review articles and papers from the primary literature, but students are expected to identify additional readings from the literature.",
            "source_url": "https://catalog.yale.edu/gsas/example/",
            "parse_status": "parsed",
        }
        evidence = catalog_description_evidence(course, "2026-09-27")
        self.assertEqual(len(evidence), 1)
        self.assertIn("review articles and papers from the primary literature", evidence[0]["evidence_excerpt"])
        self.assertNotIn("specific textbook", evidence[0]["source_title_or_citation"])
        self.assertFalse(evidence[0]["recurrence_eligible"])

    def test_catalog_book_assignment_captures_named_work_from_adjacent_wording(self):
        course = {
            "course_key": "penn:ACCT 2110:test",
            "institution": "University of Pennsylvania",
            "code": "ACCT 2110",
            "title": "Example",
            "description": "The course studies several areas: (1) The Color of Money: Black Banks and the Racial Wealth Gap. Students will read this book throughout the semester.",
            "source_url": "https://catalog.upenn.edu/courses/acct/",
            "parse_status": "parsed",
        }
        evidence = catalog_description_evidence(course, "2026-09-27")
        book = next(item for item in evidence if item["type"] == "book assignment statement")
        self.assertEqual(book["source_title_or_citation"], "The Color of Money: Black Banks and the Racial Wealth Gap")
        self.assertEqual(book["resource_title"], "The Color of Money: Black Banks and the Racial Wealth Gap")
        self.assertTrue(book["recurrence_eligible"])
        self.assertIn("Students will read this book", book["evidence_excerpt"])

    def test_catalog_textbook_field_is_preserved_as_a_block_without_invented_status(self):
        course = {
            "course_key": "penn:JPAN 0100:test",
            "institution": "University of Pennsylvania",
            "code": "JPAN 0100",
            "title": "Example",
            "description": "Introductory language course. Textbooks: Genki I (Lesson 1- Lesson 7). Kanji: reproduction-approx.70FallMutually Exclusive: JPAN 5100",
            "source_url": "https://catalog.upenn.edu/courses/jpan/",
            "parse_status": "parsed",
        }
        evidence = catalog_description_evidence(course, "2026-09-27")
        textbook = next(item for item in evidence if item["type"] == "catalog textbook listing block")
        self.assertEqual(textbook["source_title_or_citation"], "Genki I (Lesson 1- Lesson 7). Kanji: reproduction-approx.70")
        self.assertIn("required-versus-suggested status", textbook["assigned_vs_suggested_wording"])
        self.assertTrue(textbook["recurrence_eligible"])
        self.assertEqual(textbook["resource_title"], "Genki I (Lesson 1- Lesson 7)")

    def test_structured_book_list_preserves_unmarked_last_item_without_claiming_required(self):
        course = {
            "course_key": "penn:SSPP 6230:test",
            "institution": "University of Pennsylvania",
            "school": "School of Social Policy & Practice",
            "code": "SSPP 6230",
            "title": "Example",
            "description": 'Textbooks "First Book" by A Author Publisher: Press Required "Last Book" by B Author Publisher: House ISBN: 12345Spring',
            "source_url": "https://catalog.upenn.edu/courses/sspp/",
            "parse_status": "parsed",
        }
        evidence = catalog_description_evidence(course, "2026-09-27")
        self.assertEqual(len(evidence), 2)
        last = next(item for item in evidence if "Last Book" in item["source_title_or_citation"])
        self.assertEqual(last["type"], "catalog textbook listing")
        self.assertIn("status is not stated", last["assigned_vs_suggested_wording"])
        self.assertIn("ISBN 12345", last["source_title_or_citation"])
        self.assertTrue(last["recurrence_eligible"])

    def test_ledger_keeps_catalog_capture_and_actual_material_access_separate(self):
        penn = [{"course_key": "penn:ABC 1000:x", "course_record_id": "P1", "institution": "University of Pennsylvania",
                 "code": "ABC 1000", "title": "Example", "description": "",
                 "catalog_department": "Example", "career": "Undergraduate", "source_url": "https://catalog.upenn.edu/courses/abc/",
                 "parse_status": "parsed"}]
        yale = [{"course_key": "yale:XYZ 1000a:x", "course_record_id": "Y1", "institution": "Yale University",
                 "code": "XYZ 1000a", "title": "Example", "description": "No textbook is required.",
                 "catalog_department": "Example", "career": "Undergraduate", "source_url": "https://catalog.yale.edu/ycps/courses/xyz/",
                 "parse_status": "parsed"}]
        ledger, manifest = build_ledger(penn, yale, checked_on="2026-09-27")
        penn_row = next(row for row in ledger["courses"] if row["institution"] == "University of Pennsylvania")
        yale_row = next(row for row in ledger["courses"] if row["institution"] == "Yale University")
        self.assertEqual(penn_row["status"], "source-access-limited")
        self.assertEqual(penn_row["catalog_description_status"], "needs-review")
        self.assertEqual(yale_row["status"], "found")
        self.assertEqual(yale_row["actual_materials_search_status"], "source-access-limited")
        self.assertEqual(yale_row["catalog_description_status"], "reviewed")
        self.assertEqual(manifest["course_records"], 2)

    def test_incomplete_description_review_uses_access_limited_status(self):
        penn = [{"course_key": "penn:ABC 1000:x", "institution": "University of Pennsylvania",
                 "code": "ABC 1000", "title": "Example", "description": "",
                 "source_url": "https://catalog.upenn.edu/courses/abc/", "parse_status": "parsed"}]
        yale = [{"course_key": "yale:XYZ 1000a:x", "institution": "Yale University",
                 "code": "XYZ 1000a", "title": "Example", "description": "Some text",
                 "source_url": "https://catalog.yale.edu/ycps/courses/xyz/", "parse_status": "needs-review"}]
        ledger, manifest = build_ledger(penn, yale, checked_on="2026-09-27")
        self.assertTrue(all(row["status"] == "source-access-limited" for row in ledger["courses"]))
        self.assertEqual(manifest["institutions"]["Yale University"]["catalog_description_capture_needs_review"], 1)

    def test_ledger_has_one_row_per_supplied_identity_and_uses_normalized_statuses(self):
        sample = [
            {"course_key": "penn:ABC 1000:x", "institution": "University of Pennsylvania",
             "code": "ABC 1000", "title": "Example", "description": "No textbook is required.",
             "source_url": "https://catalog.upenn.edu/courses/abc/", "parse_status": "parsed"},
            {"course_key": "penn:ABC 1001:y", "institution": "University of Pennsylvania",
             "code": "ABC 1001", "title": "Example II", "description": "A seminar.",
             "source_url": "https://catalog.upenn.edu/courses/abc/", "parse_status": "parsed"},
        ]
        ledger, _ = build_ledger(sample, [], checked_on="2026-09-27")
        self.assertEqual({row["course_key"] for row in ledger["courses"]}, {row["course_key"] for row in sample})
        self.assertEqual(len(ledger["courses"]), len(sample))
        self.assertTrue({row["status"] for row in ledger["courses"]} <= {
            "found", "searched-no-public-material", "searched-no-book-evidence",
            "source-access-limited", "ambiguous", "not-researched",
        })


if __name__ == "__main__":
    unittest.main()
