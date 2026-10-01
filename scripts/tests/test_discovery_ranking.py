import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery


class DiscoveryRankingTests(unittest.TestCase):
    def catalog(self, rows):
        return CatalogDiscovery.from_records(rows, [])

    def keys(self, catalog, query, **options):
        return [node["payload"]["course_key"] for node in catalog.search(query, **options)]

    def test_direct_source_fit_precedes_more_broad_label_terms(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Financial Forecasts", "expertise_tags": [
                {"label": "Robot control calibration"}]},
            {"course_key": "b", "title": "Robot Calibration"},
        ])
        self.assertEqual(self.keys(catalog, "robot control calibration"), ["b", "a"])

    def test_complete_source_coverage_precedes_partial_source_with_extra_labels(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Robot Design", "academic_areas": [
                {"label": "Control calibration"}]},
            {"course_key": "b", "title": "Laboratory", "description_variants": [
                {"description": "Robot control and calibration."}]},
        ])
        self.assertEqual(self.keys(catalog, "robot control calibration"), ["b", "a"])

    def test_phrase_precedes_scattered_terms_without_frequency_boost(self):
        catalog = self.catalog([
            {"course_key": "a", "description": "Control of actuators uses feedback. Feedback feedback."},
            {"course_key": "b", "description": "Feedback control of actuators."},
        ])
        self.assertEqual(self.keys(catalog, "feedback control"), ["b", "a"])

    def test_original_description_precedes_official_department_only(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Selected Topics", "department": "Calibration"},
            {"course_key": "b", "title": "Laboratory", "description": "Calibration of instruments."},
        ])
        self.assertEqual(self.keys(catalog, "calibration"), ["b", "a"])

    def test_single_source_field_precedes_terms_split_between_versions(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Seminar", "description_variants": [
                {"description": "Feedback theory."}, {"description": "Control theory."}]},
            {"course_key": "b", "title": "Seminar", "description": "Control uses measured feedback."},
        ])
        self.assertEqual(self.keys(catalog, "feedback control"), ["b", "a"])

    def test_inflections_match_whole_tokens_without_substring_matches(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Microcontrol Calibration"},
            {"course_key": "b", "title": "Robotics Control"},
        ])
        self.assertEqual(self.keys(catalog, "robots controlled"), ["b"])

    def test_tags_preserve_recall_and_empty_facets_do_not_restore_stale_labels(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Algorithms", "academic_areas": [{"label": "Robotics"}],
             "discovery_academic_areas": []},
            {"course_key": "b", "title": "Algorithms", "expertise_tags": [{"label": "Robotics"}]},
        ])
        self.assertEqual(self.keys(catalog, "robotics"), ["b"])

    def test_empty_kinds_limits_and_stable_ties(self):
        catalog = self.catalog([
            {"course_key": "b", "title": "Feedback Control"},
            {"course_key": "a", "title": "Feedback Control"},
        ])
        self.assertEqual(self.keys(catalog, ""), [])
        self.assertEqual(self.keys(catalog, "the and for"), [])
        self.assertEqual(self.keys(catalog, "control", kinds=("materials-status",)), [])
        self.assertEqual(self.keys(catalog, "control", limit=0), [])
        self.assertEqual(self.keys(catalog, "control", limit=1), ["a"])
        self.assertEqual(self.keys(catalog, "control"), ["a", "b"])

    def test_rank_metadata_agrees_with_source_first_order(self):
        catalog = self.catalog([
            {"course_key": "a", "title": "Survey", "expertise_tags": [{"label": "Feedback control"}]},
            {"course_key": "b", "title": "Feedback Control"},
        ])
        result = catalog.search("feedback control")
        self.assertLess(result[0]["lexical_rank"], result[1]["lexical_rank"])
        self.assertEqual(result[0]["discovery_score"]["source_terms"], 2)
        self.assertEqual(result[1]["discovery_score"]["source_terms"], 0)


if __name__ == "__main__":
    unittest.main()
