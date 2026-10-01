import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from education_planner import apply_selection, render_planner, selection_manifest
from subject_strength import annotate_plan


def row(key, role='must-have', reading='required', edition='2', verified=True):
    return {'course': {'id': key, 'label': 'Control </script><img src=x>', 'payload': {'institution': 'MIT', 'code': key, 'source_url': 'https://example.edu/course'}},
            'selection_role': role, 'selection_rationale': [{'requirement': 'control', 'rationale': 'Direct source fit', 'evidence': [{'field': 'description', 'text': 'Control theory'}]}],
            'matches': [{'kind': 'capability', 'requirement': 'control', 'coverage_fraction': 1, 'missing_terms': []}],
            'materials_evidence': [{'status': 'found', 'source_course_key': key, 'materials': [{'title': 'Control Book', 'authors': 'Scholar', 'edition': edition, 'bibliography_verified': verified, 'resource_type': 'book', 'assignment_role': reading, 'source_url': 'https://example.edu/books'}]}],
            'prerequisites': 'Not mapped', 'program_core_or_elective': 'Not mapped'}


def plan():
    return {'format': 'topclass-expert-education-v2', 'snapshot': {'fingerprint': 'saved'}, 'brief': {'original_description': 'Control expert'}, 'courses': [row('a'), row('b', 'supplemental', 'optional')],
            'requirement_coverage': [{'kind': 'capability', 'requirement': 'control'}], 'gaps': [{'constraint': 'budget', 'gap': 'unchecked'}]}


