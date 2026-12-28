from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jev_course_classification import course_state, state_fingerprint
from jev_refine_courses import (FIELD_BOUNDARIES, REFINEMENT_VERSION, classify_refinement_batch,
                               refinement_record, refinement_request, revalidate_refinement)


class JevRefineCoursesTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {"version": "example-1", "academic_areas": [
            {"id": "computing-data-information", "label": "Computing"},
            {"id": "engineering-applied-technology", "label": "Engineering"}],
            "expertise_domains": [{"id": "robotics-controls", "label": "Robotics and controls"},
                                  {"id": "security-privacy", "label": "Security and privacy"}]}
        self.course = {"course_key": "example:1", "title": "Robot motion planning", "code": "CS1",
                       "description": "Robotics, motion planning and feedback control."}

    def answer(self, choice, identifiers, confidence=.99):
        return {"type": "choice", "choice": choice, "confidence": confidence,
                "probabilities": {key: float(key == choice) for key in [*identifiers, "unknown"]}}

    def field_answer(self, choice="computing-data-information", confidence=.99):
        return self.answer(choice, [row["id"] for row in self.taxonomy["academic_areas"]], confidence)

    def specialty_answer(self, choice="robotics-controls", confidence=.99):
        return self.answer(choice, [row["id"] for row in self.taxonomy["expertise_domains"]], confidence)

    def record(self):
        return refinement_record(self.course, self.taxonomy, self.field_answer(), self.specialty_answer(), "jev-test")

    def test_each_question_contains_only_its_own_course_metadata(self):
        other = self.course | {"course_key": "example:2", "title": "Computer security"}
        request = refinement_request([self.course, other], self.taxonomy)
        self.assertNotIn("course", request["state"])
        self.assertNotIn("Robot motion planning", str(request["state"]))
        for index, course in enumerate([self.course, other]):
            for kind in ["field", "specialty"]:
                self.assertEqual(request["questions"][f"course_{index}_{kind}"]["instructions"]["course"], course_state(course))

    def test_request_excludes_books_credentials_and_stale_labels(self):
        course = self.course | {"materials": [{"title": "Book"}], "api_key": "not-a-key",
                               "primary_academic_area": "wrong", "expertise_tags": ["wrong"]}
        request = refinement_request([course], self.taxonomy)
        metadata = request["questions"]["course_0_specialty"]["instructions"]["course"]
        self.assertEqual(metadata, course_state(self.course))

    def test_boundaries_address_economics_linguistics_biology_and_program_labels(self):
        for area, phrase in [("business-economics-management", "Economics belongs here"),
                             ("humanities-history-languages", "linguistic analysis"),
                             ("natural-physical-sciences", "Basic biology"),
                             ("health-medicine", "Basic science without a clinical"),
                             ("education-learning", "general program label alone"),
                             ("law-policy-governance", "AI law is law"),
                             ("philosophy-religion-ethics", "Bioethics is ethics")]:
            with self.subTest(area=area):
                self.assertIn(phrase, FIELD_BOUNDARIES[area])
        self.assertEqual(refinement_request([self.course], self.taxonomy)["state"]["field_boundaries"], FIELD_BOUNDARIES)

    def test_specialty_is_independent_of_unknown_or_low_confidence_field(self):
        for field in [self.field_answer("unknown"), self.field_answer(confidence=.5)]:
            record = refinement_record(self.course, self.taxonomy, field, self.specialty_answer(), "jev-test")
            self.assertEqual(record["primary_academic_area"], "other-academic-subject")
            self.assertEqual(record["classification_status"], "needs-review")
            self.assertEqual(record["primary_specialty"], "robotics-controls")
            self.assertEqual(record["specialty_status"], "candidate")
            self.assertFalse(record["human_reviewed"])

    def test_invalid_field_does_not_discard_valid_specialty_or_identity_warning(self):
        course = self.course | {"offering_status": "bookstore-listed/registrar-unverified"}
        record = refinement_record(course, self.taxonomy, None, self.specialty_answer(), "jev-test")
        self.assertEqual(record["status"], "invalid-answer")
        self.assertEqual(record["primary_specialty"], "robotics-controls")
        self.assertTrue(record["identity_warning"])

    def test_invalid_specialty_does_not_discard_valid_field(self):
        record = refinement_record(self.course, self.taxonomy, self.field_answer(), None, "jev-test")
        self.assertEqual(record["classification_status"], "candidate")
        self.assertEqual(record["primary_academic_area"], "computing-data-information")
        self.assertEqual(record["specialty_status"], "invalid-answer")
        self.assertIsNone(record["primary_specialty"])

    def test_specialty_conflict_retains_raw_answer_but_cannot_be_accepted(self):
        specialty = self.specialty_answer()
        specialty["probabilities"] = {"robotics-controls": .49, "security-privacy": .5, "unknown": .01}
        record = refinement_record(self.course, self.taxonomy, self.field_answer(), specialty, "jev-test")
        self.assertEqual(record["specialty_answer"], specialty)
        self.assertIsNone(record["primary_specialty"])
        self.assertEqual(record["specialty_status"], "needs-review")
        self.assertEqual(record["specialty_review_reasons"], ["choice-distribution-conflict"])

    def test_missing_and_unknown_specialties_stay_unresolved(self):
        for specialty in [None, self.specialty_answer("unknown"), self.specialty_answer(confidence=.5)]:
            record = refinement_record(self.course, self.taxonomy, self.field_answer(), specialty, "jev-test")
            self.assertIsNone(record["primary_specialty"])

    def test_records_bind_to_source_taxonomy_and_rubric(self):
        record = self.record()
        self.assertEqual(record["state_fingerprint"], state_fingerprint(course_state(self.course)))
        self.assertEqual(record["taxonomy_fingerprint"], state_fingerprint(self.taxonomy))
        self.assertEqual(record["rubric_fingerprint"], state_fingerprint(FIELD_BOUNDARIES))
        self.assertEqual(record["question_version"], REFINEMENT_VERSION)

    def test_unchanged_record_revalidates_without_losing_raw_answers(self):
        record = self.record()
        checked = revalidate_refinement(record, self.course, self.taxonomy)
        self.assertEqual(checked["answer"], record["answer"])
        self.assertEqual(checked["specialty_answer"], record["specialty_answer"])
        self.assertEqual(checked["classification_status"], "candidate")

    def assert_stale(self, record, course=None, taxonomy=None):
        checked = revalidate_refinement(record, course or self.course, taxonomy or self.taxonomy)
        self.assertEqual(checked["classification_status"], "needs-review")
        self.assertEqual(checked["primary_academic_area"], "other-academic-subject")
        self.assertIsNone(checked["primary_specialty"])

    def test_changed_rubric_invalidates_cached_acceptance(self):
        record = self.record()
        with mock.patch.dict(FIELD_BOUNDARIES, {"computing-data-information": "Changed field policy"}):
            self.assert_stale(record)

    def test_changed_source_identity_taxonomy_or_version_invalidates_cached_acceptance(self):
        record = self.record()
        for course in [self.course | {"title": "Clinical medicine"}, self.course | {"course_key": "example:other"}]:
            with self.subTest(course=course):
                self.assert_stale(record, course=course)
        self.assert_stale(record, taxonomy=self.taxonomy | {"version": "changed"})
        self.assert_stale(record | {"question_version": "previous-policy"})

    def test_malformed_course_answer_does_not_poison_other_course(self):
        other = self.course | {"course_key": "example:2"}
        runtime = mock.Mock()
        runtime.request.return_value = {"model": "jev-test", "answers": {
            "course_0_field": None, "course_0_specialty": None,
            "course_1_field": self.field_answer(), "course_1_specialty": self.specialty_answer()}}
        records = classify_refinement_batch(runtime, [self.course, other], self.taxonomy, "jev-test")
        self.assertEqual(records[0]["classification_status"], "needs-review")
        self.assertEqual(records[1]["classification_status"], "candidate")
        self.assertEqual(records[1]["specialty_status"], "candidate")
        self.assertEqual(runtime.request.call_args.kwargs["cache_version"], REFINEMENT_VERSION)

    def test_response_with_missing_question_is_not_fabricated(self):
        runtime = mock.Mock()
        runtime.request.return_value = {"model": "jev-test", "answers": {"course_0_field": self.field_answer()}}
        with self.assertRaises(ValueError):
            classify_refinement_batch(runtime, [self.course], self.taxonomy, "jev-test")


if __name__ == "__main__":
    unittest.main()
