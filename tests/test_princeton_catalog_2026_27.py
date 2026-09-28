import hashlib
import json
import lzma
import tempfile
import unittest
from pathlib import Path

from scripts.princeton_catalog_2026_27 import (
    build_inventory,
    consolidate_records,
    extract_page_records,
    parse_heading,
)


class PrincetonAnnualCatalogTests(unittest.TestCase):
    def test_heading_keeps_term_crosslist_and_distribution_as_distinct_facts(self):
        parsed = parse_heading(
            "COS", "126",
            "Computer Science: An Interdisciplinary Approach (also EGR 126) Fall/Spring QCR",
        )
        self.assertEqual(parsed["title"], "Computer Science: An Interdisciplinary Approach")
        self.assertEqual(parsed["crosslisted_codes"], ["EGR 126"])
        self.assertEqual(parsed["catalog_term_labels"], ["Fall", "Spring"])
        self.assertEqual(parsed["catalog_term_status"], "catalog-term-label-present")
        self.assertEqual(parsed["catalog_heading_qualifiers"], "QCR")
        science = parse_heading("AST", "203", "The Universe Spring QCR or SEN")
        self.assertEqual(science["title"], "The Universe")
        self.assertEqual(science["catalog_term_labels"], ["Spring"])
        self.assertEqual(science["catalog_heading_qualifiers"], "QCR or SEN")

    def test_not_offered_and_term_unspecified_are_not_inferred_as_offerings(self):
        not_offered = parse_heading("COS", "109", "Computers in Our World Not offered this year QCR")
        no_term = parse_heading("ITA", "207", "Studies in Italian Language and Style")
        self.assertEqual(not_offered["catalog_term_labels"], [])
        self.assertEqual(not_offered["catalog_term_status"], "not-offered-this-year")
        self.assertEqual(no_term["catalog_term_status"], "no-catalog-term-label")
        self.assertEqual(no_term["catalog_term_labels"], [])

    def test_reader_lines_preserve_excerpts_and_remove_overlapping_reader_context(self):
        page = {
            "id": 1,
            "title": "Computer Science | Undergraduate Announcement (https://ua.princeton.edu/cos)",
            "url": "https://ua.princeton.edu/cos",
            "total": 8,
            "reader_excerpt": "\n".join([
                "L4: ### COS 126 - Computer Science: An Interdisciplinary Approach (also EGR 126) Fall/Spring QCR",
                "L5: Introductory description.",
                "L6: ### COS 217 - Introduction to Programming Systems Spring QCR",
                "L7: Systems description.",
                "L8: Back to",
                "L4: ### COS 126 - Computer Science: An Interdisciplinary Approach (also EGR 126) Fall/Spring QCR",
                "L5: Introductory description.",
            ]),
        }
        rows, status = extract_page_records(
            page, catalog_scope="2026-27 Undergraduate Announcement course listings",
            checked_on="2026-09-28",
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(status["course_heading_count"], 2)
        self.assertEqual(rows[0]["_source_record"]["source_title"],
                         "Computer Science | Undergraduate Announcement")
        self.assertEqual(rows[0]["description"], "Introductory description.")
        self.assertEqual(rows[0]["_source_record"]["source_location"], "Web-reader lines 4-5")

    def test_dedupe_requires_exact_primary_code_and_title(self):
        scope = "2026-27 Undergraduate Announcement course listings"
        p1 = {"id": 1, "title": "Computer Science | Undergraduate Announcement (https://ua.princeton.edu/cos)",
              "url": "https://ua.princeton.edu/cos", "total": 3,
              "reader_excerpt": "L1: ### COS 126 - Computer Science: An Interdisciplinary Approach Fall QCR\nL2: Intro."}
        p2 = {"id": 2, "title": "Engineering | Undergraduate Announcement (https://ua.princeton.edu/egr)",
              "url": "https://ua.princeton.edu/egr", "total": 5,
              "reader_excerpt": "L2: ### COS 126 - Computer Science: An Interdisciplinary Approach Spring QCR\nL3: Intro.\n"
                               "L4: ### COS 126 - Computing in Context Fall QCR\nL5: Other."}
        rows1, _ = extract_page_records(p1, catalog_scope=scope, checked_on="2026-09-28")
        rows2, _ = extract_page_records(p2, catalog_scope=scope, checked_on="2026-09-28")
        merged, _ = consolidate_records(rows1 + rows2, institution="Princeton University",
                                         catalog_year="2026-27", catalog_scope=scope,
                                         source_index_url="https://ua.princeton.edu/fields-study")
        self.assertEqual(len(merged), 2)
        exact = next(row for row in merged if row["title"] == "Computer Science: An Interdisciplinary Approach")
        conflict = next(row for row in merged if row["title"] == "Computing in Context")
        self.assertTrue(exact["course_key"].startswith("princeton:cos 126:"))
        self.assertEqual(len(exact["catalog_source_records"]), 2)
        self.assertEqual(exact["catalog_term_labels"], ["Fall", "Spring"])
        self.assertTrue(conflict["course_key"].startswith("princeton:cos 126:"))
        self.assertEqual(conflict["catalog_identity_status"], "same-code-different-title-review")

    def test_build_writes_hashed_course_archive_and_scope_counts(self):
        page = {
            "id": 1,
            "title": "Computer Science | Undergraduate Announcement (https://ua.princeton.edu/cos)",
            "url": "https://ua.princeton.edu/cos",
            "total": 4,
            "reader_excerpt": "L1: ## Courses\nL2: ### COS 126 - Intro to Computing Fall QCR\nL3: Official description.\nL4: Back to",
        }
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary) / "catalog"
            manifest = build_inventory(
                pages=[page], institution="Princeton University", catalog_scope="2026-27 Undergraduate Announcement course listings",
                source_index_url="https://ua.princeton.edu/fields-study", capture_file="fixture.jsonl",
                expected_pages=1, checked_on="2026-09-28", out_dir=out,
                filename="courses.json.xz", scope_note="Annual course catalog fixture.", exclusions=[],
            )
            compressed = (out / "courses.json.xz").read_bytes()
            self.assertEqual(hashlib.sha256(compressed).hexdigest(), manifest["files"][0]["compressed_sha256"])
            payload = json.loads(lzma.decompress(compressed))
            self.assertEqual(len(payload["courses"]), 1)
            self.assertEqual(manifest["source_page_status_counts"], {"course-records-exposed": 1})
            self.assertEqual(payload["courses"][0]["record_scope"], "annual-catalog-course")

    def test_generated_princeton_catalog_archives_match_manifests(self):
        root = Path(__file__).resolve().parents[1] / "data" / "expansion"
        for dirname, filename, expected in (
            ("princeton-ua-catalog-2026-27", "undergraduate-courses.json.xz", 1557),
            ("princeton-graduate-catalog-2026-27", "graduate-permanent-courses.json.xz", 1250),
        ):
            folder = root / dirname
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            entry = manifest["files"][0]
            data = (folder / filename).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["compressed_sha256"])
            payload = json.loads(lzma.decompress(data))
            courses = payload["courses"]
            self.assertEqual(len(courses), expected)
            self.assertEqual(len({course["course_key"] for course in courses}), expected)
            self.assertEqual(manifest["course_entries"], expected)
            if dirname == "princeton-graduate-catalog-2026-27":
                conflicts = [row for row in courses
                             if row["catalog_identity_status"] == "shared-code-different-term-title-review"]
                self.assertEqual(len(conflicts), len(manifest["cross_inventory_code_title_conflicts"]))
                self.assertEqual(len(conflicts), manifest["same_code_different_title_course_rows_needing_review"])
                self.assertTrue(all(row["catalog_identity_conflicts"] for row in conflicts))


if __name__ == "__main__":
    unittest.main()
