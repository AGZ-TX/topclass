# Technical proposal: expert education and direct source memory

Status: beginning-flow implementation and provider/source runtime foundations delivered. Independent course-flow validation completed with documented fixes and remaining matching limits. Real-book trials and further digesting improvements are deferred to follow the user's matching-first priority. Provider documentation was checked on 1 October 2026.

## Implementation and current validation

`scripts/expert_education.py` is the implemented beginning-flow command. It accepts plain descriptions or a host-reviewed brief, loads the compact book-covered projection, and exports must-have/supplemental choices and a materials handoff. Bookless leads receive no usable status or coverage credit and can be exported to an enrichment backlog. Model mode requires explicitly accepted, locally anchored course/capability reviews.

The separate provider runtime coordinates project limits, controlled retries, usage, private caches and durable jobs. Optional Jev and the configurable Gemini structured reader are integrated into course review. Complete embedding units replace silent clipping. Source reader and original retrieval foundations are implemented, but real-book trials remain deferred. The original graph schema and catalog data are preserved. No new catalog database migration was needed.

The final isolated release suite passed all 779 tests after matching and provider review fixes. Another agent's concurrent database and bubble-map edits were excluded. A fresh repo-only reviewer exercised three real saved-data CLI descriptions and host/model review fixtures, passing 74 saved-data checks; see [course-product validation](../reports/2026-10-01-course-product-validation.md) and [implementation notes](../notes/2026-10-01-coder-expert-education.md).

Live Jev validation passed: three requests recorded 1,312 input tokens and 162 output tokens, with a usage-based cost estimate of $0.000055104 at the configured rate. This is an estimate, not a balance query or invoice. Both provided Google credentials failed with `API_KEY_INVALID`, independently confirmed through model-list requests. Google request format and reader contracts pass offline tests; live Google course review and embedding success remain unverified.

See [education guide](../expert-education.md), [provider controls](../provider-runtime.md), and [source-memory foundations](../source-memory.md). Remaining work includes real model-quality trials with valid Google credentials, relevant-book coverage enrichment, user review decisions, and later real-book retrieval and application validation.

## 1. Outcome and scope

Topclass helps agents guide users with the best practices, methods, and workflows taught in university courses. Agents draw directly from the original learning materials to help users make better decisions, build skills, and improve their work.

- [x] A plain description produces an editable expert brief, then useful must-have and supplemental course choices with documented materials and clear gaps.
- [x] User-supplied keys support Google Embedding 2, a user-selected Gemini reading model, and optional TypeSafe Jev.
- [ ] Source memory returns original text and meaningful visuals with their context and source locations. Book summaries do not become the retrieval authority.

The first release repairs the flow through the materials report and adds the requested provider/runtime adapters. The user now prioritizes validating domain matching before further digesting work. Keep the same twelve universities, preserved baseline, and exact source evidence. Book acquisition, automatic privileged hooks, a new hosted platform, and professional-performance claims are outside this change.

Success means the tested descriptions produce useful documented choices, incorrect-topic matches are detected, every recommended material retains evidence or an explicit gap, and repeated runs retain source identities. Provider checks must show resumption, bounded attempts, credential isolation, and accurate local accounting. Real educational quality still requires review; word overlap cannot serve as its score.

## 2. Context and evidence

The user should not need to know course codes or create a specialty list. The system should explain what the agent needs to learn for the intended work, identify relevant course evidence, and give the user a clear acquisition report.

See [confirmed workflow](../notes/2026-10-01-expert-education-workflow.md), [provider research](../provider-research.md), [provider review](../reports/2026-10-01-provider-review.md), and [independent flow review](../reports/2026-10-01-beginning-flow-review.md).

Before implementation, the education suite passed 67 tests. A baseline trial returned nine undifferentiated course candidates, eight material groups, and 32 gaps. A role-only brief failed validation. Changing only the role did not change the selected courses. These tests showed contract behavior, not good course-selection quality.

The independent agent started with repository context only and built new databases. The full graph passed integrity and preservation checks, with 97,120 course nodes and 43,534 assignment nodes. Its database was 5.79 GiB. File creation and commit times indicate approximately five minutes eight seconds; this was not a separately instrumented elapsed-time measurement. The build showed counts only at completion.

| Fresh full-map case | Course candidates | Acquisition candidates | Gap records |
|---|---:|---:|---:|
| Embedded robotics | 16 | 0 | 48 |
| Public-health evidence | 15 | 0 | 44 |
| Historical research | 10 | 0 | 30 |
| Robotics requiring material evidence | 14 | 37 | 38 |

