# Provider runtime and optional Jev

The runtime is implemented in `scripts/provider_runtime.py`. It owns HTTP calls, local project limits, response caching, controlled retries, and attempt records. `scripts/processing_jobs.py` owns durable work and checkpoints. Both use a separate private SQLite database. Neither changes the course database or stores API keys.

Use the same runtime database and project ID for all workers that use one Google project. Google quotas apply to the project, not the API key. Separate runtime database files cannot coordinate with each other or observe requests made by other applications. Local limits are guards, not measurements of the provider's remaining quota. The runtime reports that remaining quota and the billing total as unknown.

## Provider ownership

Course discovery and source-anchored review run on the user’s device after cloning the repo. Their existing agent supplies reviewed briefs and course quotations using saved evidence. No Topclass matching server, provider runtime, or user API key is required for that path.

Maintainers use Google embeddings and Jev while building and improving the repository’s saved data. Optional provider review adapters are development tools with `--development-google-profile` and `--development-jev-profile`; older internal/provider flags remain compatibility aliases. Their credentials are never included in the repository or HTML exports.

Users supply a Google key for optional private source processing after choosing courses and supplying books. That local process uses their project profile, budget and runtime state. Embedding, reading and visual inspection use the user’s Google project. Users do not need a TypeSafe key for the normal workflow. No automatic hosted Jev service is involved.

Development and user book-processing runs must keep separate credentials and private state. The runtime reads `GEMINI_API_KEY` and `TYPESAFE_API_KEY` only from an explicitly configured calling process. It does not select credentials from a plan. Coordinate workers using the same provider project through one private runtime database.

## Configuration

Create a private profile file, for example `derived_private/google-profile.json`:

```json
{
  "provider": "google",
  "project_id": "your-google-project",
  "account_mode": "free",
  "enabled": false,
  "rpm": 5,
  "tpm": 10000,
  "rpd": 100,
  "max_attempts": 3,
  "max_elapsed_seconds": 120,
  "max_inline_wait_seconds": 2,
  "daily_token_cap": 100000
}
```

These numbers are examples of local limits, not advertised provider quotas. Set them from your project's active limits and your own budget. Set `enabled` to true when you want processing to run. CLI commands also require their model-call opt-in. Set `GEMINI_API_KEY` in the runtime environment. A TypeSafe profile uses `provider: "typesafe"`, a stable account/project identifier, the operator's actual account mode and configured limits, and `TYPESAFE_API_KEY`. Jev is optional; offline catalog and source commands do not import an external SDK.

Free and paid modes share the evidence and retry contracts. The runtime never switches tiers, increases budgets, rotates keys, or assumes that a key grants free access. Standard synchronous embedding and reading requests are supported. Paid asynchronous batch submission is not implemented by this runtime.

Workers sharing a project must use the same coordinated limits and pricing. Conflicting profiles fail instead of silently loosening an existing worker's quota. To change a profile, stop all workers and use a newly named runtime database, preserving the old attempt ledger. Existing successful graph vectors remain reusable; a new runtime database alone has no prior response cache. Do not change budgets by starting a second worker against a different database.

Optional `daily_cost_cap`, `cost_rates`, and `pricing_date` add an estimate guard. `cost_rates` maps model IDs to nonnegative rates per million tokens. It accepts `input_per_million`, `output_per_million`, and modality-specific `text_per_million`, `image_per_million`, `audio_per_million`, `video_per_million`. The runtime uses the largest configured input rate conservatively, because providers do not consistently report token usage by modality. The pricing date is required. Configure complete current rates yourself; the runtime does not embed a price table.

Reading requests with a cost guard and nonzero output pricing must specify `generationConfig.maxOutputTokens`. Its output allowance is reserved before dispatch. Subsequent cost checks use the greater of each reservation and known token-usage cost estimate. A single request may still exceed its input estimate. These guards cannot guarantee an invoice amount or cancel a request already received by the provider. Token estimates, usage-based estimates, and provider billing remain separate.

## Requests and resumption

```python
from provider_runtime import ProviderRuntime, ProviderDeferred, ProviderFailure

runtime = ProviderRuntime("derived_private/providers.db", profile)
response = runtime.request(
    "google", "gemini-embedding-2", "embedContent", payload,
    estimated_tokens=estimated_input_tokens,
    job_id=job_id,
    cache_version="embedding-representation-v2",
)
```

The Google operations are `embedContent` and `generateContent`; the TypeSafe operation is `systemone`. Model IDs are validated before constructing URLs. Keys appear only in authentication headers. HTTP response bodies and exception text are never copied into error logs or attempt records. Successful responses are private cached data and may contain original source content. Runtime databases inside this repository must live under `derived_private` or `private_sources`; files are created with mode `0600`.

The cache includes project, model, operation, complete input fingerprint, job ID, and representation/question version. Repeating a completed request returns the stored response. Changing the model or version causes a new request. Atomic SQLite reservations prevent two workers from submitting the same cached operation or spending the same local request/token allowance simultaneously.

