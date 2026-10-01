import hashlib
import json
import lzma
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.princeton_term_only_inventory import build_pair
from scripts.verify_expansion import verify_pair_payload


ROOT = Path(__file__).resolve().parents[1]
EXPANSION = ROOT / "data" / "expansion"
FILE = "princeton-ecampus-fall-2026-term-only.json.xz"


class PrincetonTermOnlyInventoryTests(unittest.TestCase):
    def test_builds_487_unmapped_registrar_unverified_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "princeton-materials-2026-27"
            source.mkdir()
            capture_path = EXPANSION / "princeton-materials-2026-27" / "term-only-course-identities.jsonl"
            shutil.copy2(capture_path, source / "term-only-course-identities.jsonl")
            shutil.copy2(EXPANSION / "expertise-taxonomy-v1.json", root / "expertise-taxonomy-v1.json")

            inventory_manifest, class_manifest = build_pair(root, checked_on="2026-09-28")
            inventory_dir = root / "princeton-fall-2026-ecampus-term-only"
            class_dir = root / "classified-princeton-ecampus-fall-2026-term-only"
            inventory_entry = inventory_manifest["files"][0]
            class_entry = class_manifest["files"][0]
            compressed = (inventory_dir / FILE).read_bytes()
            class_compressed = (class_dir / FILE).read_bytes()
            self.assertEqual(hashlib.sha256(compressed).hexdigest(), inventory_entry["compressed_sha256"])
            self.assertEqual(hashlib.sha256(class_compressed).hexdigest(), class_entry["compressed_sha256"])
            inventory = json.loads(lzma.decompress(compressed))
            classified = json.loads(lzma.decompress(class_compressed))
            rows = inventory["courses"]
            labels = classified["classifications"]
            original = {row["course_key"]: row for row in
                        (json.loads(line) for line in capture_path.read_text(encoding="utf-8").splitlines())}

            self.assertEqual(len(rows), 487)
            self.assertEqual(len(labels), 487)
            self.assertFalse(any(row["code"].upper().startswith("COS 597") for row in rows))
            self.assertEqual(len({row["course_key"] for row in rows}), 487)
            self.assertEqual({row["course_key"] for row in rows}, {row["course_key"] for row in labels})
            self.assertTrue(all(row["offering_status"] == "bookstore-listed/registrar-unverified" for row in rows))
            self.assertTrue(all(row["term_offerings"][0]["section_ids"] and row["source_urls"] for row in rows))
            for row in rows:
                captured = original[row["course_key"]]
                self.assertEqual(row["code"], captured["code"])
                self.assertEqual(row["title"], captured["eCampus_course_title_as_displayed"])
                self.assertEqual(row["bookstore_selection_ids"], captured["section_ids"])
                self.assertEqual(row["source_urls"], captured["course_result_urls"])
            self.assertTrue(all(row["primary_academic_area"] == "other-academic-subject" for row in labels))
            self.assertTrue(all(row["expertise_tags"] == [] and row["classification_status"] == "needs-review"
                                for row in labels))
            self.assertEqual(inventory_manifest["excluded_ambiguous_catalog_matches"]["count"], 7)

            taxonomy = json.loads((root / "expertise-taxonomy-v1.json").read_text(encoding="utf-8"))
            report = verify_pair_payload(inventory, classified, taxonomy)
            self.assertEqual(report["records"], 487)
            self.assertEqual(report["review_needed"], 487)


if __name__ == "__main__":
    unittest.main()
