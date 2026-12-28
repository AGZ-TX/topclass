import hashlib
import json
import lzma
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.materials_ledger import (book_metrics, is_book_material, is_nonresource_statement,
                                      material_entry, read_source_rows, is_resource_record,
                                      recurrence, status_for_material_text, isbn_from_material,
                                      baseline_material_entries)


class MaterialsLedgerTests(unittest.TestCase):
    def test_baseline_classification_uses_saved_course_fields_without_changing_materials(self):
        data = {"courses": [{"course_id": "C001", "school": "MIT", "course_code": "6.006",
                             "title": "Computer Science", "version": "2008", "source_url": "https://example.edu/course"}],
                "book_coverage": [{"course_id": "C001", "book_research_status": "Named references verified"}],
                "books": [{"book_id": "B001", "course_ids": ["C001"], "title": "Algorithms",
                           "source_url": "https://example.edu/readings", "authors": "Source Author"}]}
        with patch("scripts.materials_ledger.load_catalog", return_value=(data, {}, {"catalog_version": "0.4"})), \
             patch("scripts.materials_ledger.load_overlay", return_value=None):
            entry = baseline_material_entries()[0]
        self.assertEqual(entry["primary_academic_area"], "computing-data-information")
        self.assertEqual(entry["baseline_course_id"], "C001")
        self.assertEqual(entry["course_key"], "topclass-v0.4:C001")
        self.assertEqual(entry["status"], "has-saved-reference-records")
        self.assertEqual(entry["materials"][0]["exact_source_title_or_citation"], "Algorithms")
        self.assertEqual(entry["source_records"][0]["course_version"], "2008")
        self.assertIn("classification_evidence", entry)
        self.assertTrue(entry["source_fingerprint"])

    def test_material_entry_retains_classification_review_reasons(self):
        entry = material_entry({"course_key": "test:1", "classification_status": "needs-review",
                                "review_reasons": ["bookstore-identity-unverified"],
                                "primary_candidates": ["other-academic-subject"],
                                "classification_evidence": {"official_department_labels": []}})
        self.assertEqual(entry["review_reasons"], ["bookstore-identity-unverified"])
        self.assertEqual(entry["classification_status"], "needs-review")
        self.assertEqual(entry["classification_evidence"], {"official_department_labels": []})

    def test_baseline_model_overlay_binds_to_original_course_metadata(self):
        from scripts.jev_course_classification import batch_record
        from scripts.materials_ledger import ROOT
        taxonomy = json.loads((ROOT / "data/expansion/expertise-taxonomy-v1.json").read_text())
        course = {"course_id": "C001", "school": "MIT", "course_code": "6.006", "title": "Algorithms", "version": "2008"}
        data = {"courses": [course], "book_coverage": [{"course_id": "C001", "book_research_status": "Not researched"}], "books": []}
        with patch("scripts.materials_ledger.load_catalog", return_value=(data, {}, {"catalog_version": "0.4"})), \
             patch("scripts.materials_ledger.load_overlay", return_value=None):
            original = baseline_material_entries()[0]
        source = course | {"course_key": "topclass-v0.4:C001", "institution": "MIT", "code": "6.006",
                           "source_records": original["source_records"], "classification_evidence": original["classification_evidence"]}
        probabilities = {area["id"]: 0. for area in taxonomy["academic_areas"]} | {"unknown": 0.}
        probabilities["mathematics-statistics"] = 1.
        record = batch_record(source, taxonomy, {"type": "choice", "choice": "mathematics-statistics", "confidence": 1.,
                                                "probabilities": probabilities}, "jev-test")
        with patch("scripts.materials_ledger.load_catalog", return_value=(data, {}, {"catalog_version": "0.4"})), \
             patch("scripts.materials_ledger.load_overlay", return_value={"topclass-v0.4:C001": record}):
            result = baseline_material_entries()[0]
        self.assertEqual(result["primary_academic_area"], "mathematics-statistics")
        self.assertEqual(result["source_records"], original["source_records"])
        self.assertEqual(result["materials"], original["materials"])

    def test_universe_retains_derived_classification_provenance(self):
        from scripts.universe import build_universe
        entry = {"course_key": "mit:test", "institution": "MIT", "code": "6.006", "title": "Algorithms",
                 "primary_academic_area": "other-academic-subject", "classification_status": "needs-review",
                 "review_reasons": ["conflicting-primary-areas"], "classification_version": "rules-test",
                 "classification_evidence": {"official_department_labels": ["Computer Science"]}, "materials": []}
        source = build_universe([entry])["universities"][0]["courses"][0]["source_records"][0]
        for field in ("review_reasons", "classification_status", "classification_evidence", "classification_version"):
            self.assertEqual(source[field], entry[field])

    def test_explicit_library_book_bibliography_is_not_a_placeholder_or_compound_list(self):
        for title in ("Na nŭn Pongch'ŏn-dong e sanda", "An explicitly named library book " * 20):
            material = {"resource_type": "book", "exact_source_title_or_citation": title.strip(),
                        "association_status": "library-course-reserve-candidate",
                        "library_bibliography": {"title": [title], "creator": ["Source Author"]}}
            with self.subTest(title=title):
                self.assertTrue(is_resource_record(material))
                self.assertTrue(is_book_material(material))
                self.assertFalse(is_resource_record(material | {"association_status": "course-source-reading-candidate"}))
                self.assertFalse(is_resource_record(material | {"library_bibliography": {"title": ["Different Title"]}}))

    def test_library_edition_ambiguity_is_not_resolved_from_a_citation_token(self):
        material = {"isbn": None, "citation": "Example Book ISBN 9780262033848",
                    "association_status": "library-course-reserve-candidate",
                    "library_bibliography": {"isbn": ["9780262033848", "9780262046305"]}}
        self.assertEqual(isbn_from_material(material), "")

    def test_material_rebuild_does_not_load_previous_consolidated_materials(self):
        from scripts.materials_ledger import build_material_index
        with patch("scripts.materials_ledger.load_course_map", return_value=[]) as load_map, \
             patch("scripts.materials_ledger.read_source_rows", return_value={}), \
             patch("scripts.materials_ledger.baseline_material_entries", return_value=[]), \
             patch("scripts.materials_ledger.json.loads", return_value={"version": "test"}), \
             patch.object(Path, "read_text", return_value="{}"):
            payload, manifest = build_material_index(Path("synthetic-expansion"))
        load_map.assert_called_once_with(Path("synthetic-expansion"), include_materials=False)
        self.assertEqual(payload["entries"], [])
        self.assertEqual(manifest["course_identity_entries"], 0)

    def test_discovers_explicit_material_collection_and_keeps_source_status(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "school-materials"
            folder.mkdir()
            payload = {"institution": "Example University", "materials": [{
                "course_key": "example:CS:1", "status": "source-access-limited",
                "materials": [], "gaps": ["Syllabus requires campus login."],
                "materials_sources_checked": ["https://example.edu/policy"],
                "actual_materials_search_status": "source-access-limited",
            }]}
            compressed = lzma.compress(json.dumps(payload).encode())
            (folder / "ledger.json.xz").write_bytes(compressed)
            (folder / "manifest.json").write_text(json.dumps({"institution": "Example University", "files": [{
                "file": "ledger.json.xz", "collection": "materials", "records": 1,
                "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
            }]}))
            ledgers = read_source_rows(root)
        self.assertEqual(ledgers["example:CS:1"][0]["status"], "source-access-limited")
        entry = material_entry({"course_key": "example:CS:1", "institution": "Example University",
                                "code": "CS 1", "title": "Computing"}, ledgers["example:CS:1"])
        self.assertEqual(entry["status"], "source-access-limited")
        self.assertIn("Syllabus requires campus login.", entry["gaps"])
        self.assertEqual(entry["source_evidence_rows"][0]["source_record"]["materials_sources_checked"],
                         ["https://example.edu/policy"])
        self.assertEqual(entry["sources"][0]["source_url"], "https://example.edu/policy")
        self.assertIn("institutional materials policy", entry["sources"][0]["scope"])

    def test_discovers_raw_public_material_rows_but_skips_nonledger_source_capture_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "school-course-materials"
            folder.mkdir()
            compressed_payload = {"institution": "Example University", "materials": [{
                "course_key": "example:CS:1", "status": "source-access-limited",
                "materials": [], "gaps": ["Winter/Spring selector unavailable."],
            }]}
            compressed = lzma.compress(json.dumps(compressed_payload).encode())
            (folder / "additional-course-materials.json.xz").write_bytes(compressed)
            public_payload = {"institution": "Example University", "materials": [{
                "course_key": "example:CS:2", "status": "found", "materials": [{
                    "resource_type": "book", "exact_source_title_or_citation": "Named Course Book",
                    "source_url": "https://example.edu/cs2/syllabus",
                }],
            }]}
            public_bytes = json.dumps(public_payload).encode()
            (folder / "public-course-materials.json").write_bytes(public_bytes)
            capture_bytes = json.dumps({"term_options": [{"name": "Fall"}]}).encode()
            (folder / "bookstore-term-options.json").write_bytes(capture_bytes)
            (folder / "manifest.json").write_text(json.dumps({"files": [
                {"file": "additional-course-materials.json.xz", "records": 1,
                 "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
                 "collection": "supplemental coverage"},
                {"file": "public-course-materials.json", "records": 1,
                 "sha256": hashlib.sha256(public_bytes).hexdigest(),
                 "collection": "public course-site material citations"},
                {"file": "bookstore-term-options.json", "records": 1,
                 "sha256": hashlib.sha256(capture_bytes).hexdigest(),
                 "collection": "saved official bookstore selector evidence"},
            ]}))
            ledgers = read_source_rows(root)
        self.assertEqual(set(ledgers), {"example:CS:1", "example:CS:2"})
        self.assertEqual(ledgers["example:CS:2"][0]["materials"][0]["exact_source_title_or_citation"],
                         "Named Course Book")

    def test_saved_material_snapshot_reconciles_book_metrics_to_evidence_rows(self):
        root = Path(__file__).resolve().parents[2]
        directory = root / "data/expansion/course-materials-2026-27"
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        file_record = manifest["files"][0]
        compressed = (directory / file_record["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), file_record["compressed_sha256"])
        payload = json.loads(lzma.decompress(compressed))
        metrics = book_metrics(payload["entries"])
        for key, value in metrics.items():
            self.assertEqual(manifest[key], value, key)
        scopes = {
            "2026-27_expansion": book_metrics(
                [entry for entry in payload["entries"] if not entry.get("baseline_course_id")]),
            "v0.4_baseline": book_metrics(
                [entry for entry in payload["entries"] if entry.get("baseline_course_id")]),
        }
        self.assertEqual(manifest["book_metrics_by_scope"], scopes)

    def test_recurs_validated_edition_only_across_distinct_courses(self):
        material = {"exact_source_title_or_citation": "Introduction to Algorithms",
                    "authors": "Cormen et al.", "edition": "3rd", "isbn": "9780262033848",
                    "isbn_validation": "Valid ISBN-13 checksum", "assignment_role": "Required"}
        entries = [
            {"course_key": "c1", "institution": "MIT", "code": "6.006", "title": "Algorithms",
             "materials": [material]},
            {"course_key": "c2", "institution": "Harvard", "code": "CS 124",
             "title": "Data Structures", "materials": [material]},
            {"course_key": "c1", "institution": "MIT", "code": "6.006", "title": "Algorithms",
             "materials": [material]},
        ]
        groups = recurrence(entries)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["identity_basis"], "checksum-valid ISBN")
        self.assertEqual(groups[0]["distinct_course_count"], 2)
        self.assertEqual(groups[0]["source_record_count"], 3)

    def test_book_metrics_deduplicate_course_links_but_preserve_source_rows(self):
        book = {"resource_type": "Book", "is_book_format": True,
                "exact_source_title_or_citation": "Introduction to Algorithms",
                "authors": "Cormen et al.", "edition": "3rd", "isbn": "9780262033848",
                "isbn_validation": "Valid ISBN-13 checksum", "assignment_role": "Required"}
        chapter = {"resource_type": "BookChapter", "is_book_format": False,
                   "exact_source_title_or_citation": "Introduction to Algorithms",
                   "article_title_or_assigned_portion": "Divide-and-Conquer", "recurrence_eligible": True}
        video = {"resource_type": "Video", "item_type": "MON", "is_book_format": False,
                 "exact_source_title_or_citation": "Example Film", "recurrence_eligible": True}
        self.assertTrue(is_book_material(book))
        self.assertFalse(is_book_material(chapter))
        self.assertFalse(is_book_material(video))
        entries = [
            {"course_key": "c1", "institution": "MIT", "code": "MIT 6.006", "title": "Algorithms",
             "materials": [book, dict(book), chapter, video]},
            {"course_key": "c2", "institution": "Harvard", "code": "CS 124", "title": "Algorithms",
             "materials": [book]},
        ]
        metrics = book_metrics(entries)
        self.assertEqual(metrics["named_book_material_record_count"], 3)
        self.assertEqual(metrics["deduplicated_course_book_link_count"], 2)
        self.assertEqual(metrics["distinct_book_identity_candidate_count"], 1)
        self.assertEqual(metrics["courses_with_named_book_evidence"], 2)
        self.assertEqual(metrics["repeated_book_candidate_groups_across_distinct_courses"], 1)

    def test_book_metrics_separate_same_course_versions_from_cross_course_recurrence(self):
        book = {"resource_type": "Book", "exact_source_title": "Shared Text",
                "authors": "A. Author", "edition": "2nd"}
        entries = [
            {"course_key": "mit:6.006:2025", "institution": "MIT", "code": "6.006",
             "title": "Algorithms (2025)", "materials": [book]},
            {"course_key": "mit:6.006:2026", "institution": "MIT", "code": "MIT 6.006",
             "title": "Introduction to Algorithms", "materials": [book]},
        ]
        metrics = book_metrics(entries)
        self.assertEqual(metrics["deduplicated_course_book_link_count"], 1)
        self.assertEqual(metrics["distinct_book_identity_candidate_count"], 1)
        self.assertEqual(metrics["courses_with_named_book_evidence"], 1)
        self.assertEqual(metrics["repeated_book_candidate_groups_across_distinct_courses"], 0)
        self.assertEqual(metrics["repeated_book_candidate_groups_within_same_course_identity"], 1)

    def test_groups_the_same_cited_resource_across_course_local_material_ids(self):
        entries = [{
            "course_key": key, "institution": "Example", "code": key, "title": key,
            "materials": [{"material_identity_key": f"course-local-{key}",
                           "exact_source_title": "Shared Research Methods",
                           "authors": "A. Author", "edition": "2nd edition"}],
        } for key in ("c1", "c2")]
        entries[1]["materials"][0]["exact_source_title"] = "<i>Shared Research Methods</i>"
        groups = recurrence(entries)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["identity_basis"], "normalized title, author, and edition")

    def test_does_not_label_a_saved_version_of_the_same_course_as_cross_course_recurrence(self):
        material = {"exact_source_title": "Shared Course Text", "authors": "A. Author", "edition": "2nd"}
        entries = [
            {"course_key": "topclass-v0.4:C001", "institution": "MIT", "code": "MIT 6.006",
             "title": "Algorithms", "materials": [material]},
            {"course_key": "mit:6.006:current", "institution": "Massachusetts Institute of Technology",
             "code": "6.006", "title": "Introduction to Algorithms", "materials": [material]},
        ]
        groups = recurrence(entries)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["distinct_course_identity_count"], 1)
        self.assertEqual(groups[0]["recurrence_scope"], "same course identity across saved catalog records")

    def test_accepts_agent_material_type_and_title_schema(self):
        item = {"material_type": "assigned_reading_reference",
                "exact_source_title_or_citation": "The Fifth Season",
                "recurrence_eligible": True}
        self.assertTrue(is_resource_record(item))

    def test_uses_author_editor_and_assignment_edition_field_aliases(self):
        entries = [{
            "course_key": key, "institution": "Example", "code": key, "title": key,
            "materials": [{"exact_source_title": "Research Methods",
                           "author_or_editor": "A. Author",
                           "assigned_edition_or_version": "2nd edition"}],
        } for key in ("c1", "c2")]
        groups = recurrence(entries)
        self.assertEqual(groups[0]["authors"], "A. Author")
        self.assertEqual(groups[0]["edition"], "2nd edition")
        self.assertEqual(groups[0]["identity_basis"], "normalized title, author, and edition")

    def test_preserves_required_optional_role_wording_aliases_in_recurrence(self):
        entries = [{
            "course_key": key, "institution": "Example", "code": key, "title": key,
            "materials": [{"exact_source_title": "Shared Text",
                           "assigned_vs_suggested_wording": role}],
        } for key, role in (("c1", "Required"), ("c2", "Optional"))]
        groups = recurrence(entries)
        self.assertEqual(groups[0]["assignment_roles"], {"Optional": 1, "Required": 1})

    def test_ingests_separate_catalog_statement_records_without_counting_them_as_books(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "catalog-materials"
            folder.mkdir()
            payload = {"courses": [{
                "course_key": "example:CS:2", "status": "found", "materials": [],
                "catalog_statements": [{"type": "no_required_textbook",
                                         "evidence_excerpt": "The description says no textbook is required.",
                                         "recurrence_eligible": False}],
            }]}
            compressed = lzma.compress(json.dumps(payload).encode())
            (folder / "ledger.json.xz").write_bytes(compressed)
            (folder / "manifest.json").write_text(json.dumps({"files": [{
                "file": "ledger.json.xz", "collection": "materials", "records": 1,
                "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
            }]}))
            ledgers = read_source_rows(root)
        entry = material_entry({"course_key": "example:CS:2", "institution": "Example",
                                "code": "CS 2", "title": "Systems"}, ledgers["example:CS:2"])
        self.assertEqual(entry["status"], "explicit-no-textbook-stated")
        self.assertEqual(entry["materials"][0]["type"], "no_required_textbook")
        self.assertEqual(recurrence([entry]), [])

    def test_extracts_only_checksum_valid_isbn_from_a_citation(self):
        entries = [{
            "course_key": key, "institution": "Example", "code": key, "title": key,
            "materials": [{"exact_source_title_or_citation":
                           "The C Programming Language, Kernighan and Ritchie, ISBN 978-0131103627"}],
        } for key in ("c1", "c2")]
        groups = recurrence(entries)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["isbn"], "9780131103627")
        self.assertIn("candidate", groups[0]["certainty"])

    def test_revalidates_agent_canonical_isbn_identity_keys(self):
        entries = [{
            "course_key": key, "institution": "Example", "code": key, "title": key,
            "materials": [{"resource_title": title, "recurrence_key": "isbn:9780156034029",
                           "isbn": "9780156034029", "recurrence_eligible": True}],
        } for key, title in (("c1", "The Reluctant Fundamentalist"), ("c2", "Different citation spelling"))]
        groups = recurrence(entries)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["isbn"], "9780156034029")

    def test_does_not_count_empty_or_negative_material_status_as_a_resource(self):
        entries = [{
            "course_key": key, "institution": "Example University", "code": key, "title": key,
            "materials": [{"exact_source_title_or_citation": "No textbook required"}],
        } for key in ("c1", "c2")]
        self.assertEqual(recurrence(entries), [])
        self.assertTrue(is_nonresource_statement("<p>No required books to purchase.</p>"))
        self.assertTrue(is_nonresource_statement("No text books are required."))
        self.assertTrue(is_nonresource_statement("Textbook not required"))
        self.assertTrue(is_nonresource_statement("Textbook details will be provided on the first day of classes."))
        self.assertTrue(is_nonresource_statement("on canvas"))
        self.assertFalse(is_nonresource_statement("No Good Men Among the Living"))
        self.assertEqual(status_for_material_text("Textbook not required"), "explicit-no-textbook-stated")
        self.assertEqual(status_for_material_text("Textbook details will be provided on the first day of classes."),
                         "ambiguous")
        self.assertEqual(status_for_material_text("All readings are on Canvas"), "source-access-limited")

    def test_does_not_report_material_placeholders_or_unparsed_lists_as_recurring_books(self):
        titles = [
            "Textbook details will be provided on the first day of classes.",
            "Textbook not required",
            "Required readings: " + ("An unparsed syllabus list; " * 40) + "ISBN 9780131103627",
            "1. Book One, ISBN 9780131103627. 2. Book Two, ISBN 9780262033848.",
        ]
        entries = [{"course_key": key, "institution": "Example", "code": key, "title": key,
                    "materials": [{"exact_source_title_or_citation": title}]}
                   for key in ("c1", "c2") for title in titles]
        self.assertEqual(recurrence(entries), [])

    def test_keeps_catalog_material_statements_out_of_resource_deduplication(self):
        entries = [{
            "course_key": key, "institution": "Example", "code": key, "title": key,
            "materials": [{
                "type": "assigned reading statement",
                "source_title_or_citation": "Catalog description states that assigned readings include:",
            }],
        } for key in ("c1", "c2")]
        self.assertEqual(recurrence(entries), [])
        no_textbook = material_entry(
            {"course_key": "c1", "institution": "Example", "code": "CS 1", "title": "X"},
            [{"ledger_id": "catalog", "status": "found", "materials": [{
                "type": "textbook requirement statement",
                "source_title_or_citation": "Catalog description explicitly states that no textbook is required.",
            }], "sources": [], "gaps": []}],
        )
        self.assertEqual(no_textbook["status"], "explicit-no-textbook-stated")

    def test_keeps_negative_or_unresolved_material_field_text_out_of_found_resources(self):
        course = {"course_key": "c1", "institution": "Example", "code": "CS 1", "title": "X"}
        no_book = material_entry(course, [{"ledger_id": "sample", "status": "found",
                                          "materials": [{"source_title_or_citation": "No textbooks are required for this course"}],
                                          "sources": [], "gaps": []}])
        tba = material_entry(course, [{"ledger_id": "sample", "status": "found",
                                      "materials": [{"source_title_or_citation": "TBA by Instructor"}],
                                      "sources": [], "gaps": []}])
        self.assertEqual(no_book["status"], "explicit-no-textbook-stated")
        self.assertEqual(tba["status"], "ambiguous")
        self.assertEqual(len(no_book["materials"]), 1)

    def test_prefers_course_site_search_status_over_catalog_description_only_status(self):
        course = {"course_key": "c1", "institution": "Example", "code": "CS 1", "title": "X"}
        entry = material_entry(course, [{
            "ledger_id": "catalog", "status": "searched-no-book-evidence",
            "additional_statuses": ["searched-no-public-material"],
            "materials": [], "sources": [], "gaps": [],
        }])
        self.assertEqual(entry["status"], "searched-no-public-material")
        self.assertIn("searched-no-book-evidence", entry["evidence_statuses"])

    def test_unparsed_section_material_field_stays_found_evidence_but_not_a_resource_identity(self):
        text = "Required Texts: " + ("A Named Work by an Author; " * 15)
        course = {"course_key": "c1", "institution": "Example", "code": "CS 1", "title": "X"}
        entry = material_entry(course, [{
            "ledger_id": "section-materials", "status": "found",
            "materials": [{"type": "Required Materials field entry",
                           "source_field": "Required Materials",
                           "source_title_or_citation": text,
                           "evidence_excerpt": text}],
            "sources": [], "gaps": [],
        }])
        self.assertEqual(entry["status"], "found")
        self.assertEqual(recurrence([entry]), [])


if __name__ == "__main__":
    unittest.main()
