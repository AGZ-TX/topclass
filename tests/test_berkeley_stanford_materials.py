import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from berkeley_stanford_materials import (
    make_row,
    load_inventory,
)

ROOT = Path(__file__).resolve().parents[1]


def course(code, description, institution="Stanford University"):
    return {
        "institution": institution,
        "course_key": f"{institution.lower().replace(' ', '-')}:example:{code}",
        "code": code,
        "title": "Test course",
        "description": description,
        "catalog_year": "2026-27",
        "catalog_name": "2026-27 catalog",
        "catalog_snapshot_date": "2026-09-27",
        "catalog_views": [{
            "catalog_name": "2026-27 catalog",
            "catalog_scope": "annual catalog",
            "catalog_id": "test-id",
            "source_url": "https://example.edu/courses",
            "checked_on": "2026-09-27",
        }],
        "source_urls": ["https://example.edu/courses"],
        "source_url": "https://example.edu/courses",
    }


class BerkeleyStanfordMaterialsTests(unittest.TestCase):
    def test_specific_textbook_from_official_catalog_description_is_found(self):
        row = make_row(course("BIO102", 'Lectures follow the textbook "Principles of Neurobiology" written by the instructor.'), "2026-09-27")
        self.assertEqual(row["status"], "found")
        self.assertEqual(row["materials"][0]["exact_source_title_or_citation"], "Principles of Neurobiology")
        self.assertIn("textbook", row["materials"][0]["evidence_excerpt"].lower())
        self.assertEqual(row["materials"][0]["source_url"], "https://example.edu/courses")

    def test_named_readings_are_preserved_as_exact_source_evidence(self):
        row = make_row(course("ENGLISH5GA", "Primary texts include Hamlet, As You Like It, and Richard III."), "2026-09-27")
        self.assertEqual(row["status"], "found")
        self.assertEqual(
            {item["exact_source_title_or_citation"] for item in row["materials"]},
            {"Hamlet", "As You Like It", "Richard III"},
        )

    def test_specific_titles_in_a_catalog_reading_list_are_material_evidence(self):
        row = make_row(course("AFRICAAM146", "Course texts include NK Jemisin's The Fifth Season, Mariama Diallo's Master, Nnedi Okorafor's Binti, and Janelle Monae's Dirty Computer."), "2026-09-27")
        self.assertEqual(row["status"], "found")
        self.assertIn("The Fifth Season", {item["exact_source_title_or_citation"] for item in row["materials"]})

    def test_catalog_described_core_text_citation_is_preserved(self):
        description = "The course draws on readings from one core text (Matson et al. 2016) as well as published literature and case studies."
        row = make_row(course("SUST210", description), "2026-09-27")
        self.assertEqual(row["status"], "found")
        self.assertIn("Matson et al. 2016", [item["exact_source_title_or_citation"] for item in row["materials"]])

    def test_generic_textbook_mention_is_ambiguous_not_a_no_book_finding(self):
        row = make_row(course("ECON108", "This course teaches from a textbook written by an economist."), "2026-09-27")
        self.assertEqual(row["status"], "ambiguous")
        self.assertEqual(row["materials"], [])
        self.assertIn("does not identify", row["status_evidence"])

    def test_catalog_only_absence_uses_book_evidence_status(self):
        row = make_row(course("AA101", "An introduction to the fundamental principles of compressible flow."), "2026-09-27")
        self.assertEqual(row["status"], "searched-no-book-evidence")
        self.assertIn("does not establish", row["status_evidence"])

    def test_missing_catalog_description_is_not_researched(self):
        row = make_row(course("LAW000", ""), "2026-09-27")
        self.assertEqual(row["status"], "not-researched")

    def test_berkeley_bookstore_failure_is_access_limited(self):
        row = make_row(course("COMPSCI168", "Introduction to network protocols.", "UC Berkeley"), "2026-09-27")
        self.assertEqual(row["status"], "source-access-limited")
        self.assertIn("not located", row["identified_material_lookup"]["evidence_excerpt"])
        self.assertIn("not evidence", row["status_evidence"])

    def test_materials_source_is_separate_from_processed_knowledge(self):
        row = make_row(course("BIO102", 'Lectures follow the textbook "Principles of Neurobiology".'), "2026-09-27")
        self.assertFalse(row["knowledge_processed"])
        self.assertEqual(row["materials"][0]["source_scope"], "Annual catalog description; a term-specific syllabus or bookstore adoption was not verified by this item.")

    def test_unnamed_second_material_mention_is_preserved_alongside_found_title(self):
        description = "There are two required texts for the course, first, Brazilian educator Paolo Freire's Pedagogy of the Oppressed. The second texts are essays by bell hooks."
        row = make_row(course("COMPLIT15SC", description), "2026-09-27")
        self.assertEqual(row["status"], "found")
        self.assertIn("Pedagogy of the Oppressed", [item["exact_source_title_or_citation"] for item in row["materials"]])
        self.assertTrue(any("bell hooks" in excerpt for excerpt in row["catalog_material_mentions_without_citation"]))

    def test_all_inventory_keys_and_generated_snapshot_are_aligned(self):
        source_dir = ROOT / "data" / "expansion" / "course-inventory-2026-27"
        _, courses = load_inventory(source_dir)
        out_dir = ROOT / "data" / "expansion" / "berkeley-stanford-materials-2026-27"
        manifest = json.loads((out_dir / "manifest.json").read_text())
        entry = manifest["files"][0]
        data = (out_dir / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), entry["compressed_sha256"])
        ledger = json.loads(lzma.decompress(data))["materials"]
        self.assertEqual(len(courses), len(ledger))
        self.assertEqual({course["course_key"] for course in courses}, {row["course_key"] for row in ledger})
        self.assertEqual(len(ledger), len({row["course_key"] for row in ledger}))


if __name__ == "__main__":
    unittest.main()
