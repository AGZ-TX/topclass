import json
import hashlib
import lzma
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from wcm_phs_catalog import CAPTURE_META, build, build_inventory, materials_payload


def course_block(title, code, description=""):
    return (f'<div class="views-row"><div class="element__toggle">{title} (3) '
            f'<span class="course__code">{code}</span></div><div class="element__hide">'
            f'<p><span>Course Director:</span> Example Name</p><p>{description}</p>'
            '</div></div>')


class WcmPhsCatalogTests(unittest.TestCase):
    def source_dir(self, directory):
        directory.mkdir(parents=True)
        pages = {
            "all-programs.html": course_block("Health Economics", "HPEC 5001", "Course readings include several papers.") +
                                 course_block("AI in Health", "HPEC 5013", "Applied machine learning in policy."),
            "ms-biostatistics-data-science.html": course_block("Health Economics", "HPEC 5001", "Course readings include several papers."),
            "ms-health-informatics-ai.html": course_block("AI in Health", "HPEC 5013", "Applied machine learning in policy."),
            "ms-health-policy-economics.html": course_block("Machine Learning Application", "HPEC 5013", "A second title under the same code."),
        }
        for name, body in pages.items():
            (directory / name).write_text(f"<html><body>{body}</body></html>", encoding="utf-8")
        return directory

    def test_public_catalog_keeps_unstated_year_program_filters_and_term_filters_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            inventory, _, manifest = build_inventory(self.source_dir(Path(temp) / "source"), "2026-09-28")
        self.assertEqual(inventory["catalog_year"], "not stated")
        self.assertEqual(manifest["unique_course_codes"], 2)
        self.assertEqual(manifest["unique_course_keys"], 3)
        self.assertEqual(manifest["course_identity_title_variant_codes"], ["HPEC 5013"])
        self.assertTrue(all(row["term_offerings"] == [] for row in inventory["courses"]))
        econ = next(row for row in inventory["courses"] if row["code"] == "HPEC 5001")
        self.assertEqual(econ["programs_in_source_filter"], ["MS in Biostatistics and Data Science"])
        self.assertIn("Fall Term", econ["term_filters_available"])
        self.assertEqual(manifest["not_a_term_schedule"], True)

    def test_material_mentions_are_not_promoted_to_books_or_knowledge(self):
        with tempfile.TemporaryDirectory() as temp:
            inventory, _, _ = build_inventory(self.source_dir(Path(temp) / "source"), "2026-09-28")
        payload, manifest = materials_payload(inventory, "2026-09-28")
        econ = next(row for row in payload["materials"] if row["course_code"] == "HPEC 5001")
        self.assertEqual(econ["status"], "ambiguous")
        self.assertEqual(econ["actual_materials_search_status"], "not-researched")
        self.assertEqual(econ["materials"], [])
        self.assertTrue(all(not item["recurrence_eligible"]
                            for item in econ["catalog_material_mentions_without_citation"]))
        self.assertFalse(manifest["knowledge_corpus_processed"])

    def test_saved_inventory_and_materials_archives_have_distinct_collections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self.source_dir(root / "source")
            inventory_dir, materials_dir = root / "inventory", root / "materials"
            manifest = build(inventory_dir, materials_dir, source, "2026-09-28")
            inventory_manifest = json.loads((inventory_dir / "manifest.json").read_text())
            material_manifest = json.loads((materials_dir / "manifest.json").read_text())
            inventory_file = next(row for row in inventory_manifest["files"] if row["collection"] == "courses")
            captures_file = next(row for row in inventory_manifest["files"] if row["collection"] == "source-captures")
            material_file = material_manifest["files"][0]
            courses = json.loads(lzma.decompress((inventory_dir / inventory_file["file"]).read_bytes()))
            captures = json.loads(lzma.decompress((inventory_dir / captures_file["file"]).read_bytes()))
            materials = json.loads(lzma.decompress((materials_dir / material_file["file"]).read_bytes()))
        self.assertEqual(len(courses["courses"]), 3)
        self.assertEqual(len(captures["captures"]), 4)
        self.assertEqual(len(materials["materials"]), 3)
        self.assertEqual(manifest["unique_course_keys"], 3)

    def test_rebuild_uses_saved_html_capture_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_pages = self.source_dir(root / "raw")
            captures = []
            for filename, metadata in CAPTURE_META.items():
                raw = (source_pages / filename).read_bytes()
                captures.append({**metadata, "http_status": 200, "response_bytes": len(raw),
                                 "response_sha256": hashlib.sha256(raw).hexdigest(),
                                 "course_rows": 0, "html": raw.decode("utf-8")})
            source = root / "saved-capture"
            source.mkdir()
            archive = lzma.compress(json.dumps({"captures": captures}).encode("utf-8"))
            (source / "course-catalog-source-captures.json.xz").write_bytes(archive)
            inventory, _, manifest = build_inventory(source, "2026-09-28")
        self.assertEqual(len(inventory["courses"]), 3)
        self.assertEqual(manifest["capture_count"], 4)


if __name__ == "__main__":
    unittest.main()
