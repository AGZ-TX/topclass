import hashlib
import json
import lzma
import unittest
from pathlib import Path

from scripts.dartmouth_materials import parse_banner_field


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "expansion" / "dartmouth-materials-2026-27"


class DartmouthMaterialsTests(unittest.TestCase):
    def parse(self, text):
        return parse_banner_field(
            {"course_key": "dartmouth:test 1", "code": "TEST 1"}, text,
            source_url="https://courses.dartmouth.edu/search/?p=TEST001",
            checked_on="2026-09-28",
        )

    def test_italic_titles_align_to_each_isbn_and_authors(self):
        materials, statements, status, _ = self.parse(
            'Jesmyn Ward, <i>Salvage the Bones.</i> ISBN: 1608196267<br/>'
            'Toni Morrison, <i>Sula.</i> ISBN: 1400033438'
        )
        self.assertEqual(status, "found")
        self.assertEqual([(m["resource_title"], m["authors"], m["isbn"]) for m in materials], [
            ("Salvage the Bones.", "Jesmyn Ward", "9781608196265"),
            ("Sula.", "Toni Morrison", "9781400033430"),
        ])
        self.assertTrue(all(m["evidence_excerpt"].startswith("Jesmyn Ward") for m in materials))
        self.assertEqual(statements[0]["type"], "raw Required Materials field statement")

    def test_alternative_isbns_share_explicit_title_and_heading_role(self):
        materials, _, status, _ = self.parse(
            "For CS59, required • Programming Language Pragmatics, either Fourth Edition "
            "or Fifth Edition. ISBN: 9780124104099 (4th) / 9780323999663 (5th). "
            "• Language Implementation Patterns: Create Your Own Domain-Specific Languages. "
            "ISBN: 9781934356456. CS59 Supplemental (recommended, but not required) "
            "• The Definitive ANTLR 4 Reference. ISBN: 9781934356999"
        )
        self.assertEqual(status, "found")
        self.assertEqual([m["resource_title"] for m in materials], [
            "Programming Language Pragmatics",
            "Programming Language Pragmatics",
            "Language Implementation Patterns: Create Your Own Domain-Specific Languages",
            "The Definitive ANTLR 4 Reference",
        ])
        self.assertEqual(materials[0]["assignment_role"], "required")
        self.assertEqual(materials[1]["assignment_role"], "required")
        self.assertIn("preceding materials-section heading", materials[2]["assignment_role"])
        self.assertEqual(materials[3]["assignment_role"], "recommended")

    def test_title_label_stops_before_url_and_no_book_is_a_statement(self):
        materials, _, status, _ = self.parse(
            "Textbook(s) Required: Title: Vista https://vistahigherlearning.com/school/dartmouth "
            "Publisher: Vista Higher Learning Price: Wait for instructions"
        )
        self.assertEqual(status, "found")
        self.assertEqual(materials[0]["resource_title"], "Vista")

        materials, statements, status, _ = self.parse("No required textbooks.")
        self.assertEqual(materials, [])
        self.assertEqual(status, "explicit-no-textbook-stated")
        self.assertEqual(statements[0]["type"], "no-textbook statement")
        self.assertFalse(statements[0]["recurrence_eligible"])

    def test_placeholder_does_not_become_a_no_material_finding(self):
        materials, statements, status, _ = self.parse("Varies by section")
        self.assertEqual(materials, [])
        self.assertEqual(statements[0]["type"], "section-specific materials statement")
        self.assertEqual(status, "ambiguous")

    def test_generated_ledger_has_unique_course_keys_and_verified_hash(self):
        manifest = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        archive = OUTPUT / entry["file"]
        compressed = archive.read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["materials"]
        self.assertEqual(len(rows), entry["records"])
        self.assertEqual(len(rows), 5208)
        keys = [row["course_key"] for row in rows]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(manifest["fall_2026_timetable_course_keys"], 1321)
        self.assertEqual(manifest["fall_2026_banner_field_blank_count"], 806)
        self.assertEqual(manifest["public_hums_named_work_records"], 28)
        self.assertEqual(manifest["public_cosc10_course_page_material_records"], 4)
        cosc10 = next(row for row in rows if row["course_key"] == "dartmouth:cosc 10")
        self.assertEqual(len(cosc10["materials"]), 4)
        self.assertEqual({material["resource_title"] for material in cosc10["materials"]}, {
            "CS 1 notes by Balkcom et al.", "Python 3 documentation",
            "Lark documentation", "NetworkX documentation",
        })
        self.assertTrue(all(material["source_url"].endswith("00_course/about/")
                            for material in cosc10["materials"]))


if __name__ == "__main__":
    unittest.main()
