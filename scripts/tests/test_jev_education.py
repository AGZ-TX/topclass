import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from jev_education import JevEducation
from provider_runtime import ProviderFailure, ProviderRuntime


class JevTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.profile = {'provider': 'typesafe', 'project_id': 'user-account', 'account_mode': 'paid', 'enabled': True, 'rpm': 50, 'tpm': 100000, 'rpd': 500}

    def client(self, response, calls=None):
        def transport(*args):
            if calls is not None:
                calls.append(args)
            return response
        return JevEducation(ProviderRuntime(pathlib.Path(self.folder.name) / 'runtime.db', self.profile, transport=transport), model='jev-1.13.0')

    def test_all_typed_questions_and_resolved_model(self):
        response = {'model': 'jev-1.13.0', 'answers': {'route': {'type': 'choice', 'choice': 'unknown', 'probabilities': {'useful': .2, 'unknown': .8}, 'confidence': .6}, 'support': {'type': 'score', 'score': .75, 'legend': {'0': 'absent', '1': 'supported'}, 'probabilities': {'0': .25, '1': .75}, 'confidence': .5}, 'applies': {'type': 'noul', 'noul': .7}}, 'usage': {'input_tokens': 18, 'output_tokens': 8}}
        questions = {'route': {'type': 'choice', 'instructions': 'Relevant?', 'criteria': {'useful': 'Task-relevant original evidence', 'unknown': 'Cannot determine'}}, 'support': {'type': 'score', 'instructions': 'Support?', 'criteria': ['absent', 'supported']}, 'applies': {'type': 'noul', 'instructions': 'Applies?'}}
        calls = []
        client = self.client(response, calls)
        result = client.decide({'original': 'Source passage', 'anchor': 'page:3'}, questions, question_version='v1')
        self.assertEqual(result['resolved_model'], 'jev-1.13.0')
        self.assertNotIn('confidence', result['answers']['applies'])
        self.assertEqual(calls[0][3]['questions'], questions)
        client.decide({'original': 'Source passage', 'anchor': 'page:3'}, questions, question_version='v1')
        self.assertEqual(len(calls), 1)

    def test_relevance_helper_has_unknown_and_conflict(self):
        response = {'model': 'jev-1.13.0', 'answers': {'relevance': {'type': 'choice', 'choice': 'unknown', 'probabilities': {'relevant': 0, 'conflict': 0, 'irrelevant': 0, 'unknown': 1}, 'confidence': 1}}, 'usage': {'input_tokens': 10, 'output_tokens': 1}}
        calls = []
        result = self.client(response, calls).relevance('Task', 'Original source text', 'source:page3')
        self.assertEqual(result['answers']['relevance']['choice'], 'unknown')
        self.assertIn('conflict', calls[0][3]['questions']['relevance']['criteria'])

    def test_invalid_and_visual_state_rejected_before_call(self):
        client = self.client({})
        for state, questions in [({'inlineData': {'data': 'image'}}, {'q': {'type': 'noul', 'instructions': 'test'}}), ('text', {'q': {'type': 'choice', 'instructions': 'test', 'criteria': {'yes': None}}})]:
            with self.assertRaises(ValueError):
                client.decide(state, questions)

    def test_invalid_probability_distribution_never_becomes_decision(self):
        response = {'model': 'jev-1.13.0', 'answers': {'q': {'type': 'choice', 'choice': 'yes', 'probabilities': {'yes': 1.2, 'unknown': -.2}, 'confidence': 1}}, 'usage': {'input_tokens': 10, 'output_tokens': 1}}
        with self.assertRaises(ProviderFailure):
            self.client(response).decide('text', {'q': {'type': 'choice', 'instructions': 'test', 'criteria': {'yes': None, 'unknown': None}}})

    def test_context_limit_preserves_original_and_stops_before_call(self):
        calls = []
        client = self.client({}, calls)
        with self.assertRaises(ValueError):
            client.decide('a' * 100000, {'q': {'type': 'noul', 'instructions': 'test'}})
        self.assertEqual(calls, [])

    def test_version_changes_invalidate_decision_cache(self):
        calls = []
        response = {'model': 'jev-1.13.0', 'answers': {'q': {'type': 'noul', 'noul': .5}}, 'usage': {'input_tokens': 1, 'output_tokens': 1}}
        client = self.client(response, calls)
        for version in ['v1', 'v2']:
            client.decide('text', {'q': {'type': 'noul', 'instructions': 'test'}}, question_version=version)
        self.assertEqual(len(calls), 2)


if __name__ == '__main__':
    unittest.main()
