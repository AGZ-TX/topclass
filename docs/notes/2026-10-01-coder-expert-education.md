# Expert education implementation — 1 October 2026

The approved mission is in the README. The implemented beginning flow accepts an expert description, preserves its priorities and constraints, selects documented courses, and produces must-have and supplemental education choices with original reading evidence. Courses without named-book evidence cannot be selected or receive capability credit. They remain a filtered enrichment backlog.

The user asked to prioritize reliable description-to-course matching before further book digestion. Implementation used separate product, provider, and source owners, plus a fresh reviewer with repository context only. The database and bubble-map work belongs to another concurrent agent and was excluded from these commits.

## Delivered behavior

- Compact saved-data discovery avoids building the complete multi-gigabyte graph just to select education. Reports record source-manifest fingerprints and the tested snapshot.
- Plain descriptions preserve essential and optional interests, exclusions, institution filters, existing knowledge and unchecked constraints. Host reviews and a configurable Gemini model can supply capability paraphrases and course-fit judgments.
- Model mode requires an accepted source-anchored review for every selected course/capability pair. Optional Jev holds unknown, conflicting and low-confidence decisions. Unreviewed pairs beyond the budget receive no credit.
- Selection reranks after review. The strongest surviving essential course becomes primary; other accepted choices remain alternatives or supplemental. Optional learning and original optional-reading roles stay optional.
- Materials preserve exact citations, roles, source dates, edition uncertainty and assignment links. All sources start not supplied and not processed. Outputs cannot overwrite existing reports.
- The private provider runtime coordinates configured project limits, retries, response caching, usage, cost estimates and durable job state. Google and Jev keys stay in the environment.
- Source foundations add the user-selected Gemini reader, complete embedding units, original-context retrieval, source-scoped semantic search and summary-free PageIndex navigation. Source claims remain candidates until reviewed. No real book corpus was processed.

Operational guides: [education matching](../expert-education.md), [provider controls](../provider-runtime.md), and [original source memory](../source-memory.md).

## Review repairs and evidence

The [fresh product review](../reports/2026-10-01-course-product-validation.md) records actual robotics, public-health and history CLI trials on 4,940 usable course groups. It found a real loader failure, discarded intent, negative-clause errors, lost domain qualifiers, institution-filtered backlog errors and action-word matching gaps. Each was repaired and tested. A later proximity rule was narrowed to titles and short metadata after it suppressed useful description evidence.

The independent provider review found terminal-cache recovery, cancelled-job cache access and stale-original vector reuse defects. Explicit reviewed provider retries now preserve historical usage and require review identity and rationale. Cancellation applies before cached results. Indexing verifies originals before cached reuse or dispatch and invalidates stale source vectors without removing evidence.

Final input and budget review added validation before capability-label derivation, preserved explicit review gates without a provider, and applied course eligibility filters before the model shortlist budget. Focused regression checks passed all 41 product/selection tests.

The final isolated release tree passed all 779 tests in 101.840 seconds using the project's installed dependency environment. Earlier focused checks passed 41 product/selection tests and 26 embedding/reader/retrieval tests. The fresh reviewer passed 74 saved-data assertions. Compilation, absence of explanatory code comments/docstrings, credential scanning, whitespace and package dependency checks passed. Baseline verification preserves exact source hashes and original identifiers. Full expansion verification passed for 102,834 source records in 33 dataset pairs and 34 inventory files.

The release tree contains the existing committed catalog and only this task's changed files. It excludes concurrent taxonomy/classifier, materials-ledger and bubble-map edits. A shared-tree run used the wrong system interpreter, exposing missing optional PDF dependencies; the configured environment resolves those errors. Concurrent taxonomy version 2.1 versus saved classification version 2.0 also causes unrelated shared-tree checks to fail while that update is in progress. No external files were overwritten to make the checks pass.

## Small live provider trial

The user authorized supplied Google and TypeSafe credentials and up to $5 of available Jev credit as needed. Local Jev testing used a $0.05 guard and three-request daily cap. Three actual requests recorded 1,312 input tokens and 162 output tokens. At the configured rate, the usage-based estimate is $0.000055104; actual account balance and invoice were not queried.

Jev held one feedback-control course below the configured confidence threshold and accepted another. Replaying cached responses after reranking selected the accepted course as must-have, without increasing the three-attempt total.

Both supplied Google credentials returned HTTP 400 and `API_KEY_INVALID`, independently confirmed by model-list requests. The user confirmed they were direct Google AI Studio keys. No successful live Google embedding or reading call is claimed. Google contracts pass fake-transport checks; matching quality still needs live trials with working credentials.

Private credentials, supplied source content, runtime databases and raw trial outputs remain outside tracked files. The private audit folder is `derived_private/education-validation-2026-10-01/`.

## Remaining work

Offline matches are candidates, not a measured expert curriculum. Better paraphrase coverage, relevant-course reading enrichment, explicit comparisons between bookless leads and usable alternatives, and live matching-quality trials remain. Free-form constraints and missing capabilities stay visible. Real-book retrieval, varied visual content and useful application of teachings remain later validation work. Do not infer book knowledge or professional competence from a selected course or a successful provider call.
