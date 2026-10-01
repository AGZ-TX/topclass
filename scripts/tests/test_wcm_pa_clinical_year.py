import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from wcm_pa_clinical_year import COURSES, SOURCE_URL, build


class WcmPaClinicalYearTests(unittest.TestCase):
    def test_ten_required_rotations_and_five_unnamed_elective_slots_are_separate(self):
        inventory, requirements, materials, manifest, material_manifest = build("2026-09-28")
        self.assertEqual(len(inventory["courses"]), 10)
        self.assertEqual(len(requirements["program_requirements"]), 1)
        self.assertEqual(requirements["program_requirements"][0]["requirement_count"], 5)
        self.assertEqual(requirements["program_requirements"][0]["named_course_keys"], [])
        self.assertTrue(all(row["degree_role"].startswith("Required") for row in inventory["courses"]))
        self.assertTrue(all(row["term_offerings"] == [] for row in inventory["courses"]))
        self.assertEqual(manifest["catalog_year"], "2026-27")
        self.assertEqual(manifest["unnamed_elective_slots"], 5)
        self.assertTrue(manifest["not_a_general_course_catalog"])
        self.assertEqual(len(materials["materials"]), 10)
        self.assertTrue(all(row["status"] == "source-access-limited" for row in materials["materials"]))
        self.assertTrue(all(row["actual_materials_search_status"] == "not-researched"
                            for row in materials["materials"]))
        self.assertEqual(material_manifest["status_counts"], {"source-access-limited": 10})

    def test_required_rotation_codes_and_source_provenance_are_preserved(self):
        inventory, _, _, manifest, _ = build("2026-09-28")
        self.assertEqual([row["code"] for row in inventory["courses"]], [row[0] for row in COURSES])
        self.assertTrue(all(row["source_url"] == SOURCE_URL for row in inventory["courses"]))
        self.assertTrue(all(row["rotation_duration"] == "Four-weeks" for row in inventory["courses"]))
        self.assertIn("ten required", manifest["source_capture"]["evidence_excerpt"])
        self.assertIn("five elective", manifest["source_capture"]["evidence_excerpt"])

    def test_saved_program_requirements_and_course_archives_match_manifest_hashes(self):
        root = Path(__file__).resolve().parents[2] / "data" / "expansion"
        inventory_dir = root / "wcm-pa-clinical-year-2026-27"
        manifest = json.loads((inventory_dir / "manifest.json").read_text(encoding="utf-8"))
        archives = {}
        for entry in manifest["files"]:
            compressed = (inventory_dir / entry["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
            payload = json.loads(lzma.decompress(compressed))
            collection = entry["collection"]
            collection_field = {
                "courses": "courses",
                "program-requirements": "program_requirements",
                "source-captures": "captures",
            }[collection]
            rows = payload.get(collection_field, [])
            self.assertEqual(len(rows), entry["records"])
            archives[collection] = rows
        self.assertEqual(len(archives["courses"]), 10)
        self.assertEqual(archives["program-requirements"][0]["requirement_count"], 5)
        self.assertEqual(len(archives["source-captures"]), 1)


if __name__ == "__main__":
    unittest.main()
