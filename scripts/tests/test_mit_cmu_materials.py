import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import mit_cmu_materials
from materials_ledger import recurrence


class MitCmuMaterialsTests(unittest.TestCase):
    def test_catalog_only_resource_types_do_not_claim_a_named_book(self):
        course = {
            "course_key": "mit:test:1",
            "course_record_id": "MIT:test",
            "code": "TEST",
            "title": "Test Course",
            "catalog_department": "Test",
            "catalog_year": "2026-27",
            "source_url": "https://catalog.mit.edu/subjects/test/",
            "description": "Students read and discuss research papers and textbook chapters.",
        }
        row = mit_cmu_materials.screen_course(course, "MIT", "2026-09-27")
        self.assertEqual(row["status"], "searched-no-book-evidence")
        self.assertEqual(row["status_scope"], "official_catalog_course_description_only")
        self.assertIsNone(next(m for m in row["materials"] if m["resource_type"] == "research papers")["exact_source_title"])
        self.assertEqual(row["syllabus_search_status"], "not-researched")

    def test_named_book_has_catalog_citation_and_source_evidence(self):
        catalog = mit_cmu_materials.load_catalog(mit_cmu_materials.CMU_FILE, "CMU")
        course = next(c for c in catalog["courses"] if c["code"] == "79-248")
        row = mit_cmu_materials.screen_course(course, "CMU", "2026-09-27")
        self.assertEqual(row["status"], "found")
        titles = {m["exact_source_title"] for m in row["materials"]}
        self.assertIn("Lincoln's Constitution", titles)
        self.assertIn("The Law of Presidential Impeachment", titles)
        self.assertTrue(all(m["source_url"] == course["source_url"] for m in row["materials"]))

    def test_previous_term_book_examples_are_visible_but_not_recurrence_eligible(self):
        catalog = mit_cmu_materials.load_catalog(mit_cmu_materials.MIT_FILE, "MIT")
        course = next(c for c in catalog["courses"] if c["code"] == "21L.320")
        row = mit_cmu_materials.screen_course(course, "MIT", "2026-09-27")
        self.assertEqual({m["exact_source_title"] for m in row["materials"]},
                         {"Moby-Dick", "Canterbury Tales", "The Faerie Queene"})
        self.assertTrue(all(not m["recurrence_eligible"] for m in row["materials"]))
        repeated_as_current = dict(row["materials"][0], recurrence_eligible=True)
        other = {"course_key": "mit:other", "institution": "MIT", "code": "OTHER",
                 "title": "Other course", "materials": [repeated_as_current]}
        entry = {"course_key": row["course_key"], "institution": row["university"],
                 "code": row["course_code"], "title": row["course_title"], "materials": row["materials"]}
        self.assertEqual(recurrence([entry, other]), [])

    def test_broken_course_site_is_separate_from_catalog_evidence(self):
        catalog = mit_cmu_materials.load_catalog(mit_cmu_materials.CMU_FILE, "CMU")
        course = next(c for c in catalog["courses"] if c["code"] == "10-703")
        row = mit_cmu_materials.screen_course(course, "CMU", "2026-09-27")
        self.assertEqual(row["status"], "source-access-limited")
        self.assertIn("HTTP 404", row["course_specific_material_search_note"])
        self.assertTrue(row["materials"])
        self.assertEqual(row["syllabus_search_status"], "not-researched")

    def test_written_ledger_covers_all_unique_catalog_course_keys(self):
        path = ROOT / "data/expansion/mit-cmu-materials-2026-27"
        manifest = json.loads((path / "manifest.json").read_text())
        with lzma.open(path / "mit-cmu-materials.json.xz", "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        mit_cmu_materials.validate_ledger(payload, manifest)
        self.assertEqual(manifest["institution_course_counts"], {"MIT": 6004, "CMU": 4051})
        self.assertEqual(manifest["total_course_keys"], 10055)
        self.assertEqual(len({r["course_key"] for r in payload["courses"]}), 10055)
        self.assertEqual(manifest["syllabi_systematically_searched"], 0)
        self.assertEqual(manifest["consolidated_recurrence_eligible_named_material_record_count"],
                         sum(bool(item.get("exact_source_title") and item.get("recurrence_eligible"))
                             for row in payload["courses"] for item in row["materials"]))
        augmented_design = next(row for row in payload["courses"]
                                if row["course_code"] == "05-312")
        assigned_title = "Augmenting Human Intellect: A Conceptual Framework"
        assigned = next(item for item in augmented_design["materials"]
                        if item.get("exact_source_title") == assigned_title)
        self.assertTrue(assigned["recurrence_eligible"])
        self.assertEqual(assigned["assignment_role"], "assigned pre-class reading")

    def test_course_site_scan_keeps_rate_limit_and_unvisited_gaps(self):
        path = ROOT / "data/expansion/mit-cmu-materials-2026-27"
        manifest = json.loads((path / "manifest.json").read_text())
        with lzma.open(path / "linked-course-site-checks.json.xz", "rt", encoding="utf-8") as stream:
            checks = json.load(stream)
        scan = manifest["course_site_scan"]
        self.assertEqual(scan["unique_urls"], 327)
        self.assertEqual(scan["requests_retried"], 0)
        self.assertIn("rate-limit signal", scan["stopped_reason"])
        self.assertEqual(len(checks["pages"]), 327)
        rate_limited = [page for page in checks["pages"] if page["status"] == "rate-limited"]
        self.assertEqual(len(rate_limited), 1)
        self.assertEqual(rate_limited[0]["source_url"], "https://soa.cmu.edu/")
        self.assertTrue(rate_limited[0]["retry_after_seen"])
        self.assertTrue(any(page["status"] == "not-researched" and "not requested" in page.get("note", "").lower()
                            for page in checks["pages"]))


if __name__ == "__main__":
    unittest.main()
