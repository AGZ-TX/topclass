import unittest
import json
import lzma

from scripts.yale_professional_materials import build_ledger, read_inventory, scan_description
from scripts.yale_professional_materials import ROOT


def course(key, title, description="", *, scope="catalog-description", terms=None, url="https://catalog.yale.edu/example/"):
    return {
        "course_key": key,
        "course_record_id": key,
        "institution": "Yale University",
        "school_id": "example",
        "school": "Yale University",
        "code": "EXMP 1000",
        "title": title,
        "description": description,
        "catalog_year": "2026-27",
        "record_scope": scope,
        "catalog_term_labels": terms or [],
        "catalog_department": "Example",
        "parse_status": "parsed",
        "source_url": url,
        "source_urls": [url],
        "source_course_heading": "EXMP 1000, " + title,
    }


class YaleProfessionalMaterialsTests(unittest.TestCase):
    def test_named_reader_and_standards_keep_their_source_roles_and_limits(self):
        row = course(
            "yale-professional:example:1",
            "Knowledge Sources",
            "The basis for the course is a new Theological Bach Reader (translated and edited by Markus Rathey). "
            "Tools are summarized in the Open Standards for the Practice of Conservation (http://cmp-openstandards.org).",
        )
        materials, _ = scan_description(row, "2026-09-27")
        self.assertEqual({item["resource_title"] for item in materials}, {
            "Theological Bach Reader", "Open Standards for the Practice of Conservation",
        })
        bach = next(item for item in materials if item["resource_title"] == "Theological Bach Reader")
        self.assertEqual(bach["creators_as_stated"], ["Markus Rathey"])
        self.assertIn("basis for the course", bach["material_role_in_source"])
        self.assertIn("does not label it required or optional", bach["assigned_vs_suggested_wording"])
        standards = next(item for item in materials if item["resource_title"].startswith("Open Standards"))
        self.assertEqual(standards["resource_url_as_stated"], "http://cmp-openstandards.org")
        self.assertTrue(all(item["recurrence_eligible"] for item in materials))

    def test_catalog_statements_are_preserved_but_not_resources(self):
        row = course(
            "yale-professional:example:2",
            "Unnamed Readings",
            "In place of a textbook, students will read approximately 400 pages of legal contracts and engineering reports. "
            "Assigned readings include review articles and papers from the primary literature.",
        )
        materials, statements = scan_description(row, "2026-09-27")
        self.assertEqual(materials, [])
        self.assertTrue(any(item["type"] == "textbook requirement statement" for item in statements))
        self.assertTrue(any(item["type"] == "assigned reading statement" for item in statements))
        self.assertTrue(all(item["recurrence_eligible"] is False for item in statements))

    def test_titles_and_generic_reading_lists_do_not_become_named_resources(self):
        row = course(
            "yale-professional:example:3",
            "Books and Reading Lists",
            "The course discusses books as cultural objects. A reading list will be circulated through Canvas.",
        )
        materials, statements = scan_description(row, "2026-09-27")
        self.assertEqual(materials, [])
        self.assertEqual(len(statements), 1)
        self.assertFalse(statements[0]["recurrence_eligible"])

    def test_ledger_keeps_term_scope_and_missing_description_gaps_separate(self):
        term = course("yale-professional:example:4", "Fall Listing",
                      "Assigned readings include articles from the primary literature.",
                      scope="term-offering-listing", terms=["Fall 2026"])
        title_only = course("yale-professional:example:5", "Title-only reference", "",
                            scope="title-only-course-reference")
        ledger, manifest = build_ledger([term, title_only], checked_on="2026-09-27")
        entries = {item["course_key"]: item for item in ledger["materials"]}
        self.assertEqual(entries[term["course_key"]]["status"], "searched-no-book-evidence")
        self.assertEqual(entries[term["course_key"]]["record_scope"], "term-offering-listing")
        self.assertEqual(entries[term["course_key"]]["catalog_term_labels"], ["Fall 2026"])
        self.assertEqual(entries[title_only["course_key"]]["status"], "not-researched")
        self.assertFalse(entries[title_only["course_key"]]["captured_description_checked"])
        self.assertEqual(manifest["course_identity_entries"], 2)

    def test_reader_recurrence_candidate_preserves_both_course_keys(self):
        description = "The basis for the course is a new Theological Bach Reader (translated and edited by Markus Rathey)."
        first = course("yale-professional:music:reader", "Bach Seminar", description,
                       url="https://bulletin.yale.edu/music/courses/")
        second = course("yale-professional:divinity:reader", "Theologians and Bach", description,
                        url="https://catalog.yale.edu/div/courses/")
        ledger, manifest = build_ledger([first, second], checked_on="2026-09-27")
        self.assertEqual(len(ledger["materials"]), 2)
        group = next(item for item in manifest["recurrent_resource_candidate_groups"]
                     if item["resource_title"] == "Theological Bach Reader")
        self.assertEqual(group["course_count"], 2)
        self.assertEqual(set(group["course_keys"]), {first["course_key"], second["course_key"]})

    def test_saved_ledger_covers_every_registered_inventory_key(self):
        source_path = ROOT / "data" / "expansion" / "yale-professional-catalogs-2026-27" / "yale-professional.json.xz"
        courses, _ = read_inventory(source_path)
        ledger_dir = ROOT / "data" / "expansion" / "yale-professional-materials-2026-27"
        manifest = json.loads((ledger_dir / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        payload = json.loads(lzma.decompress((ledger_dir / entry["file"]).read_bytes()))
        self.assertEqual(entry["records"], 2034)
        self.assertEqual(len(payload["materials"]), len(courses))
        self.assertEqual({row["course_key"] for row in payload["materials"]},
                         {row["course_key"] for row in courses})
        self.assertEqual(manifest["status_counts"], {
            "found": 6, "not-researched": 1000, "searched-no-book-evidence": 1028,
        })


if __name__ == "__main__":
    unittest.main()
