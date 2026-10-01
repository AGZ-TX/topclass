import unittest

from scripts.dartmouth_orc_materials import build_ledger, extract_materials


def course(key="dartmouth:test 1", description="", **overrides):
    return {
        "course_key": key,
        "course_record_id": "DART:TEST",
        "code": "TEST 1",
        "title": "Test course title",
        "description": description,
        "source_url": "https://dartmouth.smartcatalogiq.com/en/current/orc/example/test-1",
        "source_urls": ["https://dartmouth.smartcatalogiq.com/en/current/orc/example/test-1"],
        "catalog_department": "Test department",
        "career": "undergraduate",
        "catalog_snapshot_date": "2026-09-27",
        "parse_status": "parsed",
        **overrides,
    }


class DartmouthORCMaterialsTests(unittest.TestCase):
    def test_required_text_list_captures_each_named_book_with_course_url(self):
        record = course(description="Required texts will include The Bluest Eye, Sula, and Beloved.")
        materials, _ = extract_materials(record, "2026-09-27")
        self.assertEqual({item["resource_title"] for item in materials}, {"The Bluest Eye", "Sula", "Beloved"})
        self.assertTrue(all(item["recurrence_eligible"] for item in materials))
        self.assertTrue(all(item["source_url"] == record["source_url"] for item in materials))
        self.assertTrue(all(item["evidence_excerpt"] and item["evidence_location"] for item in materials))

    def test_author_title_reading_list_keeps_exact_named_works(self):
        record = course(description="Readings include Chinua Achebe's Things Fall Apart, Naguib Mahfouz's Midaq Alley, and Luandino Vieira's Luanda.")
        materials, _ = extract_materials(record, "2026-09-27")
        self.assertEqual({item["resource_title"] for item in materials}, {"Things Fall Apart", "Midaq Alley", "Luanda"})
        self.assertIn("Chinua Achebe", next(item for item in materials if item["resource_title"] == "Things Fall Apart")["source_title_or_citation"])

    def test_no_textbook_and_unnamed_author_readings_are_not_materials(self):
        no_textbook = course(description="No textbook is required. Readings will be selected from scholarly literature.")
        author_list = course("dartmouth:test 2", "Readings will include texts by Plato, Epicurus, Cicero, and Plutarch.")
        materials, statements = extract_materials(no_textbook, "2026-09-27")
        self.assertEqual(materials, [])
        self.assertTrue(any(item["type"] == "no-textbook statement" for item in statements))
        self.assertTrue(all(not item["recurrence_eligible"] for item in statements))
        author_materials, _ = extract_materials(author_list, "2026-09-27")
        self.assertEqual(author_materials, [])

    def test_possible_examples_remain_distinct_from_assigned_materials(self):
        record = course(description="Texts will include works such as Jane Austen's Emma and Charles Dickens's Oliver Twist.")
        materials, _ = extract_materials(record, "2026-09-27")
        self.assertEqual({item["resource_title"] for item in materials}, {"Emma", "Oliver Twist"})
        self.assertTrue(all(item["type"] == "possible example work" for item in materials))
        self.assertTrue(all(not item["recurrence_eligible"] for item in materials))

    def test_course_media_list_preserves_credits_and_source_excerpt(self):
        record = course(description="Our engagement with two films: Xala (Dir. Ousmane Sembène, 1975); The Battle of Algiers (Dir. Gillo Pontecorvo, 1966).")
        materials, _ = extract_materials(record, "2026-09-27")
        by_title = {item["resource_title"]: item for item in materials}
        self.assertEqual(set(by_title), {"Xala", "The Battle of Algiers"})
        self.assertIn("Ousmane Sembène (1975)", by_title["Xala"]["source_title_or_citation"])
        self.assertIn("The Battle of Algiers", by_title["The Battle of Algiers"]["evidence_excerpt"])

    def test_missing_or_review_pages_are_limited_and_names_are_not_inferred(self):
        accessible = course(description="A course titled Book History.")
        missing = course("dartmouth:test 2", description="", parse_status="source-page-unavailable")
        ledger, manifest = build_ledger([accessible, missing], checked_on="2026-09-27")
        rows = {row["course_key"]: row for row in ledger["courses"]}
        self.assertEqual(rows[accessible["course_key"]]["status"], "searched-no-book-evidence")
        self.assertEqual(rows[accessible["course_key"]]["materials"], [])
        self.assertEqual(rows[missing["course_key"]]["status"], "source-access-limited")
        self.assertEqual(rows[missing["course_key"]]["actual_materials_search_status"], "not-researched")
        self.assertEqual(manifest["course_rows"], 2)

    def test_one_ledger_row_is_created_per_input_identity(self):
        courses = [course(description="Required textbook: Example Handbook."), course("dartmouth:test 2", "Short course description.")]
        ledger, manifest = build_ledger(courses, checked_on="2026-09-27")
        self.assertEqual({row["course_key"] for row in ledger["courses"]}, {record["course_key"] for record in courses})
        self.assertEqual(manifest["unique_course_keys"], 2)
        self.assertTrue(all(row["actual_materials_search_status"] == "not-researched" for row in ledger["courses"]))


if __name__ == "__main__":
    unittest.main()
