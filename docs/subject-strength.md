# Subject strength evidence

School strength helps choose between courses with equal task fit and source evidence. It cannot make a course without documented books usable. It does not establish that a course, textbook, or extracted teaching is better.

The initial evidence file contains 29 verified institution entries across five subject mappings. It is a small seed, not full coverage of the 12 schools. Brown, Cornell, Dartmouth, and Penn remain unknown in this seed; absence is not a poor ranking.

[Times Higher Education's official 2026 release](https://www.timeshighereducation.com/press-releases/world-university-rankings-subject-2026-out-now) supplies the selected computer science, engineering, law, medical and health, and arts and humanities entries. Attribute these entries to “Times Higher Education World University Rankings by Subject 2026” and link to each full subject table. [Its methodology](https://www.timeshighereducation.com/world-university-rankings/world-university-rankings-subject-2026-methodology) evaluates institutions with indicators recalibrated by subject.

[QS's official 2026 results](https://www.qs.com/insights/qs-world-university-ranking-subject) supply four engineering and technology entries. [QS's methodology](https://www.topuniversities.com/subject-rankings/methodology) includes academic and employer reputation and research indicators. These broad scopes differ from THE's subjects. The stored providers remain separate.

## Matching and comparison

Each entry preserves institution, provider, provider subject, year, exact rank or rank band, ties, source URL, full ranking URL, methodology URL and version, retrieval date, review state, and attribution. The checked-in mappings are reviewed Topclass task phrases, not official course classifications. Unmapped work and work spanning multiple mapped subjects return an explicit unknown state. This avoids silently assigning a medical AI task to either computer science or health.

Selection first applies the existing book, task fit, source review, coverage, semantic relevance, and other evidence gates. Only candidates with the same complete fit tuple may use ranking evidence. Every candidate in a tied group must have comparable evidence from the same provider, year, subject, and methodology. Unknowns preserve the entire group's order. Overlapping bands preserve order. Equal ranks retain stable order. Lower rank numbers win only within a valid comparison. The policy prefers THE over QS when both cover the whole group; it never averages the two providers or uses QS to break a THE tie.

This policy deliberately leaves some choices unchanged. It protects useful course evidence from a stronger university reputation and exposes incomplete ranking coverage. Add further primary-source records with review rather than guessing missing ranks or copying a complete commercial ranking dataset.

## Integration

`load_subject_strength(path=None)` reads and validates `data/subject-strength.json`. `strength_evidence(payload, requirement, index=None)` returns evidence or an unknown reason. Course institution aliases use the existing catalog identity resolver.

`rerank_candidates(items, requirement, fit_key, index=None)` accepts the existing eligible candidate dictionaries, including `node.payload` and `named_material`. Pass candidates already sorted by source fit and pass the fit tuple excluding its final stable course ID. Apply this before selecting primary courses and calculating materials; it can then affect the choice without rewriting roles or acquisition evidence afterward.

`annotate_plan(plan, index=None)` returns a deep copy with per-course `school_strength` and a `subject_strength_policy` record. It preserves all selection roles, source matches, reading evidence, and original input. The editable plan should show the provider subject, year, rank or band, attribution, and source links beside the course. Labels must say school subject strength rather than course rank.

Validation rejects duplicate institution/provider/year/subject entries, invalid dates, missing provenance, unreviewed mappings, invalid bands, and unsafe source URLs. Tests cover actual tie-breaking, unknown coverage, fit and book gates, mixed years, tied ranks, ambiguous work, and annotation without selection changes. No provider call or book processing is needed for this step.
