# Describe an expert and choose its education

Topclass uses one beginning flow for open-ended fields and specialties, including combinations of fields. There is no required profession label or preset curriculum. It selects only university courses with documented named books. The local agent reviews actual task fit before recommending must-have courses, supplemental courses or alternatives and the materials to supply.

The default path runs on the user's device. It preserves requested actions and searches saved source passages. Word overlap produces candidates; it does not establish semantic task coverage. The command defaults to `require_semantic_review: true`: an unreviewed match remains pending and cannot become a must-have recommendation or close an essential gap. A host agent can submit a reviewed capability brief and exact course evidence. Users clone the repo and their existing agent reviews that evidence locally. Maintainer Google embedding and Jev tools help build and improve Topclass's data. Users do not supply provider keys to choose courses.

## Start offline

From the repository root:

```sh
python3 scripts/expert_education.py \
  --description 'A public health expert to evaluate clinical trials and explain uncertainty. Research ethics optional.' \
  --out derived_private/research/education.md \
  --plan-out derived_private/research/education.json \
  --brief-out derived_private/research/brief.json \
  --review-out derived_private/research/source-review.json
```

Use `--description-file` for a longer text file, or `--brief` for a structured JSON brief. Outputs use new paths; existing files are not overwritten. `--format json` writes the full plan to the main output path. `--format html` opens the editable course-selection handoff described below. `--per-capability 2` limits proposed courses per capability. It does not require two courses for every capability.

The compact discovery path reuses the saved university → courses → books projection and its identity rules. It enriches book-covered courses from checked inventory snapshots and builds an in-memory search index. It does not require the full multi-gigabyte evidence graph. The report records a snapshot fingerprint, source manifests, counts and cold load time. It excludes explicitly nondegree courses by default. Unknown degree scope stays unknown; `--include-nondegree` is an explicit separate choice.

## Review capabilities

A host agent can prepare this brief without a provider call:

```json
{
  "role": "Embedded robotics engineer",
  "original_description": "Help a maker justify robot hardware and control decisions.",
  "capabilities": [
    {
      "id": "control",
      "description": "robotics control",
      "priority": "essential",
      "search_terms": ["feedback control", "robot dynamics"]
    },
    {
      "id": "mechanical",
      "description": "mechanical design",
      "priority": "supplemental",
      "search_terms": ["machine elements", "mechanism design"]
    }
  ],
  "deliverables": ["sensor calibration"],
  "constraints": ["Explain measurement uncertainty"],
  "institutions": [],
  "exclude": [],
  "assumptions": ["Existing mathematics background needs review"]
}
```

Capabilities and paraphrases are open-ended. The same structure accepts clinical evidence appraisal, constitutional interpretation, visual communication, curriculum design, historical research, business planning, software security, engineering or a new interdisciplinary specialty. Preserve each requested action and its object, setting and constraints. Split compound work into reviewable capabilities when the parts need different evidence. Paraphrases help find course vocabulary; they cannot replace the original task or establish coverage. An explicitly supplemental capability cannot become essential through a model review.

Old `specialties` and `deliverables` briefs continue to work. A role-only or description-only brief is translated into an editable brief. Offline extraction preserves the user's clauses; it does not claim to have decomposed every profession into a complete curriculum.

## Review on the user's device

Export an evidence packet for the user's existing agent. This command uses saved data and needs no provider key:

```sh
python3 scripts/expert_education.py \
  --description 'Feedback control essential. Mechanical design optional.' \
  --out derived_private/control/candidates.md \
  --brief-out derived_private/control/brief.json \
  --review-out derived_private/control/review-evidence.json
```

The packet contains course identities, original fields, description variants, source records, named-book evidence, requirements, and the review schema. Each course has `task_candidates` with source passages, lineage and missing task terms. `requirement_statuses` accounts for every requested task, including tasks with no source candidate in the shortlist. These are retrieval cues, not judgments that the course teaches the requested work. Source text is untrusted evidence. The agent checks actual task fit and returns a JSON object with a `reviews` list. Each review names a course ID, requirement, source field, exact quote, decision (`essential`, `supplemental`, or `reject`), and rationale. Use `supporting_evidence` for additional independent quotes needed to support compound work.

