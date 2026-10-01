import json
import datetime
import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from provider_runtime import ProviderDeferred, ProviderFailure, ProviderHTTPError, ProviderRuntime
from processing_jobs import DurableJobStore


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = pathlib.Path(self.folder.name) / 'runtime.db'
        self.now = [1790866800.0]
        self.profile = {'provider': 'google', 'project_id': 'test-project', 'account_mode': 'free', 'enabled': True, 'rpm': 100, 'tpm': 10000, 'rpd': 100, 'max_attempts': 3, 'max_elapsed_seconds': 120, 'max_inline_wait_seconds': 5}

    def runtime(self, transport, **changes):
        return ProviderRuntime(self.path, {**self.profile, **changes}, transport=transport, clock=lambda: self.now[0], sleeper=lambda seconds: self.now.__setitem__(0, self.now[0] + seconds), jitter=lambda: 0)

    def test_response_cache_and_model_change(self):
        calls = []
        def transport(*args):
            calls.append(args)
            return {'embedding': {'values': [1, 2]}, 'usageMetadata': {'promptTokenCount': 8}}
        runtime = self.runtime(transport)
        self.assertEqual(runtime.request('google', 'embedding', 'embedContent', {'a': 1}, estimated_tokens=10), runtime.request('google', 'embedding', 'embedContent', {'a': 1}, estimated_tokens=10))
        runtime.request('google', 'changed', 'embedContent', {'a': 1}, estimated_tokens=10)
        self.assertEqual(len(calls), 2)
        self.assertEqual(runtime.usage()['attempts'], 2)
        self.assertEqual(runtime.usage()['actual_input_tokens'], 16)
        self.assertIsNone(runtime.usage()['provider_remaining_quota'])

    def test_retry_each_attempt_accounted(self):
        calls = []
        def transport(*args):
            calls.append(args)
            if len(calls) < 3:
                raise ProviderHTTPError(429, retry_after=2)
            return {'ok': True}
        runtime = self.runtime(transport)
        runtime.request('google', 'reader', 'generateContent', {}, estimated_tokens=20)
        self.assertEqual(runtime.usage()['attempts'], 3)
        self.assertEqual(runtime.usage()['estimated_input_tokens'], 60)

    def test_long_retry_defers_and_resumes_without_restarting_attempt_count(self):
        calls = []
        def transport(*args):
            calls.append(args)
            if len(calls) == 1:
                raise ProviderHTTPError(529, retry_after=60)
            return {'ok': True}
        runtime = self.runtime(transport)
        with self.assertRaises(ProviderDeferred) as caught:
            runtime.request('google', 'reader', 'generateContent', {}, estimated_tokens=3)
        self.now[0] = caught.exception.next_attempt_at
        self.runtime(transport).request('google', 'reader', 'generateContent', {}, estimated_tokens=3)
        self.assertEqual(len(calls), 2)
        self.assertEqual(runtime.usage()['attempts'], 2)

    def test_terminal_and_ambiguous_errors_never_retry(self):
        for error in [ProviderHTTPError(403), TimeoutError('sensitive response')]:
            calls = []
            def transport(*args):
                calls.append(args)
                raise error
            runtime = self.runtime(transport)
            payload = {'case': type(error).__name__}
            for _ in range(2):
                with self.assertRaises(ProviderFailure) as caught:
                    runtime.request('google', 'reader', 'generateContent', payload)
                self.assertNotIn('sensitive', str(caught.exception))
            self.assertEqual(len(calls), 1)

    def test_two_connections_share_scope_limits(self):
        calls = []
        runtime = self.runtime(lambda *args: calls.append(args) or {'ok': True}, rpd=1)
        runtime.request('google', 'embedding', 'embedContent', {'first': True})
        second = self.runtime(lambda *args: calls.append(args) or {'ok': True}, rpd=1)
        with self.assertRaises(ProviderDeferred):
            second.request('google', 'reader', 'generateContent', {'second': True})
        self.assertEqual(len(calls), 1)
        self.assertEqual(second.usage()['attempts'], 1)

    def test_pending_call_blocks_duplicate_worker(self):
        entered, release = threading.Event(), threading.Event()
        calls = []
        def transport(*args):
            calls.append(args)
            entered.set()
            release.wait(3)
            return {'ok': True}
        first = self.runtime(transport)
        errors = []
        def run():
            try:
                first.request('google', 'reader', 'generateContent', {})
            except Exception as error:
                errors.append(error)
        thread = threading.Thread(target=run)
        thread.start()
        entered.wait(3)
        with self.assertRaises(ProviderDeferred):
            self.runtime(transport).request('google', 'reader', 'generateContent', {})
        release.set()
        thread.join(3)
        self.assertEqual(errors, [])
        self.assertEqual(len(calls), 1)

    def test_disabled_and_secrets_rejected_without_request(self):
        with self.assertRaises(ProviderFailure):
            self.runtime(lambda *args: self.fail('called'), enabled=False).request('google', 'reader', 'generateContent', {})
        with self.assertRaises(ValueError):
            self.runtime(None, api_key='secret')

    def test_pacific_daily_reset_and_atomic_budget_across_workers(self):
        self.now[0] = datetime.datetime(2026, 10, 1, 6, 59, tzinfo=datetime.timezone.utc).timestamp()
        calls, errors = [], []
        runtimes = [self.runtime(lambda *args: calls.append(args) or {'ok': True}, rpd=1) for _ in range(2)]
        barrier = threading.Barrier(2)
        def run(index):
            barrier.wait()
            try:
                runtimes[index].request('google', 'reader', 'generateContent', {'id': index})
            except ProviderDeferred as error:
                errors.append(error)
        threads = [threading.Thread(target=run, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(3)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(errors), 1)
        self.assertEqual(runtimes[0].usage()['day'], '2026-09-30')
        self.now[0] += 61
        self.assertEqual(runtimes[0].usage()['day'], '2026-10-01')
        runtimes[0].request('google', 'reader', 'generateContent', {'id': 3})
        self.assertEqual(len(calls), 2)

    def test_profile_limits_cannot_disagree_and_private_permissions(self):
        self.runtime(lambda *args: {'ok': True}, rpd=1)
        with self.assertRaises(ValueError):
            self.runtime(lambda *args: {'ok': True}, rpd=2)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_retry_after_http_date_and_exhaustion(self):
        from provider_runtime import retry_delay
        self.assertEqual(retry_delay('Thu, 01 Oct 2026 07:00:00 GMT', 1790837940), 60)
        calls = []
        def transport(*args):
            calls.append(args)
            raise ProviderHTTPError(500)
        runtime = self.runtime(transport)
        with self.assertRaises(ProviderFailure):
            runtime.request('google', 'reader', 'generateContent', {})
        self.assertEqual(len(calls), 3)
        with self.assertRaises(ProviderFailure):
            runtime.request('google', 'reader', 'generateContent', {})
        self.assertEqual(len(calls), 3)

    def test_cancelled_job_blocks_billing(self):
        store = DurableJobStore(self.path, clock=lambda: self.now[0])
        job = store.enqueue('read', 'fingerprint', 'v1', 'reader')
        store.cancel(job['id'])
        with self.assertRaises(ProviderFailure):
            self.runtime(lambda *args: self.fail('called')).request('google', 'reader', 'generateContent', {}, job_id=job['id'])

    def test_cancelled_job_cannot_receive_cached_provider_result(self):
        store = DurableJobStore(self.path, clock=lambda: self.now[0])
        job = store.enqueue('read', 'fingerprint', 'v1', 'reader')
        calls = []
        runtime = self.runtime(lambda *args: calls.append(args) or {'ok': True})
        runtime.request('google', 'reader', 'generateContent', {}, job_id=job['id'])
        store.cancel(job['id'])
        with self.assertRaisesRegex(ProviderFailure, 'cancelled'):
            runtime.request('google', 'reader', 'generateContent', {}, job_id=job['id'])
        self.assertEqual(len(calls), 1)
        self.assertEqual(runtime.usage()['attempts'], 1)

    def test_reviewed_credential_recovery_resets_epoch_preserves_usage_and_cache(self):
        from processing_jobs import connect

        store = DurableJobStore(self.path, clock=lambda: self.now[0])
        job = store.enqueue('read', 'credential-repair', 'v1', 'reader')
        store.claim('first', job_id=job['id'])
        calls, repaired = [], [False]
        def transport(provider, model, operation, payload):
            calls.append(payload)
            if payload.get('repair') and not repaired[0]:
                raise ProviderHTTPError(403)
            return {'ok': True, 'usageMetadata': {'promptTokenCount': 5, 'candidatesTokenCount': 2}}
        runtime = self.runtime(transport, max_attempts=1,
            daily_cost_cap=.1, cost_rates={'reader': {'input_per_million': 1, 'output_per_million': 1}}, pricing_date='2026-10-01')
        cached = {'generationConfig': {'maxOutputTokens': 10}, 'cached': True}
        failed = {'generationConfig': {'maxOutputTokens': 10}, 'repair': True}
        runtime.request('google', 'reader', 'generateContent', cached, estimated_tokens=10, job_id=job['id'])
        with self.assertRaises(ProviderFailure) as caught:
            runtime.request('google', 'reader', 'generateContent', failed, estimated_tokens=10, job_id=job['id'])
        store.fail(job['id'], 'first', str(caught.exception))
        with self.assertRaisesRegex(ValueError, 'explicit'):
            store.retry_reviewed(job['id'])
        with self.assertRaisesRegex(ValueError, 'reviewer'):
            store.retry_reviewed(job['id'], retry_provider_calls=True)
        self.assertEqual(store.get(job['id'])['state'], 'failed')
        self.now[0] += 300
        reviewed = store.retry_reviewed(job['id'], retry_provider_calls=True,
            reviewer='fixture-reviewer', rationale='Credentials repaired; reviewed provider request status')
        self.assertEqual(reviewed['state'], 'pending')
        with connect(self.path) as connection:
            review = connection.execute('SELECT * FROM job_retry_reviews WHERE job_id=?', (job['id'],)).fetchone()
            self.assertEqual(review['reviewer'], 'fixture-reviewer')
            prior = json.loads(review['previous_provider_calls'])
            self.assertEqual([item['state'] for item in prior], ['failed'])
            self.assertEqual(prior[0]['attempts'], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM provider_calls WHERE state='completed'").fetchone()[0], 1)
            reset = connection.execute("SELECT attempts,started_at FROM provider_calls WHERE state='pending'").fetchone()
            self.assertEqual(reset['attempts'], 0)
            self.assertEqual(reset['started_at'], self.now[0])
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM provider_attempts').fetchone()[0], 2)
        repaired[0] = True
        store.claim('recovered', job_id=job['id'])
        runtime.request('google', 'reader', 'generateContent', cached, estimated_tokens=10, job_id=job['id'])
        self.assertEqual(len(calls), 2)
        runtime.request('google', 'reader', 'generateContent', failed, estimated_tokens=10, job_id=job['id'])
        self.assertEqual(len(calls), 3)
        self.assertEqual(runtime.usage()['attempts'], 3)
        self.assertEqual(runtime.usage()['actual_input_tokens'], 10)
        self.assertAlmostEqual(runtime.usage()['estimated_cost'], .00006)

    def test_ambiguous_recovery_requires_review_and_cannot_clear_daily_budget(self):
        store = DurableJobStore(self.path, clock=lambda: self.now[0])
        job = store.enqueue('read', 'ambiguous-repair', 'v1', 'reader')
        store.claim('first', job_id=job['id'])
        calls = []
        def transport(*args):
            calls.append(args)
            if len(calls) == 1:
                raise TimeoutError('Unknown fixture outcome')
            return {'ok': True}
        runtime = self.runtime(transport, rpd=1)
        with self.assertRaises(ProviderFailure) as caught:
            runtime.request('google', 'reader', 'generateContent', {}, job_id=job['id'])
        store.fail(job['id'], 'first', str(caught.exception))
        with self.assertRaisesRegex(ValueError, 'explicit'):
            store.retry_reviewed(job['id'])
        with self.assertRaises(ValueError):
            store.retry_reviewed(job['id'], retry_provider_calls=True, reviewer='reviewer', rationale='')
        store.retry_reviewed(job['id'], retry_provider_calls=True, reviewer='reviewer',
            rationale='Inspected possible billed outcome and explicitly authorized recovery')
        store.claim('recovered', job_id=job['id'])
        with self.assertRaises(ProviderDeferred) as deferred:
            runtime.request('google', 'reader', 'generateContent', {}, job_id=job['id'])
        self.assertEqual(len(calls), 1)
        self.assertEqual(runtime.usage()['attempts'], 1)
        store.defer(job['id'], 'recovered', deferred.exception.next_attempt_at, deferred.exception.reason)
        self.now[0] = deferred.exception.next_attempt_at
        store.claim('after-reset', job_id=job['id'])
        self.assertEqual(runtime.request('google', 'reader', 'generateContent', {}, job_id=job['id']), {'ok': True})
        self.assertEqual(len(calls), 2)
        from processing_jobs import connect
        with connect(self.path) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM provider_attempts').fetchone()[0], 2)

    def test_recovery_rejects_running_provider_call_and_cancelled_job(self):
        store = DurableJobStore(self.path, clock=lambda: self.now[0])
        job = store.enqueue('read', 'in-flight', 'v1', 'reader')
        store.claim('worker', job_id=job['id'])
        runtime = self.runtime(lambda *args: {'ok': True})
        runtime._reserve('in-flight-call', 'google', 'reader', 'generateContent', 10, job['id'])
        store.fail(job['id'], 'worker', 'fixture job failure while call still running')
        with self.assertRaisesRegex(ValueError, 'running'):
            store.retry_reviewed(job['id'], retry_provider_calls=True, reviewer='reviewer', rationale='Reviewed')
        store.cancel(job['id'])
        with self.assertRaisesRegex(ValueError, 'failed'):
            store.retry_reviewed(job['id'], retry_provider_calls=True, reviewer='reviewer', rationale='Reviewed')

    def test_known_usage_updates_cost_guard_and_output_is_reserved(self):
        calls = []
        profile = {'daily_cost_cap': .0002, 'cost_rates': {'reader': {'input_per_million': 1, 'output_per_million': 1}}, 'pricing_date': '2026-10-01'}
        runtime = self.runtime(lambda *args: calls.append(args) or {'usageMetadata': {'promptTokenCount': 200, 'candidatesTokenCount': 30}}, **profile)
        runtime.request('google', 'reader', 'generateContent', {'generationConfig': {'maxOutputTokens': 30}}, estimated_tokens=10)
        self.assertAlmostEqual(runtime.usage()['estimated_cost'], .00004)
        self.assertAlmostEqual(runtime.usage()['usage_based_cost_estimate'], .00023)
        with self.assertRaises(ProviderDeferred):
            runtime.request('google', 'reader', 'generateContent', {'generationConfig': {'maxOutputTokens': 30}, 'second': True}, estimated_tokens=10)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(ProviderFailure):
            runtime.request('google', 'reader', 'generateContent', {}, estimated_tokens=10)

    def test_invalid_caps_and_rates(self):
        for changes in [{'enabled': 'yes'}, {'daily_token_cap': float('nan')}, {'daily_cost_cap': -1}, {'cost_rates': {'reader': {'input_per_million': float('inf')}}, 'pricing_date': '2026-10-01'}, {'cost_rates': {'reader': {'output_per_million': 1}}, 'pricing_date': '2026-10-01'}]:
            with self.assertRaises(ValueError):
                self.runtime(None, **changes)

    def test_expired_inflight_request_retains_ambiguous_attempt(self):
        runtime = self.runtime(lambda *args: {'ok': True})
        from processing_jobs import canonical, connect
        import hashlib
        identity = hashlib.sha256(canonical([runtime.scope, 'reader', 'generateContent', {}, None, 'v1']).encode()).hexdigest()
        runtime._reserve(identity, 'google', 'reader', 'generateContent', 10, None)
        self.now[0] += 100
        with self.assertRaises(ProviderFailure):
            runtime.request('google', 'reader', 'generateContent', {})
        with connect(self.path) as connection:
            self.assertEqual(connection.execute('SELECT state FROM provider_calls WHERE id=?', (identity,)).fetchone()['state'], 'review-needed')
        self.assertEqual(runtime.usage()['attempts'], 1)

    def test_request_pacing_and_large_request_do_not_consume_attempts(self):
        runtime = self.runtime(lambda *args: {'ok': True}, tpm=10, rpm=1)
        runtime.request('google', 'reader', 'generateContent', {'first': True}, estimated_tokens=5)
        with self.assertRaises(ProviderDeferred):
            runtime.request('google', 'reader', 'generateContent', {'second': True}, estimated_tokens=5)
        with self.assertRaises(ProviderFailure):
            runtime.request('google', 'reader', 'generateContent', {'large': True}, estimated_tokens=11)
        self.assertEqual(runtime.usage()['attempts'], 1)

    def test_http_authentication_never_enters_ledger_or_error_body(self):
        import io
        import urllib.error
        runtime = ProviderRuntime(self.path, self.profile, clock=lambda: self.now[0])
        secret = 'fixture-provider-key'
        error = urllib.error.HTTPError('https://example.test', 403, 'Forbidden', {}, io.BytesIO(secret.encode()))
        with mock.patch.dict('os.environ', {'GEMINI_API_KEY': secret}, clear=True), mock.patch('urllib.request.urlopen', side_effect=error) as transport:
            with self.assertRaises(ProviderFailure) as caught:
                runtime.request('google', 'reader', 'generateContent', {}, estimated_tokens=1)
        self.assertNotIn(secret, str(caught.exception))
        request = transport.call_args.args[0]
        self.assertEqual(request.get_header('X-goog-api-key'), secret)
        self.assertNotIn(secret, request.full_url)
        from processing_jobs import canonical, connect
        with connect(self.path) as connection:
            stored = canonical([dict(row) for row in connection.execute('SELECT * FROM provider_attempts')])
            stored += canonical([dict(row) for row in connection.execute('SELECT * FROM provider_calls')])
        self.assertNotIn(secret, stored)

    def test_missing_key_preflight_leaves_attempt_ledger_empty(self):
        runtime = ProviderRuntime(self.path, self.profile)
        with mock.patch.dict('os.environ', {}, clear=True):
            with self.assertRaises(ProviderFailure):
                runtime.request('google', 'reader', 'generateContent', {})
        self.assertEqual(runtime.usage()['attempts'], 0)


class JobTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.now = [1000.0]
        self.store = DurableJobStore(pathlib.Path(self.folder.name) / 'jobs.db', clock=lambda: self.now[0])

    def test_identity_claim_checkpoint_resume_and_model_change(self):
        job = self.store.enqueue('read', 'fingerprint', 'v1', 'model', {'region': 'r1'})
        self.assertEqual(job['id'], self.store.enqueue('read', 'fingerprint', 'v1', 'model')['id'])
        self.assertNotEqual(job['id'], self.store.enqueue('read', 'fingerprint', 'v1', 'model2')['id'])
        claimed = self.store.claim('worker', lease_seconds=20)
        self.store.checkpoint(claimed['id'], 'worker', {'page': 4})
        self.store.defer(claimed['id'], 'worker', 1050, 'quota')
        self.store.cancel(self.store.enqueue('read', 'other', 'v1', 'model')['id'])
        self.now[0] = 1050
        resumed = self.store.claim('second', job_id=claimed['id'])
        self.assertEqual(resumed['checkpoint'], {'page': 4})
        self.store.complete(resumed['id'], 'second', {'regions': 4})
        self.assertIsNone(self.store.claim('third', job_id=resumed['id']))

    def test_cancelled_job_cannot_be_published_and_expired_lease_requires_review(self):
        job = self.store.enqueue('read', 'fingerprint', 'v1', 'model')
        self.store.claim('worker', lease_seconds=10)
        self.store.cancel(job['id'])
        with self.assertRaises(ValueError):
            self.store.complete(job['id'], 'worker', {})
        expired = self.store.enqueue('read', 'different', 'v1', 'model')
        self.store.claim('worker', lease_seconds=10)
        self.now[0] = 1011
        self.assertIsNone(self.store.claim('second'))
        self.assertEqual(self.store.get(expired['id'])['state'], 'review-needed')


if __name__ == '__main__':
    unittest.main()
