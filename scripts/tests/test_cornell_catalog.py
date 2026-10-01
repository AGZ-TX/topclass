import hashlib
import json
import lzma
import unittest
from pathlib import Path

from scripts.cornell_catalog import CourseBlockParser, _merge_course, index_pages, normalize_course_block


class CornellAnnualCatalogTests(unittest.TestCase):
    def test_subject_index_is_scoped_to_main_and_extracts_subject_codes(self):
        html = '''<html><nav><a href="/courses/nope/">Wrong (NOPE)</a></nav>
        <main><ul><li><a href="/courses/cs/">Computer Science (CS)</a></li>
        <li><a href="/courses/aap/">Architecture, Art, and Planning (AAP)</a></li></ul></main></html>'''
        pages = index_pages(html, index_url="https://courses.cornell.edu/courses/")
        self.assertEqual(len(pages), 2)
        self.assertEqual([page["subject_code"] for page in pages], ["CS", "AAP"])
        self.assertEqual(pages[0]["url"], "https://courses.cornell.edu/courses/cs/")

    def test_courseblock_parser_keeps_catalog_fields_crosslists_and_unknown_fields(self):
        html = '''<main><div class="courseblock"><div class="cols">
          <span class="text detail-code"><strong>CS 1340 - </strong></span>
          <span class="text detail-title"><strong>Choices and Consequences</strong></span>
          <span class="text detail-hours_html">(3 Credits)</span></div>
          <div class="noindent"><div class="courseblockextra">Computing ethics and policy.</div></div>
          <div class="noindent"><span class="text detail-crosslisted_with"><span class="label">Crosslisted with</span>
          <a class="bubblelink code" href="/search/?P=INFO%201260" title="INFO 1260">INFO 1260</a></span></div>
          <div><span class="detail-future_field">Preserve <em>new source field</em>.</span></div>
          <div><span class="detail-offering"><strong>Last Four Terms Offered:</strong> Fall 2026, Spring 2026</span></div>
        </div></main>'''
        parser = CourseBlockParser()
        parser.feed(html)
        self.assertEqual(len(parser.rows), 1)
        record = normalize_course_block(parser.rows[0], {
            "url": "https://courses.cornell.edu/courses/cs/",
            "department": "Computer Science (CS)", "subject_code": "CS",
        }, checked_on="2026-09-27")
        self.assertEqual(record["course_key"], "cornell:CS:1340")
        self.assertEqual(record["credits_text"], "(3 Credits)")
        self.assertEqual(record["description"], "Computing ethics and policy.")
        self.assertEqual(record["cross_listing"]["catalog_crosslistings"][0]["code"], "INFO 1260")
        self.assertEqual(record["catalog_fields"]["future_field"], "Preserve new source field.")
        self.assertIn("Fall 2026", record["last_terms_offered"])
        self.assertNotIn("term_offerings", record)

    def test_course_identity_matches_term_roster_keys(self):
        html = '''<div class="courseblock"><span class="detail-code">CS 1110 - </span>
        <span class="detail-title">Introduction to Computing</span></div>'''
        parser = CourseBlockParser()
        parser.feed(html)
        record = normalize_course_block(parser.rows[0], {
            "url": "https://courses.cornell.edu/courses/cs/",
            "department": "Computer Science (CS)", "subject_code": "CS",
        }, checked_on="2026-09-27")
        self.assertEqual(record["course_key"], "cornell:CS:1110")
        self.assertEqual(record["source_kind"], "annual_catalog_course_description")
        self.assertEqual(record["offering_status"], "catalog-only; term schedule not established by this annual source")

    def test_duplicate_course_key_keeps_all_department_sources_and_conflicting_fields(self):
        first = {
            "course_key": "cornell:CS:1340", "source_url": "https://courses.cornell.edu/courses/cs/",
            "source_urls": ["https://courses.cornell.edu/courses/cs/"],
            "departments": [{"name": "Computer Science", "subject_code": "CS"}],
            "related_catalog_links": [], "cross_listing": {"catalog_crosslistings": []},
            "title": "Choices", "description": "First description", "catalog_fields": {"description": "First description"},
            "parse_status": "parsed",
        }
        second = {
            "course_key": "cornell:CS:1340", "source_url": "https://courses.cornell.edu/courses/info/",
            "source_urls": ["https://courses.cornell.edu/courses/info/"],
            "departments": [{"name": "Information Science", "subject_code": "INFO"}],
            "related_catalog_links": [], "cross_listing": {"catalog_crosslistings": []},
            "title": "Choices", "description": "Second description", "catalog_fields": {"description": "Second description"},
            "parse_status": "parsed",
        }
        _merge_course(first, second)
        self.assertEqual(first["source_urls"], sorted([
            "https://courses.cornell.edu/courses/cs/", "https://courses.cornell.edu/courses/info/"
        ]))
        self.assertEqual(len(first["departments"]), 2)
        self.assertEqual(first["parse_status"], "needs-review")
        self.assertEqual(first["catalog_record_variants"][0]["description"], "Second description")

    def test_saved_annual_catalog_snapshot_has_aligned_keys_and_hash(self):
        root = Path(__file__).resolve().parents[2]
        expansion = root / "data" / "expansion"
        directory = expansion / "cornell-catalog-2026-27"
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        compressed = (directory / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["courses"]
        keys = [row["course_key"] for row in rows]
        self.assertEqual(len(rows), entry["records"])
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(manifest["catalog_year"], "2026-27")
        self.assertEqual(manifest["annual_edition_evidence"]["edition_label"], "2026-2027 Edition")
        self.assertEqual(manifest["subject_pages_indexed"], 196)
        self.assertEqual(manifest["subject_pages_fetched"] + manifest["subject_pages_failed_or_unqueried"], 196)
        self.assertTrue(all(row["offering_status"].startswith("catalog-only") for row in rows))
        self.assertTrue(all("term_offerings" not in row for row in rows))
        self.assertTrue(all(row["source_urls"] for row in rows))
        roster_manifest = json.loads((expansion / "cornell-roster-2026-27" / "manifest.json").read_text(encoding="utf-8"))
        roster_entry = roster_manifest["files"][0]
        roster_compressed = (expansion / "cornell-roster-2026-27" / roster_entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(roster_compressed).hexdigest(), roster_entry["compressed_sha256"])
        roster_payload = json.loads(lzma.decompress(roster_compressed))
        roster_keys = {row["course_key"] for row in roster_payload["courses"]}
        self.assertTrue(roster_keys <= set(keys))
        self.assertEqual(manifest["annual_catalog_roster_overlap_course_keys"], len(roster_keys))
        self.assertEqual(manifest["annual_catalog_only_course_keys"], len(set(keys) - roster_keys))
        self.assertEqual(manifest["fall_2026_roster_only_course_keys"], len(roster_keys - set(keys)))

        classified_dir = expansion / "classified-cornell-catalog-2026-27"
        classified_manifest = json.loads((classified_dir / "manifest.json").read_text(encoding="utf-8"))
        taxonomy = json.loads((expansion / "expertise-taxonomy-v1.json").read_text())
        self.assertEqual(classified_manifest["classification_version"], taxonomy["version"])
        classified_entry = classified_manifest["files"][0]
        classified_compressed = (classified_dir / classified_entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(classified_compressed).hexdigest(), classified_entry["compressed_sha256"])
        classifications = json.loads(lzma.decompress(classified_compressed))["classifications"]
        self.assertEqual({row["course_key"] for row in classifications}, set(keys))


if __name__ == "__main__":
    unittest.main()