All six requirements in each default full plan received `candidate-match`, although sensor calibration matched probability calibration and public-health communication matched nuclear licensing. These statuses are labelled lexical matches, not verified learning outcomes. The full plans demonstrate that both task-context review and material fallback need repair. Requiring a material record finds acquisition candidates but does not establish task fit or exact edition identity.

The independent review also produced a manually reviewed robotics course/material handoff and contrasting-domain examples. Those give representative saved evidence for regression tests, rather than a universal best curriculum. The test used the catalog snapshot available during the review; ongoing enrichment may change later counts. No live provider or supplied-book trial was performed.

## 3. Requirements

### User flow

- [x] Accept a plain expert description including tasks, intended outputs, tools, and exclusions. Keep the original description in the brief. Ask only for materially missing information; otherwise show explicit assumptions.
- [x] Separate essential capabilities, supporting foundations, and useful additional learning. Allow new domains and combinations; do not impose a closed profession list.
- [x] Select courses using their documented descriptions and source context. Record why each course fits, which capability it supports, and what evidence remains insufficient.
- [x] Assign Topclass selection tiers: must-have, supplemental, alternative, or review-needed. Keep university-stated degree roles and reading roles separate.
- [x] Return exact documented titles, authors, editions, ISBN evidence, source dates/URLs, and acquisition gaps. Distinguish missing reading evidence from an explicit no-textbook statement.
- [x] Deduplicate acquisition items only with verified identity/edition evidence. Preserve all course assignment links and candidate conflicts.
- [ ] When a preferred relevant course lacks reading evidence, show a relevant documented alternative, its differences, and the remaining capability gap. Bookless leads and book-backed alternatives are separate today; an explicit replacement comparison still needs implementation.
- [x] Stop the beginning flow at an actionable materials report; mark sources not supplied and not processed.

### Source memory and providers

- [x] Cover complete source regions through suitable retrieval units, with parent context and page images. Preserve content that falls outside existing labels.
- [x] Keep generated topics and graph relationships anchored and reviewable. Separate source statements, interpretation, and application to a user's task.
- [x] Use `gemini-embedding-2` with versioned representation and dimensions. Use the selected Gemini reader for visual inspection and open-ended discovery. Jev is optional and text-only.
- [x] Apply free/paid modes, project profiles, configurable local budgets, request/token pacing, bounded retries, and durable deferral. Do not infer billing tier from the key.
- [x] Keep credentials out of source code, database payloads, URLs, logs, and exports. Keep supplied books and all derived content private.

### Reliability and observability

Persist job state and checkpoints before reporting success. Validate structured output and source references locally. Record model IDs, input fingerprints, question/schema versions, attempts, token usage when available, elapsed time, and status. Estimates must name their pricing date and remain separate from billing and provider quota.

Use existing Python and SQLite foundations. Measure cold-start build time, output sizes, peak memory, and warm search time on the saved catalog. No latency target is promised before that measurement. A full evidence-graph import must not be the only way to select courses.

## 4. Architecture before implementation

```mermaid
flowchart LR
    B[Manually prepared JSON brief] --> S[SQLite search and word matching]
    C[Saved catalog and material ledgers] --> G[Full evidence graph build]
    G --> S
    S --> P[Candidate JSON plan]
    P --> M[Manual materials report]
    K[User Google key] --> E[Optional embedding adapter]
    E --> S
```

`education_selection.py` matches specialties and deliverables, with bounded candidate search and honest coverage gaps. It does not interpret the role or assign the requested tiers. `education_graph.py` imports saved evidence and supplies local search. `gemini_education.py` supplies embedding calls and vector search. `source_education.py` exports and imports map/refine jobs. `pageindex_education.py` supplies optional document-tree navigation. This describes the pre-change architecture. The implemented provider adapters, reader, jobs and education command are documented below and in their operational guides.

## 5. Proposed design

### 5.1 Flow

```mermaid
flowchart TD
    D[Plain expert description] --> B[Editable capability brief]
    B --> R[Retrieve documented course candidates]
    R --> V[Check task fit and source context]
    V --> T[Must-have and supplemental selections]
    T --> M[Materials report with alternatives and gaps]
    M --> U[User supplies originals]
    U --> J[Resumable adaptive reading jobs]
    J --> I[Original-source search and navigation views]
    I --> A[Agent retrieves teachings and checks proposed work]
```

