import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import columbia_other_schools_materials as materials


class ColumbiaOtherSchoolsMaterialsTests(unittest.TestCase):
    def setUp(self):
        self.course = {
            "course_key": "columbia:fas:TEST UN1001:test",
            "course_record_id": "COLUMBIA-FAS:TEST UN1001:test",
            "university": "Columbia University",
            "school_scope": "Faculty of Arts and Sciences",
            "course_code": "TEST UN1001",
            "course_title": "Test Course",
            "catalog_year": "2026-27",
            "catalog_department": "Testing",
            "source_url": "https://bulletin.columbia.edu/test/",
            "source_urls": ["https://bulletin.columbia.edu/test/"],
            "description": "",
        }

    def test_explicit_textbook_is_named_and_recurrence_eligible_with_source_excerpt(self):
        course = dict(self.course, description=
                      "Textbook: Regression and Other Stories by Gelman, Hill, and Vehtari.")
        row = materials.screen_course(course, "2026-09-27")
        book = row["materials"][0]
        self.assertEqual(row["status"], "found")
        self.assertEqual(book["exact_source_title"], "Regression and Other Stories")
        self.assertEqual(book["author_or_editor"], "Gelman, Hill, and Vehtari")
        self.assertTrue(book["recurrence_eligible"])
        self.assertEqual(book["source_url"], course["source_url"])
        self.assertIn("Textbook:", book["evidence_excerpt"])

    def test_authored_reading_list_extracts_named_works_and_keeps_catalog_role(self):
        description = ("Readings are drawn from Friedrich Schiller's Letters On Aesthetic Education, "
                       "Mary Shelley's The Last Man, and Thomas Carlyle's \"Signs of the Time,\".")
        found = materials.extract_named_resources(description, self.course, "2026-09-27")
        titles = {item["exact_source_title"] for item in found}
        self.assertEqual(titles, {"Letters On Aesthetic Education", "The Last Man", "Signs of the Time"})
        self.assertTrue(all(item["recurrence_eligible"] for item in found))
        self.assertTrue(all(item["source_url"] == self.course["source_url"] for item in found))

    def test_does_not_promote_topic_terms_or_a_possessive_inside_a_textbook_title(self):
        topic_description = ('The final units explore contemporary heroes, including the Hulk, '
                             '"The Rock," and Disney\'s Hercules.')
        topic_materials = materials.extract_named_resources(topic_description, self.course, "2026-09-27")
        self.assertEqual(topic_materials, [])
        title_description = ('The course basis is a new textbook, An Owner’s Guide to the Human Genome, '
                             'by Jonathan Pritchard.')
        title_materials = materials.extract_named_resources(title_description, self.course, "2026-09-27")
        self.assertEqual([item["exact_source_title"] for item in title_materials],
                         ["An Owner’s Guide to the Human Genome"])

    def test_generic_reading_statement_is_separate_and_recurrence_ineligible(self):
        course = dict(self.course, description=
                      "Assigned readings will be selected by the instructor. Students will read ethnographic work.")
        row = materials.screen_course(course, "2026-09-27")
        self.assertEqual(row["status"], "found")
        self.assertEqual(row["materials"], [])
        self.assertTrue(row["catalog_material_mentions_without_citation"])
        self.assertTrue(all(item["recurrence_eligible"] is False
                            for item in row["catalog_material_mentions_without_citation"]))

    def test_empty_description_is_not_researched_and_title_is_not_used_as_evidence(self):
        row = materials.screen_course(self.course, "2026-09-27")
        self.assertEqual(row["status"], "not-researched")
        self.assertEqual(row["materials"], [])
        self.assertIn("no materials were inferred", row["status_evidence"])

    def test_course_site_url_is_recorded_but_not_counted_as_a_recurrent_work(self):
        course = dict(self.course, description=
                      "Course requirements listed on the course website: https://biology.columbia.edu/course.")
        row = materials.screen_course(course, "2026-09-27")
        self.assertEqual(len(row["materials"]), 1)
        item = row["materials"][0]
        self.assertEqual(item["resource_type"], "course website URL")
        self.assertEqual(item["material_url"], "https://biology.columbia.edu/course")
        self.assertFalse(item["recurrence_eligible"])

    def test_gsapp_syllabus_link_does_not_turn_title_only_listing_into_a_materials_finding(self):
        course = dict(self.course,
                      course_key="columbia:gsapp:ARCH4427:test",
                      course_code="ARCH4427",
                      course_title="Architecture Apropos Art",
                      school_scope="Graduate School of Architecture, Planning and Preservation",
                      description="",
                      description_status="not-provided-by-public-term-list")
        offer = {"course_key": course["course_key"], "source_url": "https://www.arch.columbia.edu/courses",
                 "syllabus_link": "https://courseworks2.columbia.edu/syllabus"}
        row = materials.screen_course(course, "2026-09-27", [offer])
        self.assertEqual(row["status"], "not-researched")
        self.assertEqual(row["materials"][0]["resource_type"], "course syllabus URL")
        self.assertFalse(row["materials"][0]["recurrence_eligible"])
        self.assertIn("no course-description text", " ".join(row["gaps"]))

    def test_saved_materials_ledger_covers_all_catalog_course_keys_and_checksums(self):
        folder = ROOT / "data/expansion/columbia-other-schools-materials-2026-27"
        manifest = json.loads((folder / "manifest.json").read_text())
        entry = manifest["files"][0]
        self.assertEqual(entry["collection"], "materials")
        compressed = (folder / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        rows = json.loads(lzma.decompress(compressed))["courses"]
        self.assertEqual(len(rows), 2630)
        self.assertEqual(len({row["course_key"] for row in rows}), 2630)
        self.assertEqual(manifest["total_course_keys"], 2630)
        self.assertEqual(manifest["new_web_requests"], 0)
        gsapp = [row for row in rows if row["school_scope"].startswith("Graduate School of Architecture")]
        self.assertEqual(len(gsapp), manifest["gsapp_title_only_course_rows"])
        self.assertTrue(all(row["status"] == "not-researched" for row in gsapp))


if __name__ == "__main__":
    unittest.main()
