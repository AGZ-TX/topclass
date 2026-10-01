# Course-linked reading enrichment

The user wants more documented reading material linked to the existing 12-university course map. Degree requirements remain useful context. Term-by-term schedules, class times, and full graduation plans are not required. No books are downloaded or processed into knowledge.

## Acceptance checks

- [x] Record the clarified scope in simple English.
- [x] Research official public course reading sources across the same 12 universities and several academic fields.
- [x] Keep exact citations, roles, source dates, edition uncertainty, and course identity evidence. Label historical and undated sources without claiming current adoption.
- [x] Validate declared links against registered raw catalog identities. Reject unknown, conflicting, or unsupported matches instead of guessing.
- [x] Add a reproducible, bounded supplemental ledger with hashes and counts. Preserve original inventories and existing reading evidence.
- [x] Rebuild the consolidated materials map. Report net new books and newly supported courses, not just repeated mentions.
- [x] Run tests and preservation checks, independent review, and the no-comments audit. Publish through a pull request without merging.

## Current state

Two research work units cover six universities each. A separate implementation work unit builds the evidence validator and materials-ledger adapter. Root owns scope documentation, source review, aggregate measurements, and the consolidated snapshot.

The scope is recorded in README, decisions, and repository instructions. The offline supplement has a dedicated guide and an explicit CI verification step. Research has identified sources in computing, mathematics, physics, philosophy, economics, sociology, literature, and languages. Explicit official renumbering and code-alias evidence is allowed; unsupported identity joins are not.

The old consolidated manifest and compressed snapshot are preserved at `/tmp/topclass-reading-enrichment-9vdFh6gP/` for this pass's before/after comparison. Original inventory files and earlier material ledgers are not edited. The consolidated builder will skip loading the previous attached materials snapshot, because it reads the source ledgers separately.

The first independent review found two accepted issues: replacement could move a directory into temporary cleanup, and publisher metadata was not bound to the cited work. Both were fixed with preservation and unrelated-book tests. Yale's three older OYC reading lists remain unlinked because the official renumbering PDF returned HTTP 404 and current suffixed codes lack a verified equivalence. The supplement retains and counts these as separate research leads, not course-to-book links.

Both code-review issues are fixed with regressions. A second independent review passed all 34 targeted tests, including actual supplement reproduction and SQL assignment provenance. Comment Sicko found no explanatory comments, docstrings, or suppressions in scope: zero deletions, restored comments, reruns, fixes, encodings, or open constraints; only permitted shebang/help text skipped.

The settled supplement has 31 matched sources, 103 book mentions, and five separately saved unlinked sources with 20 mentions. It researches all 12 universities but adds course links at 11. CMU and Stanford have two linked courses each; the other nine linked universities have three each. Two historical sources lack an actual course title and remain unlinked; Yale's three sources lack a supported current code match. Independent data review passed the sampled citations, roles, years, and title variants after correcting one Brown narrative quote.

The first consolidated build retained a previous three-word Brown quote because the final exact sentence arrived during its run. A comparison identified only nine affected material excerpts; no source citation or book identity differed. That temporary output is not published. A fresh build from settled evidence resolved the input race. Final comparison confirmed all 95,023 earlier course keys and all earlier material records are preserved, with zero lost course-book candidate links. The 103 compiled materials exactly match the final consolidated records. Combined deltas are 103 book evidence rows, 101 course-book candidate links, 99 bibliographic identity candidates, and 26 newly book-supported course identities; these are candidate counts, not verified unique editions.

All 407 tests passed locally with exit code zero. Compilation and whitespace checks pass. The original v0.4 archive verification passes. A separate live SQLite import/query confirmed 103 assignment nodes, intact book/source-year/role fields, and zero verified-current-adoption or processed-knowledge flags. An initial diagnostic used the wrong node column name (`title` instead of `label`); schema inspection corrected the read-only query without a code change. The complete expansion verifier passes all 24 dataset pairs, 25 inventory files, 100,714 source rows, 17,599 existing review flags, and the complete 95,023-row materials snapshot.

This work is published through the existing [pull request 5](https://github.com/AGZ-TX/topclass/pull/5) on `feat/reliable-education-map`, without merging. Remote CI independently builds the complete saved graph; local validation for this pass uses the full test suite, complete catalog verifier, and a bounded real SQLite import. No real books are processed and no model calls are made. The next useful data work is verified course renumbering and wider source-backed reading coverage, not term schedules.

## Boundaries

This is an initial enrichment pass, not complete reading-list coverage. Public historical sources can be useful but remain attached to their stated course version. ISBN checks do not independently verify an edition. Restricted sources remain gaps. No source text is converted into privileged agent instructions.