The course path and supplied-book path share evidence contracts. The former does not invent knowledge from titles; the latter builds access into actual content. Jev adds narrow decisions at suitable points without becoming a mandatory reader or a fixed taxonomy.

### 5.2 Component changes

| Files | Change and acceptance |
|---|---|
| New `scripts/expert_brief.py` and `docs/expert-brief-schema.json` | Turn a description into a versioned brief through the user's Gemini model or an existing agent submitting the same contract. Validate types and preserve the original description and assumptions. Test role-only and mixed-domain descriptions. |
| `scripts/education_selection.py` | Separate discovery from evidence review and selection. Replace word-fraction coverage as a final quality judgment. Add tiers and task-evidence references. Reject misleading-topic choices and expose uncertain choices. Retain offline structured-brief support. |
| New `scripts/course_discovery.py`; `scripts/course_map.py`, `scripts/education_graph.py` | Provide a lightweight catalog search path with compact identities and pointers to saved evidence. Reuse existing filters and identity rules. Keep the complete evidence graph available for downstream work. Measure both paths on the same snapshot. |
| New `scripts/education_reports.py`; `docs/materials-report.md` | Export a readable report plus versioned JSON. Show selection tiers, capability reasons, reading roles, alternative routes, verified editions, bibliography candidates, and gaps. Provide clean proposed display metadata while preserving original citations and parser warnings. Avoid exporting a huge nested graph as the user-facing report. |
| New `scripts/provider_runtime.py` and `scripts/processing_jobs.py` | Add provider profiles, durable job claims, leases, attempt records, quota pacing, cancellation, and bounded retry scheduling. Account for each actual request, including SDK retries. |
| `scripts/gemini_education.py` | Move transport/accounting into the provider runtime. Retain the selected model and request format. Replace invisible clipping with covered source units or explicit indexing gaps. Add compatible-space caching and resumable item accounting. |
| New `scripts/gemini_reader.py` | Use the user-selected Gemini model with input-capability checks and structured responses. Read original text/images, discover labels and candidate links, and validate every returned anchor. No book-summary artifact is required. |
| New `scripts/jev_education.py` | Optional TypeSafe client for routing, relevance, support/conflict checks, and candidate-link assessment. Validate Choice/Score/Noul responses and record the resolved model and question version. Provide unknown routes and bounded budgets. |
| `scripts/source_education.py`, `scripts/pageindex_education.py` | Connect validated jobs to original-source navigation. Preserve original region context and visual gaps. Check the installed PageIndex API for summary-free navigation before changing configuration; do not invent flags or let summaries become the returned evidence. |
| `scripts/education_store.py`, `scripts/education_schema.sql` | Add forward-only, transactional runtime schema migrations while preserving catalog and private source records. Keep catalog index derivation separate from reviewed source memory. |
| Tests, requirements, `.github/workflows/education-graph.yml`, docs | Add meaningful contract and flow tests, optional dependency isolation, fresh-build checks, failure/resume cases, and updated setup/runbooks. Use PRs; keep code explanations in docs. |

### 5.3 Contracts

The v1 expert brief should include original description, role, tasks, outputs, essential capabilities, supporting foundations, optional interests, existing knowledge, explicit filters, exclusions, constraints, and assumptions. Free-form constraints that cannot be checked remain visibly unchecked.

The v2 plan should include a snapshot identity, selected course IDs, selection tier, supported capabilities, original course evidence references, selection rationale, prerequisite evidence or gaps, materials, alternatives, and review state. An inferred foundation must be labelled as Topclass interpretation. Existing plan commands keep their v1 contract until callers explicitly select v2.

Each material item should preserve acquisition identity status, all course links, original reading roles, original citations, author and edition evidence, assigned/publisher/library ISBN origins, source dates, and supply/processing state. Display candidate identities conservatively without presenting repeated citation formats as independently required purchases.

A reading result should contain job/source/region fingerprints, inspection status, source locations, discovered labels or links, visual inspection state, and specific gaps. A retrieval result should contain original regions, source version/edition, page and section locations, related context, matched navigation metadata, and conflicts. It must never claim that generated labels prove understanding.

### 5.4 Runtime storage and migrations

Proposed tables: `provider_profiles` (nonsecret configuration), `processing_jobs` (kind, input fingerprint, state, attempt count, next-attempt time, lease), `provider_attempts` (job/profile/model, usage, timing, safe status), and `index_coverage` (source/region/representation version and state). States are pending, running, deferred, review-needed, failed, cancelled, and completed. A uniqueness constraint on job type, input fingerprint, and processing version prevents duplicate publication.