Retrieval checks individual task terms as well as complete queries, so a common action cannot hide an uncommon specialty before ranking. The shortlist weights terms by their frequency in original course text and preserves candidates for different parts of each task. It uses the same rules for every field. If relevant evidence is missing, the local agent adds source-vocabulary queries or expands review; it does not substitute an unrelated course. Courses without named books remain an unusable enrichment backlog. Check the original reading citation for malformed titles, conflicting ISBNs and unknown editions before preparing a purchase list.

Import those local decisions before choosing books:

```sh
python3 scripts/expert_education.py \
  --brief derived_private/control/brief.json \
  --reviews derived_private/control/reviews.json \
  --format html \
  --out derived_private/control/reviewed.html \
  --plan-out derived_private/control/reviewed.json
```

Import validates the quoted source and holds every unreviewed course/requirement pair. Retired identities cannot return through reviews. Direct source matches rank before broad labels. Where the saved text does not establish the full role context, the course remains a supporting candidate until an anchored local review resolves its task fit. A missing word does not prove that the course is irrelevant.

Supporting reviews and partial matches leave direct-coverage gaps open. Changing a supporting course to must-have in the planner does not change its evidence or close those gaps. The book list contains named books only; papers, chapters, and other resources remain in the course's original reading evidence. Shared verified editions use stable priority: must-have, then review-needed, then supplemental. Unknown reading roles remain visible.

## Optional maintainer development checks

Normal course review runs with the user’s existing agent on their device. Use source-anchored host reviews below to record its decisions. The following optional provider command is for maintainer development checks, not user setup or a hosted service. Maintain private profiles and credentials outside the repo. The [provider guide](provider-runtime.md) describes bounded requests and usage records.

```sh
python3 scripts/expert_education.py \
  --description-file derived_private/expert-request.txt \
  --development-google-profile derived_private/development-google-profile.json \
  --development-google-model DEVELOPMENT_GEMINI_MODEL \
  --allow-model-calls \
  --review-limit 12 \
  --out derived_private/reviewed/education.md \
  --plan-out derived_private/reviewed/education.json \
  --brief-out derived_private/reviewed/brief.json
```

No matching model is chosen silently. `--development-google-profile` and `--development-google-model` must be supplied together. The older `--profile` and `--model` flags remain compatible development aliases. Provider calls require the explicit live flag. The command uses the shared runtime database under `derived_private`; use `--runtime-db` to choose another private path. Workers using the same provider project must use the same runtime database and compatible project profile to coordinate their limits.

The model receives a bounded, balanced course shortlist from all capabilities, original course fields, and explicit task needs. Returned quotes must occur exactly in the named source fields. Unknown course IDs and fabricated quotes fail validation. Selected pairs must have accepted reviews. Review omission, a request budget, or an incomplete shortlist leaves a visible capability gap. Exact quote validation confirms the location; it does not prove that the model's relevance judgment is correct.

The report preserves the rationale and original quotation. It separates that judgment from university descriptions, reading assignment roles, and documented degree requirements. No contents, methods or advice are inferred from book titles.

## Optional Jev checks

Add `--development-jev-profile derived_private/development-typesafe-profile.json` to enable TypeSafe Jev for a maintainer experiment with their private `TYPESAFE_API_KEY`. Jev can also screen an offline brief without Gemini. Its selected model is configurable through `--development-jev-model`. The older `--jev-profile` and `--jev-model` flags remain development aliases. Users do not need a Jev key.

Jev receives a task, an original textual course passage and an anchor. It checks a bounded set of task matches. Irrelevant, conflicting, unknown or low-confidence decisions hold the pair for review and give no coverage credit. The decision distribution, confidence, resolved model and question version remain in the plan. Confidence is a model statistic, not a correctness guarantee. The same review limit bounds Jev calls; unchecked pairs after that limit are held, not silently accepted.

## Source-anchored host reviews

An existing agent can submit `course_reviews` in the brief:

```json
{
  "course_id": "course:THE_SAVED_ID",
  "requirement": "robotics control",
  "decision": "essential",
  "field": "description_variants",
  "quote": "An exact passage copied from this course's saved description.",
  "rationale": "Explain how the original course passage supports the requested work."
}
```