class PlannerTest(unittest.TestCase):
    def selection(self, original, rows, candidates=None):
        return selection_manifest(original, candidates) | {'courses': rows}

    def test_remove_updates_books_and_gap_preserves_original(self):
        original = plan()
        saved = copy.deepcopy(original)
        result = apply_selection(original, self.selection(original, []))
        self.assertEqual(result['materials_to_supply'], [])
        self.assertEqual(result['requirement_coverage'][0]['status'], 'uncovered')
        self.assertEqual(result['original_recommendation'], original)
        self.assertEqual(original, saved)
        self.assertTrue(any(item.get('constraint') == 'budget' for item in result['gaps']))

    def test_roles_and_verified_shared_edition_recompute_after_removal(self):
        original = plan()
        result = apply_selection(original, self.selection(original, [{'course_id': 'b', 'priority': 'must-have'}]))
        self.assertEqual(result['materials_to_supply'][0]['topclass_priority'], 'supplemental')
        self.assertEqual(result['materials_to_supply'][0]['assignments'][0]['evidence']['assignment_role'], 'optional')
        result = apply_selection(original, selection_manifest(original))
        self.assertEqual(len(result['materials_to_supply']), 1)
        self.assertEqual(len(result['materials_to_supply'][0]['assignments']), 2)

    def test_unknown_duplicate_bookless_and_tampering_rejected(self):
        original = plan()
        for rows in ([{'course_id': 'missing', 'priority': 'must-have'}], [{'course_id': 'a', 'priority': 'must-have'}] * 2,
                     [{'course_id': 'a', 'priority': 'must-have', 'title': 'Changed'}]):
            with self.assertRaises(ValueError):
                apply_selection(original, self.selection(original, rows))
        bad = row('bad')
        bad['materials_evidence'] = []
        with self.assertRaises(ValueError):
            selection_manifest(original, [bad])
        manifest = selection_manifest(original)
        original['courses'][0]['materials_evidence'][0]['materials'][0]['edition'] = '3'
        with self.assertRaises(ValueError):
            apply_selection(original, manifest)

    def test_added_course_does_not_create_fit_credit_and_editions_stay_separate(self):
        original = plan()
        extra = row('c', edition='3')
        extra['matches'] = []
        result = apply_selection(original, self.selection(original, [{'course_id': 'c', 'priority': 'must-have'}], [extra]), [extra])
        self.assertEqual(result['requirement_coverage'][0]['status'], 'uncovered')
        self.assertEqual(result['courses'][0]['selection_review_state'], 'user-added; task fit needs review')
        result = apply_selection(original, self.selection(original, [{'course_id': 'a', 'priority': 'must-have'}, {'course_id': 'c', 'priority': 'supplemental'}], [extra]), [extra])
        self.assertEqual(len(result['materials_to_supply']), 2)

    def test_reedited_html_keeps_original_binding_and_reset_defaults(self):
        original = plan()
        selection = self.selection(original, [{'course_id': 'b', 'priority': 'must-have'}])
        html = render_planner(original, selection=selection)
        data = json.loads(html.split('const DATA=', 1)[1].split('\nlet selected', 1)[0].rstrip(';'))
        self.assertEqual(data['manifest'], selection)
        self.assertEqual(data['recommendation_courses'], selection_manifest(original)['courses'])
        result = apply_selection(original, data['manifest'])
        self.assertEqual([item['course']['id'] for item in result['courses']], ['b'])
        self.assertEqual(data['plan']['courses'], original['courses'])

    def test_volatile_loader_timing_does_not_invalidate_selection(self):
        original = plan()
        original['snapshot']['build_seconds'] = 1.3
        manifest = selection_manifest(original)
        original['snapshot']['build_seconds'] = 5.4
        self.assertTrue(apply_selection(original, manifest)['courses'])

    def test_invalid_shapes_raise_value_error(self):
        original = plan()
        for candidates in ([None], [{'course': []}], 'invalid'):
            with self.assertRaises(ValueError):
                selection_manifest(original, candidates)
        for priority in ([], {}, None):
            with self.assertRaises(ValueError):
                apply_selection(original, self.selection(original, [{'course_id': 'a', 'priority': priority}]))

    def test_dom_choices_focus_provenance_books_and_safe_import(self):
        module = Path(os.environ.get('TOPCLASS_JSDOM_MODULE', Path(__file__).resolve().parents[2] / 'derived_private/planner-dom-tests/node_modules/jsdom'))
        if not module.exists():
            self.skipTest('Optional jsdom DOM verification needs TOPCLASS_JSDOM_MODULE')
        original = plan()
        original['courses'][1]['matches'][0].update({'review_decision': 'supplemental', 'support_level': 'supporting'})
        original['courses'][0]['selection_rationale'][0]['evidence'][0]['source_lineage'] = [{'scope': 'matching-description-variant', 'source_year': '2021', 'source_url': 'https://example.edu/exact-quote'}]
        original = annotate_plan(original, {'version': 'test-evidence', 'subject_mappings': [{'subject_id': 'engineering', 'task_phrases': ['control']}], 'records': [
            {'institution': 'MIT', 'subject_id': 'engineering', 'provider': 'THE', 'provider_subject': 'Engineering', 'year': 2026,
             'rank_band': {'low': 2, 'high': 2, 'tied': True}, 'attribution': 'Saved ranking evidence', 'source_url': 'https://example.edu/rank',
             'ranking_url': 'https://example.edu/ranking', 'methodology_url': 'https://example.edu/method'}]})
        extra = row('c', edition='3')
        extra['matches'] = []
        script = Path(__file__).with_name('test_education_planner_dom.cjs')
        subprocess.run(['node', str(script), str(module)], input=json.dumps(render_planner(original, [extra])), text=True, check=True, capture_output=True)

    def test_html_escapes_embedded_source_and_is_self_contained(self):
        html = render_planner(plan())
        self.assertNotIn('</script><img', html)
        self.assertIn('\\u003c/script', html)
        self.assertNotIn('src="http', html)
        script = html.split('<script>')[1].split('</script>')[0]
        subprocess.run(['node', '--check'], input=script, text=True, check=True, capture_output=True)


if __name__ == '__main__':
    unittest.main()
