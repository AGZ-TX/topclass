import json
import base64
import hashlib
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph
from gemini_education import GeminiEmbeddings, index


class RecordingRuntime:
    def __init__(self):
        self.calls = []

    def request(self, provider, model, operation, payload, **kwargs):
        self.calls.append((provider, model, operation, payload, kwargs))
        return {'embedding': {'values': [1] + [0] * 767}}

    def usage(self):
        return {'provider_remaining': 'unknown'}


class CompleteEmbeddingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.graph = Graph(Path(self.folder.name) / 'graph.db')
        self.runtime = RecordingRuntime()

    def tearDown(self):
        self.graph.close()
        self.folder.cleanup()

    def region(self, text):
        original = Path(self.folder.name) / 'original.txt'
        original.write_text(text)
        version = hashlib.sha256(original.read_bytes()).hexdigest()
        with self.graph.db:
            self.graph.node('source:one', 'source', 'Original source', {
                'original_path': str(original), 'content_hash': version, 'kind': '.txt'})
            self.graph.node('region:one', 'region', 'Original source', {
                'text': text, 'source_id': 'source:one', 'source_version': version})

    def test_every_character_in_long_region_is_indexed_and_resume_skips(self):
        text = ('A source method with conditions.\n' * 500) + 'ENDING_MARKER_δ'
        self.region(text)
        provider = GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime)
        result = index(self.graph, provider, ('region',))
        self.assertGreater(result['indexed'], 1)
        self.assertEqual(result['complete_nodes'], 1)
        units = [self.graph.get(row[0]) for row in self.graph.db.execute(
            "SELECT id FROM nodes WHERE kind='retrieval-unit'")]
        units.sort(key=lambda unit: unit['payload']['offset_start'])
        self.assertEqual(''.join(unit['payload']['text'] for unit in units), text)
        self.assertTrue(any('ENDING_MARKER_δ' in call[3]['content']['parts'][0]['text']
                            for call in self.runtime.calls))
        count = len(self.runtime.calls)
        result = index(self.graph, provider, ('region',))
        self.assertEqual(result['indexed'], 0)
        self.assertEqual(len(self.runtime.calls), count)

    def test_partial_budget_has_visible_gap_and_can_resume(self):
        self.region('abcδ ' * 4000)
        provider = GeminiEmbeddings(self.graph, max_requests=1, runtime=self.runtime)
        first = index(self.graph, provider, ('region',))
        self.assertEqual(first['complete_nodes'], 0)
        self.assertEqual(first['incomplete_nodes'], 1)
        provider = GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime)
        second = index(self.graph, provider, ('region',))
        self.assertEqual(second['complete_nodes'], 1)
        self.assertEqual(second['incomplete_nodes'], 0)

    def test_source_change_removes_old_unit_vectors(self):
        self.region('old methods ' * 1800)
        provider = GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime)
        index(self.graph, provider, ('region',))
        old = [row[0] for row in self.graph.db.execute(
            "SELECT id FROM nodes WHERE kind='retrieval-unit'")]
        self.region('Replacement original.')
        index(self.graph, provider, ('region',))
        self.assertFalse(self.graph.db.execute(
            'SELECT node_id FROM vectors WHERE node_id IN (' + ','.join('?' for _ in old) + ')', old).fetchall())

    def test_runtime_receives_model_format_and_accounting_estimate(self):
        provider = GeminiEmbeddings(self.graph, runtime=self.runtime)
        provider.query('find the source')
        call = self.runtime.calls[0]
        self.assertEqual(call[:3], ('google', 'gemini-embedding-2', 'embedContent'))
        self.assertNotIn('taskType', call[3])
        self.assertGreater(call[4]['estimated_tokens'], 0)
        self.assertEqual(provider.usage()['provider_remaining'], 'unknown')

    def test_multimodal_units_keep_original_image_and_all_text(self):
        image = Path(self.folder.name) / 'page.png'
        image.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))
        self.region('Original figure explanation. ' * 500)
        node = self.graph.get('region:one')
        with self.graph.db:
            self.graph.node(node['id'], node['kind'], node['label'], node['payload'] | {'image_path': str(image)})
        provider = GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime)
        result = index(self.graph, provider, ('region',))
        self.assertEqual(result['complete_nodes'], 1)
        for call in self.runtime.calls:
            parts = call[3]['content']['parts']
            self.assertEqual(parts[1]['inlineData']['mimeType'], 'image/png')
            self.assertEqual(base64.b64decode(parts[1]['inlineData']['data']), image.read_bytes())
            self.assertFalse(parts[0]['text'].startswith('task:'))

    def test_provider_deferral_retains_partial_coverage(self):
        from provider_runtime import ProviderDeferred
        self.region('Source methods ' * 1200)
        original = self.runtime.request
        count = [0]
        def deferred(*args, **kwargs):
            count[0] += 1
            if count[0] == 2:
                raise ProviderDeferred(100, 'Configured project budget')
            return original(*args, **kwargs)
        self.runtime.request = deferred
        result = index(self.graph, GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime), ('region',))
        self.assertEqual(result['indexed'], 1)
        self.assertEqual(result['incomplete_nodes'], 1)
        self.assertEqual(result['deferred']['next_attempt_at'], 100)
        self.runtime.request = original
        result = index(self.graph, GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime), ('region',))
        self.assertEqual(result['complete_nodes'], 1)

    def test_source_filter_applies_before_indexing_and_semantic_limit(self):
        self.region('Relevant original')
        with self.graph.db:
            self.graph.node('region:other', 'region', 'Other source', {
                'text': 'Unrelated original', 'source_id': 'source:other', 'source_version': 'other-version'})
            self.graph.put_vector('region:other', 'test-space', [1, 0])
            self.graph.put_vector('region:one', 'test-space', [0.8, 0.2])
        matches = self.graph.semantic([1, 0], 'test-space', ('region',), limit=1, source_ids=['source:one'])
        self.assertEqual([match['id'] for match in matches], ['region:one'])
        self.assertFalse(self.graph.semantic([1, 0], 'test-space', ('region',), source_ids=[]))
        result = index(self.graph, GeminiEmbeddings(self.graph, runtime=self.runtime), ('region',), source_ids=['source:one'])
        self.assertEqual(result['eligible_nodes'], 1)
        self.assertEqual(result['indexed'], 1)

    def test_cli_daily_limit_reduces_shared_profile_and_cannot_raise_it(self):
        from gemini_education import main
        profile_path = Path(self.folder.name) / 'profile.json'
        profile_path.write_text(json.dumps({'rpd': 5}))
        for requested, expected in ((2, 2), (20, 5)):
            with patch('provider_runtime.ProviderRuntime') as runtime, patch.object(sys, 'argv', [
                    'gemini_education.py', '--db', str(Path(self.folder.name) / 'graph.db'), '--profile', str(profile_path),
                    '--daily-cap', str(requested), 'usage']), contextlib.redirect_stdout(io.StringIO()):
                runtime.return_value.usage.return_value = {}
                main()
            self.assertEqual(runtime.call_args.args[1]['rpd'], expected)

    def test_changed_original_invalidates_cached_source_vectors_without_provider_calls(self):
        from source_education import register
        path = Path(self.folder.name) / 'supplied.txt'
        path.write_text('Original source teachings. ' * 400)
        source_id = register(self.graph, path, Path(self.folder.name) / 'sources', 'Supplied source', '1')
        provider = GeminiEmbeddings(self.graph, max_requests=30, runtime=self.runtime)
        index(self.graph, provider, ('region',), source_ids=[source_id])
        count = len(self.runtime.calls)
        Path(self.graph.get(source_id)['payload']['original_path']).write_text('Modified original')
        with self.assertRaisesRegex(ValueError, 'hash changed'):
            index(self.graph, provider, ('region',), source_ids=[source_id])
        self.assertEqual(len(self.runtime.calls), count)
        self.assertFalse(self.graph.db.execute('SELECT 1 FROM vectors').fetchone())
        self.assertFalse(self.graph.db.execute("SELECT 1 FROM embedding_coverage WHERE status='complete'").fetchone())
        self.assertTrue(self.graph.get(source_id))


if __name__ == '__main__':
    unittest.main()
