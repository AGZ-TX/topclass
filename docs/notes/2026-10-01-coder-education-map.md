# Reliable education map

The user approved work on identities, SQL, classification, label coverage, and catalog coverage. Supplied-material trials remain deferred until the map is stronger. No new universities, paid calls, book downloads, or agent harness are required.

## Acceptance checks

- [x] Give the 12 universities stable IDs. Keep aliases and child schools separate. Preserve historical course IDs and source records.
- [x] Use constrained, versioned SQLite storage. Migrate old graphs and support transactional catalog refresh without losing private knowledge. Verify backups.
- [x] Keep official labels separate from versioned candidates. Explain ties, allow multiple subjects, and bind reviews to current evidence.
- [x] Expand specialties beyond technology and business. Provide deterministic review sampling and reviewed-label evaluation without claiming measured real-world accuracy.
- [x] Fail incomplete map loads clearly. Report scope, dates, source limits, observed evidence, and next research actions without claiming complete university coverage.
- [x] Match specialties and deliverables with grounded reasons. Expose unmet requirements, unknown prerequisites, and unchecked free-form constraints.
- [x] Run tests, snapshot validation, full graph build, coverage report, and cross-domain selection checks. Review code and keep it free of comments and docstrings.

## Current state

Implementation and independent review pass. All 374 tests, original preservation checks, expanded snapshot checks, full build, unchanged full refresh, checked backup, coverage CLI, 200-record unreviewed sample, and six cross-domain discovery checks pass. The original archives remain protected. A pull request holds the completed change; merging is not authorized by the current repository instructions.

## Problems resolved

- Canonical identity field names were aligned at the map/store boundary.
- Retired courses could re-enter through semantic retrieval. Both retrieval and selection now exclude them.
- Legacy schema creation initially committed before projection. The whole migration now rolls back on failure.
- Shared course/material scopes could overwrite retained evidence. Scope-specific material facts and retained course-source views prevent that loss.
- Official subject text was supported by selection but absent from search. Both paths now use the same grounded fields.
- Incoming parser review warnings and conflicting area lists were lost during merging. They now propagate with evidence.
- Initial concurrent full checks caused heavy swapping. Duplicate materials-ledger loads and catalog-sized temporary fingerprint strings were removed; bounded hashing preserves exact hashes.
- A historical Cornell classification-version assertion still expected 1.2. It now validates the current taxonomy without changing historical course/hash checks.
- Follow-up review found that a punctuation-only exclusion matched an empty token sequence and removed every candidate. Empty tokenized phrases now match nothing. The regression preserves normal text exclusions.

## Published verification

The original catalog hardening commit passed [GitHub CI](https://github.com/AGZ-TX/topclass/actions/runs/36843785170), including all tests, preserved snapshots, the complete graph build, cross-domain discovery, and the candidate plan. This confirms the saved workflow, not current university completeness or agent performance.

## Next work

Review the sampled labels against saved official evidence. Establish missing school/program denominators and collect the targeted source gaps. Map prerequisites and named program requirement groups. Supplied-material work stays deferred until the map is sufficiently useful for the chosen job.

## Limits

More reliable discovery does not establish that every course is covered or that an agent has professional competence. The complete set of official schools/programs and their course denominators is not yet established. No actual source corpus is processed by this work.
