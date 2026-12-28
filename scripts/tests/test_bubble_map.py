import copy
import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bubble_map import ROOT, build_preview, export_preview


class BubbleMapTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing"},
                                              {"id": "math", "label": "Mathematics"}]}
        self.book = {"id": "book:1", "title": "Algorithms", "authors": ["Author"],
                     "assigned_isbns": [], "library_candidate_isbns": ["9780262033848"],
                     "evidence": [{"course_source_url": "https://example.edu/readings",
                                   "source_year": "2008", "assigned_isbn_raw": "invalid",
                                   "current_adoption_verified": False, "knowledge_processed": False}]}
        self.course = {"id": "course:1", "code": "CS1", "title": "Computing", "school": "Engineering",
                       "source_records": [{"primary_academic_area": "computing"},
                                          {"primary_academic_area": "computing"},
                                          {"primary_academic_area": "math"}], "books": [self.book]}
        self.payload = {"universities": [{"id": "mit", "name": "Massachusetts Institute of Technology",
                                          "courses": [self.course]}]}

    def test_preserves_book_identity_candidates_and_source_provenance(self):
        before = copy.deepcopy(self.payload)
        manifest, details = build_preview(self.payload, self.taxonomy)
        book = details["mit"]["courses"][0]["books"][0]
        self.assertEqual(book["assigned_isbns"], [])
        self.assertEqual(book["library_candidate_isbns"], ["9780262033848"])
        self.assertEqual(book["evidence"][0]["assigned_isbn_raw"], "invalid")
        self.assertEqual(details["mit"]["courses"][0]["source_years"], ["2008"])
        self.assertEqual(manifest["summary"], {"universities": 1, "courses": 1,
                                             "course_book_links": 1, "processed_books": 0})
        self.assertEqual(before, self.payload)

    def test_multifield_membership_is_unique_and_totals_do_not_double_count(self):
        manifest, details = build_preview(self.payload, self.taxonomy)
        self.assertEqual(details["mit"]["courses"][0]["field_ids"], ["computing", "math"])
        self.assertEqual([f["courses"] for f in manifest["fields"]], [1, 1])
        self.assertEqual(manifest["summary"]["courses"], 1)
        self.assertTrue(any("overlap" in note for note in manifest["scope_notes"]))
        self.assertTrue(details["mit"]["courses"][0]["review_needed"])

    def test_supported_discovery_facets_do_not_force_an_ambiguous_primary(self):
        self.course["source_records"] = [{"primary_academic_area": "other-academic-subject",
            "classification_status": "needs-review", "review_reasons": ["jev-subject-needs-review"], "discovery_academic_areas": [
                {"id": "math", "label": "Mathematics"}, {"id": "computing", "label": "Computing"}]}]
        manifest, details = build_preview(self.payload, self.taxonomy)
        course = details["mit"]["courses"][0]
        self.assertEqual(course["field_ids"], ["computing", "math"])
        self.assertEqual({area["id"] for area in course["discovery_academic_areas"]}, {"computing", "math"})
        self.assertTrue(all(area["human_reviewed"] is False for area in course["discovery_academic_areas"]))
        self.assertFalse(course["review_needed"])
        self.assertEqual(course["classification"]["primary_review_reasons"], ["jev-subject-needs-review"])
        self.assertEqual(course["classification"]["source_review_reasons"], [])
        self.assertNotIn("needs-review", {field["id"] for field in manifest["fields"]})
        self.course["source_records"][0]["review_reasons"].append("source-parse-needs-review")
        self.assertTrue(build_preview(self.payload, self.taxonomy)[1]["mit"]["courses"][0]["review_needed"])
        self.course["source_records"][0]["discovery_academic_areas"] = []
        self.assertEqual(build_preview(self.payload, self.taxonomy)[1]["mit"]["courses"][0]["field_ids"], ["needs-review"])

    def test_facet_anchor_provenance_is_public_metadata_and_credential_checked(self):
        anchor = {"kind": "reading", "field": "title", "quote": "Algorithms", "course_key": "source:a",
                  "source_urls": ["https://example.edu/readings"], "source_year": "2008"}
        self.course["source_records"] = [{"primary_academic_area": "other-academic-subject",
            "discovery_academic_areas": [{"id": "computing", "label": "Computing", "basis": "reading-context-candidate",
                "anchor_candidates": [anchor]}], "facet_classification": {"resolved_model": "jev-facet-test"}}]
        course = build_preview(self.payload, self.taxonomy)[1]["mit"]["courses"][0]
        self.assertEqual(course["discovery_academic_areas"][0]["anchor_candidates"], [anchor])
        self.assertIn("jev-facet-test", course["classification"]["models"])
        anchor["source_urls"] = ["https://example.edu/readings?token=secret"]
        with self.assertRaises(ValueError):
            build_preview(self.payload, self.taxonomy)

    def test_supported_field_release_gate_refuses_legacy_and_unplaced_groups_before_writes(self):
        self.book["evidence"][0]["course_key"] = "source:a"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "site"
            with self.assertRaises(ValueError):
                export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
            self.assertFalse(output.exists())
            self.course["source_records"] = [{"course_key": "source:a", "discovery_academic_areas": [], "primary_academic_area": "computing"}]
            with self.assertRaises(ValueError):
                export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
            self.assertFalse(output.exists())
            self.course["source_records"][0]["discovery_academic_areas"] = [{"id": "computing", "label": "Computing"}]
            manifest = export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
            self.assertEqual(manifest["classification_summary"]["courses_with_supported_fields"], 1)
            self.assertEqual(manifest["classification_summary"]["courses_missing_supported_fields"], 0)
            self.assertEqual(manifest["classification_summary"]["legacy_classification_courses"], 0)

    def test_bibliographic_candidate_isbn_remains_separate_through_universe_export(self):
        from universe import compact_discovery_areas
        anchor = {"kind": "reading", "quote": "Sociology", "course_key": "source:mediation",
                  "assigned_isbn": "", "bibliographic_candidate_isbn": "9781787142237",
                  "bibliographic_source_url": "https://bookstore.emerald.com/how-mediation-works-pb-9781787142237.html"}
        facets = [{"id": "computing", "label": "Computing", "anchor_candidates": [anchor]}]
        self.course["source_records"] = [{"course_key": "source:mediation",
                                          "discovery_academic_areas": compact_discovery_areas(facets)}]
        result = build_preview(self.payload, self.taxonomy)[1]["mit"]["courses"][0]
        projected = result["discovery_academic_areas"][0]["anchor_candidates"][0]
        self.assertEqual(projected["bibliographic_candidate_isbn"], "9781787142237")
        self.assertEqual(projected["assigned_isbn"], "")
        self.assertEqual(result["books"][0]["assigned_isbns"], [])

    def test_other_academic_subject_remains_review_even_if_in_taxonomy(self):
        self.taxonomy["academic_areas"].append({"id": "other-academic-subject", "label": "Other"})
        self.course["source_records"] = [{"primary_academic_area": "other-academic-subject"}]
        _, details = build_preview(self.payload, self.taxonomy)
        self.assertTrue(details["mit"]["courses"][0]["review_needed"])

    def test_release_gate_does_not_borrow_supported_fields_between_book_backed_identities(self):
        self.book["evidence"][0]["course_key"] = "source:unplaced"
        self.course["source_records"] = [
            {"course_key": "source:supported", "discovery_academic_areas": [{"id": "computing", "label": "Computing"}]},
            {"course_key": "source:unplaced", "discovery_academic_areas": []}]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "site"
            with self.assertRaisesRegex(ValueError, "book-backed source identity"):
                export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
            self.assertFalse(output.exists())
            self.course["source_records"].pop()
            with self.assertRaisesRegex(ValueError, "book-backed source identity"):
                export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
            self.assertFalse(output.exists())

    def test_strict_export_requires_bound_evidence_for_every_book(self):
        self.course["source_records"] = [{"course_key": "source:a", "discovery_academic_areas": [{"id": "computing", "label": "Computing"}]}]
        for evidence in ([], [{}], [{"course_key": ""}], [{"course_key": " "}], [{"course_key": 1}],
                         [{"course_key": "source:a"}, {}], [{"course_key": "source:unknown"}]):
            with self.subTest(evidence=evidence), tempfile.TemporaryDirectory() as directory:
                self.book["evidence"] = evidence
                output = Path(directory) / "site"
                with self.assertRaisesRegex(ValueError, "book-backed source identity"):
                    export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
                self.assertFalse(output.exists())
                export_preview(self.payload, self.taxonomy, output)

    def test_strict_export_rejects_blank_facet_label_masked_by_other_identity(self):
        self.book["evidence"][0]["course_key"] = "source:blank"
        for label in ("", " ", None, 1):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                self.course["source_records"] = [
                    {"course_key": "source:blank", "discovery_academic_areas": [{"id": "computing", "label": label}]},
                    {"course_key": "source:other", "discovery_academic_areas": [{"id": "computing", "label": "Computing"}]}]
                output = Path(directory) / "site"
                with self.assertRaisesRegex(ValueError, "book-backed source identity"):
                    export_preview(self.payload, self.taxonomy, output, require_supported_fields=True)
                self.assertFalse(output.exists())

    def test_empty_fields_show_coverage_gaps(self):
        self.taxonomy["academic_areas"].append({"id": "history", "label": "History"})
        manifest, _ = build_preview(self.payload, self.taxonomy)
        for fields in (manifest["fields"], manifest["universities"][0]["fields"]):
            self.assertEqual(next(field for field in fields if field["id"] == "history")["courses"], 0)

    def test_credential_urls_are_rejected_before_public_export(self):
        for url in ("https://user:password@example.edu/readings", "https://example.edu/?access_token=secret",
                    "https://example.edu/?token=secret", "javascript:alert(1)",
                    "https://example.edu/?X-Amz-Signature=secret", "https://example.edu/?X-Goog-Signature=secret",
                    "https://example.edu/?X-Amz-Credential=secret", "https://example.edu/?X-Goog-Credential=secret"):
            with self.subTest(url=url):
                self.book["evidence"][0]["course_source_url"] = url
                with self.assertRaises(ValueError):
                    build_preview(self.payload, self.taxonomy)
        self.book["evidence"][0]["course_source_url"] = "https://syllabus.stanford.edu/downloadSyllabus?courseId=PUBLIC-ID"
        build_preview(self.payload, self.taxonomy)

    def test_unknown_missing_and_other_labels_are_review_not_guessed(self):
        for source_records in ([], [{"primary_academic_area": ""}],
                               [{"primary_academic_area": "other-academic-subject"}],
                               [{"primary_academic_area": "computing / math"}]):
            with self.subTest(source_records=source_records):
                self.course["source_records"] = source_records
                manifest, details = build_preview(self.payload, self.taxonomy)
                course = details["mit"]["courses"][0]
                self.assertEqual(course["field_ids"], ["needs-review"])
                self.assertTrue(course["review_needed"])
                self.assertEqual(next(field for field in manifest["fields"] if field["id"] == "needs-review")["label"],
                                 "Needs classification review")

    def test_processed_knowledge_is_not_silently_reported_as_zero(self):
        self.book["evidence"][0]["knowledge_processed"] = True
        with self.assertRaises(ValueError):
            build_preview(self.payload, self.taxonomy)

    def test_classification_provenance_preserves_model_uncertainty_and_identity_warnings(self):
        self.course["source_records"] = [{"primary_academic_area": "computing",
            "classification_method": "jev-source-metadata-candidate", "classification_status": "needs-review",
            "review_reasons": ["bookstore-identity-unverified", "source-parse-needs-review"],
            "model_classification": {"resolved_model": "jev-test", "answer": {"confidence": .96},
                                     "identity_warning": True, "human_reviewed": False}}]
        _, details = build_preview(self.payload, self.taxonomy)
        course = details["mit"]["courses"][0]
        self.assertTrue(course["review_needed"])
        self.assertEqual(course["classification"], {"methods": ["jev-source-metadata-candidate"], "models": ["jev-test"],
            "confidence_min": .96, "confidence_max": .96, "identity_warning": True,
            "review_reasons": ["bookstore-identity-unverified", "source-parse-needs-review"], "human_reviewed": False,
            "primary_review_reasons": [], "source_review_reasons": ["bookstore-identity-unverified", "source-parse-needs-review"]})

    def test_specialties_are_exported_as_candidates_not_course_knowledge(self):
        tag = {"id": "robotics", "label": "Robotics", "basis": "jev-source-metadata-candidate", "confidence": .99}
        self.course["source_records"][0].update(expertise_tags=[tag], primary_expertise="robotics")
        self.course["source_records"][1].update(expertise_tags=[tag], primary_expertise="robotics")
        _, details = build_preview(self.payload, self.taxonomy)
        course = details["mit"]["courses"][0]
        self.assertEqual(course["expertise_tags"], [tag | {"human_reviewed": False}])
        self.assertEqual(course["primary_expertise_ids"], ["robotics"])

    def test_diagnostic_counts_are_separate_from_usable_counts(self):
        diagnostic = {"universities": [{"id": "mit", "summary": {
            "courses": 10, "courses_with_books": 1}}]}
        manifest, _ = build_preview(self.payload, self.taxonomy, diagnostic=diagnostic)
        university = manifest["universities"][0]
        self.assertEqual(university["courses"], 1)
        self.assertEqual(university["mapped_groups"], 10)
        self.assertEqual(university["unmatched_groups"], 9)
        self.assertIsNone(build_preview(self.payload, self.taxonomy)[0]["universities"][0]["mapped_groups"])

    def test_unmatched_and_unsafe_university_identity_are_rejected(self):
        self.course["books"] = []
        with self.assertRaises(ValueError):
            build_preview(self.payload, self.taxonomy)
        self.course["books"] = [self.book]
        self.payload["universities"][0]["id"] = "../private"
        with self.assertRaises(ValueError):
            build_preview(self.payload, self.taxonomy)

    def test_export_creates_only_public_detail_and_manifest_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "site"
            manifest = export_preview(self.payload, self.taxonomy, output)
            self.assertEqual({p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()},
                             {"manifest.json", "data/mit.json"})
            self.assertEqual(json.loads((output / "manifest.json").read_text()), manifest)
            self.assertNotIn("source_records", json.loads((output / "data/mit.json").read_text())["courses"][0])
            with self.assertRaises(FileExistsError):
                export_preview(self.payload, self.taxonomy, output)

    def test_export_rejects_symlink_output_and_data_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            target = base / "target"
            target.mkdir()
            link = base / "link"
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                export_preview(self.payload, self.taxonomy, link)
            site = base / "site"
            site.mkdir()
            (site / "data").symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                export_preview(self.payload, self.taxonomy, site)

    def test_existing_ui_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            (output / "index.html").write_text("existing UI")
            export_preview(self.payload, self.taxonomy, output)
            self.assertEqual((output / "index.html").read_text(), "existing UI")

    def test_collision_is_preflighted_before_any_output_is_written(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            (output / "data").mkdir()
            (output / "data/mit.json").write_text("existing metadata")
            with self.assertRaises(FileExistsError):
                export_preview(self.payload, self.taxonomy, output)
            self.assertFalse((output / "manifest.json").exists())
            self.assertEqual((output / "data/mit.json").read_text(), "existing metadata")

    def test_repository_output_is_rejected(self):
        for output in (ROOT / "docs/new-preview", ROOT / "docs/../new-preview"):
            with self.subTest(output=output):
                with self.assertRaises(ValueError):
                    export_preview(self.payload, self.taxonomy, output)


if __name__ == "__main__":
    unittest.main()
