import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts import columbia_public_readings as collector


class ColumbiaPublicReadingsTests(unittest.TestCase):
    def test_domain_and_scheme_before_redirect(self):
        for url in ("http://www.columbia.edu/course", "https://columbia.edu.evil.test/course", "https://x:y@columbia.edu/course", "https://columbia.edu:8443/course"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                collector.checked_url(url)
        self.assertEqual(collector.checked_url("https://www.cs.columbia.edu/~faculty/course/"), "https://www.cs.columbia.edu/~faculty/course/")

    def test_catalog_italic_candidates_exclude_prerequisites(self):
        html = '<div class="courseblock"><p class="courseblocktitle">ENGL UN3456 Fiction. 3 points.</p><div class="courseblockdesc"><p>We will read Toni Morrison’s <i>Beloved</i> and examine the novel.</p></div></div><div class="courseblock"><p class="courseblocktitle">ENGL UN3457 Another. 3 points.</p><div class="courseblockdesc"><p>Prerequisite: <i>Fiction</i>.</p></div></div>'
        candidates = collector.catalog_candidates(html)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["books"][0]["title"], "Beloved")
        self.assertEqual(candidates[0]["code"], "ENGL UN3456")

    def test_catalog_closed_description_is_not_prerequisite(self):
        html = '<div class="courseblock"><p class="courseblocktitle">ENGL UN3456 Fiction. 3 points.</p><p class="courseblockdesc"><span class="prereq">Prerequisite: <em>ENGL UN1234</em></span></p><p class="closed">We read the novels <em>Beloved</em> and <em>White Teeth</em>.</p></div>'
        self.assertEqual([item["title"] for item in collector.catalog_candidates(html)[0]["books"]], ["Beloved", "White Teeth"])

    def test_reviewed_fields_must_be_literal(self):
        citation = "Linear Algebra by Smith, second edition. ISBN 9780321796974."
        material = collector.reviewed_material({"title": "Linear Algebra", "authors": "Smith", "edition": "second edition", "isbn": "9780321796974"}, citation)
        self.assertEqual(material["assignment_role"], "not-stated")
        with self.assertRaises(ValueError):
            collector.reviewed_material({"title": "Linear Algebra", "authors": "Jones"}, citation)

    def test_exact_code_and_abbreviation_join(self):
        rows = [{"inventory": "catalog", "course_key": "key", "code": "MATH GU4042", "title": "INTRO MODERN ALGEBRA II"}]
        self.assertEqual(collector.match_courses("MATH GU4042", "Introduction to Modern Algebra II", rows)[0]["match_basis"], "official-code-with-title-variant")
        self.assertEqual(collector.match_courses("MATH W4042", "Introduction to Modern Algebra II", rows), [])
        self.assertEqual(collector.match_courses("MATH GU4042", "Introduction to Modern Analysis II", rows), [])

    def test_ambiguous_catalog_join_stays_unlinked(self):
        rows = [{"inventory": "a", "course_key": "a", "code": "COMS W4995", "title": "TOPICS IN COMPUTER SCIENCE"}, {"inventory": "a", "course_key": "b", "code": "COMS W4995", "title": "Different seminar"}]
        self.assertEqual(collector.match_courses("COMS W4995", "Machine Learning", rows), [])

    def test_no_clobber_and_symlink_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            collector.prepare_output(output)
            (output / "user-file").write_text("preserve")
            with self.assertRaises(ValueError):
                collector.prepare_output(output)
            link = Path(directory) / "link"
            link.symlink_to(output)
            with self.assertRaises(ValueError):
                collector.prepare_output(link)

    def test_access_denial_stops_all_uncached_requests(self):
        import urllib.error
        with tempfile.TemporaryDirectory() as directory:
            fetcher = collector.PublicFetcher(Path(directory))
            fetcher.opener.open = Mock(side_effect=urllib.error.HTTPError("https://www.columbia.edu/a", 403, "Denied", {}, None))
            self.assertEqual(fetcher.fetch("https://www.columbia.edu/a")["status"], "access-stopped")
            self.assertEqual(fetcher.fetch("https://www.columbia.edu/b")["status"], "not-attempted-access-stop")
            fetcher.opener.open.assert_called_once()
            self.assertTrue(collector.PublicFetcher(Path(directory)).stopped)

    def test_pdf_requires_explicit_syllabus_filename(self):
        self.assertTrue(collector.is_syllabus_pdf("https://www.me.columbia.edu/course_syllabi.docx.pdf"))
        self.assertFalse(collector.is_syllabus_pdf("https://www.math.columbia.edu/textbook.pdf"))

    def test_overlapping_cache_rejected_before_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cache"
            output = cache / "output"
            with self.assertRaises(ValueError):
                collector.main(["--cache", str(cache), "--output", str(output), "--offline"])
            self.assertFalse(cache.exists())

    def test_cache_symlinks_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cache"
            cache.symlink_to(Path(directory))
            with self.assertRaises(ValueError):
                collector.PublicFetcher(cache)

    def test_pdf_book_page_boundary_is_checked(self):
        text = "MECE E4100 Mechanics of Fluids\nTextbooks\nFluid Mechanics by Smith\fMECE E4304 Turbomachinery\nTextbooks\nAircraft Engines by Jones"
        self.assertEqual(collector.pdf_citation(text, 1, "Fluid Mechanics"), "Fluid Mechanics by Smith")
        with self.assertRaises(ValueError):
            collector.pdf_citation(text, 1, "Aircraft Engines")

    def test_citation_does_not_inherit_next_book_isbn(self):
        text = 'Textbooks:\n  Author One, “First Book”, Publisher, 2020.\n  Author Two, “Second Book”, ISBN 9780321796974.'
        citation = collector.pdf_citation(text, 1, "First Book")
        self.assertNotIn("Second Book", citation)
        self.assertIsNone(collector.book_metadata("First Book", citation).get("isbn"))

    def test_generic_by_clause_does_not_become_author(self):
        self.assertNotIn("authors", collector.book_metadata("Gorgias", "We read Gorgias followed by Aristotle's Rhetoric."))

    def test_archive_does_not_relabel_unknown_catalog_courses_as_engineering(self):
        evidence = {"evidence": [], "quarantined_evidence": [{"source_url": "https://bulletin.columbia.edu/general-studies/majors-concentrations/english/"}]}
        with self.assertRaises(ValueError):
            collector.archive_inventory(evidence, "archive")

    def test_registry_cannot_take_books_from_following_pdf_course(self):
        fetcher = Mock()
        fetcher.fetch.return_value = {"status": "fetched", "content_type": "application/pdf", "text": "MECE E4100 Mechanics of Fluids\fMECE E4304 Turbomachinery\nAircraft Engines"}
        registry = [{"source_url": "https://www.me.columbia.edu/syllabi.pdf", "code": "MECE E4100", "title": "Mechanics of Fluids", "identity_excerpt": "MECE E4100 Mechanics of Fluids", "header_page": 1, "end_page": 2, "books": [{"title": "Aircraft Engines", "citation": "Aircraft Engines", "physical_page": 2}]}]
        with self.assertRaises(ValueError):
            collector.build_reviewed(registry, fetcher, [])

    def test_registry_cannot_take_books_from_another_html_course(self):
        fetcher = Mock()
        fetcher.fetch.return_value = {"status": "fetched", "content_type": "text/html", "text": '<div class="courseblock"><p class="courseblocktitle">ENGL UN1234 Fiction</p><p class="closed">We read Beloved.</p></div><div class="courseblock"><p class="courseblocktitle">ENGL UN1235 Poetry</p><p class="closed">We read Paradise Lost.</p></div>'}
        registry = [{"source_url": "https://bulletin.columbia.edu/english/", "code": "ENGL UN1234", "title": "Fiction", "identity_excerpt": "ENGL UN1234 Fiction", "books": [{"title": "Paradise Lost", "citation": "We read Paradise Lost."}]}]
        with self.assertRaises(ValueError):
            collector.build_reviewed(registry, fetcher, [])

    def test_book_title_in_course_header_is_not_a_citation(self):
        text = 'MECE E4305 Mechanics and Thermodynamics of Propulsion\nTextbooks:\nHill and Peterson, Mechanics and Thermodynamics of Propulsion, Addison-Wesley, 1992.'
        self.assertEqual(collector.pdf_citation(text, 1, 'Mechanics and Thermodynamics of Propulsion'), 'Hill and Peterson, Mechanics and Thermodynamics of Propulsion, Addison-Wesley, 1992.')

    def test_symlink_parent_and_late_output_clobber_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            alias = root / "alias"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                collector.prepare_output(alias / "output")
            target = root / "result.json"
            collector.exclusive_json(target, {"original": True})
            with self.assertRaises(FileExistsError):
                collector.exclusive_json(target, {"replacement": True})
            self.assertIn('original', target.read_text())


if __name__ == "__main__":
    unittest.main()