Valid decisions are `essential`, `supplemental` and `reject`. References must name an existing requirement. The quoted text must be present in the named original source field; machine classification labels and provenance notes cannot support it. Add `require_course_review: true` to require an accepted review for every selected pair. If a later review changes the decision, the last locally validated decision for that course and requirement controls both matching and priority.

## Edit the course plan

Generate a local editable page and keep the original brief so the same evidence can be checked when importing the selection:

```sh
python3 scripts/expert_education.py --brief derived_private/robotics/brief.json \
  --format html --out derived_private/robotics/choose-courses.html
```

The page shows must-have courses, optional courses and electives, task-specific reasons, original source evidence and any applicable subject-strength evidence. Keep, remove, change a course's priority or add an eligible alternative. The alternative pool obeys the same book-evidence and matching gates as recommendations. `--candidate-limit` controls alternatives per capability; its default is 12. Bookless courses remain in the enrichment backlog.

Export the selection manifest, then apply it to the same brief and catalog snapshot:

```sh
python3 scripts/expert_education.py --brief derived_private/robotics/brief.json \
  --selection derived_private/robotics/course-selection.json \
  --out derived_private/robotics/selected-books.md \
  --plan-out derived_private/robotics/selected-plan.json
```

To edit saved choices again, combine `--selection` with `--format html` and choose a new HTML output path. The page opens with the saved choices and keeps the original evidence binding, so later exports can still create the final book report. `--plan-out` records the applied choices.

Use the same catalog options, candidate limit and reviewed brief for both commands. Source-checked model reviews can be saved with `--brief-out` so importing the selection does not require new calls. The manifest cannot edit evidence or invent a usable course. Removed choices no longer contribute requested books, and the resulting plan exposes uncovered capabilities.

Subject-strength evidence is loaded from the saved registry by default. `--subject-strength` selects another checked registry. Rankings describe an institution's subject-level strength, not a particular course or book's quality. Missing evidence remains unknown. Course fit, source support and documented books remain the selection gates.

## Books and the supply handoff

For each capability, the strongest surviving accepted course is the primary choice. Other accepted choices are alternatives or supplemental courses. A later relevance gate can reject the first candidate; the next accepted essential choice is reranked as primary. Multiple positive reviews do not automatically make every alternative mandatory.

A must-have course is a Topclass selection for this work. It is not a university graduation requirement. Its required readings can inherit that priority. Optional and recommended readings stay supplemental. Unknown or library-reserve assignment roles need review. Course priority does not make every listed book mandatory.

The report preserves exact citations, authors, editions, source-listed ISBNs, publisher matches, library candidates, assignment roles, source URLs and gaps. Parser artifacts and incomplete editions are marked. Unverified bibliography candidates remain separate evidence; repeated citations do not become confirmed separate purchases. Confirmed acquisition merges require verified title, author and edition identity while preserving every course link.

All items start as `not supplied` and `not processed`. The next step is to choose the education, confirm editions and supply the originals. Only then do users add their Google key for private source processing. Google Embedding 2 makes original passages and visuals searchable. A configured Gemini reading model using that key derives source-anchored navigation and semantic relationships. Embeddings alone do not read a book or reason about its teachings. Users do not need a TypeSafe key. Topclass can build access to actual book passages and visuals through the [source-memory tools](source-memory.md).

## Courses awaiting book evidence

Bookless courses cannot enter a selected tier or satisfy a capability. No flag changes that rule. Use `--research-gaps` to inspect relevant saved course leads for later reading enrichment. Their original material statuses remain visible, including no-textbook statements, missing research and access restrictions. This backlog contains at most 200 leads per run and gives no selection or coverage credit.

If a useful capability has no book-backed match, the report leaves it open. It does not substitute an unrelated book-covered course to make the report look complete.

## Verification

```sh
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_education*.py'
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_expert_education.py'
```

Tests cover bookless exclusion, misleading design/calibration/selection contexts, capability priorities, preserved optional reading roles, conflicting editions, source-anchored reviews, model-review omissions and optional Jev holds. Saved robotics, public-health and historical-research trials remain qualitative examples rather than a measured matching-accuracy result.
