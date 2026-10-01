import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from mit_catalog import CourseBlockParser, SubjectIndexParser, parse_course, parse_level_and_terms


class MITCatalogTests(unittest.TestCase):
    def test_extracts_subject_pages_from_official_index_links(self):
        parser = SubjectIndexParser()
        parser.feed('<a href="/subjects/">Subjects</a>'
                    '<a href="/subjects/6/">Course 6 Electrical Engineering and Computer Science</a>'
                    '<a href="/subjects/6/">duplicate</a>')
        self.assertEqual(parser.links["/subjects/6/"],
                         "Course 6 Electrical Engineering and Computer Science")

    def test_parses_course_block_fields_and_term_status(self):
        parser = CourseBlockParser()
        parser.feed('''<div class="courseblock">
          <h4 class="courseblocktitle"><strong>6.006 Introduction to Algorithms</strong></h4>
          <p class="courseblockextra">
            <span class="courseblockprereq">Prereq: 18.01</span><br/>
            <span class="courseblockterms">U (Fall, Spring)</span><br/>
            <span class="courseblockhours">4-0-8 units.</span><br/>
            <span class="courseblockdesc">Studies algorithm design and analysis.</span>
          </p>
        </div>''')
        self.assertEqual(len(parser.rows), 1)
        row = parse_course(parser.rows[0], {
            "department": "Electrical Engineering and Computer Science",
            "url": "https://catalog.mit.edu/subjects/6/",
        })
        self.assertEqual(row["code"], "6.006")
        self.assertEqual(row["title"], "Introduction to Algorithms")
        self.assertEqual(row["term_offerings"], ["Fall", "Spring"])
        self.assertEqual(row["career"], "Undergraduate")
        self.assertEqual(row["prerequisites"], "Prereq: 18.01")

    def test_marks_not_offered_subjects_without_inventing_terms(self):
        level, terms, status = parse_level_and_terms("2026-2027: Not offered")
        self.assertEqual(level, [])
        self.assertEqual(terms, [])
        self.assertEqual(status, "not-offered-in-catalog-year")
        row = parse_course({"title": "2.999 Special Topic", "terms": "2026-2027: Not offered"}, {
            "department": "Mechanical Engineering", "url": "https://catalog.mit.edu/subjects/2/"
        })
        self.assertEqual(row["career"], "Not established in current-year listing")


if __name__ == "__main__":
    unittest.main()
