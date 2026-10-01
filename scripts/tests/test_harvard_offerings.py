import unittest
from unittest.mock import patch

from scripts.harvard_offerings import CourseCards, import_offerings


class HarvardOfferingTests(unittest.TestCase):
    def test_parses_public_course_card_fields(self):
        parser = CourseCards()
        parser.feed('''
        <div class="course-card" data-course-id="12" data-crse-offer-nbr="1">
          <h2><a href="/course/CSCI50/2026-Fall/Full-Term/1">Systems</a></h2>
          <span class="badge badge-light">CS 50</span>
          <a href="/school/FAS">FAS</a>
          <a href="/?q=&amp;Department%2FField=Computer%20Science">Computer Science</a>
          <a href="/instructor/4">Ada Faculty</a>
          <div class="course-description"><p>Computing and problem solving.</p></div>
        </div>
        ''')
        self.assertEqual(len(parser.cards), 1)
        card = parser.cards[0]
        self.assertEqual(card["course_id"], "12")
        self.assertEqual(card["code"], "CS 50")
        self.assertEqual(card["school_code"], "FAS")
        self.assertEqual(card["department"], "Computer Science")
        self.assertEqual(card["title"], "Systems")
        self.assertEqual(card["route_term"], "2026-Fall")
        self.assertEqual(card["session"], "Full-Term")
        self.assertEqual(card["section"], "1")
        self.assertEqual(card["description"], "Computing and problem solving.")

    def test_parses_grouped_course_and_sections_endpoint(self):
        parser = CourseCards()
        parser.feed('''
        <div class="course-card" data-course-id="99" data-crse-offer-nbr="1">
          <span class="badge badge-light">AE 501M.23</span>
          <h2><a class="hu-multi-sections-title" href="javascript:void(0)">Anesthesia</a></h2>
          <button data-url="/course/sections/99/1/2268/NOV"></button>
          <a href="/course/sections/99/1/2268/NOV">More Details</a>
          <a href="/school/HMS">HMS</a>
        </div>
        ''')
        self.assertEqual(len(parser.cards), 1)
        card = parser.cards[0]
        self.assertEqual(card["title"], "Anesthesia")
        self.assertEqual(card["code"], "AE 501M.23")
        self.assertEqual(card["sections_url"], "https://my.harvard.edu/course/sections/99/1/2268/NOV")

    def test_paginates_and_checks_expected_result_count(self):
        page = {"total_hits": 2, "hits": '''
          <div class="course-card" data-course-id="1"><a href="/course/A/2026-Fall/Full-Term/1">A</a><span class="badge-light">CS 1</span><a href="/school/FAS">FAS</a></div>
          <div class="course-card" data-course-id="2"><a href="/course/B/2026-Fall/Full-Term/1">B</a><span class="badge-light">CS 2</span><a href="/school/FAS">FAS</a></div>
        '''}
        with patch("scripts.harvard_offerings.get_page", return_value=page):
            payload, manifest = import_offerings(terms=("2026 Fall",), checked_on="2026-09-27")
        self.assertEqual(len(payload["courses"]), 2)
        self.assertEqual(manifest["source_offering_cards"], 2)
        self.assertTrue(manifest["pagination_verified_against_official_total_hits"])


if __name__ == "__main__":
    unittest.main()
