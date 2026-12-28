import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from expert_brief import interpret_description, validate_expert_brief


class ExpertIntentRegressions(unittest.TestCase):
    def test_selection_work_is_separate_from_agent_role(self):
        brief = interpret_description('I need an embedded robotics engineering agent to choose sensors and actuators, design feedback control.')
        descriptions = [row['description'] for row in brief['capabilities']]
        self.assertIn('choose sensors and actuators', descriptions)
        self.assertIn('design feedback control', descriptions)
        self.assertFalse(any('agent to choose' in value for value in descriptions))
        self.assertNotIn('embedded robotics engineering agent', descriptions)
        self.assertEqual(brief['role'], 'embedded robotics engineering agent')

    def test_domain_role_without_work_still_requests_course_candidates(self):
        brief = interpret_description('I need a medieval poetry expert.')
        self.assertEqual(brief['role'], 'medieval poetry expert')
        self.assertEqual(brief['capabilities'][0]['description'], 'medieval poetry expert')

    def test_optional_interest_does_not_replace_the_main_expert_domain(self):
        brief = interpret_description('Public health expert. Medieval history optional.')
        self.assertEqual([(item['description'], item['priority']) for item in brief['capabilities']],
                         [('Public health expert', 'essential'), ('Medieval history', 'supplemental')])

    def capabilities(self, text):
        return interpret_description(text)["capabilities"]

    def test_academic_noun_conjunction_and_preposition_are_preserved(self):
        rows = self.capabilities("I need an expert in probability and statistics, introduction to archaeology, and health policy.")
        descriptions = [row["description"] for row in rows]
        self.assertIn("probability and statistics", descriptions)
        self.assertIn("introduction to archaeology", descriptions)
        self.assertIn("health policy", descriptions)
        self.assertNotIn("statistics", descriptions)

    def test_task_clauses_replace_generic_role_and_keep_scoped_priorities(self):
        rows = self.capabilities("I need an agent to evaluate epidemiology and explain uncertainty, with optional research ethics and history of medicine.")
        self.assertEqual([(row["description"], row["priority"]) for row in rows], [
            ("evaluate epidemiology", "essential"), ("explain uncertainty", "essential"),
            ("research ethics and history of medicine", "supplemental")])

    def test_priority_markers_do_not_make_essential_clause_optional(self):
        rows = self.capabilities("Feedback control essential and mechanical design optional; required: sensor calibration, optional: engineering ethics.")
        self.assertEqual([(row["description"], row["priority"]) for row in rows], [
            ("Feedback control", "essential"), ("mechanical design", "supplemental"),
            ("sensor calibration", "essential"), ("engineering ethics", "supplemental")])

    def test_inline_negative_is_exclusion_not_capability(self):
        brief = interpret_description("An expert in hardware architecture, not software architecture, and optional industrial design.")
        self.assertIn("software architecture", brief["exclude"])
        self.assertNotIn("software architecture", [row["description"] for row in brief["capabilities"]])
        self.assertEqual(brief["capabilities"][-1]["priority"], "supplemental")

    def test_inline_not_without_comma_keeps_positive_and_exclusion(self):
        brief = interpret_description("Hardware architecture not software architecture.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Hardware architecture"])
        self.assertEqual(brief["exclude"], ["software architecture"])

    def test_named_reading_constraint_in_inline_clause_preserves_work(self):
        brief = interpret_description("I need control systems and use only courses with named readings.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["control systems"])
        self.assertTrue(any("named readings" in value for value in brief["constraints"]))

    def test_contradictory_duplicate_keeps_essential_priority(self):
        rows = self.capabilities("Optional: feedback control. Essential: feedback control.")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["priority"], "essential")

    def test_constraints_and_school_list_survive_comma_splitting(self):
        brief = interpret_description("I need control systems, only MIT and Stanford courses, within a $50 budget, and no software architecture.")
        self.assertEqual(len(brief["institutions"]), 2)
        self.assertTrue(any("$50" in row for row in brief["constraints"]))
        self.assertIn("software architecture", brief["exclude"])
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["control systems"])

    def test_optional_comma_list_keeps_priority_until_explicit_essential(self):
        rows = self.capabilities("Essential: feedback control. Optional: engineering ethics, history of technology, required: sensor calibration.")
        self.assertEqual([(row["description"], row["priority"]) for row in rows], [
            ("feedback control", "essential"), ("engineering ethics", "supplemental"),
            ("history of technology", "supplemental"), ("sensor calibration", "essential")])

    def test_inline_constraints_do_not_erase_positive_work(self):
        brief = interpret_description("I need control systems within a $50 budget and already know introductory programming.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["control systems"])
        self.assertTrue(any("$50" in value for value in brief["constraints"]))
        self.assertEqual(brief["existing_knowledge"], ["introductory programming"])

    def test_course_subject_introduction_to_design_remains_whole(self):
        rows = self.capabilities("Introduction to design and systems thinking")
        self.assertEqual([row["description"] for row in rows], ["Introduction to design and systems thinking"])

    def test_school_comma_list_does_not_become_capabilities(self):
        brief = interpret_description("Feedback control. Use only MIT, Stanford and Yale courses.")
        self.assertEqual(len(brief["institutions"]), 3)
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Feedback control"])

    def test_comma_separated_existing_knowledge_never_becomes_new_requirements(self):
        brief = interpret_description("Feedback control. I already know probability, statistics, and linear algebra.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Feedback control"])
        self.assertEqual(brief["existing_knowledge"], ["probability", "statistics", "linear algebra"])

    def test_comma_separated_exclusions_never_become_new_requirements(self):
        brief = interpret_description("Feedback control. Exclude software architecture, forecasting, and finance.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Feedback control"])
        self.assertEqual(brief["exclude"], ["software architecture", "forecasting", "finance"])

    def test_verb_like_nouns_do_not_end_exclusion_list(self):
        brief = interpret_description("Feedback control. Exclude forecasting, finance, design patterns.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Feedback control"])
        self.assertEqual(brief["exclude"], ["forecasting", "finance", "design patterns"])

    def test_verb_like_nouns_do_not_end_existing_knowledge_list(self):
        brief = interpret_description("Feedback control. I already know probability, statistics, design theory.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Feedback control"])
        self.assertEqual(brief["existing_knowledge"], ["probability", "statistics", "design theory"])

    def test_metadata_comma_list_ends_at_explicit_positive_clause(self):
        brief = interpret_description("I already know probability, statistics, required: sensor calibration, optional: engineering ethics. Exclude software architecture, finance, I need to evaluate epidemiology, use MIT courses only.")
        self.assertEqual(brief["existing_knowledge"], ["probability", "statistics"])
        self.assertEqual(brief["exclude"], ["software architecture", "finance"])
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["sensor calibration", "engineering ethics", "evaluate epidemiology"])
        self.assertEqual(brief["institutions"], ["Massachusetts Institute of Technology"])

    def test_metadata_comma_list_ends_at_explicit_role_clause(self):
        brief = interpret_description("Exclude finance, forecasting, I need a control systems expert.")
        self.assertEqual(brief["exclude"], ["finance", "forecasting"])
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["control systems expert"])

    def test_natural_passive_scope_description_preserves_domain_and_priority(self):
        brief = interpret_description("Hardware engineering is essential. Signal processing is optional. Software architecture and financial forecasting are excluded. This agent does not diagnose or treat individuals.")
        self.assertEqual([(row["description"], row["priority"]) for row in brief["capabilities"]], [
            ("Hardware engineering", "essential"), ("Signal processing", "supplemental")])
        self.assertEqual(brief["exclude"], ["Software architecture", "financial forecasting"])
        self.assertIn("This agent does not diagnose or treat individuals", brief["constraints"])

    def test_passive_exclusion_applies_to_whole_comma_list(self):
        brief = interpret_description("Feedback control is essential. Software architecture, finance, and design patterns are out of scope.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Feedback control"])
        self.assertEqual(brief["exclude"], ["Software architecture", "finance", "design patterns"])

    def test_mixed_copula_scopes_keep_compound_subjects(self):
        brief = interpret_description("Probability and statistics are essential and signal processing is optional. Software architecture and finance are excluded.")
        self.assertEqual([(row["description"], row["priority"]) for row in brief["capabilities"]], [
            ("Probability and statistics", "essential"), ("signal processing", "supplemental")])
        self.assertEqual(brief["exclude"], ["Software architecture", "finance"])

    def test_mixed_passive_exclusion_does_not_swallow_positive_requirement(self):
        brief = interpret_description("Hardware engineering is essential and software architecture is excluded.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Hardware engineering"])
        self.assertEqual(brief["exclude"], ["software architecture"])

    def test_mixed_negated_scope_does_not_swallow_positive_requirement(self):
        brief = interpret_description("Software architecture is not excluded and hardware engineering is essential.")
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["hardware engineering"])
        self.assertEqual(brief["exclude"], [])
        self.assertIn("Software architecture is not excluded", brief["constraints"])

    def test_not_excluded_does_not_become_an_exclusion(self):
        brief = interpret_description("Hardware engineering is essential. Software architecture is not excluded.")
        self.assertNotIn("Software architecture", brief["exclude"])
        self.assertEqual([row["description"] for row in brief["capabilities"]], ["Hardware engineering"])
        self.assertIn("Software architecture is not excluded", brief["constraints"])

    def test_structured_duplicate_normalized_description_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate capability description"):
            validate_expert_brief({"capabilities": [
                {"id": "a", "description": "Feedback  control", "priority": "essential"},
                {"id": "b", "description": " feedback CONTROL ", "priority": "supplemental"}]})

    def test_generic_role_alone_requests_concrete_work(self):
        with self.assertRaisesRegex(ValueError, "positive expert capability"):
            interpret_description("I need an agent.")

    def test_invalid_description_and_capability_priority_are_value_errors(self):
        with self.assertRaises(ValueError):
            interpret_description(None)
        with self.assertRaises(ValueError):
            validate_expert_brief({"capabilities": [{"id": "x", "description": "control", "priority": []}]})


if __name__ == "__main__":
    unittest.main()
