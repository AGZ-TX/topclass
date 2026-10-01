import json
import lzma
import sys
import tempfile
import unittest
import hashlib
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import university_reading_sources_a as source


def document(record_id="alma1", courses=None, isbns=None):
    return {"pnx": {"control": {"recordid": [record_id]}, "display": {
        "type": ["book"], "title": ["Statistical mechanics "],
        "creator": ["McQuarrie, Donald A.$$QMcQuarrie, Donald A."],
        "edition": ["2nd edition"],
        "crsinfo": courses or ["$$R09-702$$V09-702: Statistical Mechanics and Dynamics; KIM, HYUNG$$MStatistical Mechanics and Dynamics"],
        "identifier": ["$$CISBN$$V9780060443665"],
        "creationdate": ["1976"]}, "addata": {"isbn": isbns or ["0060443669", "9780060443665"]}}}


class ReadingSourcesTests(unittest.TestCase):
    def test_denial_stops_all_prefixes_and_persists_across_resume(self):
        html = '<script>fetch("https://api-na.hosted.exlibrisgroup.com/primo/v1/search?vid=01CMU_INST:01CMU&tab=CourseReserves&scope=CourseReserves&q=any,contains,"+encodeURIComponent(st)+"&limit=4&offset=0&apikey=not-for-storage")</script>'
        calls = []
        def download(url, *, json_result=False):
            if not json_result:
                return html
            calls.append(url)
            raise HTTPError(url, 403, "Denied", None, None)
        catalog = {"01-001": [], "02-001": []}
        with tempfile.TemporaryDirectory() as temporary, patch.object(source, "load_cmu_catalog", return_value=catalog):
            cache = Path(temporary)
            _, _, _, queries = source.collect(Path(temporary), cache=cache, downloader=download, pause_seconds=0)
            self.assertEqual(len(calls), 1)
            self.assertEqual(queries[0]["status"], "global-access-stopped")
            self.assertEqual(len(queries), 2)
            self.assertEqual(queries[1]["status"], "not-requested-global-stop")
            source.collect(Path(temporary), cache=cache, downloader=download, pause_seconds=0)
            self.assertEqual(len(calls), 1)
            self.assertNotIn("not-for-storage", "".join(path.read_text() for path in cache.iterdir()))

    def test_checkpoint_hash_and_public_route_resume_without_storing_client_key(self):
        route = {"endpoint": "https://api-na.hosted.exlibrisgroup.com/primo/v1/search", "vid": "01CMU_INST:01CMU", "tab": "CourseReserves", "scope": "CourseReserves", "apikey": "not-for-storage"}
        url = source.request_url(route, "09-", 0)
        download = Mock(return_value={"docs": [], "info": {"total": 0}})
        with tempfile.TemporaryDirectory() as temporary:
            client = source.PublicMetadataClient(Path(temporary), downloader=download, delay=0)
            client.get(url, json_result=True)
            resumed = source.PublicMetadataClient(Path(temporary), downloader=download, delay=0)
            resumed.get(url.replace("not-for-storage", "fresh-public-client-value"), json_result=True)
            self.assertEqual(download.call_count, 1)
            path = next(Path(temporary).glob("request-*.json"))
            self.assertNotIn("not-for-storage", path.read_text())
            checkpoint = json.loads(path.read_text())
            checkpoint["payload"]["info"]["total"] = 20
            path.write_text(json.dumps(checkpoint))
            with self.assertRaises(ValueError):
                resumed.get(url, json_result=True)

    def test_every_access_limit_status_stops_all_future_public_requests(self):
        for status in (401, 403, 429):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as temporary:
                download = Mock(side_effect=HTTPError(source.CMU_LIBRARY, status, "Denied", None, None))
                client = source.PublicMetadataClient(Path(temporary), downloader=download, delay=0)
                with self.assertRaises(source.AccessLimit):
                    client.get(source.CMU_LIBRARY)
                resumed = source.PublicMetadataClient(Path(temporary), downloader=download, delay=0)
                with self.assertRaises(source.AccessLimit):
                    resumed.get(source.CMU_LIBRARY)
                self.assertEqual(download.call_count, 1)

    def test_frontend_public_client_configuration_never_enters_disk_cache(self):
        html = "<script>public-client-key-should-stay-in-memory</script>"
        with tempfile.TemporaryDirectory() as temporary:
            client = source.PublicMetadataClient(Path(temporary), downloader=Mock(return_value=html), delay=0)
            self.assertEqual(client.get(source.CMU_LIBRARY), html)
            self.assertEqual(list(Path(temporary).iterdir()), [])

    def test_response_reflecting_client_key_is_refused_not_written(self):
        url = source.request_url({"endpoint": "https://api-na.hosted.exlibrisgroup.com/primo/v1/search", "vid": "01CMU_INST:01CMU", "tab": "CourseReserves", "scope": "CourseReserves", "apikey": "client-key-not-for-storage"}, "09-", 0)
        with tempfile.TemporaryDirectory() as temporary:
            client = source.PublicMetadataClient(Path(temporary), downloader=Mock(return_value={"reflected": "client-key-not-for-storage"}), delay=0)
            with self.assertRaises(ValueError):
                client.get(url, json_result=True)
            self.assertEqual(list(Path(temporary).glob("request-*.json")), [])
            self.assertNotIn("client-key-not-for-storage", client.stop_path.read_text())

    def test_byte_bound_checks_one_extra_byte(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.geturl.return_value = source.CMU_LIBRARY
        response.headers.get_content_type.return_value = "text/html"
        response.read.return_value = b"x" * 8_000_001
        with patch.object(source, "build_opener") as opener:
            opener.return_value.open.return_value = response
            with self.assertRaises(ValueError):
                source.fetch(source.CMU_LIBRARY)
        response.read.assert_called_once_with(8_000_001)

    def test_scope_rejects_credentials_ports_wrong_routes_and_crosshost_redirect(self):
        for url in ("http://www.library.cmu.edu/search?q=physics", "https://user@www.library.cmu.edu/search?q=physics", "https://www.library.cmu.edu:8443/search?q=physics", "https://api-na.hosted.exlibrisgroup.com/private/books"):
            with self.assertRaises(ValueError):
                source.checked_public_url(url)
        handler = source.MetadataRedirects()
        with self.assertRaises(ValueError):
            handler.redirect_request(Request(source.CMU_LIBRARY), None, 302, "Found", {}, "https://example.org/book.pdf")

    def test_non_json_response_is_rejected_before_body_read(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.geturl.return_value = source.request_url({"endpoint": "https://api-na.hosted.exlibrisgroup.com/primo/v1/search", "vid": "01CMU_INST:01CMU", "tab": "CourseReserves", "scope": "CourseReserves"}, "09-", 0)
        response.headers.get_content_type.return_value = "application/pdf"
        with patch.object(source, "build_opener") as opener:
            opener.return_value.open.return_value = response
            with self.assertRaises(ValueError):
                source.fetch(response.geturl(), json_result=True)
        response.read.assert_not_called()

    def test_discovers_only_explicit_public_cmu_reserve_request(self):
        html = '<script>fetch("https://api-na.hosted.exlibrisgroup.com/primo/v1/search?vid=01CMU_INST:01CMU&tab=CourseReserves&scope=CourseReserves&q=any,contains,"+encodeURIComponent(st)+"&limit=4&offset=0&apikey=public-client-value")</script>'
        route = source.discover_cmu_route(html)
        self.assertEqual(route["tab"], "CourseReserves")
        self.assertNotIn("public-client-value", source.public_url(source.request_url(route, "09-", 0)))

    def test_rejects_unlinked_foreign_api_route(self):
        with self.assertRaises(ValueError):
            source.discover_cmu_route('<script>fetch("https://evil.example/search?tab=CourseReserves")</script>')

    def test_retains_library_course_identity_and_undated_role(self):
        candidates, rejected = source.parse_document(document())
        self.assertEqual(rejected, [])
        self.assertEqual(candidates[0]["source_course_code"], "09-702")
        self.assertEqual(candidates[0]["source_course_title"], "Statistical Mechanics and Dynamics")
        self.assertEqual(candidates[0]["source_year"], "undated")
        material = candidates[0]["materials"][0]
        self.assertEqual(material["assignment_role"], "not-stated")
        self.assertEqual(material["isbn"], "9780060443665")
        self.assertEqual(material["authors"], "McQuarrie, Donald A.")

    def test_multiple_non_equivalent_isbns_remain_unselected(self):
        candidates, _ = source.parse_document(document(isbns=["9780060443665", "9780135162972"]))
        self.assertIsNone(candidates[0]["materials"][0]["isbn"])
        self.assertEqual(candidates[0]["source_isbns"], ["9780060443665", "9780135162972"])
        self.assertTrue(any("Multiple" in gap for gap in candidates[0]["gaps"]))

    def test_invalid_source_isbn_is_retained_without_selection(self):
        candidates, _ = source.parse_document(document(isbns=["9780060443660"]))
        self.assertIsNone(candidates[0]["materials"][0]["isbn"])
        self.assertEqual(candidates[0]["source_isbns"], ["9780060443660"])

    def test_rejects_conflicting_explicit_course_codes(self):
        candidates, rejected = source.parse_document(document(courses=["$$R09-702$$V15-826: Statistical Mechanics and Dynamics$$MStatistical Mechanics and Dynamics"]))
        self.assertEqual(candidates, [])
        self.assertEqual(len(rejected), 1)

    def test_deduplicates_same_record_course_relationship(self):
        candidates, _ = source.parse_document(document())
        self.assertEqual(len(source.deduplicate(candidates + candidates)), 1)

    def test_does_not_merge_different_library_editions(self):
        first, _ = source.parse_document(document("alma1"))
        second, _ = source.parse_document(document("alma2"))
        self.assertEqual(len(source.deduplicate(first + second)), 2)

    def test_strict_match_rejects_reused_course_number(self):
        candidates, _ = source.parse_document(document())
        catalog = {"09-702": [{"course_key": "cmu:09-702", "code": "09-702", "title": "Unrelated Course"}]}
        linked, unresolved = source.match_candidates(candidates, catalog)
        self.assertEqual(linked, [])
        self.assertEqual(len(unresolved), 1)

    def test_exact_title_match_keeps_actual_catalog_key(self):
        candidates, _ = source.parse_document(document())
        catalog = {"09-702": [{"course_key": "cmu:09-702", "code": "09-702", "title": "Statistical Mechanics and Dynamics"}]}
        linked, unresolved = source.match_candidates(candidates, catalog)
        self.assertEqual(unresolved, [])
        self.assertEqual(linked[0]["matches"][0]["course_key"], "cmu:09-702")
        self.assertEqual(linked[0]["source_year"], "undated")

    def test_catalog_returns_only_hash_checked_registered_courses(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "catalog-datasets-2026-27.json").write_text(json.dumps({"dataset_pairs": [{"inventory": source.INVENTORY}]}))
            folder = root / source.INVENTORY
            folder.mkdir()
            raw = lzma.compress(json.dumps({"courses": [{"course_key": "preserved-key", "code": "09-702", "title": "Statistical Mechanics and Dynamics"}]}).encode())
            (folder / "courses.json").write_bytes(raw)
            (folder / "manifest.json").write_text(json.dumps({"files": [{"file": "courses.json", "compressed_sha256": hashlib.sha256(raw).hexdigest(), "records": 1}]}))
            self.assertEqual(source.load_cmu_catalog(root)["09-702"][0]["course_key"], "preserved-key")
            (folder / "courses.json").write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                source.load_cmu_catalog(root)

    def test_malformed_source_record_does_not_crash_outside_parse_boundary(self):
        for value in (None, {"pnx": []}, {"pnx": {"display": None}}):
            with self.assertRaises(ValueError):
                source.parse_document(value)

    def test_duplicate_source_identity_with_changed_metadata_is_rejected(self):
        candidates, _ = source.parse_document(document())
        changed = dict(candidates[0], source_year="2000")
        with self.assertRaises(ValueError):
            source.deduplicate(candidates + [changed])

    def test_only_books_become_named_book_candidates(self):
        value = document()
        value["pnx"]["display"]["type"] = ["video"]
        candidates, rejected = source.parse_document(value)
        self.assertEqual(candidates, [])
        self.assertEqual(rejected[0]["reason"], "not-book")

    def test_blocked_html_is_not_empty_success(self):
        with self.assertRaises(ValueError):
            source.checked_page({"info": {"total": 2}, "docs": []}, 0)

    def test_page_count_must_remain_stable(self):
        with self.assertRaises(ValueError):
            source.checked_page({"info": {"total": 3}, "docs": [document()]}, 0, expected_total=2)

    def test_preserves_structured_literal_bibliography_fields(self):
        candidates, _ = source.parse_document(document())
        citation = json.loads(candidates[0]["materials"][0]["citation"])
        self.assertEqual(citation["title"], ["Statistical mechanics "])
        self.assertEqual(citation["edition"], ["2nd edition"])


if __name__ == "__main__":
    unittest.main()
