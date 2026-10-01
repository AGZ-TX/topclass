# Fresh course-product validation — 1 October 2026

The new `scripts/expert_education.py` CLI produced usable, book-backed reports for three contrasting plain descriptions, without building the full education graph. Saved course evidence and local source-anchor checks work. Offline interpretation and lexical matching still need task-fit review; passing an anchor check does not establish educational relevance.

This review used only this repository, its instructions, documentation, implementation, and saved catalog/material evidence. No credentials were read, no provider API calls were made, and no books were downloaded or processed. Another agent was actively changing catalog/classification sources; this report records the tested snapshot rather than claiming current institutional adoption.

## Inputs, snapshot, and commands

Private inputs, reports, plans, fixture reviews, and checks are under `derived_private/fresh-course-validation-2026-10-01/`. The authoritative successful reruns are `robotics-source-verified-*`, `health-intent-verified-*`, and `history-intent-verified-*`. Earlier outputs preserve the defects found during review.

All three successful reruns and the source-review fixture harness used snapshot `c3279f1e0931c2919a578e36350051623eac1beb91a7f93826a04c2bdcd6c7b9`: 4,940 usable course groups, with explicit nondegree courses excluded and unknown scope retained. The loader uses in-memory postings over saved evidence; no full SQL graph was rebuilt. CLI loads took approximately 28–35 seconds when run concurrently. Implementation hashes and source manifest fingerprints are saved privately.

The descriptions were:

- Robotics: “I need an embedded robotics engineer to design mechanical prototypes and calibrate sensors. Must understand robotics control. Optional: engineering ethics. Exclude forecasting and software-only C++ design. Use MIT courses only.”
- Public health: “I need a public health expert to evaluate epidemiology and causal inference for population health interventions. Optional: risk communication. Exclude molecular biology and clinical diagnosis. Use courses with named readings.”
- History: “I need a medieval history expert to evaluate archival sources and historical arguments. Optional: paleography. Exclude machine learning and computer science. Only Harvard and Yale courses.”

Each description was passed to the following command with its respective output prefix:

```sh
python3 scripts/expert_education.py --description 'DESCRIPTION' --research-gaps \
  --out derived_private/fresh-course-validation-2026-10-01/DOMAIN-verified.md \
  --brief-out derived_private/fresh-course-validation-2026-10-01/DOMAIN-verified-brief.json \
  --plan-out derived_private/fresh-course-validation-2026-10-01/DOMAIN-verified-plan.json
python3 derived_private/fresh-course-validation-2026-10-01/validate.py
python3 -m unittest scripts.tests.test_expert_education scripts.tests.test_education_selection
```

## Useful output

| Plain-description case | Must-have courses | Supplemental courses | Material evidence candidates | Bookless backlog |
|---|---:|---:|---:|---:|
| Robotics, MIT only | 1 | 5 | 38 | 80 |
| Public health | 2 | 3 | 12 | 200 |
| Medieval history, Harvard/Yale only | 1 | 0 | 1 | 69 |

Material counts are citation/edition candidates, not unique purchases. Unknown editions and unverified bibliographies are held for verification; repeated citations can remain separate acquisition candidates.

The final offline robotics plan selects MIT 6.8210 **Underactuated Robotics** as must-have. Its original catalog passage names robotic manipulators, robust control, and motion planning, and its reading candidates include *Applied Nonlinear Control*, *Nonlinear Dynamics and Chaos*, and *Dynamic Programming and Optimal Control*. MIT 2.12 **Introduction to Robotics** is a supplemental alternative, with a passage naming robotic arms, brushless motor control, navigation, and integration; its saved readings include *Robot Analysis and Control*. MIT 2.72 **Elements of Mechanical Design** is a partial supplemental match with *Mechanical Engineering Design*, *Design of Machinery*, and *Machinery’s Handbook*. MIT 2.002 **Mechanics and Materials II**, ESD.932 **Engineering Ethics**, and 2.019 **Design of Ocean Systems** are also supplemental. The ocean course explicitly states “Lectures on ethics in engineering practice included”; this supports a topic candidate, not proof that its listed books teach the requested ethics. Explicitly optional readings remain supplemental even when their course is must-have.

The deterministic, source-anchored model-response fixture selects MIT 6.8210 and ESD.932. The final source-term guard applies to titles and short metadata; it preserves relevant terms separated within an original description sentence.

The health plain-text plan selects Harvard HPM 559 **Introduction to Qualitative Research Methods for Public Health** and Dartmouth BIOL 49 **Foundations of Epidemiology I** as must-have; Harvard ID 201 **Core Principles of Biostatistics and Epidemiology for Public Health Practice** and two saved Harvard causal-inference course identities are supplemental. Named readings include *Epidemiology: An Introduction*, *Principles of Biostatistics*, *Causal Inference for Statistics, Social, and Biomedical Sciences*, and *Mostly Harmless Econometrics*. Shared-looking bibliography records remain separate unless verified identity supports a merge.

