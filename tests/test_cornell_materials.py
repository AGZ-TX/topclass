import hashlib
import json
import lzma
import tempfile
import unittest
from pathlib import Path

from scripts.cornell_materials import (
    CornellStoreClient,
    SourceError,
    _canonical_isbn,
    build_ledger,
    description_evidence,
    load_inventory,
    run_store_research,
    write_ledger,
)


class CornellMaterialsTests(unittest.TestCase):
    def test_inventory_has_unique_cornell_keys(self):
        root = Path(__file__).resolve().parents[1] / "data" / "expansion" / "cornell-roster-2026-27"
        _, courses = load_inventory(root)
        keys = [course["course_key"] for course in courses]
        self.assertEqual(len(keys), 4454)
        self.assertEqual(len(keys), len(set(keys)))

    def test_description_scan_keeps_explicit_citation_and_generic_statement_separate(self):
        course = {
            "course_key": "cornell:TEST:1010",
            "source_url": "https://classes.cornell.edu/browse/roster/FA26/subject/TEST",
            "description": 'The assigned book is "A Clearly Named Book". Additional readings will be provided on Canvas.',
        }
        items, statements = description_evidence(course, "2026-09-27")
        self.assertEqual([item["source_title_or_citation"] for item in items], ["A Clearly Named Book"])
        self.assertTrue(items[0]["recurrence_eligible"])
        self.assertEqual(len(statements), 1)
        self.assertFalse(statements[0]["recurrence_eligible"])

    def test_rhetorical_quotes_are_not_extracted_as_books(self):
        course = {
            "course_key": "cornell:TEST:1020",
            "source_url": "https://classes.cornell.edu/browse/roster/FA26/subject/TEST",
            "description": 'W.E.B. Du Bois warned that "the problem of the color line" shapes the century. Students discuss it.',
        }
        items, statements = description_evidence(course, "2026-09-27")
        self.assertEqual(items, [])
        self.assertEqual(statements, [])

    def test_null_store_items_are_ambiguous_not_no_material(self):
        course = {"course_key": "cornell:CS:1110", "code": "CS 1110", "title": "Introduction", "description": ""}
        responses = {"841076": ("https://store.example/api?ccId=841076", [{
            "crn": "17236", "courseName": "CS 1110-001 : Intro Computing", "sectionName": "001",
            "title": "CS 1110-001 : Intro Computing (CRN: 17236)", "items": None,
        }])}
        lookup = {"cornell:CS:1110": {"status": "queried-no-items", "source_url": "https://www.cornellstore.com/adoption-search"}}
        sections = {"cornell:CS:1110": [{"course_key": "cornell:CS:1110", "store_section_id": "841076",
                                            "store_option_name": "001 - Instructor (CRN: 17236)",
                                            "crn": "17236"}]}
        payload, manifest = build_ledger([course], checked_on="2026-09-27", store_responses=responses,
                                         store_lookup_status=lookup, store_section_ids=sections,
                                         store_source_state={"status": "completed"})
        self.assertEqual(payload["materials"][0]["status"], "ambiguous")
        self.assertEqual(payload["materials"][0]["store_sections"][0]["store_items_status"], "null-or-not-listed")
        self.assertNotIn("searched-no-public-material", manifest["status_counts"])

    def test_failed_adoption_batch_marks_actual_lookup_limited_and_keeps_gap_evidence(self):
        course = {"course_key": "cornell:CS:1110", "code": "CS 1110", "title": "Introduction", "description": ""}
        failure = {"http_status": 400, "message": "Cornell Store API error 400: Script Execution Usage Limit Exceeded",
                   "url": "https://www.cornellstore.com/service?ccId=one,two", "retry_after": None}
        lookup = {"cornell:CS:1110": {"status": "unqueried-after-access-limit",
                                      "request_url": failure["url"], "evidence": "No result"}}
        sections = {"cornell:CS:1110": [{"course_key": "cornell:CS:1110", "store_section_id": "841076",
                                            "store_option_name": "001 - Instructor (CRN: 17236)", "crn": "17236"}]}
        payload, manifest = build_ledger([course], checked_on="2026-09-27", store_lookup_status=lookup,
                                         store_section_ids=sections,
                                         store_source_state={"status": "access-limited", "failure": failure})
        row = payload["materials"][0]
        self.assertEqual(row["actual_materials_search_status"], "source-access-limited")
        self.assertIn("HTTP 400", row["gaps"][-1])
        self.assertIn("no section-specific item response", row["sources_checked"][1]["evidence_excerpt"].lower())
        self.assertEqual(row["store_sections"][0]["store_items_status"], "source-access-limited")
        self.assertEqual(manifest["actual_materials_search_status_counts"], {"source-access-limited": 1})

    def test_found_store_item_preserves_direct_citation_and_recurrence_key(self):
        course = {"course_key": "cornell:AAS:2620", "code": "AAS 2620", "title": "Example", "description": ""}
        api_url = "https://www.cornellstore.com/service?ccId=834872"
        responses = {"834872": (api_url, [{
            "crn": "8488", "courseName": "AAS 2620-001 : Intro to Asian Am Lit", "sectionName": "001",
            "title": "AAS 2620-001 : Intro to Asian Am Lit (CRN: 8488)",
            "items": [{"isbn": "9780156034029", "longTitle": "The Reluctant Fundamentalist",
                       "bookAuthor": "Hamid", "bookEdition": "", "courseMaterialRequirement": "Required",
                       "isBook": "T"}],
        }])}
        lookup = {"cornell:AAS:2620": {"status": "items-found", "source_url": "https://www.cornellstore.com/adoption-search"}}
        sections = {"cornell:AAS:2620": [{"course_key": "cornell:AAS:2620", "store_section_id": "834872",
                                             "store_option_name": "001 - Pegues (CRN: 8488)", "crn": "8488"}]}
        payload, manifest = build_ledger([course], checked_on="2026-09-27", store_responses=responses,
                                         store_lookup_status=lookup, store_section_ids=sections,
                                         store_source_state={"status": "completed"})
        row = payload["materials"][0]
        self.assertEqual(row["status"], "found")
        self.assertEqual(row["actual_materials_search_status"], "found")
        self.assertEqual(row["materials"][0]["resource_title"], "The Reluctant Fundamentalist")
        self.assertEqual(row["materials"][0]["assigned_vs_suggested_wording"], "Required")
        self.assertEqual(row["materials"][0]["recurrence_key"], "isbn:9780156034029")
        self.assertEqual(manifest["public_store_material_items"], 1)

    def test_isbn_10_and_isbn_13_recurrence_keys_canonicalize_to_one_work(self):
        self.assertEqual(_canonical_isbn("0-156-03402-6"), "9780156034029")
        self.assertEqual(_canonical_isbn("9780156034029"), "9780156034029")

    def test_store_access_failure_stops_without_retries(self):
        class BlockedClient:
            request_count = 1
            cache_hits = 0

            def __init__(self):
                self.calls = 0

            def get(self, params):
                self.calls += 1
                if self.calls == 1:
                    return {"adoptionSearchParam": {"Options": [{"id": "206", "name": "Cornell University"}]}}, "https://store.example/schools"
                raise SourceError("Cornell Store returned HTTP 429", url="https://store.example/terms",
                                  status=429, retry_after="30")

        client = BlockedClient()
        courses = [{"course_key": "cornell:TEST:1010", "subject_code": "TEST", "catalog_number": "1010",
                    "code": "TEST 1010", "description": ""}]
        responses, lookups, _, state = run_store_research(courses, client, checked_on="2026-09-27")
        self.assertEqual(client.calls, 2)
        self.assertEqual(responses, {})
        self.assertEqual(state["status"], "access-limited")
        self.assertEqual(state["failure"]["retry_after"], "30")
        self.assertEqual(lookups["cornell:TEST:1010"]["status"], "source-access-limited")

    def test_writer_records_compressed_integrity_metadata(self):
        payload, manifest = build_ledger([], checked_on="2026-09-27", store_source_state={"status": "not-queried"})
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            write_ledger(out, payload, manifest)
            entry = manifest["files"][0]
            compressed = (out / entry["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
            self.assertEqual(json.loads(lzma.decompress(compressed))["materials"], [])

    def test_saved_cornell_ledger_has_complete_section_scan_and_nulls_are_ambiguous(self):
        root = Path(__file__).resolve().parents[1]
        directory = root / "data" / "expansion" / "cornell-materials-2026-27"
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        compressed = (directory / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["materials"]
        by_key = {row["course_key"]: row for row in rows}
        self.assertEqual(len(rows), 4454)
        self.assertEqual(len(by_key), 4454)

        aas = by_key["cornell:AAS:2620"]
        self.assertEqual(aas["status"], "found")
        self.assertEqual(aas["actual_materials_search_status"], "found")
        expected = {
            ("The Reluctant Fundamentalist", "Hamid", "9780156034029"),
            ("When The Emperor Was Divine", "Otsuka", "9780385721813"),
            ("Thousand Star Hotel", "Phi", "9781566894708"),
        }
        found = {(item["resource_title"], item["author"], item["isbn"]) for item in aas["materials"]}
        self.assertEqual(found, expected)
        self.assertTrue(all(item["assigned_vs_suggested_wording"] == "Required" for item in aas["materials"]))
        self.assertTrue(all(item["crn"] == "8488" and item["checked_on"] == manifest["checked_on"]
                            for item in aas["materials"]))
        self.assertEqual(len(aas["store_sections"]), 1)
        self.assertEqual(aas["store_sections"][0]["store_items_status"], "listed")

        cs = by_key["cornell:CS:1110"]
        self.assertEqual(cs["status"], "ambiguous")
        self.assertEqual(cs["actual_materials_search_status"], "ambiguous")
        self.assertEqual(cs["materials"], [])
        self.assertEqual(len(cs["store_sections"]), 22)
        self.assertTrue(all(section["store_items_status"] == "null-or-not-listed"
                            for section in cs["store_sections"]))
        self.assertTrue(any(source["lookup_status"] == "ambiguous"
                            for source in cs["sources_checked"]
                            if source["source_title"] == "The Cornell Store, View Textbooks by Course"))

        aap = by_key["cornell:AAP:1100"]
        self.assertEqual(aap["status"], "ambiguous")
        self.assertEqual(aap["actual_materials_search_status"], "ambiguous")
        self.assertEqual(len(aap["store_sections"]), 9)
        self.assertTrue(all(section["store_items_status"] == "null-or-not-listed"
                            for section in aap["store_sections"]))
        self.assertEqual(manifest["course_keys_with_catalog_statements"], 704)
        self.assertEqual(manifest["status_counts"], {"ambiguous": 3312, "found": 1142})
        self.assertEqual(manifest["actual_materials_search_status_counts"], {"ambiguous": 3312, "found": 1142})
        self.assertEqual(manifest["store_source_state"]["status"], "completed")
        self.assertEqual(manifest["store_source_state"]["course_section_options"], 16308)
        self.assertEqual(manifest["store_source_state"]["adoption_batches"], 816)
        self.assertEqual(manifest["store_source_state"]["max_ids_per_adoption_request"], 20)
        self.assertEqual(manifest["store_source_state"]["minimum_request_spacing_seconds"], 1.0)
        history = manifest["store_source_state"]["recovery_history"]
        failed60 = next(item for item in history if item["batch_size"] == 60)
        probe5 = next(item for item in history if item["batch_size"] == 5)
        full20 = next(item for item in history if item["batch_size"] == 20)
        self.assertEqual(failed60["http_status"], 400)
        self.assertFalse(failed60["same_failed_batch_retried"])
        self.assertEqual(probe5["http_status"], 200)
        self.assertEqual(probe5["items_null_count"], 5)
        self.assertEqual(full20["section_responses"], 16308)


if __name__ == "__main__":
    unittest.main()
