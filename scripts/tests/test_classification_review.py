import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from classify_courses import bind_merged_fingerprints, classify_course
from classification_review import apply_review, evaluate, read_records, stratified_sample


TAXONOMY = json.loads((Path(__file__).resolve().parents[2] /
                       "data/expansion/expertise-taxonomy-v1.json").read_text())


def candidate(key="mit:1", institution="MIT", department="Computer Science"):
    return classify_course({"course_key": key, "institution": institution,
                            "catalog_department": department,
                            "title": "Unknown Z" if department == "Unmapped Z" else "Software Engineering",
                            "source_urls": ["https://example.edu/course/1"]}, TAXONOMY)


def accepted_review(record):
    return {"course_key": record["course_key"], "source_fingerprint": record["source_fingerprint"],
            "classification_fingerprint": record["classification_fingerprint"],
            "reviewer": "Test reviewer", "rationale": "Synthetic source states the subject.",
            "evidence": [{"source_url": "https://example.edu/course/1", "quote": "Computer Science"}],
            "academic_area_ids": ["computing-data-information"],
            "expertise_tag_ids": ["software-systems"],
            "primary_academic_area": "computing-data-information"}


class ClassificationReviewTests(unittest.TestCase):
    def test_review_preserves_candidates_and_source_evidence(self):
        record = candidate()
        result = apply_review(record, accepted_review(record), TAXONOMY)
        self.assertEqual(result["classification_status"], "reviewed")
        self.assertEqual(result["primary_resolution"], "reviewed")
        self.assertEqual(result["classification_evidence"], record["classification_evidence"])
        self.assertEqual(record["classification_status"], "candidate")
        self.assertIn("candidate_classification", result["classification_review"])

    def test_stale_or_wrong_course_review_fails(self):
        record = candidate()
        for field in ("course_key", "source_fingerprint", "classification_fingerprint"):
            review = accepted_review(record)
            review[field] = "stale"
            with self.subTest(field=field), self.assertRaises(ValueError):
                apply_review(record, review, TAXONOMY)

    def test_explicit_review_fields_are_required(self):
        record = candidate()
        for field in ("reviewer", "rationale", "evidence", "academic_area_ids", "expertise_tag_ids",
                      "primary_academic_area"):
            review = accepted_review(record)
            review.pop(field)
            with self.subTest(field=field), self.assertRaises(ValueError):
                apply_review(record, review, TAXONOMY)

    def test_foreign_source_unknown_label_and_unsupported_quote_fail(self):
        record = candidate()
        invalid = [accepted_review(record) for _ in range(3)]
        invalid[0]["evidence"][0]["source_url"] = "https://other.edu"
        invalid[1]["academic_area_ids"] = ["not-a-label"]
        invalid[2]["evidence"][0]["quote"] = "Made-up competence"
        for review in invalid:
            with self.assertRaises(ValueError):
                apply_review(record, review, TAXONOMY)

    def test_duplicate_review_application_fails(self):
        record = candidate()
        review = accepted_review(record)
        reviewed = apply_review(record, review, TAXONOMY)
        with self.assertRaises(ValueError):
            apply_review(reviewed, review, TAXONOMY)

    def test_quote_cannot_span_artificial_field_separator(self):
        record = candidate()
        review = accepted_review(record)
        review["evidence"][0]["quote"] = "Software Engineering | Computer Science"
        with self.assertRaises(ValueError):
            apply_review(record, review, TAXONOMY)

    def test_merged_source_change_invalidates_prior_review(self):
        record = candidate()
        record["source_records"] = [{"source_fingerprint": "first"}, {"source_fingerprint": "second"}]
        bound = bind_merged_fingerprints(record)
        self.assertEqual(bound, bind_merged_fingerprints(bound))
        review = accepted_review(bound)
        changed = copy.deepcopy(bound)
        changed["source_records"][1]["source_fingerprint"] = "updated-second"
        with self.assertRaises(ValueError):
            apply_review(bind_merged_fingerprints(changed), review, TAXONOMY)

    def test_sample_is_deterministic_and_spans_institutions_and_review_states(self):
        rows = [candidate(f"mit:{n}") for n in range(5)]
        rows += [candidate("yale:1", "Yale", "Unmapped Z")]
        rows += [candidate("yale:2", "Yale", "History")]
        sample = stratified_sample(rows, limit=4, seed="a")
        self.assertEqual(sample, stratified_sample(list(reversed(rows)), limit=4, seed="a"))
        self.assertEqual({row["institution"] for row in sample}, {"MIT", "Yale"})
        self.assertEqual({row["classification_status"] for row in sample}, {"candidate", "needs-review"})
        self.assertTrue(all("review_template" in row for row in sample))

    def test_sample_rejects_duplicate_course_keys_and_bad_limit(self):
        record = candidate()
        with self.assertRaises(ValueError):
            stratified_sample([record, record], limit=2)
        with self.assertRaises(ValueError):
            stratified_sample([record], limit=0)

    def test_record_reader_rejects_nonobject_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.json"
            path.write_text('["not a record"]')
            with self.assertRaises(ValueError):
                read_records(path)

    def test_multilabel_evaluation_counts_false_labels_and_missing_labels(self):
        record = candidate()
        review = accepted_review(record)
        review["academic_area_ids"].append("health-medicine")
        report = evaluate([record], [review], TAXONOMY)
        self.assertEqual(report["academic_areas"]["micro"]["true_positive"], 1)
        self.assertEqual(report["academic_areas"]["micro"]["false_negative"], 1)
        self.assertEqual(report["academic_areas"]["micro"]["recall"], 0.5)
        self.assertEqual(report["institutions"]["MIT"]["reviewed_courses"], 1)
        self.assertEqual(report["reviewed_courses"], 1)
        self.assertEqual(report["unreviewed_courses"], 0)
        self.assertFalse(report["representative_accuracy_established"])

    def test_evaluation_does_not_treat_candidates_as_gold(self):
        report = evaluate([candidate()], [], TAXONOMY)
        self.assertEqual(report["reviewed_courses"], 0)
        self.assertIsNone(report["academic_areas"]["micro"]["precision"])
        self.assertEqual(report["unreviewed_courses"], 1)

    def test_evaluation_rejects_unknown_duplicate_and_stale_reviews(self):
        record = candidate()
        review = accepted_review(record)
        for reviews in ([review, review], [accepted_review(candidate("missing"))]):
            with self.assertRaises(ValueError):
                evaluate([record], reviews, TAXONOMY)
        stale = copy.deepcopy(review)
        stale["source_fingerprint"] = "stale"
        with self.assertRaises(ValueError):
            evaluate([record], [stale], TAXONOMY)


if __name__ == "__main__":
    unittest.main()
