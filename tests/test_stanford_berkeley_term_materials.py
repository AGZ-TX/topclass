import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import materials_ledger
import stanford_berkeley_term_materials as term_materials


class StanfordBerkeleyTermMaterialsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = ROOT / "data/expansion/stanford-berkeley-course-materials-2026-27"
        cls.manifest = json.loads((cls.folder / "manifest.json").read_text())
        cls.entries = {item["collection"]: item for item in cls.manifest["files"]}
        cls.term_entry = cls.entries["term-offerings"]
        cls.term_bytes = (cls.folder / cls.term_entry["file"]).read_bytes()
        cls.payload = json.loads(lzma.decompress(cls.term_bytes))
        cls.rows = cls.payload["term_course_rows"]
        cls.sources_entry = cls.entries["source-captures"]
        cls.sources_bytes = (cls.folder / cls.sources_entry["file"]).read_bytes()
        cls.captures = json.loads(cls.sources_bytes)

    def test_manifest_hashes_and_collections_keep_term_rows_separate(self):
        self.assertEqual(self.term_entry["records"], len(self.rows))
        self.assertEqual(self.term_entry["compressed_sha256"], hashlib.sha256(self.term_bytes).hexdigest())
        self.assertEqual(self.sources_entry["sha256"], hashlib.sha256(self.sources_bytes).hexdigest())
        self.assertEqual(self.term_entry["collection"], "term-offerings")
        self.assertEqual(self.sources_entry["collection"], "source-captures")
        self.assertEqual(len(self.rows), len({row["term_course_key"] for row in self.rows}))
        self.assertEqual(self.manifest["existing_checkpoint_sha256"], hashlib.sha256(
            (ROOT / "data/expansion/berkeley-stanford-materials-2026-27/manifest.json").read_bytes()).hexdigest())

    def test_partial_stanford_archive_is_honest_about_2026_term_and_503_stop(self):
        archive = self.manifest["stanford_archive_scope"]
        self.assertEqual(archive["term"], "Fall 2026")
        self.assertEqual(archive["subjects_available"], 336)
        self.assertEqual(archive["subjects_queried"], 148)
        self.assertEqual(archive["course_rows"], 1942)
        self.assertEqual(archive["public_syllabus_flags"], 1)
        self.assertEqual(archive["public_syllabus_pages_opened"], 0)
        self.assertEqual(archive["stopped_at"]["status_code"], 503)
        self.assertEqual(archive["stopped_at"]["subject_id"], "HUMBIO")
        term_source = next(item for item in self.captures["sources"]
                           if item["source_id"] == "stanford-syllabus-archive-shell")
        self.assertFalse(term_source["spring_2027_option_exposed"])

    def test_institution_only_and_unopened_public_syllabi_are_not_called_no_material(self):
        stanford = [row for row in self.rows if row["institution"] == "Stanford University"]
        self.assertEqual(len(stanford), 1942)
        self.assertTrue(all(row["status"] == "source-access-limited" for row in stanford))
        protected = [row for row in stanford if row["syllabus_visibility"] in {"INSTITUTION", "COURSE"} and row["has_syllabus"]]
        self.assertEqual(len(protected), 1030)
        public = [row for row in stanford if row["syllabus_visibility"] == "PUBLIC"]
        self.assertEqual(len(public), 1)
        self.assertFalse(public[0]["public_syllabus_content_captured"])
        self.assertEqual(public[0]["materials"], [])
        self.assertTrue(all(row["materials"] == [] for row in stanford))

    def test_berkeley_term_section_lookup_failures_preserve_exact_ids_and_gaps(self):
        berkeley = [row for row in self.rows if row["institution"] == "UC Berkeley"]
        self.assertEqual(len(berkeley), 2)
        by_code = {row["course_code_as_listed"]: row for row in berkeley}
        self.assertEqual(set(by_code), {"COMPSCI 168", "STAT 135"})
        self.assertTrue(all(row["academic_term"] == "Fall 2026" for row in berkeley))
        self.assertEqual({row["class_number"] for row in berkeley}, {"28960", "20761"})
        self.assertTrue(all(row["status"] == "source-access-limited" and row["materials"] == [] for row in berkeley))
        self.assertTrue(all(len(row["term_offering_source_urls"]) == 2 for row in berkeley))

    def test_policy_captures_explain_berkeley_terms_and_reserve_visibility(self):
        textbooks = next(item for item in self.captures["sources"]
                         if item["source_id"] == "berkeley-textbook-policy")
        self.assertEqual(textbooks["terms_listed"], ["Fall 2026", "Spring 2027", "Summer 2027"])
        self.assertEqual(textbooks["direct_course_records"], [])
        reserves = next(item for item in self.captures["sources"]
                        if item["source_id"] == "berkeley-course-reserves")
        self.assertIn("bCourses", reserves["source_excerpt"])
        self.assertIn("CalNet", reserves["source_excerpt"])
        store = next(item for item in self.captures["sources"]
                     if item["source_id"] == "berkeley-cal-student-store-textbook-search")
        self.assertEqual(store["source_status"], "source-access-limited")

    def test_new_term_collection_is_not_absorbed_as_catalog_material_rows(self):
        loaded = materials_ledger.read_source_rows(ROOT / "data/expansion")
        ledger_path = "stanford-berkeley-course-materials-2026-27/term-course-offerings.json.xz"
        self.assertFalse(any(item["ledger_id"] == ledger_path for values in loaded.values() for item in values))


if __name__ == "__main__":
    unittest.main()
