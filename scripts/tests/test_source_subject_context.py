import copy
import json
import unittest
from pathlib import Path

from scripts.source_subject_context import context_index, context_record, source_subject_facets


class SourceSubjectContextTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = json.loads((Path(__file__).parents[2] / "data/expansion/expertise-taxonomy-v1.json").read_text())
        self.course = {"course_key": "test:MAT:457", "institution": "Princeton University", "code": "MAT 457",
                       "title": "Algebraic Geometry", "source_url": "https://example.edu/catalog/math",
                       "source_records": [{"inventory": "example-catalog", "catalog_year": "2026-27",
                                           "source_urls": ["https://example.edu/catalog/math"]}]}
        self.readings = [{"course_key": self.course["course_key"], "book_id": "book:one", "title": "A Mathematical Introduction to Logic",
                          "authors": "H. Enderton", "citation": "H. Enderton, A Mathematical Introduction to Logic, 2nd Edition",
                          "assigned_editions": ["2nd Edition"], "assigned_isbns": [], "source_year": "2009",
                          "source_urls": ["https://example.edu/syllabus"], "assignment_role": "required"}]

    def record(self, **kwargs):
        return context_record(self.course, self.readings, self.taxonomy, field="title", quote="Algebraic Geometry",
                              academic_area_ids=["mathematics-statistics"], reviewer="root-agent", reviewed_on="2026-10-01",
                              rationale="Named mathematical subject.", **kwargs)

    def test_explicit_source_facets_preserve_primary_and_identity_warning(self):
        self.course.update(primary_academic_area="other-academic-subject", offering_status="bookstore-listed/registrar-unverified")
        before = copy.deepcopy(self.course)
        facets = source_subject_facets(self.course, self.readings, self.taxonomy, [self.record()])
        self.assertEqual(["mathematics-statistics"], [row["id"] for row in facets])
        self.assertTrue(facets[0]["identity_warning"])
        self.assertFalse(facets[0]["human_reviewed"])
        self.assertFalse(facets[0]["current_adoption_verified"])
        self.assertEqual("course", facets[0]["anchor_candidates"][0]["kind"])
        self.assertEqual(self.course["course_key"], facets[0]["anchor_candidates"][0]["course_key"])
        self.assertEqual([self.course["source_url"]], facets[0]["anchor_candidates"][0]["source_urls"])
        self.assertEqual(before, self.course)

    def test_reading_context_is_not_course_content(self):
        record = context_record(self.course, self.readings, self.taxonomy, field="reading_title",
                                quote="A Mathematical Introduction to Logic", academic_area_ids=["mathematics-statistics"],
                                book_id="book:one", reviewer="root-agent", reviewed_on="2026-10-01", rationale="Explicit reading topic.")
        facets = source_subject_facets(self.course, self.readings, self.taxonomy, [record])
        self.assertEqual("source-explicit-reading-context-candidate", facets[0]["basis"])
        self.assertEqual("2009", facets[0]["anchor_candidates"][0]["reading_lineage"][0]["source_year"])
        self.assertEqual("reading", facets[0]["anchor_candidates"][0]["kind"])
        self.assertEqual(self.readings[0]["source_urls"], facets[0]["anchor_candidates"][0]["source_urls"])

    def test_each_area_requires_own_narrow_phrase(self):
        with self.assertRaises(ValueError):
            context_record(self.course, self.readings, self.taxonomy, field="title", quote="Algebraic Geometry",
                           academic_area_ids=["health-medicine"], reviewer="root-agent", reviewed_on="2026-10-01", rationale="Wrong area.")
        for text in ("Law", "History", "Health", "French Edition", "French Cooking", "Author French"):
            course = self.course | {"title": text}
            with self.subTest(text=text), self.assertRaises(ValueError):
                context_record(course, self.readings, self.taxonomy, field="title", quote=text,
                               academic_area_ids=["humanities-history-languages"], reviewer="root-agent", reviewed_on="2026-10-01", rationale="Generic text.")

    def test_quote_cannot_join_fields_or_use_opaque_code(self):
        for field, quote in (("code", "MAT 457"), ("title", "Geometry H. Enderton")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                context_record(self.course, self.readings, self.taxonomy, field=field, quote=quote,
                               academic_area_ids=["mathematics-statistics"], reviewer="root-agent", reviewed_on="2026-10-01", rationale="Invalid anchor.")

    def test_stale_source_and_reading_context_fail_closed(self):
        record = self.record()
        course_changes = [{"title": "Changed title"}, {"source_year": "2010"}, {"source_url": "https://example.edu/other"},
                          {"source_records": [{"inventory": "example-catalog", "catalog_year": "2027-28"}]}]
        for change in course_changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                source_subject_facets(self.course | change, self.readings, self.taxonomy, [record])
        for field, value in (("authors", "Different author"), ("title", "Changed title"), ("source_year", "2010"),
                             ("book_id", "book:other"), ("assigned_isbns", ["9780131103627"]),
                             ("citation", "Changed citation"), ("source_urls", ["https://example.edu/other"])):
            readings = copy.deepcopy(self.readings)
            readings[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                source_subject_facets(self.course, readings, self.taxonomy, [record])

    def test_forged_quote_proof_and_taxonomy_are_rejected(self):
        record = self.record()
        for field, value in (("source_quote", "Applied Algebra"), ("academic_area_ids", ["health-medicine"]),
                             ("phrase_proofs", []), ("reviewer", "changed"), ("source_text_fingerprint", "0" * 64)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                source_subject_facets(self.course, self.readings, self.taxonomy, [record | {field: value}])
        with self.assertRaises(ValueError):
            source_subject_facets(self.course, self.readings, self.taxonomy | {"version": "changed"}, [record])

    def test_original_readings_must_belong_to_current_identity(self):
        with self.assertRaises(ValueError):
            context_record(self.course, [self.readings[0] | {"course_key": "other:key"}], self.taxonomy, field="title",
                           quote="Algebraic Geometry", academic_area_ids=["mathematics-statistics"], reviewer="root-agent",
                           reviewed_on="2026-10-01", rationale="Invalid reading context.")

    def test_url_aliases_normalize_but_real_source_changes_expire(self):
        record = self.record()
        course = copy.deepcopy(self.course)
        course["source_urls"] = [course.pop("source_url")]
        self.assertEqual(source_subject_facets(self.course, self.readings, self.taxonomy, [record]),
                         source_subject_facets(course, self.readings, self.taxonomy, [record]))

    def test_context_index_checks_duplicates_and_registration(self):
        record = self.record()
        from scripts.source_subject_context import CONTEXT_VERSION, FORMAT
        payload = {"format": FORMAT, "context_version": CONTEXT_VERSION, "taxonomy_fingerprint": record["taxonomy_fingerprint"], "records": [record]}
        self.assertEqual([record], context_index(payload, self.taxonomy)[self.course["course_key"]])
        with self.assertRaises(ValueError):
            context_index(payload | {"records": [record, record]}, self.taxonomy)

    def test_review_requires_real_date_and_nonempty_rationale(self):
        for reviewed_on, rationale in (("2026-99-99", "Named field"), ("2026-10-01", "")):
            with self.subTest(date=reviewed_on), self.assertRaises(ValueError):
                context_record(self.course, self.readings, self.taxonomy, field="title", quote="Algebraic Geometry",
                               academic_area_ids=["mathematics-statistics"], reviewer="root-agent", reviewed_on=reviewed_on,
                               rationale=rationale)

    def test_named_department_basis_is_separate_from_course_topic(self):
        self.course["catalog_department"] = "Earth & Planetary Sciences"
        record = context_record(self.course, self.readings, self.taxonomy, field="catalog_department",
                                quote="Earth & Planetary Sciences", academic_area_ids=["environment-earth-climate"],
                                reviewer="root-agent", reviewed_on="2026-10-01", rationale="Department context only.")
        facets = source_subject_facets(self.course, self.readings, self.taxonomy, [record])
        self.assertEqual("source-named-department-context-candidate", facets[0]["basis"])

    def test_real_registered_56_group_fixture_retains_each_proof(self):
        from scripts.source_subject_context import load_source_subject_context
        root = Path(__file__).parents[2] / "data/expansion"
        indexed = load_source_subject_context(root, self.taxonomy)
        self.assertEqual(56, len(indexed))
        self.assertEqual(68, sum(len(record["academic_area_ids"]) for records in indexed.values() for record in records))
        self.assertEqual(28, sum(record["source_field"] == "reading_title" for records in indexed.values() for record in records))

    def test_explicit_original_title_genre_supports_literary_reading_context(self):
        readings = [self.readings[0] | {"title": "THE CORRESPONDENT: A NOVEL — EVANS, VIRGINIA (Crown)", "authors": "EVANS, VIRGINIA"}]
        record = context_record(self.course, readings, self.taxonomy, field="reading_title", quote="THE CORRESPONDENT: A NOVEL",
                                academic_area_ids=["humanities-history-languages"], book_id="book:one", reviewer="root-agent",
                                reviewed_on="2026-10-01", rationale="Explicit original literary genre.")
        facets = source_subject_facets(self.course, readings, self.taxonomy, [record])
        self.assertEqual("source-explicit-reading-context-candidate", facets[0]["basis"])

    def test_scientific_novel_short_story_and_person_names_do_not_certify_literature(self):
        for title in ("A Novel Approach to Quantum Error Correction", "The Short Story of Quantum Gravity",
                      "Fictional Characters in Experimental Physics", "Rembrandt", "Tacitus", "French, A.P."):
            readings = [self.readings[0] | {"title": title}]
            with self.subTest(title=title), self.assertRaises(ValueError):
                context_record(self.course, readings, self.taxonomy, field="reading_title", quote=title,
                               academic_area_ids=["humanities-history-languages"], book_id="book:one", reviewer="root-agent",
                               reviewed_on="2026-10-01", rationale="No explicit literary genre.")

    def test_author_and_publisher_packaging_cannot_supply_field_proof(self):
        for title, quote, identifier in (("Experimental Physics — THE CORRESPONDENT: A NOVEL (Publisher)",
                                         "THE CORRESPONDENT: A NOVEL", "humanities-history-languages"),
                                        ("Experimental Physics / A Mathematical Introduction to Logic / ISBN9780123456789",
                                         "A Mathematical Introduction to Logic", "mathematics-statistics")):
            readings = [self.readings[0] | {"title": title}]
            with self.subTest(title=title), self.assertRaises(ValueError):
                context_record(self.course, readings, self.taxonomy, field="reading_title", quote=quote,
                               academic_area_ids=[identifier], book_id="book:one", reviewer="root-agent",
                               reviewed_on="2026-10-01", rationale="Only citation packaging matched.")


if __name__ == "__main__":
    unittest.main()
