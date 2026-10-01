import json
import hashlib
import io
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mit_ocw_readings import AccessLimit, CachedClient, build_record, discover_candidates, discover_links, main, parse_page


def html(body, code="18.100B", title="Real Analysis"):
    return f'<span class="course-number-term-detail">{code} | Spring 2025</span><a class="text-capitalize m-0 text-white">{title}</a><main id="course-content-section">{body}</main>'


class MitOcwReadingsTests(unittest.TestCase):
    def test_sitemap_discovers_latest_matching_sources_without_department_quota(self):
        sitemap = '<sitemapindex><sitemap><loc>https://ocw.mit.edu/courses/18-100b-analysis-spring-2020/sitemap.xml</loc></sitemap><sitemap><loc>https://ocw.mit.edu/courses/18-100b-analysis-spring-2025/sitemap.xml</loc></sitemap><sitemap><loc>https://ocw.mit.edu/courses/21h-001-history-fall-2010/sitemap.xml</loc></sitemap></sitemapindex>'
        courses = [{"code": "18.100B", "title": "Real Analysis", "course_key": "mit:one"}, {"code": "21H.001", "title": "History", "course_key": "mit:two"}]
        candidates = discover_candidates(sitemap, courses)
        self.assertEqual(len(candidates), 2)
        self.assertEqual(candidates[0]["year"], 2025)

    def test_sitemap_maps_only_verified_active_eecs_conversion(self):
        sitemap = '<sitemapindex><sitemap><loc>https://ocw.mit.edu/courses/6-006-algorithms-fall-2020/sitemap.xml</loc></sitemap></sitemapindex>'
        courses = [{"code": "6.1210", "title": "Introduction to Algorithms", "course_key": "mit:one"}]
        mappings = [{"oldnum": "6.006", "newnum": "6.1210", "title": "Introduction to Algorithms", "removed": False}]
        candidate = discover_candidates(sitemap, courses, mappings)[0]
        self.assertEqual(candidate["source_course_code"], "6.006")
        mappings[0]["removed"] = True
        self.assertEqual(discover_candidates(sitemap, courses, mappings), [])

    def test_extracts_book_without_isbn_but_not_journal(self):
        page = parse_page(html('<h2>Textbooks</h2><p>Rudin, Walter. <em>Principles of Mathematical Analysis</em>. McGraw-Hill, 1976.</p><p>Smith. “A paper.” <em>Science</em> 21 (2010): 12–20.</p>'))
        self.assertEqual([item["title"] for item in page["materials"]], ["Principles of Mathematical Analysis"])
        self.assertIsNone(page["materials"][0]["isbn"])
        self.assertEqual(page["materials"][0]["authors"], "Rudin, Walter")

    def test_keeps_invalid_source_isbn_and_stated_edition(self):
        page = parse_page(html('<h2>Required Textbook</h2><p>Rudin, Walter. <em>Analysis</em>. 3rd edition. 1976. ISBN: 978113881031.</p>'))
        item = page["materials"][0]
        self.assertIsNone(item["isbn"])
        self.assertIn("978113881031", item["citation"])
        self.assertEqual(item["edition"], "3rd edition")
        self.assertEqual(item["assignment_role"], "required")

    def test_malformed_edition_token_remains_in_citation(self):
        page = parse_page(html('<h2>Books</h2><p>Smith. <em>A Book</em>. 2nd edition_._ Springer, 2010.</p>'))
        self.assertIsNone(page["materials"][0]["edition"])
        self.assertIn('2nd edition_._', page["materials"][0]["citation"])

    def test_negation_does_not_imply_required(self):
        page = parse_page(html('<h2>No textbook is required</h2><p>Jones. <em>Analysis</em>. Springer, 2010.</p>'))
        self.assertEqual(page["materials"][0]["assignment_role"], "not-stated")

    def test_local_optional_role_overrides_required_heading(self):
        page = parse_page(html('<h2>Required Textbook</h2><p>Optional: Smith. <em>A Book</em>. Springer, 2000.</p>'))
        self.assertEqual(page["materials"][0]["assignment_role"], "optional")
        self.assertEqual(page["materials"][0]["role_evidence"], "Optional")

    def test_local_negation_prevents_heading_role(self):
        page = parse_page(html('<h2>Required Textbook</h2><p>This book is not required: Smith. <em>A Book</em>. Springer, 2000.</p>'))
        self.assertEqual(page["materials"][0]["assignment_role"], "not-stated")

    def test_local_contracted_negation_prevents_heading_role(self):
        page = parse_page(html('<h2>Required Textbook</h2><p>This book isn’t required: Smith. <em>A Book</em>. Springer, 2000.</p>'))
        self.assertEqual(page["materials"][0]["assignment_role"], "not-stated")

    def test_role_word_in_book_title_is_not_assignment_evidence(self):
        page = parse_page(html('<h2>Books</h2><p>Smith. <em>Required Reading</em>. Springer, 2000.</p>'))
        self.assertEqual(page["materials"][0]["assignment_role"], "not-stated")

    def test_role_word_in_publisher_or_author_is_not_assignment_evidence(self):
        for citation in ('Optional, Jane. <em>A Book</em>. Springer, 2000.', 'Smith. <em>A Book</em>. Required Press, 2000.'):
            page = parse_page(html('<h2>Books</h2><p>' + citation + '</p>'))
            self.assertEqual(page["materials"][0]["assignment_role"], "not-stated")

    def test_deduplicates_nested_list_and_repeated_citation(self):
        citation = 'Rudin. <em>Analysis</em>. Springer, 2010.'
        page = parse_page(html(f'<h2>Books</h2><ul><li><p>{citation}</p></li><li>{citation}</li></ul>'))
        self.assertEqual(len(page["materials"]), 1)

    def test_repeated_chapter_citations_do_not_inflate_book_mentions(self):
        page = parse_page(html('<h2>Readings</h2><p>Smith. <em>A Book</em>. Springer, 2000. Chapter 1.</p><p>Smith. <em>A Book</em>. Springer, 2000. Chapter 2.</p>'))
        self.assertEqual(len(page["materials"]), 1)
        self.assertIn('Chapter 2', page["materials"][0]["additional_citations"][0])

    def test_keeps_book_container_not_quoted_chapter(self):
        page = parse_page(html('<h2>Readings</h2><p>Smith. “A chapter.” In <em>A Book</em>. Harvard University Press, 2000, pp. 21–30.</p>'))
        self.assertEqual(page["materials"][0]["title"], "A Book")
        self.assertIsNone(page["materials"][0]["authors"])

    def test_ambiguous_multiple_titles_are_not_invented_books(self):
        page = parse_page(html('<h2>Books</h2><p><em>First</em> and <em>Second</em>. 2000.</p>'))
        self.assertEqual(page["materials"], [])
        self.assertEqual(page["unparsed_bibliographic_entries"], 1)

    def test_reads_book_from_table_cell(self):
        page = parse_page(html('<h2>Reading List</h2><table><tr><td>1</td><td>Smith. <i>A Book</i>. Princeton University Press, 2000.</td></tr></table>'))
        self.assertEqual(page["materials"][0]["title"], "A Book")

    def test_discovery_follows_only_same_course_reading_html(self):
        root = 'https://ocw.mit.edu/courses/18-100b-real-analysis-spring-2025/'
        document = html('<a href="../readings/">Readings</a><a href="../assignments/">Assignments</a><a href="https://example.com/book.pdf">Textbook</a><a href="/courses/other/pages/readings/">Readings</a>')
        self.assertEqual(discover_links(document, root + 'pages/syllabus/', root), [root + 'pages/readings/'])

    def test_course_title_mismatch_is_quarantined(self):
        candidate = {"url": "https://ocw.mit.edu/courses/test", "year": 2025,
                     "row": {"code": "18.100B", "title": "Other Course", "course_key": "mit:one"}}
        page = parse_page(html('<h2>Books</h2><p>Smith. <em>A Book</em>. Springer, 2000.</p>'))
        record = build_record(candidate, candidate["url"] + '/pages/syllabus/', page)
        self.assertEqual(record["matches"], [])

    def test_added_advanced_qualifier_is_not_a_stylistic_title_variant(self):
        candidate = {"url": "https://ocw.mit.edu/courses/test", "year": 2025,
                     "row": {"code": "18.100B", "title": "Real Analysis", "course_key": "mit:one"}}
        page = parse_page(html('<h2>Books</h2><p>Smith. <em>A Book</em>. Springer, 2000.</p>', title="Advanced Real Analysis"))
        self.assertEqual(build_record(candidate, candidate["url"], page)["matches"], [])

    def test_introductory_prefix_is_only_stylistic_variant(self):
        candidate = {"url": "https://ocw.mit.edu/courses/test", "year": 2025,
                     "row": {"code": "7.012", "title": "Introductory Biology", "course_key": "mit:one"}}
        page = parse_page(html('<h2>Books</h2><p>Smith. <em>A Book</em>. Springer, 2000.</p>', code="7.012", title="Introduction to Biology"))
        self.assertEqual(build_record(candidate, candidate["url"], page)["matches"][0]["match_basis"], "official-code-with-title-variant")

    def test_source_identity_is_required(self):
        self.assertRaises(ValueError, parse_page, '<main id="course-content-section"><p>A book</p></main>')

    def test_official_eecs_renumbering_requires_both_codes_and_title(self):
        candidate = {"url": "https://ocw.mit.edu/courses/test", "year": 2020,
                     "row": {"code": "6.1210", "title": "Introduction to Algorithms", "course_key": "mit:one"},
                     "source_course_code": "6.006", "mapping_title": "Introduction to Algorithms",
                     "identity_mapping_source": {"source_url": "https://eecsis.mit.edu/numbering.html", "evidence_excerpt": "6.1210 [6.006] Introduction to Algorithms"}}
        page = parse_page(html('<h2>Books</h2><p>Smith. <em>A Book</em>. Springer, 2000.</p>', code="6.006", title="Introduction to Algorithms"))
        record = build_record(candidate, candidate["url"] + '/pages/syllabus/', page)
        self.assertEqual(record["matches"][0]["match_basis"], "official-renumbering")
        candidate["identity_mapping_source"]["evidence_excerpt"] = "6.1210 Introduction to Algorithms"
        self.assertEqual(build_record(candidate, candidate["url"], page)["matches"], [])

    def test_resume_does_not_refetch_and_bounds_response(self):
        calls = []
        def fetch(url):
            calls.append(url)
            return b'cached body'
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=fetch)
            self.assertEqual(client.get('https://ocw.mit.edu/example'), b'cached body')
            self.assertEqual(client.get('https://ocw.mit.edu/example'), b'cached body')
            self.assertEqual(len(calls), 1)

    def test_resume_preserves_access_limit_before_new_requests(self):
        calls = []
        def fetch(url):
            calls.append(url)
            raise urllib.error.HTTPError(url, 403, "Denied", None, None)
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=fetch)
            self.assertRaises(AccessLimit, client.get, 'https://ocw.mit.edu/denied')
            resumed = CachedClient(Path(folder), delay=0, fetcher=fetch)
            self.assertRaises(AccessLimit, resumed.get, 'https://ocw.mit.edu/another')
            self.assertRaises(AccessLimit, resumed.get, 'https://ocw.mit.edu/denied')
            self.assertEqual(len(calls), 1)

    def test_live_unauthorized_response_stops_requests_across_resume(self):
        calls = []
        def fetch(url):
            calls.append(url)
            raise urllib.error.HTTPError(url, 401, "Unauthorized", None, None)
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=fetch)
            self.assertRaises(AccessLimit, client.get, 'https://ocw.mit.edu/unauthorized')
            self.assertEqual(json.loads(client.stop_path.read_text())["status"], 401)
            resumed = CachedClient(Path(folder), delay=0, fetcher=fetch)
            self.assertRaises(AccessLimit, resumed.get, 'https://ocw.mit.edu/another')
            self.assertEqual(len(calls), 1)

    def test_cached_unauthorized_response_creates_persistent_global_stop(self):
        calls = []
        with tempfile.TemporaryDirectory() as folder:
            url = 'https://ocw.mit.edu/unauthorized'
            path = Path(folder) / (hashlib.sha256(url.encode()).hexdigest() + '.json')
            path.write_text(json.dumps({"url": url, "error": 401}))
            client = CachedClient(Path(folder), delay=0, fetcher=lambda requested: calls.append(requested))
            self.assertRaises(AccessLimit, client.get, url)
            self.assertEqual(json.loads(client.stop_path.read_text())["status"], 401)
            resumed = CachedClient(Path(folder), delay=0, fetcher=lambda requested: calls.append(requested))
            self.assertRaises(AccessLimit, resumed.get, 'https://ocw.mit.edu/another')
            self.assertEqual(calls, [])

    def test_non_https_or_userinfo_urls_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=lambda url: b'unexpected')
            for url in ('http://ocw.mit.edu/course/', 'https://user@ocw.mit.edu/course/', 'https://ocw.mit.edu:8443/course/'):
                self.assertRaises(ValueError, client.get, url)

    def test_cache_results_for_old_candidate_scope_are_not_published(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cache, out = root / 'cache', root / 'out'
            cache.mkdir()
            (root / 'candidates.json').write_text('[]')
            (cache / 'results.json').write_text(json.dumps({'stale-version': {'evidence': [], 'outcomes': []}}))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(['--candidates', str(root / 'candidates.json'), '--cache', str(cache), '--out', str(out)]), 0)
            manifest = json.loads((out / 'manifest.json').read_text())
            self.assertEqual(manifest['completed_candidates'], 0)
            self.assertEqual(manifest['source_pages'], 0)

    def test_populated_output_is_rejected_before_cache_or_requests(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out, cache = root / 'out', root / 'cache'
            out.mkdir()
            (out / 'manifest.json').write_text('authored data')
            (root / 'candidates.json').write_text('[]')
            with patch('mit_ocw_readings.CachedClient') as client:
                self.assertRaises(ValueError, main, ['--candidates', str(root / 'candidates.json'), '--cache', str(cache), '--out', str(out)])
                client.assert_not_called()
            self.assertFalse(cache.exists())
            self.assertEqual((out / 'manifest.json').read_text(), 'authored data')

    def test_output_symlink_is_rejected_even_when_target_is_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target, cache, out = root / 'target', root / 'cache', root / 'out'
            target.mkdir()
            out.symlink_to(target, target_is_directory=True)
            (root / 'candidates.json').write_text('[]')
            self.assertRaises(ValueError, main, ['--candidates', str(root / 'candidates.json'), '--cache', str(cache), '--out', str(out)])
            self.assertFalse(cache.exists())
            self.assertEqual(list(target.iterdir()), [])

    def test_cache_must_be_separate_from_fresh_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'candidates.json').write_text('[]')
            for cache in (root / 'out', root / 'out' / 'cache'):
                self.assertRaises(ValueError, main, ['--candidates', str(root / 'candidates.json'), '--cache', str(cache), '--out', str(root / 'out')])


if __name__ == "__main__":
    unittest.main()
