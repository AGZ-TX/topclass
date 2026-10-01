import json
import hashlib
import lzma
import io
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mit_ocw_readings import AccessLimit, CachedClient, archive_candidates, archive_target, build_record, discover_candidates, discover_links, main, parse_page, research_archive, load_archive_results, validate_archive_paths, harvest_archives, save_json, write_archive_snapshot


def html(body, code="18.100B", title="Real Analysis"):
    return f'<span class="course-number-term-detail">{code} | Spring 2025</span><a class="text-capitalize m-0 text-white">{title}</a><main id="course-content-section">{body}</main>'


class MitOcwReadingsTests(unittest.TestCase):
    def test_archive_source_year_uses_the_printed_header_not_a_stale_url_year(self):
        candidate = {'url': 'https://ocw.mit.edu/courses/6-s191-introduction-to-deep-learning-january-iap-2020', 'year': 2020}
        body = html('<p>Smith. <em>A Named Book</em>. Springer, 2000.</p>', code='6.S191', title='Introduction to Deep Learning').replace('Spring 2025', 'January IAP 2026').encode()
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=lambda url: body)
            records, outcomes, archive = research_archive(candidate, client, [])
        self.assertEqual(archive['source_year'], '2026')
        self.assertEqual(archive['source_url_year'], '2020')
        self.assertEqual(records[0]['source_year'], '2026')
        self.assertEqual(records[0]['source_url_year'], '2020')
        self.assertTrue(any('year' in gap for gap in records[0]['gaps']))
        self.assertEqual(outcomes[0]['source_year'], '2026')

    def test_printed_course_number_digits_are_not_mistaken_for_the_source_year(self):
        page = parse_page(html('<p>Smith. <em>A Named Book</em>. Springer, 2000.</p>', code='6.2004').replace('Spring 2025', 'Spring 2024'))
        self.assertEqual(page['source_course_year'], '2024')

    def test_archive_publication_uses_the_exact_inputs_captured_before_acquisition(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sitemap = root/'sitemap.xml'
            original_sitemap = '<sitemapindex><sitemap><loc>https://ocw.mit.edu/courses/18-100b-analysis-spring-2005/sitemap.xml</loc></sitemap></sitemapindex>'
            sitemap.write_text(original_sitemap)
            catalog = root/'catalog.json'
            original_catalog = json.dumps({'courses': [{'code': '18.100B', 'title': 'Real Analysis', 'course_key': 'mit:one'}]})
            catalog.write_text(original_catalog)
            previous = root/'previous.json'
            previous.write_text(json.dumps({'evidence': []}))
            actual_research = research_archive
            def mutate_input(candidate, client, rows, mappings):
                sitemap.write_text('<sitemapindex/>')
                catalog.write_text(json.dumps({'courses': []}))
                return actual_research(candidate, client, rows, mappings)
            actual_client = CachedClient
            body = html('<p>Smith. <em>A Named Book</em>. Springer, 2000.</p>').encode()
            with patch('mit_ocw_readings.CachedClient', side_effect=lambda folder, **kwargs: actual_client(folder, delay=0, fetcher=lambda url: body, **kwargs)), patch('mit_ocw_readings.research_archive', side_effect=mutate_input), redirect_stdout(io.StringIO()):
                main(['--all-archives', '--sitemap', str(sitemap), '--catalog', str(catalog), '--previous-evidence', str(previous), '--cache', str(root/'cache'), '--out', str(root/'out'), '--archive-out', str(root/'archive')])
            manifest = json.loads((root/'out'/'manifest.json').read_text())
            self.assertEqual(manifest['inputs'][0]['sha256'], hashlib.sha256(original_sitemap.encode()).hexdigest())
            self.assertEqual(manifest['inputs'][1]['sha256'], hashlib.sha256(original_catalog.encode()).hexdigest())
            self.assertEqual((root/'out'/'public-sitemap.xml').read_text(), original_sitemap)

    def test_archive_output_changes_during_acquisition_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = root/'out'
            out.mkdir()
            (out/'evidence.json').write_text('preserve existing material')
            sitemap = root/'sitemap.xml'
            sitemap.write_text('<sitemapindex/>')
            self.assertRaises(FileExistsError, write_archive_snapshot, out, root/'archive', [], [], [], [], [], None, 0, '2026-10-01', [sitemap])
            self.assertEqual((out/'evidence.json').read_text(), 'preserve existing material')
            self.assertFalse((root/'archive').exists())

    def test_archive_checkpoints_are_batched_and_final_results_are_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            candidates = [{'url': 'https://ocw.mit.edu/courses/example-' + str(index), 'year': 2000} for index in range(45)]
            client = CachedClient(root/'cache', delay=0, offline=True)
            path = root/'cache'/'archive-results.json'
            with patch('mit_ocw_readings.research_archive', return_value=([], [], None)), patch('mit_ocw_readings.save_json', wraps=save_json) as writes:
                harvest_archives(candidates, [], [], client, path, [])
            self.assertLessEqual(writes.call_count, 3)
            self.assertEqual(len(json.loads(path.read_text())['results']), 45)

    def test_prose_and_section_labels_are_not_imported_as_author_names(self):
        body = '<h2>Readings</h2><p>9 Models of Organization Change Kanter, Rosabeth Moss, Barry A. Stein, and Todd D. Jick. <em>The Challenge of Organizational Change</em>. Free Press, 1992.</p><p>Etcoff, Nancy. Excerpt from <em>Survival of the Prettiest</em>. MIT Press, 2000.</p>'
        materials = parse_page(html(body))['materials']
        self.assertEqual(len(materials), 2)
        self.assertIsNone(materials[0]['authors'])
        self.assertIsNone(materials[1]['authors'])
        self.assertEqual(materials[1]['reading_extent'], 'chapter-or-excerpt')

    def test_prefix_chapter_reference_does_not_claim_assignment_of_the_whole_book(self):
        material = parse_page(html('<p>Chapters 5 and 6 in <em>A Named Book</em>. Springer, 2000.</p>'))['materials'][0]
        self.assertIsNone(material['authors'])
        self.assertEqual(material['reading_extent'], 'chapter-or-excerpt')

    def test_archive_cli_writes_hash_bound_inventory_and_evidence_to_fresh_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sitemap = root / 'sitemap.xml'
            sitemap.write_text('<sitemapindex><sitemap><loc>https://ocw.mit.edu/courses/18-100b-advanced-analysis-spring-2005/sitemap.xml</loc></sitemap></sitemapindex>')
            catalog = root / 'catalog.json'
            catalog.write_text(json.dumps({'courses': [{'code': '18.100B', 'title': 'Real Analysis', 'course_key': 'mit:one'}]}))
            previous = root / 'previous.json'
            previous.write_text(json.dumps({'evidence': []}))
            out, archives = root / 'readings', root / 'mit-ocw-course-archives-2026-10-01'
            body = html('<h2>Textbook</h2><p>Smith. <em>A Named Book</em>. Springer, 2000.</p>', title='Advanced Real Analysis').encode()
            actual_client = CachedClient
            with patch('mit_ocw_readings.CachedClient', side_effect=lambda folder, **kwargs: actual_client(folder, delay=0, fetcher=lambda url: body, **kwargs)), redirect_stdout(io.StringIO()):
                self.assertEqual(main(['--all-archives', '--sitemap', str(sitemap), '--catalog', str(catalog), '--previous-evidence', str(previous), '--cache', str(root/'cache'), '--out', str(out), '--archive-out', str(archives)]), 0)
            manifest = json.loads((out/'manifest.json').read_text())
            self.assertEqual(manifest['historical_course_rows'], 1)
            self.assertEqual(manifest['book_mentions'], 1)
            for entry in manifest['files']:
                self.assertEqual(hashlib.sha256((out/entry['file']).read_bytes()).hexdigest(), entry['sha256'])
            inventory = json.loads(lzma.decompress((archives/'courses.json.xz').read_bytes()))
            evidence = json.loads((out/'evidence.json').read_text())['evidence'][0]
            self.assertEqual(evidence['matches'][0]['course_key'], inventory['courses'][0]['course_key'])
            self.assertEqual(evidence['source_capture_sha256'], hashlib.sha256(body).hexdigest())
            checkpoint = json.loads((root/'cache'/'archive-results.json').read_text())
            self.assertEqual(checkpoint['format'], 'topclass-ocw-archive-checkpoint-v1')
            self.assertTrue(checkpoint['results_sha256'])

    def test_empty_emphasis_does_not_hide_other_valid_books_on_the_page(self):
        page = parse_page(html('<p>Course information <em>...</em>.</p><h2>Textbook</h2><p>Smith. <em>A Named Book</em>. Springer, 2000.</p>'))
        self.assertEqual([row['title'] for row in page['materials']], ['A Named Book'])

    def test_new_cache_content_is_hash_bound_and_alteration_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=lambda url: b'public metadata')
            url = 'https://ocw.mit.edu/source'
            client.get(url)
            path = Path(folder) / (hashlib.sha256(url.encode()).hexdigest() + '.json')
            payload = json.loads(path.read_text())
            self.assertEqual(payload['content_sha256'], hashlib.sha256(b'public metadata').hexdigest())
            payload['content'] = 'changed metadata'
            path.write_text(json.dumps(payload))
            self.assertRaises(ValueError, client.get, url)

    def test_tampered_source_checkpoint_stops_uncached_requests_across_resume(self):
        calls = []
        with tempfile.TemporaryDirectory() as folder:
            url = 'https://ocw.mit.edu/source'
            path = Path(folder)/(hashlib.sha256(url.encode()).hexdigest()+'.json')
            path.write_text(json.dumps({'url': url, 'content': 'changed', 'content_sha256': hashlib.sha256(b'original').hexdigest()}))
            client = CachedClient(Path(folder), delay=0, fetcher=lambda requested: calls.append(requested))
            self.assertRaises(AccessLimit, client.get, url)
            resumed = CachedClient(Path(folder), delay=0, fetcher=lambda requested: calls.append(requested))
            self.assertRaises(AccessLimit, resumed.get, 'https://ocw.mit.edu/not-cached')
            self.assertEqual(calls, [])

    def test_legacy_cache_is_reused_without_rewriting_and_explicitly_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            url = 'https://ocw.mit.edu/source'
            path = Path(folder) / (hashlib.sha256(url.encode()).hexdigest() + '.json')
            original = json.dumps({'url': url, 'content': 'legacy public metadata'})
            path.write_text(original)
            client = CachedClient(Path(folder), delay=0, fetcher=lambda url: self.fail('Unexpected network request'))
            self.assertEqual(client.get(url), b'legacy public metadata')
            self.assertEqual(client.legacy_cache_urls, {url})
            self.assertEqual(path.read_text(), original)

    def test_cache_symlinks_are_rejected_before_reading_or_fetching(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'target'
            target.mkdir()
            linked = root / 'linked'
            linked.symlink_to(target, target_is_directory=True)
            self.assertRaises(ValueError, CachedClient, linked)
            url = 'https://ocw.mit.edu/source'
            actual = root / 'actual.json'
            actual.write_text(json.dumps({'url': url, 'content': 'metadata'}))
            client = CachedClient(target, delay=0, fetcher=lambda url: self.fail('Unexpected network request'))
            checkpoint = target / (hashlib.sha256(url.encode()).hexdigest() + '.json')
            checkpoint.symlink_to(actual)
            self.assertRaises(ValueError, client.get, url)
            stop = target / 'access-limit.json'
            stop.symlink_to(actual)
            self.assertRaises(ValueError, CachedClient, target)

    def test_offline_archive_replay_cannot_fetch_an_uncached_page(self):
        calls = []
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=lambda url: calls.append(url), offline=True)
            self.assertRaises(ValueError, client.get, 'https://ocw.mit.edu/not-cached')
        self.assertEqual(calls, [])

    def test_archive_result_resume_rejects_changed_inputs_and_legacy_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'archive-results.json'
            path.write_text(json.dumps({"format": "topclass-ocw-archive-checkpoint-v1", "fingerprint": "old", "results": {"a": {}}, "results_sha256": hashlib.sha256(json.dumps({"a": {}}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}))
            self.assertRaises(ValueError, load_archive_results, path, "new")
            self.assertEqual(load_archive_results(path, "old"), {"a": {}})
            self.assertEqual(load_archive_results(path, "new", reparse=True), {})
            path.write_text(json.dumps({"a": {}}))
            self.assertRaises(ValueError, load_archive_results, path, "old")

    def test_archive_result_payload_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'archive-results.json'
            path.write_text(json.dumps({"format": "topclass-ocw-archive-checkpoint-v1", "fingerprint": "same", "results": {"changed": {}}, "results_sha256": hashlib.sha256(b'{}').hexdigest()}))
            self.assertRaises(ValueError, load_archive_results, path, "same")

    def test_archive_output_parent_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'target').mkdir()
            (root/'linked').symlink_to(root/'target', target_is_directory=True)
            self.assertRaises(ValueError, validate_archive_paths, root/'linked'/'out', root/'archive', root/'cache')

    def test_archive_outputs_and_cache_cannot_overlap_in_either_direction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for output, archive, cache in ((root/'out', root/'out'/'archive', root/'cache'), (root/'out'/'nested', root/'out', root/'cache'), (root/'out', root/'archive', root/'out'/'cache'), (root/'cache'/'out', root/'archive', root/'cache'), (root/'out', root/'cache'/'archive', root/'cache'), (root/'out', root/'archive', root/'archive'/'cache')):
                with self.subTest(output=output, archive=archive, cache=cache):
                    self.assertRaises(ValueError, validate_archive_paths, output, archive, cache)
            validate_archive_paths(root/'out', root/'archive', root/'cache')

    def test_archive_discovery_keeps_sources_absent_from_the_current_catalog(self):
        sitemap = '<sitemapindex><sitemap><loc>https://ocw.mit.edu/courses/sts-011-history-of-science-fall-2007/sitemap.xml</loc></sitemap><sitemap><loc>https://ocw.mit.edu/courses/18-100b-real-analysis-spring-2005/sitemap.xml</loc></sitemap><sitemap><loc>https://ocw.mit.edu/sitemap-www.xml</loc></sitemap></sitemapindex>'
        candidates = archive_candidates(sitemap)
        self.assertEqual(len(candidates), 2)
        self.assertEqual({row["year"] for row in candidates}, {2005, 2007})

    def test_archive_research_binds_readings_to_an_explicit_historical_identity(self):
        candidate = {"url": "https://ocw.mit.edu/courses/18-100b-advanced-analysis-spring-2005", "year": 2005}
        body = html('<h2>Required Textbook</h2><p>Smith. <em>A Named Book</em>. Springer, 2005.</p>', title="Advanced Real Analysis").encode()
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), delay=0, fetcher=lambda url: body)
            records, outcomes, archive = research_archive(candidate, client, [{"code": "18.100B", "title": "Real Analysis", "course_key": "mit:one"}])
        self.assertEqual(records[0]["matches"][0]["inventory"], "mit-ocw-course-archives-2026-10-01")
        self.assertEqual(records[0]["matches"][0]["course_key"], archive["course_key"])
        self.assertTrue(records[0]["evidence_id"].startswith("mit-ocw-archive-"))
        self.assertEqual(outcomes[0]["status"], "named-books")

    def test_archive_identity_retains_historical_title_without_reusing_a_catalog_code(self):
        candidate = {"url": "https://ocw.mit.edu/courses/18-100b-advanced-analysis-spring-2005", "year": 2005}
        page = {"source_course_code": "18.100B", "source_course_title": "Advanced Real Analysis"}
        catalog = [{"code": "18.100B", "title": "Real Analysis", "course_key": "mit:one"}]
        row, archive = archive_target(candidate, page, catalog)
        self.assertEqual(row["title"], "Advanced Real Analysis")
        self.assertEqual(row["inventory"], "mit-ocw-course-archives-2026-10-01")
        self.assertEqual(archive["source_year"], "2005")
        self.assertEqual(archive["offering_status"], "historical-official-course-archive")
        self.assertEqual(archive["source_url"], candidate["url"] + "/pages/syllabus/")
        self.assertNotEqual(row["course_key"], "mit:one")
        self.assertEqual(archive_target(candidate, page, catalog)[0]["course_key"], row["course_key"])

    def test_archive_identity_prefers_exact_registered_code_and_title(self):
        candidate = {"url": "https://ocw.mit.edu/courses/18-100b-real-analysis-spring-2005", "year": 2005}
        page = {"source_course_code": "18.100B", "source_course_title": "Real Analysis"}
        catalog = [{"code": "18.100B", "title": "Real Analysis", "course_key": "mit:one"}]
        row, archive = archive_target(candidate, page, catalog)
        self.assertEqual(row["course_key"], "mit:one")
        self.assertIsNone(archive)

    def test_archive_identity_rejects_missing_codes_and_text_resource_series(self):
        candidate = {"url": "https://ocw.mit.edu/courses/example", "year": 2005}
        for code, title in (("", "Real Analysis"), ("18.100B", ""), ("RES.18-001", "Calculus Online Textbook"), ("18.100B / 18.100C", "Real Analysis")):
            with self.subTest(code=code, title=title):
                self.assertRaises(ValueError, archive_target, candidate, {"source_course_code": code, "source_course_title": title}, [])

    def test_sitemap_can_retain_all_historical_versions_for_the_same_subject(self):
        sitemap = '<sitemapindex><sitemap><loc>https://ocw.mit.edu/courses/18-100b-real-analysis-spring-2020/sitemap.xml</loc></sitemap><sitemap><loc>https://ocw.mit.edu/courses/18-100b-real-analysis-spring-2025/sitemap.xml</loc></sitemap></sitemapindex>'
        courses = [{"code": "18.100B", "title": "Real Analysis", "course_key": "mit:one"}]
        candidates = discover_candidates(sitemap, courses, all_versions=True)
        self.assertEqual([candidate["year"] for candidate in candidates], [2020, 2025])
        self.assertEqual(len(discover_candidates(sitemap, courses)), 1)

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