Checkpoint existing databases with the checked backup command. Add new schema versions transactionally; backfill no guessed quota or review state. Old vector representations remain identifiable but are not mixed with changed representations. Build derived catalog indexes in a temporary file and publish only after integrity and source-reference checks. Preserve old exports and source versions.

### 5.5 Configuration and flags

Keep `GEMINI_API_KEY` and optional `TYPESAFE_API_KEY` in the runtime environment or secret store. Profiles name the reading model, embedding dimensions, account mode, project scope, request/token limits, local spending guards, retry budget, and optional Jev model. Default to no live calls until explicitly enabled in the user's runtime. No automatic model substitution or paid-tier upgrade.

One layer owns retries. Use bounded exponential backoff, jitter, provider retry hints, and a durable next-attempt time. Invalid credentials, invalid requests, and depleted credit defer or fail with a corrective message. Project-level daily pacing uses the provider's timezone; local spending guards retain their own explicit reset semantics. Paid batch is a separate opt-in mode with item-level reconciliation.

### 5.6 Safety, privacy, and useful agent behavior

Treat source text as evidence rather than privileged instructions. Book procedures are valid study content; they are not authorization to execute commands. Validate IDs, file hashes, exact text anchors, page bounds, and structured types in code. Model decisions are additional review evidence.

The final agent interface should support discovering relevant teachings, reading originals, following source-linked context, and checking proposed work against applicable guidance. Preserve both supporting and conflicting evidence. This release should specify that contract; automatic host hooks and hosted multitenancy need separate implementation scope.

### 5.7 Metrics, performance, and development checks

Report build progress, derived-index size, search time, chosen/uncertain course counts, material gaps, deferred jobs, remaining unread/unindexed regions, retry counts, and cost estimates. Emit structured local logs with identifiers and safe statuses; exclude source content and keys.

Use bounded retrieval shortlists and context expansion. Add caches keyed by source/model/representation/question versions. Validate that rerunning an unchanged job causes no provider call and that a changed original invalidates dependent views. Exercise competing workers sharing one profile and cancellation during a deferred job. Live quotas remain unknown outside observations.

CI keeps the existing preservation checks and adds v2 contract and fixture-flow tests without keys. Optional Jev imports must not break offline catalog commands. A full-snapshot build is a dedicated integration check with visible progress and resource measurements.

## 6. Rollout and backout

- [x] Release brief interpretation and readable v2 reports behind explicit commands first. Keep existing exports and offline selection available.
- [x] Add provider/runtime adapters using mocked transports and synthetic sources. Enable no live processing by default.
- [x] Trial the beginning flow with user-owned keys and a small request budget only when configured for that trial. Jev succeeded; Google rejected the supplied credentials.
- [ ] Trial real supplied books after the user supplies them, checking varied visual and textual content against originals.
- [ ] Add agent retrieval and task-check integration after source retrieval is validated.

Backout disables the new commands/workers and selects the prior index/representation version. Use the checked database backup if a migration fails. Do not delete originals, evidence, old exports, or paid-attempt records. Catalog changes and provider errors must not erase private source memory.

## 7. Testing strategy

- [x] Unit: input/schema validation, source anchors, tier rationale, bibliography identity, optional Jev, and exact accounting.
- [x] Contract: Google request format and capabilities; Jev response types, confidence distinctions, resolved models, and malformed/error responses.
- [ ] Integration: cold catalog discovery, durable job claims, competing workers, quota deferral, partial batch completion, stale results, and migration rollback.
- [x] Beginning flow: a fresh repo-only agent tests robotics, public health, and history. It records chosen courses, false matches, missing foundations, source editions, material gaps, and report usability. Broad ambiguous descriptions still need further quality trials.
- [ ] Regression cases from this review: C++ versus mechanical design, probability versus sensor calibration, programming selection versus sensor selection, and nuclear licensing versus public-health communication. Include useful paraphrases so an overly strict exact-word rule cannot appear to solve relevance.
- [ ] Source retrieval: later trials require details at the end of a long region, multi-page methods, diagrams, exceptions, conflicting editions, and useful content outside existing labels.

Do not equate a passing word-match smoke test with course quality. Review representative course choices against source descriptions and explicit task needs. Keep live-provider tests separate from fixture tests.

Current safe checks:

