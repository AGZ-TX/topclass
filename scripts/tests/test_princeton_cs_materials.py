import unittest

from scripts.princeton_cs_materials import TERM_LABEL, curated_materials, parse_schedule


class PrincetonCSMaterialsTests(unittest.TestCase):
    def test_current_schedule_parser_keeps_selected_term_and_offerings(self):
        html = """<select id="edit-semester"><option value="spring26">Spring 2026</option>
        <option value="fall26" selected>Fall 2026</option></select>
        <table><tr><th>Course Number</th><th>Name</th><th>Professor(s)</th><th>Classes</th></tr>
        <tr><td>COS126</td><td>Computer Science: An Interdisciplinary Approach</td>
        <td>A. Finkelstein, M. Hedayati</td><td>MW 1:20 - 2:40</td></tr></table>"""
        courses, manifest = parse_schedule(html, checked_on="2026-09-27")
        self.assertEqual(len(courses), 1)
        self.assertEqual(courses[0]["course_key"], "princeton:cos 126")
        self.assertEqual(courses[0]["offering_term"], TERM_LABEL)
        self.assertEqual(courses[0]["code"], "COS 126")
        self.assertEqual(courses[0]["instructors"], ["A. Finkelstein", "M. Hedayati"])
        self.assertEqual(manifest["term_value"], "fall26")

    def test_book_roles_are_preserved_for_repeated_princeton_text(self):
        materials = curated_materials()
        cos126 = materials["COS 126"][0]
        self.assertIn("978-0134076423", cos126["source_title_or_citation"])
        cos217 = next(x for x in materials["COS 217"] if "Practice of Programming" in x["source_title_or_citation"])
        cos333 = next(x for x in materials["COS 333"] if "Practice of Programming" in x["source_title_or_citation"])
        self.assertIn("Recommended", cos217["assigned_vs_suggested_wording"])
        self.assertIn("Required", cos333["assigned_vs_suggested_wording"])
        self.assertEqual(cos333["source_title_or_citation"].split(" — ")[1],
                         "Brian W. Kernighan and Rob Pike; Addison-Wesley, 1999.")

    def test_course_without_public_list_is_not_marked_as_no_textbook(self):
        materials = curated_materials()
        self.assertNotIn("COS 240", materials)


if __name__ == "__main__":
    unittest.main()
