import copy
import unittest

from scripts.jev_course_classification import (QUESTION_VERSION, candidate_from_decision,
                                              batch_record, batch_request,
                                              classify_with_jev, course_state, field_questions,
                                              state_fingerprint)


class JevCourseClassificationTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing"}]}
        self.course = {"course_key": "example:1", "title": "Algorithms", "code": "CS1"}
        self.record = {"course_key": "example:1", "state_fingerprint": state_fingerprint(course_state(self.course)),
                       "taxonomy_fingerprint": state_fingerprint(self.taxonomy),
                       "decision": {"question_version": QUESTION_VERSION, "resolved_model": "jev-test",
                                    "answers": {"primary_field": {"choice": "computing", "confidence": .99,
                                                                 "probabilities": {"computing": 1., "unknown": 0.}},
                                                "subject_supported": {"noul": .99},
                                                "equally_multidisciplinary": {"noul": .1}}}}

    def test_metadata_excludes_books_credentials_and_stale_labels(self):
        source = self.course | {"materials": [{"title": "Book"}], "api_key": "not-a-real-key",
                               "primary_academic_area": "wrong", "description": "Course description"}
        state = course_state(source)
        self.assertEqual(set(state), {"title", "code", "description"})

    def test_questions_preserve_unknown_and_separate_subject_support(self):
        questions = field_questions(self.taxonomy)
        self.assertIn("unknown", questions["primary_field"]["criteria"])
        self.assertEqual(questions["subject_supported"]["type"], "noul")
        self.assertEqual(questions["equally_multidisciplinary"]["type"], "noul")

    def test_context_keeps_sourced_department_but_excludes_candidate_labels(self):
        course = self.course | {"classification_evidence": {"institution_subject_context": {
            "department": "Computer Science", "prefix": "CS", "source_url": "https://example.edu/subjects",
            "academic_area_ids": ["computing"]}}}
        context = course_state(course)["institutional_subject_context"]
        self.assertEqual(context["department"], "Computer Science")
        self.assertNotIn("academic_area_ids", context)

    def test_unverified_identity_never_calls_model_or_accepts_label(self):
        course = self.course | {"offering_status": "bookstore-listed/registrar-unverified"}
        result = classify_with_jev(course, self.taxonomy, None)
        self.assertFalse(result["model_called"])
        self.assertIsNone(candidate_from_decision(self.record, self.taxonomy, course))

    def test_supported_confident_label_is_candidate_not_human_verified(self):
        result = candidate_from_decision(self.record, self.taxonomy, self.course)
        self.assertEqual(result["primary_academic_area"], "computing")
        self.assertEqual(result["classification_status"], "candidate")
        self.assertFalse(result["human_reviewed"])

    def test_low_confidence_support_or_multidisciplinary_stays_unresolved(self):
        for name, field, value in [("primary_field", "confidence", .8),
                                   ("subject_supported", "noul", .5),
                                   ("equally_multidisciplinary", "noul", .7),
                                   ("primary_field", "choice", "unknown")]:
            record = copy.deepcopy(self.record)
            record["decision"]["answers"][name][field] = value
            if field == "choice":
                record["decision"]["answers"][name]["probabilities"] = {"computing": 0., "unknown": 1.}
            self.assertIsNone(candidate_from_decision(record, self.taxonomy, self.course))

    def test_changed_source_or_identity_rejects_cached_decision(self):
        for course in [self.course | {"title": "Different"}, self.course | {"course_key": "other"}]:
            with self.assertRaises(ValueError):
                candidate_from_decision(self.record, self.taxonomy, course)

    def test_invalid_probabilities_and_threshold_rejected(self):
        for value in [True, float("nan"), 2]:
            with self.assertRaises(ValueError):
                candidate_from_decision(self.record, self.taxonomy, self.course, value)
        self.record["decision"]["answers"]["subject_supported"]["noul"] = float("nan")
        with self.assertRaises(ValueError):
            candidate_from_decision(self.record, self.taxonomy, self.course)

    def test_changed_taxonomy_and_malformed_distributions_rejected(self):
        with self.assertRaises(ValueError):
            candidate_from_decision(self.record, self.taxonomy | {"version": "new"}, self.course)
        self.record["decision"]["answers"]["primary_field"]["probabilities"]["unknown"] = .5
        with self.assertRaises(ValueError):
            candidate_from_decision(self.record, self.taxonomy, self.course)

    def test_batch_questions_isolate_course_metadata_and_share_taxonomy(self):
        payload = batch_request([self.course, self.course | {"course_key": "other", "title": "Physics"}], self.taxonomy)
        self.assertNotIn("course", payload["state"])
        self.assertEqual(payload["questions"]["course_0"]["instructions"]["course"]["title"], "Algorithms")
        self.assertEqual(payload["questions"]["course_1"]["instructions"]["course"]["title"], "Physics")
        self.assertIn("unknown", payload["questions"]["course_0"]["criteria"])

    def test_batch_classifies_subject_without_promoting_unverified_identity(self):
        answer = {"type": "choice", "choice": "computing", "confidence": .99,
                  "probabilities": {"computing": 1., "unknown": 0.}}
        course = self.course | {"offering_status": "bookstore-listed/registrar-unverified"}
        record = batch_record(course, self.taxonomy, answer, "jev-test")
        self.assertEqual(record["primary_academic_area"], "computing")
        self.assertTrue(record["identity_warning"])
        self.assertFalse(record["human_reviewed"])
        record = batch_record(self.course, self.taxonomy, answer | {"confidence": .5}, "jev-test")
        self.assertEqual(record["primary_academic_area"], "other-academic-subject")

    def test_batch_retains_rounded_probabilities_and_rejects_large_error(self):
        answer = {"type": "choice", "choice": "computing", "confidence": .95,
                  "probabilities": {"computing": .98, "unknown": .01}}
        record = batch_record(self.course, self.taxonomy, answer, "jev-test")
        self.assertAlmostEqual(record["probability_sum"], .99)
        self.assertEqual(record["answer"]["probabilities"], answer["probabilities"])
        answer["probabilities"]["computing"] = .5
        with self.assertRaises(ValueError):
            batch_record(self.course, self.taxonomy, answer, "jev-test")

    def test_batch_retains_choice_distribution_conflict_without_accepting_it(self):
        taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing"},
                                      {"id": "psychology", "label": "Psychology"}]}
        answer = {"type": "choice", "choice": "computing", "confidence": .99,
                  "probabilities": {"computing": .49, "psychology": .5, "unknown": .01}}
        original = copy.deepcopy(answer)
        for threshold in [.95, .1]:
            record = batch_record(self.course, taxonomy, answer, "jev-test", threshold=threshold)
            self.assertEqual(record["answer"], original)
            self.assertEqual(answer, original)
            self.assertEqual(record["classification_status"], "needs-review")
            self.assertEqual(record["primary_academic_area"], "other-academic-subject")
            self.assertEqual(record["review_reasons"], ["choice-distribution-conflict"])
            self.assertFalse(record["human_reviewed"])


if __name__ == "__main__":
    unittest.main()
