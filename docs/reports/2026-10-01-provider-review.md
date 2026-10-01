# Google and Jev implementation review

Reviewed 1 October 2026. This review checks existing implementation and records a proposed improvement sequence. It does not implement the missing adapters or authorize live provider calls.

This is the pre-implementation review. The missing adapters and controls were subsequently added; current behavior is documented in [provider runtime](../provider-runtime.md), [source memory](../source-memory.md), and [education matching](../expert-education.md). Preserve the findings below as the reason for those changes.

## Result

The Google Embedding 2 adapter is a working offline-tested building block. It is not yet the requested full free/paid processing system. No Jev adapter or configurable Gemini reading worker is implemented. The earlier provider work updated research and requirements, not runtime integration.

## Checks performed

From the repository root:

```sh
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_education*.py'
python3 scripts/catalog.py verify
git diff --check -- README.md docs/decisions.md
```

All 67 education tests passed. The baseline integrity check passed. These results include synthetic transport, source, and selection tests and a real saved Brown inventory test. They do not demonstrate live account access, embedding quality, or real book ingestion.

Additional offline probes used fresh temporary databases and mocked Google responses. The raw results are retained locally in `derived_private/provider-audit/report.json`. No real credentials were read or sent, and no network calls were made. The probes tested model/format, cached resumption, query formatting, text representation bounds, HTTP 429 handling, non-finite vectors, database budget scope, and retired-course behavior.

## What works

- The adapter requests `models/gemini-embedding-2`, uses 768 dimensions by default, and omits the older `taskType` parameter.
- Queries use Google's search prefix. Multimodal page inputs combine page text and a rendered PNG without adding that task prefix.
- An unchanged course indexed twice caused only one mocked provider request. Changed node fingerprints invalidate vectors. Embedding spaces separate model, dimensions, and representation version.
- Non-finite vectors are rejected. Failed attempts consume local request budgets.
- A mocked HTTP 429 produced a sanitized error carrying the Retry-After value. Neither the fake key nor private response body appeared in the error message.
- Provider quota is honestly reported as unknown. Local request counters are not presented as account-wide quota.
- After retiring a synthetic course through a curriculum update, indexing embedded only the remaining active course. This probe found no retired-course indexing defect.

These format decisions agree with [Google's embedding guidance](https://ai.google.dev/gemini-api/docs/embeddings). Real retrieval quality remains unmeasured.

## Gaps

| Priority | Finding | Evidence and consequence |
|---|---|---|
| High | Jev integration is absent | No TypeSafe client, credential configuration, decision contracts, or tests exist in the implementation. Optional Jev is currently a requirement. |
| High | Gemini reading workflow is absent | Source jobs can be exported and imported, but no user-selected Gemini model automatically reads them, inspects visuals, or discovers new labels and connections. |
| High | Quota-aware processing is incomplete | A single database counts request attempts by UTC day. Two fresh databases each with a daily cap of one both made a request. There is no shared Google project profile, RPM/TPM pacing, tier handling, or dollar budget. |
| High | Indexing coverage can be incomplete without an explicit flag | A 6,223-byte source region became a 4,000-byte representation. Its ending was absent from the vector input, although the original remained intact. Text-only content needs full region coverage through suitable units or a visible indexing gap. |
| Medium | Retry and job lifecycle are incomplete | A mocked 429 with Retry-After=2 made one attempt and stopped. There is no bounded automatic retry or durable deferred job. |
| Medium | Provider usage is not recorded in useful detail | The adapter counts attempts but does not persist provider token usage, modality-specific cost estimates, or a processing estimate before a run. |
| Medium | Complete source-memory retrieval is missing | A vector search alone does not expand original context, combine graph/PageIndex access, or check a task-specific recommendation against the source's conditions. |

Google's limits apply to a project, and its daily request quotas reset at midnight Pacific time. A separate local UTC-day spending guard can remain, but it cannot stand in for those provider limits. See [Google rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).

Google recommends bounded backoff with jitter for transient failures. The current safe stop is deliberate, but automatic resumable processing needs a controlled retry owner and durable deferral. See [Google troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting).

## Proposed provider work

1. Define user-owned provider profiles. Keep keys in secret runtime configuration. Name the Google project profile, account mode, selected reading model, and optional TypeSafe model without storing keys in jobs, exports, or logs.
2. Add a durable processing queue with checkpoints, cancellation, bounded retries, deferred quota states, and accounting for every attempt. Coordinate request/token pacing across workers in the same project profile. Keep configured local budgets separate from unknown provider quota.
3. Improve source-region indexing. Cover complete text through structure-aware units and retain original page images and region anchors. Preserve figures, equations, examples, conditions, and context. Report material that could not be indexed or inspected.
4. Add the optional Jev adapter behind a small decision interface. Use the official endpoint, typed response validation, resolved model tracking, versioned questions, bounded state, and confidence-aware review. Keep arithmetic and source identity checks in code. Include unknown routes so new content is not forced into existing labels.
5. Add the user-selected Gemini reading worker with modality checks and source-anchor validation. Reading should produce source-navigation labels and candidate links rather than a substitute book-summary corpus.
6. Validate with real supplied materials and authorized keys after the offline contracts pass. Test retrieval and practical use of original teachings across varied content, rather than assuming successful calls establish learning.

TypeSafe documents typed decisions and its [official API](https://docs.typesafe.ai/api). Jev is [text-only](https://docs.typesafe.ai/concepts/state); meaningful images need the Gemini reader. Review thresholds should be evaluated on relevant material rather than copied as universal defaults from [confidence examples](https://docs.typesafe.ai/confidence).

## Scope of this review

The mission text was updated to the user's approved wording. No production code was changed. The independent beginning-flow review tests course selection and the materials report before user-supplied books. Its findings determine the recommended course-selection work before implementation.
