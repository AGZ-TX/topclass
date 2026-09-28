import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cmu_catalog import CourseBlocks, CoursePageLinks, parse_block


class CMUCatalogTests(unittest.TestCase):
    def test_finds_course_pages_without_crawling_noncourse_links(self):
        parser = CoursePageLinks()
        parser.feed('<a href="/schools-colleges/schoolofcomputerscience/courses/">SCS Courses</a>'
                    '<a href="/programs/">Programs</a>'
                    '<a href="/schools-colleges/schoolofcomputerscience/courses/">Duplicate</a>')
        self.assertEqual(parser.links,
                         {"/schools-colleges/schoolofcomputerscience/courses/": "SCS Courses"})

    def test_parses_catalog_course_block(self):
        parser = CourseBlocks()
        parser.feed('''<dl class="courseblock">
          <dt class="keepwithnext">15-110 Fundamentals of Programming</dt>
          <dd>12 units<br/>Introduces programming, problem solving, and software testing.
            Prerequisites: None</dd>
        </dl>''')
        self.assertEqual(len(parser.blocks), 1)
        row = parse_block(parser.blocks[0], {
            "label": "School of Computer Science Courses",
            "url": "https://coursecatalog.web.cmu.edu/schools-colleges/schoolofcomputerscience/courses/",
        }, "2026-09-27")
        self.assertEqual(row["code"], "15-110")
        self.assertEqual(row["subject_code"], "15")
        self.assertEqual(row["title"], "Fundamentals of Programming")
        self.assertIn("software testing", row["description"])
        self.assertEqual(row["term_offerings"], [])
        self.assertEqual(row["catalog_department"], "School of Computer Science")


if __name__ == "__main__":
    unittest.main()
