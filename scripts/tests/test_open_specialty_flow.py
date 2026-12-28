import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from course_discovery import CatalogDiscovery
from education_selection import education_plan, retrieve_candidates
from expert_brief import interpret_description
from expert_education import course_review_packet, main


class OpenSpecialtyFlowTests(unittest.TestCase):
    def catalog(self, courses):
        return CatalogDiscovery.from_records(courses, [
            {"course_key": course["course_key"], "status": "found", "materials": [
                {"title": "Documented Reference", "material_type": "book", "assignment_role": "recommended"}]}
            for course in courses if not course.get("bookless")])

    def test_work_actions_and_unlisted_verbs_survive_across_specialties(self):
        cases = [
            ('public health', 'evaluate clinical trials'),
            ('legal', 'interpret constitutional texts'),
            ('visual design', 'critique typography'),
            ('education', 'assess student learning'),
            ('historical linguistics', 'reconstruct ancient pronunciation'),
            ('music', 'reharmonize polyphonic motets'),
            ('cryogenic surface science', 'quantify regolith adhesion'),
        ]
        for role, work in cases:
            with self.subTest(role=role):
                brief = interpret_description(f'I need a {role} expert to {work}. History optional.')
                self.assertEqual(brief['role'], role + ' expert')
                self.assertEqual(brief['capabilities'][0]['description'], work)
                self.assertEqual(brief['capabilities'][0]['priority'], 'essential')
                self.assertEqual(brief['capabilities'][1]['priority'], 'supplemental')

    def test_specific_source_topics_precede_generic_actions_in_other_fields(self):
        for task, source in [
            ('evaluate clinical trials', 'Clinical trials with randomization and analysis.'),
            ('interpret constitutional texts', 'Constitutional texts and their interpretation.'),
            ('design structural systems', 'Structural systems and analysis of loads.'),
        ]:
            with self.subTest(task=task):
                courses = [{"course_key": str(index), "title": "Survey",
                            "description": "Evaluate, interpret and design machinery for manufacturing."}
                           for index in range(20)]
                courses.append({"course_key": "topic", "title": "Methods", "description": source})
                brief = {"capabilities": [{"id": "work", "description": task, "priority": "essential"}]}
                packet = course_review_packet(self.catalog(courses), brief, max_candidates=1)
                self.assertEqual(packet['courses'][0]['course_id'], 'course:topic')

    def test_review_packet_keeps_each_requested_task_and_missing_evidence(self):
        catalog = self.catalog([{ "course_key": "law", "title": "Constitutional Law",
                                 "description": "Constitutional interpretation and rights."}])
        brief = {'capabilities': [
            {'id': 'law', 'description': 'constitutional interpretation', 'priority': 'essential'},
            {'id': 'niche', 'description': 'reharmonize polyphonic motets', 'priority': 'essential'}]}
        packet = course_review_packet(catalog, brief)
        statuses = {item['requirement']: item for item in packet['requirement_statuses']}
        self.assertEqual(statuses['constitutional interpretation']['status'], 'source-candidates-need-review')
        self.assertEqual(statuses['reharmonize polyphonic motets']['status'], 'no-source-candidate-in-shortlist')
        self.assertTrue(packet['courses'][0]['task_candidates'][0]['evidence'])

    def test_irregular_academic_plurals_reach_original_source_terms(self):
        for task, source in [('design curricula', 'Curriculum design and instructional planning.'),
                             ('test hypotheses', 'Hypothesis testing and experimental design.'),
                             ('analyze matrices', 'Matrix analysis and linear algebra.')]:
            with self.subTest(task=task):
                catalog = self.catalog([{'course_key': 'topic', 'title': 'Methods', 'description': source}])
                brief = {'capabilities': [{'id': 'work', 'description': task, 'priority': 'essential'}]}
                self.assertEqual(course_review_packet(catalog, brief)['courses'][0]['course_id'], 'course:topic')

    def test_rare_specialty_survives_large_common_action_result_pool(self):
        courses = [{'course_key': str(index), 'title': 'Design', 'description': 'Manufacturing tools.'}
                   for index in range(1100)]
        courses.append({'course_key': 'topic', 'title': 'Typesetting Methods',
                        'description': 'Typography and visual layout.'})
        brief = {'capabilities': [{'id': 'work', 'description': 'design typography', 'priority': 'essential'}]}
        packet = course_review_packet(self.catalog(courses), brief, max_candidates=30)
        self.assertIn('course:topic', [item['course_id'] for item in packet['courses']])
        candidates, _ = retrieve_candidates(self.catalog(courses), [('capability', 'design typography')], None)
        self.assertIn('course:topic', candidates)

    def test_semantic_review_gate_blocks_cross_field_word_list_must_have(self):
        catalog = self.catalog([{ 'course_key': 'mechanical', 'title': 'Manufacturing',
                                 'description': 'Design methods include visual thinking, mechanisms and technical communication.'}])
        task = 'design visual communications'
        brief = {'capabilities': [{'id': 'work', 'description': task, 'priority': 'essential'}],
                 'require_semantic_review': True}
        plan = education_plan(catalog, brief)
        self.assertFalse(plan['must_have_courses'])
        self.assertTrue(plan['courses'][0]['matches'][0]['context_review_needed'])
        self.assertEqual(plan['requirement_coverage'][0]['status'], 'partial-candidate-match')
        brief['course_reviews'] = [{'course_id': 'course:mechanical', 'requirement': task, 'decision': 'reject',
                                  'field': 'description', 'quote': 'visual thinking, mechanisms and technical communication',
                                  'rationale': 'The list describes manufacturing tasks rather than visual communication design.'}]
        self.assertFalse(education_plan(catalog, brief)['courses'])

    def test_bookless_exact_fit_cannot_supply_education_in_an_unfamiliar_field(self):
        catalog = self.catalog([{ 'course_key': 'niche', 'title': 'Lichenometry Dating', 'bookless': True}])
        brief = {'capabilities': [{'id': 'work', 'description': 'lichenometry dating', 'priority': 'essential'}]}
        self.assertFalse(course_review_packet(catalog, brief)['courses'])
        self.assertFalse(education_plan(catalog, brief)['courses'])

    def test_normal_command_requires_source_review_before_must_have(self):
        catalog = self.catalog([{'course_key': 'methods', 'title': 'Constitutional Interpretation',
                                 'description': 'Constitutional interpretation and legal reasoning.'}])
        catalog.snapshot.update(usable_course_groups=1, build_seconds=0)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'plan.json'
            with patch('expert_education.load_discovery', return_value=catalog):
                main(['--description', 'Constitutional interpretation essential.', '--format', 'json', '--out', str(output)])
            plan = json.loads(output.read_text())
            self.assertTrue(plan['brief']['require_semantic_review'])
            self.assertTrue(plan['courses'])
            self.assertFalse(plan['must_have_courses'])
            self.assertEqual(plan['requirement_coverage'][0]['status'], 'partial-candidate-match')


if __name__ == '__main__':
    unittest.main()
