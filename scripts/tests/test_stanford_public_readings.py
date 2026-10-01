import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.stanford_public_readings import PublicClient, build_indexed, build_record, exclusive_json, main, parse_books, validate_url


class StanfordReadingsTests(unittest.TestCase):
    def indexed_source(self, **changes):
        source = {'code': 'MATH120', 'title': 'Modern Algebra', 'year': '2008', 'identity': 'MATH 120 Modern Algebra 2008', 'url': 'https://math.stanford.edu/course/', 'books': [{'title': 'Algebra', 'citation': 'Algebra'}]}
        source.update(changes)
        return {'sources': [source]}

    def test_indexed_exact_target(self):
        records, archives = build_indexed(self.indexed_source(), [{'code': 'MATH120', 'title': 'Modern Algebra', 'course_key': 'stanford:one'}])
        self.assertEqual([], archives)
        self.assertEqual('stanford:one', records[0]['matches'][0]['course_key'])
        self.assertEqual('indexed-only; live page not verified', records[0]['source_verification_status'])
        self.assertFalse(records[0]['acquisition_provenance']['live_content_verified'])

    def test_historical_title_drift_creates_separate_identity(self):
        records, archives = build_indexed(self.indexed_source(), [{'code': 'MATH120', 'title': 'Groups and Rings', 'course_key': 'stanford:one'}])
        self.assertEqual('2008', archives[0]['source_year'])
        self.assertNotEqual('stanford:one', records[0]['matches'][0]['course_key'])

    def test_undated_title_drift_not_counted(self):
        self.assertEqual(([], []), build_indexed(self.indexed_source(year='undated'), []))

    def test_identity_requires_literal_code_title_and_year(self):
        for changes in [{'identity': 'MATH 121 Modern Algebra 2008'}, {'identity': 'MATH120 Other Course 2008'}, {'year': '2009'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                build_indexed(self.indexed_source(**changes), [])

    def test_indexed_metadata_cannot_add_inferred_author(self):
        with self.assertRaises(ValueError):
            build_indexed(self.indexed_source(books=[{'title': 'Algebra', 'authors': 'Guessed Author', 'citation': 'Algebra'}]), [])

    def test_indexed_source_requires_official_https(self):
        for url in ['http://math.stanford.edu/course/', 'https://stanford.edu.evil.test/course/']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                build_indexed(self.indexed_source(url=url), [])

    def test_indexed_empty_books_rejected(self):
        with self.assertRaises(ValueError):
            build_indexed(self.indexed_source(books=[]), [])

    def test_indexed_duplicate_identity_rejected(self):
        observation = self.indexed_source()
        observation['sources'] *= 2
        with self.assertRaises(ValueError):
            build_indexed(observation, [])

    def test_indexed_false_assignment_role_rejected(self):
        for citation in ['Algebra', 'No required textbook: Algebra']:
            with self.subTest(citation=citation), self.assertRaises(ValueError):
                build_indexed(self.indexed_source(books=[{'title': 'Algebra', 'role': 'required', 'citation': citation}]), [])

    def test_indexed_invalid_isbn_rejected(self):
        with self.assertRaises(ValueError):
            build_indexed(self.indexed_source(books=[{'title': 'Algebra', 'isbn': '9780000000000', 'citation': 'Algebra ISBN 9780000000000'}]), [])

    def test_indexed_same_url_different_year_has_distinct_ids(self):
        observations = self.indexed_source()
        observations['sources'].append(self.indexed_source(year='2009', identity='MATH 120 Modern Algebra 2009')['sources'][0])
        records, archives = build_indexed(observations, [])
        self.assertEqual(2, len({row['evidence_id'] for row in records}))
        self.assertEqual(2, len(archives))

    def test_indexed_source_count_bounded(self):
        with self.assertRaises(ValueError):
            build_indexed({'sources': [{}] * 501}, [])

    def test_cli_rejects_overlapping_paths_before_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for output, cache in [(base / 'output', base / 'output/cache'), (base / 'cache/output', base / 'cache')]:
                with self.subTest(output=output), patch('sys.argv', ['collector', '--output', str(output), '--cache', str(cache)]), self.assertRaises(ValueError):
                    main()
                self.assertFalse(output.exists())

    def test_cli_rejects_archive_overlap_before_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            output = base / 'output'
            with patch('sys.argv', ['collector', '--output', str(output), '--cache', str(base / 'cache'), '--archive-output', str(output / 'archive')]), self.assertRaises(ValueError):
                main()
            self.assertFalse(output.exists())

    def test_cli_rejects_parent_symlink_before_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            (base / 'link').symlink_to(base, target_is_directory=True)
            with patch('sys.argv', ['collector', '--output', str(base / 'link/output'), '--cache', str(base / 'cache')]), self.assertRaises(ValueError):
                main()
            self.assertFalse((base / 'output').exists())

    def test_archive_manifest_classifier_contract(self):
        from scripts.classify_courses import classify_inventory
        folder = Path(__file__).resolve().parents[2] / 'data/expansion/stanford-public-course-archives-2026-10-01'
        manifest, files = classify_inventory(folder)
        self.assertEqual(16, files[0]['records'])
        self.assertEqual('courses.json.xz', manifest['files'][0]['file'])

    def test_live_collection_cannot_clobber_output_created_during_acquisition(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            output = base / 'output'
            def late_writer(*args):
                output.mkdir()
                (output / 'evidence.json').write_text('user data')
                return [], [], []
            with patch('sys.argv', ['collector', '--output', str(output), '--cache', str(base / 'cache')]), patch('scripts.stanford_public_readings.collect', side_effect=late_writer), self.assertRaises(ValueError):
                main()
            self.assertEqual('user data', (output / 'evidence.json').read_text())
            self.assertEqual(['evidence.json'], [path.name for path in output.iterdir()])

    def test_indexed_collection_cannot_clobber_late_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            output = base / 'output'
            observations = base / 'observations.json'
            observations.write_text('{"sources": []}')
            def late_writer(*args):
                output.mkdir()
                (output / 'evidence.json').write_text('user data')
                return [], []
            argv = ['collector', '--output', str(output), '--cache', str(base / 'cache'), '--archive-output', str(base / 'archive'), '--indexed-observations', str(observations)]
            with patch('sys.argv', argv), patch('scripts.stanford_public_readings.build_indexed', side_effect=late_writer), self.assertRaises(ValueError):
                main()
            self.assertEqual('user data', (output / 'evidence.json').read_text())
            self.assertFalse((base / 'archive').exists())

    def test_snapshot_json_exclusively_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'evidence.json'
            path.write_text('user data')
            with self.assertRaises(FileExistsError):
                exclusive_json(path, {})
            self.assertEqual('user data', path.read_text())

    def test_italic_books_in_textbook_section(self):
        body = '<h1>STATS 116: Introduction to Probability</h1><h2>Textbooks</h2><p>Required:</p><ul><li><i>A First Course in Probability</i>, by Sheldon Ross, 10th Edition.</li></ul><h2>Homework</h2><p><i>Not a Book</i></p>'
        books = parse_books(body)
        self.assertEqual(['A First Course in Probability'], [row['title'] for row in books])
        self.assertEqual('not-stated', books[0]['assignment_role'])
        self.assertEqual('10th Edition', books[0]['edition'])

    def test_by_author_inline(self):
        books = parse_books('<h1>EE 359 Wireless Communications</h1><p>Textbook: Wireless Communications by Andrea Goldsmith (published by Cambridge University Press).</p>')
        self.assertEqual('Wireless Communications', books[0]['title'])

    def test_papers_and_generic_text_are_not_books(self):
        self.assertEqual([], parse_books('<h2>Textbooks</h2><p>No required textbook. See the <i>lecture notes</i> and <a href="notes.pdf">PDF</a>.</p><h2>Readings</h2><i>Journal Article</i>'))

    def test_exact_identity(self):
        target = {'code': 'CS103', 'title': 'Mathematical Foundations of Computing', 'course_key': 'stanford:one'}
        body = '<h1>CS 103: Mathematical Foundations of Computing</h1><h2>Textbooks</h2><p><i>Discrete Mathematics</i>, by Author.</p>'
        record = build_record('https://web.stanford.edu/class/cs103/', body, [target])
        self.assertEqual('stanford:one', record['matches'][0]['course_key'])
        drift = build_record('https://web.stanford.edu/class/cs103/', body.replace('Mathematical Foundations of Computing', 'Old Different Course'), [target])
        self.assertIsNone(drift)

    def test_prerequisite_code_does_not_establish_identity(self):
        target = {'code': 'CS103', 'title': 'Mathematical Foundations of Computing', 'course_key': 'stanford:one'}
        body = '<h1>CS 104: Other Course</h1><p>Prerequisite: CS 103 Mathematical Foundations of Computing</p><h2>Textbooks</h2><p><i>Discrete Mathematics</i>, by Author.</p>'
        self.assertIsNone(build_record('https://web.stanford.edu/class/cs104/', body, [target]))

    def test_denial_persists(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            (cache / 'stop.json').write_text('{"status":403}')
            client = PublicClient(cache)
            with self.assertRaises(ValueError):
                client.fetch('https://web.stanford.edu/class/cs103/')

    def test_url_restrictions(self):
        for url in ['http://web.stanford.edu/class/cs103/', 'https://stanford.edu.evil.test/', 'https://user:secret@web.stanford.edu/class/cs103/', 'https://canvas.stanford.edu/courses/123', 'https://web.stanford.edu/book.pdf']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_url(url)


if __name__ == '__main__':
    unittest.main()
