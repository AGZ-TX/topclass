import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from public_subject_evidence import ROOT, FOLDER, apply_subject_evidence, load_evidence, validate_evidence


class PublicSubjectEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = json.loads((ROOT / "data/expansion/expertise-taxonomy-v1.json").read_text())
        self.rows = load_evidence(self.taxonomy)

    def course(self, index=0):
        row = self.rows[index]
        return {"course_key": row["source_course_key"], "source_urls": [row["source_url"]],
                "title": row["source_identity"]["title"], "code": row["source_identity"]["code"],
                "source_records": [{field: values[0] for field, values in (("catalog_year", row["source_identity"]["dates"]["year"]), ("course_version", row["source_identity"]["dates"]["version"])) if values}],
                "classification_status": "needs-review", "review_reasons": ["bookstore-identity-unverified"],
                "model_classification": {"raw": "unchanged"}, "discovery_academic_areas": [],
                "course_materials": [{"title": "Original book", "assignment_role": "not_stated"}]}

    def test_thirteen_sources_load_with_taxonomy_and_frozen_hash(self):
        self.assertEqual(len(self.rows), 13)
        self.assertEqual(self.rows[4]["candidate_subjects"], ["mathematics-statistics"])
        self.assertNotIn("philosophy-religion-ethics", self.rows[4]["candidate_subjects"])

    def test_historical_mit_topics_not_opaque_subject_codes(self):
        for index, expected in ((5, {"engineering-applied-technology", "computing-data-information", "mathematics-statistics"}),
                                (6, {"business-economics-management"})):
            with self.subTest(index=index):
                course = self.course(index)
                result = apply_subject_evidence(course, self.taxonomy, self.rows)
                self.assertEqual({area["id"] for area in result["discovery_academic_areas"]}, expected)
                self.assertEqual(result["course_materials"], course["course_materials"])
                course["source_records"][0]["catalog_year"] = "2026"
                self.assertEqual(apply_subject_evidence(course, self.taxonomy, self.rows), course)

    def test_corroborating_source_binds_original_description_and_original_url(self):
        rows = copy.deepcopy(self.rows)
        course = self.course(7)
        course["description"] = "Preserved truncated source description"
        course["source_urls"] = [rows[7]["binding_source_url"]]
        rows[7]["original_description_sha256"] = hashlib.sha256(course["description"].encode()).hexdigest()
        result = apply_subject_evidence(course, self.taxonomy, rows)
        facet = result["discovery_academic_areas"][0]
        self.assertEqual(facet["source_status"], "public-secondary-course-metadata")
        self.assertEqual(facet["anchor_candidates"][0]["source_urls"], [rows[7]["source_url"]])
        for change in ({"description": "Changed context"}, {"source_urls": [rows[7]["source_url"]]}, {"source_year": "2027"}):
            changed = course | change
            self.assertEqual(apply_subject_evidence(changed, self.taxonomy, rows), changed)

    def test_corroborating_source_cannot_omit_original_binding(self):
        for change in ({"original_description_sha256": "invalid"}, {"binding_source_url": "https://example.edu/?api_key=secret"}, {"source_status": "human-reviewed"}):
            rows = copy.deepcopy(self.rows)
            rows[7].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(rows, self.taxonomy)

    def test_exact_source_binding_preserves_raw_model_and_identity_warnings(self):
        course = self.course()
        before = copy.deepcopy(course)
        result = apply_subject_evidence(course, self.taxonomy, self.rows)
        self.assertEqual(course, before)
        self.assertEqual({facet["id"] for facet in result["discovery_academic_areas"]}, set(self.rows[0]["candidate_subjects"]))
        for key in before.keys() - {"discovery_academic_areas"}:
            self.assertEqual(result[key], before[key])
        for facet in result["discovery_academic_areas"]:
            self.assertFalse(facet["task_fit_verified"])
            self.assertFalse(facet["current_adoption_verified"])
            self.assertEqual(facet["anchor_candidates"][0]["course_key"], course["course_key"])
            self.assertEqual(facet["anchor_candidates"][0]["source_year"], "2012")

    def test_similar_code_or_changed_source_url_never_matches(self):
        course = self.course()
        course["source_urls"] = [self.rows[0]["source_url"] + "?changed=1"]
        self.assertEqual(apply_subject_evidence(course, self.taxonomy, self.rows), course)

    def test_same_key_and_url_changed_title_code_or_dates_never_match(self):
        for change in ({"title": "Other COMS4995 topic"}, {"code": "COMS 4996"},
                       {"source_year": "2025"}, {"source_term": "Summer"}, {"source_snapshot": "new snapshot"},
                       {"course_title": "Different title alias"}, {"course_code": "Different code alias"},
                       {"version": "different offering"}):
            course = self.course(1) | change
            with self.subTest(change=change):
                self.assertEqual(apply_subject_evidence(course, self.taxonomy, self.rows), course)
        course = self.course(2)
        course["source_records"][0]["catalog_year"] = "2025"
        self.assertEqual(apply_subject_evidence(course, self.taxonomy, self.rows), course)

    def test_equivalent_original_aliases_match_without_source_overwrite(self):
        course = self.course(1)
        course["course_title"] = course.pop("title").upper()
        course["course_code"] = course.pop("code").lower()
        course["source_records"][0]["catalog_version"] = course["source_records"][0].pop("course_version")
        result = apply_subject_evidence(course, self.taxonomy, self.rows)
        self.assertIn("public_subject_evidence", result)
        self.assertNotIn("title", result)
        course = self.course()
        course["course_key"] = "some-other-05-413"
        self.assertEqual(apply_subject_evidence(course, self.taxonomy, self.rows), course)

    def test_baseline_external_original_url_and_union_preserve_existing_facets(self):
        course = self.course(1)
        urls = course.pop("source_urls")
        existing = {"id": "computing-data-information", "label": "Computing", "basis": "unchanged-model"}
        course["discovery_academic_areas"] = [existing]
        result = apply_subject_evidence(course, self.taxonomy, self.rows, source_urls=urls)
        self.assertEqual(result["discovery_academic_areas"], [existing])
        self.assertEqual(result["public_subject_evidence"]["facets"][0]["basis"], "public-source-subject-evidence-candidate")
        self.assertIsNone(result["public_subject_evidence"]["source_year"])

    def test_field_mapping_rejects_unrelated_valid_taxonomy_id(self):
        rows = copy.deepcopy(self.rows)
        rows[1]["candidate_subjects"] = ["mathematics-statistics"]
        with self.assertRaisesRegex(ValueError, "curated literal subject support"):
            validate_evidence(rows, self.taxonomy)

    def test_credential_urls_and_reviewed_or_knowledge_claims_rejected(self):
        for change in ({"source_url": "https://name:secret@example.edu/course"},
                       {"source_url": "https://example.edu/course?access_token=secret"},
                       {"task_fit_verified": True}, {"human_reviewed": True}):
            rows = copy.deepcopy(self.rows)
            rows[0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(rows, self.taxonomy)

    def test_snapshot_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder) / "data/expansion" / FOLDER
            snapshot.mkdir(parents=True)
            for name in ("manifest.json", "evidence.json"):
                (snapshot / name).write_bytes((ROOT / "data/expansion" / FOLDER / name).read_bytes())
            (snapshot / "evidence.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "snapshot hash"):
                load_evidence(self.taxonomy, root=folder)


if __name__ == "__main__":
    unittest.main()