The history plan selects Harvard HIST 2050 **Medieval Societies and Cultures: Proseminar**. Its documented candidate is *The Making of Lay Religion in Southern France, c. 1000–1350*. Archival evaluation, historical arguments, and paleography remain explicit gaps. One book-backed candidate does not complete this expert education.

All selected courses have named-book evidence. The backlogs have no selection or capability-coverage credit. Robotics and history backlogs now respect their institution filters. Every acquisition assignment inspected had saved source URLs, and reports retain original citations, stated editions, ISBN uncertainty, and reading roles. Materials are marked not supplied and not processed.

## Failures found and repaired during this review

1. All three initial real CLI runs failed with `TypeError: child() takes 2 positional arguments but 3 were given` in `course_discovery.py` bibliography-manifest paths. The owner repaired this; the three actual saved-data reruns succeeded.
2. Offline parsing initially turned exclusions and optional interests into essential capabilities and discarded institution constraints. The owner repaired explicit optional, exclude/avoid, institution-only, existing-knowledge, and negative-course language. Additional checks confirm “No machine learning courses” and “Do not recommend forecasting courses” become exclusions rather than positive capability requests.
3. “Engineering ethics” was reduced to “ethics” by role-noise removal, selecting MIT 21A.215 **Disease and Health: Culture, Society, and Ethics** and unrelated medical-anthropology books. Engineering is now retained as a capability qualifier; this exact course is absent from the verified plan.
4. The MIT-only backlog initially contained Stanford fiction/AI courses; the Harvard/Yale history backlog contained MIT, Berkeley, and Stanford leads. The owner applied filters before the research cap. Verified robotics/history backlogs have 80/69 entries within the requested institutional scope.
5. “Evaluate epidemiology” initially stayed uncovered despite book-backed Dartmouth BIOL 49 and Harvard ID 201. The owner removed leading task verbs from topical capability labels while preserving the original description. The updated actual health CLI selects BIOL 49, and its epidemiology capability now has a candidate match.
6. “Use courses with named readings” initially became an essential education capability and an uncovered gap. The owner classified explicit material requirements as constraints. The updated actual health CLI retains the instruction in constraints, never as an educational topic.
7. The intermediate robotics plan still selected HST.590 **Biomedical Engineering Seminar Series: Topics in Medical Ethics and Responsible Conduct in Research** from distant engineering/ethics words in its title. The owner added a source-term proximity guard. The final actual robotics CLI excludes HST.590 and the earlier 2.993 boat-design candidate; direct Engineering Ethics remains selected.
8. Applying that guard to full descriptions initially suppressed relevant Underactuated Robotics evidence. The owner narrowed it to titles and short metadata. The final actual robotics rerun restores 6.8210 as must-have while continuing to hold HST.590; the affected long-description and misleading-title regressions pass.

## Remaining task-fit limits

Mechanical-prototype matching remains partial. The title/short-metadata source-term guard removes the tested misleading titles, while original description sentences preserve relevant robotics-control recall. Broader semantic accuracy has not been measured. No source says these are the best courses for embedded robotics; shared source terms and valid quotations do not establish educational suitability or book teachings.

The public-health backlog reaches the 200-entry cap and includes broad, partial matches. Backlog completeness and semantic precision are not established. Free-form constraints remain visibly unchecked rather than silently credited.

## Review fixtures, tests, and replay

The private harness exercises three validated host briefs and three deterministic model-response fixtures against actual saved course IDs and quoted fields. The latest run passed 74 local assertions covering named-book gates, separate optional priorities, source-anchor validation, rejection of invented quotes, edition verification holds, and deterministic host replay. The source-review fixtures produce MIT 6.8210/ESD.932, Dartmouth BIOL 49, and Harvard HIST 2050 selections. Assertion counts change with acquisition candidates because many checks are per material; these are not a fixed benchmark score.

These are offline fixtures, not successful live model calls or evidence of model relevance accuracy. A host quote/rationale can pass local anchoring even when its pedagogical interpretation is weak. The harness tests the evidence contract; it does not certify source teachings, professional competence, or expert completeness.

The focused product tests passed **37 tests** before the final proximity scope adjustment. After that adjustment, the three affected description-recall, domain-qualifier, and misleading-sense regressions passed independently, and the actual saved-data CLI/harness reruns passed as described above. An expanded expert/selection/course-map run passed 43 tests and failed one course-map test with `Classification taxonomy version mismatch: classified-2026-27`. Earlier in this review the narrower predecessor run passed 40 tests. The mismatch appeared while the external database agent was updating taxonomy/classification state; this reviewer did not modify or overwrite that state. The error should be rechecked after the catalog update finishes.

An attempted write to an existing report path failed before loading with “Output path already exists; choose a new report path,” preserving the saved report. A CLI replay from the saved robotics brief produced identical JSON except for measured `snapshot.build_seconds`; course identities, priorities, acquisitions, gaps, and backlog all matched. The private `cli-replay-check.json` records this comparison.
