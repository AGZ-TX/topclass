import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from universe_review import main, review_map


def evidence(**values):
    return {"course_citation": "Algorithms", "course_source_url": "https://example.edu/course",
            "assigned_isbn": "", "candidate_isbn": "", "isbn_status": "missing",
            "assignment_role": "not-stated", "current_adoption_verified": False,
            "book_title": "Algorithms", "authors": "Author", "assigned_edition": "3rd"} | values


def course(identifier="a", code="6.001", title="Computing", books=None, school=""):
    return {"id": identifier, "code": code, "title": title, "school": school, "books": books or []}


def book(identifier="b", rows=None):
    return {"id": identifier, "title": "Algorithms", "evidence": rows or [evidence()]}


def universe(courses, **scope):
    return {"format": "topclass-university-courses-books-v1", "scope": {"with_books_only": False} | scope,
            "universities": [{"id": "mit", "name": "MIT", "courses": courses}]}


class UniverseReviewTests(unittest.TestCase):
    def test_gaps_use_all_courses_and_do_not_mutate_sources(self):
        payload = universe([course(books=[book()]), course("empty", "2.001")])
        before = copy.deepcopy(payload)
        result = review_map(payload)
        self.assertEqual(result["universities"][0]["courses_without_books"], 1)
        self.assertEqual(result["universities"][0]["course_book_links"], 1)
        self.assertEqual(result["summary"]["missing_assigned_isbn_links"], 1)
        self.assertEqual(result["summary"]["role_unstated_links"], 1)
        self.assertEqual(result["summary"]["current_adoption_unverified_links"], 1)
        gap = next(item for item in result["issues"] if item["kind"] == "course_without_book_evidence")
        self.assertEqual(gap["course_id"], "empty")
        self.assertEqual(payload, before)

    def test_with_books_filter_cannot_establish_missing_courses(self):
        result = review_map(universe([course(books=[book()])], with_books_only=True))
        self.assertIsNone(result["universities"][0]["courses_without_books"])
        self.assertFalse(result["scope"]["saved_course_denominator_available"])

    def test_summary_export_is_rejected(self):
        with self.assertRaises(ValueError):
            review_map({"universities": [{"name": "MIT", "summary": {"courses": 100}}]})

    def test_wrong_input_format_is_rejected(self):
        payload = universe([course()])
        payload["format"] = "unrelated-format"
        with self.assertRaises(ValueError):
            review_map(payload)

    def test_empty_map_has_explicit_zero_counts(self):
        payload = universe([])
        payload["universities"] = []
        result = review_map(payload)
        for field in ("universities", "courses", "courses_with_books", "course_book_links", "missing_assigned_isbn_links"):
            self.assertEqual(result["summary"][field], 0)

    def test_missing_scope_does_not_invent_a_saved_denominator(self):
        payload = universe([course()])
        payload.pop("scope")
        self.assertIsNone(review_map(payload)["summary"]["courses_without_books"])

    def test_library_candidates_do_not_fill_assigned_isbn_gaps(self):
        value = book(rows=[evidence(candidate_isbn="9780262033848", isbn_origin="library-bibliography")])
        result = review_map(universe([course(books=[value])]))
        self.assertEqual(result["summary"]["missing_assigned_isbn_links"], 1)
        self.assertEqual(result["summary"]["candidate_only_links"], 1)

    def test_verified_adoption_and_known_role_remove_their_gaps(self):
        value = book(rows=[evidence(assigned_isbn="9780262033848", assignment_role="required",
                                   current_adoption_verified=True)])
        result = review_map(universe([course(books=[value])]))
        self.assertEqual(result["summary"]["role_unstated_links"], 0)
        self.assertEqual(result["summary"]["current_adoption_unverified_links"], 0)

    def test_role_uncertainty_is_not_erased_by_one_known_version(self):
        value = book(rows=[evidence(), evidence(assignment_role="required")])
        result = review_map(universe([course(books=[value])]))
        self.assertEqual(result["summary"]["role_unstated_links"], 1)

    def test_invalid_source_isbn_and_false_string_flags(self):
        value = book(rows=[evidence(isbn_status="invalid-course-source-isbn", current_adoption_verified="False")])
        result = review_map(universe([course(books=[value])]))
        self.assertEqual(result["summary"]["invalid_source_isbn_links"], 1)
        self.assertEqual(result["summary"]["current_adoption_unverified_links"], 1)

    def test_course_variants_are_review_candidates_not_errors(self):
        result = review_map(universe([course(), course("b", title="History", school="Arts")]))
        issue = next(item for item in result["issues"] if item["kind"] == "course_identity_variants")
        self.assertEqual(issue["severity"], "review")
        self.assertEqual(issue["course_ids"], ["a", "b"])

    def test_unknown_course_codes_are_not_identity_variants(self):
        for code in ("Unknown", "N/A", "NA", "no code listed", "unresolved", "not stated", ""):
            result = review_map(universe([course(code=code), course("b", code=code, title="History")]))
            with self.subTest(code=code):
                self.assertNotIn("course_identity_variants", result["summary"]["issues_by_kind"])

    def test_shared_isbn_conflicts_ignore_missing_metadata(self):
        one = book(rows=[evidence(assigned_isbn="9780262033848")])
        two = book("b2", [evidence(assigned_isbn="9780262033848", book_title="Other", authors="Other")])
        three = book("b3", [evidence(assigned_isbn="9780262033848", book_title="", authors="", assigned_edition="")])
        result = review_map(universe([course(books=[one, two, three])]))
        issue = next(item for item in result["issues"] if item["kind"] == "isbn_metadata_conflict")
        self.assertEqual(issue["isbn"], "9780262033848")
        self.assertEqual(issue["conflicting_fields"], ["authors", "title"])

    def test_matched_publisher_isbn_is_reviewed_without_becoming_assigned(self):
        isbn = "9780262033848"
        one = book(rows=[evidence(assigned_isbn=isbn)])
        two = book("b2", [evidence(matched_isbn=isbn, isbn_status="publisher-edition-matched",
                                   publisher_edition="Fourth Edition", book_title="Other Book",
                                   assigned_edition="")])
        result = review_map(universe([course(books=[one, two])]))
        self.assertEqual(result["summary"]["missing_assigned_isbn_links"], 1)
        issue = next(item for item in result["issues"] if item["kind"] == "isbn_metadata_conflict")
        self.assertEqual(issue["conflicting_fields"], ["edition", "title"])

    def test_equivalent_editions_and_unknown_placeholders_do_not_conflict(self):
        isbn = "9780262033848"
        rows = [evidence(assigned_isbn=isbn, assigned_edition="3rd"),
                evidence(assigned_isbn=isbn, assigned_edition="Third Edition"),
                evidence(assigned_isbn=isbn, assigned_edition="NA", authors="N/A"),
                evidence(assigned_isbn=isbn, assigned_edition="Unknown", authors="not stated")]
        result = review_map(universe([course(books=[book(rows=rows)])]))
        self.assertNotIn("isbn_metadata_conflict", result["summary"]["issues_by_kind"])

    def test_actual_abbreviated_edition_spellings_are_equivalent(self):
        rows = [evidence(assigned_isbn="9780521281508", assigned_edition=value)
                for value in ("4th ed.", "4th edition", "Fourth Edition", "4")]
        result = review_map(universe([course(books=[book(rows=rows)])]))
        self.assertNotIn("isbn_metadata_conflict", result["summary"]["issues_by_kind"])

    def test_supported_structured_title_matches_plain_title_without_erasing_source(self):
        isbn = "9780743477567"
        raw = "The Merchant of Venice / Shakespeare / ISBN 9780743477567"
        rows = [evidence(assigned_isbn=isbn, book_title="The Merchant of Venice", authors="Shakespeare"),
                evidence(assigned_isbn=isbn, book_title=raw, authors="Shakespeare", isbn_origin="course-citation")]
        result = review_map(universe([course(books=[book(rows=rows)])]))
        self.assertNotIn("isbn_metadata_conflict", result["summary"]["issues_by_kind"])
        rows[1]["authors"] = "Other Author"
        result = review_map(universe([course(books=[book(rows=rows)])]))
        issue = next(item for item in result["issues"] if item["kind"] == "isbn_metadata_conflict")
        self.assertIn("title", issue["conflicting_fields"])
        self.assertTrue(any(item["source_title"] == raw for item in issue["evidence"]))

    def test_course_variant_source_urls_include_ledger_nested_paths(self):
        one = course()
        one["source_records"] = [{"sources": [{"source_url": "https://example.edu/one"}],
            "source_records": [{"source_urls": ["https://example.edu/two"]}],
            "source_evidence_rows": [{"sources": [{"source_url": "https://example.edu/three"}]}]}]
        result = review_map(universe([one, course("b", title="History")]))
        issue = next(item for item in result["issues"] if item["kind"] == "course_identity_variants")
        self.assertEqual(issue["source_urls"], ["https://example.edu/one", "https://example.edu/three", "https://example.edu/two"])

    def test_same_citation_across_book_variants_is_visible(self):
        result = review_map(universe([course(books=[book("a"), book("b")])]))
        issue = next(item for item in result["issues"] if item["kind"] == "citation_book_variants")
        self.assertEqual(issue["book_ids"], ["a", "b"])
        self.assertEqual(issue["source_urls"], ["https://example.edu/course"])

    def test_order_does_not_change_report(self):
        a = course("a", books=[book("a"), book("b")])
        b = course("b", title="Other")
        self.assertEqual(review_map(universe([a, b])), review_map(universe([b, a])))

    def test_cli_writes_json_and_refuses_clobber(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            target = Path(folder) / "review.json"
            source.write_text(json.dumps(universe([course()])))
            self.assertEqual(main(["--input", str(source), "--out", str(target)]), 0)
            self.assertEqual(json.loads(target.read_text())["summary"]["courses"], 1)
            with self.assertRaises(FileExistsError):
                main(["--input", str(source), "--out", str(target)])


if __name__ == "__main__":
    unittest.main()
