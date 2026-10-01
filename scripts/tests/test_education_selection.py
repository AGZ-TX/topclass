import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph, import_curriculum
from education_selection import contains_phrase, education_plan


class EducationSelectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.graph = Graph(Path(self.temp.name) / "graph.db")

    def tearDown(self):
        self.graph.close()
        self.temp.cleanup()

    def course(self, key, title, description="", books=True, **fields):
        record = {"course_key": key, "title": title, "description": description,
                  "institution": "MIT", "classification_status": "candidate",
                  "source_urls": ["https://example.edu/course"]} | fields
        materials = [{"course_key": key, "status": "found", "materials": [{"title": title + " Readings", "resource_type": "book", "authors": "Test Author", "edition": "1", "assignment_role": "not_stated"}]}] if books else []
        import_curriculum(self.graph, [record], materials, "selection-test-" + key)
        return "course:" + key

    def test_specialties_and_deliverables_have_separate_coverage(self):
        self.course("robot", "Robotics", "Robot control and embedded systems")
        self.course("sensor", "Instrumentation", "Sensor selection and calibration methods")
        plan = education_plan(self.graph, {"specialties": ["robotics control"],
                                          "deliverables": ["sensor selection", "patient treatment"]})
        self.assertEqual({item["course"]["id"] for item in plan["courses"]},
                         {"course:robot", "course:sensor"})
        coverage = {(item["kind"], item["requirement"]): item for item in plan["requirement_coverage"]}
        self.assertEqual(coverage["deliverable", "sensor selection"]["status"], "candidate-match")
        self.assertEqual(coverage["deliverable", "patient treatment"]["status"], "uncovered")

    def test_grounded_matching_ignores_provenance_and_semantic_only(self):
        false_id = self.course("false", "French Poetry", "Verse and literature",
                               source_notes="robotics control", source_urls=["https://robotics.example.edu"])
        false = self.graph.get(false_id) | {"semantic_score": 0.99}
        plan = education_plan(self.graph, {"specialties": ["robotics control"]},
                              semantic_candidates={"robotics control": [false]})
        self.assertFalse(plan["courses"])
        self.assertEqual(plan["requirement_coverage"][0]["status"], "uncovered")

    def test_cross_domain_grounding(self):
        cases = [("medicine", "Clinical Medicine", "Patient treatment and diagnosis", "patient treatment"),
                 ("education", "Instructional Design", "Teaching methods and assessment", "teaching methods"),
                 ("history", "Historical Research", "Archival evidence and historical interpretation", "historical research"),
                 ("law", "Legal Research", "Statutory interpretation and legal writing", "legal writing")]
        for key, title, description, request in cases:
            self.course(key, title, description)
            plan = education_plan(self.graph, {"specialties": [request]})
            self.assertIn("course:" + key, [item["course"]["id"] for item in plan["courses"]])
            evidence = plan["courses"][0]["matches"][0]["evidence"]
            self.assertTrue(all(item["field"] in {"title", "description", "academic_subject", "expertise_tags"}
                                for item in evidence))

    def test_alias_filters_and_exclusions(self):
        self.course("robot", "Robot Control", institution="Massachusetts Institute of Technology")
        plan = education_plan(self.graph, {"specialties": ["robotics"], "institutions": ["MIT"]})
        self.assertEqual(len(plan["courses"]), 1)
        self.assertFalse(education_plan(self.graph, {"specialties": ["robotics"], "exclude": ["robot control"]})["courses"])

    def test_punctuation_only_exclusion_does_not_filter_all_courses(self):
        self.course("robot", "Robot Control")
        self.assertFalse(contains_phrase("Robot Control", "..."))
        plan = education_plan(self.graph, {"specialties": ["robotics"], "exclude": ["..."]})
        self.assertEqual([item["course"]["id"] for item in plan["courses"]], ["course:robot"])

    def test_school_filter_does_not_include_other_parent_university_courses(self):
        self.course("cornell", "Clinical Medicine", institution="Cornell University")
        self.course("weill", "Clinical Medicine", institution="Weill Cornell Medicine")
        school = education_plan(self.graph, {"specialties": ["clinical medicine"],
                                            "institutions": ["Weill Cornell Medicine"]})
        self.assertEqual([item["course"]["id"] for item in school["courses"]], ["course:weill"])
        parent = education_plan(self.graph, {"specialties": ["clinical medicine"], "institutions": ["Cornell"]})
        self.assertEqual(len(parent["courses"]), 2)

    def test_structured_filters_and_unknown_values(self):
        self.course("reviewed", "Robot Control", career="Graduate", classification_status="reviewed",
                    academic_areas=[{"id": "engineering", "label": "Engineering"}])
        self.course("candidate", "Robotics", career="Undergraduate",
                    academic_areas=[{"id": "engineering", "label": "Engineering"}])
        brief = {"specialties": ["robotics"], "academic_areas": ["engineering"],
                 "levels": ["graduate"], "require_reviewed_classifications": True}
        self.assertEqual([item["course"]["id"] for item in education_plan(self.graph, brief)["courses"]],
                         ["course:reviewed"])
        self.assertFalse(education_plan(self.graph, brief | {"academic_areas": ["medicine"]})["courses"])

    def test_constraints_and_unmapped_requirements_are_explicit(self):
        self.course("robot", "Robot Control")
        plan = education_plan(self.graph, {"specialties": ["robotics"], "constraints": ["Must finish in one week"]})
        self.assertEqual(plan["unchecked_constraints"], ["Must finish in one week"])
        self.assertTrue(any(gap.get("gap") == "Prerequisites not mapped" for gap in plan["gaps"]))
        self.assertEqual(plan["courses"][0]["classification_reliability"], "candidate")
        self.assertEqual(plan["catalog_coverage"], "unknown; no complete-university coverage claim")

    def test_optional_materials_do_not_become_required(self):
        cid = self.course("robot", "Robot Control", books=False)
        import_curriculum(self.graph, [], [{"course_key": "robot", "status": "found", "materials": [
            {"title": "Robot Dynamics", "authors": "Example Author", "resource_type": "book",
             "assignment_role": "optional"}]}], "selection-material")
        plan = education_plan(self.graph, {"specialties": ["robotics"]})
        self.assertEqual(plan["materials_to_supply"][0]["assignments"][0]["evidence"]["assignment_role"], "optional")
        self.assertEqual(plan["courses"][0]["course"]["id"], cid)
        self.assertTrue(education_plan(self.graph, {"specialties": ["robotics"],
                                                  "require_material_evidence": True})["courses"])

    def test_bookless_courses_are_never_usable_even_with_old_flag(self):
        self.course("robot", "Robot Control", books=False)
        self.assertFalse(education_plan(self.graph, {"specialties": ["robotics"]})["courses"])
        self.assertFalse(education_plan(self.graph, {"specialties": ["robotics"], "require_material_evidence": False})["courses"])
        self.assertFalse(education_plan(self.graph, {"specialties": ["robotics"],
                                                   "require_material_evidence": True})["courses"])

    def test_weak_matches_do_not_claim_full_coverage(self):
        self.course("robot", "Robot Control")
        plan = education_plan(self.graph, {"specialties": ["robotics sensor calibration"]})
        self.assertEqual(plan["requirement_coverage"][0]["status"], "uncovered")
        self.assertTrue(any(gap.get("requirement") == "robotics sensor calibration" for gap in plan["gaps"]))

    def test_invalid_briefs_and_limits_are_rejected(self):
        good = {"specialties": ["robotics"]}
        invalid = [None, [], {}, good | {"specialties": "robotics"}, good | {"institutions": "MIT"},
                   good | {"deliverables": [None]}, good | {"levels": [""]}, good | {"exclude": [2]},
                   good | {"constraints": "short"}, good | {"require_material_evidence": "yes"},
                   good | {"require_reviewed_classifications": 1}]
        for brief in invalid:
            with self.subTest(brief=brief), self.assertRaises(ValueError):
                education_plan(self.graph, brief)
        for limit in [0, -1, True, 1.5, "3", 21]:
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                education_plan(self.graph, good, per_specialty=limit)

    def test_ranking_is_deterministic_and_source_fit_first(self):
        self.course("z", "Robot Control", "Robot control and calibration")
        self.course("a", "Robot Control", "Robot control and calibration")
        brief = {"specialties": ["robotics control"]}
        first = education_plan(self.graph, brief, per_specialty=1)
        self.assertEqual(first, education_plan(self.graph, brief, per_specialty=1))
        self.assertEqual(first["courses"][0]["course"]["id"], "course:a")

    def test_deliverable_fit_changes_specialty_selection(self):
        self.course("a", "Robot Control", "Control of robot motion")
        self.course("z", "Robot Control", "Robot control and sensor calibration")
        plan = education_plan(self.graph, {"specialties": ["robotics control"],
                                          "deliverables": ["sensor calibration"]}, per_specialty=1)
        self.assertEqual([item["course"]["id"] for item in plan["courses"]], ["course:z"])

    def test_generic_words_alone_do_not_support_a_match(self):
        self.course("poetry", "Poetry Research Methods", "Develop a research plan")
        plan = education_plan(self.graph, {"specialties": ["robotics research plan"]})
        self.assertFalse(plan["courses"])

    def test_source_linked_program_roles_are_preserved(self):
        roles = [{"program": "Robotics MSc", "role": "core", "requirement_group": "Required foundations",
                  "source_url": "https://example.edu/program"}]
        self.course("robot", "Robot Control", prerequisites=["Linear algebra"], program_roles=roles)
        course = education_plan(self.graph, {"specialties": ["robotics"]})["courses"][0]
        self.assertEqual(course["program_core_or_elective"], roles)
        self.assertEqual(course["prerequisites"], ["Linear algebra"])

    def test_machine_labels_do_not_replace_source_content(self):
        self.course("false", "French Poetry", expertise_tags=[{"id": "robotics-controls", "label": "Robotics control"}])
        self.assertFalse(education_plan(self.graph, {"specialties": ["robotics control"]})["courses"])

    def test_machine_labels_cannot_complete_partial_source_fit(self):
        self.course("partial", "Robot Motion", expertise_tags=[{"id": "robotics-controls", "label": "Robotics control"}])
        plan = education_plan(self.graph, {"specialties": ["robotics control"]})
        self.assertEqual(plan["requirement_coverage"][0]["status"], "uncovered")
        self.assertFalse(plan["courses"])

    def test_flat_documented_program_role_and_unverified_program_mentions(self):
        self.course("clinical", "Clinical Medicine", program="Physician Assistant MSc",
                    program_requirement_group="Required SCPEs", degree_role="Required clinical practice",
                    source_url="https://example.edu/program")
        course = education_plan(self.graph, {"specialties": ["clinical medicine"]})["courses"][0]
        self.assertEqual(course["program_core_or_elective"][0]["program_requirement_group"], "Required SCPEs")
        self.course("robot", "Robot Control", program_roles=[{"program": "Robotics MSc", "role": "core",
                                                               "source_url": "https://example.edu/program"}])
        course = education_plan(self.graph, {"specialties": ["robotics"]})["courses"][0]
        self.assertIsInstance(course["program_core_or_elective"], str)

    def test_malformed_semantic_candidates_are_rejected(self):
        for candidates in [[], {"robotics": {}}, {"robotics": [None]},
                           {"robotics": [{"id": "x", "semantic_score": float("nan")}]},
                           {"robotics": [{"id": "x", "semantic_score": True}]}]:
            with self.subTest(candidates=candidates), self.assertRaises(ValueError):
                education_plan(self.graph, {"specialties": ["robotics"]}, semantic_candidates=candidates)

    def test_retired_course_cannot_reenter_through_passed_semantic_candidate(self):
        cid = self.course("robot", "Robot Control")
        with self.graph.db:
            self.graph.node("knowledge:reviewed", "knowledge", "Reviewed knowledge", {"review_state": "reviewed"})
            self.graph.edge(cid, "supports", "knowledge:reviewed", "reviewed", {})
        stale = self.graph.get(cid) | {"semantic_score": 0.99}
        import_curriculum(self.graph, [], [], "selection-test-robot")
        self.assertEqual(self.graph.db.execute("SELECT active FROM catalog_courses WHERE node_id=?", (cid,)).fetchone()[0], 0)
        plan = education_plan(self.graph, {"specialties": ["robotics"]}, semantic_candidates={"robotics": [stale]})
        self.assertFalse(plan["courses"])

    def test_official_subject_field_aliases_are_searchable_and_grounded(self):
        fields = ("academic_subject", "catalog_department", "subject_code", "subject_areas", "college",
                  "subject", "official_subject", "department", "official_department", "official_school")
        for field in fields:
            value = ["Robotics"] if field == "subject_areas" else "Robotics"
            self.course(field, "Introduction", **{field: value})
        plan = education_plan(self.graph, {"specialties": ["robotics"]}, per_specialty=20)
        self.assertEqual({item["course"]["id"] for item in plan["courses"]}, {"course:" + field for field in fields})
        for item in plan["courses"]:
            evidence = item["matches"][0]["evidence"]
            self.assertEqual(evidence[0]["field"], item["course"]["payload"]["course_key"])

    def test_saved_description_variant_is_grounded_without_matching_its_notes(self):
        variant = {"description": "Robot control", "inventory": "synthetic-catalog",
                   "source_urls": ["https://example.edu/robotics"], "notes": "patient diagnosis"}
        self.course("variant", "Introduction", description_variants=[variant])
        plan = education_plan(self.graph, {"specialties": ["robotics control"]})
        self.assertEqual(len(plan["courses"]), 1)
        self.assertEqual(plan["courses"][0]["matches"][0]["evidence"][0]["field"], "description_variants")
        self.assertFalse(education_plan(self.graph, {"specialties": ["patient diagnosis"]})["courses"])


if __name__ == "__main__":
    unittest.main()
