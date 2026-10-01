import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import columbia_public_school_catalogs as catalogs


class ColumbiaPublicSchoolCatalogsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.captures = json.loads(catalogs.CAPTURE_FILE.read_text())
        cls.payload, cls.manifest = catalogs.build_inventory(cls.captures, "2026-09-28")
        catalogs.validate(cls.payload, cls.manifest, cls.captures)
        cls.by_key = {row["course_key"]: row for row in cls.payload["courses"]}

    def test_partial_school_sources_are_scoped_and_not_claimed_as_complete_catalogs(self):
        completeness = self.manifest["scope_completeness"]
        self.assertTrue(completeness["journalism_fall_2026_cross_registration_page"])
        self.assertFalse(completeness["journalism_school_wide_course_catalog"])
        self.assertTrue(completeness["sipa_course_number_search_responses_saved"])
        self.assertFalse(completeness["sipa_source_pages_complete"])
        self.assertFalse(completeness["sipa_school_wide_course_catalog"])
        self.assertFalse(completeness["columbia_university_course_catalog"])
        self.assertFalse(self.manifest["restricted_registrar_feeds_used"])

    def test_journalism_fall_2026_page_has_five_scoped_cross_registration_rows(self):
        rows = [row for row in self.payload["courses"] if row["school"] == "Columbia Journalism School"]
        self.assertEqual(len(rows), 5)
        self.assertEqual({row["course_title"] for row in rows}, {
            "News Editing", "Technology & Business Writing", "Journalistic Issues in Documentary",
            "Science & Environmental Writing", "Journalism and Society",
        })
        self.assertTrue(all(row["source_url"] == "https://journalism.columbia.edu/content/cross-registration"
                            and row["term_pattern_as_stated"] == ["Fall 2026"] for row in rows))
        self.assertEqual(sum(len(row["term_offerings"]) for row in rows), 5)
        self.assertTrue(all(row["description_status"] == "partial-verbatim-official-public-course-description-excerpt"
                            for row in rows))

    def test_sipa_cards_keep_bulletin_excerpt_scope_and_explicit_term_facts(self):
        rows = [row for row in self.payload["courses"] if row["school"] == "School of International and Public Affairs"]
        self.assertGreaterEqual(len(rows), 70)
        self.assertTrue(all(row["source_urls"] and row["source_records"] for row in rows))
        self.assertTrue(all(any("SIPA" in source["source_title"] or source["source_id"].startswith("sipa-")
                                for source in row["source_records"]) for row in rows))
        self.assertTrue(all(row["term_scope_status"] in {
            "term-label-observed-in-source-excerpt", "term-not-observed-in-saved-excerpt"
        } for row in rows))
        self.assertTrue(all(offering["source_url"] for row in rows for offering in row["term_offerings"]))
        self.assertEqual(self.manifest["sipa_reader_page_statuses"]["sipa-cee"], "source-query-timeout")
        self.assertEqual(self.manifest["sipa_reader_page_statuses"]["sipa-hrge"], "no-course-number-snippets")

    def test_course_identity_dedup_uses_code_and_title_and_reuses_exact_baseline_match(self):
        seen = set()
        for row in self.payload["courses"]:
            marker = catalogs.identity_key(row["course_code"], row["course_title"])
            self.assertNotIn(marker, seen)
            seen.add(marker)
        gapp = next(row for row in self.payload["courses"]
                    if row["course_code"] == "GAPP IA2150")
        self.assertEqual(gapp["school_inventory_identity_match"]["status"], "reused-exact-existing-course-key")
        journalism = [row for row in self.payload["courses"] if row["course_code"] == "JOURJ6010"]
        self.assertEqual(len(journalism), 4)
        self.assertEqual(len({row["course_key"] for row in journalism}), 4)

    def test_instructor_names_and_schedule_codes_are_not_promoted_to_course_titles(self):
        titles = {row["course_title"] for row in self.payload["courses"]}
        self.assertTrue(titles.isdisjoint({"Alan Yang", "Ingrid Sanchez", "Richard Nephew", "Neal Parikh",
                                           "GAPP 2200", "DVGO 7525", "DVGO 7700", "TPIN 7012"}))
        self.assertTrue(any(gap["course_code"] in {"TPIN IA7014", "CEEN IA7750"}
                            for gap in self.manifest["parse_gaps"]))

    def test_saved_files_and_capture_checksums_validate(self):
        folder = ROOT / "data/expansion/columbia-public-school-course-catalog-2026-27"
        manifest = json.loads((folder / "manifest.json").read_text())
        for file_entry in manifest["files"]:
            raw = (folder / file_entry["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), file_entry["compressed_sha256"])
        courses_file = folder / "columbia-public-school-courses.json.xz"
        saved = json.loads(lzma.decompress(courses_file.read_bytes()))
        self.assertEqual(len(saved["courses"]), self.manifest["total_course_keys"])
        self.assertEqual(len({row["course_key"] for row in saved["courses"]}), len(saved["courses"]))
        capture = catalogs.CAPTURE_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(capture).hexdigest(), manifest["source_capture_sha256"])
        capture_manifest = json.loads((catalogs.CAPTURE_FILE.parent / "manifest.json").read_text())
        self.assertEqual(hashlib.sha256(capture).hexdigest(), capture_manifest["files"][0]["sha256"])


if __name__ == "__main__":
    unittest.main()
