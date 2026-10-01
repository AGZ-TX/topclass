import unittest

from scripts.yale_catalog import CourseBlocks, normalize_course, parse_course_code_title


class YaleCatalogTests(unittest.TestCase):
    def test_parses_yale_course_and_crosslisted_code(self):
        self.assertEqual(
            parse_course_code_title("* CPSC 0350b / MUSI 0035b, Electronic Music"),
            ("CPSC 0350b", ["MUSI 0035b"], "Electronic Music", "parsed"),
        )

    def test_reads_courseleaf_title_without_instructor_and_description(self):
        parser = CourseBlocks()
        parser.feed(
            '<div class="courseblock"><p class="courseblocktitle"><strong>'
            'CPSC 0350b, Electronic Music</strong><span class="instructor">'
            'Example Faculty</span></p><p class="courseblockdesc">A course description.'
            '</p></div>'
        )
        self.assertEqual(parser.rows, [{"title": "CPSC 0350b, Electronic Music",
                                       "description": "A course description."}])

    def test_normalizes_course_and_term_code(self):
        course = normalize_course(
            {"title": "CPSC 0350b, Electronic Music", "description": "Computers and music."},
            {"url": "https://catalog.yale.edu/ycps/courses/cpsc/", "department": "Computer Science",
             "catalog_scope": "Yale College"},
            "2026-09-27",
        )
        self.assertEqual(course["code"], "CPSC 0350b")
        self.assertEqual(course["catalog_term_labels"], ["Spring"])
        self.assertEqual(course["career"], "Undergraduate")
        self.assertEqual(course["parse_status"], "parsed")
        self.assertEqual(course["source_urls"], ["https://catalog.yale.edu/ycps/courses/cpsc/"])


if __name__ == "__main__":
    unittest.main()
