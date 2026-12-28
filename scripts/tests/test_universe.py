import copy
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from book_matches import build_matches
from universe import build_universe, display_title, main, render


def source(key="a", code="6.001", title="Computing", school="", materials=None):
    return {"course_key": key, "institution": "MIT", "code": code, "title": title,
            "school": school, "status": "found" if materials else "not-researched",
            "source_records": [{"year": "2008", "source_url": "https://ocw.mit.edu/a"}],
            "materials": materials or []}


def book(title="Algorithms", authors="Example Author", edition="3rd", isbn="9780262033848"):
    return {"resource_type": "book", "title": title, "authors": authors, "edition": edition,
            "isbn": isbn, "citation": title + ". " + authors, "source_url": "https://ocw.mit.edu/a"}


class UniverseTests(unittest.TestCase):
    def test_repeated_sources_become_one_course_and_one_book(self):
        rows = [source(materials=[book()]), source("b", materials=[book()]), source("empty", "2.001", "Mechanics")]
        before = copy.deepcopy(rows)
        result = build_universe(rows)
        self.assertEqual(result["summary"], {"universities": 1, "courses": 2, "courses_with_books": 1, "course_book_links": 1})
        courses = result["universities"][0]["courses"]
        populated = next(course for course in courses if course["books"])
        self.assertEqual(len(populated["source_records"]), 2)
        self.assertEqual(populated["books"][0]["evidence"], build_matches(rows[:2]))
        self.assertEqual(rows, before)

    def test_same_book_in_two_courses_keeps_both_links(self):
        result = build_universe([source(materials=[book()]), source("b", "6.002", materials=[book()])])
        self.assertEqual(result["summary"]["course_book_links"], 2)

    def test_conflicting_course_titles_and_schools_are_not_collapsed(self):
        rows = [source(), source("b", title="History"), source("c", school="Engineering"), source("d", school="Medicine")]
        self.assertEqual(build_universe(rows)["summary"]["courses"], 4)

    def test_nested_explicit_colleges_keep_reused_course_codes_separate(self):
        rows = [source("a"), source("b")]
        for row, college in zip(rows, ("FAS", "GSD")):
            row["institution"] = "Harvard"
            row["source_evidence_rows"] = [{"source_record": {"college": college}}]
        self.assertEqual(build_universe(rows)["summary"]["courses"], 2)
        self.assertEqual({item["school"] for item in build_universe(rows)["universities"][0]["courses"]}, {"FAS", "GSD"})

    def test_unknown_codes_and_titles_keep_source_identity(self):
        for field, value in (("code", "Unknown"), ("code", ""), ("title", "")):
            rows = [source("a"), source("b")]
            for row in rows:
                row[field] = value
            with self.subTest(field=field, value=value):
                self.assertEqual(build_universe(rows)["summary"]["courses"], 2)

    def test_safe_prefixes_and_whitespace_normalize_but_slash_aliases_do_not(self):
        self.assertEqual(build_universe([source(code="MIT 6.001"), source("b", "6.001")])["summary"]["courses"], 1)
        self.assertEqual(build_universe([source(code="6.001 / 6.002"), source("b", "6.001")])["summary"]["courses"], 2)
        rows = [source(code="CMU 15-112"), source("b", "15-112")]
        for row in rows:
            row["institution"] = "CMU"
        self.assertEqual(build_universe(rows)["summary"]["courses"], 1)

    def test_book_metadata_conflicts_do_not_merge(self):
        materials = [book(), book(edition="4th"), book(authors="Other Author"),
                     book(isbn="9780262046305"), book(title="Other Book"), book(isbn=None)]
        self.assertEqual(build_universe([source(materials=materials)])["summary"]["course_book_links"], 6)

    def test_missing_isbn_same_known_metadata_deduplicates(self):
        result = build_universe([source(materials=[book(isbn=None), book(isbn=None)])])
        self.assertEqual(result["summary"]["course_book_links"], 1)

    def test_placeholder_and_known_edition_labels_normalize_without_changing_evidence(self):
        for first, second in (("", "NA"), ("", "N/A"), ("", "not stated"), ("", "unknown"), ("3rd", "Third Edition")):
            rows = [source(materials=[book(edition=first), book(edition=second)])]
            with self.subTest(first=first, second=second):
                value = build_universe(rows)
                self.assertEqual(value["summary"]["course_book_links"], 1)
                self.assertEqual(value["universities"][0]["courses"][0]["books"][0]["evidence"], build_matches(rows))

    def test_unclear_edition_strings_stay_distinct(self):
        self.assertEqual(build_universe([source(materials=[book(edition="88"), book(edition="2ND15")])])["summary"]["course_book_links"], 2)

    def test_with_books_filters_courses_and_universities_consistently(self):
        rows = [source(materials=[book()]), source("b", "2.001"), source("c") | {"institution": "Yale"}]
        result = build_universe(rows, with_books=True)
        self.assertEqual(result["summary"], {"universities": 1, "courses": 1, "courses_with_books": 1, "course_book_links": 1})

    def test_unknown_metadata_and_invalid_isbn_conflicts_stay_separate(self):
        a = book(authors="", edition="", isbn=None)
        b = a | {"citation": "Algorithms, unknown second bibliography"}
        c = book(isbn="9780262033849")
        d = book(isbn="9780262033840")
        self.assertEqual(build_universe([source(materials=[a, b, c, d])])["summary"]["course_book_links"], 4)

    def test_literal_structured_title_suffix_is_only_removed_with_assigned_metadata_proof(self):
        for title in ("The Merchant of Venice", "Theory / Practice"):
            raw = title + " / Shakespeare / ISBN 9780743477567"
            material = book(title=raw, authors="Shakespeare", edition="", isbn="9780743477567")
            material["exact_source_title_or_citation"] = raw
            original = source(materials=[material])
            result = build_universe([original])["universities"][0]["courses"][0]["books"][0]
            self.assertEqual(result["title"], title)
            self.assertEqual(result["titles"], [title])
            self.assertEqual(result["evidence"], build_matches([original]))
            self.assertEqual(result["title_derivations"], [{"source_title": raw, "display_title": title,
                              "method": "structured-course-citation"}])

    def test_structured_title_suffix_mismatch_or_library_holding_is_not_stripped(self):
        raw = "The Merchant of Venice / Shakespeare / ISBN 9780743477567"
        for change in ({"authors": "Other Author"}, {"isbn": "9780262033848"},
                       {"association_status": "library-course-reserve-candidate"}):
            material = book(title=raw, authors="Shakespeare", edition="", isbn="9780743477567") | change
            material["exact_source_title_or_citation"] = raw
            with self.subTest(change=change):
                result = build_universe([source(materials=[material])])["universities"][0]["courses"][0]["books"][0]
                self.assertEqual(result["title"], raw)
                self.assertEqual(result["title_derivations"], [])
        row = build_matches([source(materials=[book(title=raw, authors="Shakespeare", isbn="9780743477567")])])[0]
        row.update(book_title=raw, assigned_isbn="", candidate_isbn="9780743477567")
        self.assertEqual(display_title(row), raw)

    def test_same_valid_isbn_title_author_unknown_edition_groups_citation_variants(self):
        first = book(edition="") | {"exact_source_title_or_citation": "Algorithms"}
        second = first | {"citation": "Different citation wording for the same ISBN"}
        result = build_universe([source(materials=[first, second])])
        self.assertEqual(result["summary"]["course_book_links"], 1)

    def test_missing_isbn_known_author_and_edition_groups_citation_variants(self):
        first = book(isbn=None) | {"exact_source_title_or_citation": "Algorithms"}
        second = first | {"citation": "Different wording for the same titled third-edition book"}
        self.assertEqual(build_universe([source(materials=[first, second])])["summary"]["course_book_links"], 1)

    def test_missing_isbn_and_edition_keeps_distinct_citations_separate(self):
        first = book(isbn=None, edition="") | {"exact_source_title_or_citation": "Algorithms"}
        second = first | {"citation": "Different wording without edition proof"}
        self.assertEqual(build_universe([source(materials=[first, second])])["summary"]["course_book_links"], 2)

    def test_plain_and_supported_structured_title_group_without_evidence_changes(self):
        first = book(title="The Merchant of Venice", authors="Shakespeare", edition="", isbn="9780743477567")
        first["exact_source_title_or_citation"] = "The Merchant of Venice"
        second = first | {"exact_source_title_or_citation": "The Merchant of Venice / Shakespeare / ISBN-13 9780743477567"}
        result = build_universe([source(materials=[first, second])])
        self.assertEqual(result["summary"]["course_book_links"], 1)

    def test_library_candidate_does_not_promote_assigned_metadata(self):
        material = book() | {"association_status": "library-course-reserve-candidate",
                             "metadata_origin": {"isbn": "library-bibliography"}}
        value = build_universe([source(materials=[material])])["universities"][0]["courses"][0]["books"][0]
        self.assertEqual(value["assigned_isbns"], [])
        self.assertEqual(value["assigned_editions"], [])
        self.assertEqual(value["library_candidate_isbns"], ["9780262033848"])
        self.assertEqual(value["library_editions"], ["3rd"])
        self.assertEqual(value["isbn_origins"], ["library-bibliography"])
        self.assertFalse(value["evidence"][0]["current_adoption_verified"])

    def test_equivalent_isbn10_and13_group_with_identical_book_metadata(self):
        result = build_universe([source(materials=[book(isbn="0-262-03384-4"), book()])])
        self.assertEqual(result["summary"]["course_book_links"], 1)

    def test_library_and_assigned_matches_keep_their_origins_when_grouped(self):
        library = book() | {"association_status": "library-course-reserve-candidate"}
        rows = [source(materials=[book(), library])]
        item = build_universe(rows)["universities"][0]["courses"][0]["books"][0]
        self.assertEqual(item["assigned_isbns"], ["9780262033848"])
        self.assertEqual(item["library_candidate_isbns"], ["9780262033848"])
        self.assertEqual(item["assigned_editions"], ["3rd"])
        self.assertEqual(item["library_editions"], ["3rd"])
        self.assertEqual(item["isbn_origins"], ["course-citation", "library-bibliography"])
        self.assertCountEqual(item["evidence"], build_matches(rows))

    def test_library_ambiguous_isbn_stays_blank(self):
        material = book(isbn=None) | {"association_status": "library-course-reserve-candidate",
                                    "citation": "Algorithms ISBN9780262033848",
                                    "library_bibliography": {"isbn": ["9780262033848", "9780262046305"]}}
        item = build_universe([source(materials=[material])])["universities"][0]["courses"][0]["books"][0]
        self.assertEqual(item["assigned_isbns"], [])
        self.assertEqual(item["library_candidate_isbns"], [])

    def test_baseline_school_alias_does_not_create_a_false_subschool(self):
        rows = [source("a", school="Massachusetts Institute of Technology"), source("b")]
        self.assertEqual(build_universe(rows)["summary"]["courses"], 1)

    def test_mit_letter_subject_and_special_subject_prefixes_normalize_safely(self):
        for code in ("21L.017", "6.S081"):
            with self.subTest(code=code):
                self.assertEqual(build_universe([source(code="MIT " + code), source("b", code)])["summary"]["courses"], 1)

    def test_unknown_bibliography_placeholders_are_not_displayed_as_metadata(self):
        for placeholder in ("NA", "N/A", "unknown", "not stated"):
            materials = [book(authors="", edition=""), book(authors=placeholder, edition=placeholder)]
            materials[1]["citation"] = materials[0]["citation"]
            with self.subTest(placeholder=placeholder):
                result = build_universe([source(materials=materials)])
                self.assertEqual(result["summary"]["course_book_links"], 1)
                item = result["universities"][0]["courses"][0]["books"][0]
                self.assertEqual(item["authors"], [])
                self.assertEqual(item["assigned_editions"], [])
                self.assertCountEqual(item["evidence"], build_matches([source(materials=materials)]))

    def test_empty_map_has_explicit_zero_counts(self):
        self.assertEqual(build_universe([])["summary"], {"universities": 0, "courses": 0, "courses_with_books": 0, "course_book_links": 0})

    def test_provenance_keeps_original_statuses_and_nested_source_versions(self):
        original = source(materials=[book()]) | {"evidence_statuses": ["source-access-limited", "found"],
                                               "gaps": ["Historical evidence only"], "baseline_course_id": "C001"}
        result = build_universe([original])["universities"][0]["courses"][0]["source_records"][0]
        self.assertEqual(result, {key: value for key, value in original.items() if key != "materials"})

    def test_provenance_excludes_heavy_audit_payloads_but_preserves_evidence_and_source_references(self):
        original = source(materials=[book()]) | {
            "source_evidence_rows": [{"audit_payload": "large" * 10000, "source_record": {"college": "Engineering"}}],
            "expertise_tags": [{"match_tree": "large" * 10000}], "knowledge_processed": False,
            "primary_academic_area": "Computing", "sources": [{"source_url": "https://ocw.mit.edu/a"}]}
        before = copy.deepcopy(original)
        result = build_universe([original])
        course = result["universities"][0]["courses"][0]
        record = course["source_records"][0]
        self.assertNotIn("source_evidence_rows", record)
        self.assertNotIn("expertise_tags", record)
        self.assertEqual(record["course_key"], original["course_key"])
        self.assertEqual(record["sources"], original["sources"])
        self.assertEqual(record["source_records"], original["source_records"])
        self.assertEqual(course["school"], "Engineering")
        self.assertEqual(course["books"][0]["evidence"], build_matches([original]))
        self.assertEqual(original, before)
        self.assertLess(len(render(result, "json")), 10000)

    def test_provenance_keeps_compact_specialty_facets_without_audit_trees(self):
        original = source(materials=[book()]) | {"expertise_tags": [
            {"id": "robotics", "label": "Robotics", "basis": "jev-specialty-candidate", "confidence": .99,
             "human_reviewed": False, "match_tree": "large" * 10000}, {"id": "invalid-without-label"}],
            "original_expertise_tags": [{"id": "algorithms", "label": "Algorithms", "match_tree": "large" * 10000}]}
        record = build_universe([original])["universities"][0]["courses"][0]["source_records"][0]
        self.assertEqual(record["expertise_tags"], [{"id": "robotics", "label": "Robotics",
            "basis": "jev-specialty-candidate", "confidence": .99, "human_reviewed": False}])
        self.assertEqual(record["original_expertise_tags"], [{"id": "algorithms", "label": "Algorithms"}])
        self.assertLess(len(json.dumps(record)), 10000)

    def test_discovery_facets_keep_bound_quotes_without_raw_model_audit(self):
        anchor = {"id": "reading_0_title", "kind": "reading", "field": "title", "quote": "Algorithms",
                  "course_key": "a", "source_urls": ["https://example.edu/readings"], "source_year": "2008",
                  "source_course_versions": [{"course_version": "2008"}], "match_tree": "large" * 10000}
        facet = {"id": "computing", "label": "Computing", "basis": "reading-context-candidate", "anchor_candidates": [anchor]}
        facet["grounding_version"] = "literal-v1"
        facet["matched_phrases"] = ["algorithms"]
        anchor["lexical_proofs"] = [{"taxonomy_phrase": "algorithms", "matched_text": "Algorithms", "field": "title", "method": "literal", "heavy_audit": "omit"}]
        original = source(materials=[book()]) | {"discovery_academic_areas": [facet],
            "facet_classification": {"resolved_model": "jev-test", "supported_academic_area_ids": ["computing"],
                "human_reviewed": False, "accepted_facets": [facet], "raw_answers": {"audit": "large" * 10000}}}
        record = build_universe([original])["universities"][0]["courses"][0]["source_records"][0]
        projected = record["discovery_academic_areas"][0]["anchor_candidates"][0]
        self.assertEqual(projected["quote"], anchor["quote"])
        self.assertEqual(projected["lexical_proofs"][0]["taxonomy_phrase"], "algorithms")
        self.assertNotIn("heavy_audit", projected["lexical_proofs"][0])
        self.assertNotIn("match_tree", projected)
        self.assertEqual(record["discovery_academic_areas"][0]["grounding_version"], "literal-v1")
        self.assertNotIn("raw_answers", record["facet_classification"])
        self.assertLess(len(json.dumps(record)), 10000)

    def test_bibliographic_and_source_context_proofs_remain_separate_from_models(self):
        anchor = {"kind": "reading", "field": "bibliographic_subject", "quote": "English language -- Rhetoric -- Handbooks",
                  "bibliographic_source_url": "https://openlibrary.org/books/example", "assigned_isbn": "9781319413019",
                  "source_text_fingerprint": "a" * 64, "heavy_audit": "omit"}
        facet = {"id": "humanities", "label": "Humanities", "basis": "assigned-reading-bibliographic-subject-candidate",
                 "anchor_candidates": [anchor], "catalog_metadata_review": "unreviewed-subject-semantics"}
        original = source(materials=[book()]) | {"discovery_academic_areas": [facet],
            "bibliographic_subject_evidence": {"policy_version": "subject-v1", "facets": [facet], "heavy_audit": "omit"},
            "source_subject_context_evidence": {"facets": [facet], "heavy_audit": "omit"}}
        record = build_universe([original])["universities"][0]["courses"][0]["source_records"][0]
        self.assertNotIn("heavy_audit", record["bibliographic_subject_evidence"])
        projected = record["discovery_academic_areas"][0]["anchor_candidates"][0]
        self.assertEqual(projected["bibliographic_source_url"], anchor["bibliographic_source_url"])
        self.assertEqual(projected["source_text_fingerprint"], anchor["source_text_fingerprint"])
        self.assertNotIn("heavy_audit", projected)

    def test_reorder_preserves_ids_and_rendering(self):
        rows = [source("b", materials=[book(), book(title="Other")]), source("a", materials=[book()])]
        reversed_rows = copy.deepcopy(list(reversed(rows)))
        for row in reversed_rows:
            row["materials"].reverse()
        first = build_universe(rows)
        second = build_universe(reversed_rows)
        self.assertEqual(first["universities"][0]["courses"][0]["id"], second["universities"][0]["courses"][0]["id"])
        self.assertEqual([item["id"] for item in first["universities"][0]["courses"][0]["books"]],
                         [item["id"] for item in second["universities"][0]["courses"][0]["books"]])
        self.assertEqual(render(build_universe(rows), "json"), render(build_universe(list(reversed(rows))), "json"))

    def test_filters_keep_empty_courses_and_exact_code(self):
        rows = [source(), source("b", "6.0010")]
        result = build_universe(rows, university="Massachusetts Institute of Technology", course="6.001")
        self.assertEqual(result["summary"]["courses"], 1)
        self.assertEqual(result["summary"]["course_book_links"], 0)
        with self.assertRaises(ValueError):
            build_universe(rows, university="Unknown School")

    def test_csv_preserves_books_evidence_and_empty_courses(self):
        result = build_universe([source(materials=[book()]), source("b", "2.001", "Mechanics")])
        rows = list(csv.DictReader(io.StringIO(render(result, "csv"))))
        self.assertEqual(len(rows), 2)
        populated = next(row for row in rows if row["book_title"])
        self.assertEqual(json.loads(populated["evidence"]), build_matches([source(materials=[book()])]))
        self.assertTrue(json.loads(populated["source_records"]))
        self.assertEqual(next(row for row in rows if not row["book_title"])["course_title"], "Mechanics")

    def test_csv_escapes_formula_cells_without_changing_json_evidence(self):
        title = '=HYPERLINK("https://example.com")'
        item = book(title=title)
        result = build_universe([source(code="+6.001", title=title, materials=[item])])
        row = list(csv.DictReader(io.StringIO(render(result, "csv"))))[0]
        self.assertEqual(row["course_code"], "'+6.001")
        self.assertEqual(row["course_title"], "'" + title)
        original_book_title = result["universities"][0]["courses"][0]["books"][0]["title"]
        self.assertEqual(row["book_title"], "'" + original_book_title)
        self.assertEqual(json.loads(row["evidence"])[0]["book_title"], original_book_title)

    def test_summary_omits_courses_but_counts_are_identical(self):
        result = build_universe([source(materials=[book()])])
        summary = json.loads(render(result, "json", summary_only=True))
        self.assertEqual(summary["summary"], result["summary"])
        self.assertNotIn("courses", summary["universities"][0])

    def test_cli_refuses_existing_output_before_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "existing.json"
            path.touch()
            with patch("universe.load_readings") as load:
                with self.assertRaises(FileExistsError):
                    main(["--out", str(path)])
                load.assert_not_called()

    def test_cli_refuses_broken_symlink_before_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "link.json"
            path.symlink_to(Path(folder) / "missing.json")
            with patch("universe.load_readings") as load:
                with self.assertRaises(FileExistsError):
                    main(["--out", str(path)])
                load.assert_not_called()

    def test_summary_csv_is_rejected_before_loading(self):
        with patch("universe.load_readings") as load:
            with self.assertRaisesRegex(ValueError, "JSON"):
                main(["--summary", "--format", "csv"])
            load.assert_not_called()

    def cli_payload(self, rows, arguments=()):
        with patch("universe.load_readings", side_effect=[[], rows]), \
                patch("universe.load_resolutions", return_value={}), patch("universe.sys.stdout", new=io.StringIO()) as out:
            self.assertEqual(main(list(arguments)), 0)
            return json.loads(out.getvalue())

    def test_cli_loads_all_saved_sources_but_only_displays_covered_courses_by_default(self):
        with patch("universe.load_readings", side_effect=[[], [source()]]) as load, \
                patch("universe.load_resolutions", return_value={}), patch("universe.sys.stdout", new=io.StringIO()) as out:
            self.assertEqual(main(["--summary"]), 0)
            self.assertTrue(load.call_args_list[1].kwargs["all_saved"])
            self.assertEqual(json.loads(out.getvalue())["summary"]["courses"], 0)

    def test_cli_default_and_legacy_with_books_only_show_usable_courses(self):
        rows = [source(materials=[book()]), source("empty", "2.001", "Mechanics")]
        payload = self.cli_payload(rows)
        self.assertEqual(payload["summary"]["courses"], 1)
        self.assertEqual(payload["summary"]["courses"], payload["summary"]["courses_with_books"])
        self.assertEqual(payload, self.cli_payload(rows, ["--with-books"]))
        diagnostic = self.cli_payload(rows, ["--include-unmatched"])
        self.assertEqual(diagnostic["summary"]["courses"], 2)
        self.assertEqual(diagnostic["summary"]["courses_with_books"], 1)

    def test_cli_nondegree_requires_opt_in_and_preserves_stable_identity(self):
        academic = source(materials=[book()])
        continuing = source("continuing", "CS-1", "Continuing Computing", materials=[book()])
        continuing["institution"] = "Stanford University"
        continuing["source_records"][0]["degree_status"] = "nondegree"
        rows = [academic, continuing]
        before = copy.deepcopy(rows)
        self.assertEqual(self.cli_payload(rows)["summary"]["courses"], 1)
        included = self.cli_payload(rows, ["--include-nondegree"])
        self.assertEqual(included["summary"]["courses"], 2)
        self.assertEqual(included["universities"], build_universe(rows, with_books=True)["universities"])
        self.assertEqual(rows, before)

    def test_cli_explicit_continuing_school_is_excluded_but_unknown_scope_is_kept(self):
        unknown = source(materials=[book()])
        continuing = source("continuing", "CS-1", "Continuing Computing", school="Stanford Continuing Studies", materials=[book()])
        continuing["institution"] = "Stanford University"
        payload = self.cli_payload([unknown, continuing])
        self.assertEqual(payload["summary"]["courses"], 1)
        self.assertEqual(payload["universities"][0]["id"], "mit")
        self.assertIn("unknown", payload["scope"]["degree_scope"])

    def test_cli_rejects_contradictory_coverage_options_before_loading(self):
        with patch("universe.load_readings") as load:
            with self.assertRaises(SystemExit), patch("universe.sys.stderr", new=io.StringIO()):
                main(["--with-books", "--include-unmatched"])
            load.assert_not_called()

    def test_cli_nondegree_filter_uses_literal_metadata_not_titles_or_scope_prose(self):
        nested = source("nested", "CS-2", "Computing", materials=[book()])
        nested["institution"] = "Stanford University"
        nested["source_records"][0]["school"] = "Stanford Continuing Studies"
        declared = source("declared", "CS-3", "Computing", materials=[book()])
        declared["degree_status"] = "nondegree"
        uncertain = source("uncertain", "CS-4", "Continuing Studies history", materials=[book()])
        uncertain["source_records"][0]["source_scope"] = "Mentions nondegree programs without classifying this course"
        self.assertEqual(self.cli_payload([nested, declared, uncertain])["summary"]["courses"], 1)
        self.assertEqual(self.cli_payload([nested, declared, uncertain], ["--include-nondegree"])["summary"]["courses"], 3)

    def test_cli_nondegree_filter_reads_wrapped_source_evidence(self):
        rows = []
        for identifier, metadata in (("degree", {"degree_status": "nondegree"}),
                                     ("school", {"school": "Stanford Continuing Studies"})):
            row = source(identifier, "CS-" + identifier, "Computing", materials=[book()])
            row["institution"] = "Stanford University"
            row["source_evidence_rows"] = [None, {}, {"source_record": None}, {"source_record": metadata}]
            rows.append(row)
        self.assertEqual(self.cli_payload(rows)["summary"]["courses"], 0)
        self.assertEqual(self.cli_payload(rows, ["--include-nondegree"])["summary"]["courses"], 2)


if __name__ == "__main__":
    unittest.main()
