import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from verify_expansion import (verify_material_payload, verify_pair_payload,
                              verify_taxonomy_version)


class ExpansionVerificationTests(unittest.TestCase):
    def test_checks_key_alignment_area_labels_and_expertise_tags(self):
        taxonomy = {
            "academic_areas": [{"id": "engineering"}],
            "expertise_domains": [{"id": "robotics"}],
        }
        inventory = {"courses": [{"course_key": "mit:2.12"}]}
        classified = {"classifications": [{
            "course_key": "mit:2.12", "primary_academic_area": "engineering",
            "classification_status": "candidate", "expertise_tags": [{"id": "robotics"}],
        }]}
        result = verify_pair_payload(inventory, classified, taxonomy)
        self.assertEqual(result["records"], 1)
        self.assertEqual(result["expertise_tag_counts"], {"robotics": 1})

    def test_rejects_classification_with_no_course_source_record(self):
        taxonomy = {"academic_areas": [{"id": "engineering"}], "expertise_domains": []}
        inventory = {"courses": [{"course_key": "mit:2.12"}]}
        classified = {"classifications": [{
            "course_key": "mit:2.13", "primary_academic_area": "engineering",
            "classification_status": "candidate", "expertise_tags": [],
        }]}
        with self.assertRaisesRegex(ValueError, "does not match"):
            verify_pair_payload(inventory, classified, taxonomy)

    def test_rejects_classification_manifest_from_an_old_taxonomy(self):
        with self.assertRaisesRegex(ValueError, "taxonomy version mismatch"):
            verify_taxonomy_version({"classification_version": "1.1"}, {"version": "1.2"})

    def test_checks_material_rows_match_course_map_and_baseline(self):
        payload = {"entries": [
            {"course_key": "example:CS:101", "status": "found", "materials": [{}]},
            {"course_key": "topclass-v0.4:C001", "status": "found", "materials": []},
        ], "recurrent_resources": [], "knowledge_corpus_processed": False}
        manifest = {"course_identity_entries": 2, "status_counts": {"found": 2}}
        result = verify_material_payload(payload, manifest,
                                         {"example:CS:101", "topclass-v0.4:C001"})
        self.assertEqual(result["course_identity_entries"], 2)
        self.assertEqual(result["entries_with_material_records"], 1)

    def test_rejects_incomplete_material_course_coverage(self):
        payload = {"entries": [{"course_key": "example:CS:101", "status": "found"}]}
        manifest = {"course_identity_entries": 1, "status_counts": {"found": 1}}
        with self.assertRaisesRegex(ValueError, "course keys"):
            verify_material_payload(payload, manifest,
                                    {"example:CS:101", "topclass-v0.4:C001"})


if __name__ == "__main__":
    unittest.main()
