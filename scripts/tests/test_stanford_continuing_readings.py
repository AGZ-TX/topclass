import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from scripts.stanford_continuing_readings import PublicClient, discover, parse_course, validate_url, validate_paths, digest


class StanfordContinuingTests(unittest.TestCase):
    def test_discovery_uses_linked_courses_only(self):
        body = '<a href="/courses/liberal-arts-and-sciences/example/20261_ART-11">Art</a><a href="/student/20261_ART-12">Private</a><a href="https://evil.test/courses/arts/example/20261_ART-13">Other</a><a href="/courses/notify-list/20261_ART-11">Notify</a>'
        self.assertEqual(discover(body), ['https://continuingstudies.stanford.edu/courses/liberal-arts-and-sciences/example/20261_ART-11'])

    def test_literal_bibliography_and_distinct_scope(self):
        body = '<h3><span class="code">ARC 118 —</span> Art and Archaeology of Persia</h3><section class="greybox"><h4>Textbooks for this course:</h4><div>(Required) Michael Axworthy, <i>A History of Iran: Empire of the Mind</i> (ISBN 978-0465098767)<br/></div></section>'
        course, books, gaps = parse_course(body, 'https://continuingstudies.stanford.edu/courses/detail/20261_ARC-118')
        self.assertEqual(course['school'], 'Stanford Continuing Studies')
        self.assertEqual(course['source_year'], '2026')
        self.assertEqual(books[0]['authors'], 'Michael Axworthy')
        self.assertEqual(books[0]['isbn'], '978-0465098767')
        self.assertEqual(books[0]['assignment_role'], 'required')
        self.assertEqual(gaps, [])

    def test_wrong_source_code_rejected(self):
        with self.assertRaises(ValueError):
            parse_course('<h3><span class="code">ARC 119 —</span> Title</h3>', 'https://continuingstudies.stanford.edu/courses/detail/20261_ARC-118')

    def test_sitemap_namespace_and_entities(self):
        url = 'https://continuingstudies.stanford.edu/courses/detail/20261_ART-11'
        self.assertEqual(discover('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>' + url + '</loc></url></urlset>'), [url])
        with self.assertRaises(ValueError):
            discover('<?xml version="1.0"?><!DOCTYPE root><root/>')

    def test_compound_unknown_entries_remain_gaps(self):
        body = '<h3><span class="code">ART 11 —</span> Art</h3><section><h4>Textbooks for this course:</h4><div>(Required) A, <i>First</i> and <i>Second</i></div></section>'
        _, books, gaps = parse_course(body, 'https://continuingstudies.stanford.edu/courses/detail/20261_ART-11')
        self.assertEqual(books, [])
        self.assertIn('First', gaps[0])

    def test_instruction_italics_are_not_books_and_choice_is_not_author(self):
        body = '<h3><span class="code">ART 11 —</span> Art</h3><section><h4>Textbooks for this course:</h4><div>See syllabus for details, <i>Students will be assigned to read one of the listed books.</i><br/>(Choice) Author Name, <i>Real Book</i> (ISBN 978-0465098767)</div></section>'
        _, books, gaps = parse_course(body, 'https://continuingstudies.stanford.edu/courses/detail/20261_ART-11')
        self.assertEqual([book['title'] for book in books], ['Real Book'])
        self.assertEqual(books[0]['authors'], 'Author Name')
        self.assertEqual(books[0]['assignment_role'], 'not-stated')
        self.assertIn('Unparsed textbook entry retained', gaps[0])

    def test_cache_integrity_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            url = 'https://continuingstudies.stanford.edu/courses/detail/20261_ART-11'
            entry = {'url': url, 'body': 'literal', 'body_sha256': digest(b'literal'), 'status': 200}
            path = cache / (digest(url.encode()) + '.json')
            path.write_text(json.dumps(entry))
            client = PublicClient(cache, offline=True)
            self.assertEqual(client.fetch(url), entry)
            entry['body'] = 'changed'
            path.write_text(json.dumps(entry))
            with self.assertRaises(ValueError):
                client.fetch(url)

    def test_denial_persistently_stops_new_requests(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            client = PublicClient(cache)
            url = 'https://continuingstudies.stanford.edu/courses/detail/20261_ART-11'
            with patch.object(client.opener, 'open', side_effect=HTTPError(url, 403, 'Forbidden', {}, None)), patch('scripts.stanford_continuing_readings.time.sleep'):
                self.assertTrue(client.fetch(url)['access_denied'])
                with self.assertRaises(ValueError):
                    client.fetch(url.replace('ART-11', 'ART-12'))
            self.assertEqual(client.requests, 1)

    def test_missing_bibliography_is_not_no_book_claim(self):
        course, books, gaps = parse_course('<h3><span class="code">ART 11 —</span> Art</h3>', 'https://continuingstudies.stanford.edu/courses/detail/20261_ART-11')
        self.assertEqual(books, [])
        self.assertIn('not established', gaps[0])

    def test_boundaries(self):
        for url in ['http://continuingstudies.stanford.edu/courses/a/20261_ART-11', 'https://evil.test/', 'https://continuingstudies.stanford.edu/student/1', 'https://continuingstudies.stanford.edu/book.pdf']:
            with self.assertRaises(ValueError):
                validate_url(url)

    def test_output_no_clobber_overlap_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            occupied = root / 'occupied'
            occupied.mkdir()
            (occupied / 'keep').write_text('keep')
            for paths in [(occupied, root / 'out', root / 'cache'), (root / 'out', root / 'out' / 'nested', root / 'cache')]:
                with self.assertRaises(ValueError):
                    validate_paths(*paths)
            (root / 'link').symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                validate_paths(root / 'link' / 'out', root / 'other', root / 'cache')


if __name__ == '__main__':
    unittest.main()
