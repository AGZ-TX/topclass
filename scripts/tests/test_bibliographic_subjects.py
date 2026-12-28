import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bibliographic_subjects import ROOT, FOLDER, POLICY_VERSION, apply_bibliographic_subjects, catalog_subjects, catalog_identity_matches, contributor_match, fingerprint, reading_binding, validate_supplement


class BibliographicSubjectsTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = json.loads((ROOT / "data/expansion/expertise-taxonomy-v1.json").read_text())
        self.supplement = json.loads((ROOT / "data/expansion" / FOLDER / "evidence.json").read_text())
        self.binding = next(binding for binding in self.supplement["bindings"] if binding["assigned_isbn"])

    def course(self, binding=None):
        binding = binding or self.binding
        identity = binding["source_identity"]
        course = {"course_key": binding["course_key"], "title": identity["title"], "code": identity["code"],
                  "source_records": [{field: value for field, value in (("catalog_year", year) for year in identity["dates"]["year"])}],
                  "discovery_academic_areas": [], "model_classification": {"raw": "unchanged"},
                  "review_reasons": ["bookstore-identity-unverified"], "classification_status": "needs-review"}
        for group, values in identity["dates"].items():
            if values:
                course[{"year": "source_year", "term": "source_term", "snapshot": "source_snapshot", "version": "course_version"}[group]] = values[0]
        return course

    def test_saved_receipts_and_explicit_subject_policy_validate(self):
        validate_supplement(self.supplement, self.taxonomy)
        self.assertEqual(len(self.supplement["catalogs"]), 68)
        self.assertEqual(len(self.supplement["bindings"]), 130)

    def test_frozen_policy_binds_both_identity_modes_and_subject_patterns(self):
        self.assertRegex(POLICY_VERSION, r'^bibliographic-subject-context-v2-[a-f0-9]{64}$')
        self.assertEqual(self.supplement['policy_version'], POLICY_VERSION)
        stale = copy.deepcopy(self.supplement)
        stale['policy_version'] = 'assigned-isbn-subject-context-v1'
        with self.assertRaises(ValueError):
            validate_supplement(stale, self.taxonomy)

    def test_exact_assignment_adds_only_candidate_facets_without_mutation(self):
        course, reading = self.course(), copy.deepcopy(self.binding["reading"])
        before, original = copy.deepcopy(course), copy.deepcopy(reading)
        result = apply_bibliographic_subjects(course, self.taxonomy, [reading], self.supplement)
        self.assertEqual(course, before)
        self.assertEqual(reading, original)
        self.assertTrue(result["discovery_academic_areas"])
        self.assertEqual(result["model_classification"], before["model_classification"])
        self.assertEqual(result["review_reasons"], before["review_reasons"])
        for facet in result["discovery_academic_areas"]:
            self.assertFalse(facet["human_reviewed"])
            self.assertFalse(facet["task_fit_verified"])
            self.assertFalse(facet["current_adoption_verified"])

    def test_changed_course_or_reading_never_borrows_existing_subjects(self):
        for field, value in (("title", "different course"), ("code", "different code"), ("source_year", "1900")):
            course = self.course() | {field: value}
            self.assertEqual(apply_bibliographic_subjects(course, self.taxonomy, [self.binding["reading"]], self.supplement), course)
        for field, value in (("title", "different book"), ("authors", ["different author"]), ("assigned_editions", ["different edition"]),
                             ("assigned_isbns", ["9781319413019"]), ("citation", "different citation"), ("source_urls", ["https://example.edu/other-course"]),
                             ("source_course_versions", [{"catalog_year": "1900"}]), ("book_id", "different book identity")):
            reading = self.binding["reading"] | {field: value}
            course = self.course()
            with self.subTest(field=field):
                self.assertEqual(apply_bibliographic_subjects(course, self.taxonomy, [reading], self.supplement), course)
        with self.assertRaises(ValueError):
            reading_binding(self.binding["reading"] | {"course_key": "borrowed"}, self.binding["course_key"])

    def test_fiction_plot_subjects_never_become_science_or_clinical_fields(self):
        result = catalog_subjects({"subjects": ["Scientists--fiction", "Physics", "Medicine", "Science Fiction & Fantasy"]}, self.taxonomy)
        self.assertEqual([area["id"] for area in result], ["humanities-history-languages"])

    def test_nonfiction_requires_named_discipline_not_generic_method(self):
        self.assertEqual(catalog_subjects({"subjects": ["Experimental design", "Factorial experiment designs"]}, self.taxonomy), [])
        self.assertEqual([area["id"] for area in catalog_subjects({"subjects": ["Botany"]}, self.taxonomy)], ["natural-physical-sciences"])

    def test_nonfiction_and_domain_literature_are_not_literary_genre(self):
        self.assertEqual([area["id"] for area in catalog_subjects({"subjects": ["Non-fiction", "Chemistry", "Biology"]}, self.taxonomy)], ["natural-physical-sciences"])
        self.assertEqual(catalog_subjects({"subjects": ["Scientific literature", "Medical literature"]}, self.taxonomy), [])

    def test_explicit_disciplines_do_not_infer_technology_from_employment(self):
        for subject, expected in (("Self-actualization (Psychology)", {"psychology-cognitive-science"}),
                                  ("Art, Renaissance", {"arts-design-media"}), ("Capitalism", {"business-economics-management"}),
                                  ("Political science", {"social-sciences", "law-policy-governance"})):
            self.assertEqual({area["id"] for area in catalog_subjects({"subjects": [subject]}, self.taxonomy)}, expected)
        self.assertEqual(catalog_subjects({"subjects": ["Information technology", "Women, employment, united states", "High technology industries"]}, self.taxonomy), [])
        self.assertEqual({area["id"] for area in catalog_subjects({"subjects": ["Fiction", "Psychology", "Political science", "Art"]}, self.taxonomy)}, {"humanities-history-languages"})

    def test_title_subset_and_surname_substring_cannot_validate_identity(self):
        self.assertFalse(catalog_identity_matches({"title": "History", "authors": ["Jane Smith"]}, {"title": "History of Chemistry", "authors": ["Jane Smith"]}))
        self.assertFalse(contributor_match(["Li"], ["Alice Smith"]))
        self.assertFalse(contributor_match(["Cooley, Alison"], ["M. G. L. Cooley"]))
        self.assertTrue(contributor_match(["Hacker, Diana"], ["Diana Hacker"]))

    def test_reviewed_third_batch_subjects_are_literal_context_not_person_topics(self):
        for subject, expected in (("Dutch Painting", {"arts-design-media"}),
                                  ("Excavations (archaeology)", {"humanities-history-languages"}),
                                  ("Social sciences", {"social-sciences"}),
                                  ("Education of Hearing Disabled", {"education-learning"}),
                                  ("Fairy tales", {"humanities-history-languages"})):
            self.assertEqual({area["id"] for area in catalog_subjects({"subjects": [subject]}, self.taxonomy)}, expected)
        self.assertEqual(catalog_subjects({"subjects": ["Biography", "Artists", "Scientists", "Disease outbreaks"]}, self.taxonomy), [])
        self.assertEqual({area["id"] for area in catalog_subjects({"subjects": ["memoirs", "Criminal law"]}, self.taxonomy)},
                         {"humanities-history-languages", "law-policy-governance"})
        self.assertEqual({area["id"] for area in catalog_subjects({"subjects": ["Juvenile literature", "Criminal law"]}, self.taxonomy)},
                         {"humanities-history-languages", "law-policy-governance"})
        self.assertEqual({area["id"] for area in catalog_subjects({"subjects": ["Fiction", "Painting", "Education", "Social sciences"]}, self.taxonomy)},
                         {"humanities-history-languages"})

    def test_reviewed_publishers_remain_exact_assigned_isbn_context(self):
        french = self.supplement["catalogs"]["9782070650644"]
        philosophy = self.supplement["catalogs"]["9780691182223"]
        self.assertEqual({area["id"] for area in catalog_subjects(french, self.taxonomy)}, {"humanities-history-languages"})
        self.assertEqual({area["id"] for area in catalog_subjects(philosophy, self.taxonomy)}, {"philosophy-religion-ethics"})
        for isbn in ("9782070650644", "9780691182223"):
            changed = copy.deepcopy(self.supplement)
            changed["catalogs"][isbn]["source_url"] += "/unrelated-product"
            with self.assertRaises(ValueError):
                validate_supplement(changed, self.taxonomy)

    def test_blank_assigned_isbn_requires_reviewed_publisher_year_context(self):
        supplement = copy.deepcopy(self.supplement)
        binding = copy.deepcopy(self.binding)
        key = 'stanford:public-archive:3c51a4892ea492fac3cb'
        isbn = '9781787142237'
        url = 'https://bookstore.emerald.com/how-mediation-works-pb-9781787142237.html'
        binding.update(course_key=key, assigned_isbn='', catalog_isbn=isbn,
                       identity_mode='publisher-title-contributor-year-context',
                       publication_year='2017', publisher='Emerald')
        binding['reading'].update(course_key=key, assigned_isbns=[],
                                 title='how mediation works: theory, research, and practice',
                                 authors=['goldberg, brett, and blohorn-brenneur'],
                                 citation='Goldberg, Brett, and Blohorn-Brenneur, How Mediation Works: Theory, Research, and Practice, 2017, Emerald')
        receipt = dict(url=url, title='How Mediation Works: Theory, Research, and Practice',
                       authors=['Stephen B. Goldberg', 'Jeanne M. Brett', 'Beatrice Blohorn-Brenneur', 'Nancy H. Rogers'],
                       isbns=[isbn], subjects=['Sociology'], publish_date='2017', publisher='Emerald Publishing Limited',
                       locators=['Product heading, authors, paperback ISBN, publication date and Subjects'])
        catalog = dict(source_url=url, receipt_url=url, receipt=receipt, receipt_sha256=fingerprint(receipt),
                       receipt_kind='official-publisher-public-metadata', retrieved_at='2026-10-01',
                       title=receipt['title'], authors=receipt['authors'], isbns=[isbn], subjects=['Sociology'],
                       publish_date='2017', identity_review='title-contributor-year-bound-candidate',
                       edition_status='Unresolved format; publisher ISBN is not assigned', identity_aliases=[dict(
                           assigned_title=binding['reading']['title'], assigned_authors=binding['reading']['authors'],
                           catalog_title=receipt['title'], catalog_authors=receipt['authors'],
                           review_method='bounded-original-pilot-title-contributor-comparison')])
        supplement['catalogs'][isbn] = catalog
        supplement['bindings'] = [binding]
        course = self.course(binding)
        result = apply_bibliographic_subjects(course, self.taxonomy, [binding['reading']], supplement)
        self.assertEqual(result['discovery_academic_areas'][0]['id'], 'social-sciences')
        anchor = result['discovery_academic_areas'][0]['anchor_candidates'][0]
        self.assertEqual(anchor['assigned_isbn'], '')
        self.assertEqual(anchor['bibliographic_candidate_isbn'], isbn)
        self.assertEqual(binding['reading']['assigned_isbns'], [])
        for field, value in (('citation', binding['reading']['citation'].replace('2017', '2010')),
                             ('assigned_isbns', [isbn]), ('source_urls', ['https://example.edu/other']),
                             ('title', 'Other book'), ('authors', ['other contributor']),
                             ('assigned_editions', ['2']), ('source_course_versions', [{'catalog_year': '1900'}])):
            changed = binding['reading'] | {field: value}
            self.assertEqual(apply_bibliographic_subjects(course, self.taxonomy, [changed], supplement), course)
        changed_course = course | {'source_year': '1900'}
        self.assertEqual(apply_bibliographic_subjects(changed_course, self.taxonomy, [binding['reading']], supplement), changed_course)
        for field, value in (('publication_year', '2010'), ('publisher', 'Penguin'), ('course_key', 'borrowed')):
            changed = copy.deepcopy(supplement)
            changed['bindings'][0][field] = value
            with self.assertRaises(ValueError):
                validate_supplement(changed, self.taxonomy)
        changed = copy.deepcopy(supplement)
        changed['catalogs'][isbn]['receipt']['publish_date'] = '2010'
        changed['catalogs'][isbn]['receipt_sha256'] = fingerprint(changed['catalogs'][isbn]['receipt'])
        with self.assertRaises(ValueError):
            validate_supplement(changed, self.taxonomy)

    def test_snapshot_receipt_mutation_and_arbitrary_subject_rejected(self):
        isbn = self.binding["assigned_isbn"]
        for target, field, value in (("catalog", "subjects", ["Physics"]), ("catalog", "receipt_sha256", "forged"),
                                     ("catalog", "retrieved_at", "unknown"), ("receipt", "title", "different book")):
            supplement = copy.deepcopy(self.supplement)
            catalog = supplement["catalogs"][isbn]
            (catalog if target == "catalog" else catalog["receipt"])[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_supplement(supplement, self.taxonomy)

    def test_pocket_publisher_tenth_edition_matches_exact_assigned_isbn(self):
        catalog = self.supplement["catalogs"]["9781319413019"]
        self.assertEqual(catalog["receipt_kind"], "official-publisher-public-metadata")
        self.assertEqual([area["id"] for area in catalog_subjects(catalog, self.taxonomy)], ["humanities-history-languages"])
        self.assertEqual(catalog["receipt"]["edition"], "Tenth")
        bindings = [row for row in self.supplement["bindings"] if row["assigned_isbn"] == "9781319413019"]
        self.assertEqual(len({row["covered_group_id"] for row in bindings}), 61)
