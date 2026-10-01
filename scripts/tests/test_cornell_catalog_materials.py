import hashlib
import json
import lzma
import unittest
from pathlib import Path

from scripts.cornell_catalog_materials import build_material_ledger


class CornellCatalogMaterialsTests(unittest.TestCase):
    def test_annual_only_ledger_separates_named_titles_generic_statements_and_gaps(self):
        courses = [
            {"course_key": "cornell:TEST:1000", "code": "TEST 1000", "title": "Named",
             "description": 'The assigned book is "A Named Resource".',
             "source_url": "https://courses.cornell.edu/courses/test/",
             "source_urls": ["https://courses.cornell.edu/courses/test/"]},
            {"course_key": "cornell:TEST:1001", "code": "TEST 1001", "title": "Generic",
             "description": "Assigned readings will be selected for this topic.",
             "source_url": "https://courses.cornell.edu/courses/test/",
             "source_urls": ["https://courses.cornell.edu/courses/test/"]},
            {"course_key": "cornell:TEST:1002", "code": "TEST 1002", "title": "No mention",
             "description": "A course description without material information.",
             "source_url": "https://courses.cornell.edu/courses/test/",
             "source_urls": ["https://courses.cornell.edu/courses/test/"]},
            {"course_key": "cornell:TEST:1003", "code": "TEST 1003", "title": "Roster overlap",
             "description": "Readings are listed.",
             "source_url": "https://courses.cornell.edu/courses/test/",
             "source_urls": ["https://courses.cornell.edu/courses/test/"]},
        ]
        payload, manifest = build_material_ledger(courses, {"cornell:TEST:1003"}, checked_on="2026-09-27")
        rows = {row["course_key"]: row for row in payload["materials"]}
        self.assertEqual(set(rows), {"cornell:TEST:1000", "cornell:TEST:1001", "cornell:TEST:1002"})
        self.assertEqual(rows["cornell:TEST:1000"]["status"], "found")
        self.assertEqual(rows["cornell:TEST:1000"]["actual_materials_search_status"], "not-researched")
        self.assertTrue(rows["cornell:TEST:1000"]["materials"][0]["recurrence_eligible"])
        self.assertEqual(rows["cornell:TEST:1001"]["status"], "ambiguous")
        self.assertEqual(rows["cornell:TEST:1002"]["status"], "catalog-only")
        self.assertEqual(manifest["store_or_syllabus_requests"], 0)
        self.assertEqual(manifest["status_counts"], {"ambiguous": 1, "catalog-only": 1, "found": 1})
        self.assertTrue(all("does not establish" in row["gaps"][-1] for row in rows.values()))

    def test_saved_annual_only_material_rows_are_hash_checked_and_keyed(self):
        root = Path(__file__).resolve().parents[2]
        directory = root / "data" / "expansion" / "cornell-catalog-materials-2026-27"
        if not directory.exists():
            self.skipTest("Cornell annual-only materials ledger has not been generated yet")
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        compressed = (directory / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["materials"]
        keys = [row["course_key"] for row in rows]
        self.assertEqual(len(rows), manifest["annual_catalog_only_course_keys"])
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(manifest["store_or_syllabus_requests"], 0)
        self.assertTrue(all(row["actual_materials_search_status"] == "not-researched" for row in rows))
        self.assertTrue(all("does not establish" in row["gaps"][-1] for row in rows))


if __name__ == "__main__":
    unittest.main()
