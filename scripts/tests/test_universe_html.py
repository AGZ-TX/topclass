import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from universe import render
from universe_html import SEARCH


class UniverseHtmlTests(unittest.TestCase):
    def payload(self):
        return {"scope": {"with_books_only": True},
                "summary": {"universities": 1, "courses": 1, "courses_with_books": 1, "course_book_links": 1},
                "universities": [{"id": "mit", "name": "MIT", "summary": {
                    "courses": 1, "courses_with_books": 1, "course_book_links": 1}, "courses": [{
                        "id": "course:a", "code": "6.001", "title": "Computing", "school": "",
                        "books": [{"id": "book:a", "title": "Algorithms", "authors": ["Author"],
                            "assigned_isbns": ["9780262033848"], "assigned_editions": ["3rd"],
                            "library_candidate_isbns": [], "publisher_candidate_isbns": [],
                            "publisher_matched_isbns": [], "library_editions": [],
                            "assignment_roles": ["required"], "evidence": [{
                                "course_source_url": "https://ocw.mit.edu/example", "source_year": "2008"}]}]}]}]}

    def test_html_renders_hierarchy_and_metadata(self):
        html = render(self.payload(), "html")
        for value in ("MIT", "6.001", "Computing", "Algorithms", "9780262033848", "3rd", "2008"):
            self.assertIn(value, html)
        self.assertIn("university", html)
        self.assertIn('id="search"', html)

    def test_untrusted_text_and_urls_cannot_become_active_markup(self):
        payload = self.payload()
        book = payload["universities"][0]["courses"][0]["books"][0]
        book["title"] = '<script>alert("bad")</script>'
        book["evidence"].append({"course_source_url": "javascript:alert(1)"})
        html = render(payload, "html")
        self.assertNotIn(book["title"], html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn('href="javascript:', html)

    def test_library_candidates_are_not_assigned_isbns(self):
        payload = self.payload()
        book = payload["universities"][0]["courses"][0]["books"][0]
        book["assigned_isbns"] = []
        book["assigned_editions"] = []
        book["library_candidate_isbns"] = ["9780262033848"]
        html = render(payload, "html")
        self.assertIn("Library ISBN candidate", html)
        self.assertNotIn("Assigned ISBN:", html)
        self.assertIn("Assigned ISBN not stated", html)

    def test_summary_html_is_rejected(self):
        with self.assertRaises(ValueError):
            render(self.payload(), "html", summary_only=True)

    def test_indexed_only_status_is_visible_and_escaped(self):
        payload = self.payload()
        row = payload['universities'][0]['courses'][0]['books'][0]['evidence'][0]
        row['source_verification_status'] = 'indexed-only; live page not verified <unsafe>'
        html = render(payload, 'html')
        self.assertIn('indexed-only; live page not verified &lt;unsafe&gt;', html)
        self.assertNotIn('<unsafe>', html)

    def test_historical_course_source_is_visible(self):
        payload = self.payload()
        payload['universities'][0]['courses'][0]['source_records'] = [
            {'course_key': 'mit-ocw:archive', 'source_records': [
                {'offering_status': 'historical-official-course-archive', 'catalog_year': '2008'}]}]
        self.assertIn('Includes archived course-source identity', render(payload, 'html'))

    def test_undated_syllabus_archive_does_not_imply_current_offering(self):
        payload = self.payload()
        payload['universities'][0]['courses'][0]['source_records'] = [
            {'course_key': 'columbia:archive', 'source_records': [
                {'inventory': 'columbia-public-course-archives-2026-10-01',
                 'offering_status': 'not-established', 'catalog_year': 'undated'}]}]
        html = render(payload, 'html')
        self.assertIn('Includes archived course-source identity', html)
        self.assertIn('current offering is not established by the archive', html)

    def test_invalid_stated_isbn_is_unresolved_not_absent(self):
        payload = self.payload()
        book = payload["universities"][0]["courses"][0]["books"][0]
        book["assigned_isbns"] = []
        book["evidence"][0].update(isbn_status="invalid-course-source-isbn", assigned_isbn_raw="9780262033849")
        html = render(payload, "html")
        self.assertIn("Assigned ISBN unresolved", html)
        self.assertIn("9780262033849", html)
        self.assertNotIn("Assigned ISBN not stated", html)

    def test_continuing_studies_has_visible_nondegree_label(self):
        for school in ('Stanford Continuing Studies', ' stanford continuing STUDIES '):
            with self.subTest(school=school):
                payload = self.payload()
                course = payload['universities'][0]['courses'][0]
                course['school'] = school
                course['source_records'] = [{'source_records': [
                    {'offering_status': 'historical-official-course-archive'}]}]
                html = render(payload, 'html')
                self.assertIn('Nondegree', html)
                self.assertIn(school, html)
                self.assertIn('Includes archived course-source identity', html)

    def test_other_schools_do_not_get_nondegree_label(self):
        for school in ('Stanford Law School', '', 'Continuing Studies', 'Stanford Continuing Studies <unsafe>'):
            with self.subTest(school=school):
                payload = self.payload()
                payload['universities'][0]['courses'][0]['school'] = school
                html = render(payload, 'html')
                self.assertNotIn('Nondegree', html)
                self.assertNotIn('<unsafe>', html)

    def test_search_metadata_includes_known_university_aliases(self):
        payload = self.payload()
        university = payload["universities"][0]
        university["id"] = "carnegie-mellon"
        university["name"] = "Carnegie Mellon University"
        self.assertIn('data-university="carnegie-mellon Carnegie Mellon CMU"', render(payload, "html"))

    def test_empty_course_is_visible(self):
        payload = self.payload()
        payload["universities"][0]["courses"][0]["books"] = []
        self.assertIn("No documented book", render(payload, "html"))

    @unittest.skipUnless(shutil.which("node"), "Search runtime check requires Node.js")
    def test_search_filters_by_university_book_and_unknown_query(self):
        setup = """
const assert=require('node:assert/strict');
let listener;
const input={value:'',addEventListener:(event,callback)=>{listener=callback}};
const algorithms={textContent:'6.001 Computing Algorithms 9780262033848'};
const mechanics={textContent:'2.001 Mechanics Physics'};
const arts={textContent:'ART1 Drawing'};
const university=(id,name,courses)=>({dataset:{university:id},querySelector:()=>({textContent:name}),querySelectorAll:()=>courses});
const universities=[university('mit','Massachusetts Institute of Technology',[algorithms,mechanics]),university('brown','Brown',[arts]),university('carnegie-mellon CMU','Carnegie Mellon',[{textContent:'15-112 Computing'}])];
global.document={querySelector:()=>input,querySelectorAll:()=>universities};
"""
        assertions = """
input.value='mit';listener();assert.equal(algorithms.hidden,false);assert.equal(mechanics.hidden,false);assert.equal(universities[1].hidden,true);
input.value='algorithms';listener();assert.equal(algorithms.hidden,false);assert.equal(algorithms.open,true);assert.equal(mechanics.hidden,true);
input.value='9780262033848';listener();assert.equal(algorithms.hidden,false);
input.value='CMU';listener();assert.equal(universities[2].hidden,false);assert.equal(universities[0].hidden,true);
input.value='unknown-query';listener();assert.equal(universities[0].hidden,true);assert.equal(universities[1].hidden,true);
input.value='';listener();assert.equal(algorithms.hidden,false);assert.equal(mechanics.hidden,false);assert.equal(arts.hidden,false);
"""
        result = subprocess.run([shutil.which("node"), "-e", setup + SEARCH + assertions], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
