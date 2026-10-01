import hashlib
import json
import lzma
import unittest
from pathlib import Path

from scripts.harvard_material_routes import ROOT, build_audit


class HarvardMaterialRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory = json.loads(lzma.decompress(
            (ROOT / "data/expansion/harvard-offerings-2026-27/harvard.json.xz").read_bytes()
        ))["courses"]

    def test_public_course_detail_sample_spans_all_harvard_schools_without_overclaiming_scope(self):
        report = build_audit(self.inventory, checked_on="2026-09-28")
        summary = report["summary"]
        samples = report["course_page_samples"]
        self.assertEqual(summary["public_detail_pages_sampled"], 12)
        self.assertEqual(summary["harvard_school_codes_sampled"], 11)
        self.assertEqual(summary["harvard_school_pages_with_coop_and_syllabus_links"], 11)
        self.assertEqual(summary["non_harvard_cross_registration_pages_sampled"], 1)
        self.assertFalse(summary["course_detail_page_scan_complete_for_all_8753_course_rows"])
        self.assertEqual(len({row["course_key"] for row in samples}), 12)
        for row in samples:
            self.assertTrue(row["course_detail_url"].startswith("https://my.harvard.edu/course/"))
            self.assertEqual(row["detail_page_status"], "public-detail-page-observed")
            self.assertFalse(row["materials_returned"])
        non_harvard = next(row for row in samples if row["school_code"] == "NONH")
        self.assertEqual(non_harvard["observed_material_link_labels"], ["MIT Course Listing"])
        self.assertEqual(non_harvard["material_search_status"], "ambiguous")

    def test_coop_syllabus_and_canvas_route_gaps_are_explicit_and_not_no_book_findings(self):
        report = build_audit(self.inventory, checked_on="2026-09-28")
        routes = {row["source_title"]: row for row in report["route_checks"]}
        coop = routes["The Coop course-material finder (Harvard Coop)"]
        law_coop = routes["The Coop course-material finder (Harvard Law Coop)"]
        syllabus = routes["Harvard Syllabus Explorer course route"]
        website = routes["Harvard course Website link / Canvas destination"]

        self.assertEqual(coop["status"], "source-access-limited")
        self.assertEqual(coop["observed_http_status"], 403)
        self.assertFalse(coop["items_or_isbns_returned"])
        self.assertFalse(coop["request_retried"])
        self.assertEqual(law_coop["status"], "source-access-limited")
        self.assertFalse(law_coop["items_or_isbns_returned"])
        self.assertEqual(syllabus["status"], "source-access-limited")
        self.assertEqual(syllabus["prior_unauthenticated_api_result"]["http_status"], 401)
        self.assertFalse(syllabus["materials_or_isbns_returned"])
        self.assertFalse(syllabus["request_retried"])
        self.assertEqual(website["status"], "source-access-limited")
        self.assertFalse(website["materials_or_isbns_returned"])
        hbs_catalog = routes["Harvard Business School public course-catalog route"]
        self.assertEqual(hbs_catalog["status"], "source-access-limited")
        self.assertIn("SAM Login", hbs_catalog["observed_page_result"])
        self.assertFalse(hbs_catalog["materials_or_isbns_returned"])
        self.assertEqual(report["summary"]["named_book_links_added"], 0)

    def test_saved_manifest_hashes_the_route_audit_and_preserves_existing_course_material_counts(self):
        base = ROOT / "data/expansion/harvard-materials-2026-27"
        manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
        audit_path = base / "source-route-audit.json"
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["file"] == audit_path.name)
        self.assertEqual(entry["sha256"], hashlib.sha256(audit_path.read_bytes()).hexdigest())
        self.assertEqual(entry["records"], 12)
        self.assertEqual(manifest["course_rows"], 8753)
        self.assertEqual(manifest["material_records"], 59)
        self.assertEqual(audit["summary"]["named_book_links_added"], 0)

        materials = json.loads(lzma.decompress((base / "materials-ledger.json.xz").read_bytes()))["courses"]
        self.assertEqual(len(materials), 8753)
        self.assertTrue(all(row["actual_materials_search_status"] == "source-access-limited" for row in materials))
        self.assertFalse(any(row["status"] == "searched-no-public-material" for row in materials))


if __name__ == "__main__":
    unittest.main()
