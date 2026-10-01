# Education graph verification

Checked 30 September 2026 UTC against catalog-expansion head `a1ee555602c4d28d9c63f3458e3c6ff831f8141e` before publishing this implementation.

## Executed locally

- `python3 -m unittest discover -s scripts/tests -p test_education_graph.py -v`: 27 tests passed. Covers the preserved baseline and actual Brown course/material records, evidence-role retention, conservative bibliography candidates, missing materials, registration/resume, exact offsets, stale results, fabricated quote rejection, PDF visual-review requirements, map/refine/review/package gates, source forgetting, compatible embedding spaces, failed request budgets, and resumable embedding caching.
- `python3 -m unittest discover -s scripts/tests -p test_catalog.py -v`: 5 existing tests passed.
- `python3 -m unittest discover -s scripts/tests -p test_classify_courses.py -v`: 12 existing tests passed.
- `python3 scripts/catalog.py verify`: exact snapshot hashes, counts, IDs and checked reference links passed.
- `python3 -m compileall -q scripts/education_graph.py scripts/source_education.py scripts/gemini_education.py`: passed.
- Baseline graph CLI build: 366 course nodes, 366 materials-status nodes, 196 assignment nodes, 192 bibliography-candidate nodes and 12 institution nodes. Candidate grouping is deliberately different from historical work IDs and is not a verified book count.
- Baseline plan CLI using the embedded-robotics brief: 8 candidate courses and 8 explicit material/coverage gaps.
- Additional real-data importer check: MIT, Brown and undated PHS inventories produced 8,806 course nodes, 21 area nodes, 14 specialty nodes and 27,082 evidence-bearing edges. This deliberately named test subset imported course evidence only; it is not a full-university materials graph.
- Synthetic TXT/Markdown and rendered synthetic PDF fixtures completed the anchored processing checks. These fixtures are invented test material, not a university text or evidence of textbook digestion.

## Limits of this verification

The GitHub connector returned empty contents for oversized compressed blobs, including the 8.84 MB consolidated materials archive; its text fetch endpoint rejects binary archives. A direct private clone also lacked credentials. This local checkout therefore deliberately contains only the retrieved verification subset. A broad test attempt ran 267 tests with 35 errors from missing archived files/source captures and the unavailable BeautifulSoup dependency. It is not recorded as a passing full suite. No saved source dataset was changed to make checks pass.

The new GitHub Actions workflow checks a complete repository checkout: existing/new unit tests, baseline preservation, expansion verification, complete graph build, and candidate plan output. Its result must be inspected separately; adding the workflow is not evidence that it ran successfully.

Live Gemini calls were not executed because no API key was supplied. Adapter tests use an explicit mocked transport with no network calls. No real book, embedding corpus, host-agent integration, automatic skill/hook, or professional-performance improvement has been validated.
