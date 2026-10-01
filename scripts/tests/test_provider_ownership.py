import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from expert_education import main


class ProviderOwnershipTest(unittest.TestCase):
    def run_plan(self, folder, extra=()):
        path = Path(folder) / 'plan.json'
        with contextlib.redirect_stderr(io.StringIO()):
            main(['--description', 'An embedded robotics engineer. Mechanical design optional. No financial forecasting courses.', '--baseline-only', '--format', 'json', '--out', str(path), *extra])
        return json.loads(path.read_text())

    def test_catalog_flow_requires_no_user_credentials_and_records_separate_ownership(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict('os.environ', {}, clear=True), patch('provider_runtime.ProviderRuntime') as runtime:
            plan = self.run_plan(folder)
        self.assertEqual(plan['provider_ownership']['course_matching'], 'user_device')
        self.assertEqual(plan['provider_ownership']['book_processing'], 'user_google')
        runtime.assert_not_called()
        self.assertEqual(plan['provider_ownership']['course_review'], 'local_host_agent')
        self.assertFalse(plan['provider_ownership']['matching_server_required'])
        self.assertFalse(plan['provider_ownership']['maintainer_credentials_distributed'])
        self.assertFalse(plan['provider_ownership']['development_provider_review_enabled'])
        self.assertFalse(plan['provider_ownership']['user_key_required_for_course_selection'])
        self.assertNotIn('API_KEY', json.dumps(plan))

    def test_editable_cli_roundtrip_uses_selection_for_final_book_handoff(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'choose.html'
            choices = Path(folder) / 'choices.json'
            with contextlib.redirect_stderr(io.StringIO()):
                main(['--description', 'An embedded robotics engineer. Mechanical design optional. No financial forecasting courses.', '--baseline-only', '--format', 'html', '--out', str(page)])
            payload = json.loads(re.search(r'const DATA=(.*);\n', page.read_text()).group(1))
            manifest = payload['manifest']
            self.assertTrue(manifest['courses'])
            manifest['courses'] = []
            choices.write_text(json.dumps(manifest))
            plan = self.run_plan(folder, ['--selection', str(choices)])
            self.assertFalse(plan['courses'])
            self.assertFalse(plan['materials_to_supply'])
            self.assertTrue(any(item['status'] == 'uncovered' for item in plan['requirement_coverage']))
            self.assertTrue(plan['original_recommendation']['courses'])

    def test_selected_html_can_be_edited_again_against_original_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            original_page = Path(folder) / 'original.html'
            edited_page = Path(folder) / 'edited.html'
            selected_plan = Path(folder) / 'selected.json'
            choices = Path(folder) / 'choices.json'
            final_choices = Path(folder) / 'final-choices.json'
            common = ['--description', 'An embedded robotics engineer. Mechanical design optional. No financial forecasting courses.', '--baseline-only']
            with contextlib.redirect_stderr(io.StringIO()):
                main([*common, '--format', 'html', '--out', str(original_page)])
            original = json.loads(re.search(r'const DATA=(.*);\n', original_page.read_text()).group(1))
            manifest = original['manifest']
            first_course = manifest['courses'][0]['course_id']
            manifest['courses'] = []
            choices.write_text(json.dumps(manifest))
            with contextlib.redirect_stderr(io.StringIO()):
                main([*common, '--format', 'html', '--selection', str(choices), '--out', str(edited_page), '--plan-out', str(selected_plan)])
            edited = json.loads(re.search(r'const DATA=(.*);\n', edited_page.read_text()).group(1))
            self.assertEqual(edited['manifest']['plan_fingerprint'], original['manifest']['plan_fingerprint'])
            self.assertFalse(json.loads(selected_plan.read_text())['courses'])
            edited['manifest']['courses'] = [{'course_id': first_course, 'priority': 'must-have'}]
            final_choices.write_text(json.dumps(edited['manifest']))
            result = self.run_plan(folder, ['--selection', str(final_choices)])
            self.assertEqual([item['course']['id'] for item in result['courses']], [first_course])
            self.assertTrue(result['materials_to_supply'])
            self.assertEqual(result['courses'][0]['selection_role'], 'must-have')

    def test_development_profile_requires_model_and_call_opt_in(self):
        with tempfile.TemporaryDirectory() as folder:
            for arguments in [('--development-google-profile', 'profile.json'),
                              ('--development-google-profile', 'profile.json', '--development-google-model', 'chosen')]:
                with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                    self.run_plan(folder, arguments)

    def test_invalid_strength_evidence_fails_before_any_model_setup(self):
        with tempfile.TemporaryDirectory() as folder, patch('gemini_reader.GeminiReader') as reader, patch('provider_runtime.ProviderRuntime') as runtime:
            strength = Path(folder) / 'invalid-strength.json'
            strength.write_text('{}')
            with self.assertRaises(ValueError):
                self.run_plan(folder, ['--development-google-profile', 'unused-profile.json', '--development-google-model', 'chosen', '--allow-model-calls', '--subject-strength', str(strength)])
            reader.assert_not_called()
            runtime.assert_not_called()

    def test_old_google_flags_remain_development_aliases(self):
        with tempfile.TemporaryDirectory() as folder, patch('gemini_reader.GeminiReader') as reader, patch('provider_runtime.ProviderRuntime') as runtime, patch('expert_education.interpret_description', return_value={'specialties': ['robotics control']}), patch('expert_education.review_courses', side_effect=lambda catalog, brief, *args, **kwargs: brief):
            profile = Path(folder) / 'internal.json'
            profile.write_text(json.dumps({'provider': 'google', 'project_id': 'internal-project'}))
            plan = self.run_plan(folder, ['--profile', str(profile), '--model', 'chosen', '--allow-model-calls'])
            self.assertEqual(reader.call_args.args[1], 'chosen')
            self.assertEqual(runtime.call_args.args[1]['project_id'], 'internal-project')
            self.assertEqual(plan['provider_ownership']['course_matching'], 'user_device')

    def test_development_jev_flags_use_explicit_local_configuration(self):
        with tempfile.TemporaryDirectory() as folder, patch('jev_education.JevEducation') as jev, patch('provider_runtime.ProviderRuntime'), patch('expert_education.review_courses', side_effect=lambda catalog, brief, *args, **kwargs: brief):
            profile = Path(folder) / 'internal.json'
            profile.write_text(json.dumps({'provider': 'typesafe', 'project_id': 'internal-project'}))
            plan = self.run_plan(folder, ['--development-jev-profile', str(profile), '--development-jev-model', 'jev-test', '--allow-model-calls'])
            self.assertEqual(jev.call_args.args[1], 'jev-test')
            self.assertFalse(plan['provider_ownership']['user_jev_key_required'])


if __name__ == '__main__':
    unittest.main()
