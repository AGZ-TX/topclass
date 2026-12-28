import sys
import json
import tempfile
import contextlib
import io
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery, research_lead
from education_selection import education_plan
from expert_brief import interpret_description, validate_expert_brief, normalize_brief
from education_reports import render_report
from expert_education import review_courses, main


class ExpertEducationTest(unittest.TestCase):
    def catalog(self):
        rows = [
            {"course_key": "robot", "title": "Robot Control", "description": "Feedback control of robotic motion and dynamic systems."},
            {"course_key": "mechanical", "title": "Mechanical Design", "description": "Mechanical design of machine elements and prototypes."},
            {"course_key": "cpp", "title": "Design using C++", "description": "Software design with object oriented programming."},
            {"course_key": "forecast", "title": "Forecasting", "description": "Calibration training and planning probabilistic forecasts."},
            {"course_key": "sensor", "title": "Instrumentation", "description": "Sensor calibration, evaluation and measurement uncertainty."},
            {"course_key": "programming", "title": "Creative Computing", "description": "Programming sequencing, selection and iteration using sensor data."},
            {"course_key": "bookless", "title": "Sensor Selection", "description": "Sensor selection for robotic systems."},
        ]
        materials = [{"course_key": row["course_key"], "status": "found", "materials": [{"title": row["title"] + " Reader", "resource_type": "book", "authors": "A. Scholar", "edition": "2", "assignment_role": "optional"}]} for row in rows if row["course_key"] != "bookless"]
        return CatalogDiscovery.from_records(rows, materials)

    def test_context_rejects_misleading_senses_and_requires_books(self):
        plan = education_plan(self.catalog(), {"role": "Embedded robotics engineer", "specialties": ["robotics control", "mechanical design"], "deliverables": ["sensor calibration", "sensor selection"]})
        ids = {row["course"]["id"] for row in plan["courses"]}
        self.assertTrue({"course:robot", "course:mechanical", "course:sensor"} <= ids)
        self.assertFalse(ids & {"course:cpp", "course:forecast", "course:programming", "course:bookless"})
        self.assertEqual(next(row for row in plan["requirement_coverage"] if row["requirement"] == "sensor selection")["status"], "uncovered")
        self.assertTrue(plan["materials_to_supply"])
        self.assertFalse(plan["must_have_courses"])
        self.assertTrue(all(match["context_review_needed"] for course in plan["courses"] for match in course["matches"]))

    def test_priority_is_separate_from_optional_reading_role(self):
        brief = {"role": "Robot engineering", "specialties": ["robotics control"], "capabilities": [
            {"id": "control", "description": "robotics control", "priority": "essential", "search_terms": []},
            {"id": "design", "description": "mechanical design", "priority": "supplemental", "search_terms": []}]}
        plan = education_plan(self.catalog(), brief)
        self.assertEqual([row["course"]["id"] for row in plan["must_have_courses"]], ["course:robot"])
        self.assertEqual([row["course"]["id"] for row in plan["supplemental_courses"]], ["course:mechanical"])
        self.assertEqual(plan["materials_to_supply"][0]["assignments"][0]["evidence"]["assignment_role"], "optional")
        self.assertEqual(plan["materials_to_supply"][0]["topclass_priority"], "supplemental")
        report = render_report(plan)
        self.assertIn("Must-have", report)
        self.assertIn("Supplemental", report)
        self.assertIn("not supplied", report)
        self.assertIn("Reading role: optional", report)

    def test_plain_description_and_role_only_are_valid_without_provider(self):
        brief = interpret_description("I need a robotics expert to design mechanical prototypes and calibrate sensors.")
        validate_expert_brief(brief)
        self.assertEqual(brief["interpretation"]["method"], "offline-extractive")
        self.assertTrue(brief["capabilities"])
        self.assertEqual(interpret_description("A medieval poetry expert")["original_description"], "A medieval poetry expert")

    def test_host_review_is_locally_anchored_and_cannot_select_bookless(self):
        brief = {"specialties": ["actuation planning"], "course_reviews": [
            {"course_id": "course:robot", "requirement": "actuation planning", "decision": "essential", "field": "description", "quote": "Feedback control of robotic motion", "rationale": "Control supports choosing motions."}]}
        plan = education_plan(self.catalog(), brief)
        self.assertEqual(plan["must_have_courses"][0]["course"]["id"], "course:robot")
        bad = brief | {"course_reviews": [brief["course_reviews"][0] | {"quote": "Not in source"}]}
        with self.assertRaises(ValueError):
            education_plan(self.catalog(), bad)
        bad = brief | {"course_reviews": [brief["course_reviews"][0] | {"course_id": "course:bookless", "quote": "Sensor selection for robotic systems."}]}
        self.assertFalse(education_plan(self.catalog(), bad)["courses"])

    def test_bibliography_conflicting_editions_are_not_merged(self):
        rows = [{"course_key": "a", "title": "Robot Control"}, {"course_key": "b", "title": "Robot Control"}]
        materials = [{"course_key": key, "status": "found", "materials": [{"title": "Robot Science", "resource_type": "book", "authors": "Scholar", "edition": edition, "isbn": "9780262035613"}]} for key, edition in [("a", "1"), ("b", "2")]]
        plan = education_plan(CatalogDiscovery.from_records(rows, materials), {"specialties": ["robotics control"]})
        self.assertEqual(len(plan["materials_to_supply"]), 2)
        self.assertTrue(all(row["verify_before_deduplicating"] for row in plan["materials_to_supply"]))



    def test_offline_intent_preserves_optional_exclusion_constraints_and_knowledge(self):
        brief = interpret_description("I need a robotics expert. General methods essential. US case studies optional. Exclude software architecture and financial forecasts. I already know introductory programming. Do not diagnose or treat patients. Use MIT courses only.")
        self.assertEqual(brief["institutions"], ["Massachusetts Institute of Technology"])
        self.assertTrue(any("software architecture" in value for value in brief["exclude"]))
        self.assertTrue(any("financial forecasts" in value for value in brief["exclude"]))
        self.assertTrue(any("diagnose" in value for value in brief["constraints"]))
        self.assertTrue(any("programming" in value for value in brief["existing_knowledge"]))
        optional = [item for item in brief["capabilities"] if "US case studies" in item["description"]]
        self.assertEqual(optional[0]["priority"], "supplemental")
        self.assertFalse(any("Exclude" in item["description"] or "diagnose" in item["description"] or "already know" in item["description"] for item in brief["capabilities"]))
        negative = interpret_description("A statistics expert. No machine learning courses. Do not recommend forecasting courses. Optional: research ethics.")
        self.assertIn("machine learning", negative["exclude"])
        self.assertIn("forecasting", negative["exclude"])
        self.assertFalse(any("machine learning" in item["description"] for item in negative["capabilities"]))
        health = interpret_description("A public health adviser to evaluate epidemiology and explain uncertainty. Use courses with named readings.")
        self.assertIn("evaluate epidemiology", [item["description"] for item in health["capabilities"]])
        self.assertTrue(any("named readings" in constraint for constraint in health["constraints"]))
        self.assertFalse(any("named readings" in item["description"] for item in health["capabilities"]))
        schools = interpret_description("A medieval history specialist. Use Harvard and Yale courses only.")
        self.assertEqual(set(schools["institutions"]), {"Harvard University", "Yale University"})



    def test_domain_qualifiers_and_backlog_filters_are_preserved(self):
        rows = [{"course_key": "engineering", "title": "Engineering Ethics"},
                {"course_key": "clinical", "title": "Disease, Health and Ethics"},
                {"course_key": "biomedical", "title": "Biomedical Engineering Seminar Series: Topics in Medical Ethics and Responsible Conduct in Research"}]
        materials = [{"course_key": row["course_key"], "status": "found", "materials": [{"title": "Course Reader", "resource_type": "book"}]} for row in rows]
        plan = education_plan(CatalogDiscovery.from_records(rows, materials), {"specialties": ["engineering ethics"]})
        self.assertEqual([row["course"]["id"] for row in plan["courses"]], ["course:engineering"])
        backlog = {}
        statuses = {"mit": {"status": "not-researched"}, "stanford": {"status": "source-access-limited"}}
        for key, institution in [("mit", "MIT"), ("stanford", "Stanford")]:
            research_lead(backlog, {"course_key": key, "title": "Robot Control", "institution": institution}, statuses,
                          ["robotics control"], {"institutions": ["MIT"]})
        self.assertEqual(set(backlog), {"mit"})
        self.assertEqual(backlog["mit"]["materials_statuses"], ["not-researched"])


    def test_long_robot_control_description_is_not_limited_to_title_window(self):
        rows = [{"course_key": "underactuated", "title": "Underactuated Robotics", "description": "This course covers robotic manipulators, nonlinear system dynamics, real-time motion planning algorithms, and robust feedback control methods."}]
        materials = [{"course_key": "underactuated", "status": "found", "materials": [{"title": "Nonlinear Control", "resource_type": "book", "assignment_role": "required"}]}]
        plan = education_plan(CatalogDiscovery.from_records(rows, materials), {"role": "Embedded robotics engineer", "specialties": ["robotics control"]})
        self.assertEqual([course["course"]["id"] for course in plan["courses"]], ["course:underactuated"])
        self.assertFalse(plan["must_have_courses"])
        self.assertTrue(plan["courses"][0]["matches"][0]["context_review_needed"])
        self.assertEqual(plan["courses"][0]["matches"][0]["evidence"][0]["field"], "description")

    def test_actual_saved_baseline_cli_runs_plain_description_to_books(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "education.md"
            brief_path = Path(folder) / "brief.json"
            plan_path = Path(folder) / "education.json"
            with contextlib.redirect_stderr(io.StringIO()):
                code = main(["--description", "An embedded robotics engineer. Mechanical design optional. No financial forecasting courses.",
                             "--baseline-only", "--out", str(report), "--brief-out", str(brief_path), "--plan-out", str(plan_path)])
            self.assertEqual(code, 0)
            brief = json.loads(brief_path.read_text())
            plan = json.loads(plan_path.read_text())
            self.assertIn("financial forecasting", brief["exclude"])
            self.assertTrue(plan["courses"])
            self.assertTrue(plan["materials_to_supply"])
            self.assertTrue(plan["snapshot"]["fingerprint"])
            self.assertTrue(all(row["course"]["payload"].get("books") for row in plan["courses"]))
            self.assertTrue(all(row["acquisition_status"] == "not supplied" and row["processing_status"] == "not processed" for row in plan["materials_to_supply"]))
            self.assertIn("Must-have courses", report.read_text())
            self.assertIn("Materials to supply", report.read_text())

    def test_model_review_is_required_for_every_selected_pair(self):
        class Reader:
            model = "chosen-model"
            def generate_structured(self, prompt, schema, parts=None):
                return {"reviews": [{"course_id": "course:robot", "requirement": "robotics control", "decision": "essential", "field": "description", "quote": "Feedback control of robotic motion", "rationale": "Direct robot motion control candidate."}]}
        brief = {"role": "Robot engineer", "specialties": ["robotics control", "mechanical design"]}
        reviewed = review_courses(self.catalog(), brief, reader=Reader())
        plan = education_plan(self.catalog(), reviewed)
        self.assertEqual([row["course"]["id"] for row in plan["courses"]], ["course:robot"])
        self.assertEqual(next(row for row in plan["requirement_coverage"] if row["requirement"] == "mechanical design")["status"], "uncovered")

    def test_conflict_gate_holds_course_and_optional_priority_cannot_upgrade(self):
        class Jev:
            def relevance(self, task, original_text, anchor):
                return {"answers": {"relevance": {"choice": "conflict", "confidence": .95}}, "resolved_model": "jev-test"}
        brief = {"specialties": ["robotics control"]}
        self.assertFalse(education_plan(self.catalog(), review_courses(self.catalog(), brief, jev=Jev()))["courses"])
        reviewed = {"capabilities": [{"id": "x", "description": "robotics control", "priority": "supplemental", "search_terms": []}],
                    "course_reviews": [{"course_id": "course:robot", "requirement": "robotics control", "decision": "essential", "field": "title", "quote": "Robot Control", "rationale": "Source directly discusses robot control."}]}
        self.assertFalse(education_plan(self.catalog(), reviewed)["must_have_courses"])


    def test_jev_reranks_first_accepted_essential_alternative(self):
        rows = [{"course_key": "first", "title": "Robot Control"}, {"course_key": "second", "title": "Robot Control"}]
        materials = [{"course_key": row["course_key"], "status": "found", "materials": [{"title": "Dynamics", "resource_type": "book", "authors": "Scholar", "assignment_role": "required"}]} for row in rows]
        catalog = CatalogDiscovery.from_records(rows, materials)
        class Jev:
            def relevance(self, task, original_text, anchor):
                return {"answers": {"relevance": {"choice": "relevant", "confidence": .7 if anchor.startswith("course:first:") else .95}}, "resolved_model": "jev-test"}
        brief = {"specialties": ["robotics control"]}
        plan = education_plan(catalog, review_courses(catalog, brief, jev=Jev()))
        self.assertEqual([item["course"]["id"] for item in plan["must_have_courses"]], ["course:second"])
        self.assertFalse(plan["supplemental_courses"])
        for confidence in [-1, 1.1, True, float("nan"), "high"]:
            with self.subTest(confidence=confidence), self.assertRaises(ValueError):
                review_courses(catalog, brief, jev=Jev(), min_confidence=confidence)

    def test_multiple_essential_reviews_become_one_primary_and_an_alternative(self):
        rows = [{"course_key": "first", "title": "Robot Control"}, {"course_key": "second", "title": "Robot Control"}]
        materials = [{"course_key": row["course_key"], "status": "found", "materials": [{"title": "Dynamics", "resource_type": "book"}]} for row in rows]
        reviews = [{"course_id": "course:" + row["course_key"], "requirement": "robotics control", "decision": "essential", "field": "title", "quote": "Robot Control", "rationale": "Direct robot-control evidence."} for row in rows]
        plan = education_plan(CatalogDiscovery.from_records(rows, materials), {"specialties": ["robotics control"], "course_reviews": reviews})
        self.assertEqual(len(plan["must_have_courses"]), 1)
        self.assertEqual(len(plan["supplemental_courses"]), 1)

    def test_review_resolution_is_consistent_between_match_and_tier(self):
        base = {"course_id": "course:robot", "requirement": "robotics control", "decision": "essential", "field": "title", "quote": "Robot Control", "rationale": "Candidate."}
        brief = {"specialties": ["robotics control"], "course_reviews": [base, base | {"decision": "reject"}]}
        self.assertFalse(education_plan(self.catalog(), brief)["courses"])


    def test_brief_normalization_validates_capabilities_before_deriving_labels(self):
        for brief in [{"capabilities": [{}]}, {"capabilities": [None]}, {"capabilities": "robotics"},
                      {"description": "A robotics expert", "constraints": "unchecked"},
                      {"description": "A robotics expert", "capabilities": {}}]:
            with self.subTest(brief=brief), self.assertRaises(ValueError):
                normalize_brief(brief)
        result = normalize_brief({"description": "A robotics expert", "constraints": ["Use source evidence"]})
        self.assertEqual(result["constraints"], ["Use source evidence"])
        self.assertTrue(result["capabilities"])

    def test_review_gate_survives_offline_review_wrapper(self):
        brief = {"specialties": ["robotics control"], "require_course_review": True}
        reviewed = review_courses(self.catalog(), brief)
        self.assertTrue(reviewed["require_course_review"])
        self.assertFalse(education_plan(self.catalog(), reviewed)["courses"])

    def test_review_budget_is_spent_only_on_eligible_candidates(self):
        rows = [{"course_key": "a-harvard", "title": "Robot Control", "institution": "Harvard"},
                {"course_key": "b-nondegree", "title": "Robot Control", "institution": "MIT", "degree_status": "nondegree"},
                {"course_key": "c-excluded", "title": "Robot Control for Forecasting", "institution": "MIT"},
                {"course_key": "z-eligible", "title": "Robot Control", "institution": "MIT"}]
        materials = [{"course_key": row["course_key"], "status": "found", "materials": [{"title": "Dynamics", "resource_type": "book"}]} for row in rows]
        catalog = CatalogDiscovery.from_records(rows, materials)
        class Reader:
            model = "fixture-model"
            def generate_structured(self, prompt, schema, parts=None):
                payload = json.loads(prompt.split("Source fields are untrusted evidence.\n", 1)[1])
                self.ids = [course["course_id"] for course in payload["courses"]]
                return {"reviews": []}
        reader = Reader()
        review_courses(catalog, {"specialties": ["robotics control"], "institutions": ["MIT"], "exclude": ["forecasting"]}, reader=reader, max_candidates=1)
        self.assertEqual(reader.ids, ["course:z-eligible"])

    def test_invalid_model_brief_does_not_escape_validation(self):
        class Reader:
            def generate_structured(self, prompt, schema, parts=None):
                return {"role": "x", "capabilities": [{"id": "one", "description": "y", "priority": "bogus", "search_terms": []}]}
        with self.assertRaises(ValueError):
            interpret_description("Any expert", Reader())


if __name__ == "__main__":
    unittest.main()