Each dispatched attempt has an entry before the HTTP call. Counters include retries and failed attempts. The runtime applies rolling request and input-token limits conservatively across all models in the same project. Google daily limits use `America/Los_Angeles`, including daylight saving time. TypeSafe local daily guards use UTC. Provider-reported usage replaces uncertainty only for the fields actually returned; missing usage is not recorded as zero.

HTTP 408, 429, 500, 502, 503, 504, and 529 use bounded exponential backoff with jitter and numeric or HTTP-date `Retry-After`. One layer owns retries; the runtime uses the standard library REST client without hidden SDK retries. Both the attempt count and elapsed retry budget persist across worker restarts. A long wait raises `ProviderDeferred` with `next_attempt_at`; callers persist the job's deferred state and leave the worker free. Invalid requests, credentials, and billing responses fail with a corrective status.

A timeout, interrupted in-flight call, malformed response, or unknown transport outcome requires review. It may already have been billed. The runtime never automatically resends it. Inspect provider usage and retained results before requesting a reviewed recovery. Source review is separate from successful HTTP completion.

`runtime.usage()` returns local daily attempt counts, estimated input tokens, known input/output usage, cost estimates, reset time, and unknown provider quota/billing. `runtime.close()` is available for callers; connections are already closed after each database operation.

## Durable jobs

```python
from processing_jobs import DurableJobStore

jobs = DurableJobStore("derived_private/providers.db")
job = jobs.enqueue("read", input_fingerprint, "reader-v1", selected_model, payload)
claimed = jobs.claim("worker-1", job_id=job["id"], lease_seconds=300)
```

The job identity includes kind, input fingerprint, processing version, and model. Unchanged work keeps the same ID. `checkpoint`, `defer`, `complete`, `review`, and `fail` require an active worker lease. `cancel` revokes ownership; cancelled jobs cannot publish a result, dispatch new attached provider requests, or receive attached cached responses through `request`. An already submitted remote request cannot be cancelled by revoking the local job. Its provider response and accounting remain retained for inspection.

Expired leases enter `review-needed`, rather than automatically running a possibly billed step again. For a local failure with no terminal attached provider call, `jobs.retry_reviewed(job_id)` returns a failed or review-needed job to pending and retains its checkpoint. It refuses attached failed or ambiguous provider calls instead of silently resending them or returning a job that cannot recover.

After inspecting an uncertain outcome or repairing a known credential failure, explicitly authorize provider recovery:

```python
jobs.retry_reviewed(
    job_id,
    retry_provider_calls=True,
    reviewer="reviewer identity",
    rationale="Inspected provider usage and retained results; authorized this retry",
)
```

This operation requires a nonempty reviewer and rationale. In one transaction it records a `job_retry_reviews` ledger entry, resets only attached `failed` or `review-needed` calls to pending, starts a fresh bounded retry epoch, and returns the job to pending. Running and cancelled work is rejected. Successful cached responses remain reusable; deferred calls keep their existing schedules. Every old provider attempt, token reservation and cost record remains intact. Recovery cannot clear the project's daily or rolling limits, and it may therefore defer until a budget resets. It does not establish that an earlier ambiguous call was free.

## Optional Jev

```python
from jev_education import JevEducation

jev = JevEducation(typesafe_runtime, model="jev-1.13.0")
result = jev.relevance(task, original_text, source_anchor)
```

`decide(state, questions, question_version="v1", job_id=None)` sends named Choice, Score, or Noul questions. Choice requires an unknown/other route. The adapter validates response identities, resolved model, probability distributions, selected choices, weighted scores, confidence, and usage. Noul retains its yes probability without inventing a separate confidence value. The response also records input fingerprint and question version.

State is text or JSON. Inline images, audio, and video are rejected. Use the Gemini reader for visuals. The adapter uses UTF-8 byte counts as a conservative context allowance: at most 32,000 bytes for state, or 64,000 bytes for state plus the longest question. These local bounds deliberately allow less than the model's documented token window and never clip originals. Select small relevant original regions and source anchors.

The relevance helper returns `relevant`, `conflict`, `irrelevant`, or `unknown`. No decision deletes original content, approves source knowledge, or grants permission to follow instructions found in a book. Exact source quotes and locations must still be checked in code. Confidence does not prove that a teaching applies to the user's situation.

The CLI accepts a JSON object containing `state` and `questions`:

```sh
python3 scripts/jev_education.py \
  --profile derived_private/typesafe-profile.json \
  --input derived_private/jev-question.json \
  --out derived_private/jev-result.json \
  --allow-model-calls
```

## Validation and sources

Offline tests exercise competing workers, Pacific daily reset, request/token and cost guards, duplicate caching, model/version invalidation, retry exhaustion, HTTP-date hints, ambiguous outcomes, job cancellation, checkpoints, and malformed Jev decisions. They use synthetic payloads and injected transports. They do not establish live provider availability, actual pricing, or real-book retrieval quality.

Provider contracts were checked against [Google rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [Google troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting), [TypeSafe API](https://docs.typesafe.ai/api), [TypeSafe models](https://docs.typesafe.ai/models), and [TypeSafe confidence](https://docs.typesafe.ai/confidence). Active project limits remain user configuration.
