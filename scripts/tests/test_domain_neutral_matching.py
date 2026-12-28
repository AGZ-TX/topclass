import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery
from education_selection import education_plan, expanded_query, match_requirement, tokens


class DomainNeutralMatchingTests(unittest.TestCase):
    def test_action_morphology_aligns_without_subject_synonyms(self):
        groups = [
            ("evaluation", ["evaluate", "evaluates", "evaluating", "evaluated", "evaluations"], "evidence"),
            ("explanation", ["explain", "explains", "explaining", "explained", "explanations"], "uncertainty"),
            ("interpretation", ["interpret", "interprets", "interpreting", "interpreted", "interpretations"], "statutes"),
            ("assessment", ["assess", "assesses", "assessing", "assessed", "assessments"], "learning"),
            ("analysis", ["analyze", "analyzes", "analyzing", "analyzed", "analyse", "analyses", "analysing", "analysed"], "phonology"),
            ("diagnosis", ["diagnose", "diagnoses", "diagnosing", "diagnosed"], "patients"),
            ("forecast", ["forecasts", "forecasting", "forecasted"], "demand"),
        ]
        for canonical, forms, object_term in groups:
            for form in forms:
                with self.subTest(action=form):
                    self.assertEqual(tokens(form), tokens(canonical))
                    requirement = form + " " + object_term
                    source = canonical + " of " + object_term
                    match = match_requirement(requirement, [("description", source)])
                    self.assertIsNotNone(match)
                    self.assertEqual(match["coverage_fraction"], 1)
                    self.assertIn(canonical, expanded_query(requirement).split())

    def test_normalized_actions_do_not_erase_domain_context(self):
        cases = [
            ("evaluate risk", "Evaluation of risk in financial investments.", "Public health expert"),
            ("interpret evidence", "Interpretation of evidence from chemical experiments.", "Legal specialist"),
            ("assess learning", "Assessment of learning in machine algorithms.", "Classroom teacher"),
            ("forecast demand", "Forecasting demand for financial products.", "Marine logistics specialist"),
        ]
        for requirement, source, role in cases:
            with self.subTest(requirement=requirement):
                match = match_requirement(requirement, [("description", source)], context=role)
                self.assertIsNotNone(match)
                self.assertTrue(match["context_review_needed"])
                self.assertNotEqual(match["support_level"], "direct")

    def test_source_quoted_local_reviews_work_across_fields(self):
        cases = [
            ("patient treatment", "Patient treatment and diagnosis."),
            ("risk communication", "Risk communication for public health."),
            ("statutory interpretation", "Statutory interpretation of legal obligations."),
            ("teaching assessment", "Teaching assessment and formative feedback."),
            ("financial forecasting", "Financial forecasting and uncertainty estimation."),
            ("archival interpretation", "Archival interpretation of historical evidence."),
            ("physical design", "Physical design of integrated circuits."),
            ("sensor calibration", "Sensor calibration using reference measurements."),
            ("phonological analysis", "Phonological analysis of language sound patterns."),
            ("lichenometry dating", "Lichenometry dating and thallus growth measurements."),
        ]
        for requirement, source in cases:
            with self.subTest(requirement=requirement):
                catalog = CatalogDiscovery.from_records([
                    {"course_key": "course", "title": "Source Course", "description": source, "institution": "MIT"}], [
                    {"course_key": "course", "status": "found", "materials": [{"title": "Source Reading", "resource_type": "book", "assignment_role": "optional"}]}])
                brief = {"capabilities": [{"id": "task", "description": requirement, "priority": "essential", "search_terms": []}],
                         "require_course_review": True, "course_reviews": [{"course_id": "course:course", "requirement": requirement,
                         "decision": "essential", "field": "description", "quote": source,
                         "rationale": "The original passage explicitly identifies the requested work."}]}
                plan = education_plan(catalog, brief)
                self.assertEqual(plan["requirement_coverage"][0]["status"], "candidate-match")
                evidence = plan["must_have_courses"][0]["matches"][0]["evidence"]
                self.assertEqual(evidence[0]["text"], source)
                self.assertEqual(plan["materials_to_supply"][0]["topclass_priority"], "supplemental")

    def test_partial_word_overlap_requires_review_without_field_exceptions(self):
        cases = [
            ("clinical diagnosis", "Clinical business analytics."),
            ("digital pedagogy", "Digital circuit manufacturing."),
            ("physical sensor calibration", "Physical chemistry."),
            ("financial forecasting", "Financial litigation."),
            ("archival interpretation", "Archival storage hardware."),
            ("xylometry fracture mapping", "Fracture mechanics."),
        ]
        for requirement, source in cases:
            with self.subTest(requirement=requirement):
                self.assertIsNone(match_requirement(requirement, [("description", source)]))
                match = match_requirement(requirement, [("description", source)], allow_single_term=True)
                self.assertIsNotNone(match)
                self.assertTrue(match["relation_review_needed"])
                self.assertTrue(match["context_review_needed"])
                self.assertLess(match["coverage_fraction"], 1)

    def test_source_backed_tasks_across_fields(self):
        cases = [
            ("patient treatment", "Patient treatment and diagnosis."),
            ("risk communication", "Risk communication for public health."),
            ("statutory interpretation", "Statutory interpretation of contracts and legal remedies."),
            ("teaching assessment", "Teaching assessment and methods for formative feedback."),
            ("financial forecasting", "Financial forecasting using time series and uncertainty."),
            ("archival interpretation", "Archival interpretation and analysis of historical evidence."),
            ("physical design", "Physical design of integrated circuits."),
            ("sensor calibration", "Sensor calibration with reference measurements."),
            ("phonological analysis", "Phonological analysis of language sound patterns."),
            ("lichenometry dating", "Lichenometry dating and measurement of thallus growth."),
        ]
        for requirement, source in cases:
            with self.subTest(requirement=requirement):
                match = match_requirement(requirement, [("description", source)])
                self.assertIsNotNone(match)
                self.assertEqual(match["coverage_fraction"], 1)
                self.assertEqual(match["evidence"][0]["text"], source)

    def test_retrieval_aliases_do_not_close_work_gaps_across_fields(self):
        cases = [
            ("patient diagnosis", "clinical", "Clinical research methods."),
            ("statutory interpretation", "contracts", "Contracts and legal obligations."),
            ("teaching assessment", "learning", "Learning theory and cognitive development."),
            ("financial forecasting", "statistics", "Statistics and quantitative methods."),
            ("archival interpretation", "history", "History of medieval institutions."),
            ("choose materials", "materials", "Materials testing and characterization."),
            ("sensor calibration", "measurement", "Measurement uncertainty and instrumentation."),
            ("phonological analysis", "language", "Language acquisition and development."),
            ("lichenometry dating", "lichen", "Lichen ecology and growth patterns."),
        ]
        for requirement, alias, source in cases:
            with self.subTest(requirement=requirement):
                match = match_requirement(requirement, [("description", source)], search_terms=[alias])
                self.assertIsNotNone(match)
                self.assertLess(match["coverage_fraction"], 1)
                self.assertTrue(match["missing_terms"])

    def test_single_topic_context_mismatch_stays_reviewable(self):
        for requirement, role, source in [
            ("calibration", "Marine instrumentation specialist", "Calibration of probability forecasts."),
            ("interpretation", "Legal expert", "Interpretation of musical scores."),
            ("assessment", "Teaching specialist", "Assessment of financial returns."),
            ("phonology", "Linguistics specialist", "Phonology and sound systems."),
        ]:
            with self.subTest(requirement=requirement):
                match = match_requirement(requirement, [("description", source)], context=role)
                self.assertIsNotNone(match)
                self.assertTrue(match["context_review_needed"])
                self.assertNotEqual(match["support_level"], "direct")

    def test_object_foundations_remain_review_candidates_for_actions(self):
        for requirement, source in [
            ("choose materials", "Materials testing and characterization."),
            ("choose sensors and actuators", "Sensor architectures and signal conditioning."),
            ("select treatment", "Treatment outcomes and patient safety."),
        ]:
            with self.subTest(requirement=requirement):
                match = match_requirement(requirement, [("description", source)], allow_single_term=True)
                self.assertIsNotNone(match)
                self.assertLess(match["coverage_fraction"], 1)
                self.assertIn("selection", match["missing_terms"])

    def test_alias_cannot_bypass_original_action_relationship(self):
        source = "Programming sequencing, selection and iteration using sensor data."
        self.assertIsNone(match_requirement("sensor selection", [("description", source)], search_terms=["sensor"]))

    def test_unrelated_action_and_object_do_not_gain_direct_coverage(self):
        for requirement, source in [
            ("sensor selection", "Programming sequencing, selection and iteration using sensor data."),
            ("material selection", "Document selection and publication processes using material archives."),
        ]:
            with self.subTest(requirement=requirement):
                self.assertIsNone(match_requirement(requirement, [("description", source)]))
                match = match_requirement(requirement, [("description", source)], allow_single_term=True)
                self.assertIsNotNone(match)
                self.assertTrue(match["context_review_needed"])
                self.assertNotEqual(match["support_level"], "direct")


if __name__ == "__main__":
    unittest.main()
