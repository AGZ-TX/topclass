import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import cmu_graduate_materials as materials


class CMUGraduateMaterialsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory, cls.undergraduate, cls.source_sha = materials.load_inputs(
            materials.CATALOG_FILE, materials.UNDERGRAD_FILE)
        cls.payload, cls.manifest = materials.build_ledger(
            cls.inventory, cls.undergraduate, cls.source_sha, "2026-09-27")
        materials.validate(cls.payload, cls.manifest,
                           {row["course_key"] for row in cls.inventory["courses"]})
        cls.by_key = {row["course_key"]: row for row in cls.payload["courses"]}

    def test_one_row_per_grad_identity_and_exact_shared_undergraduate_keys(self):
        source_keys = {row["course_key"] for row in self.inventory["courses"]}
        undergrad_keys = {row["course_key"] for row in self.undergraduate["courses"]}
        self.assertEqual(set(self.by_key), source_keys)
        links = [row for row in self.payload["courses"]
                 if row["undergraduate_identity_link"]["status"] == "exact-shared-course-key"]
        self.assertEqual(len(links), 533)
        self.assertTrue(all(row["undergraduate_identity_link"]["undergraduate_course_key"] == row["course_key"]
                            and row["course_key"] in undergrad_keys for row in links))

    def test_code_title_conflicts_are_kept_unlinked(self):
        conflicts = [row for row in self.payload["courses"]
                     if row["undergraduate_identity_link"]["status"] == "code-title-conflict-no-merge"]
        self.assertEqual(len(conflicts), 83)
        self.assertTrue(all(row["undergraduate_identity_link"]["undergraduate_course_key"] is None
                            for row in conflicts))

    def test_blank_description_is_not_researched_and_title_is_not_evidence(self):
        row = next(row for row in self.inventory["courses"] if not row.get("description"))
        result = materials.screen_course(dict(row, title="Textbook and Reading List"),
                                         {course["course_key"] for course in self.undergraduate["courses"]},
                                         "2026-09-27")
        self.assertEqual(result["status"], "not-researched")
        self.assertEqual(result["materials"], [])
        self.assertEqual(result["catalog_material_mentions_without_citation"], [])
        self.assertEqual(result["catalog_description_material_check_status"], "not-researched")

    def test_named_books_keep_recommended_not_required_role_and_bibliographic_evidence(self):
        row = self.by_key["cmu:16-720:8098437779ea"]
        titles = {item["exact_source_title"]: item for item in row["materials"]}
        first = titles["Computer Vision Algorithms and Applications"]
        second = titles["Computer Vision: A Modern Approach"]
        self.assertEqual(first["isbn"], "978-1-84882-934-3")
        self.assertEqual(second["isbn"], "0-13-085198-1")
        self.assertTrue(first["recurrence_eligible"] and second["recurrence_eligible"])
        self.assertIn("recommended but not required", first["assignment_role"].lower())
        self.assertIn("ISBN", first["evidence_excerpt"])
        self.assertTrue(all(item["source_url"].startswith("https://") for item in (first, second)))

    def test_frameworks_kits_and_software_are_captured_without_book_recurrence_claims(self):
        sustainability = self.by_key["cmu:09-710:ac762f711e8a"]["materials"]
        self.assertEqual({item["exact_source_title"] for item in sustainability}, {
            "Sustainability Compass", "Code of Sustainability Ethics",
            "Framework for Strategic Sustainable Development (FSSD)",
            "Bookcase of Green Science Challenges",
        })
        kit = self.by_key["cmu-graduate:16-722:1a6bca9afdff5802"]["materials"][0]
        self.assertEqual(kit["exact_source_title"], "Arduino kit")
        self.assertFalse(kit["recurrence_eligible"])
        libraries = self.by_key["cmu:16-725:1c9b4bacb399"]["materials"]
        self.assertEqual({item["exact_source_title"] for item in libraries},
                         {"Insight Toolkit (ITK)", "SimpleITK"})
        self.assertTrue(all(not item["recurrence_eligible"] for item in libraries))

    def test_generic_material_mentions_are_separate_and_recurrence_ineligible(self):
        row = self.by_key["cmu:03-763:589ac321cb95"]
        self.assertEqual(row["materials"], [])
        mentions = row["catalog_material_mentions_without_citation"]
        self.assertTrue(any(item["statement_type"] == "research papers" for item in mentions))
        self.assertTrue(all(item["recurrence_eligible"] is False and item["evidence_excerpt"]
                            for item in mentions))

    def test_student_paper_assignments_are_not_misread_as_materials(self):
        fake = {
            "course_key": "cmu:test:assignment", "code": "TEST", "title": "Test",
            "description": "Students write a final research paper and submit a proposal.",
            "source_url": "https://www.cmu.edu/example", "source_urls": ["https://www.cmu.edu/example"],
            "undergraduate_catalog_overlap": False,
        }
        row = materials.screen_course(fake, set(), "2026-09-27")
        self.assertEqual(row["status"], "searched-no-book-evidence")
        self.assertEqual(row["catalog_material_mentions_without_citation"], [])

    def test_course_urls_are_recorded_but_never_opened_or_counted_as_recurrent_resources(self):
        row = self.by_key["cmu-graduate:10-701:cc02f03f13c6d8d2"]
        url = next(item for item in row["materials"] if item["resource_type"] == "course resource URL")
        self.assertEqual(url["material_url"], "https://docs.google.com/document/d/1Y0Jx_tcINWQrWJx31WGEQSsUs059OUMmPIVSeyxNdeM/edit")
        self.assertFalse(url["recurrence_eligible"])
        self.assertIn("not opened", url["assignment_role"])

    def test_written_snapshot_checksums_and_coverage(self):
        folder = ROOT / "data/expansion/cmu-graduate-materials-2026-27"
        manifest = json.loads((folder / "manifest.json").read_text())
        item = manifest["files"][0]
        import hashlib
        raw = (folder / item["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), item["compressed_sha256"])
        saved = json.loads(lzma.decompress(raw))
        materials.validate(saved, manifest, set(self.by_key))
        self.assertEqual(manifest["total_course_keys"], 2152)
        self.assertEqual(manifest["exact_shared_undergraduate_identity_count"], 533)
        self.assertEqual(manifest["course_descriptions_with_text"], 201)
        self.assertEqual(manifest["course_descriptions_not_captured"], 1951)
        self.assertEqual(manifest["new_web_requests"], 0)


if __name__ == "__main__":
    unittest.main()
