import hashlib
import json
import lzma
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from classify_courses import classify_course, classify_inventory, rebuild_indexes, validate_taxonomy


TAXONOMY = json.loads((Path(__file__).resolve().parents[2] /
                       "data/expansion/expertise-taxonomy-v1.json").read_text())


class CourseClassificationTests(unittest.TestCase):
    def test_uses_official_department_for_area_and_course_text_for_expertise(self):
        course = {
            "catalog_department": "Computer Science",
            "subject_code": "CS",
            "code": "CS 999",
            "title": "Machine Learning Systems",
            "description": "A course on machine learning and secure distributed systems.",
        }
        result = classify_course(course, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "computing-data-information")
        tags = {item["id"] for item in result["expertise_tags"]}
        self.assertIn("ai-data", tags)
        self.assertIn("software-systems", tags)
        self.assertEqual(result["classification_status"], "candidate")

    def test_keeps_cross_cutting_topics_separate_from_primary_department(self):
        course = {
            "catalog_department": "Philosophy",
            "subject_code": "PHIL",
            "code": "PHIL 100",
            "title": "Ethics of Artificial Intelligence",
            "description": "Topics in machine learning governance.",
        }
        result = classify_course(course, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "philosophy-religion-ethics")
        self.assertIn("ai-data", {item["id"] for item in result["expertise_tags"]})

    def test_unmapped_departments_remain_visible_for_review(self):
        course = {"catalog_department": "Special Topic Z", "title": "X", "description": ""}
        result = classify_course(course, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "other-academic-subject")
        self.assertEqual(result["classification_status"], "needs-review")
        self.assertEqual(result["classification_evidence"]["official_department_labels"],
                         ["Special Topic Z"])

    def test_course_topic_can_refine_a_generic_study_abroad_department(self):
        course = {
            "catalog_department": "Stanford Program in Oxford",
            "subject_code": "BIO",
            "title": "Marine Biology",
            "description": "",
        }
        result = classify_course(course, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "natural-physical-sciences")
        self.assertIn("interdisciplinary-general", {area["id"] for area in result["academic_areas"]})

    def test_general_college_departments_get_an_explicit_broad_area(self):
        result = classify_course({"catalog_department": "Arts & Sciences", "title": "First Year Forum"},
                                 TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "interdisciplinary-general")
        self.assertEqual(result["classification_status"], "candidate")

    def test_normalizes_invisible_catalog_spacing_and_specialty_names(self):
        drama = classify_course({"catalog_department": "School of Drama", "title": "Acting"}, TAXONOMY)
        interdisciplinary = classify_course({
            "catalog_department": "Carnegie Mellon University-\u200bWide Studies",
            "title": "First-Year Seminar",
        }, TAXONOMY)
        self.assertEqual(drama["primary_academic_area"], "arts-design-media")
        self.assertEqual(interdisciplinary["primary_academic_area"], "interdisciplinary-general")

    def test_maps_new_yale_subject_aliases_to_broad_areas(self):
        global_affairs = classify_course(
            {"catalog_department": "Global Affairs (GLBL)", "subject_code": "GLBL"}, TAXONOMY
        )
        ottoman = classify_course(
            {"catalog_department": "Ottoman (OTTM)", "subject_code": "OTTM"}, TAXONOMY
        )
        self.assertEqual(global_affairs["primary_academic_area"], "other-academic-subject")
        self.assertIn("conflicting-primary-areas", global_affairs["review_reasons"])
        self.assertEqual(ottoman["primary_academic_area"], "humanities-history-languages")

    def test_description_is_grounded_area_and_specialty_evidence(self):
        result = classify_course({"description": "Public health and epidemiology methods."}, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "health-medicine")
        self.assertEqual(result["primary_resolution"], "resolved")
        self.assertIn("description-only-area", result["review_reasons"])
        tag = next(item for item in result["expertise_tags"] if item["id"] == "public-health")
        self.assertIn({"field": "description", "phrase": "epidemiology"}, tag["matched_evidence"])

    def test_equal_department_strength_does_not_assert_alphabetical_primary(self):
        result = classify_course({"departments": ["Chemistry", "Sociology"]}, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "other-academic-subject")
        self.assertEqual(result["primary_resolution"], "unresolved")
        self.assertEqual(set(result["primary_candidates"]), {"natural-physical-sciences", "social-sciences"})

    def test_specific_department_phrase_beats_generic_science_word(self):
        result = classify_course({"catalog_department": "Computer Science", "description": "Education methods."}, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "computing-data-information")
        self.assertEqual(result["classification_version"], "rules-v2")
        self.assertEqual(len(result["source_fingerprint"]), 64)
        self.assertEqual(len(result["classification_fingerprint"]), 64)

    def test_all_expertise_domains_have_valid_parent_areas(self):
        areas = {area["id"] for area in TAXONOMY["academic_areas"]}
        for domain in TAXONOMY["expertise_domains"]:
            self.assertTrue(domain["academic_area_ids"])
            self.assertTrue(set(domain["academic_area_ids"]).issubset(areas))
        self.assertGreaterEqual(len(TAXONOMY["expertise_domains"]), 30)

    def test_taxonomy_rejects_duplicate_ids_and_unknown_parent_areas(self):
        duplicate = json.loads(json.dumps(TAXONOMY))
        duplicate["expertise_domains"].append(duplicate["expertise_domains"][0])
        with self.assertRaises(ValueError):
            validate_taxonomy(duplicate)
        unknown = json.loads(json.dumps(TAXONOMY))
        unknown["expertise_domains"][0]["academic_area_ids"] = ["made-up-area"]
        with self.assertRaises(ValueError):
            validate_taxonomy(unknown)

    def test_uses_official_subject_label_when_catalog_department_is_absent(self):
        course = {"catalog_department": None, "academic_subject": "Computer Science",
                  "subject_code": "CSCI", "title": "Topics in Computing"}
        result = classify_course(course, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "computing-data-information")
        self.assertIn("Computer Science", result["classification_evidence"]["official_department_labels"])

    def test_uses_school_name_without_treating_program_type_as_subject(self):
        tuck = classify_course({"school": "Tuck School of Business", "program": "Tuck MBA",
                                "title": "Operations"}, TAXONOMY)
        geisel = classify_course({"school": "Geisel School of Medicine", "program": "MD curriculum",
                                  "title": "Foundations"}, TAXONOMY)
        self.assertEqual(tuck["primary_academic_area"], "business-economics-management")
        self.assertEqual(geisel["primary_academic_area"], "health-medicine")

    def test_normalizes_course_code_and_title_aliases_from_columbia_bulletins(self):
        result = classify_course({
            "university": "Columbia University",
            "course_code": "COMS W1002",
            "course_title": "Introduction to Computer Science",
            "catalog_department": "Computer Science",
            "school_scope": "Faculty of Arts and Sciences Bulletin pages",
            "description": "Introduction to programming and software systems.",
        }, TAXONOMY)
        self.assertEqual(result["institution"], "Columbia University")
        self.assertEqual(result["code"], "COMS W1002")
        self.assertEqual(result["title"], "Introduction to Computer Science")
        self.assertEqual(result["primary_academic_area"], "computing-data-information")
        self.assertNotIn("interdisciplinary-general", {area["id"] for area in result["academic_areas"]})

    def test_parse_review_status_propagates_to_classification_review(self):
        result = classify_course({
            "catalog_department": "Computer Science", "title": "Systems",
            "parse_status": "needs-review",
        }, TAXONOMY)
        self.assertEqual(result["primary_academic_area"], "computing-data-information")
        self.assertEqual(result["classification_status"], "needs-review")
        title_only = classify_course({
            "catalog_department": "Additional Courses Offered", "title": "Possible external course",
            "parse_status": "title-only-reference",
        }, TAXONOMY)
        self.assertEqual(title_only["classification_status"], "needs-review")

    def test_manifest_review_count_includes_parse_review_not_only_unmapped_areas(self):
        payload = {"institution": "Example University", "courses": [{
            "course_key": "example:CS:1", "catalog_department": "Computer Science",
            "title": "Systems", "parse_status": "needs-review",
        }]}
        compressed = lzma.compress(json.dumps(payload).encode())
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / "courses.json.xz").write_bytes(compressed)
            (source / "manifest.json").write_text(json.dumps({"files": [{
                "file": "courses.json.xz", "records": 1,
                "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
            }]}))
            taxonomy_path = Path(__file__).resolve().parents[2] / "data/expansion/expertise-taxonomy-v1.json"
            manifest, _ = classify_inventory(source, taxonomy_path)
        self.assertEqual(manifest["files"][0]["review_needed"], 1)
        self.assertEqual(manifest["files"][0]["unmapped_area_count"], 0)

    def test_rebuild_indexes_requires_explicit_replace_and_preserves_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, destination = root / "inventory", root / "classified"
            source.mkdir()
            destination.mkdir()
            taxonomy_raw = (Path(__file__).resolve().parents[2] /
                            "data/expansion/expertise-taxonomy-v1.json").read_bytes()
            (root / "expertise-taxonomy-v1.json").write_bytes(taxonomy_raw)
            (root / "catalog-datasets-2026-27.json").write_text(json.dumps({"dataset_pairs": [
                {"inventory": "inventory", "classification_index": "classified"}]}))
            data = lzma.compress(json.dumps({"institution": "MIT", "courses": [
                {"course_key": "mit:1", "catalog_department": "Computer Science"}]}).encode())
            (source / "one.json.xz").write_bytes(data)
            (source / "manifest.json").write_text(json.dumps({"files": [
                {"file": "one.json.xz", "records": 1, "compressed_sha256": hashlib.sha256(data).hexdigest()}]}))
            (destination / "manifest.json").write_text("old")
            with self.assertRaises(ValueError):
                rebuild_indexes(root)
            result = rebuild_indexes(root, replace=True)
            self.assertEqual(result[0]["records"], 1)
            self.assertEqual((source / "one.json.xz").read_bytes(), data)
            self.assertEqual(json.loads((destination / "manifest.json").read_text())["classifier_version"], "rules-v2")

    def test_rebuild_refuses_inventory_destination_overlap_or_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source, destination in (("inventory", "inventory"), ("inventory", "../escape")):
                (root / "catalog-datasets-2026-27.json").write_text(json.dumps({"dataset_pairs": [
                    {"inventory": source, "classification_index": destination}]}))
                with self.assertRaises(ValueError):
                    rebuild_indexes(root, replace=True)



if __name__ == "__main__":
    unittest.main()
