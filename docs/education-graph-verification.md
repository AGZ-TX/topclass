# Education graph verification

## Education-map hardening, 1 October 2026

- All 374 tests pass. A historical Cornell assertion was updated to check the current taxonomy version while retaining the original inventory hashes and course-key checks.
- Baseline preservation passes. Expansion validation passes for 100,714 source rows, 24 dataset pairs, and 25 inventory files. Taxonomy 2.0 has 37 specialties; 17,599 source rows need review. This is not a measured classification error rate.
- The complete graph builds with 95,023 course identities, exactly 12 institutions, one explicit Weill Cornell child school, 95,389 separate material-status facts, and 17,674 assignment records. Original C001-C366 identities remain present.
- The full-map CLI passes database integrity, foreign-key, identity, search-index, and six cross-domain discovery checks. The example brief produces 16 candidates and 48 explicit gaps; lexical matches do not verify educational outcomes.
- The coverage CLI reports 94,657 expansion identities, 252 university/subject cells, and 76 research actions. It finds 17,408 merged identities needing label review, 12,066 records with prerequisite statements, and 10 records with strict named-program/requirement-group/role evidence. Prerequisite statements are not a resolved dependency graph. Completeness remains unknown.
- Checked backup succeeds and reopens with valid SQLite integrity. Migration, rollback, retained private vectors, stale reviews, cross-scope evidence, retirement from lexical/semantic selection, and no-overwrite backups have regression tests.
- An unchanged complete refresh retains node/edge counts and both catalog fingerprints. The direct merged-map sample CLI creates 200 review templates from 94,657 identities, with zero approvals and no representative-accuracy claim.
- Import hashing preserves the original JSON fingerprint while serializing one record at a time. A 32 MB test fixture uses less than 200 KB peak temporary memory. Full builds and preservation checks no longer load the materials ledger twice. Initial concurrent verification caused swapping; the large checks were rerun with bounded concurrency.
- Comment Sicko's read-only pass found no explanatory comments, docstrings, or suppressions in changed Python/SQL files. Interpreter directives and functional text remain.

No new catalogs, real materials, paid calls, provider embeddings, or agent-performance measurements were added. The local checks above are distinct from the new pull request's GitHub run. The prior cleanup run later passed all GitHub steps: [run 36832056842](https://github.com/AGZ-TX/topclass/actions/runs/36832056842).

## Full checkout verification, 1 October 2026

The integrated checkout includes the catalog expansion, education workflow, and repository cleanup. The visible root directories are `data`, `docs`, and `scripts`; tests are in `scripts/tests` and report templates are in `docs`.

- All 309 tests passed, including two additional graph-index regressions. The graph-specific suite passed all 29 tests.
- Baseline preservation passed. Expansion verification checked 100,714 source records, 24 dataset pairs, 25 inventory files, and exact materials-ledger coverage. The saved classification review count remains 2,674.
- The source CLI completed registration, map-job export/import, refinement, explicit review, coverage reporting, and reference packaging with a local synthetic text fixture. This is a command-level integration check, not textbook digestion.
- All 109 Python files parse and contain no explanatory comments or docstrings. Required interpreter directives and functional CLI help are retained. Local documentation links resolve.
- Code-note removal preserved executable syntax trees after substituting the original CLI descriptions. Test root paths and workflow commands were updated for the new layout.
- A full graph attempt exposed a search-index scan on each new node. New nodes now skip deletion of nonexistent search entries; updates still replace old indexed content. A database-work budget reproduced the old failure and passes after the fix, and a separate regression checks stale search content is removed on updates.
- The complete graph build passed with 95,023 course nodes, 95,023 materials-status nodes, 17,674 assignment nodes, and 426,479 edges. The expanded map contributes 94,657 course identities and the preserved baseline contributes 366. Resource-candidate group counts are not verified unique book counts.
- The complete graph CLI produced nine candidate courses with ten explicit gaps for the saved example brief. Lexical search returned results; no vectors or provider calls were needed.

No live provider calls or real books were used. GitHub's earlier verify check failed before executing steps; the checks above were executed locally on the complete checkout.

## Earlier partial checkout verification, 30 September 2026

Checked against catalog-expansion head `a1ee555602c4d28d9c63f3458e3c6ff831f8141e` before publishing the initial implementation. The limits below describe that earlier environment, not the complete checkout used for the latest verification.

### Executed locally

- `python3 -m unittest discover -s scripts/tests -p test_education_graph.py -v`: 27 tests passed. Covers the preserved baseline and actual Brown course/material records, evidence-role retention, conservative bibliography candidates, missing materials, registration/resume, exact offsets, stale results, fabricated quote rejection, PDF visual-review requirements, map/refine/review/package gates, source forgetting, compatible embedding spaces, failed request budgets, and resumable embedding caching.
- `python3 -m unittest discover -s scripts/tests -p test_catalog.py -v`: 5 existing tests passed.
- `python3 -m unittest discover -s scripts/tests -p test_classify_courses.py -v`: 12 existing tests passed.
- `python3 scripts/catalog.py verify`: exact snapshot hashes, counts, IDs and checked reference links passed.
- `python3 -m compileall -q scripts/education_graph.py scripts/source_education.py scripts/gemini_education.py`: passed.
- Baseline graph CLI build: 366 course nodes, 366 materials-status nodes, 196 assignment nodes, 192 bibliography-candidate nodes and 12 institution nodes. Candidate grouping is deliberately different from historical work IDs and is not a verified book count.
- Baseline plan CLI using the embedded-robotics brief: 8 candidate courses and 8 explicit material/coverage gaps.
- Additional real-data importer check: MIT, Brown and undated PHS inventories produced 8,806 course nodes, 21 area nodes, 14 specialty nodes and 27,082 evidence-bearing edges. This deliberately named test subset imported course evidence only; it is not a full-university materials graph.
- Synthetic TXT/Markdown and rendered synthetic PDF fixtures completed the anchored processing checks. These fixtures are invented test material, not a university text or evidence of textbook digestion.

### Limits of the earlier verification

The GitHub connector returned empty contents for oversized compressed blobs, including the 8.84 MB consolidated materials archive; its text fetch endpoint rejects binary archives. A direct private clone also lacked credentials. This local checkout therefore deliberately contains only the retrieved verification subset. A broad test attempt ran 267 tests with 35 errors from missing archived files/source captures and the unavailable BeautifulSoup dependency. It is not recorded as a passing full suite. No saved source dataset was changed to make checks pass.

The new GitHub Actions workflow checks a complete repository checkout: existing/new unit tests, baseline preservation, expansion verification, complete graph build, and candidate plan output. Its result must be inspected separately; adding the workflow is not evidence that it ran successfully.

Live Gemini calls were not executed because no API key was supplied. Adapter tests use an explicit mocked transport with no network calls. No real book, embedding corpus, host-agent integration, automatic skill/hook, or professional-performance improvement has been validated.