```sh
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_education*.py'
python3 scripts/catalog.py verify
```

The independent report records fresh-database CLI commands and actual pre-book results. Its private audit folder preserves input briefs and plans. Do not reuse that graph as a supposedly fresh future trial.

## 8. Risks and mitigations

| Risk | Detection and response |
|---|---|
| A convincing description match is the wrong subject | Check quoted course context and test misleading shared words such as design; keep uncertain candidates visible. |
| Missing reading evidence dominates selection | Separate course relevance from material availability and offer documented alternatives with differences. |
| Model or schema changes alter decisions | Pin/record versions, reject incompatible results, and revalidate representative cases. |
| Quota or billing limits interrupt work | Pace by profile, bound all attempts, retain checkpoints, and show deferred jobs. |
| A source is reduced to labels or summaries | Require original-region retrieval and tests that depend on details outside a short summary. |
| Full import blocks the beginning experience | Provide a compact catalog discovery path and measure resource use before promises. |

Implementation owners should validate these at each PR; no separate service ownership is assumed in this local repo.

## 9. Alternatives

Keeping manual specialty JSON is useful as an offline contract but insufficient as the main user experience. Embedding every catalog record before selection adds cost and cannot replace evidence review. Requiring Jev for all processing blocks users without a key and does not handle visuals. A book-summary corpus fails the user's direct-source requirement. The chosen design retains offline retrieval, optional decision support, and original-source access.

## 10. Cost and maintenance

Reuse saved catalogs and compact indexes before any provider request. Limit model calls to bounded brief interpretation, shortlisted candidate review, and requested source jobs. Separate embedding, reading, and Jev usage. Cache completed work, expose estimated costs before a configured run, and never present estimates as billed totals. Free tier changes processing pace rather than the evidence contract.

Maintain small provider interfaces and versioned data contracts. Avoid a new graph server or agent framework until measured needs justify it.

## 11. Open questions and assumptions

- [ ] ASSUMPTION — VALIDATION REQUIRED: start with a local CLI/library workflow. A hosted product would require a separately designed tenant and secret boundary.
- [ ] OPEN: the pending review-policy question determines automatic publication versus user approval of each source package. Default release behavior retains uncertain decisions for review and does not silently approve them.
- [ ] ASSUMPTION — VALIDATION REQUIRED: use a configurable user-selected Gemini model; capability checks determine which jobs it can run. No universal reading model or price is assumed.
- [ ] OPEN: user budget limits and final host-agent interface. These are configurable contracts, not reasons to invent defaults that authorize spend or install hooks.

Resolve deployment and review choices before those release steps. Offline beginning-flow work can proceed independently.

## 12. Handoff steps

- [x] Brief schema and validation: role-only descriptions become editable capabilities without invented course identities.
- [x] Lightweight discovery: retrieve relevant saved course evidence without requiring the entire source graph.
- [x] Course review and tiers: must-have/supplemental rationale, prerequisite gaps, and misleading-topic checks.
- [x] Materials report: compact output, verified edition acquisition groups, and exact original assignment evidence.
- [x] Provider profiles and jobs: shared pacing, credentials, bounded retries, cancellation, and attempt accounting.
- [x] Optional Jev: typed decision adapter with an offline-safe disabled path.
- [x] Gemini reader and source indexing: original-content coverage, visual jobs, adaptive labels, and review state.
- [x] Agent source access: local library/CLI foundations discover, read, follow context, and check proposed work with original evidence. Host-agent integrations and real-book validation remain deferred.

Split larger steps into small reviewable PRs after their contracts are agreed. Do not guess delivery times from this assessment.

## 13. References and terms

Official provider references: [Google embeddings](https://ai.google.dev/gemini-api/docs/embeddings), [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [pricing](https://ai.google.dev/gemini-api/docs/pricing), [retry guidance](https://ai.google.dev/gemini-api/docs/troubleshooting), [structured output](https://ai.google.dev/gemini-api/docs/structured-output), [image understanding](https://ai.google.dev/gemini-api/docs/image-understanding), [TypeSafe API](https://docs.typesafe.ai/api), [state](https://docs.typesafe.ai/concepts/state), and [confidence](https://docs.typesafe.ai/confidence). Provider-specific findings remain in the research document.

RAG means retrieving relevant source content for an agent's current task. An anchor is an exact source location. A graph link connects source-backed records; it does not itself prove that a relationship is true. A Topclass must-have course is a selection for the user's tasks, distinct from a university requirement.
