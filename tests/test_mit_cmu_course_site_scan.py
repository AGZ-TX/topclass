import sys
import json
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scan_mit_cmu_course_sites as scanner


class MitCmuCourseSiteScanTests(unittest.TestCase):
    def test_material_list_links_keep_titles_and_source_location(self):
        html = """
        <html><head><title>Example Course</title></head><body>
          <h2>Required readings</h2>
          <ul><li><a href="https://doi.org/10.1000/example">An Exact Paper Title</a></li></ul>
        </body></html>
        """
        parser = scanner.MaterialPageParser()
        parser.feed(html)
        page = {"title": parser.title, "blocks": parser.blocks}
        items = scanner.page_resources(page, "https://course.example.edu/")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["exact_source_title"], "An Exact Paper Title")
        self.assertIn("Required readings", items[0]["evidence_location"])

    def test_shared_course_site_requires_code_or_title_match(self):
        rows = [
            {"course_key": "a", "course_code": "79-248", "course_title": "U.S. Constitution & the Presidency"},
            {"course_key": "b", "course_code": "79-245", "course_title": "Capitalism and Individualism in American Culture"},
        ]
        matches, ambiguous = scanner.matching_course_keys("Course 79-248: Required readings", rows)
        self.assertEqual(matches, ["a"])
        self.assertFalse(ambiguous)
        matches, ambiguous = scanner.matching_course_keys("Department Reading List", rows)
        self.assertEqual(matches, [])
        self.assertTrue(ambiguous)

    def test_auth_shortlink_http_and_pdf_urls_are_not_fetched(self):
        self.assertIn("login", scanner.skip_reason("https://canvas.cmu.edu/courses/123").lower())
        self.assertIn("short-link", scanner.skip_reason("https://tinyurl.com/course").lower())
        self.assertIn("http-only", scanner.skip_reason("http://www.cmu.edu/course").lower())
        self.assertIn("binary file", scanner.skip_reason("https://www.cmu.edu/syllabus.pdf").lower())
        self.assertIsNone(scanner.skip_reason("https://www.cs.cmu.edu/~instructor/course/"))

    def test_progress_checkpoint_persists_url_results_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "progress.json"
            pages = [{"source_url": "https://course.example.edu/", "status": "checked"}]
            scanner.write_progress(path, pages, requests_sent=1, eligible_total=2)
            saved = json.loads(path.read_text())
            self.assertEqual(saved["pages"], pages)
            self.assertEqual(saved["requests_sent"], 1)
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_general_course_directory_does_not_attach_other_course_titles(self):
        association = {"course_key": "cmu:05-839:abc", "course_code": "05-839",
                       "course_title": "Interactive Data Science"}
        page = {"source_url": "https://hcii.cmu.edu/academics/courses",
                "title": "Course Descriptions | Human-Computer Interaction Institute",
                "associated_courses": [association], "status": "material-evidence-found",
                "resource_candidates": [{"exact_source_title": "HCI Pro Seminar",
                                         "evidence_location": "Course Descriptions / Required HCI Courses",
                                         "evidence_excerpt": "n/a 05-600 HCI Pro Seminar"}]}
        self.assertFalse(scanner.page_is_course_specific(page, association, 1))
        sanitized = scanner.sanitize_site_results([page])[0]
        self.assertEqual(sanitized["resource_candidates"], [])
        self.assertEqual(sanitized["status"], "checked-no-material-entry")

    def test_generic_library_links_join_the_same_citation_not_a_fake_title(self):
        excerpt = "Author. A real book title, 3rd edition. [CMU Library]"
        page = {"source_url": "https://course.example.edu/", "title": "Course reading list",
                "status": "material-evidence-found", "resource_candidates": [
                    {"exact_source_title": "A real book title", "source_url": "https://books.example/book",
                     "source_urls": ["https://books.example/book"], "evidence_excerpt": excerpt},
                    {"exact_source_title": "CMU Library", "source_url": "https://library.example/record",
                     "source_urls": ["https://library.example/record"], "evidence_excerpt": excerpt},
                ]}
        sanitized = scanner.sanitize_site_results([page])[0]
        self.assertEqual(len(sanitized["resource_candidates"]), 1)
        self.assertIn("https://library.example/record", sanitized["resource_candidates"][0]["source_urls"])

    def test_historical_course_site_term_is_not_claimed_current(self):
        scope = scanner.source_term_context({
            "title": "F23 10-701",
            "source_url": "https://machinelearningcmu.github.io/F23-10701/",
        })
        self.assertEqual(scope["source_term"], "Fall 2023")
        self.assertEqual(scope["catalog_year_applicability"], "historical-or-prior-to-2026-27")

    def test_site_citation_role_comes_from_explicit_page_wording(self):
        page = {"source_url": "https://course.example.edu/", "title": "Example Course",
                "status": "material-evidence-found", "resource_candidates": [{
                    "material_identity_key": "x", "resource_type": "linked reading/resource item",
                    "exact_source_title": "A Paper", "citation": "A Paper",
                    "assignment_role": "not stated", "source_url": "https://doi.org/10.1000/a",
                    "source_urls": ["https://doi.org/10.1000/a"],
                    "evidence_excerpt": "Read before Thursday class: A Paper by A. Author.",
                    "evidence_location": "Example Course / Readings",
                }]}
        result = scanner.sanitize_site_results([page])[0]
        self.assertEqual(result["resource_candidates"][0]["assignment_role"], "assigned pre-class reading")

    def test_assessment_and_pedagogy_links_remain_generic_nonrecurrence_evidence(self):
        page = {"source_url": "https://course.example.edu/", "title": "02-518 Computational Medicine",
                "status": "material-evidence-found", "associated_courses": [{
                    "course_key": "cmu:02-518:test", "course_code": "02-518",
                    "course_title": "Computational Medicine"}],
                "matched_course_keys": ["cmu:02-518:test"], "resource_candidates": [{
                    "exact_source_title": "flipped classroom", "citation": "flipped classroom",
                    "source_url": "https://course.example.edu/", "source_urls": ["https://course.example.edu/"],
                    "listed_destination_url_not_opened": "https://en.wikipedia.org/wiki/Flipped_classroom",
                    "evidence_excerpt": "Surveys and 'One Minute Papers' (ungraded) We use a flipped classroom model of instruction.",
                    "evidence_location": "Computational Medicine / Assessments"}]}
        sanitized = scanner.sanitize_site_results([page])[0]
        self.assertEqual(sanitized["resource_candidates"], [])
        self.assertEqual(sanitized["status"], "checked-no-material-entry")
        evidence = sanitized["excluded_non_material_evidence"][0]
        self.assertFalse(evidence["recurrence_eligible"])
        self.assertIn("One Minute Papers", evidence["evidence_excerpt"])
        self.assertEqual(evidence["listed_destination_url_not_opened"],
                         "https://en.wikipedia.org/wiki/Flipped_classroom")

        row = {"course_key": "cmu:02-518:test", "course_code": "02-518",
               "course_title": "Computational Medicine", "materials": [], "gaps": []}
        enriched = scanner.enrich_ledger({"courses": [row]}, [sanitized], "2026-09-27")
        statement = enriched["courses"][0]["materials"][0]
        self.assertIsNone(statement["exact_source_title"])
        self.assertFalse(statement["recurrence_eligible"])
        self.assertIn("flipped classroom model", statement["evidence_excerpt"])

    def test_named_assigned_readings_remain_recurrence_eligible(self):
        page = {"source_url": "https://course.example.edu/", "title": "05-312 The AI Augmented Designer",
                "status": "material-evidence-found", "resource_candidates": [{
                    "exact_source_title": "Augmenting Human Intellect: A Conceptual Framework",
                    "citation": "Read before class: Augmenting Human Intellect: A Conceptual Framework by Douglas Engelbart.",
                    "source_url": "https://course.example.edu/", "evidence_excerpt":
                        "Read before class: Augmenting Human Intellect: A Conceptual Framework by Douglas Engelbart.",
                    "evidence_location": "Course page / Readings"}]}
        result = scanner.sanitize_site_results([page])[0]
        self.assertEqual(len(result["resource_candidates"]), 1)
        self.assertTrue(result["resource_candidates"][0]["recurrence_eligible"])


if __name__ == "__main__":
    unittest.main()
