import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery, enrich, enrich_classification, load_discovery
from education_selection import education_plan, grounded_fields, match_requirement, source_quote_lineage, validate_course_reviews


class CourseDiscoveryClassificationTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {"academic_areas": [{"id": "computing", "label": "Computing and data"}]}
        self.record = {"course_key": "group:1", "title": "Algorithm Design", "institution": "MIT",
                       "description_variants": [], "classification_status": "unknown"}
        self.source = {"course_key": "source:1", "primary_academic_area": "computing",
                       "expertise_tags": [{"id": "robotics", "label": "Robotics"}],
                       "classification_status": "candidate", "classification_method": "jev-source-metadata-candidate",
                       "model_classification": {"resolved_model": "jev-test", "state_fingerprint": "source-hash",
                                                "taxonomy_fingerprint": "taxonomy-hash", "human_reviewed": False}}
        self.materials = [{"course_key": "group:1", "status": "found",
                           "materials": [{"title": "Algorithms", "resource_type": "book"}]}]

    def test_candidate_facets_enable_retrieval_and_academic_filters(self):
        enrich_classification(self.record, self.source, self.taxonomy)
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        self.assertEqual(catalog.search("robotics")[0]["payload"]["course_key"], "group:1")
        plan = education_plan(catalog, {"specialties": ["algorithm design"], "academic_areas": ["computing"]})
        self.assertEqual(plan["courses"][0]["course"]["payload"]["course_key"], "group:1")
        self.assertEqual(plan["courses"][0]["classification_reliability"], "candidate")
        provenance = self.record["classification_provenance"][0]
        self.assertEqual(provenance["source_course_key"], "source:1")
        self.assertEqual(provenance["model_classification"]["state_fingerprint"], "source-hash")

    def test_model_facets_cannot_establish_task_fit_or_quote_anchors(self):
        enrich_classification(self.record, self.source, self.taxonomy)
        self.assertIsNone(match_requirement("robotics", grounded_fields(self.record)))
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        self.assertFalse(education_plan(catalog, {"specialties": ["robotics"]})["courses"])
        with self.assertRaises(ValueError):
            validate_course_reviews(catalog, {"course_reviews": [{"course_id": "course:group:1",
                "requirement": "robotics", "decision": "essential", "field": "expertise_tags",
                "quote": "Robotics", "rationale": "Model tag is not source evidence."}]}, [("specialty", "robotics")])

    def test_bookless_model_matches_remain_unusable_and_candidates_not_reviewed(self):
        enrich_classification(self.record, self.source, self.taxonomy)
        catalog = CatalogDiscovery.from_records([self.record], [])
        self.assertFalse(education_plan(catalog, {"specialties": ["algorithm design"]})["courses"])
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        self.assertFalse(education_plan(catalog, {"specialties": ["algorithm design"],
                                                "require_reviewed_classifications": True})["courses"])

    def test_conflicting_sources_preserve_provenance_without_duplicate_facets(self):
        enrich_classification(self.record, self.source, self.taxonomy)
        enrich_classification(self.record, self.source, self.taxonomy)
        other = self.source | {"course_key": "source:2", "classification_status": "needs-review",
                              "review_reasons": ["bookstore-identity-unverified"]}
        enrich_classification(self.record, other, self.taxonomy)
        self.assertEqual(len(self.record["academic_areas"]), 1)
        self.assertEqual(len(self.record["expertise_tags"]), 1)
        self.assertEqual(len(self.record["classification_provenance"]), 2)
        self.assertEqual(self.record["classification_status"], "needs-review")
        self.assertIn("bookstore-identity-unverified", self.record["review_reasons"])
        self.assertNotIn("academic_areas", self.source)

    def test_loader_carries_saved_ledger_facets_into_book_group(self):
        reading = self.source | {"institution": "MIT", "code": "CS1", "title": "Algorithm Design",
                                 "status": "found", "materials": self.materials[0]["materials"], "sources": []}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            expansion = root / "data" / "expansion"
            expansion.mkdir(parents=True)
            (expansion / "expertise-taxonomy-v1.json").write_text(json.dumps(self.taxonomy))
            with patch("course_discovery.baseline_material_entries", return_value=[reading]), \
                    patch("course_discovery.load_catalog", return_value=({"courses": []}, None, {"compressed_sha256": "baseline"})):
                catalog = load_discovery(root, baseline_only=True)
        result = catalog.search("robotics")[0]
        self.assertEqual(result["payload"]["classification_status"], "candidate")
        self.assertEqual(result["payload"]["academic_areas"][0]["id"], "computing")
        self.assertEqual(result["payload"]["classification_provenance"][0]["source_course_key"], "source:1")
        self.assertIn("discovery-taxonomy", {source["dataset"] for source in catalog.snapshot["sources"]})
        self.assertTrue(education_plan(catalog, {"specialties": ["algorithm design"],
                                               "academic_areas": ["computing"]})["courses"])

    def test_different_reviewed_source_primaries_do_not_review_the_group(self):
        taxonomy = {"academic_areas": self.taxonomy["academic_areas"] + [{"id": "engineering", "label": "Engineering"}]}
        enrich_classification(self.record, self.source | {"classification_status": "reviewed"}, taxonomy)
        enrich_classification(self.record, self.source | {"course_key": "source:2", "classification_status": "reviewed",
                                                         "primary_academic_area": "engineering"}, taxonomy)
        self.assertEqual(self.record["classification_status"], "needs-review")
        self.assertIn("conflicting-group-source-classifications", self.record["review_reasons"])

    def test_primary_specialty_is_retrieval_metadata_not_course_evidence(self):
        taxonomy = self.taxonomy | {"expertise_domains": [{"id": "robotics", "label": "Robotics"}]}
        source = self.source | {"expertise_tags": [], "primary_expertise": "robotics",
                               "model_classification": {"question_version": "course-fields-specialties-jev-v3",
                                                        "primary_specialty": "robotics", "resolved_model": "jev-test"}}
        enrich_classification(self.record, source, taxonomy)
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        self.assertTrue(catalog.search("robotics"))
        self.assertEqual(self.record["primary_expertise_ids"], ["robotics"])
        self.assertEqual(self.record["classification_provenance"][0]["primary_expertise"], "robotics")
        self.assertIsNone(match_requirement("robotics", grounded_fields(self.record)))
        self.assertFalse(education_plan(catalog, {"specialties": ["robotics"]})["courses"])

    def test_generated_description_variant_keeps_identity_dates_and_matching_source(self):
        original = {"course_key": "source:2008", "description": "Robot feedback control with nonlinear dynamics.",
                    "source_year": "2008", "term": "Fall", "snapshot": "2008-09",
                    "source_urls": ["https://example.edu/2008/robot-control"]}
        enrich(self.record, original, "historical-archive")
        enrich(self.record, {"course_key": "source:2018", "description": "Calibration of financial forecasts.",
                             "source_year": "2018", "source_urls": ["https://example.edu/2018/forecasting"]}, "later-archive")
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        plan = education_plan(catalog, {"specialties": ["robotics control"]})
        evidence = plan["courses"][0]["matches"][0]["evidence"][0]
        lineage = source_quote_lineage(self.record, evidence)
        self.assertEqual(len(lineage), 1)
        self.assertEqual(lineage[0]["source_course_key"], "source:2008")
        self.assertEqual(lineage[0]["source_year"], "2008")
        self.assertEqual(lineage[0]["term"], "Fall")
        self.assertEqual(lineage[0]["snapshot"], "2008-09")
        self.assertEqual(lineage[0]["source_urls"], original["source_urls"])
        self.assertEqual(lineage[0]["inventory"], "historical-archive")
        self.assertEqual(evidence["source_lineage"], lineage)

    def test_supported_multi_field_facets_work_without_unique_primary(self):
        taxonomy = {"academic_areas": self.taxonomy["academic_areas"] + [{"id": "engineering", "label": "Engineering"}]}
        source = self.source | {"primary_academic_area": "other-academic-subject", "expertise_tags": [],
            "classification_status": "needs-review", "review_reasons": ["jev-multiple-supported-fields"],
            "discovery_academic_areas": [{"id": "computing", "label": "Computing and data",
                                           "basis": "source-supported-multiple-fields"},
                                          {"id": "engineering", "label": "Engineering",
                                           "basis": "accepted-specialty-parent"}]}
        enrich_classification(self.record, source, taxonomy)
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        self.assertTrue(catalog.search("engineering"))
        self.assertEqual({area["id"] for area in self.record["discovery_academic_areas"]}, {"computing", "engineering"})
        plan = education_plan(catalog, {"specialties": ["algorithm design"], "academic_areas": ["engineering"]})
        self.assertTrue(plan["courses"])
        self.assertEqual(self.record["classification_provenance"][0]["primary_academic_area"], "other-academic-subject")
        self.assertIsNone(match_requirement("engineering", grounded_fields(self.record)))
        with self.assertRaises(ValueError):
            validate_course_reviews(catalog, {"course_reviews": [{"course_id": "course:group:1",
                "requirement": "engineering", "decision": "essential", "field": "discovery_academic_areas",
                "quote": "Engineering", "rationale": "Discovery facets are not source quotations."}]}, [("specialty", "engineering")])

    def test_explicit_empty_discovery_facets_do_not_fall_back_to_stale_primary(self):
        source = self.source | {"discovery_academic_areas": []}
        enrich_classification(self.record, source, self.taxonomy)
        catalog = CatalogDiscovery.from_records([self.record], self.materials)
        self.assertEqual(self.record["discovery_academic_areas"], [])
        self.assertFalse(education_plan(catalog, {"specialties": ["algorithm design"],
                                                "academic_areas": ["computing"]})["courses"])


if __name__ == "__main__":
    unittest.main()
