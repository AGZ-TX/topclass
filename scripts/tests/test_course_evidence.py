import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from book_matches import build_matches
from course_evidence import FORMAT, load_course_evidence, validate_course_evidence
from course_discovery import load_discovery
from reading_enrichment import FOLDER
from universe import build_universe


def payload():
    source = {"code": "6.141J/16.405J", "title": "Robotics: Science and Systems I",
              "source_year": "2010", "source_term": "Spring 2010",
              "source_url": "https://example.mit.edu/course", "locator": "Course header"}
    return {"format": FORMAT, "checked_on": "2026-10-01", "courses": [{
        **source, "course_key": "mit-historical:rss-2010", "evidence_id": "rss-2010",
        "institution": "MIT", "source_verification_status": "reviewed-primary-source",
        "current_adoption_verified": False, "knowledge_processed": False,
        "source_records": [source], "materials": [{"material_type": "book", "title": "Named Book",
            "authors": "Example Author", "edition": None, "isbn": None,
            "citation": "Example Author. Named Book.", "assignment_role": "recommended",
            "role_evidence": "Textbook (recommended)", "source_url": source["source_url"],
            "locator": "Textbook list"}], "description_passages": [{
                "quote": "Sensor Selection\nPhysical properties - Power, weight, mounting,",
                "source_url": source["source_url"], "locator": "Physical PDF page 3"}]}]}


class CourseEvidenceTests(unittest.TestCase):
    def test_missing_optional_file_returns_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_course_evidence(Path(directory) / "missing.json"),
                             {"reading_rows": [], "description_passages": {}})

    def test_valid_rows_preserve_evidence_and_work_with_existing_exports(self):
        original = payload()
        before = copy.deepcopy(original)
        result = validate_course_evidence(original)
        self.assertEqual(original, before)
        row = result["reading_rows"][0]
        self.assertEqual(row["source_records"], before["courses"][0]["source_records"])
        self.assertEqual(result["description_passages"][row["course_key"]][0]["quote"],
                         before["courses"][0]["description_passages"][0]["quote"])
        match = build_matches(result["reading_rows"])[0]
        self.assertEqual(match["assignment_role"], "recommended")
        self.assertEqual(match["assigned_edition"], "")
        self.assertEqual(match["assigned_isbn"], "")
        self.assertFalse(match["current_adoption_verified"])
        self.assertEqual(build_universe(result["reading_rows"])["summary"]["course_book_links"], 1)

    def test_loads_valid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text(json.dumps(payload()))
            self.assertEqual(len(load_course_evidence(path)["reading_rows"]), 1)

    def test_rejects_invalid_format_and_schema(self):
        for field, value in (("format", "unsupported"), ("courses", {}), ("checked_on", "bad-date")):
            candidate = payload()
            candidate[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_course_evidence(candidate)

    def test_rejects_invalid_course(self):
        for field, value in (("course_key", ""), ("institution", "Outside University"),
                ("source_verification_status", "unreviewed"), ("source_year", ""),
                ("current_adoption_verified", True), ("knowledge_processed", True),
                ("materials", []), ("source_records", []), ("description_passages", [])):
            candidate = payload()
            candidate["courses"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_course_evidence(candidate)

    def test_rejects_invalid_books_and_paraphrase_only_passages(self):
        for field, value in (("title", " "), ("title", "No required textbook"), ("material_type", "paper"),
                ("citation", ""), ("role_evidence", ""), ("assignment_role", "inferred"),
                ("edition", 5)):
            candidate = payload()
            candidate["courses"][0]["materials"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_course_evidence(candidate)
        candidate = payload()
        candidate["courses"][0]["description_passages"][0].pop("quote")
        candidate["courses"][0]["description_passages"][0]["paraphrase"] = "Selection is taught"
        with self.assertRaises(ValueError):
            validate_course_evidence(candidate)

    def test_validates_every_source_url_and_locator(self):
        for collection in (None, "source_records", "materials", "description_passages"):
            for url in ("http://example.mit.edu/a", "https:///a", "https://user:secret@example.mit.edu/a",
                        "https://example.mit.edu/a b"):
                candidate = payload()
                row = candidate["courses"][0]
                target = row if collection is None else row[collection][0]
                target["source_url"] = url
                with self.subTest(collection=collection, url=url), self.assertRaises(ValueError):
                    validate_course_evidence(candidate)
            if collection:
                candidate = payload()
                candidate["courses"][0][collection][0]["locator"] = ""
                with self.subTest(collection=collection), self.assertRaises(ValueError):
                    validate_course_evidence(candidate)

    def test_duplicate_identities_are_rejected(self):
        for field in ("course_key", "evidence_id"):
            candidate = payload()
            second = copy.deepcopy(candidate["courses"][0])
            second["course_key"] = "other-key"
            second["evidence_id"] = "other-id"
            second[field] = candidate["courses"][0][field]
            candidate["courses"].append(second)
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_course_evidence(candidate)

    def test_historical_versions_stay_distinct(self):
        candidate = payload()
        second = copy.deepcopy(candidate["courses"][0])
        second.update(course_key="mit-historical:rss-2011", evidence_id="rss-2011",
                      source_year="2011", source_term="Spring 2011")
        candidate["courses"].append(second)
        result = validate_course_evidence(candidate)
        self.assertEqual(len(result["reading_rows"]), 2)
        self.assertEqual(len(result["description_passages"]), 2)

    def test_supplement_reaches_normal_discovery_and_snapshot_but_not_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expansion = root / "data/expansion"
            for folder in (expansion / FOLDER, expansion / "course-materials-2026-27"):
                folder.mkdir(parents=True)
                (folder / "manifest.json").write_text('{"files": []}')
            (expansion / "catalog-datasets-2026-27.json").write_text('{"dataset_pairs": []}')
            supplement = root / "data/course-evidence/verified-courses.json"
            supplement.parent.mkdir()
            original = payload()
            supplement.write_text(json.dumps(original))
            with patch("course_discovery.load_readings", return_value=[]), \
                    patch("course_discovery.load_resolutions", return_value={}), \
                    patch("course_discovery.baseline_material_entries", return_value=[]), \
                    patch("course_discovery.load_catalog", return_value=({"courses": []}, None,
                                                                         {"compressed_sha256": "baseline"})):
                catalog = load_discovery(root)
                node = catalog.search("sensor selection")[0]
                self.assertEqual(node["payload"]["source_course_keys"], ["mit-historical:rss-2010"])
                self.assertEqual(node["payload"]["books"][0]["title"], "Named Book")
                description = node["payload"]["description_variants"][0]
                passage = original["courses"][0]["description_passages"][0]
                self.assertEqual(description["description"], passage["quote"])
                self.assertEqual(description["locator"], passage["locator"])
                self.assertEqual(description["source_urls"], [passage["source_url"]])
                self.assertEqual(description["term"], "Spring 2010")
                self.assertIn("verified-course-evidence", {source["dataset"] for source in catalog.snapshot["sources"]})
                baseline = load_discovery(root, baseline_only=True)
                self.assertFalse(baseline.search("sensor selection"))
                self.assertNotIn("verified-course-evidence", {source["dataset"] for source in baseline.snapshot["sources"]})
                original["courses"][0]["description_passages"][0]["quote"] += "\nSensor mounting"
                supplement.write_text(json.dumps(original))
                refreshed = load_discovery(root)
                self.assertNotEqual(catalog.snapshot["fingerprint"], refreshed.snapshot["fingerprint"])


if __name__ == "__main__":
    unittest.main()
