# Bulk reading coverage

The user rejected the previous small sample. The task is broad, repeatable collection of official course-to-book metadata at the same 12 universities. Book files, schedules, and paid model calls remain outside scope.

## Acceptance checks

- [x] Exhaust the permitted scope of each selected bulk source; report public result caps and failures instead of limiting evidence to a few courses per subject.
- [x] Save exact course and book identities, source dates, roles, ISBNs, and source outcomes. Unsupported matches remain separate leads.
- [x] Make collection repeatable, cached, bounded, and polite. Access denials and rate limits stop network work for that source.
- [x] Report reading coverage by saved course-code prefix as well as university, with unknown subjects and unlinked evidence visible.
- [x] Preserve the original baseline, all earlier course keys, citations, and explicit source statuses.
- [x] Rebuild and verify actual exports, run tests, independent review, and Comment Sicko.
- [x] Keep this work on the feature branch and pull request; do not merge.

## Ownership

The MIT agent owns a full public OCW collection and its tests. The two existing research agents own separate four-university public-source discovery passes and any viable collectors. Root owns coverage reporting, integration, preservation, documentation, and publication. No CLAUDE.md exists in this checkout; AGENTS.md is the project instruction source.

The completion of this pass does not establish full reading coverage at the nine thin universities. Success and access limits must be measured separately. No arbitrary book-count quota permits guessed course assignments.

## Work and review

The user confirmed public sources only. No institutional login, metadata export, or supplied book file is available or required for the collectors used here.

MIT changed from a 133-page, ISBN-only sample to a complete selected-source sweep. Library metadata exposed a viable CMU reserve subset and a larger Harvard reserve collection. Dartmouth extraction reviews all 1,321 saved official materials fields. The other institutions retain access and identity gaps.

Independent review rejected inherited required roles when a citation says optional, title-word role false positives, stale candidate-cache aggregation, unrelated same-code title joins, and collection that continued after access denial. Those findings require regression tests and re-parsing before publication. The shared compiler now retains additional chapter citations, reading extent, library bibliography metadata, and official vendor authorization. The book exporter separates library ISBN candidates from instructor-assigned ISBNs and editions.

The browser skill could not connect to any browser; its discovery returned an empty list. Harvard collection uses the normal public search request exposed by the official client and documented public search fields, without credentials or private API calls.

Independent review also required output no-clobber checks before requests, pre-follow redirect checks, persistent source-wide access stops, verified checkpoints, and explicit unattempted scopes. Library bibliography fields remain separate from assigned editions. An isolated package-import regression allows both collectors and direct CLI commands to reuse the same role validator. Negated contractions now have regression coverage.

## Verified result

The final map has 16,798 book mentions at 3,302 saved course keys, compared with 8,310 mentions at 2,311 keys before this pass. MIT rises from 265 to 3,967 mentions, Harvard from 39 to 4,662, CMU from 43 to 116, and Dartmouth from 102 to 192. The other eight universities retain their prior counts. The curated supplement has 5,518 source rows, 8,886 book mentions, one guide, and one course-note reference at 1,160 keys. The 561 valid unlinked sources and 224 raw unparsed Harvard bindings remain outside linked coverage.

MIT inspected all 853 selected candidates and 1,643 HTML pages. CMU completed 46 registered prefix queries. Dartmouth reviewed all 1,321 saved fields. Harvard completed a checkpointed live pass over 292 prefix queries and 377 pages, then replayed offline. It has 291 complete queries and one capped query: IN received 500 of 1,106 reported results. This is not complete institution coverage or confirmed current adoption.

Independent review verified source joins, raw unparsed preservation, and all 377 Harvard checkpoint hashes. It also caught title/role mistakes and an omitted HTTP 401 global stop in MIT. Regression tests now cover those paths. Three valid library titles were misclassified by generic placeholder/compound-list heuristics; an exact title match in an explicit library book bibliography now prevents that false rejection without relaxing ordinary prose checks.

All 536 tests pass. Exact baseline verification, full expansion verification, dependency checks, compilation, actual full-book CSV, actual coverage JSON, and Yale-filtered prefix CSV pass. The actual JSON matches the independently measured rebuilt snapshot. All 95,023 earlier course keys, all 18,073 material dictionaries, and earlier explicit source statuses remain preserved. The rebuilt ledger has 26,562 material records. The CSV has 10,320 course-listed ISBNs, 1,828 library candidates, 12 publisher matches, three publisher candidates, 4,588 missing ISBNs, and 47 invalid/conflicting course-source values. No row claims current adoption or processed knowledge. A real Harvard library record round-trips through a fresh private SQLite graph with its bibliography and source flags unchanged, one resource candidate, and no foreign-key errors; this is a bounded integration check, not a new full graph build.

Final Comment Sicko review found zero prose comments, docstrings, suppressions, deletions, or MUST KILL flags. Five executable interpreter directives were retained. No application edits, restoration, architect work, encoding offers, or open comment constraints were needed.

Rollback snapshots and verification outputs are under `/tmp/topclass-bulk-readings-l9pfMphy/`. The two canonical derived snapshots were replaced only after preservation checks. The generated Harvard cache moved without overwrite on the same filesystem from `data/expansion/bulk-reading-sources-b-2026-10-01/harvard-cache` to that temporary folder's `harvard-cache`; all writers had stopped, and 377 files / 7,137,189 bytes were verified before and after. Public evidence and hash-bound unparsed metadata remain in the repository. No book files were collected.

Berkeley, Columbia, Penn, Stanford, and Yale still need broader public department-source discovery and supported identities. CMU and Dartmouth are also far below complete coverage. These gaps remain open; this pass does not fix all nine universities or claim the public source universe is exhausted.

Publication target: `feat/reliable-education-map`, [PR #5](https://github.com/AGZ-TX/topclass/pull/5). Use this branch for the commit and push; merging remains prohibited by the repository instructions.
