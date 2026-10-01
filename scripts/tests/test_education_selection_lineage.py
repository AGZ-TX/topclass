import unittest
import pathlib
import sys

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))

from education_selection import grounded_fields, source_quote_lineage


class SourceQuoteLineageTests(unittest.TestCase):
    def test_supported_facets_replace_raw_primary_labels(self):
        fields = grounded_fields({"academic_areas": [{"label": "Law"}],
                                  "discovery_academic_areas": [{"label": "Engineering"}]})
        self.assertIn(("academic_areas", "Engineering"), fields)
        self.assertNotIn(("academic_areas", "Law"), fields)

    def test_explicit_empty_facets_do_not_restore_unsupported_labels(self):
        self.assertEqual(grounded_fields({"academic_areas": [{"label": "Law"}],
                                          "discovery_academic_areas": []}), [])

    def test_matching_variant_keeps_its_source_not_another_variant(self):
        payload = {"source_urls":["https://example.edu/old"], "description_variants":[
            {"description":"Robotic control and sensor calibration.", "inventory":"catalog-new",
             "source_course_key":"school:robotics", "source_urls":["https://example.edu/robotics"], "source_year":"2026"},
            {"description":"Introduction to financial forecasting.", "inventory":"catalog-old",
             "source_course_key":"school:finance", "source_urls":["https://example.edu/finance"]}]}
        lineage = source_quote_lineage(payload,{"field":"description_variants","text":"Robotic control and sensor calibration."})
        self.assertEqual(len(lineage),1)
        self.assertEqual(lineage[0]["source_urls"],["https://example.edu/robotics"])
        self.assertEqual(lineage[0]["source_course_key"],"school:robotics")
        self.assertEqual(lineage[0]["source_year"],"2026")

    def test_duplicate_passages_keep_all_matching_sources(self):
        payload = {"description_variants":[{"description":"Robotics.", "source_course_key":key}
                                            for key in ("a","b")]}
        self.assertEqual(len(source_quote_lineage(payload,{"field":"description_variants","text":"Robotics."})),2)

    def test_model_labels_never_receive_source_quote_lineage(self):
        self.assertEqual(source_quote_lineage({"source_urls":["https://example.edu"]},
                                             {"field":"expertise_tags","text":"Robotics"}),[])
