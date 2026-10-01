import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from urllib.error import HTTPError

from scripts.university_reading_sources_b import parse_bibliography, build_dartmouth, parse_harvard_record, HarvardPublicClient, download_harvard_json, fetch_harvard_subject, MetadataRedirects, checked_public_url, preflight_outputs


class UniversityReadingSourcesBTests(unittest.TestCase):
    def test_author_year_bibliographies_keep_exact_titles(self):
        raw = 'Huchu, Tendai. 2010. The Hairdresser of Harare. African Books Collective.\n\nKulick, Don. 1998. Travesti: Sex, Gender and Culture among Brazilian Transgender Prostitutes. U. Chicago.'
        rows = parse_bibliography(raw)
        self.assertEqual([row['title'] for row in rows], ['The Hairdresser of Harare', 'Travesti: Sex, Gender and Culture among Brazilian Transgender Prostitutes'])
        self.assertEqual(rows[0]['authors'], 'Huchu, Tendai')
        self.assertTrue(all(row['title'] in row['citation'] for row in rows))
        self.assertTrue(all(row['assignment_role'] == 'not-stated' for row in rows))

    def test_parenthesized_year_and_italic_bibliography(self):
        rows = parse_bibliography('David Graeber and David Wengrow (2021) The Dawn of Everything. Farrar, Straus and Giroux<br/>Jesmyn Ward, <i>Salvage the Bones.</i> ISBN: 1608196267.')
        self.assertEqual([row['title'] for row in rows], ['The Dawn of Everything', 'Salvage the Bones'])
        self.assertEqual(rows[1]['isbn'], '1608196267')

    def test_narrative_and_placeholders_are_not_books(self):
        for raw in ('N/A', 'No required textbooks.', 'See Canvas for readings.', 'We will read three books during 2026. Assignments appear in Canvas.', 'Why Love Hurts, Eva Illouz. 2013. Polity Press $16.95'):
            self.assertEqual(parse_bibliography(raw), [])

    def test_invalid_isbn_is_preserved_not_published_as_valid(self):
        rows = parse_bibliography('Author, <i>Some Book</i> ISBN: 1234567890')
        self.assertIsNone(rows[0]['isbn'])
        self.assertIn('1234567890', rows[0]['citation'])

    def test_negated_item_role_is_not_published_as_positive(self):
        for role in ('required', 'recommended'):
            for prefix in ('This is not a ', 'None of these is a ', 'This is not ' + 'x ' * 40 + 'a ', "This isn't a "):
                rows = parse_bibliography(prefix + role + ' textbook: <em>A Book</em>. Springer, 2000.')
                self.assertEqual(rows[0]['assignment_role'], 'not-stated')
                self.assertIsNone(rows[0]['role_evidence'])

    def test_by_author_and_quoted_and_title_label_syntax(self):
        self.assertEqual(parse_bibliography('The Art of Dramatic Writing by Lajos Egri ISBN 9780671213329')[0]['title'], 'The Art of Dramatic Writing')
        self.assertEqual(parse_bibliography('Sipser. "Introduction to the Theory of Computation, 3rd ed."')[0]['title'], 'Introduction to the Theory of Computation')
        self.assertEqual(parse_bibliography('Title: Classical Mechanics\n\nAuthor: John Taylor\n\nISBN: 978-1891389221')[0]['title'], 'Classical Mechanics')
        self.assertEqual(parse_bibliography('Linear Algebra Supplement for Math 9 by Carolyn Gordon. Available free online.')[0]['resource_type'], 'course notes')

    def test_equipment_and_generic_quoted_instructions_are_not_books(self):
        for raw in ('"Please use Canvas"', '49-key MIDI keyboard controller by Nektar', 'A laptop by Apple', 'Varies by section', 'No specific textbook - resources provided by instructor', '6th edition, by Jeffrey Levinton', 'Hesiod. Theogony and Works and Days, translated by Robert'):
            self.assertEqual(parse_bibliography(raw), [])

    def test_all_course_fields_have_outcomes_and_missing_is_not_no_book(self):
        inventory = [{'course_key': 'dartmouth:anth 31', 'code': 'ANTH 031', 'title': 'Gender in Cross-Cultural Perspective'}, {'course_key': 'dartmouth:test 1', 'code': 'TEST 001', 'title': 'Example'}]
        fields = [{'course_key': 'dartmouth:anth 31', 'course_code': 'ANTH 031', 'course_title': 'Gender in Cross-Cultural Perspective', 'source_url': 'https://courses.dartmouth.edu/search/?p=ANTH031', 'checked_on': '2026-09-27', 'evidence_excerpt': 'Huchu, Tendai. 2010. The Hairdresser of Harare. African Books Collective.'}, {'course_key': 'dartmouth:test 1', 'evidence_excerpt': ''}]
        evidence, outcomes = build_dartmouth(inventory, fields)
        self.assertEqual(len(outcomes), 2)
        self.assertEqual(len(evidence), 1)
        self.assertEqual(outcomes[1]['status'], 'empty-public-field')
        self.assertFalse(evidence[0]['acquisition_provenance']['live_content_verified'])
        self.assertEqual(evidence[0]['matches'][0]['inventory'], 'dartmouth-fall-2026')

    def test_course_identity_mismatch_does_not_link(self):
        inventory = [{'course_key': 'dartmouth:test 1', 'code': 'TEST 001', 'title': 'Example'}]
        fields = [{'course_key': 'dartmouth:test 1', 'course_code': 'TEST 002', 'course_title': 'Different', 'evidence_excerpt': 'A Writer (2020) Some Book. Publisher.'}]
        evidence, outcomes = build_dartmouth(inventory, fields)
        self.assertEqual(evidence, [])
        self.assertEqual(outcomes[0]['status'], 'identity-unresolved')

    def test_harvard_public_reserve_course_binding_and_book_metadata(self):
        doc = {'pnx': {'control': {'recordid': ['alma123']}, 'display': {'type': ['books'], 'title': ['Some History'], 'creator': ['Author Name'], 'crsinfo': ['$$R759236$$V759236: HIST 122. Scandal in the Colonies (2026 Fall / Full Term); Faculty of Arts and Sciences; Instructor$$MHIST 122. Scandal in the Colonies (2026 Fall / Full Term)']}}}
        targets = [{'course_key': 'harvard:FAS:HIST 122:test', 'code': 'HIST 122', 'title': 'Scandal in the Colonies', 'school_code': 'FAS'}]
        linked, unlinked = parse_harvard_record(doc, targets)
        self.assertEqual(len(linked), 1)
        self.assertEqual(unlinked, [])
        self.assertEqual(linked[0]['source_year'], '2026')
        self.assertEqual(linked[0]['materials'][0]['title'], 'Some History')
        self.assertEqual(linked[0]['materials'][0]['assignment_role'], 'not-stated')
        self.assertIn('hollis.harvard.edu', linked[0]['source_url'])

    def test_equivalent_library_isbns_select_literal_13_but_not_conflicting_editions(self):
        info = '$$R1$$V1: HIST 122. Scandal in the Colonies (2026 Fall); Faculty of Arts and Sciences$$MHIST 122. Scandal in the Colonies (2026 Fall)'
        doc = {'pnx': {'control': {'recordid': ['alma123']}, 'display': {'type': ['books'], 'title': ['Some History'], 'crsinfo': [info]}, 'addata': {'isbn': ['0131103628', '9780131103627']}}}
        targets = [{'course_key': 'harvard:FAS:HIST 122:test', 'code': 'HIST 122', 'title': 'Scandal in the Colonies', 'school_code': 'FAS'}]
        linked, _ = parse_harvard_record(doc, targets)
        self.assertEqual(linked[0]['materials'][0]['isbn'], '9780131103627')
        self.assertEqual(linked[0]['bibliographic_metadata']['isbn'], ['0131103628', '9780131103627'])
        doc['pnx']['addata']['isbn'].append('9780262033848')
        linked, _ = parse_harvard_record(doc, targets)
        self.assertIsNone(linked[0]['materials'][0]['isbn'])

    def test_missing_course_code_preserves_unparsed_discovery_not_fake_identity(self):
        info = '$$R12$$V12: Environmental Law and Policy. (Fall 2026)$$MEnvironmental Law and Policy. (Fall 2026)'
        doc = {'pnx': {'control': {'recordid': ['alma123']}, 'display': {'type': ['book'], 'title': ['Some History'], 'crsinfo': [info]}}}
        linked, unlinked = parse_harvard_record(doc, [])
        self.assertEqual(linked, [])
        self.assertEqual(unlinked[0]['source_course_information'], info)
        self.assertTrue(unlinked[0]['unparsed'])
        self.assertNotIn('source_course_code', unlinked[0])

    def test_fall_year_parenthesis_is_provenance_not_part_of_course_title(self):
        info = '$$R12$$V12: HDS 2940. Preaching as Public Leadership (Fall 2026); Harvard Divinity School$$MHDS 2940. Preaching as Public Leadership (Fall 2026)'
        doc = {'pnx': {'control': {'recordid': ['alma123']}, 'display': {'type': ['book'], 'title': ['Some History'], 'crsinfo': [info]}}}
        targets = [{'course_key': 'harvard:HDS:HDS 2940:test', 'code': 'HDS 2940', 'title': 'Preaching as Public Leadership', 'school_code': 'HDS'}]
        linked, unlinked = parse_harvard_record(doc, targets)
        self.assertEqual(unlinked, [])
        self.assertEqual(linked[0]['source_year'], '2026')
        self.assertEqual(linked[0]['source_course_title'], 'Preaching as Public Leadership')

    def test_harvard_title_does_not_allow_invented_course_code(self):
        doc = {'pnx': {'control': {'recordid': ['alma123']}, 'display': {'type': ['books'], 'title': ['Some History'], 'crsinfo': ['$$R12$$V12: HIST 123. Scandal in the Colonies (2026 Fall); Faculty of Arts and Sciences$$MHIST 123. Scandal in the Colonies (2026 Fall)']}}}
        targets = [{'course_key': 'harvard:FAS:HIST 122:test', 'code': 'HIST 122', 'title': 'Scandal in the Colonies', 'school_code': 'FAS'}]
        linked, unlinked = parse_harvard_record(doc, targets)
        self.assertEqual(linked, [])
        self.assertEqual(len(unlinked), 1)

    def test_unrelated_harvard_title_is_quarantined_despite_same_code(self):
        doc = {'pnx': {'control': {'recordid': ['alma123']}, 'display': {'type': ['books'], 'title': ['Some History'], 'crsinfo': ['$$R12$$V12: HIST 122. Completely Different Topic (2026 Fall); Faculty of Arts and Sciences$$MHIST 122. Completely Different Topic (2026 Fall)']}}}
        targets = [{'course_key': 'harvard:FAS:HIST 122:test', 'code': 'HIST 122', 'title': 'Scandal in the Colonies', 'school_code': 'FAS'}]
        linked, unlinked = parse_harvard_record(doc, targets)
        self.assertEqual(linked, [])
        self.assertEqual(len(unlinked), 1)

    def test_quoted_research_article_is_not_a_book(self):
        self.assertEqual(parse_bibliography('Smith. “A research paper.” Journal of Economics 25 (2020): 1–9.'), [])
        self.assertEqual(parse_bibliography('Smith (2020) A research paper. Journal of Economics 25: 1–9.'), [])
        self.assertEqual(parse_bibliography('Smith (2020) A discovery. Nature 42: 1–9.'), [])
        self.assertEqual(parse_bibliography('Smith. “A paper.” <em>Science</em> 20 (2000).'), [])

    def test_metadata_route_rejects_userinfo_and_nonstandard_ports(self):
        for url in ('https://user:password@hollis.harvard.edu/primaws/rest/pub/pnxs', 'https://hollis.harvard.edu:444/primaws/rest/pub/pnxs'):
            with self.assertRaises(ValueError):
                checked_public_url(url)

    def test_public_denial_persists_and_stops_all_subjects(self):
        download = Mock(side_effect=HTTPError('https://hollis.harvard.edu/', 429, 'Too Many Requests', {}, None))
        with tempfile.TemporaryDirectory() as folder:
            client = HarvardPublicClient(Path(folder), download=download)
            with self.assertRaises(HTTPError):
                client.fetch('https://hollis.harvard.edu/primaws/rest/pub/pnxs?first')
            with self.assertRaises(PermissionError):
                client.fetch('https://hollis.harvard.edu/primaws/rest/pub/pnxs?second')
            self.assertEqual(download.call_count, 1)
            resumed = HarvardPublicClient(Path(folder), download=download)
            with self.assertRaises(PermissionError):
                resumed.fetch('https://hollis.harvard.edu/primaws/rest/pub/pnxs?third')
            self.assertEqual(download.call_count, 1)

    def test_checkpoint_resume_uses_verified_saved_metadata_without_network(self):
        data = {'info': {'total': 0}, 'docs': []}
        download = Mock(return_value=data)
        with tempfile.TemporaryDirectory() as folder:
            url = 'https://hollis.harvard.edu/primaws/rest/pub/pnxs?first'
            client = HarvardPublicClient(Path(folder), download=download)
            self.assertEqual(client.fetch(url), data)
            resumed = HarvardPublicClient(Path(folder), download=download)
            self.assertEqual(resumed.fetch(url), data)
            self.assertEqual(download.call_count, 1)

    def test_response_body_bound_reads_one_extra_byte_and_rejects(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = 'https://hollis.harvard.edu/primaws/rest/pub/pnxs'
        response.headers.get_content_type.return_value = 'application/json'
        response.read.return_value = b'12345'
        with patch('scripts.university_reading_sources_b.build_opener') as opener:
            opener.return_value.open.return_value = response
            with self.assertRaises(ValueError):
                download_harvard_json(response.geturl(), max_bytes=4)
            response.read.assert_called_once_with(5)

    def test_external_redirect_is_rejected_before_following(self):
        with self.assertRaises(ValueError):
            MetadataRedirects().redirect_request(None, None, 302, '', {}, 'https://other.example/book.pdf')

    def test_non_json_response_is_rejected_before_reading(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = 'https://hollis.harvard.edu/primaws/rest/pub/pnxs'
        response.headers.get_content_type.return_value = 'text/html'
        with patch('scripts.university_reading_sources_b.build_opener') as opener:
            opener.return_value.open.return_value = response
            with self.assertRaises(ValueError):
                download_harvard_json(response.geturl())
            response.read.assert_not_called()

    def test_changed_pagination_total_is_not_complete(self):
        page = {'info': {'total': 100}, 'docs': [{}] * 50}
        client = Mock()
        client.fetch.side_effect = [page, {'info': {'total': 101}, 'docs': [{}] * 50}]
        docs, outcome = fetch_harvard_subject('HIST', client)
        self.assertEqual(len(docs), 50)
        self.assertEqual(outcome['status'], 'source-unavailable')
        self.assertIn('total changed', outcome['failure'])

    def test_empty_page_before_total_is_not_complete(self):
        client = Mock()
        client.fetch.return_value = {'info': {'total': 100}, 'docs': []}
        docs, outcome = fetch_harvard_subject('HIST', client)
        self.assertEqual(outcome['status'], 'source-unavailable')
        self.assertEqual(docs, [])

    def test_output_preflight_rejects_clobber_and_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            (output / 'evidence.json').write_text('authored data')
            with self.assertRaises(FileExistsError):
                preflight_outputs(output, ['evidence.json'], replace=False)
            self.assertEqual((output / 'evidence.json').read_text(), 'authored data')
            self.assertIn('evidence.json', preflight_outputs(output, ['evidence.json'], replace=True))
            (output / 'linked.json').symlink_to(output / 'evidence.json')
            with self.assertRaises(ValueError):
                preflight_outputs(output, ['linked.json'], replace=True)
