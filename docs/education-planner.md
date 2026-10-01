# Choose courses, then books

Topclass’s editable education plan helps a user choose must-have courses, optional courses, and electives before obtaining books. It works as a single local HTML file. It needs no account, API key, server, or network request.

Generate a plan:

```sh
python3 scripts/expert_education.py \
  --description 'Feedback control essential. Mechanical design optional.' \
  --format html --out derived_private/robotics/education.html
```

Open the HTML file. Change priorities, remove courses, or search the prepared book-backed alternatives. The course cards show task reasons, original source quotes, course links, reading evidence, and school subject evidence. Evidence opens on request so the main view stays easy to scan. Ranking context identifies its provider, subject, year, rank or band, and methodology. Missing rankings stay unknown. Rankings do not prove course or book quality.

The book list and capability gaps update after each choice. Removing a course removes its book assignments. A book shared with another selected course stays in the list. Verified matching editions merge their assignments; uncertain identities and different editions stay separate. Optional reading remains optional even when its course is must-have.

**Save course choices** downloads a small JSON manifest. **Open saved choices** resumes those choices in the same plan. **Save book list** downloads a readable text list with reading roles and source citations. Reset restores the original recommendations. Undo restores the last removed course. Changes are held in the page’s memory until saved; closing or refreshing the page discards unsaved choices.

To create the final report from saved choices, rerun the original description and options:

```sh
python3 scripts/expert_education.py \
  --description 'Feedback control essential. Mechanical design optional.' \
  --selection /path/to/topclass-course-choices.json \
  --out derived_private/robotics/chosen-education.md \
  --plan-out derived_private/robotics/chosen-education.json
```

Use new output paths. The saved choices bind the full original plan and candidate evidence pool, including the catalog fingerprint. Changing source evidence, the brief, provider reviews, or candidate options requires a new planner. Loader timing is excluded from the fingerprint because it is not evidence. The importer rejects missing fields, extra fields, unknown IDs, duplicate IDs, invalid priorities, and stale fingerprints. Users can edit course IDs and priorities only; course and book identities are always read from the authoritative evidence.

Only courses with documented named books enter the planner. Adding an alternative preserves its existing source-supported matches; it cannot invent coverage or erase unmet capabilities. An added course receives a task-fit review marker. Selected output preserves the original recommendation separately from user choices. The original data and course-to-book assignments remain unchanged.

## APIs

`scripts/education_planner.py` exposes:

- `selection_manifest(plan, candidates=None)` creates the snapshot-bound choice manifest.
- `render_planner(plan, candidates=None, selection=None)` renders the portable HTML template. Optional validated saved choices set its initial state while retaining the original plan binding and reset defaults.
- `apply_selection(plan, selection, candidates=None)` validates choices and rebuilds course lists, capability gaps, and the materials report.

Candidates can be complete course-selection rows or an education-plan dictionary containing those rows. Raw graph nodes are insufficient because book assignment evidence and source-grounded match results are required. When an alternative repeats an original course ID, the original recommendation’s evidence is authoritative.

The template lives at `docs/templates/education-planner.html`. All course text uses DOM text nodes. Embedded data escapes HTML delimiters and Unicode line separators. Source links allow HTTP and HTTPS only. The page contains no external dependencies or provider credentials. Its preview book list uses the same priority and edition-grouping rules as the Python supply report; Python validation remains authoritative for imports.

## Interaction and motion review

Emil Kowalski’s web design and motion guidance informs the restrained layout, native controls, progressive disclosure, keyboard focus handling, and pointer feedback. Native selects, details, and status text cover this portable page’s needs. React primitives, Sonner, mobile-native, Swift, and Expo libraries do not apply to this stack. No library installation or variant approval is needed to use the finished planner.

| Before | After | Why |
| --- | --- | --- |
| Course updates replace focused controls | Restore the course priority control or nearby course/search control | Keyboard users can continue editing |
| All evidence appears immediately | Native expandable details preserve their open state | Keep decisions readable while retaining source access |
| Plain pointer presses | Pointer-only scale `.97`, 120 ms press and 100 ms release, `cubic-bezier(.23,1,.32,1)` | Subtle confirmation without delaying work |
| Motion could affect keyboard and reduced-motion users | Keyboard changes remain instant; reduced motion removes transforms | Respect input method and motion preferences |

Motion review: approve the implemented scope. Search, course list changes, keyboard actions, evidence expansion, and data counts do not animate. Press feedback is the only motion, with explicit property transitions, hover/pointer gating, and a reduced-motion override. Visual feel on real devices remains a manual check.

## Verification

```sh
.venv/bin/python -m unittest discover -s scripts/tests -p test_education_planner.py
```

The tests check removal and capability gaps, original recommendation retention, reading roles, verified shared editions, edition conflicts, alternative additions, invalid manifests, stale evidence, timing stability, and embedded-source escaping. Node checks the generated script syntax.

DOM verification uses optional `jsdom`, installed privately rather than added to production dependencies:

```sh
npm install --prefix derived_private/planner-dom-tests --no-audit --no-fund jsdom
TOPCLASS_JSDOM_MODULE="$PWD/derived_private/planner-dom-tests/node_modules/jsdom" \
  .venv/bin/python -m unittest discover -s scripts/tests -p test_education_planner.py
```

The DOM test exercises priority changes, removal, undo, adding alternatives, gap changes, book deduplication, optional roles, saved-choice import, source-lineage links, actual `annotate_plan` ranking output, script injection defense, and keyboard focus. It skips when `jsdom` is absent. No real browser rendering or book processing is implied by these checks.
