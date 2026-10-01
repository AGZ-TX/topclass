import copy
import csv
import hashlib
import io
import json
import lzma
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from book_matches import build_matches, load_readings, load_resolutions, main, render, summarize
from materials_ledger import is_book_material

SAVED_ROOT = Path(__file__).resolve().parents[2] / "data" / "expansion"


class BookMatchTests(unittest.TestCase):
    def test_package_import_does_not_require_scripts_on_python_path(self):
        repository = Path(__file__).resolve().parents[2]
        command = "import sys; sys.path.insert(0, " + repr(str(repository)) + "); from scripts.book_matches import build_matches; assert build_matches([]) == []"
        result = subprocess.run([sys.executable, "-I", "-c", command], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.folder = self.root / "reading-enrichment-2026-10-01"
        self.folder.mkdir()
        self.rows = [{"course_key": "mit:1", "institution": "MIT", "code": "6.001",
                      "title": "Computer Science", "evidence_id": "mit-1", "materials": [{
                          "resource_type": "book", "exact_source_title_or_citation": "Algorithms",
                          "authors": "Example Author", "edition": "3rd", "isbn": None,
                          "citation": "Example Author. Algorithms. 3rd edition.",
                          "assignment_role": "required", "source_url": "https://ocw.mit.edu/course",
                          "source_year": "2008", "evidence_id": "mit-1"}]}]
        self.resolution = {"evidence_id": "mit-1", "material_index": 0, "course_book_title": "Algorithms",
                           "course_citation": "Example Author. Algorithms. 3rd edition.",
                           "publisher_title": "Algorithms", "publisher_authors": "Example Author",
                           "publisher_edition": "Third Edition", "isbn": "9780262033848", "format_name": "Hardcover",
                           "source_url": "https://mitpress.mit.edu/book/algorithms", "match_status": "edition-confirmed",
                           "match_rationale": "Title, author and the stated third edition match the publisher record.",
                           "checked_on": "2026-10-01"}

    def tearDown(self):
        self.temp.cleanup()

    def write_readings(self, all_saved=False):
        folder = self.root / "course-materials-2026-27" if all_saved else self.folder
        folder.mkdir(exist_ok=True)
        collection = "entries" if all_saved else "materials"
        raw = lzma.compress(json.dumps({collection: self.rows}).encode())
        (folder / "materials.json.xz").write_bytes(raw)
        (folder / "manifest.json").write_text(json.dumps({"files": [{"file": "materials.json.xz",
            "collection": collection, "records": len(self.rows), "compressed_sha256": hashlib.sha256(raw).hexdigest()}]}))

    def write_resolution(self, records=None):
        payload = {"format": "topclass-isbn-evidence-v1", "checked_on": "2026-10-01",
                   "resolutions": records if records is not None else [self.resolution]}
        (self.folder / "isbn-evidence-a.json").write_text(json.dumps(payload))

    def test_missing_isbn_keeps_course_source_and_explicit_unknowns(self):
        before = copy.deepcopy(self.rows)
        row = build_matches(self.rows)[0]
        self.assertEqual((row["book_title"], row["course_code"]), ("Algorithms", "6.001"))
        self.assertEqual(row["isbn_status"], "missing")
        self.assertEqual(row["matched_isbn"], "")
        self.assertEqual(row["course_citation"], self.resolution["course_citation"])
        self.assertEqual(row["source_year"], "2008")
        self.assertFalse(row["current_adoption_verified"])
        self.assertEqual(self.rows, before)

    def test_source_isbn10_is_canonical_but_not_independently_verified(self):
        self.rows[0]["materials"][0]["isbn"] = "0-262-03384-4"
        row = build_matches(self.rows)[0]
        self.assertEqual(row["assigned_isbn"], "9780262033848")
        self.assertEqual(row["matched_isbn"], "9780262033848")
        self.assertEqual(row["isbn_status"], "course-source-isbn")
        self.assertFalse(row["bibliography_verified"])

    def test_indexed_only_source_status_survives_book_and_csv_exports(self):
        status = 'indexed-only; live page not verified'
        self.rows[0]['materials'][0]['source_verification_status'] = status
        rows = build_matches(self.rows)
        self.assertEqual(rows[0]['source_verification_status'], status)
        self.assertIn(status, render(rows, 'csv'))

    def test_invalid_source_isbn_is_retained_without_match(self):
        self.rows[0]["materials"][0]["isbn"] = "9780262033849"
        row = build_matches(self.rows)[0]
        self.assertEqual(row["assigned_isbn_raw"], "9780262033849")
        self.assertEqual(row["assigned_isbn"], "")
        self.assertEqual(row["isbn_status"], "invalid-course-source-isbn")

    def test_library_reserve_isbn_does_not_become_an_instructor_assigned_edition(self):
        material = self.rows[0]["materials"][0]
        material.update(isbn="9780262033848", association_status="library-course-reserve-candidate",
                        metadata_origin={"isbn": "library-bibliography"})
        row = build_matches(self.rows)[0]
        self.assertEqual(row["assigned_isbn"], "")
        self.assertEqual(row["matched_isbn"], "")
        self.assertEqual(row["candidate_isbn"], "9780262033848")
        self.assertEqual(row["isbn_status"], "library-reserve-candidate")
        self.assertEqual(row["isbn_origin"], "library-bibliography")
        self.assertEqual(row["bibliographic_source_url"], row["course_source_url"])
        self.assertFalse(row["publisher_title"])
        self.assertEqual(row["assigned_edition"], "")
        self.assertEqual(row["library_edition"], "3rd")
        self.assertFalse(row["current_adoption_verified"])

    def test_library_isbn_ambiguity_cannot_be_overridden_by_citation_fallback(self):
        material = self.rows[0]["materials"][0]
        material.update(isbn=None, association_status="library-course-reserve-candidate",
                        citation=material["citation"] + " ISBN 9780262033848",
                        library_bibliography={"isbn": ["9780262033848", "9780262046305"]})
        row = build_matches(self.rows)[0]
        self.assertEqual(row["candidate_isbn"], "")
        self.assertEqual(row["assigned_isbn"], "")
        self.assertEqual(row["isbn_status"], "missing")

    def test_publisher_edition_confirmation_does_not_rewrite_assigned_fields(self):
        self.write_resolution()
        resolved = load_resolutions(self.folder, self.rows)
        row = build_matches(self.rows, resolved)[0]
        self.assertEqual(row["matched_isbn"], "9780262033848")
        self.assertEqual(row["assigned_isbn"], "")
        self.assertEqual(row["assigned_edition"], "3rd")
        self.assertEqual(row["isbn_status"], "publisher-edition-matched")
        self.assertEqual(row["bibliographic_source_url"], self.resolution["source_url"])
        self.assertTrue(row["bibliography_verified"])

    def test_unknown_edition_is_candidate_only(self):
        self.rows[0]["materials"][0]["edition"] = None
        self.resolution["match_status"] = "edition-unconfirmed"
        self.write_resolution()
        row = build_matches(self.rows, load_resolutions(self.folder, self.rows))[0]
        self.assertEqual(row["candidate_isbn"], "9780262033848")
        self.assertEqual(row["matched_isbn"], "")
        self.assertEqual(row["assigned_edition"], "")
        self.assertFalse(row["bibliography_verified"])

    def test_resolution_rejects_stale_unknown_invalid_nonbook_and_conflicting_records(self):
        mutations = [("evidence_id", "unknown"), ("material_index", 1), ("material_index", True),
                     ("course_book_title", "Other book"), ("course_citation", "Old citation"),
                     ("isbn", "9780262033849"), ("source_url", "https://mitpress.mit.edu.evil.example/book"),
                     ("source_url", "http://mitpress.mit.edu/book"), ("publisher_edition", "Fourth Edition"),
                     ("checked_on", "2026-99-01"), ("publisher_title", "Different book")]
        original = copy.deepcopy(self.resolution)
        for field, value in mutations:
            self.resolution = original | {field: value}
            self.write_resolution()
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                load_resolutions(self.folder, self.rows)
        self.resolution = original
        self.rows[0]["materials"][0]["isbn"] = "9780262046305"
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "conflict"):
            load_resolutions(self.folder, self.rows)
        self.rows[0]["materials"][0]["isbn"] = None
        self.rows[0]["materials"][0]["resource_type"] = "article"
        with self.assertRaisesRegex(ValueError, "book"):
            load_resolutions(self.folder, self.rows)

    def test_duplicate_resolution_and_unconfirmed_missing_rationale_rejected(self):
        self.write_resolution([self.resolution, self.resolution])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_resolutions(self.folder, self.rows)
        self.resolution["match_status"] = "edition-unconfirmed"
        self.resolution["match_rationale"] = ""
        self.write_resolution()
        with self.assertRaises(ValueError):
            load_resolutions(self.folder, self.rows)

    def test_source_versions_and_material_indices_preserved(self):
        self.rows[0]["materials"].append({"resource_type": "article", "title": "Article"})
        self.rows[0]["materials"].append(copy.deepcopy(self.rows[0]["materials"][0]))
        self.rows.append(copy.deepcopy(self.rows[0]) | {"course_key": "mit:2", "code": "6.002"})
        rows = build_matches(self.rows)
        self.assertEqual(len(rows), 4)
        self.assertEqual([row["material_index"] for row in rows], [0, 2, 0, 2])
        self.assertEqual(summarize(rows)["mappings"], 4)
        self.assertEqual(summarize(rows)["missing_isbn_rows"], 4)

    def test_filters_use_university_alias_and_exact_course_code(self):
        self.assertEqual(len(build_matches(self.rows, university="Massachusetts Institute of Technology", course="6.001")), 1)
        self.assertEqual(build_matches(self.rows, university="Cornell"), [])
        self.assertEqual(build_matches(self.rows, course="6.00"), [])
        with self.assertRaisesRegex(ValueError, "university"):
            build_matches(self.rows, university="Unknown University")

    def test_manifest_hash_validation_and_all_saved_loading(self):
        self.write_readings()
        self.assertEqual(load_readings(self.root), self.rows)
        self.write_readings(all_saved=True)
        self.assertEqual(load_readings(self.root, all_saved=True), self.rows)
        (self.folder / "materials.json.xz").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            load_readings(self.root)

    def test_cli_json_csv_and_noclobber_output(self):
        self.write_readings()
        captured = io.StringIO()
        with redirect_stdout(captured):
            self.assertEqual(main(["--root", str(self.root), "--format", "json"]), 0)
        payload = json.loads(captured.getvalue())
        self.assertEqual(payload["summary"]["mappings"], 1)
        self.assertEqual(payload["matches"][0]["book_title"], "Algorithms")
        output = self.root / "matches.csv"
        self.assertEqual(main(["--root", str(self.root), "--out", str(output)]), 0)
        with output.open(newline="") as handle:
            self.assertEqual(list(csv.DictReader(handle))[0]["course_code"], "6.001")
        before = output.read_bytes()
        with self.assertRaises(FileExistsError):
            main(["--root", str(self.root), "--out", str(output)])
        self.assertEqual(output.read_bytes(), before)

    def test_saved_supplement_preserves_original_readings_and_has_no_knowledge_claims(self):
        source_rows = load_readings(SAVED_ROOT)
        rows = build_matches(source_rows)
        folder = SAVED_ROOT / "reading-enrichment-2026-10-01"
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertEqual(sum(len(source["materials"]) for source in source_rows), manifest["material_records"])
        self.assertEqual(len(rows), sum(is_book_material(material) for source in source_rows for material in source["materials"]))
        self.assertEqual(
            {row["course_key"] for row in rows},
            {row["course_key"] for row in source_rows
             if any(is_book_material(material) for material in row["materials"])})
        original = set()
        for name in ("evidence-a.json", "evidence-b.json"):
            for evidence in json.loads((folder / name).read_text())["evidence"]:
                for match in evidence["matches"]:
                    for index, material in enumerate(evidence["materials"]):
                        original.add((match["course_key"], evidence["evidence_id"], index, material["title"], material["citation"]))
        actual = {(row["course_key"], row["evidence_id"], row["material_index"], row["book_title"], row["course_citation"]) for row in rows}
        self.assertGreaterEqual(len(original), 103)
        self.assertTrue(original.issubset(actual))
        self.assertFalse(any(row["current_adoption_verified"] for row in rows))
        self.assertFalse(any(row["knowledge_processed"] for row in rows))

    def test_author_conflicts_require_explicit_reviewed_rationale(self):
        self.resolution["publisher_authors"] = "Different Person"
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "author_match_rationale"):
            load_resolutions(self.folder, self.rows)
        self.resolution["author_match_rationale"] = "The course uses an earlier pseudonym; the publisher identifies the same author."
        self.write_resolution()
        row = build_matches(self.rows, load_resolutions(self.folder, self.rows))[0]
        self.assertEqual(row["author_match_rationale"], self.resolution["author_match_rationale"])

    def test_csv_formula_escaping_keeps_json_source_text_lossless(self):
        self.rows[0]["materials"][0]["exact_source_title_or_citation"] = "=HYPERLINK(\"https://evil.example\")"
        rows = build_matches(self.rows)
        csv_row = list(csv.DictReader(io.StringIO(render(rows, "csv"))))[0]
        self.assertTrue(csv_row["book_title"].startswith("'="))
        self.assertEqual(json.loads(render(rows, "json"))["matches"][0]["book_title"], rows[0]["book_title"])

    def test_consolidated_join_uses_exact_source_not_shifted_material_index(self):
        self.write_resolution()
        resolutions = load_resolutions(self.folder, self.rows)
        self.rows[0]["materials"].insert(0, {"resource_type": "book", "title": "Earlier book", "citation": "Earlier book"})
        matches = build_matches(self.rows, resolutions)
        self.assertEqual(matches[0]["isbn_status"], "missing")
        self.assertEqual(matches[1]["isbn_status"], "publisher-edition-matched")
        self.assertEqual(matches[1]["material_index"], 1)
        self.assertEqual(matches[1]["resolution_material_index"], 0)

    def test_unstated_edition_cannot_be_confirmed_without_source_isbn(self):
        self.rows[0]["materials"][0]["edition"] = None
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "Edition confirmation"):
            load_resolutions(self.folder, self.rows)
        self.rows[0]["materials"][0]["isbn"] = "0-262-03384-4"
        row = build_matches(self.rows, load_resolutions(self.folder, self.rows))[0]
        self.assertEqual(row["isbn_status"], "publisher-edition-matched")
        self.assertEqual(row["assigned_edition"], "")

    def test_title_variant_requires_and_retains_review_rationale(self):
        self.resolution["publisher_title"] = "Algorithms: A Reference"
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "title_match_rationale"):
            load_resolutions(self.folder, self.rows)
        self.resolution["title_match_rationale"] = "The course omits the publisher subtitle."
        self.write_resolution()
        row = build_matches(self.rows, load_resolutions(self.folder, self.rows))[0]
        self.assertEqual(row["book_title"], "Algorithms")
        self.assertEqual(row["publisher_title"], "Algorithms: A Reference")
        self.assertEqual(row["title_match_rationale"], self.resolution["title_match_rationale"])

    def test_saved_publisher_resolutions_bind_exact_course_citations(self):
        source_rows = load_readings(SAVED_ROOT)
        resolutions = load_resolutions(SAVED_ROOT / "reading-enrichment-2026-10-01", source_rows)
        rows = build_matches(source_rows, resolutions)
        manifest = json.loads((SAVED_ROOT / "reading-enrichment-2026-10-01" / "manifest.json").read_text())
        self.assertEqual(sum(len(source["materials"]) for source in source_rows), manifest["material_records"])
        self.assertEqual(len(rows), sum(is_book_material(material) for source in source_rows for material in source["materials"]))
        for row in rows:
            if row["isbn_status"] in {"publisher-edition-matched", "publisher-edition-unconfirmed"}:
                self.assertTrue(row["bibliographic_source_url"])
                self.assertTrue(row["match_rationale"])
                self.assertTrue(row["publisher_title"])
                self.assertTrue(row["publisher_authors"])
            if row["isbn_status"] == "publisher-edition-unconfirmed" and not row["assigned_isbn"]:
                self.assertFalse(row["matched_isbn"])

    def test_checksum_valid_product_ean_is_not_a_book_isbn(self):
        self.rows[0]["materials"][0]["isbn"] = "4006381333931"
        row = build_matches(self.rows)[0]
        self.assertEqual(row["assigned_isbn_raw"], "4006381333931")
        self.assertEqual(row["assigned_isbn"], "")
        self.assertEqual(row["isbn_status"], "invalid-course-source-isbn")
        self.rows[0]["materials"][0]["isbn"] = None
        self.resolution["isbn"] = "4006381333931"
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "ISBN"):
            load_resolutions(self.folder, self.rows)

    def test_partial_coauthor_mismatch_needs_reviewed_rationale(self):
        self.rows[0]["materials"][0]["authors"] = "Alice Adams; Bob Brown"
        self.resolution["publisher_authors"] = "Alice Adams; Charles Clark"
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "author_match_rationale"):
            load_resolutions(self.folder, self.rows)
        self.resolution["author_match_rationale"] = "The publisher records an explicit coauthor credit change for the same edition."
        self.write_resolution()
        self.assertEqual(len(load_resolutions(self.folder, self.rows)), 1)

    def test_slash_author_list_is_checked_as_all_authors(self):
        self.rows[0]["materials"][0]["authors"] = "Alice Adams/Bob Brown"
        self.resolution["publisher_authors"] = "Alice Adams; Bob Brown"
        self.write_resolution()
        self.assertEqual(len(load_resolutions(self.folder, self.rows)), 1)
        self.resolution["publisher_authors"] = "Charles Clark; Bob Brown"
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "author_match_rationale"):
            load_resolutions(self.folder, self.rows)

    def test_unknown_course_authors_need_review_for_confirmed_publisher_match(self):
        self.rows[0]["materials"][0]["authors"] = None
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "author_match_rationale"):
            load_resolutions(self.folder, self.rows)
        self.resolution["author_match_rationale"] = "The exact course citation identifies the publisher's work despite omitted author metadata."
        self.write_resolution()
        self.assertEqual(len(load_resolutions(self.folder, self.rows)), 1)
        del self.resolution["author_match_rationale"]
        self.rows[0]["materials"][0]["isbn"] = "9780262033848"
        self.write_resolution()
        self.assertEqual(len(load_resolutions(self.folder, self.rows)), 1)
        self.rows[0]["materials"][0]["isbn"] = None
        self.resolution["match_status"] = "edition-unconfirmed"
        self.write_resolution()
        row = build_matches(self.rows, load_resolutions(self.folder, self.rows))[0]
        self.assertEqual(row["isbn_status"], "publisher-edition-unconfirmed")

    def test_embedded_source_isbn_preserves_invalid_and_original_isbn10_tokens(self):
        material = self.rows[0]["materials"][0]
        for token, isbn in (("9780262033849", ""), ("0-262-03384-4", "9780262033848")):
            material["citation"] = "Algorithms. ISBN-10: " + token + "."
            row = build_matches(self.rows)[0]
            with self.subTest(token=token):
                self.assertEqual(row["assigned_isbn_raw"], token)
                self.assertEqual(row["assigned_isbn"], isbn)
                self.assertEqual(row["isbn_status"], "course-source-isbn" if isbn else "invalid-course-source-isbn")
        material["citation"] = "Algorithms. ISBN: 9780262033849."
        self.resolution["course_citation"] = material["citation"]
        self.write_resolution()
        with self.assertRaisesRegex(ValueError, "Invalid course-source ISBN"):
            load_resolutions(self.folder, self.rows)

    def test_different_embedded_isbns_remain_unresolved_not_first_number(self):
        self.rows[0]["materials"][0]["citation"] = "Algorithms. ISBN: 9780262033848. ISBN: 9780262046305."
        row = build_matches(self.rows)[0]
        self.assertIn("9780262033848", row["assigned_isbn_raw"])
        self.assertIn("9780262046305", row["assigned_isbn_raw"])
        self.assertEqual(row["matched_isbn"], "")


if __name__ == "__main__":
    unittest.main()
