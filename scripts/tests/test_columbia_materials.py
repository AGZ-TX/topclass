import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import columbia_materials


class ColumbiaMaterialsTests(unittest.TestCase):
    def test_designing_agents_parser_keeps_public_slide_links(self):
        html = """
        <table><tr><th>Week</th><th>Date</th><th>Lecture Topic</th></tr>
        <tr><td>1</td><td>Sep 14</td><td>What is an Agent? [slides]
          <a href="assets/lecture_slides/week1.pdf">[slides]</a></td></tr>
        <tr><td>2</td><td>Sep 21</td><td>LLM architectures and training
          <a href="assets/lecture_slides/week2.pdf">[slides]</a></td></tr></table>
        """
        records = columbia_materials.parse_designing_agents(html)
        self.assertEqual(len(records), 2)
        self.assertTrue(records[0]["source_url"].endswith("week1.pdf"))
        self.assertIn("What is an Agent?", records[0]["evidence_excerpt"])
        self.assertIn("LLM Architectures", records[1]["exact_source_title"])

    def test_required_and_optional_readings_keep_week_and_citation(self):
        parts = ['<article class="papers-week"><h2>Wk 01 · Example course section</h2>']
        for label, count in (("Instructor-selected background", 26), ("Optional", 72)):
            parts.append(f'<p class="p-label">{label}</p><ol class="papers">')
            for i in range(count):
                parts.append(f'<li><a href="https://example.edu/{label.replace(" ", "-")}-{i}">Reading {label} {i}</a> Journal 2026</li>')
            parts.append("</ol>")
        parts.append("</article>")
        records = columbia_materials.parse_ai_native_reading_list("".join(parts), "2026-09-27")
        self.assertEqual(len(records), 98)
        self.assertEqual(sum(x["assignment_role"] == "required" for x in records), 26)
        self.assertEqual(sum(x["assignment_role"] == "optional" for x in records), 72)
        self.assertEqual(records[0]["citation"], "Reading Instructor-selected background 0 Journal 2026")
        self.assertIn("Wk 01", records[0]["evidence_location"])

    def test_reviewed_topics_are_separate_and_access_gaps_stay_explicit(self):
        baseline = [{
            "course_id": "C042", "course_code": "COMS 4995", "title": "Design using C++",
            "version": "Fall 2026 + historical topics", "source_url": columbia_materials.CS_COURSES_URL,
        }]
        reviewed = columbia_materials.reviewed_baseline_evidence(
            "<table></table>",
            "<article class='papers-week'><h2>Wk 01</h2>" +
            '<p class="p-label">Instructor-selected background</p><ol>' +
            "".join(f"<li><a href='https://example.edu/r{i}'>R{i}</a></li>" for i in range(26)) +
            "</ol><p class='p-label'>Optional</p><ul>" +
            "".join(f"<li><a href='https://example.edu/o{i}'>O{i}</a></li>" for i in range(72)) +
            "</ul></article>",
            "2026-09-27",
        )
        self.assertEqual(reviewed["C042"]["status"], "found")
        self.assertEqual(reviewed["C042"]["materials"][0]["exact_source_title"], "A Tour of C++")
        self.assertEqual(reviewed["C029"]["status"], "source-access-limited")
        self.assertIn("404", reviewed["C029"]["gaps"][0])
        self.assertEqual(len(reviewed["C032"]["materials"]), 98)

    def test_ledger_has_one_row_per_course_key_and_limits_negative_status_to_checked_page(self):
        payload, manifest = columbia_materials.build_ledger(
            {"courses": [{"course_key": "columbia:engineering:COMS W1001:abc",
                          "course_record_id": "CU-1", "code": "COMS W1001", "title": "Intro",
                          "catalog_year": "2026-27", "source_url": "https://bulletin.columbia.edu/course/"}]},
            [{"course_id": "C028", "course_code": "COMS 4995", "title": "Designing LLM Agents",
              "version": "Fall 2026", "source_url": columbia_materials.CS_COURSES_URL}],
            {"C028": {"status": "found", "materials": [], "searched_sources": [], "gaps": []}},
            "2026-09-27",
        )
        self.assertEqual(len(payload["courses"]), 2)
        self.assertEqual(len({row["course_key"] for row in payload["courses"]}), 2)
        imported = next(row for row in payload["courses"] if row["course_record_id"] == "CU-1")
        self.assertEqual(imported["status"], "searched-no-public-material")
        self.assertIn("CourseWorks material list was not searched", " ".join(imported["gaps"]))
        self.assertEqual(manifest["engineering_catalog_rows"], 1)

    def test_catalog_material_cues_capture_named_recommended_book(self):
        course = {
            "course_key": "columbia:engineering:DROM B8816:abc",
            "source_url": "https://bulletin.columbia.edu/columbia-engineering/academic-departments-programs/industrial-engineering-operations-research/",
            "description": 'Textbook One recommended book for the course is by Robert Phillips titled "Pricing and Revenue Optimization. This is primarily in teams.',
        }
        materials = columbia_materials.catalog_material_cues(course)
        book = next(item for item in materials if item["resource_type"] == "book")
        self.assertEqual(book["exact_source_title"], "Pricing and Revenue Optimization")
        self.assertEqual(book["citation"], "Robert Phillips, Pricing and Revenue Optimization")
        self.assertEqual(book["assignment_role"], "recommended")


if __name__ == "__main__":
    unittest.main()
