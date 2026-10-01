import unittest

from scripts.link_exact_catalog_matches import link_classifications, normalized_code


class ExactCatalogMatchTests(unittest.TestCase):
    def test_transfers_area_only_for_exact_external_course_identity(self):
        target_courses = [{
            "course_key": "harvard:mit-course",
            "catalog_department": "Mass Institute of Technology",
            "code": "MIT 1 .000",
            "title": "Introduction to Computer Programming",
        }]
        target_labels = [{
            "course_key": "harvard:mit-course",
            "primary_academic_area": "other-academic-subject",
            "academic_areas": [{"id": "other-academic-subject", "label": "Other academic subject"}],
            "expertise_tags": [],
            "classification_status": "needs-review",
            "classification_evidence": {},
        }]
        reference_courses = [{
            "course_key": "mit:1.000",
            "institution": "Massachusetts Institute of Technology",
            "code": "1.000",
            "title": "Introduction to Computer Programming",
            "source_url": "https://catalog.mit.edu/subjects/",
        }]
        reference_labels = [{
            "course_key": "mit:1.000",
            "primary_academic_area": "computing-data-information",
            "academic_areas": [{"id": "computing-data-information", "label": "Computing"}],
            "expertise_tags": [{"id": "software-systems", "label": "Software and systems"}],
        }]
        result, linked = link_classifications(target_courses, target_labels,
                                              reference_courses, reference_labels)
        self.assertEqual(linked, 1)
        self.assertEqual(result[0]["primary_academic_area"], "computing-data-information")
        self.assertEqual(result[0]["expertise_tags"][0]["id"], "software-systems")
        self.assertEqual(result[0]["classification_evidence"]["cross_catalog_identity_match"]["course_key"],
                         "mit:1.000")

    def test_code_normalization_preserves_official_identity(self):
        self.assertEqual(normalized_code("MIT 1 .000"), normalized_code("1.000"))
        self.assertNotEqual(normalized_code("MIT 1 .000"), normalized_code("1.001"))

    def test_keeps_unique_code_match_with_changed_title_under_review(self):
        target_courses = [{"course_key": "h", "catalog_department": "Mass Institute of Technology",
                           "code": "MIT 6 .2202", "title": "Electric Energy Systems"}]
        target_labels = [{"course_key": "h", "primary_academic_area": "other-academic-subject",
                          "academic_areas": [], "expertise_tags": [],
                          "classification_status": "needs-review", "classification_evidence": {}}]
        reference_courses = [{"course_key": "m", "code": "6.2202",
                              "title": "Electric Energy Systems (New)", "source_url": "https://mit.edu"}]
        reference_labels = [{"course_key": "m", "primary_academic_area": "engineering-applied-technology",
                             "academic_areas": [{"id": "engineering-applied-technology", "label": "Engineering"}],
                             "expertise_tags": []}]
        result, linked = link_classifications(target_courses, target_labels,
                                              reference_courses, reference_labels)
        self.assertEqual(linked, 1)
        self.assertEqual(result[0]["classification_status"], "needs-review")
        match = result[0]["classification_evidence"]["cross_catalog_identity_match"]
        self.assertEqual(match["match_fields"], ["normalized course code"])
        self.assertFalse(match["title_equal"])

    def test_uses_consistent_official_mit_subject_prefix_as_review_candidate(self):
        result, linked = link_classifications(
            [{"course_key": "h", "catalog_department": "Mass Institute of Technology",
              "code": "MIT 6 .777", "title": "New Computer Systems Topic"}],
            [{"course_key": "h", "primary_academic_area": "other-academic-subject",
              "academic_areas": [], "expertise_tags": [], "classification_status": "needs-review",
              "classification_evidence": {}}],
            [{"course_key": "m", "code": "6.0001", "subject_code": "6", "title": "Introduction to CS",
              "source_url": "https://catalog.mit.edu/subjects/"}],
            [{"course_key": "m", "primary_academic_area": "computing-data-information",
              "academic_areas": [{"id": "computing-data-information", "label": "Computing"}],
              "expertise_tags": []}],
        )
        self.assertEqual(linked, 0)
        self.assertEqual(result[0]["primary_academic_area"], "computing-data-information")
        self.assertEqual(result[0]["classification_status"], "needs-review")
        self.assertEqual(result[0]["classification_evidence"]["cross_catalog_department_prefix"]["subject_code"],
                         "6")


if __name__ == "__main__":
    unittest.main()
