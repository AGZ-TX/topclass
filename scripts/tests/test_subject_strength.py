import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from subject_strength import annotate_plan, load_subject_strength, rerank_candidates, strength_evidence, validate_subject_strength


class SubjectStrengthTest(unittest.TestCase):
    def setUp(self):
        self.index = load_subject_strength()

    def candidate(self, school, fit=1):
        return {"node": {"id": school, "payload": {"institution": school}}, "fit": fit, "named_material": True}

    def test_seed_has_provenance_and_verified_ranks(self):
        records = strength_evidence({"institution": "MIT"}, "software development", self.index)["evidence"]
        self.assertEqual(records[0]["rank_band"], {"low": 4, "high": 4, "tied": False})
        self.assertTrue(records[0]["methodology_url"].startswith("https://"))
        self.assertEqual(records[0]["retrieved_on"], "2026-10-01")

    def test_equal_fit_comparable_records_change_order(self):
        items = [self.candidate("Stanford"), self.candidate("MIT")]
        result = rerank_candidates(items, "software development", lambda item: item["fit"], self.index)
        self.assertEqual([item["node"]["id"] for item in result], ["MIT", "Stanford"])
        self.assertEqual(items[0]["node"]["id"], "Stanford")

    def test_fit_and_book_gate_cannot_be_overridden(self):
        items = [self.candidate("Stanford", 2), self.candidate("MIT", 1)]
        self.assertEqual(rerank_candidates(items, "software development", lambda item: item["fit"], self.index), items)
        items[0]["named_material"] = False
        self.assertEqual(rerank_candidates(items, "software development", lambda item: 1, self.index), items)

    def test_unknown_rank_is_unknown_and_preserves_order(self):
        items = [self.candidate("Brown"), self.candidate("Stanford"), self.candidate("MIT")]
        self.assertEqual(strength_evidence({"institution": "Brown"}, "software development", self.index)["status"], "unknown")
        self.assertEqual(rerank_candidates(items, "software development", lambda item: 1, self.index), items)

    def test_cross_provider_year_and_ties_preserve_order(self):
        index = copy.deepcopy(self.index)
        records = [record for record in index["records"] if record["subject_id"] == "computer-science"]
        index["records"] = records
        records[0]["year"] = 2025
        items = [self.candidate("Stanford"), self.candidate("MIT")]
        self.assertEqual(rerank_candidates(items, "software development", lambda item: 1, index), items)
        items = [self.candidate("Stanford"), self.candidate("MIT")]
        self.assertEqual(rerank_candidates(items, "robot control", lambda item: 1, self.index), items)

    def test_mixed_providers_and_overlapping_bands_are_not_averaged(self):
        index = copy.deepcopy(self.index)
        index["records"] = [record for record in index["records"] if record["subject_id"] == "computer-science"]
        index["records"][0]["provider"] = "QS"
        items = [self.candidate("Stanford"), self.candidate("MIT")]
        self.assertEqual(rerank_candidates(items, "programming", lambda item: 1, index), items)
        index = copy.deepcopy(self.index)
        for record in index["records"]:
            if record["subject_id"] == "computer-science" and record["institution"] in {"MIT", "Stanford"}:
                record["rank_band"] = {"low": 4, "high": 8 if record["institution"] == "Stanford" else 6, "tied": False}
        self.assertEqual(rerank_candidates(items, "programming", lambda item: 1, index), items)

    def test_institution_aliases_share_context(self):
        evidence = strength_evidence({"institution": "Massachusetts Institute of Technology"}, "programming", self.index)
        self.assertEqual(evidence["status"], "verified-context")

    def test_ambiguous_subject_and_unmapped_work_do_not_choose_prestige(self):
        for text in ("artificial intelligence for medical diagnosis", "user interface design"):
            self.assertEqual(strength_evidence({"institution": "MIT"}, text, self.index)["status"], "unknown")

    def test_annotation_preserves_selection_and_original(self):
        course = {"course": {"payload": {"institution": "MIT"}}, "matches": [{"requirement": "software development"}], "selection_role": "supplemental"}
        plan = {"courses": [course], "must_have_courses": [], "supplemental_courses": [course]}
        annotated = annotate_plan(plan, self.index)
        self.assertEqual(annotated["courses"][0]["selection_role"], "supplemental")
        self.assertNotIn("school_strength", course)
        self.assertEqual(annotated["courses"][0]["school_strength"][0]["status"], "verified-context")

    def test_validation_rejects_invalid_or_duplicate_evidence(self):
        for field, value in (("rank_band", {"low": 0, "high": 4, "tied": False}), ("source_url", "javascript:alert(1)"), ("year", True), ("review_state", "generated")):
            index = copy.deepcopy(self.index)
            index["records"][0][field] = value
            with self.assertRaises(ValueError):
                validate_subject_strength(index)
        index = copy.deepcopy(self.index)
        index["records"].append(index["records"][0])
        with self.assertRaises(ValueError):
            validate_subject_strength(index)


if __name__ == "__main__":
    unittest.main()
