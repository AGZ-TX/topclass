import sys
import unittest
import hashlib
import json
import lzma
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import columbia_other_schools_catalog as catalog


class ColumbiaOtherSchoolsCatalogTests(unittest.TestCase):
    def test_reads_nested_and_standalone_courseblock_titles_with_full_text(self):
        html = """
        <h2>Fall 2026</h2>
        <div class="courseblock">
          <p class="courseblocktitle"><strong>ANTH UN2017 Mafias and Other Dangerous Affiliations. 4.00 points.</strong></p>
          <p class="courseblockdesc">Students study social relationships and political institutions.</p>
          <p class="courseblocktitle">An additional description sentence within the same course block.</p>
          <table><tr><td><strong>Fall 2026: ANTH UN2017</strong></td></tr></table>
        </div>
        <p class="courseblocktitle"><strong>ECON UN1105 Principles of Economics. 4.00 points.</strong></p>
        <p class="courseblockdesc">Prerequisites: none.</p>
        <p class="courseblockdesc">The course introduces economic reasoning and policy.</p>
        <p>ANTH UN2100 is mentioned here, but this sentence is not a course title.</p>
        """
        parsed = catalog.parse_page(html)
        blocks, unparsed = catalog.parse_course_events(parsed.events)
        self.assertEqual(unparsed, [])
        self.assertEqual(len(blocks), 2)
        rows = [catalog.parse_course_block(
            block, {"url": "https://bulletin.columbia.edu/fas/", "department": "Test",
                    "source_key": "general-studies-bulletin"}, "2026-09-27") for block in blocks]
        self.assertEqual([row["course_code"] for row in rows], ["ANTH UN2017", "ECON UN1105"])
        self.assertIn("political institutions", rows[0]["description"])
        self.assertIn("additional description sentence", rows[0]["description"])
        self.assertIn("Prerequisites: none", rows[1]["description"])
        self.assertTrue(all(row["term_offerings"] == ["Fall 2026"] for row in rows))

    def test_source_page_capture_file_is_not_tagged_as_course_records(self):
        files = [{"file": "columbia-other-schools.json.xz", "collection": "courses"},
                 {"file": "course-page-capture.json.xz", "collection": "source-pages"}]
        self.assertEqual({item["collection"] for item in files}, {"courses", "source-pages"})

    def test_saved_snapshot_hashes_and_collection_tags_match(self):
        folder = ROOT / "data/expansion/columbia-other-schools-catalog-2026-27"
        manifest = json.loads((folder / "manifest.json").read_text())
        files = {entry["file"]: entry for entry in manifest["files"]}
        self.assertEqual(files["columbia-other-schools.json.xz"]["collection"], "courses")
        self.assertEqual(files["course-page-capture.json.xz"]["collection"], "source-pages")
        for entry in files.values():
            raw = (folder / entry["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["compressed_sha256"])
        courses = json.loads(lzma.decompress((folder / "columbia-other-schools.json.xz").read_bytes()))["courses"]
        self.assertEqual(len(courses), manifest["deduplicated_course_records"])
        self.assertEqual(len({row["course_key"] for row in courses}), len(courses))
        self.assertTrue(manifest["complete_for_public_index_scope"])
        self.assertEqual(manifest["headers_not_parsed"], 0)
        self.assertEqual(manifest["fas_course_description_records"], 2513)
        self.assertEqual(manifest["gsapp_course_identity_records"], 117)
        self.assertEqual(manifest["gsapp_term_offering_rows"], 148)
        gsapp = [row for row in courses if row["school_scope"].startswith("Graduate School of Architecture")]
        self.assertTrue(gsapp)
        self.assertTrue(all(row["description"] == "" and
                            row["description_status"] == "not-provided-by-public-term-list" for row in gsapp))
        capture = json.loads(lzma.decompress((folder / "course-page-capture.json.xz").read_bytes()))
        source_file = files["course-page-capture.json.xz"]
        self.assertEqual(source_file["records"],
                         len(capture["index_pages"]) + len(capture["course_pages"]) +
                         len(capture["additional_course_sources"]))
        self.assertEqual(len(capture["course_pages"]), 157)

    def test_gsapp_term_snapshot_keeps_titles_and_sections_without_inventing_descriptions(self):
        row = """
        <tr data-href="/courses/10583-6435">
          <td>ARCH4427‑1</td><td><div>Architecture Apropos Art</div></td><td></td>
          <td><a href="/faculty/1988-dimitra-tsachrelia">Dimitra Tsachrelia</a></td>
          <td><a href="https://courseworks2.columbia.edu/syllabus">Syllabus</a></td>
          <td><p>ALL GSAPP</p><div>Architecture Elective</div></td>
          <td><div>412 Avery</div><div>TH 11 AM - 1 PM</div></td>
          <td><div>Full Semester</div><div>3 Points</div></td><td>10583</td>
        </tr>
        """
        html = '<select name="by_semester_year"><option selected="selected" value="Fall 2026">Fall</option></select><table>' + row + row + '</table>'
        courses, offerings, meta = catalog.parse_gsapp_offerings(html, "2026-09-27")
        self.assertEqual(meta["term"], "Fall 2026")
        self.assertEqual(len(courses), 1)
        self.assertEqual(len(offerings), 1)
        self.assertEqual(courses[0]["course_code"], "ARCH4427")
        self.assertEqual(courses[0]["description"], "")
        self.assertEqual(courses[0]["description_status"], "not-provided-by-public-term-list")
        self.assertEqual(offerings[0]["source_row_count"], 2)
        self.assertEqual(offerings[0]["requirements_and_sequence"], ["ALL GSAPP Architecture Elective"])
        self.assertTrue(offerings[0]["course_detail_url"].endswith("/courses/10583-6435"))

    def test_gsapp_term_source_integrates_as_separate_offering_facts(self):
        courses, offerings, source = catalog.parse_gsapp_offerings(
            '<select><option selected="selected" value="Fall 2026">Fall</option></select>'
            '<tr data-href="/courses/10583-6435"><td>ARCH4427‑1</td><td>Architecture Apropos Art</td>'
            '<td></td><td>Dimitra Tsachrelia</td><td></td><td>ALL GSAPP</td><td>412 Avery TH 11 AM</td>'
            '<td>Full Semester 3 Points</td><td>10583</td></tr>', "2026-09-27")
        payload = {"courses": [{"course_key": "columbia:fas:test", "course_code": "ECON UN1105",
                                "course_title": "Principles of Economics", "description": "Some text"}]}
        manifest = {"deduplicated_course_records": 1, "records_with_2026_27_term_rows": 0,
                    "school_coverage": catalog.other_school_coverage()}
        catalog.integrate_additional_sources(payload, manifest, [{
            "source": source, "course_records": courses, "term_offerings": offerings}])
        self.assertEqual(manifest["fas_course_description_records"], 1)
        self.assertEqual(manifest["gsapp_course_identity_records"], 1)
        self.assertEqual(manifest["gsapp_term_offering_rows"], 1)
        self.assertEqual(manifest["deduplicated_course_records"], 2)
        self.assertEqual(payload["term_offerings"][0]["course_key"], courses[0]["course_key"])
        self.assertEqual(courses[0]["description"], "")

    def test_does_not_infer_a_term_from_the_annual_bulletin_year(self):
        block = {"title_line": "ECON UN1105 Principles of Economics. 4.00 points.",
                 "description": "An introduction to economic reasoning.", "term_offerings": []}
        row = catalog.parse_course_block(
            block, {"url": "https://bulletin.columbia.edu/fas/", "department": "Economics",
                    "source_key": "columbia-college-bulletin"}, "2026-09-27")
        self.assertEqual(row["catalog_year"], "2026-27")
        self.assertEqual(row["term_offerings"], [])
        self.assertEqual(row["offering_status"], "no-2026-27-term-row-observed")

    def test_columbia_course_designator_is_preserved_as_population_metadata(self):
        block = {"title_line": "AFRS BC2005 Caribbean Culture and Societies. 3.00 points.",
                 "description": "A course description.", "term_offerings": []}
        row = catalog.parse_course_block(
            block, {"url": "https://bulletin.columbia.edu/fas/", "department": "Africana Studies",
                    "source_key": "general-studies-bulletin"}, "2026-09-27")
        self.assertEqual(row["course_code"], "AFRS BC2005")
        self.assertEqual(row["division_code"], "BC")
        self.assertIn("Barnard", row["division_population_note"])

    def test_exact_catalog_description_duplicate_merges_urls_and_term_rows(self):
        page1 = {"url": "https://bulletin.columbia.edu/cc/economics/", "department": "Economics",
                 "source_key": "columbia-college-bulletin", "status": "fetched",
                 "course_blocks": [{"title_line": "ECON UN1105 Principles of Economics. 4.00 points.",
                                    "description": "An introduction to economics.", "term_offerings": ["Fall 2026"]}],
                 "unparsed_headers": 0}
        page2 = {"url": "https://bulletin.columbia.edu/gs/economics/", "department": "Economics",
                 "source_key": "general-studies-bulletin", "status": "fetched",
                 "course_blocks": [{"title_line": "ECON UN1105 Principles of Economics. 4.00 points.",
                                    "description": "An introduction to economics.", "term_offerings": ["Spring 2027"]}],
                 "unparsed_headers": 0}
        payload, manifest = catalog.import_pages([page1, page2], "2026-09-27")
        self.assertEqual(len(payload["courses"]), 1)
        self.assertEqual(payload["courses"][0]["source_urls"], [page1["url"], page2["url"]])
        self.assertEqual(payload["courses"][0]["term_offerings"], ["Fall 2026", "Spring 2027"])
        self.assertEqual(manifest["duplicate_course_blocks_merged"], 1)

    def test_other_school_inventory_keeps_restricted_and_partial_scopes_machine_readable(self):
        coverage = catalog.other_school_coverage()
        schools = {row["school"]: row for row in coverage}
        self.assertEqual(schools["Columbia Business School"]["status"], "source-access-limited")
        self.assertEqual(schools["Mailman School of Public Health"]["status"],
                         "source-access-limited-authentication-required")
        self.assertEqual(schools["Columbia Climate School"]["status"], "partial-title-only-term-plan")
        self.assertEqual(schools["Columbia College / Faculty of Arts and Sciences"]["status"], "imported")


if __name__ == "__main__":
    unittest.main()
