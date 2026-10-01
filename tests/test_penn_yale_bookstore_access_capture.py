import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import penn_yale_bookstore_access_capture as capture


class PennYaleBookstoreAccessCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = ROOT / "data/expansion/penn-yale-bookstore-access-2026-27"
        cls.manifest = json.loads((cls.folder / "manifest.json").read_text())
        cls.entry = cls.manifest["files"][0]
        cls.payload_path = cls.folder / cls.entry["file"]
        cls.payload = json.loads(cls.payload_path.read_text())

    def test_capture_is_separate_from_course_material_collection(self):
        self.assertEqual(self.entry["collection"], "source-captures")
        self.assertNotEqual(self.entry["collection"], "materials")
        self.assertEqual(self.entry["records"], 2)
        self.assertEqual(self.entry["bytes"], self.payload_path.stat().st_size)
        self.assertEqual(self.entry["sha256"], hashlib.sha256(self.payload_path.read_bytes()).hexdigest())
        self.assertEqual(self.manifest["term_queries_attempted"], 0)
        self.assertEqual(self.manifest["course_specific_results"], 0)
        self.assertEqual(self.payload["course_material_rows"], [])

    def test_one_403_per_official_route_is_a_gap_not_a_no_material_finding(self):
        self.assertEqual(len(self.payload["sources"]), 2)
        for source in self.payload["sources"]:
            self.assertEqual(source["access_status"], "source-access-limited")
            self.assertEqual(source["direct_http_outcome"]["attempts"], 1)
            self.assertEqual(source["direct_http_outcome"]["status_code"], 403)
            self.assertEqual(source["current_term_queries_attempted"], [])
            self.assertEqual(source["course_specific_results"], [])
            self.assertIn("No term or course results", source["gap"])

    def test_penn_cached_form_shell_is_not_current_bookstore_evidence(self):
        penn = next(source for source in self.payload["sources"]
                    if source["institution"] == "University of Pennsylvania")
        self.assertIn("1.9 years old", penn["web_reader_outcome"])
        self.assertIn("Term", penn["web_reader_excerpt"])
        self.assertIn("stale", penn["web_reader_outcome"])
        self.assertIn("form labels only", penn["web_reader_scope"])


if __name__ == "__main__":
    unittest.main()
