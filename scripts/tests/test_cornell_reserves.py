import hashlib
import json
import lzma
import tempfile
import unittest
from pathlib import Path

from scripts.cornell_reserves import build_payload, course_key_matches, write_payload


class CornellReservesTests(unittest.TestCase):
    def test_matches_only_exact_catalog_codes_and_keeps_crosslists(self):
        keys = {"cornell:LA:4941", "cornell:LA:6941"}
        matched, candidates = course_key_matches("LA 4941 / LA 6941", keys)
        self.assertEqual(matched, ["cornell:LA:4941", "cornell:LA:6941"])
        self.assertEqual(candidates, matched)
        self.assertEqual(course_key_matches("Affordable Housing Law", keys), ([], []))

    def test_builds_source_anchored_book_record_and_maps_it_to_course(self):
        courses = [{
            "id": 38181,
            "courseNumber": "PSYCH 2230",
            "courseName": "Intro to Behavioral Neuroscience",
            "instructor": "Prior, Nora",
            "semester": "Fall 2026",
            "numItems": 1,
            "numItems": 1,
        }]
        responses = {"38181": {"reserveItemList": [{
            "id": 278283, "title": "Sentient: How Animals Illuminate the Wonder of Our Human Senses",
            "author": "Jackie Higgins",
            "itemFormat": "Book", "itemType": "MON", "edition": "First edition",
            "isxn": "9781982156558", "callnumber": "QP431 .H53 2022", "pages": "",
        }]}}
        payload, manifest = build_payload(courses, responses, {"cornell:PSYCH:2230"},
                                          checked_on="2026-09-28")
        row = payload["reserve_selector_records"][0]
        item = row["items"][0]
        self.assertEqual(row["matched_course_keys"], ["cornell:PSYCH:2230"])
        self.assertEqual(payload["materials"][0]["course_key"], "cornell:PSYCH:2230")
        self.assertEqual(item["resource_type"], "Book")
        self.assertEqual(item["isbn"], "9781982156558")
        self.assertIn("does not establish required/optional", item["source_scope"])
        self.assertEqual(manifest["explicit_book_format_records"], 1)
        self.assertEqual(manifest["course_item_count_mismatch_records"], 0)

    def test_preserves_library_formats_instead_of_promoting_every_monograph_code_to_book(self):
        course = {"id": 1, "courseNumber": "TEST 1010", "courseName": "Example", "semester": "Fall 2026"}
        response = {"1": {"reserveItemList": [
            {"id": 1, "title": "Course Syllabus", "itemFormat": "CustPrint", "itemType": "MON"},
            {"id": 2, "title": "A Film", "itemFormat": "Video", "itemType": "MON"},
            {"id": 3, "title": "A Chapter", "itemFormat": "BookChapter", "itemType": "MON"},
        ]}}
        payload, manifest = build_payload([course], response, {"cornell:TEST:1010"},
                                          checked_on="2026-09-28")
        items = payload["reserve_selector_records"][0]["items"]
        self.assertEqual([item["resource_type"] for item in items], ["CustPrint", "Video", "BookChapter"])
        self.assertFalse(any(item["is_book_format"] for item in items))
        self.assertEqual(manifest["explicit_book_format_records"], 0)
        self.assertEqual(manifest["book_chapter_records"], 1)

    def test_writer_records_compressed_integrity_metadata(self):
        payload, manifest = build_payload([], {}, set(), checked_on="2026-09-28")
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "reserves"
            write_payload(out, payload, manifest)
            file_record = manifest["files"][0]
            compressed = (out / file_record["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(compressed).hexdigest(), file_record["compressed_sha256"])
            self.assertEqual(json.loads(lzma.decompress(compressed))["materials"], [])

    def test_saved_snapshot_integrity_and_exact_course_links(self):
        root = Path(__file__).resolve().parents[2]
        directory = root / "data/expansion/cornell-library-reserves-2026-27"
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        file_record = manifest["files"][0]
        compressed = (directory / file_record["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), file_record["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        self.assertEqual(len(payload["reserve_selector_records"]), 378)
        self.assertEqual(len(payload["materials"]), 385)
        self.assertEqual(len(payload["unmatched_reserve_records"]), 2)
        self.assertEqual(manifest["distinct_matched_catalog_identities"], 346)
        self.assertEqual(manifest["reserve_item_records"], 2965)
        self.assertEqual(manifest["explicit_book_format_records"], 1822)
        self.assertEqual(manifest["book_chapter_records"], 461)
        self.assertEqual(manifest["course_item_count_mismatch_records"], 14)
        available_keys = {key for row in payload["materials"] for key in [row["course_key"]]}
        self.assertTrue(all(row["matched_course_keys"] for row in payload["reserve_selector_records"]
                            if row not in payload["unmatched_reserve_records"]))
        self.assertEqual(len(available_keys), 346)


if __name__ == "__main__":
    unittest.main()
