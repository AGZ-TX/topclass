import unittest

from scripts.harvard_materials import build_ledger, extract_materials


def course(course_key="harvard:FAS:TEST 1:abc", description="", **fields):
    return {
        "course_key": course_key,
        "course_record_id": "HARVARD:TEST",
        "code": "TEST 1",
        "title": "Test course",
        "description": description,
        "source_url": "https://my.harvard.edu/course/TEST1/2026-Fall/Full-Term/001",
        "source_urls": ["https://my.harvard.edu/course/TEST1/2026-Fall/Full-Term/001"],
        "syllabus_explorer_url": "https://syllabus.harvard.edu/?course_id=1",
        "catalog_term_labels": ["2026 Fall"],
        **fields,
    }


class HarvardMaterialsTests(unittest.TestCase):
    def test_required_textbook_is_captured_as_a_recurrence_eligible_resource(self):
        record = course(description="Required textbook: Alif Baa (with multimedia), 3rd edition.")
        materials, _ = extract_materials(record, "2026-09-27")
        self.assertEqual(len(materials), 1)
        self.assertEqual(materials[0]["resource_title"], "Alif Baa (with multimedia), 3rd edition")
        self.assertEqual(materials[0]["type"], "textbook")
        self.assertTrue(materials[0]["recurrence_eligible"])
        self.assertEqual(materials[0]["source_url"], record["source_url"])
        self.assertIn("Required textbook", materials[0]["evidence_excerpt"])

    def test_no_textbook_and_unnamed_reading_statements_are_not_resources(self):
        record = course(description="No textbook is required. Readings will be selected from the scholarly literature.")
        materials, statements = extract_materials(record, "2026-09-27")
        self.assertEqual(materials, [])
        self.assertTrue(any(item["type"] == "no-textbook statement" for item in statements))
        self.assertTrue(any(item["type"] == "unnamed reading statement" for item in statements))
        self.assertTrue(all(not item["recurrence_eligible"] for item in statements))

    def test_quoted_concept_and_author_only_lists_do_not_become_book_candidates(self):
        concept = course(description='The course studies the “science of democracy” as a broad concept.')
        authors = course("harvard:FAS:TEST 2:def", description="Readings include texts by Sigmund Freud, Simone de Beauvoir, and Michel Foucault.")
        self.assertEqual(extract_materials(concept, "2026-09-27")[0], [])
        self.assertEqual(extract_materials(authors, "2026-09-27")[0], [])

    def test_explicit_work_lists_and_possible_examples_keep_assignment_strength(self):
        record = course(description="Readings include but are not limited to Native Son, Black Boy, and The Outsider.")
        materials, _ = extract_materials(record, "2026-09-27")
        self.assertEqual({item["resource_title"] for item in materials}, {"Native Son", "Black Boy", "The Outsider"})
        self.assertTrue(all(item["recurrence_eligible"] for item in materials))

        examples = course("harvard:FAS:TEST 3:ghi", description="Readings include plays; examples may include The Lost Princess and The Dark Night of the Soul.")
        example_materials, _ = extract_materials(examples, "2026-09-27")
        self.assertEqual({item["resource_title"] for item in example_materials}, {"The Lost Princess", "The Dark Night of the Soul"})
        self.assertTrue(all(item["type"] == "possible example work" for item in example_materials))
        self.assertTrue(all(not item["recurrence_eligible"] for item in example_materials))

    def test_partial_descriptions_and_restricted_syllabus_access_are_explicit(self):
        partial = course(description="Required textbooks: (1) Alif Baa (with multimedia), 3rd edition. (2) Al-Kitaab fii…")
        no_description = course("harvard:FAS:TEST 4:jkl", description="")
        ledger, manifest = build_ledger([partial, no_description], checked_on="2026-09-27")
        partial_row, missing_row = ledger["courses"]
        self.assertEqual(partial_row["status"], "found")
        self.assertEqual(len(partial_row["materials"]), 1)
        self.assertTrue(any(item["type"] == "partial textbook-list entry" for item in partial_row["catalog_statements"]))
        self.assertEqual(missing_row["status"], "source-access-limited")
        self.assertEqual(manifest["actual_syllabus_or_bookstore_source_limited_rows"], 2)
        self.assertIn("HTTP 401", missing_row["actual_materials_search_note"])
        self.assertEqual(missing_row["actual_materials_search_status"], "source-access-limited")

    def test_one_status_row_is_created_for_each_course_key(self):
        courses = [course(description="Named text: The Odyssey."), course("harvard:FAS:TEST 2:def", description="Short description.")]
        ledger, manifest = build_ledger(courses, checked_on="2026-09-27")
        self.assertEqual({row["course_key"] for row in ledger["courses"]}, {row["course_key"] for row in courses})
        self.assertEqual(manifest["course_rows"], 2)
        self.assertTrue(all(row["actual_materials_search_status"] == "source-access-limited" for row in ledger["courses"]))


if __name__ == "__main__":
    unittest.main()
