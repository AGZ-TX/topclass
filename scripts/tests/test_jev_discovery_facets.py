import copy
import math
import unittest
from unittest.mock import patch

from scripts.jev_discovery_facets import (DISCOVERY_FACETS_VERSION, facet_record, facet_request,
                                         grounded_facets, revalidate_facets)


class JevDiscoveryFacetTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {"version": "test-1", "academic_areas": [
            {"id": "computing-data-information", "label": "Computing"},
            {"id": "engineering-applied-technology", "label": "Engineering"},
            {"id": "humanities-history-languages", "label": "Humanities"}]}
        self.course = {"course_key": "school:CS101", "institution": "Example University", "code": "CS101",
                       "course_code": "CS101", "subject_code": "CS", "title": "Robot motion planning",
                       "description": "Robotics uses computation, feedback control and motion planning.",
                       "source_urls": ["https://example.edu/CS101"]}
        self.readings = [{"title": "Robot Control", "authors": ["A. Author"], "assigned_isbns": ["9780000000002"],
                          "library_candidate_isbns": ["9789999999999"], "citation": "Robot Control, A. Author",
                          "course_key": self.course["course_key"], "source_urls": ["https://example.edu/reading"],
                          "source_year": "2019", "assignment_role": "optional", "source_course_versions": ["2019-20"]}]

    def answer(self, choices, selected, confidence=.99):
        return {"type": "choice", "choice": selected, "confidence": confidence,
                "probabilities": {choice: float(choice == selected) for choice in choices}}

    def response(self, supported=()):
        request = facet_request(self.course, self.readings, self.taxonomy)
        answers = {}
        for key, question in request["questions"].items():
            area, kind = key.rsplit("__", 1)
            if question["type"] == "noul":
                answers[key] = {"type": "noul", "noul": .99 if area in supported and kind == "course_support" else .01}
            else:
                answers[key] = self.answer(question["criteria"], "course_description" if area in supported else "none")
        return {"model": "jev-test", "answers": answers}

    def test_request_contains_one_course_and_no_opaque_code_or_candidate_metadata(self):
        course = self.course | {"api_key": "never-send", "primary_academic_area": "wrong", "expertise_tags": ["wrong"]}
        request = facet_request(course, self.readings, self.taxonomy)
        self.assertNotIn("CS101", str(request))
        self.assertNotIn("never-send", str(request))
        self.assertNotIn("wrong", str(request))
        self.assertEqual(len(request["questions"]), 9)
        self.assertEqual(request["state"]["course"]["title"], self.course["title"])
        self.assertNotIn("9789999999999", str(request))

    def test_multiple_supported_facets_are_accepted_without_primary_label(self):
        supported = ["computing-data-information", "engineering-applied-technology"]
        record = facet_record(self.course, self.readings, self.taxonomy, self.response(supported))
        self.assertEqual(record["supported_academic_area_ids"], sorted(supported))
        self.assertNotIn("primary_academic_area", record)
        self.assertEqual(record["classification_status"], "candidate")
        self.assertFalse(record["human_reviewed"])
        self.assertEqual(record["question_version"], DISCOVERY_FACETS_VERSION)

    def test_revalidation_preserves_source_order_arithmetic_across_python_versions(self):
        self.course["description_variants"] = [{"description": "Robotics and computation"}]
        response = self.response(["computing-data-information"])
        answer = response["answers"]["computing-data-information__anchor"]
        answer["probabilities"] = dict.fromkeys(answer["probabilities"], 0.)
        answer["probabilities"].update({"course_title": .04, "course_description": .36,
                                       "course_description_variant_0": .53, "none": .07})
        record = facet_record(self.course, self.readings, self.taxonomy, response)
        self.assertEqual(record["facet_decisions"][0]["compatible_anchor_probability"], .9299999999999999)
        with patch("scripts.jev_discovery_facets.sum", math.fsum, create=True):
            self.assertEqual(revalidate_facets(record, self.course, self.readings, self.taxonomy), record)
            tampered = copy.deepcopy(record)
            tampered["facet_decisions"][0]["compatible_anchor_probability"] = .93
            with self.assertRaisesRegex(ValueError, "differ from their bound raw answers"):
                revalidate_facets(tampered, self.course, self.readings, self.taxonomy)

    def test_reading_context_is_distinct_from_course_evidence_and_adoption(self):
        response = self.response()
        request = facet_request(self.course, self.readings, self.taxonomy)
        response["answers"]["engineering-applied-technology__reading_support"] = {"type": "noul", "noul": .99}
        response["answers"]["engineering-applied-technology__anchor"] = self.answer(
            request["questions"]["engineering-applied-technology__anchor"]["criteria"], "reading_0_title")
        record = facet_record(self.course, self.readings, self.taxonomy, response)
        facet = record["accepted_facets"][0]
        self.assertEqual(facet["basis"], "reading-context-candidate")
        self.assertEqual(facet["anchor_candidates"][0]["quote"], "Robot Control")
        self.assertEqual(facet["anchor_candidates"][0]["source_year"], "2019")
        self.assertEqual(facet["anchor_candidates"][0]["source_course_versions"], ["2019-20"])
        self.assertFalse(facet["current_adoption_verified"])
        self.assertFalse(facet["task_fit_verified"])

    def test_support_probability_and_compatible_anchor_mass_are_required(self):
        response = self.response(["computing-data-information"])
        response["answers"]["computing-data-information__course_support"]["noul"] = .94
        self.assertEqual(facet_record(self.course, self.readings, self.taxonomy, response)["supported_academic_area_ids"], [])
        response = self.response(["computing-data-information"])
        answer = response["answers"]["computing-data-information__anchor"]
        answer["probabilities"] = {key: 0. for key in answer["probabilities"]}
        answer["probabilities"]["course_description"] = .94
        answer["probabilities"]["none"] = .06
        self.assertEqual(facet_record(self.course, self.readings, self.taxonomy, response)["supported_academic_area_ids"], [])

    def test_support_basis_must_match_selected_anchor(self):
        response = self.response(["engineering-applied-technology"])
        request = facet_request(self.course, self.readings, self.taxonomy)
        response["answers"]["engineering-applied-technology__anchor"] = self.answer(
            request["questions"]["engineering-applied-technology__anchor"]["criteria"], "reading_0_title")
        record = facet_record(self.course, self.readings, self.taxonomy, response)
        self.assertEqual(record["supported_academic_area_ids"], [])
        self.assertIn("support-anchor-basis-conflict", record["facet_decisions"][1]["review_reasons"])

    def test_malformed_facet_does_not_discard_other_accepted_facets(self):
        response = self.response(["computing-data-information", "engineering-applied-technology"])
        response["answers"]["computing-data-information__course_support"] = None
        record = facet_record(self.course, self.readings, self.taxonomy, response)
        self.assertEqual(record["supported_academic_area_ids"], ["engineering-applied-technology"])
        self.assertEqual(record["facet_decisions"][0]["status"], "invalid-answer")

    def test_invalid_support_probabilities_and_fabricated_anchor_ids_are_not_accepted(self):
        response = self.response(["computing-data-information"])
        response["answers"]["computing-data-information__course_support"]["noul"] = float("nan")
        self.assertEqual(facet_record(self.course, self.readings, self.taxonomy, response)["supported_academic_area_ids"], [])
        response = self.response(["computing-data-information"])
        response["answers"]["computing-data-information__anchor"]["choice"] = "invented"
        self.assertEqual(facet_record(self.course, self.readings, self.taxonomy, response)["supported_academic_area_ids"], [])

    def test_generic_princeton_title_and_opaque_codes_are_not_eligible_anchors(self):
        course = {"course_key": "princeton:FRE103", "institution": "Princeton", "code": "FRE103",
                  "course_code": "FRE103", "subject_code": "FRE", "title": "Intensive Beginner's&Intermedi",
                  "school": "Unmapped; eCampus selector subject is not an official school/department assignment",
                  "offering_status": "bookstore-listed/registrar-unverified"}
        request = facet_request(course, [], self.taxonomy)
        self.assertEqual(request["state"]["anchors"], {})
        self.assertNotIn("FRE103", str(request))
        self.assertNotIn("FRE", str(request))
        answers = {key: {"type": "noul", "noul": .01} if question["type"] == "noul" else self.answer(question["criteria"], "none")
                   for key, question in request["questions"].items()}
        record = facet_record(course, [], self.taxonomy, {"model": "jev-test", "answers": answers})
        self.assertEqual(record["supported_academic_area_ids"], [])
        self.assertTrue(record["identity_warning"])

    def test_analytical_methods_without_named_subject_is_not_an_anchor(self):
        course = self.course | {"code": "CHM373", "course_code": "CHM373", "subject_code": "CHM",
                               "title": "Analytical Methods and Experim", "description": ""}
        request = facet_request(course, [], self.taxonomy)
        self.assertEqual(request["state"]["anchors"], {})

    def test_authors_and_isbns_are_context_not_subject_anchors(self):
        request = facet_request(self.course, self.readings, self.taxonomy)
        self.assertFalse(any(anchor["field"] in ["authors", "assigned_isbns"] for anchor in request["state"]["anchors"].values()))
        self.assertEqual(request["state"]["readings"][0]["authors"], ["A. Author"])
        self.assertEqual(request["state"]["readings"][0]["assigned_isbns"], ["9780000000002"])

    def test_stale_source_reading_identity_taxonomy_version_or_rubric_is_rejected(self):
        record = facet_record(self.course, self.readings, self.taxonomy, self.response(["computing-data-information"]))
        for course in [self.course | {"title": "Different subject"}, self.course | {"course_key": "other"}, self.course | {"code": "CS102"}]:
            with self.assertRaises(ValueError):
                revalidate_facets(record, course, self.readings, self.taxonomy)
        for field, value in [("title", "Different book"), ("source_year", "2020"),
                             ("source_urls", ["https://example.edu/different"]), ("source_course_versions", ["2020-21"])]:
            readings = copy.deepcopy(self.readings)
            readings[0][field] = value
            with self.assertRaises(ValueError):
                revalidate_facets(record, self.course, readings, self.taxonomy)
        with self.assertRaises(ValueError):
            revalidate_facets(record, self.course, self.readings, self.taxonomy | {"version": "changed"})
        for field in ["question_version", "rubric_fingerprint"]:
            with self.assertRaises(ValueError):
                revalidate_facets(record | {field: "stale"}, self.course, self.readings, self.taxonomy)

    def test_forged_derived_facets_are_rejected(self):
        record = facet_record(self.course, self.readings, self.taxonomy, self.response(["computing-data-information"]))
        self.assertEqual(revalidate_facets(record, self.course, self.readings, self.taxonomy), record)
        with self.assertRaises(ValueError):
            revalidate_facets(record | {"supported_academic_area_ids": ["humanities-history-languages"]}, self.course, self.readings, self.taxonomy)

    def test_extra_or_missing_response_questions_do_not_fabricate_facets(self):
        response = self.response()
        response["answers"].pop("computing-data-information__anchor")
        with self.assertRaises(ValueError):
            facet_record(self.course, self.readings, self.taxonomy, response)

    def test_context_is_bounded_and_changes_outside_selected_context_expire_results(self):
        course = self.course | {"description": "Robotics. " * 1000}
        request = facet_request(course, self.readings, self.taxonomy)
        self.assertLess(len(request["state"]["course"]["description"]), len(course["description"]))
        self.assertIn(request["state"]["course"]["description"], course["description"])
        answers = {key: {"type": "noul", "noul": .01} if question["type"] == "noul" else self.answer(question["criteria"], "none")
                   for key, question in request["questions"].items()}
        record = facet_record(course, self.readings, self.taxonomy, {"model": "jev-test", "answers": answers})
        with self.assertRaises(ValueError):
            revalidate_facets(record, course | {"description": course["description"] + "Changed tail."}, self.readings, self.taxonomy)

    def test_multiple_valid_anchors_and_source_families_do_not_compete(self):
        response = self.response(["engineering-applied-technology"])
        response["answers"]["engineering-applied-technology__reading_support"] = {"type": "noul", "noul": .99}
        answer = response["answers"]["engineering-applied-technology__anchor"]
        answer["confidence"] = .5
        answer["probabilities"] = {key: 0. for key in answer["probabilities"]}
        answer["probabilities"]["course_description"] = .5
        answer["probabilities"]["reading_0_title"] = .5
        record = facet_record(self.course, self.readings, self.taxonomy, response)
        self.assertEqual(record["supported_academic_area_ids"], ["engineering-applied-technology"])
        self.assertEqual(record["accepted_facets"][0]["basis"], "course-and-reading-context-candidate")
        self.assertEqual(len(record["accepted_facets"][0]["anchor_candidates"]), 2)
        self.assertNotIn("anchor", record["accepted_facets"][0])

    def test_invalid_one_family_does_not_discard_valid_other_family(self):
        response = self.response()
        response["answers"]["engineering-applied-technology__course_support"] = None
        response["answers"]["engineering-applied-technology__reading_support"] = {"type": "noul", "noul": .99}
        request = facet_request(self.course, self.readings, self.taxonomy)
        response["answers"]["engineering-applied-technology__anchor"] = self.answer(request["questions"]["engineering-applied-technology__anchor"]["criteria"], "reading_0_title")
        self.assertEqual(facet_record(self.course, self.readings, self.taxonomy, response)["supported_academic_area_ids"], ["engineering-applied-technology"])

    def test_named_institutional_department_is_kept_without_prefix_or_url(self):
        course = self.course | {"classification_evidence": {"institution_subject_context": {
            "department": "Mechanical Engineering", "prefix": "CS101", "source_url": "https://example.edu/CS101"}}}
        request = facet_request(course, [], self.taxonomy)
        self.assertEqual(request["state"]["course"]["institution_subject_context"], [{"department": "Mechanical Engineering"}])
        self.assertNotIn("CS101", str(request))

    def test_affiliations_and_generic_college_names_are_not_subject_anchors(self):
        for label in ["MIT", "Example University", "School of Arts and Sciences", "Graduate School"]:
            course = self.course | {"title": "Independent Study", "description": "", "school": label}
            self.assertEqual(facet_request(course, [], self.taxonomy)["state"]["anchors"], {})
        course = self.course | {"title": "Independent Study", "description": "", "school": "School of Engineering"}
        self.assertIn("course_school", facet_request(course, [], self.taxonomy)["state"]["anchors"])
        course = self.course | {"institution": "Princeton", "title": "Independent Study", "description": "", "school": "Princeton University"}
        self.assertEqual(facet_request(course, [], self.taxonomy)["state"]["anchors"], {})

    def test_derived_classifier_fingerprint_does_not_change_source_binding(self):
        record = facet_record(self.course, self.readings, self.taxonomy, self.response(["computing-data-information"]))
        self.assertEqual(record, revalidate_facets(record, self.course | {"source_fingerprint": "derived-rules-hash"}, self.readings, self.taxonomy))

    def test_anchor_provenance_source_year_is_bound(self):
        course = self.course | {"source_year": "2019"}
        record = facet_record(course, self.readings, self.taxonomy, self.response(["computing-data-information"]))
        with self.assertRaises(ValueError):
            revalidate_facets(record, course | {"source_year": "2020"}, self.readings, self.taxonomy)
        with self.assertRaises(ValueError):
            revalidate_facets(record | {"anchor_fingerprint": "changed"}, course, self.readings, self.taxonomy)

    def test_equivalent_source_url_aliases_preserve_revalidation(self):
        course = {key: value for key, value in self.course.items() if key != "source_urls"} | {"source_url": self.course["source_urls"][0]}
        record = facet_record(course, self.readings, self.taxonomy, self.response(["computing-data-information"]))
        self.assertEqual(record, revalidate_facets(record, course | {"source_urls": [course["source_url"]], "offering_status": ""}, self.readings, self.taxonomy))

    def test_each_noul_names_literal_target_and_has_explicit_family_criteria(self):
        request = facet_request(self.course, self.readings, self.taxonomy)
        for area in self.taxonomy["academic_areas"]:
            for family in ["course", "reading"]:
                question = request["questions"][area["id"] + "__" + family + "_support"]
                self.assertIn(area["label"], question["instructions"])
                self.assertIn("academic_fields", question["instructions"])
                self.assertEqual(set(question["criteria"]), {"true", "false"})
                self.assertIn(family + "-kind", question["criteria"]["true"])

    def test_anchor_options_describe_family_and_exact_source_excerpt(self):
        request = facet_request(self.course, self.readings, self.taxonomy)
        question = request["questions"]["engineering-applied-technology__anchor"]
        self.assertEqual(question["criteria"]["reading_0_title"], "reading: Robot Control")
        self.assertIn(self.course["description"][:24], question["criteria"]["course_description"])
        self.assertIn("[excerpt]", question["criteria"]["course_description"])
        self.assertEqual(request["state"]["anchors"]["course_description"]["quote"], self.course["description"])

    def test_lexical_proof_replaces_anchor_entropy_only_in_high_supported_family(self):
        taxonomy = {"academic_areas": [{"id": "mathematics-statistics", "label": "Mathematics", "title_terms": ["calculus"], "department_terms": ["mathematics"]}]}
        course = self.course | {"title": "One Variable Calculus with Pro", "description": ""}
        request = facet_request(course, [], taxonomy)
        answers = {"mathematics-statistics__course_support": {"type": "noul", "noul": .97},
                   "mathematics-statistics__reading_support": {"type": "noul", "noul": .01},
                   "mathematics-statistics__anchor": self.answer(request["questions"]["mathematics-statistics__anchor"]["criteria"], "course_title")}
        answers["mathematics-statistics__anchor"]["confidence"] = .5
        answers["mathematics-statistics__anchor"]["probabilities"] = {"course_title": .91, "none": .09, "unknown": 0.}
        record = facet_record(course, [], taxonomy, {"model": "jev-test", "answers": answers})
        self.assertEqual(record["supported_academic_area_ids"], ["mathematics-statistics"])
        self.assertEqual(record["accepted_facets"][0]["anchor_validation"], "exact-field-specific-source-phrase")
        self.assertEqual(record["accepted_facets"][0]["anchor_candidates"][0]["lexical_proofs"][0]["matched_text"], "Calculus")
        answers["mathematics-statistics__course_support"]["noul"] = .94
        self.assertEqual(facet_record(course, [], taxonomy, {"model": "jev-test", "answers": answers})["supported_academic_area_ids"], [])

    def test_grounded_named_subject_facets_preserve_unverified_identity(self):
        taxonomy = {"academic_areas": [{"id": "mathematics-statistics", "label": "Mathematics", "title_terms": ["calculus"]}]}
        course = self.course | {"title": "Single Variable Calculus", "offering_status": "bookstore-listed/registrar-unverified"}
        facets = grounded_facets(course, [], taxonomy)
        self.assertEqual([row["id"] for row in facets], ["mathematics-statistics"])
        self.assertTrue(facets[0]["identity_warning"])
        self.assertFalse(facets[0]["task_fit_verified"])
        self.assertNotIn("primary_academic_area", facets[0])

    def test_grounded_facets_do_not_use_generic_terms_description_or_author_suffix(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["french", "public", "health", "art", "society"]}]}
        course = self.course | {"title": "Independent Study", "description": "French is not needed.", "code": "FRE103"}
        readings = [{"title": "Experimental Methods — French, John (Publisher)", "course_key": course["course_key"]}]
        self.assertEqual(grounded_facets(course, readings, taxonomy), [])
        course["title"] = "Introduction to French"
        self.assertEqual([row["id"] for row in grounded_facets(course, [], taxonomy)], ["humanities-history-languages"])

    def test_grounded_programming_alias_is_literal_not_department_code(self):
        course = self.course | {"title": "Design using C++", "description": ""}
        facets = grounded_facets(course, [], self.taxonomy)
        self.assertEqual([row["id"] for row in facets], ["computing-data-information"])
        proof = facets[0]["anchor_candidates"][0]["lexical_proofs"][0]
        self.assertEqual(proof["matched_text"], "C++")
        self.assertEqual(proof["identity_source"]["source_url"], "https://isocpp.org/std/the-Standard")

    def test_grounded_readings_inspect_all_original_rows_without_author_prefix_inference(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["french", "history"]},
                                      {"id": "mathematics-statistics", "label": "Mathematics", "title_terms": ["calculus"]}]}
        course = self.course | {"title": "Independent Study", "description": ""}
        readings = [{"title": "A. P. French, Vibrations and Waves", "authors": "A. P. French"}] * 8 + [{"title": "Calculus", "source_year": "2005"}]
        facets = grounded_facets(course, readings, taxonomy)
        self.assertEqual([row["id"] for row in facets], ["mathematics-statistics"])
        self.assertEqual(facets[0]["anchor_candidates"][0]["reading_index"], 8)
        self.assertEqual(facets[0]["anchor_candidates"][0]["quote"], "Calculus")
        self.assertEqual(grounded_facets(course | {"title": "History Seminar"}, [], taxonomy), [])

    def test_reading_author_slash_suffix_and_edition_language_are_not_disciplines(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["french", "english"]}]}
        course = self.course | {"title": "Independent Study", "description": ""}
        for title, authors in [("Vibrations and Waves / French, A. P. / ISBN 9780000000002", "A. P. French"),
                               ("Vibrations and Waves / French, A. P. / 2 / ISBN 9780000000002", "A. P. French"),
                               ("Chemistry (English Edition)", "A. Author"), ("French Cooking", "A. Author"),
                               ("Introduction to Programming (English)", "A. Author")]:
            with self.subTest(title=title):
                self.assertEqual(grounded_facets(course, [{"title": title, "authors": authors}], taxonomy), [])
        books = [{"title": "French Grammar / French, A. P. / ISBN 9780000000002", "authors": "A. P. French"}]
        facet = grounded_facets(course, books, taxonomy)[0]
        self.assertEqual(facet["matched_phrases"], ["french"])
        self.assertEqual(facet["anchor_candidates"][0]["quote"], books[0]["title"])

    def test_actual_country_and_edition_reading_cases_do_not_certify_humanities(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["french", "english", "chinese", "greek", "literature"]}]}
        cases = [({"course_key": "cornell:JWST:3416", "title": "Geography and Genealogy in the Talmud"},
                  [{"title": "Schottenstein Daf Yomi Edition of the Talmud - English Kiddushin (folios 41a-82b) / Fohrman / ISBN 9781578196432", "authors": "Fohrman"}]),
                 ({"course_key": "cornell:ASIAN:2262", "title": "Medicine and Healing in China"},
                  [{"title": "Chinese Medicine And Healing / Hinrichs / ISBN 9780674047372", "authors": "Hinrichs"},
                   {"title": "Early Chinese Medical Literature / Harper / ISBN 9781138968080", "authors": "Harper"}]),
                 ({"course_key": "princeton:ecampus-fall-2026:ant-331:0d6a17847a", "title": "Sensory Anthropology", "offering_status": "bookstore-listed/registrar-unverified"},
                  [{"title": "THE EXPRESSIVENESS OF THE BODY AND THE DIVERGENCE OF GREEK AND CHINESE MEDICINE — SHIGEHISA KURIYAMA (REPRINT; Zone Press; ISBN-13: 9780942299892)", "authors": "SHIGEHISA KURIYAMA"}])]
        for course, books in cases:
            with self.subTest(course_key=course["course_key"]):
                self.assertEqual(grounded_facets(course, books, taxonomy), [])

    def test_named_language_department_and_explicit_course_language_level_are_kept(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["french"]}]}
        for course in [{"course_key": "named", "title": "Independent Study", "catalog_department": "French"},
                       {"course_key": "level", "title": "French II"}, {"course_key": "level", "title": "French 101"}]:
            self.assertEqual([row["id"] for row in grounded_facets(course, [], taxonomy)], ["humanities-history-languages"])

    def test_actual_explicit_epic_poem_is_a_literary_reading_cue(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["akkadian"]}]}
        course = {"course_key": "harvard:FAS:FYSEMR 58D:0f117d3beadc", "title": "Against Tech?"}
        books = [{"title": "The epic of Gilgamesh : the Babylonian epic poem and other texts in Akkadian and Sumerian"}]
        facets = grounded_facets(course, books, taxonomy)
        self.assertEqual([row["id"] for row in facets], ["humanities-history-languages"])
        self.assertEqual(facets[0]["matched_phrases"], ["akkadian"])

    def test_generic_course_level_words_do_not_certify_country_adjectives(self):
        taxonomy = {"academic_areas": [{"id": "humanities-history-languages", "label": "Humanities", "department_terms": ["chinese", "french", "english"]}]}
        for title in ["Introduction to Chinese Politics", "Advanced French Cooking", "Elementary Chinese Medicine",
                      "Introduction to French Science", "French for Business", "French Research Methods"]:
            course = {"course_key": "negative", "title": title}
            with self.subTest(title=title):
                self.assertEqual(grounded_facets(course, [], taxonomy), [])
                self.assertEqual(grounded_facets(course | {"title": "Independent Study"}, [{"title": title}], taxonomy), [])
        for title in ["French I", "French II", "French 101", "Introduction to French", "Elementary French", "Introduction to Old English"]:
            course = {"course_key": "positive", "title": title}
            with self.subTest(title=title):
                self.assertEqual([row["id"] for row in grounded_facets(course, [], taxonomy)], ["humanities-history-languages"])
                self.assertEqual([row["id"] for row in grounded_facets(course | {"title": "Independent Study"}, [{"title": title}], taxonomy)], ["humanities-history-languages"])


if __name__ == "__main__":
    unittest.main()
