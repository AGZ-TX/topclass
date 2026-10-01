# Describe an expert and choose its education

Topclass now has one beginning-flow command. It selects only university courses with documented named books. It produces must-have courses, supplemental courses or alternatives, exact reading evidence, and a report that ends when the user supplies books.

The default path runs offline. It extracts clauses from a plain description and searches saved source passages. These are candidate judgments. A host agent can submit a reviewed capability brief and exact course evidence. A user-selected Gemini model can interpret the description and review course relevance. In model mode, an unreviewed course/capability pair receives no selection or coverage credit.

## Start offline

From the repository root:

```sh
python3 scripts/expert_education.py \
  --description 'An embedded robotics engineer who designs mechanical prototypes and calibrates sensors' \
  --out derived_private/robotics/education.md \
  --plan-out derived_private/robotics/education.json \
  --brief-out derived_private/robotics/brief.json
```

Use `--description-file` for a longer text file, or `--brief` for a structured JSON brief. Outputs use new paths; existing files are not overwritten. `--format json` writes the full plan to the main output path. `--per-capability 2` limits proposed courses per capability. It does not require two courses for every capability.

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

Capabilities and paraphrases are open-ended. They are interpretations of the user's work, not facts about a book. Essential capabilities support the must-have course choices. An explicitly supplemental capability cannot become essential through a model review. Free-form conditions remain visibly unchecked unless represented by a supported filter or a source-anchored review.

Old `specialties` and `deliverables` briefs continue to work. A role-only or description-only brief is translated into an editable brief. Offline extraction preserves the user's clauses; it does not claim to have decomposed every profession into a complete curriculum.

## Use the selected Gemini model

Keep the user's Google key in `GEMINI_API_KEY`. Provide a nonsecret Google project profile with the user's free or paid account mode and observed project limits. The [provider guide](provider-runtime.md) describes configuration, shared pacing, controlled retries and usage records.

```sh
python3 scripts/expert_education.py \
  --description-file derived_private/expert-request.txt \
  --profile derived_private/google-profile.json \
  --model YOUR_SELECTED_GEMINI_MODEL \
  --allow-model-calls \
  --review-limit 12 \
  --out derived_private/reviewed/education.md \
  --plan-out derived_private/reviewed/education.json \
  --brief-out derived_private/reviewed/brief.json
```

No reading model is chosen silently. `--profile` and `--model` must be supplied together. Provider calls require the explicit live flag. The command uses the shared runtime database under `derived_private`; use `--runtime-db` to choose another private path. Workers using the same provider project must use the same runtime database and compatible project profile to coordinate their limits.

The model receives a bounded, balanced course shortlist from all capabilities, original course fields, and explicit task needs. Returned quotes must occur exactly in the named source fields. Unknown course IDs and fabricated quotes fail validation. Selected pairs must have accepted reviews. Review omission, a request budget, or an incomplete shortlist leaves a visible capability gap. Exact quote validation confirms the location; it does not prove that the model's relevance judgment is correct.

The report preserves the rationale and original quotation. It separates that judgment from university descriptions, reading assignment roles, and documented degree requirements. No contents, methods or advice are inferred from book titles.

## Optional Jev checks

Add `--jev-profile derived_private/typesafe-profile.json` to enable TypeSafe Jev with `TYPESAFE_API_KEY`. Jev can also screen an offline brief without Gemini. Its selected model is configurable through `--jev-model`.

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

## Books and the supply handoff

For each capability, the strongest surviving accepted course is the primary choice. Other accepted choices are alternatives or supplemental courses. A later relevance gate can reject the first candidate; the next accepted essential choice is reranked as primary. Multiple positive reviews do not automatically make every alternative mandatory.

A must-have course is a Topclass selection for this work. It is not a university graduation requirement. Its required readings can inherit that priority. Optional and recommended readings stay supplemental. Unknown or library-reserve assignment roles need review. Course priority does not make every listed book mandatory.

The report preserves exact citations, authors, editions, source-listed ISBNs, publisher matches, library candidates, assignment roles, source URLs and gaps. Parser artifacts and incomplete editions are marked. Unverified bibliography candidates remain separate evidence; repeated citations do not become confirmed separate purchases. Confirmed acquisition merges require verified title, author and edition identity while preserving every course link.

All items start as `not supplied` and `not processed`. The next step is to choose the education, confirm editions and supply the originals. Only then can Topclass build access to actual book passages and visuals.

## Courses awaiting book evidence

Bookless courses cannot enter a selected tier or satisfy a capability. No flag changes that rule. Use `--research-gaps` to inspect relevant saved course leads for later reading enrichment. Their original material statuses remain visible, including no-textbook statements, missing research and access restrictions. This backlog contains at most 200 leads per run and gives no selection or coverage credit.

If a useful capability has no book-backed match, the report leaves it open. It does not substitute an unrelated book-covered course to make the report look complete.

## Verification

```sh
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_education*.py'
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_expert_education.py'
```

Tests cover bookless exclusion, misleading design/calibration/selection contexts, capability priorities, preserved optional reading roles, conflicting editions, source-anchored reviews, model-review omissions and optional Jev holds. Saved robotics, public-health and historical-research trials remain qualitative examples rather than a measured matching-accuracy result.
