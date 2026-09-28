import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import columbia_supplemental_materials as supplemental


class ColumbiaSupplementalMaterialsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = ROOT / "data/expansion/columbia-supplemental-materials-2026-27"
        cls.manifest = json.loads((cls.folder / "manifest.json").read_text())
        entry = cls.manifest["files"][0]
        cls.compressed = (cls.folder / entry["file"]).read_bytes()
        cls.data = json.loads(lzma.decompress(cls.compressed))
        cls.rows = {row["course_key"]: row for row in cls.data["courses"]}
        cls.captures = json.loads((cls.folder / "source-captures.json").read_text())
        cls.sources = {row["source_id"]: row for row in cls.captures["sources"]}

    def test_manifest_uses_standard_material_collection_and_hash(self):
        entry = self.manifest["files"][0]
        self.assertEqual(entry["collection"], "materials")
        self.assertEqual(entry["records"], len(self.rows))
        self.assertEqual(entry["compressed_bytes"], len(self.compressed))
        self.assertEqual(entry["compressed_sha256"], hashlib.sha256(self.compressed).hexdigest())
        self.assertEqual(self.manifest["source_capture_sha256"], hashlib.sha256(
            (self.folder / "source-captures.json").read_bytes()).hexdigest())
        self.assertNotIn("source-captures.json", {item["file"] for item in self.manifest["files"]})

    def test_every_course_key_is_unique_and_every_material_has_direct_source_evidence(self):
        self.assertEqual(len(self.rows), 91)
        self.assertEqual(len(self.rows), len(self.data["courses"]))
        self.assertEqual(self.data["status_counts"], {
            "found": 5,
            "not-researched": 5,
            "searched-no-book-evidence": 73,
            "searched-no-public-material": 5,
            "source-access-limited": 3,
        })
        for row in self.data["courses"]:
            material_keys = set()
            for item in row["materials"]:
                self.assertIn(item["source_id"], self.sources)
                self.assertTrue(item["source_url"])
                self.assertTrue(item["evidence_excerpt"])
                self.assertNotEqual(item["evidence_location"], "No matching text in saved capture")
                self.assertTrue(item["citation_as_listed"])
                self.assertNotIn(item["material_identity_key"], material_keys)
                material_keys.add(item["material_identity_key"])
        links = sum(len(row["materials"]) for row in self.data["courses"])
        unique_candidates = len({item["material_identity_key"] for row in self.data["courses"] for item in row["materials"]})
        self.assertEqual(links, self.data["course_resource_link_count"])
        self.assertEqual(unique_candidates, self.data["unique_material_candidate_count"])

    def test_historical_spring_2022_biol_syllabus_stays_separate_from_fall_2026(self):
        row = self.rows["columbia:fas:BIOL UN3005:b37e471ed125"]
        self.assertEqual(row["status"], "found")
        self.assertEqual(len(row["materials"]), 13)
        self.assertTrue(all(item["source_academic_term"] == "Spring 2022" for item in row["materials"]))
        required = next(item for item in row["materials"] if item["exact_source_title"] == "Lectures in Neuroscience")
        self.assertIn("Required", required["assignment_role"])
        recommended = next(item for item in row["materials"] if item["exact_source_title"] == "Neuroscience")
        self.assertIn("Recommended", recommended["assignment_role"])
        paper = next(item for item in row["materials"] if item["exact_source_title"] == "Energy at the threshold of vision")
        self.assertIn("recitation", paper["assignment_role"])
        self.assertFalse(any("Fall 2026" in item["term_scope"] for item in row["materials"]))

    def test_fall_2026_syllabi_keep_assigned_and_optional_materials_distinct(self):
        a4441 = self.rows["columbia:gsapp:ARCH4441:3f3a15a6dfff"]
        self.assertEqual(a4441["status"], "found")
        self.assertTrue(all(item["source_academic_term"] == "Fall 2026" for item in a4441["materials"]))
        self.assertTrue(any("may include" in item["assignment_role"] for item in a4441["materials"]))
        self.assertTrue(any(item["recurrence_eligible"] for item in a4441["materials"]))

        arch6982 = self.rows["columbia:gsapp:ARCH6982:5b7418788d24"]
        self.assertEqual(arch6982["status"], "found")
        self.assertEqual(sum(item["assigned_or_suggested"] == "Required reading." for item in arch6982["materials"]), 6)
        self.assertTrue(any("non-exhaustive deeper-reading" in item["assignment_role"].casefold()
                            and not item["recurrence_eligible"] for item in arch6982["materials"]))

    def test_biot_recommendations_are_not_mislabeled_required_or_current(self):
        row = self.rows["columbia:fas:BIOT GU4180:40ae34965c44"]
        pharmagellan = next(item for item in row["materials"]
                            if item["exact_source_title"] == "The Pharmagellan Guide to Biotech Forecasting and Valuation")
        self.assertIn("not mandatory", pharmagellan["assignment_role"])
        self.assertEqual(pharmagellan["source_academic_term"], "Undated")
        student_rec = next(item for item in row["materials"]
                           if item["exact_source_title"] == "Columbia University versus Illumina on DNA patents")
        self.assertFalse(student_rec["recurrence_eligible"])
        self.assertIn("Student recommendation", student_rec["assignment_role"])
        self.assertIn("Evolution of VF Funding", {item["exact_source_title"] for item in row["materials"]})

    def test_access_gaps_and_title_only_sipa_rows_are_not_presented_as_no_material(self):
        self.assertEqual(self.rows["columbia:fas:BIOL UN3050:c7ff52b603b7"]["status"], "source-access-limited")
        self.assertEqual(self.rows["columbia:gsapp:PLAN6923:f84e15b1cb71"]["status"], "source-access-limited")
        self.assertEqual(self.rows["columbia:gsapp:PLAN6928:ed798f700c89"]["status"], "source-access-limited")
        access_ids = {item["source_id"] for item in self.data["source_access_gaps"]}
        self.assertIn("columbia-bookstore-course-search", access_ids)
        self.assertIn("columbia-registrar-textbook-feed", access_ids)
        self.assertIn("sipa-current-and-archived-syllabi", access_ids)
        sipa_title_only = [row for row in self.data["courses"]
                           if row["school_scope"] == "School of International and Public Affairs"
                           and row["status"] == "not-researched"]
        self.assertEqual(len(sipa_title_only), 5)
        self.assertTrue(all(not row["materials"] for row in sipa_title_only))
        self.assertTrue(all("title" in " ".join(row["gaps"]).casefold() for row in sipa_title_only))


if __name__ == "__main__":
    unittest.main()
