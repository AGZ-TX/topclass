import hashlib
import json
import lzma
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.course_map import load_course_map, matches
from scripts.jev_course_classification import batch_record


class CourseMapTests(unittest.TestCase):
    def test_model_overlay_is_used_by_course_map_queries_without_rewriting_sources(self):
        taxonomy = {"version": "test", "academic_areas": [{"id": "computing", "label": "Computing"},
                                                          {"id": "math", "label": "Mathematics"}]}
        course = {"course_key": "mit:1", "institution": "MIT", "code": "6.006", "title": "Algorithms"}
        labels = {"course_key": "mit:1", "primary_academic_area": "math", "academic_areas": [{"id": "math"}],
                  "expertise_tags": [], "classification_status": "candidate", "review_reasons": []}
        answer = {"type": "choice", "choice": "computing", "confidence": 1.,
                  "probabilities": {"computing": 1., "math": 0., "unknown": 0.}}
        record = batch_record(course | labels, taxonomy, answer, "jev-test")
        manifest = {"classification_version": "test", "files": [{"file": "one.xz", "records": 1,
                                                                    "compressed_sha256": "synthetic-fixture"}]}
        def payload(folder, entry, collection):
            return {"courses": [course], "institution": "MIT"} if collection == "courses" else {"classifications": [labels]}
        def exists(path):
            return path.name not in {"expertise-taxonomy-v1.json", "course-materials.json.xz", "public-subject-evidence-2026-10-01"}
        def read_text(path, **kwargs):
            return json.dumps(taxonomy if path.name == "expertise-taxonomy-v1.json" else manifest)
        with patch.object(Path, "exists", exists), patch.object(Path, "read_text", read_text), \
             patch("scripts.course_map.read_payload", side_effect=payload), \
             patch("scripts.course_map.load_overlay", return_value={"mit:1": record}):
            result = load_course_map(Path("/synthetic-fixture"), [("first", "class-first")], include_materials=False)
        self.assertEqual(result[0]["primary_academic_area"], "computing")
        self.assertTrue(matches(result[0], area="computing"))
        self.assertEqual(result[0]["original_primary_academic_area"], "math")
        self.assertEqual(labels["primary_academic_area"], "math")

    def test_secondary_parser_review_is_not_lost_in_merged_candidate(self):
        manifest = json.dumps({"files": [{"file": "one.xz", "records": 1,
                                          "compressed_sha256": "synthetic-fixture"}]})
        source = {"institution": "MIT", "courses": [{"course_key": "mit:1", "institution": "MIT",
                  "title": "Computer Science", "source_urls": ["https://example.edu/course"]}]}
        labels = {"course_key": "mit:1", "primary_academic_area": "computing-data-information",
                  "academic_areas": [{"id": "computing-data-information", "label": "Computing"}],
                  "expertise_tags": [], "classification_status": "candidate", "review_reasons": []}
        second = labels | {"classification_status": "needs-review",
                           "review_reasons": ["source-parse-needs-review"]}

        def payload(folder, entry, collection):
            if collection == "courses":
                return source
            return {"classifications": [second if folder.name == "class-second" else labels]}

        def exists(path):
            return path.name not in {"expertise-taxonomy-v1.json", "course-materials.json.xz", "course-classification-jev-2026-10-01"}

        with patch.object(Path, "exists", exists), patch.object(Path, "read_text", return_value=manifest), \
                patch("scripts.course_map.read_payload", side_effect=payload):
            rows = load_course_map(Path("/synthetic-fixture"), [("first", "class-first"), ("second", "class-second")])
        self.assertEqual(rows[0]["classification_status"], "needs-review")
        self.assertIn("source-parse-needs-review", rows[0]["review_reasons"])
        self.assertEqual(len(rows[0]["source_records"]), 2)

    def test_missing_dataset_fails_unless_partial_loading_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "Missing dataset"):
                load_course_map(root, [("missing", "classified-missing")])
            self.assertEqual(load_course_map(root, [("missing", "classified-missing")],
                                             allow_partial=True), [])

    def test_university_alias_filter_is_exact_for_known_aliases(self):
        self.assertFalse(matches({"institution": "Penn State"}, institution="Penn"))
        self.assertTrue(matches({"institution": "Massachusetts Institute of Technology"}, institution="MIT"))
        self.assertTrue(matches({"institution": "Weill Cornell Medicine"}, institution="Cornell"))
        self.assertFalse(matches({"institution": "Cornell University"}, institution="Weill Cornell Medicine"))
        self.assertFalse(matches({"institution": "Weill Cornell Medicine", "title": "Medicine"},
                                 institution="Weill Cornell Medicine", query="robotics"))

    def test_area_filters_follow_supported_facets_not_superseded_primary_labels(self):
        course = {"primary_academic_area": "philosophy", "academic_areas": [{"id": "philosophy"}],
                  "discovery_academic_areas": [{"id": "math", "label": "Mathematics"}]}
        self.assertTrue(matches(course, area="math"))
        self.assertFalse(matches(course, area="philosophy"))
        self.assertFalse(matches(course | {"discovery_academic_areas": []}, area="philosophy"))

    def test_loads_and_filters_by_school_area_expertise_term_and_query(self):
        source = {
            "institution": "Example University",
            "courses": [{
                "course_key": "example:CS:101",
                "code": "CS 101",
                "title": "Secure Systems",
                "description": "A Fall course about security.",
                "catalog_department": "Computer Science",
                "catalog_term_labels": ["Fall 2026"],
            }],
        }
        classified = {"classifications": [{
            "course_key": "example:CS:101",
            "primary_academic_area": "computing-data-information",
            "academic_areas": [{"id": "computing-data-information", "label": "Computing and data"}],
            "expertise_tags": [{"id": "security-privacy", "label": "Security and privacy"}],
        }]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inventory_dir = root / "inventory"
            classified_dir = root / "classified"
            inventory_dir.mkdir()
            classified_dir.mkdir()
            for folder, payload, collection in (
                (inventory_dir, source, "courses"),
                (classified_dir, classified, "classifications"),
            ):
                raw = json.dumps(payload).encode()
                compressed = lzma.compress(raw)
                filename = "courses.json.xz"
                (folder / filename).write_bytes(compressed)
                manifest = {"files": [{
                    "file": filename,
                    "records": len(payload[collection]),
                    "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
                }]}
                (folder / "manifest.json").write_text(json.dumps(manifest))

            material_dir = root / "course-materials-2026-27"
            material_dir.mkdir()
            material_payload = {"entries": [{
                "course_key": "example:CS:101", "status": "found",
                "evidence_statuses": ["found"],
                "materials": [{"exact_source_title": "Secure Systems"}],
                "sources": [], "gaps": [], "source_evidence_rows": [{"ledger_id": "sample"}],
                "knowledge_processed": False,
            }]}
            material_bytes = lzma.compress(json.dumps(material_payload).encode())
            (material_dir / "course-materials.json.xz").write_bytes(material_bytes)
            (material_dir / "manifest.json").write_text(json.dumps({"files": [{
                "file": "course-materials.json.xz", "records": 1,
                "compressed_sha256": hashlib.sha256(material_bytes).hexdigest(),
            }]}))

            rows = load_course_map(root, [("inventory", "classified")])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertTrue(matches(row, institution="example", area="computing", expertise="security",
                                term="Fall 2026", query="secure", material_status="found",
                                resource="Secure Systems"))
        self.assertFalse(matches(row, institution="Cornell"))
        self.assertEqual(row["course_materials"]["research_records"], [{"ledger_id": "sample"}])

    def test_filters_courses_by_resource_and_material_evidence_status(self):
        course = {
            "institution": "Example University",
            "course_materials": {
                "status": "found",
                "evidence_statuses": ["source-access-limited"],
                "materials": [{"exact_source_title_or_citation": "The C Programming Language",
                               "authors": "Kernighan and Ritchie", "isbn": "9780131103627"}],
            },
        }
        self.assertTrue(matches(course, resource="Kernighan", material_status="limited"))
        self.assertTrue(matches(course, resource="9780131103627", material_status="found"))
        self.assertFalse(matches(course, resource="Database System Concepts"))

    def test_merges_catalog_and_term_sources_with_the_same_stable_course_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            datasets = []
            for name, term, description in (("catalog", "", "Catalog description"),
                                            ("term", "Fall 2026", "Term description")):
                inventory_dir = root / name
                class_dir = root / f"classified-{name}"
                inventory_dir.mkdir()
                class_dir.mkdir()
                course = {"course_key": "dartmouth:cosc 1", "institution": "Dartmouth College",
                          "code": "COSC 1", "title": "Intro to Computing",
                          "description": description, "source_urls": [f"https://example.edu/{name}"]}
                if term:
                    course["term_offerings"] = [{"term": term}]
                labels = {"course_key": course["course_key"],
                          "primary_academic_area": "computing-data-information",
                          "academic_areas": [{"id": "computing-data-information", "label": "Computing"}],
                          "expertise_tags": []}
                for folder, payload, collection in (
                    (inventory_dir, {"institution": "Dartmouth College", "courses": [course]}, "courses"),
                    (class_dir, {"institution": "Dartmouth College", "classifications": [labels]}, "classifications"),
                ):
                    compressed = lzma.compress(json.dumps(payload).encode())
                    filename = f"{name}.json.xz"
                    (folder / filename).write_bytes(compressed)
                    (folder / "manifest.json").write_text(json.dumps({"files": [{
                        "file": filename, "records": 1,
                        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
                    }]}))
                datasets.append((name, f"classified-{name}"))

            rows = load_course_map(root, datasets)

        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]["source_records"]), 2)
        self.assertEqual(rows[0]["term_offerings"], [{"term": "Fall 2026"}])
        self.assertEqual(len(rows[0]["description_variants"]), 1)

    def test_preserves_princeton_bookstore_only_term_rows_as_unmapped(self):
        with patch("scripts.course_map.load_overlay", return_value=None):
            rows = load_course_map(include_materials=False)
        term_only = [row for row in rows if row.get("inventory") == "princeton-fall-2026-ecampus-term-only"]
        self.assertEqual(len(term_only), 487)
        self.assertTrue(all(row["offering_status"] == "bookstore-listed/registrar-unverified"
                            for row in term_only))
        self.assertTrue(all(row["classification_status"] == "needs-review" and
                            row["primary_academic_area"] == "other-academic-subject" and
                            row["expertise_tags"] == [] for row in term_only))
        self.assertEqual(sum(row.get("bookstore_cards", 0) > 0 for row in term_only), 188)


if __name__ == "__main__":
    unittest.main()
