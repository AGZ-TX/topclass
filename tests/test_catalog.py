import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from catalog import recurrence


def fixture():
    return {
        "metadata": {"release": "test"},
        "courses": [
            {"course_id": "C001", "school": "A", "course_code": "CS 101", "title": "Intro"},
            {"course_id": "C002", "school": "B", "course_code": "CS 201", "title": "Systems"},
        ],
        "books": [
            {"book_id": "B001", "work_id": "W001", "title": "Shared Book", "authors": "A. Author",
             "course_ids": ["C001"], "assignment_category": "Required", "assigned_edition": "2nd ed.",
             "source_url": "https://example.edu/a"},
            {"book_id": "B002", "work_id": "W001", "title": "Shared Book", "authors": "A. Author",
             "course_ids": ["C001", "C002"], "assignment_category": "Optional / recommended",
             "assigned_edition": "3rd ed.", "source_url": "https://example.edu/b"},
            {"book_id": "B003", "work_id": "W002", "title": "Different Book", "authors": "B. Author",
             "course_ids": ["C002"], "assignment_category": "Required", "assigned_edition": "1st ed.",
             "source_url": "https://example.edu/c"},
        ],
        "reading_map": [
            {"topic": "Databases", "course_ids": "C001", "source_url": "https://example.edu/r1"},
            {"topic": " databases ", "course_ids": "C002", "source_url": "https://example.edu/r2"},
        ],
    }


class RecurrenceTests(unittest.TestCase):
    def test_counts_distinct_courses_separately_from_reference_rows(self):
        shared = recurrence(fixture())["repeated_works"][0]
        self.assertEqual(shared["reference_records"], 2)
        self.assertEqual(shared["distinct_course_records"], 2)
        self.assertEqual(shared["same_course_overlap_candidates"], ["C001"])

    def test_same_course_across_terms_is_not_reported_as_same_offering_overlap(self):
        data = fixture()
        data["courses"].append({
            "course_id": "C003", "school": "A", "course_code": "CS 101", "title": "Intro"
        })
        data["books"][1]["course_ids"] = ["C003"]
        shared = recurrence(data)["repeated_works"][0]
        self.assertEqual(shared["distinct_course_identities"], 1)
        self.assertEqual(shared["same_course_overlap_candidates"], [])
        self.assertEqual(shared["recurrence_kind"], "same_course_across_catalog_records")

    def test_keeps_edition_strings_separate(self):
        shared = recurrence(fixture())["repeated_works"][0]
        self.assertEqual({row["edition"] for row in shared["edition_strings"]}, {"2nd ed.", "3rd ed."})

    def test_canonicalizes_valid_isbn_10_and_isbn_13(self):
        data = fixture()
        data["books"][0].update(isbn="0-13-110362-8", isbn_validation="Valid ISBN-10 checksum")
        data["books"][1].update(isbn="9780131103627", isbn_validation="Valid ISBN-13 checksum")
        shared = recurrence(data)["repeated_works"][0]
        candidate = shared["same_isbn_candidates"][0]
        self.assertEqual(candidate["isbn"], "9780131103627")
        self.assertEqual(candidate["reference_ids"], ["B001", "B002"])
        self.assertIn("do not establish", candidate["status"])

    def test_topic_matching_is_exact_after_case_and_whitespace_normalization(self):
        report = recurrence(fixture())
        self.assertEqual(report["repeated_reading_topics"][0]["topic"], "Databases")
        self.assertFalse(report["knowledge_corpus_processed"])


if __name__ == "__main__":
    unittest.main()
