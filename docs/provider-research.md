# Provider research and implementation direction

Checked 1 October 2026 against official Google and TypeSafe documentation. This is a research assessment and design direction, not a completed implementation proposal. No provider calls or supplied-book trials were performed.

## Mission and source access

The user's goal is for agents to help people discover and apply the workflows, thinking processes, methods, skills, advice, and other teachings in university course materials. The critical path runs from the user's task to relevant original material, then to useful application and checks of proposed work against that evidence.

Keep original sources as the retrieval authority. Generated labels and graph connections provide navigation and must retain source anchors. Do not build a substitute corpus of book summaries. Preserve source versions, meaningful visuals, conditions, exceptions, and conflicting teachings. Adapt processing to actual content, including useful regions outside any current label set.

## Google Embedding 2

Google documents `gemini-embedding-2` as multimodal. Current input limits include 8,192 tokens, six images, or one PDF of up to six pages. Recommended dimensions are 768, 1536, and 3072. Text retrieval uses task-prefixed queries and title/text document formatting; multimodal text should omit task prefixes. The older `task_type` parameter is unsupported. Multiple parts aggregate into one vector; separate embedding requests preserve separate retrieval units. See [embeddings](https://ai.google.dev/gemini-api/docs/embeddings).

Proposed contract: retain one stable source-region identity per vector; record model, dimensions, representation version, and source fingerprint. Choose boundaries from document structure and actual content. Preserve an exact source pointer whenever an embedding representation is bounded. A changed source or representation invalidates its dependent index. Retrieved text and images must come from originals rather than vector representations.

## Google free and paid access

Google lists free standard access for Embedding 2. Paid standard prices currently distinguish text, image, audio, and video inputs. Paid batch prices are lower; free batch is unavailable. The pricing table also distinguishes data use: free-tier inputs may be used to improve Google's products; paid-tier inputs are not. These are onboarding-relevant facts for users supplying books. See [pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-embedding-2).

Google applies request and token limits per project, not per key. Daily request limits reset at midnight Pacific time. Active limits vary with the project's tier and are visible in AI Studio; published limits are not guaranteed capacity. See [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).

Proposed contract: users configure a provider profile for their Google project and account mode. Do not infer billing status or remaining quota from a key's shape. Pace requests and tokens across workers using the same project profile. Keep application counters distinct from provider quota and report unobserved remaining quota as unknown. Do not rotate keys to bypass a project limit. Retain progress and defer work when the provider limit or the user's budget is reached. Paid mode permits configured higher throughput and eligible batching, without an automatic spending increase.

Google recommends bounded exponential backoff with jitter for transient failures. Invalid requests, access errors, and depleted credits require correction rather than repeated retries. See [troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting).

Proposed contract: one retry owner, explicit attempt and elapsed-time budgets, durable next-attempt times, and cancellation. Retry attempts count against local budgets; ambiguous failures may already have incurred charges. Queue long waits rather than holding a worker indefinitely. Keep dollar estimates distinct from provider billing and label their pricing date.

The [Batch API](https://ai.google.dev/gemini-api/docs/batch-api) supports asynchronous embedding work with separate job handling. Proposed paid batch support must retain per-item identities, reconcile partial failures, and resume only missing items. A successful batch submission is not a completed index.

## Optional TypeSafe Jev

The official endpoint is `POST https://api.typesafe.ai/v1/systemone` with Bearer authentication, a state, a model, and named typed questions. Choice selects among options; Score evaluates a descriptive rubric; Noul returns a yes probability. Responses include model identity and token usage. See [API reference](https://docs.typesafe.ai/api).

Jev accepts text and structured textual state, with no image, audio, or video input. Use relevant original text and source identifiers in the state; keep questions separate. Visual content still requires visual reading. See [state](https://docs.typesafe.ai/concepts/state).

Current model documentation lists `jev-1.13.0`, input-token pricing, adjustable request/token rate limits, and context limits. `jev-latest` can change its target; the response identifies the resolved version. Pin versions where review thresholds depend on model behavior. The inspected official docs do not establish a continuing free Jev tier. Do not promise one. See [models](https://docs.typesafe.ai/models).

Proposed uses: content routing, testing independently proposed labels, reranking a retrieved source shortlist, checking whether source context supports a claim, and examining candidate graph links. Group independent questions over the same bounded state when appropriate. Include an explicit unknown or other route for classification. Preserve rejected and uncertain candidates; optional Jev must not decide which source regions cease to exist.

The user selected a configurable Gemini reading model, using the Google key, for open-ended discovery and visual inspection. Jev evaluates supplied decisions; it does not generate new concept names or perform visual inspection. TypeSafe documents limitations involving generation, precise arithmetic, indirection, and large irrelevant states. Keep exact arithmetic, source matching, and structural invariants in code. See [model limitations](https://docs.typesafe.ai/model-jaggedness/jev-1.13).

Choice and Score expose confidence derived from their distributions; Noul has no separate confidence field. Review boundaries depend on the use case and must be tested on relevant content. A confident answer is not proof of source fidelity. See [confidence](https://docs.typesafe.ai/confidence).

The Python SDK supports configurable retry counts, backoff, jitter, Retry-After handling, and an elapsed-time limit. Prevent hidden SDK retries plus application retries from multiplying calls or bypassing budgets. See [retry policy](https://docs.typesafe.ai/sdk/python/api/retries). The SDK reads `TYPESAFE_API_KEY`; dependency installation and keys can remain optional. See [Python SDK](https://docs.typesafe.ai/sdk/python).

## Applying teachings during agent work

TypeSafe's [RAG passage cookbook](https://docs.typesafe.ai/cookbooks/classifying_rag_passages) separates relevance, usable evidence, conflict, and attempts to control the answering system. Its sample thresholds are corpus-specific. Teaching a procedure is normal source content; evaluate attempts to override the agent separately. A classifier is not a security boundary.

TypeSafe's [citation cookbook](https://docs.typesafe.ai/cookbooks/citation_check) checks exact source presence before judging support from surrounding context. Topclass should keep this separation when checking an agent's recommendation: a real quote can still be misapplied.

Proposed agent access should support discovering task-relevant teachings, reading original regions, following supported connections, and examining proposed work against the retrieved evidence. Return source anchors and original content alongside applicable context and explicit gaps. Keep source-stated guidance separate from the agent's application to the user's task. A conflict should lead to comparison of conditions and sources, not silent consensus. A missing match should remain an evidence gap.

Useful validation cases include a method spanning several pages, a diagram needed to understand the method, a contraindicating passage, conflicting editions, an irrelevant but similar passage, and a useful example outside existing categories. Measure retrieval fidelity and practical source use; do not claim performance gains from merely creating an index.

## Current code assessment

- `scripts/gemini_education.py` already uses the selected model, user-provided `GEMINI_API_KEY`, retrieval text formatting, multimodal page inputs, fingerprint caching, and compatible embedding spaces.
- Its request caps are local UTC-day counters inside one database. They do not provide Google project-wide pacing, token accounting, or Pacific-day quota handling. The output already labels provider quota unknown; preserve that honesty.
- Its HTTP failures stop without a bounded retry policy. Resumption is possible for stored vectors, but there is no durable automated job queue.
- The current representation bounds native text to 4,000 bytes. Original content remains stored, but improved retrieval needs structure-aware units, context expansion, and visible indexing gaps rather than silent representation clipping.
- Source registration and map/refine job contracts exist in `scripts/source_education.py`. Automated reading, open-ended discovery, and reviewed source-index publication still need orchestration.
- No Jev adapter exists. Add it behind an optional interface, with per-user credentials, budgets, response validation, model/version tracking, and bounded retries.
- PageIndex tree access exists. Its current generated-summary handling requires revision against the user's direct-source requirement. Assess summary-free navigation support before selecting configuration; do not invent SDK flags or claim compatibility without checking.
- Automatic use of teachings during an agent's work is part of the target mission. Agent tools and checks must still be implemented and validated against real supplied materials.

## Credential and execution direction

For local operation, obtain user keys from secret runtime configuration. Do not place keys in database payloads, source files, exported jobs, URLs, or logs. A hosted version needs isolation between users for source content, credentials, retrieval indexes, and provider budgets. The deployment shape is still open.

Use durable jobs with fingerprints, atomic publication, checkpoints, and explicit pending, running, deferred, review-needed, failed, and completed states. A source may become searchable before all processing is complete if its gaps remain visible. Reviewed metadata must never conceal an unread original region. Cache source indexes and Jev decisions by content and model/question version, retaining lineage across corrections.

The reading-model profile must name the user-selected Gemini model and its supported inputs and response contract. Track reading-model quota, token use, and estimated cost separately from Embedding 2. Preserve source anchors in discovered labels and connections; reject fabricated locations and validate structured results before publication. Model unavailability or insufficient visual capability should defer the affected job with a clear reason instead of silently substituting a model or flattening meaningful visuals.

Provider choices are settled: Embedding 2, a configurable Gemini reading model, and optional Jev. Review policy and deployment shape remain open. No paid call or source upload is authorized by merely writing this assessment.
