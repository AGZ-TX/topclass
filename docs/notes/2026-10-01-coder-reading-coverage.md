# Reading coverage correction

The user wants a reliable course-to-reading map, not a shared book library. Users supply their own books. The nine low-count universities need more official reading evidence, not guessed subject-to-book matches.

## Acceptance checks

- [x] Add source-supported course/book links at Berkeley, Carnegie Mellon, Columbia, Dartmouth, Harvard, MIT, Penn, Stanford, and Yale.
- [x] Keep source dates, roles, exact citations, and unsupported identity mappings visible.
- [x] Report named-book evidence and inspected reading sources separately from catalog coverage and unresolved lookups.
- [x] Preserve every original course key and material citation. Do not claim complete or current reading lists.
- [x] Compile and reproduce the evidence, rebuild the consolidated ledger, and verify real exports.
- [x] Run tests, independent review, and Comment Sicko's code audit.
- [x] Prepare the verified change for the feature branch and existing pull request. Do not merge.

## Work units

Two research agents own separate official-source evidence files for eight universities. The coding agent owns extensible evidence loading and the reading-coverage export with tests. Root owns MIT research, documentation, preservation checks, integration, and publication.

No full book files, term schedules, model calls, or source-derived knowledge are part of this change. A source inspected for named books is not a verified complete reading list. Earlier blocked and unsearched findings must remain available.

## Evidence and review

The three new files add 123 course keys: Berkeley 13, Carnegie Mellon 10, Columbia 10, Dartmouth 8, Harvard 9, MIT 49, Penn 8, Stanford 7, and Yale 9. They add 295 book mentions and one online guide. The complete curated supplement has 154 course keys and 399 materials, including 398 book mentions. Fifteen unmatched sources remain separate research leads.

MIT research used the public OCW course index and checked 133 syllabus pages across 19 subject groups. The saved linked subset includes 49 sources and 124 readable ISBN-bearing bibliographic entries. Nine other sources retain unsupported catalog-title mappings rather than silently reusing a course number for a different subject. This is not a full reading-list crawl.

Independent review found that adjacent-keyword negation checks could still label “No textbook is required” as required. Root reproduced three failures, added regression tests, and changed the check to conservative clause-level negation with separate positive contrasting clauses. Re-review passed. This deterministic guard does not claim complete language understanding.

Data review confirmed the original 103 material dictionaries are unchanged and spot-checked official sources across the nine universities. Four later records needed explicit indexed-source provenance and failed live-retrieval gaps; those gaps are saved. Yale's unavailable old renumbering PDF did not justify a new mapping rule. Only current exact codes, explicit catalog suffix conventions, and supported official Penn mappings establish the new links.

The initial consolidated rebuild preceded the final provenance corrections and is not the publication artifact. The final rebuild uses the settled evidence. Temporary exports and rollback snapshots remain under `/tmp/topclass-reading-coverage-8WC8Qjub/`.

The final no-comments audit found zero deletions, flags, suppressions, or explanatory comments. Only functional shebangs were skipped. Fifty focused tests pass after separating non-book material counts from book exports. All 444 tests pass locally. Existing PDF-library deprecation warnings are unrelated and do not fail the checks.

The final preservation check keeps all 95,023 original course keys, all 17,777 original material dictionaries, and all earlier explicit source statuses. The new map has 18,073 materials and 8,310 book mentions at 2,311 saved course keys. Grouped bibliography metrics are 7,242 course-to-book candidates, 5,452 identity candidates, and 2,302 grouped course identities with book evidence. These identity heuristics do not establish unique books or exact editions. The baseline remains unchanged.

Live JSON coverage export exactly matches the independently measured rebuilt snapshot. The Yale-filtered CSV contains only Yale. The complete saved-book CSV has 8,310 rows and 2,311 course keys, with 6,941 course-listed ISBNs, 12 publisher edition matches, three unconfirmed candidates, 1,329 missing ISBNs, and 25 invalid/conflicting source ISBNs. Every row keeps a course code/title, and none claims current adoption or processed knowledge.

Baseline preservation, supplement reproduction, complete expansion verification (24 dataset pairs, 25 inventory files, 100,714 source rows, and the 95,023-key material map), compilation, whitespace, independent code/data review, and final Comment Sicko all pass. CI now drives the real reading-coverage export too. Publication uses `feat(readings): Expand university reading evidence and coverage` on `feat/reliable-education-map` and [pull request 5](https://github.com/AGZ-TX/topclass/pull/5). Remote CI runs against the published commit; local checks do not establish its result in advance.

Remaining work is broader field coverage, public-source access, supported historical/current course mappings, and source-stated edition/ISBN resolution. The nine schools are better represented, not complete. No library, full texts, paid model calls, new root folders, or merge were introduced.
