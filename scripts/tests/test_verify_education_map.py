import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph, import_curriculum
from verify_education_map import atlas_expectations, supported_field_coverage, verify_map
from universe import build_universe


class SupportedFieldCoverageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.graph = Graph(Path(self.folder.name) / "map.db")
        self.addCleanup(self.graph.close)
        self.taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing"}]}

    def course(self, key, material=None, **fields):
        course = {"course_key": key, "title": "Algorithms", "code": "CS 1", "institution": "MIT"} | fields
        materials = [{"course_key": key, "status": "found", "materials": [material or {"title": "Algorithm Design", "resource_type": "book"}]}]
        import_curriculum(self.graph, [course], materials, "test-" + key)

    def test_explicit_empty_does_not_fall_back_to_saved_primary(self):
        self.course("empty", discovery_academic_areas=[], academic_areas=[{"id": "computing"}])
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(result["identities_missing_supported_fields"], 1)
        self.assertEqual(result["groups_missing_supported_fields"], 1)

    def test_supported_multi_fields_do_not_require_unique_primary(self):
        self.course("supported", discovery_academic_areas=[{"id": "computing", "label": "Computing"}, {"id": "unknown"}], primary_academic_area="unknown", classification_status="needs-review")
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(result["identities_missing_supported_fields"], 0)
        self.assertEqual(result["book_backed_academic_course_groups"], 1)

    def test_group_identity_matches_universe_with_ledger_only_school_evidence(self):
        entries = []
        for key, college in (("fas-a", "FAS"), ("gsd", "GSD"), ("fas-b", "FAS")):
            course = {"course_key": key, "institution": "Harvard", "code": "101", "title": "Design", "school": "Old school label",
                      "discovery_academic_areas": [{"id": "computing", "label": "Computing"}]}
            entry = course | {"status": "found", "school": "",
                              "source_evidence_rows": [{"source_record": {"college": college}}],
                              "materials": [{"title": "Design Methods", "resource_type": "book"}]}
            entries.append(entry)
            import_curriculum(self.graph, [course], [entry], "test-" + key)
        universe_count = build_universe(entries, with_books=True)["summary"]["courses"]
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(universe_count, 2)
        self.assertEqual(result["book_backed_academic_course_groups"], universe_count)
        self.assertEqual(result["book_backed_academic_course_identities"], 3)
        self.assertEqual(result["identities_missing_supported_fields"], 0)

    def test_legacy_missing_metadata_is_separate_and_group_union_is_supported(self):
        self.course("legacy")
        self.course("supported", discovery_academic_areas=[{"id": "computing", "label": "Computing"}])
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(result["book_backed_academic_course_identities"], 2)
        self.assertEqual(result["identities_without_facet_metadata"], 1)
        self.assertEqual(result["book_backed_academic_course_groups"], 1)
        self.assertEqual(result["groups_without_facet_metadata"], 0)

    def test_strict_books_and_academic_scope_retirement(self):
        self.course("statement", {"title": "No textbook required", "resource_type": "statement"})
        self.course("chapter", {"title": "Algorithms chapter", "resource_type": "book chapter"})
        self.course("nondegree", degree_status="nondegree")
        self.course("retired")
        self.graph.db.execute("UPDATE catalog_courses SET active=0 WHERE course_key='retired'")
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(result["book_backed_academic_course_identities"], 0)

    def test_unknown_degree_scope_and_invalid_taxonomy_facet_stay_visible(self):
        self.course("invalid", discovery_academic_areas=[{"id": "invented-field", "label": "Computing"}])
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(result["book_backed_academic_course_identities"], 1)
        self.assertEqual(result["groups_missing_supported_fields"], 1)

    def test_blank_field_labels_cannot_borrow_support_from_another_identity(self):
        self.course("supported", discovery_academic_areas=[{"id": "computing", "label": "Computing"}])
        for index, label in enumerate((None, "", "   ")):
            key = "blank-" + str(index)
            self.course(key, discovery_academic_areas=[{"id": "computing", "label": "Computing"}])
            self.graph.db.execute("UPDATE nodes SET payload=json_set(payload, '$.discovery_academic_areas[0].label', ?) WHERE id=?",
                                  (label, "course:" + key))
        result = supported_field_coverage(self.graph, self.taxonomy)
        self.assertEqual(result["identities_missing_supported_fields"], 3)
        self.assertEqual(result["groups_missing_supported_fields"], 0)

    def test_optional_release_gate_keeps_default_legacy_verification(self):
        from catalog_identity import INSTITUTIONS
        courses = [{"course_key": f"topclass-v0.4:C{number:03}", "title": "Algorithms", "institution": institution}
                   for number, institution in enumerate((list(INSTITUTIONS) * 31)[:366], 1)]
        import_curriculum(self.graph, courses, [], "baseline-fixture")
        smoke = {"requirement_coverage": [{"status": "candidate-match"}], "courses": [], "gaps": []}
        gaps = {"groups_missing_supported_fields": 1, "groups_without_facet_metadata": 0,
                "identities_missing_supported_fields": 1, "identities_without_facet_metadata": 0}
        with patch("verify_education_map.education_plan", return_value=smoke), patch("verify_education_map.supported_field_coverage", return_value=gaps):
            self.assertEqual(verify_map(self.graph)["supported_field_coverage"], gaps)
            with self.assertRaisesRegex(ValueError, "lack supported discovery fields: 1"):
                verify_map(self.graph, require_supported_fields=True)

    def test_strict_release_rejects_unplaced_identity_in_supported_group(self):
        from catalog_identity import INSTITUTIONS
        courses = [{"course_key": f"topclass-v0.4:C{number:03}", "title": "Algorithms", "institution": institution}
                   for number, institution in enumerate((list(INSTITUTIONS) * 31)[:366], 1)]
        import_curriculum(self.graph, courses, [], "baseline-fixture")
        smoke = {"requirement_coverage": [{"status": "candidate-match"}], "courses": [], "gaps": []}
        for missing, absent in ((1, 0), (0, 1)):
            with self.subTest(missing=missing, absent=absent):
                gaps = {"groups_missing_supported_fields": 0, "groups_without_facet_metadata": 0,
                        "identities_missing_supported_fields": missing, "identities_without_facet_metadata": absent}
                with patch("verify_education_map.education_plan", return_value=smoke), patch("verify_education_map.supported_field_coverage", return_value=gaps):
                    with self.assertRaisesRegex(ValueError, "source identities lack supported discovery fields: 1"):
                        verify_map(self.graph, require_supported_fields=True)

    def test_atlas_expectations_reject_missing_or_invalid_counts(self):
        path = Path(self.folder.name) / "manifest.json"
        for invalid in (None, {}, {"courses": True, "universities": 12}, {"courses": 1, "universities": -1},
                        {"courses": "4940", "universities": 12}, {"courses": 1, "universities": 12.0}):
            with self.subTest(summary=invalid):
                path.write_text(json.dumps({"summary": invalid}))
                with self.assertRaises(ValueError):
                    atlas_expectations(path)
        path.write_text(json.dumps({"summary": {"courses": 4940, "universities": 12}}))
        self.assertEqual(atlas_expectations(path), {"courses": 4940, "universities": 12})

    def test_release_gate_rejects_atlas_count_mismatch(self):
        from catalog_identity import INSTITUTIONS
        courses = [{"course_key": f"topclass-v0.4:C{number:03}", "title": "Algorithms", "institution": institution}
                   for number, institution in enumerate((list(INSTITUTIONS) * 31)[:366], 1)]
        import_curriculum(self.graph, courses, [], "baseline-fixture")
        smoke = {"requirement_coverage": [{"status": "candidate-match"}], "courses": [], "gaps": []}
        with patch("verify_education_map.education_plan", return_value=smoke):
            self.assertEqual(verify_map(self.graph, expected_course_groups=0, expected_universities=12)["institutions"], 12)
            with self.assertRaisesRegex(ValueError, "Atlas course group count 1 differs from SQL count 0"):
                verify_map(self.graph, expected_course_groups=1)
            with self.assertRaisesRegex(ValueError, "Atlas university count 11 differs from SQL count 12"):
                verify_map(self.graph, expected_universities=11)


if __name__ == "__main__":
    unittest.main()
