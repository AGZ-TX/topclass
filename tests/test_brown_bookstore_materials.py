import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from brown_bookstore_materials import (
    BrownBookstoreClient,
    course_number,
    merge_course_results,
    normalize_item,
)


def sample_inputs(*, items, extra_term=False):
    offerings = [{"term_code": "202610", "sections": [{"crn": "15141"}]}]
    if extra_term:
        offerings.append({"term_code": "202620", "sections": [{"crn": "24888"}]})
    course = {
        "course_key": "brown:AFRI 0090:sample",
        "code": "AFRI 0090",
        "subject_code": "AFRI",
        "title": "An Introduction to Africana Studies",
        "term_offerings": offerings,
    }
    row = {
        "course_key": course["course_key"],
        "course_code": course["code"],
        "course_title": course["title"],
        "status": "source-access-limited",
        "materials": [],
        "lookup_sources": [],
        "term_evidence": [],
        "gaps": [],
    }
    return ({"courses": [course]}, [row],
            {"99212": {"id": "99212", "name": "S01 - Instructor (CRN: 15141)", "crn": "15141"}},
            {"99212": {"crn": "15141", "courseName": "An Intro to Africana Studies", "items": items}},
            {})


class BrownBookstoreMaterialsTests(unittest.TestCase):
    def test_bookstore_client_uses_public_selector_and_batched_adoption_routes(self):
        class Response:
            def __init__(self, body):
                self.body = body
            def __enter__(self):
                return self
            def __exit__(self, *_):
                return False
            def read(self, _limit):
                return self.body

        captured = []
        replies = [
            b'{"adoptionSearchParam":{"Type":"classNmbr","Options":[{"id":"99212"}]}}',
            b'[{"crn":"15141","items":[]} ]',
        ]
        def opener(request, timeout):
            captured.append(request)
            return Response(replies.pop(0))

        client = BrownBookstoreClient(opener=opener, delay=0)
        self.assertEqual(client.options(school="1", term="21", department="19", catalog_number="0090"),
                         [{"id": "99212"}])
        self.assertEqual(client.adoptions(["99212", "118283"]), [{"crn": "15141", "items": []}])
        self.assertEqual(parse_qs(urlparse(captured[0].full_url).query)["catalogNmbr"], ["0090"])
        self.assertEqual(parse_qs(urlparse(captured[1].full_url).query)["ccId"], ["99212,118283"])

    def test_catalog_number_is_taken_from_official_course_code(self):
        self.assertEqual(course_number("AFRI 0090", "AFRI"), "0090")
        self.assertEqual(course_number("AMST 0601J", "AMST"), "0601J")
        self.assertEqual(course_number("AFRI XLIST", "AFRI"), "XLIST")
        self.assertEqual(course_number("AFRI 0090", "ANTH"), "")

    def test_named_required_book_keeps_isbn_role_section_and_source(self):
        item = {
            "itemId": "12138", "longTitle": "All God's Children Need Traveling Shoes",
            "bookAuthor": "Maya Angelou", "bookEdition": "86", "isbn": "9780679734048",
            "courseMaterialRequirement": "Required", "isBook": "T", "itemType": "1",
        }
        material = normalize_item("brown:AFRI 0090:sample", "15141", item)
        self.assertEqual(material["assignment_role"], "Required")
        self.assertEqual(material["recurrence_key"], "isbn:9780679734048")
        self.assertEqual(material["edition"], "86")
        self.assertEqual(material["section_crn"], "15141")
        self.assertIn("shopbrown.com", material["source_url"])

    def test_store_items_are_attached_by_section_crn_not_title_guessing(self):
        inputs = sample_inputs(items=[{"itemId": "1", "longTitle": "Small Place", "isBook": "T"}])
        rows, summary = merge_course_results(*inputs[:4], inputs[4], "2026-09-27")
        self.assertEqual(len(rows[0]["materials"]), 1)
        self.assertEqual(rows[0]["status"], "found")
        self.assertEqual(rows[0]["materials"][0]["section_crn"], "15141")
        self.assertEqual(summary["material_record_count_added"], 1)

    def test_unlisted_bookstore_section_joins_only_on_unique_exact_code_and_title(self):
        inventory, ledger, _, _, _ = sample_inputs(items=[])
        course, row = inventory["courses"][0], ledger[0]
        course.update({"course_key": "brown:BIOL 1290:cancer", "code": "BIOL 1290",
                       "subject_code": "BIOL", "title": "Cancer Biology"})
        row.update({"course_key": course["course_key"], "course_code": course["code"],
                    "course_title": course["title"]})
        options = {"20001": {"id": "20001", "name": "S02 (CRN: 16196)", "crn": "16196",
                              "course_code": "BIOL 1290"}}
        adoptions = {"20001": {"crn": "16196", "courseName": "Cancer Biology",
                                "items": [{"itemId": "b1", "longTitle": "Biology of Cancer", "isBook": "T"}]}}
        rows, summary = merge_course_results(inventory, ledger, options, adoptions, {}, "2026-09-27")
        self.assertEqual(rows[0]["status"], "found")
        self.assertEqual(rows[0]["materials"][0]["section_crn"], "16196")
        self.assertIn("absent from captured roster", rows[0]["term_evidence"][-1]["course_identity_match_basis"])
        self.assertEqual(summary["unmapped_store_sections"], 0)

    def test_unlisted_store_section_is_not_joined_to_nonunique_course_identity(self):
        inventory, ledger, _, _, _ = sample_inputs(items=[])
        duplicate = dict(inventory["courses"][0], course_key="brown:another:duplicate")
        inventory["courses"].append(duplicate)
        options = {"20001": {"id": "20001", "name": "S02 (CRN: 16196)", "crn": "16196",
                              "course_code": "AFRI 0090"}}
        adoptions = {"20001": {"crn": "16196", "courseName": "An Introduction to Africana Studies",
                                "items": [{"itemId": "b1", "longTitle": "Small Place", "isBook": "T"}]}}
        rows, summary = merge_course_results(inventory, ledger, options, adoptions, {}, "2026-09-27")
        self.assertEqual(rows[0]["materials"], [])
        self.assertEqual(summary["unmapped_store_sections"], 1)

    def test_empty_adoption_list_is_not_a_no_textbook_claim(self):
        inputs = sample_inputs(items=[])
        rows, _ = merge_course_results(*inputs[:4], inputs[4], "2026-09-27")
        self.assertEqual(rows[0]["status"], "searched-no-book-evidence")
        self.assertNotIn("explicit-no-textbook", rows[0]["status"])

    def test_null_adoption_list_stays_ambiguous(self):
        inputs = sample_inputs(items=None)
        rows, _ = merge_course_results(*inputs[:4], inputs[4], "2026-09-27")
        self.assertEqual(rows[0]["status"], "ambiguous")

    def test_fall_only_empty_result_keeps_other_term_as_access_gap(self):
        inputs = sample_inputs(items=[], extra_term=True)
        rows, _ = merge_course_results(*inputs[:4], inputs[4], "2026-09-27")
        self.assertEqual(rows[0]["status"], "source-access-limited")
        self.assertTrue(any("202620" in gap for gap in rows[0]["gaps"]))

    def test_course_without_fall_offering_is_not_overwritten_by_fall_scan(self):
        inventory, ledger, *_ = sample_inputs(items=[])
        inventory["courses"][0]["term_offerings"] = [{"term_code": "202620", "sections": [{"crn": "24888"}]}]
        rows, _ = merge_course_results(inventory, ledger, {}, {}, {}, "2026-09-27")
        self.assertEqual(rows[0]["status"], "source-access-limited")
        self.assertEqual(rows[0]["materials"], [])

    def test_selector_access_error_is_not_reported_as_no_book_evidence(self):
        inputs = sample_inputs(items=[])
        rows, _ = merge_course_results(*inputs[:4], inputs[4], "2026-09-27",
                                       {"AFRI|0090": "HTTP Error 429: Too Many Requests"})
        self.assertEqual(rows[0]["status"], "source-access-limited")
        self.assertIn("429", rows[0]["status_evidence"])


if __name__ == "__main__":
    unittest.main()
