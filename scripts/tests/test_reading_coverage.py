import csv
import hashlib
import io
import json
import lzma
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reading_coverage import build_report, load_report, main, render


class ReadingCoverageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.book = {"resource_type": "book", "title": "Algorithms", "assignment_role": "required"}
        self.entries = [
            {"course_key": "mit:1", "institution": "MIT", "status": "found", "materials": [self.book],
             "evidence_statuses": ["source-access-limited", "found"]},
            {"course_key": "mit:2", "institution": "Massachusetts Institute of Technology", "status": "searched-no-book-evidence", "materials": []},
            {"course_key": "topclass-v0.4:C001", "baseline_course_id": "C001", "institution": "MIT", "status": "has-saved-reference-records", "materials": [dict(self.book, assignment_role="optional")]},
            {"course_key": "yale:1", "institution": "Yale", "status": "source-access-limited", "materials": []},
        ]
        self.supplement = [{"course_key": "mit:1", "institution": "MIT", "reading_source_inspected": True,
                            "reading_source_scope": "official-named-reading-evidence", "reading_list_complete": False,
                            "evidence_id": "mit-1", "materials": [self.book]}]

    def tearDown(self):
        self.temp.cleanup()

    def write_snapshot(self, folder_name, collection, rows):
        folder = self.root / folder_name
        folder.mkdir()
        raw = lzma.compress(json.dumps({collection: rows}).encode())
        (folder / "snapshot.json.xz").write_bytes(raw)
        (folder / "manifest.json").write_text(json.dumps({"files": [{"file": "snapshot.json.xz", "collection": collection,
            "records": len(rows), "compressed_sha256": hashlib.sha256(raw).hexdigest()}]}))

    def write_both(self):
        self.write_snapshot("course-materials-2026-27", "entries", self.entries)
        self.write_snapshot("reading-enrichment-2026-10-01", "materials", self.supplement)

    def test_denominators_separate_book_evidence_and_curated_source_inspection(self):
        report = build_report(self.entries, self.supplement)
        self.assertEqual(len(report["universities"]), 12)
        mit = next(row for row in report["universities"] if row["university_id"] == "mit")
        self.assertEqual(mit["course_keys_in_map"], 3)
        self.assertEqual(mit["expansion_course_keys"], 2)
        self.assertEqual(mit["baseline_course_keys"], 1)
        self.assertEqual(mit["courses_with_named_book_evidence"], 2)
        self.assertEqual(mit["book_evidence_mentions"], 2)
        self.assertEqual(mit["courses_with_inspected_reading_sources"], 1)
        self.assertEqual(mit["courses_without_curated_reading_source"], 2)
        self.assertEqual(mit["reading_list_completeness"], "not-established")
        self.assertEqual(mit["named_book_assignment_role_counts"], {"required": 1, "recommended": 0, "optional": 1, "unstated": 0})
        self.assertEqual(mit["saved_source_status_course_counts"]["source-access-limited"], 1)
        self.assertEqual(mit["status_counts"]["found"], 1)
        self.assertEqual(report["summary"]["course_keys_in_map"], 4)

    def test_missing_inspection_flags_do_not_infer_a_reading_list_inspection(self):
        self.supplement[0].pop("reading_source_inspected")
        report = build_report(self.entries, self.supplement, university="MIT")
        self.assertEqual(report["universities"][0]["courses_with_inspected_reading_sources"], 0)
        self.assertEqual(report["universities"][0]["courses_with_named_book_evidence"], 2)

    def test_indexed_only_books_do_not_count_as_live_source_inspection(self):
        self.supplement[0].update(reading_source_inspected=False,
                                  reading_source_scope='official-indexed-reading-evidence')
        mit = build_report(self.entries, self.supplement, university='MIT')['universities'][0]
        self.assertEqual(mit['courses_with_inspected_reading_sources'], 0)
        self.assertEqual(mit['curated_reading_source_records'], 0)
        self.assertEqual(mit['courses_with_named_book_evidence'], 2)

    def test_rejects_duplicate_unknown_status_outside_scope_and_unmapped_inspection(self):
        for entries in (self.entries + [self.entries[0]],
                        [dict(self.entries[0], status="fully-researched")],
                        [dict(self.entries[0], institution="Other University")]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                build_report(entries, self.supplement)
        with self.assertRaises(ValueError):
            build_report(self.entries, [dict(self.supplement[0], course_key="unknown")])
        with self.assertRaises(ValueError):
            build_report(self.entries, self.supplement, university="Unknown")

    def test_inspection_requires_exact_flag_scope_institution_and_no_complete_claim(self):
        for fields in ({"reading_source_inspected": "true"}, {"reading_source_scope": "catalog-description"},
                       {"institution": "Yale"}, {"reading_list_complete": True}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                build_report(self.entries, [dict(self.supplement[0], **fields)])

    def test_manifest_validation_json_csv_and_noclobber_output(self):
        self.write_both()
        report = load_report(self.root, university="MIT")
        self.assertEqual(len(report["universities"]), 1)
        self.assertEqual(json.loads(render(report, "json")), report)
        rows = list(csv.DictReader(io.StringIO(render(report, "csv"))))
        self.assertEqual(rows[0]["course_keys_in_map"], "3")
        self.assertEqual(rows[0]["courses_with_inspected_reading_sources"], "1")
        captured = io.StringIO()
        with redirect_stdout(captured):
            self.assertEqual(main(["--root", str(self.root), "--format", "json"]), 0)
        self.assertEqual(json.loads(captured.getvalue())["summary"]["course_keys_in_map"], 4)
        output = self.root / "coverage.csv"
        self.assertEqual(main(["--root", str(self.root), "--out", str(output)]), 0)
        before = output.read_bytes()
        with self.assertRaises(FileExistsError):
            main(["--root", str(self.root), "--out", str(output)])
        self.assertEqual(output.read_bytes(), before)
        (self.root / "course-materials-2026-27" / "snapshot.json.xz").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            load_report(self.root)

    def test_role_normalization_and_nonbook_resources(self):
        self.entries[0]["materials"] = [dict(self.book, assignment_role=role) for role in ("recommended", "not-stated", "assigned", "suggested", "uncertain")]
        self.entries[0]["materials"].append({"resource_type": "paper", "title": "Research"})
        row = build_report(self.entries, self.supplement, university="MIT")["universities"][0]
        self.assertEqual(row["book_evidence_mentions"], 6)
        self.assertEqual(row["named_book_assignment_role_counts"], {"required": 1, "recommended": 2, "optional": 1, "unstated": 2})

    def test_code_prefix_report_has_independent_denominators_and_keeps_unknowns(self):
        entries = [dict(self.entries[0], code="18.01"), dict(self.entries[1], code="18.02"),
                   dict(self.entries[2], code="MIT 8.01"), dict(self.entries[3], code="MATH 1200")]
        report = build_report(entries, self.supplement, by_code_prefix=True)
        groups = {(row["university_id"], row["course_code_prefix"]): row for row in report["course_code_prefixes"]}
        self.assertEqual(groups[("mit", "18")]["course_keys_in_map"], 2)
        self.assertEqual(groups[("mit", "18")]["courses_with_named_book_evidence"], 1)
        self.assertEqual(groups[("mit", "18")]["courses_with_inspected_reading_sources"], 1)
        self.assertEqual(groups[("mit", "8")]["baseline_course_keys"], 1)
        self.assertEqual(groups[("yale", "MATH")]["course_keys_in_map"], 1)
        self.assertEqual(sum(row["course_keys_in_map"] for row in groups.values()), 4)
        unknown = build_report(self.entries, self.supplement, by_code_prefix=True)
        self.assertTrue(all(row["course_code_prefix"] == "unknown" for row in unknown["course_code_prefixes"]))
        self.assertIn("not verified departments", report["scope"]["code_prefixes"])

    def test_prefix_csv_and_university_filter(self):
        entries = [dict(self.entries[0], code="21L.001"), dict(self.entries[1], code="8.02"),
                   dict(self.entries[2], code="N/A"), dict(self.entries[3], code="MATH 1200")]
        report = build_report(entries, self.supplement, university="MIT", by_code_prefix=True)
        self.assertEqual({row["course_code_prefix"] for row in report["course_code_prefixes"]}, {"21L", "8", "unknown"})
        rows = list(csv.DictReader(io.StringIO(render(report, "csv"))))
        self.assertEqual(len(rows), 3)
        self.assertEqual({row["university_id"] for row in rows}, {"mit"})
        self.assertIn("course_code_prefix", rows[0])

    def test_cmu_prefixes_and_no_arbitrary_numeric_guess(self):
        entries = [dict(self.entries[0], institution="Carnegie Mellon", code="CMU 15-213"),
                   dict(self.entries[1], institution="Carnegie Mellon", code="15-112")]
        report = build_report(entries, [], by_code_prefix=True)
        self.assertEqual(len(report["course_code_prefixes"]), 1)
        self.assertEqual(report["course_code_prefixes"][0]["course_code_prefix"], "15")
        report = build_report([dict(self.entries[0], code="12345")], [], by_code_prefix=True)
        self.assertEqual(report["course_code_prefixes"][0]["course_code_prefix"], "unknown")


if __name__ == "__main__":
    unittest.main()
