import unittest

from scripts.dartmouth_tuck_catalog import ELECTIVES_URL, CORE_URL, parse_catalog_html


class DartmouthTuckCatalogTests(unittest.TestCase):
    def test_tuck_course_card_preserves_catalog_identity_terms_and_program_role(self):
        html = """<ul>
          <li class="course-card" data-term="fall, winter" data-pterm="Half-Term Mini">
            <a><h3 class="card-title">Growth Strategy (GS)</h3><h4 class="card-subtitle">Strategy</h4></a>
            <div class="course-details"><p><span class="faculty-list">A. Professor</span></p>
              <span class="subject-areas-list">Strategy</span><span class="course-type-value">Half-Term Mini</span></div>
            <div class="course-description">Students analyze growth choices.</div>
            <a class="copy-course-link" data-course-code="GS" data-course-url="/courses/mgmt-gs"></a>
          </li>
        </ul>"""
        rows = parse_catalog_html(html, source_url=ELECTIVES_URL, source_kind="elective",
                                  checked_on="2026-09-27")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["course_key"], "dartmouth:tuck:gs")
        self.assertEqual(row["code"], "GS")
        self.assertEqual(row["title"], "Growth Strategy (GS)")
        self.assertEqual(row["description"], "Students analyze growth choices.")
        self.assertEqual(row["catalog_term_labels"], ["Fall", "Winter"])
        self.assertEqual(row["degree_role"], "Elective-course catalog listing for Tuck MBA; not a global elective role")
        self.assertEqual(row["source_course_url"], "https://tuck.dartmouth.edu/courses/mgmt-gs")

    def test_core_role_is_program_specific(self):
        html = """<li class="course-card"><h3 class="card-title">Accounting (ACC)</h3>
          <h4 class="card-subtitle">Accounting</h4><div class="course-description">Core accounting.</div>
          <a class="copy-course-link" data-course-code="ACC"></a></li>"""
        row = parse_catalog_html(html, source_url=CORE_URL, source_kind="core",
                                 checked_on="2026-09-27")[0]
        self.assertEqual(row["program_role"], ["core"])
        self.assertEqual(row["degree_role"], "Core course in Tuck MBA required curriculum")


if __name__ == "__main__":
    unittest.main()
