import copy
import hashlib
import json
import lzma
from pathlib import Path
import tempfile
import unittest

from scripts.jev_classification_overlay import OVERLAY_NAME, apply_record, load_overlay, overlay_index, write_snapshot, prioritize_specific_facets, apply_discovery_supplements
from unittest.mock import patch
from scripts.jev_course_classification import BATCH_VERSION, batch_record, state_fingerprint
from scripts.jev_refine_courses import refinement_record


class JevClassificationOverlayTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing"},
                                            {"id": "math", "label": "Mathematics"}],
                         "expertise_domains": [{"id": "robotics", "label": "Robotics", "academic_area_ids": ["computing"]}]}
        self.course = {"course_key": "mit:test", "institution": "MIT", "code": "6.006", "title": "Algorithms",
                       "primary_academic_area": "math", "classification_method": "rules",
                       "classification_status": "needs-review", "review_reasons": ["unmapped-area", "source-parse-needs-review"],
                       "expertise_tags": [{"id": "algorithms"}],
                       "classification_evidence": {"official_department_labels": ["Computer Science"]},
                       "source_urls": ["https://example.edu/course"]}
        self.answer = {"type": "choice", "choice": "computing", "confidence": 1.,
                       "probabilities": {"computing": 1., "math": 0., "unknown": 0.}}
        self.record = batch_record(self.course, self.taxonomy, self.answer, "jev-test")

    def facet_payload(self):
        from scripts.jev_discovery_facets import DISCOVERY_FACETS_VERSION, facet_request, facet_record
        readings = [{"course_key": self.course["course_key"], "title": "Computer Algorithms", "source_year": "2008",
                     "source_urls": ["https://example.edu/readings"]}]
        request = facet_request(self.course, readings, self.taxonomy)
        answers = {}
        for key, question in request["questions"].items():
            supported = key.startswith("computing__")
            if question["type"] == "noul":
                answers[key] = {"type": "noul", "noul": float(supported and "reading_support" in key)}
            else:
                choice = "reading_0_title" if supported else "none"
                answers[key] = {"type": "choice", "choice": choice, "confidence": 1.,
                    "probabilities": {identifier: float(identifier == choice) for identifier in question["criteria"]}}
        decision = facet_record(self.course, readings, self.taxonomy, {"model": "jev-test", "answers": answers})
        return {"format": "topclass-jev-discovery-facets-v4", "question_version": DISCOVERY_FACETS_VERSION,
                "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "records": [
                    {"course_key": self.course["course_key"], "readings": readings, "decision": decision}]}

    def test_facet_snapshot_binds_original_sources_not_previous_derived_ledger(self):
        first = {"format": "topclass-jev-course-fields-v2", "question_version": BATCH_VERSION,
                 "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "records": [self.record]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "sources"
            root.mkdir()
            raw = root / "original-reading.json"
            raw.write_text('{"title":"Computer Algorithms"}')
            derived = root / "course-materials-2026-27"
            derived.mkdir()
            (derived / "derived.json").write_text('{"derived":true}')
            out = root / OVERLAY_NAME
            manifest = write_snapshot(first, self.taxonomy, out, facets=self.facet_payload(), source_root=root)
            self.assertEqual([record["path"] for record in manifest["upstream_source_snapshots"]], ["original-reading.json"])
            (derived / "derived.json").write_text('{"derived":false}')
            overlay = load_overlay(root, self.taxonomy)
            result = apply_record(self.course, overlay[self.course["course_key"]], self.taxonomy)
            self.assertEqual(result["facet_classification"]["supported_academic_area_ids"], ["computing"])
            self.assertTrue(any(area["basis"] == "reading-context-candidate" for area in result["discovery_academic_areas"]))
            raw.write_text('{"title":"A changed original reading"}')
            with self.assertRaises(ValueError):
                load_overlay(root, self.taxonomy)

    def test_facet_snapshot_rejects_borrowed_reading_identity(self):
        first = {"format": "topclass-jev-course-fields-v2", "question_version": BATCH_VERSION,
                 "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "records": [self.record]}
        facets = self.facet_payload()
        facets["records"][0]["readings"][0]["course_key"] = "a-different-source"
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                write_snapshot(first, self.taxonomy, Path(directory) / "registered", facets=facets, source_root=Path(directory))

    def test_local_reassessment_receipt_binds_paid_answers_and_same_request(self):
        from scripts.jev_discovery_facets import facet_request
        wrapper = self.facet_payload()["records"][0]
        request = facet_request(self.course, wrapper["readings"], self.taxonomy)
        request.pop("model", None)
        receipt = {"question_version": "paid-previous-version", "rubric_fingerprint": "a" * 64,
                   "resolved_model": "jev-test", "request_fingerprint": state_fingerprint(request),
                   "raw_answers_fingerprint": state_fingerprint(wrapper["decision"]["raw_answers"]),
                   "provider_call_fingerprint": "b" * 64,
                   "assessment_method": "local-evidence-revalidation-no-provider-call"}
        wrapper["provider_receipt"] = receipt
        result = apply_record(self.course, self.record | {"facets": wrapper}, self.taxonomy)
        self.assertEqual(result["facet_classification"]["provider_receipt"], receipt)
        for field in ("request_fingerprint", "raw_answers_fingerprint", "resolved_model"):
            tampered = copy.deepcopy(wrapper)
            tampered["provider_receipt"][field] = "c" * 64
            with self.assertRaises(ValueError):
                apply_record(self.course, self.record | {"facets": tampered}, self.taxonomy)
        tampered = copy.deepcopy(wrapper)
        tampered["provider_receipt"]["unvalidated_extra"] = True
        with self.assertRaises(ValueError):
            apply_record(self.course, self.record | {"facets": tampered}, self.taxonomy)

    def test_restored_original_source_year_requires_locally_rebound_decision(self):
        from scripts.jev_discovery_facets import facet_request, facet_record
        wrapper = self.facet_payload()["records"][0]
        original = self.course | {"source_year": "2011"}
        with self.assertRaises(ValueError):
            apply_record(original, self.record | {"facets": wrapper}, self.taxonomy)
        request = facet_request(self.course, wrapper["readings"], self.taxonomy)
        rebound_request = facet_request(original, wrapper["readings"], self.taxonomy)
        self.assertEqual(request, rebound_request)
        paid = copy.deepcopy(wrapper["decision"])
        wrapper["decision"] = facet_record(original, wrapper["readings"], self.taxonomy,
            {"model": paid["resolved_model"], "answers": paid["raw_answers"]})
        request.pop("model", None)
        wrapper["provider_receipt"] = {"question_version": paid["question_version"],
            "rubric_fingerprint": paid["rubric_fingerprint"], "resolved_model": paid["resolved_model"],
            "request_fingerprint": state_fingerprint(request), "raw_answers_fingerprint": state_fingerprint(paid["raw_answers"]),
            "provider_call_fingerprint": "a" * 64, "assessment_method": "local-evidence-revalidation-no-provider-call"}
        result = apply_record(original, self.record | {"facets": wrapper}, self.taxonomy)
        self.assertEqual(result["source_year"], "2011")
        self.assertNotEqual(result["facet_classification"]["source_fingerprint"], paid["source_fingerprint"])
        self.assertEqual(result["facet_classification"]["raw_answers"], paid["raw_answers"])

    def test_specific_topic_quote_supersedes_department_only_facets_not_book_context(self):
        facets = [{"id": "philosophy", "source_evidence_fields": ["subject_code", "official_department_labels"]},
                  {"id": "math", "anchor_candidates": [{"kind": "course", "field": "subject_description", "quote": "Mathematical logic"}]},
                  {"id": "computing", "anchor_candidates": [{"kind": "reading", "field": "title", "quote": "Computer Algorithms"}]}]
        before = copy.deepcopy(facets)
        self.assertEqual({area["id"] for area in prioritize_specific_facets(facets)}, {"math", "computing"})
        self.assertEqual(facets, before)

    def test_reading_topic_does_not_erase_independently_supported_course_department(self):
        facets = [{"id": "medicine", "source_evidence_fields": ["official_department_labels"]},
                  {"id": "humanities", "anchor_candidates": [{"kind": "reading", "field": "title", "quote": "An Epic Poem"}]}]
        self.assertEqual({area["id"] for area in prioritize_specific_facets(facets)}, {"medicine", "humanities"})

    def test_supplement_hooks_use_exact_verified_assignment_rows_without_changing_sources(self):
        wrapper = self.facet_payload()["records"][0]
        supplements = {"bibliographic": {"bindings": [{"course_key": self.course["course_key"]}]},
                       "source_context": {self.course["course_key"]: ["verified-context-record"]}, "public": []}
        original = copy.deepcopy(self.course)
        def bibliography(course, taxonomy, readings, supplement):
            self.assertEqual(readings, wrapper["readings"])
            return course | {"discovery_academic_areas": [{"id": "math", "label": "Mathematics", "basis": "assigned-reading-bibliographic-subject-candidate"}]}
        with patch("scripts.bibliographic_subjects.apply_bibliographic_subjects", side_effect=bibliography), \
             patch("scripts.source_subject_context.source_subject_facets", return_value=[{"id": "computing", "label": "Computing", "basis": "source-explicit-course-text-candidate"}]):
            result = apply_discovery_supplements(self.course, {"facets": wrapper}, self.taxonomy, supplements)
        self.assertEqual({area["id"] for area in result["discovery_academic_areas"]}, {"computing", "math"})
        self.assertEqual(result["primary_academic_area"], original["primary_academic_area"])
        self.assertEqual(self.course, original)
        self.assertEqual(result["source_urls"], original["source_urls"])
        with self.assertRaises(ValueError):
            apply_discovery_supplements(self.course, {}, self.taxonomy, supplements)

    def test_candidate_retains_source_facts_and_independent_review_warnings(self):
        original = copy.deepcopy(self.course)
        result = apply_record(self.course, self.record, self.taxonomy)
        self.assertEqual(result["primary_academic_area"], "computing")
        self.assertEqual(result["original_primary_academic_area"], "math")
        self.assertEqual(result["classification_status"], "needs-review")
        self.assertEqual(result["review_reasons"], ["jev-rule-field-disagreement", "source-parse-needs-review"])
        self.assertEqual(result["rule_classification"]["review_reasons"], original["review_reasons"])
        self.assertEqual(result["classification_evidence"], original["classification_evidence"])
        self.assertEqual(result["source_urls"], original["source_urls"])
        self.assertEqual(result["expertise_tags"], original["expertise_tags"])
        self.assertEqual(result["model_classification"]["answer"], self.answer)
        self.assertFalse(result["model_classification"]["human_reviewed"])
        self.assertEqual(self.course, original)

    def test_merged_code_alias_binding_keeps_original_department_evidence(self):
        taxonomy = json.loads((Path(__file__).parents[2] / "data/expansion/expertise-taxonomy-v1.json").read_text())
        from scripts.classify_courses import institution_subject_context, prepare_taxonomy
        course = {"course_key": "mit:test-alias", "institution": "MIT", "course_code": "4.001",
                  "code": "4.001", "title": "Architecture Studio"}
        context = institution_subject_context(course, prepare_taxonomy(taxonomy))
        self.assertTrue(context)
        paid = copy.deepcopy(course)
        paid["classification_evidence"] = {"institution_subject_context": context}
        course["classification_evidence"] = {"institution_subject_context": context | {"matched_field": "course_code"}}
        choice = taxonomy["academic_areas"][0]["id"]
        answer = {"type": "choice", "choice": choice, "confidence": 1., "probabilities": {
            area["id"]: float(area["id"] == choice) for area in taxonomy["academic_areas"]}}
        answer["probabilities"]["unknown"] = 0.
        record = batch_record(paid, taxonomy, answer, "jev-test")
        refined = refinement_record(paid, taxonomy, answer, {
            "type": "choice", "choice": "unknown", "confidence": 1., "probabilities": {
                **{tag["id"]: 0. for tag in taxonomy["expertise_domains"]}, "unknown": 1.}}, "jev-test")
        result = apply_record(course, record | {"refinement": refined}, taxonomy)
        self.assertEqual(result["classification_evidence"], course["classification_evidence"])
        empty = copy.deepcopy(course)
        empty["classification_evidence"]["institution_subject_context"] = {}
        result = apply_record(empty, record | {"refinement": refined}, taxonomy)
        self.assertEqual(result["classification_evidence"], empty["classification_evidence"])
        changed = copy.deepcopy(course)
        changed["classification_evidence"]["institution_subject_context"]["department"] = "Not the original department"
        with self.assertRaises(ValueError):
            apply_record(changed, record, taxonomy)

    def test_identity_warning_does_not_block_subject_candidate_or_promote_identity(self):
        self.course["offering_status"] = "bookstore-listed/registrar-unverified"
        record = batch_record(self.course, self.taxonomy, self.answer, "jev-test")
        result = apply_record(self.course, record, self.taxonomy)
        self.assertEqual(result["primary_academic_area"], "computing")
        self.assertEqual(result["offering_status"], "bookstore-listed/registrar-unverified")
        self.assertIn("bookstore-identity-unverified", result["review_reasons"])
        self.assertTrue(result["model_classification"]["identity_warning"])
        self.assertEqual(result["discovery_academic_areas"], [])

    def test_ambiguous_primary_keeps_multiple_supported_discovery_facets(self):
        self.course.update(primary_academic_area="other-academic-subject", primary_resolution="unresolved",
                           primary_candidates=["computing", "math"], academic_areas=[{
                               "id": identifier, "label": identifier, "evidence_strength": [4, 1],
                               "matched_evidence": [{"field": "official_department_labels", "phrase": identifier}]}
                               for identifier in ("computing", "math")])
        answer = {"type": "choice", "choice": "unknown", "confidence": 1.,
                  "probabilities": {"computing": 0., "math": 0., "unknown": 1.}}
        result = apply_record(self.course, batch_record(self.course, self.taxonomy, answer, "jev-test"), self.taxonomy)
        self.assertEqual(result["primary_academic_area"], "other-academic-subject")
        self.assertEqual({area["id"] for area in result["discovery_academic_areas"]}, {"computing", "math"})
        self.assertIn("jev-subject-needs-review", result["review_reasons"])

    def test_missing_and_low_confidence_do_not_silently_fall_back_to_rules(self):
        missing = apply_record(self.course, None, self.taxonomy)
        self.assertEqual(missing["primary_academic_area"], "other-academic-subject")
        self.assertIn("jev-classification-not-completed", missing["review_reasons"])
        self.answer.update(confidence=.6, probabilities={"computing": .6, "math": .4, "unknown": 0.})
        low = apply_record(self.course, batch_record(self.course, self.taxonomy, self.answer, "jev-test"), self.taxonomy)
        self.assertEqual(low["primary_academic_area"], "other-academic-subject")
        self.assertIn("jev-subject-needs-review", low["review_reasons"])

    def test_stale_source_taxonomy_and_forged_derived_fields_are_rejected(self):
        for field, value in (("state_fingerprint", "stale"), ("taxonomy_fingerprint", "stale"),
                             ("primary_academic_area", "math"), ("question_version", "stale")):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    apply_record(self.course, self.record | {field: value}, self.taxonomy)

    def test_index_rejects_duplicates_and_wrong_taxonomy(self):
        payload = {"format": "topclass-jev-course-fields-v2", "question_version": BATCH_VERSION,
                   "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "records": [self.record]}
        self.assertEqual(set(overlay_index(payload, self.taxonomy)), {"mit:test"})
        with self.assertRaises(ValueError):
            overlay_index(payload | {"records": [self.record, self.record]}, self.taxonomy)
        with self.assertRaises(ValueError):
            overlay_index(payload | {"taxonomy_fingerprint": "stale"}, self.taxonomy)

    def test_repeat_application_preserves_original_rules_provenance(self):
        first = apply_record(self.course, self.record, self.taxonomy)
        second = apply_record(first, self.record, self.taxonomy)
        self.assertEqual(first, second)

    def test_strong_grounded_fallback_is_explicit_and_model_uncertainty_stays_visible(self):
        self.course.update(primary_resolution="resolved", primary_candidates=["math"],
                           review_reasons=["source-parse-needs-review"], academic_areas=[{
                               "id": "math", "label": "Mathematics", "evidence_strength": [4, 1],
                               "matched_evidence": [{"field": "official_department_labels", "phrase": "mathematics"}]}])
        self.answer.update(confidence=.6, probabilities={"computing": .6, "math": .4, "unknown": 0.})
        record = batch_record(self.course, self.taxonomy, self.answer, "jev-test")
        result = apply_record(self.course, record, self.taxonomy)
        self.assertEqual(result["primary_academic_area"], "math")
        self.assertEqual(result["classification_method"], "source-grounded-rules-fallback-after-jev-review")
        self.assertEqual(result["classification_status"], "needs-review")
        self.assertIn("low-model-confidence", result["review_reasons"])
        self.assertEqual(result["model_classification"]["primary_academic_area"], "other-academic-subject")
        strict = apply_record(self.course, record, self.taxonomy, allow_rule_fallback=False)
        self.assertEqual(strict["primary_academic_area"], "other-academic-subject")

    def test_ambiguous_or_description_only_rules_do_not_qualify_for_fallback(self):
        for tier, reason in ((1, "description-only-area"), (4, "conflicting-primary-areas")):
            with self.subTest(tier=tier):
                self.course.update(primary_resolution="resolved", primary_candidates=["math"], review_reasons=[reason],
                                   academic_areas=[{"id": "math", "evidence_strength": [tier, 1],
                                                    "matched_evidence": [{"field": "description", "phrase": "mathematics"}]}])
                self.assertEqual(apply_record(self.course, None, self.taxonomy)["primary_academic_area"],
                                 "other-academic-subject")

    def test_refinement_specialty_is_independent_and_first_pass_is_preserved(self):
        field_answer = {"type": "choice", "choice": "unknown", "confidence": 1.,
                        "probabilities": {"computing": 0., "math": 0., "unknown": 1.}}
        specialty = {"type": "choice", "choice": "robotics", "confidence": 1.,
                     "probabilities": {"robotics": 1., "unknown": 0.}}
        refined = refinement_record(self.course, self.taxonomy, field_answer, specialty, "jev-refined")
        result = apply_record(self.course, self.record | {"refinement": refined}, self.taxonomy)
        self.assertEqual(result["primary_academic_area"], "other-academic-subject")
        self.assertEqual(result["primary_expertise"], "robotics")
        self.assertIn("robotics", [tag["id"] for tag in result["expertise_tags"]])
        self.assertEqual(result["model_classification"]["first_pass"]["answer"], self.answer)
        self.assertEqual(result["model_classification"]["specialty_answer"], specialty)
        self.assertFalse(result["model_classification"]["human_reviewed"])

    def test_stale_refinement_rubric_and_forged_specialty_are_rejected(self):
        specialty = {"type": "choice", "choice": "robotics", "confidence": 1.,
                     "probabilities": {"robotics": 1., "unknown": 0.}}
        refinement = refinement_record(self.course, self.taxonomy, self.answer, specialty, "jev-refined")
        for field, value in (("rubric_fingerprint", "stale"), ("primary_specialty", "unsupported"),
                             ("state_fingerprint", "stale")):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    apply_record(self.course, self.record | {"refinement": refinement | {field: value}}, self.taxonomy)

    def test_compressed_registered_overlay_verifies_hash_and_record_count(self):
        payload = {"format": "topclass-jev-course-fields-v2", "question_version": BATCH_VERSION,
                   "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "records": [self.record]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / OVERLAY_NAME
            folder.mkdir()
            compressed = lzma.compress(json.dumps(payload).encode())
            (folder / "classifications.json.xz").write_bytes(compressed)
            manifest = {"public_metadata_only": True, "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "files": [{
                "file": "classifications.json.xz", "collection": "course_classifications", "records": 1,
                "compressed_sha256": hashlib.sha256(compressed).hexdigest(), "compressed_bytes": len(compressed)}]}
            (folder / "manifest.json").write_text(json.dumps(manifest))
            self.assertEqual(set(load_overlay(root, self.taxonomy)), {"mit:test"})
            manifest["files"][0]["records"] = 2
            (folder / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                load_overlay(root, self.taxonomy)

    def test_snapshot_writer_registers_compressed_first_pass_and_refinements_without_overwrite(self):
        from scripts.jev_refine_courses import REFINEMENT_VERSION
        first = {"format": "topclass-jev-course-fields-v2", "question_version": BATCH_VERSION,
                 "taxonomy_fingerprint": state_fingerprint(self.taxonomy), "records": [self.record], "summary": {"source_identities": 1}}
        specialty = {"type": "choice", "choice": "robotics", "confidence": 1., "probabilities": {"robotics": 1., "unknown": 0.}}
        refined = refinement_record(self.course, self.taxonomy, self.answer, specialty, "jev-refined")
        second = {"question_version": REFINEMENT_VERSION, "taxonomy_fingerprint": state_fingerprint(self.taxonomy),
                  "records": [refined]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / OVERLAY_NAME
            manifest = write_snapshot(first, self.taxonomy, folder, refinements=second)
            self.assertEqual({entry["collection"] for entry in manifest["files"]}, {"course_classifications", "course_refinements"})
            self.assertEqual({path.name for path in folder.iterdir()}, {"manifest.json", "classifications.json.xz", "refinements.json.xz"})
            saved = load_overlay(root, self.taxonomy)
            self.assertEqual(saved["mit:test"]["refinement"], refined)
            with self.assertRaises(FileExistsError):
                write_snapshot(first, self.taxonomy, folder)


if __name__ == "__main__":
    unittest.main()
