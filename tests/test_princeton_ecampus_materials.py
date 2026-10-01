import hashlib
import json
import lzma
import unittest
from pathlib import Path

from scripts.princeton_ecampus_materials import (
    canonical_resource,
    parse_course_list_html,
    resolve_identity,
)


BOOKSTORE_FIXTURE = """
<div class="course-wrapper" id="course-wrapper-7668415">
  <div class="course-header"><h2><span class="levels1-2">COS 126</span>
    <span class="levels3-4">L01</span><span class="semester">Fall 2026</span></h2></div>
  <div class="course-name-inst">Computer Science: An Interdisc
    <span class="course-inst"> - Ada Lovelace</span></div>
  <div class="course-book" id="course-book-wrapper-7889394">
    <div class="importance">REQUIRED</div><div class="title"><h3>COMPUTER SCIENCE AN INTERDISCIPLINARY APPROACH</h3></div>
    <div class="author">SEDGEWICK, ROBERT; WAYNE, KEVIN</div>
    <div class="book-data isbn">ISBN13: 9780134076423</div>
    <div class="book-data edition">EDITION: 1ST</div>
    <div class="book-data publisher">PUBLISHER: Addison-Wesley Professional</div>
  </div>
</div>
<div class="course-wrapper" id="course-wrapper-7668444">
  <div class="course-header"><h2><span class="levels1-2">COS 597B</span>
    <span class="levels3-4">S01</span><span class="semester">Fall 2026</span></h2></div>
  <div class="course-name-inst">Adv. Topics in Computer Sci<span class="course-inst"> - B. Lake</span></div>
</div>
"""


class PrincetonEcampusMaterialsTests(unittest.TestCase):
    def test_parser_extracts_section_role_bibliography_and_empty_result(self):
        rows = parse_course_list_html(BOOKSTORE_FIXTURE)
        self.assertEqual(len(rows), 2)
        cos126 = next(row for row in rows if row["code_key"] == "cos 126")
        self.assertEqual(cos126["selection_id"], "7668415")
        self.assertEqual(cos126["section"], "L01")
        self.assertEqual(cos126["term"], "Fall 2026")
        self.assertEqual(cos126["course_title_as_displayed"], "Computer Science: An Interdisc")
        self.assertEqual(cos126["instructors"], "Ada Lovelace")
        self.assertEqual(len(cos126["books"]), 1)
        item = cos126["books"][0]
        resource = canonical_resource(item, course_key="princeton:cos 126", course_code="COS 126",
                                      course_title="Computer Science: An Interdisciplinary Approach",
                                      checked_on="2026-09-28")
        self.assertEqual(resource["isbn"], "9780134076423")
        self.assertEqual(resource["isbn_validation"], "checksum-valid")
        self.assertEqual(resource["edition"], "1ST")
        self.assertEqual(resource["publisher"], "Addison-Wesley Professional")
        self.assertEqual(resource["assignment_role"], "required")
        cos597 = next(row for row in rows if row["code_key"] == "cos 597b")
        self.assertEqual(cos597["books"], [])

    def test_code_title_ambiguity_is_not_resolved_by_guess(self):
        catalog = [
            {"course_key": "princeton:cos 597b", "code": "COS 597B", "title": "Advanced Topics in Computer Science"},
            {"course_key": "princeton:cos 597b:topic", "code": "COS 597B", "title": "Advanced Topics in Computer Science: AI Agents"},
        ]
        mapping = {"cos 597b": catalog}
        key, status, candidates = resolve_identity("cos 597b", "Adv. Topics in Computer Sci", mapping)
        self.assertEqual(key, "")
        self.assertEqual(status, "ambiguous-course-code-title")
        self.assertEqual(len(candidates), 2)

    def test_generated_princeton_ledger_matches_manifest_and_retains_coverage(self):
        root = Path(__file__).resolve().parents[1] / "data" / "expansion" / "princeton-materials-2026-27"
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["files"][0]
        compressed = (root / entry["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), entry["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["materials"]
        self.assertEqual(len(rows), entry["records"])
        self.assertEqual(len({row["course_key"] for row in rows}), len(rows))
        self.assertEqual(manifest["eCampus_selector_section_ids"], 1517)
        captures_path = root / "course-list-captures.jsonl"
        captures = [json.loads(line) for line in captures_path.read_text(encoding="utf-8").splitlines() if line]
        self.assertEqual(manifest["eCampus_result_batches"], len(captures))
        self.assertEqual(hashlib.sha256(captures_path.read_bytes()).hexdigest(),
                         manifest["capture_files"][1]["sha256"])
        returned = {section_id for batch in captures for section_id in batch["returned_section_ids"]}
        self.assertEqual(len(returned), 1517)
        self.assertEqual(manifest["course_sections_missing_from_result_pages"], 0)
        term_only = [json.loads(line) for line in (root / "term-only-course-identities.jsonl").read_text(encoding="utf-8").splitlines() if line]
        self.assertEqual(len(term_only), manifest["course_keys_not_in_registered_catalog_map"])
        self.assertTrue(all(row["code"] and row["course_key"] for row in term_only))
        cos126 = next(row for row in rows if row["course_key"] == "princeton:cos 126")
        self.assertTrue(any(item.get("isbn") == "9780134076423" for item in cos126["materials"]))


if __name__ == "__main__":
    unittest.main()
