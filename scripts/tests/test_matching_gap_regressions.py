import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery
from education_selection import education_plan, acquisition_plan
from expert_education import review_courses, course_review_packet, main


class MatchingGapRegressions(unittest.TestCase):
    def catalog(self, readings=None):
        return CatalogDiscovery.from_records([
            {'course_key': 'robot', 'title': 'Robot Control', 'institution': 'MIT',
             'description': 'Feedback control and robotic motion.'}],
            [{'course_key': 'robot', 'status': 'found', 'materials': readings or [
                {'title': 'Dynamics', 'resource_type': 'book', 'assignment_role': 'required'}]}])

    def review(self, decision='supplemental'):
        return {'course_id': 'course:robot', 'requirement': 'robotics control',
                'decision': decision, 'field': 'title', 'quote': 'Robot Control',
                'rationale': 'Useful foundation; direct application needs review.'}

    def test_supporting_review_leaves_essential_gap(self):
        plan = education_plan(self.catalog(), {'specialties': ['robotics control'],
                              'course_reviews': [self.review()]})
        self.assertFalse(plan['must_have_courses'])
        self.assertEqual(plan['requirement_coverage'][0]['status'], 'partial-candidate-match')
        self.assertTrue(any(g.get('requirement') == 'robotics control' for g in plan['gaps']))

    def test_review_cannot_restore_retired_course(self):
        catalog = self.catalog()
        catalog.is_active = lambda node_id: False
        plan = education_plan(catalog, {'specialties': ['robotics control'],
                              'course_reviews': [self.review('essential')]})
        self.assertFalse(plan['courses'])

    def test_nonbooks_never_enter_supply_books(self):
        plan = education_plan(self.catalog([
            {'title': 'Dynamics', 'resource_type': 'book'},
            {'title': 'Robotic control paper', 'resource_type': 'journal_article'},
            {'title': 'Dynamics chapter 2', 'resource_type': 'book chapter'}]),
            {'specialties': ['robotics control']})
        self.assertEqual([m['identity_candidate']['title'] for m in plan['materials_to_supply']], ['Dynamics'])
        self.assertEqual(len(plan['courses'][0]['materials_evidence'][0]['materials']), 3)

    def test_book_priority_does_not_depend_on_assignment_order(self):
        plan = education_plan(self.catalog(), {'specialties': ['robotics control']})
        course = plan['courses'][0]
        rows = []
        for role in ['optional', 'not_stated']:
            item = dict(course)
            item['materials_evidence'] = [{'status': 'found', 'materials': [
                {'title': 'Dynamics', 'authors': 'Scholar', 'edition': '2',
                 'bibliography_verified': True, 'resource_type': 'book', 'assignment_role': role}]}]
            rows.append(item)
        self.assertEqual(acquisition_plan(rows, [])[0][0]['topclass_priority'], 'review-needed')
        self.assertEqual(acquisition_plan(list(reversed(rows)), [])[0][0]['topclass_priority'], 'review-needed')

    def test_jev_cannot_promote_supporting_or_partial_fit(self):
        class Jev:
            def relevance(self, *args):
                return {'answers': {'relevance': {'choice': 'relevant', 'confidence': .99}}}
        brief = {'specialties': ['robotics control'], 'course_reviews': [self.review()]}
        result = review_courses(self.catalog(), brief, jev=Jev())
        self.assertEqual(result['course_reviews'][-1]['decision'], 'supplemental')
        self.assertFalse(education_plan(self.catalog(), result)['must_have_courses'])
        partial = {'specialties': ['advanced robotics control']}
        self.assertFalse(education_plan(self.catalog(), review_courses(self.catalog(), partial, jev=Jev()))['must_have_courses'])

    def test_jev_preserves_required_host_review_gate(self):
        class Jev:
            def relevance(self, *args):
                raise AssertionError('Unreviewed match must not spend provider budget')
        result = review_courses(self.catalog(), {'specialties': ['robotics control'],
                                'require_course_review': True}, jev=Jev())
        self.assertFalse(result['course_reviews'])

    def test_bookless_backlog_respects_institution_and_exclusions(self):
        catalog = CatalogDiscovery.from_records([
            {'course_key': 'foreign', 'title': 'Robot Control', 'institution': 'Harvard'},
            {'course_key': 'excluded', 'title': 'Robot Control', 'institution': 'MIT', 'description': 'Financial forecasting.'},
            {'course_key': 'lead', 'title': 'Robot Control', 'institution': 'MIT'}], [])
        plan = education_plan(catalog, {'specialties': ['robotics control'], 'institutions': ['MIT'],
                              'exclude': ['forecasting']})
        self.assertEqual([r['course_id'] for r in plan['enrichment_backlog']], ['course:lead'])

    def test_structured_nondegree_scope_reaches_catalog_loader(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            brief = folder / 'brief.json'
            brief.write_text(json.dumps({'specialties': ['robotics control'], 'include_nondegree': True}))
            catalog = self.catalog()
            catalog.snapshot.update(usable_course_groups=1, build_seconds=0)
            with patch('expert_education.load_discovery', return_value=catalog) as loader:
                main(['--brief', str(brief), '--out', str(folder / 'report.md')])
            self.assertTrue(loader.call_args.kwargs['include_nondegree'])

    def test_cross_domain_vocabulary_requires_local_context_review(self):
        catalog = CatalogDiscovery.from_records([
            {'course_key': 'finance', 'title': 'Risk Communication',
             'description': 'Risk communication for investment banking and financial markets.'}],
            [{'course_key': 'finance', 'status': 'found', 'materials': [
                {'title': 'Financial Risk', 'resource_type': 'book'}]}])
        brief = {'role': 'Public health adviser', 'specialties': ['risk communication']}
        plan = education_plan(catalog, brief)
        self.assertFalse(plan['must_have_courses'])
        self.assertTrue(plan['supplemental_courses'][0]['matches'][0]['context_review_needed'])
        self.assertEqual(plan['requirement_coverage'][0]['status'], 'partial-candidate-match')
        review = {'course_id': 'course:finance', 'requirement': 'risk communication',
                  'decision': 'reject', 'field': 'description',
                  'quote': 'Risk communication for investment banking and financial markets.',
                  'rationale': 'The source covers financial audiences, not public health.'}
        self.assertFalse(education_plan(catalog, brief | {'course_reviews': [review]})['courses'])

    def test_local_review_can_resolve_missing_context_without_invented_quotes(self):
        catalog = self.catalog()
        brief = {'role': 'Autonomous vehicle adviser', 'specialties': ['robotics control']}
        self.assertFalse(education_plan(catalog, brief)['must_have_courses'])
        plan = education_plan(catalog, brief | {'course_reviews': [self.review('essential')]})
        self.assertEqual(len(plan['must_have_courses']), 1)
        self.assertFalse(plan['courses'][0]['matches'][0].get('context_review_needed'))

    def test_jev_relevance_alone_cannot_resolve_domain_context(self):
        class Jev:
            def relevance(self, *args):
                return {'answers': {'relevance': {'choice': 'relevant', 'confidence': .99}}}
        brief = {'role': 'Autonomous vehicle adviser', 'specialties': ['robotics control']}
        plan = education_plan(self.catalog(), review_courses(self.catalog(), brief, jev=Jev()))
        self.assertFalse(plan['must_have_courses'])

    def test_context_match_requires_more_than_one_shared_role_word(self):
        catalog = CatalogDiscovery.from_records([
            {'course_key': 'finance', 'title': 'Risk Communication',
             'description': 'Risk communication for public audiences about financial markets.'}],
            [{'course_key': 'finance', 'status': 'found', 'materials': [
                {'title': 'Financial Risk', 'resource_type': 'book'}]}])
        plan = education_plan(catalog, {'role': 'Public health adviser', 'specialties': ['risk communication']})
        self.assertFalse(plan['must_have_courses'])

    def test_context_supported_course_wins_limited_selection_and_review_budget(self):
        rows = [{'course_key': 'a', 'title': 'Risk Communication', 'description': 'Risk communication for financial markets.'},
                {'course_key': 'b', 'title': 'Risk Communication', 'description': 'Risk communication for public health.'}]
        materials = [{'course_key': row['course_key'], 'status': 'found',
                      'materials': [{'title': 'Readings', 'resource_type': 'book'}]} for row in rows]
        catalog = CatalogDiscovery.from_records(rows, materials)
        brief = {'role': 'Public health adviser', 'specialties': ['risk communication']}
        plan = education_plan(catalog, brief, per_specialty=1)
        self.assertEqual([c['course']['id'] for c in plan['must_have_courses']], ['course:b'])
        self.assertEqual(course_review_packet(catalog, brief, 1)['courses'][0]['course_id'], 'course:b')

    def test_keyless_review_export_and_import_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            catalog = self.catalog()
            catalog.snapshot.update(usable_course_groups=1, build_seconds=0)
            packet = folder / 'review.json'
            with patch('expert_education.load_discovery', return_value=catalog):
                main(['--description', 'Robot control essential.', '--out', str(folder / 'first.md'),
                      '--review-out', str(packet)])
                evidence = json.loads(packet.read_text())
                self.assertTrue(evidence['courses'][0]['named_books'])
                self.assertNotIn('academic_areas', {f['field'] for f in evidence['courses'][0]['fields']})
                reviews = folder / 'reviews.json'
                review = self.review('essential') | {'requirement': evidence['requirements'][0]}
                reviews.write_text(json.dumps({'reviews': [review]}))
                main(['--description', 'Robot control essential.', '--out', str(folder / 'reviewed.md'),
                      '--reviews', str(reviews), '--plan-out', str(folder / 'plan.json')])
                plan = json.loads((folder / 'plan.json').read_text())
                self.assertEqual(plan['courses'][0]['matches'][0]['review_state'], 'host-reviewed')
                self.assertFalse(plan['provider_ownership']['development_provider_review_enabled'])

    def test_source_match_keeps_review_slot_ahead_of_label_only_match(self):
        catalog = CatalogDiscovery.from_records([
            {'course_key': 'a', 'title': 'Financial Forecasts', 'expertise_tags': [{'label': 'Robot Control'}]},
            {'course_key': 'b', 'title': 'Robot Control'}],
            [{'course_key': key, 'status': 'found', 'materials': [{'title': 'Readings', 'resource_type': 'book'}]}
             for key in ['a', 'b']])
        brief = {'role': 'Autonomous vehicle adviser', 'specialties': ['robotics control']}
        self.assertEqual(course_review_packet(catalog, brief, 1)['courses'][0]['course_id'], 'course:b')

    def test_course_code_is_identity_not_review_evidence_of_task_fit(self):
        catalog = self.catalog()
        catalog.nodes['course:robot']['payload']['code'] = 'RC101'
        with self.assertRaises(ValueError):
            education_plan(catalog, {'specialties': ['robotics control'], 'course_reviews': [
                self.review('essential') | {'field': 'code', 'quote': 'RC101'}]})
