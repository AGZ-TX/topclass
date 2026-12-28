# Reliable education discovery

Topclass selects course candidates for a stated job. A strong candidate has relevant saved course text, clear university provenance, and visible limits. It is not a universal ranking. A word match does not prove that a course teaches every required capability.

The map comes first. Supplied-material trials, source-derived skills, and agent performance checks remain later work.

## Stable identities and SQL

The same 12 universities have stable IDs. Short names and full names resolve to one university. Weill Cornell Medicine is a school under Cornell, not a thirteenth university. Raw institution names and all historical C001-C366 IDs remain unchanged in source records. Course keys do not merge merely because their titles look alike. Book candidates remain candidates until bibliography and edition identity are verified.

SQLite schema version 1 is in `scripts/education_schema.sql`. No database server or ORM is required.

| Tables | Purpose |
|---|---|
| `institutions`, `institution_aliases`, `schools` | Canonical identities and school ownership |
| `catalog_courses`, `catalog_course_sources` | Indexed course view and separate source-scope records |
| `catalog_imports`, `catalog_scopes`, `catalog_nodes`, `catalog_edges` | Import fingerprints and ownership for safe refresh |
| `catalog_reviews` | Current and stale label reviews |
| `nodes`, `edges`, `search`, `search_lookup`, `vectors`, `meta` | Evidence graph, bounded search updates, and optional compatible embeddings |

JSON, evidence states, school ownership, and relationships have SQL checks. Version-zero graph databases migrate in one transaction. A failed migration rolls back schema and data changes. Private source nodes, knowledge, review states, and vectors remain intact. Catalog refresh retires removed courses from active lexical and semantic discovery but retains records needed by private links or review history.

Material-status facts belong to their source scope. One source's blocked lookup cannot replace another source's named book evidence. If a scope is removed, a remaining scope's course view is restored. Catalog entries and term facts remain distinct in the preserved source records; the SQL course view is not proof of a scheduled section.

```sh
python3 scripts/education_graph.py --db derived_private/education.db build
python3 scripts/education_graph.py --db derived_private/education.db backup \
  --out derived_private/education-backup.db
python3 scripts/education_graph.py --db derived_private/education.db refresh
```

`build` requires a fresh graph. `refresh` is explicit and transactional. `backup` refuses to overwrite a file and checks the saved database after reopening it. Keep a verified backup before an upgrade. Do not put private databases in Git.

## Labels and review

Taxonomy 2.1 has 21 broad areas and 37 specialties. It includes health, education, sciences, humanities, languages, arts, environment, and social science, alongside the original technology and business domains. Specialty records point to broad area IDs. Rules-v3 adds sourced institutional subject context and more specific title evidence. These are discovery labels, not verified learning outcomes. The [interactive atlas](bubble-map.md) documents the optional all-course Jev field classification and its independent model/source warnings.

Rules-v3 preserves official labels and records the field and phrase behind each match. Specific course content can refine generic program context, and sourced institutional subject prefixes add context without inventing department facts. Equal-strength primary conflicts remain unresolved, with all candidates visible. A parser warning or conflicting source view stays in the review queue. The 487 registrar-unverified Princeton bookstore identities remain unverified even when Jev can propose a subject label.

Reviews require a reviewer, rationale, quoted saved source evidence, and explicit label choices. Each review is bound to course identity, source fingerprint, and classification fingerprint. A changed source or rule result makes the review stale. An unchanged valid review survives refresh. Previous candidate labels and stale reviews remain available for audit.

```sh
python3 scripts/classification_review.py sample \
  --map-root data/expansion --limit 200 --out derived_private/review-sample.json
python3 scripts/course_map.py --reviews derived_private/reviews.json \
  --institution MIT --format json --out derived_private/mit-reviewed-map.json
python3 scripts/education_graph.py --db derived_private/education.db refresh \
  --reviews derived_private/reviews.json
```

Sampling is deterministic across university, primary area, and review status. The generated templates are not approvals. `evaluate --input MAP.json --reviews REVIEWS.json` reports multilabel false positives, false negatives, precision, recall, and F1 by label and university. It evaluates only explicit matching reviews. Synthetic tests and unreviewed samples do not establish real classification accuracy.

To rebuild the derived indexes after an approved taxonomy change:

```sh
python3 scripts/classify_courses.py --all --replace
python3 scripts/verify_expansion.py
```

The rebuild stages all registered indexes before replacing derived files. It does not rewrite the original inventories or historical baseline. Do not load or edit indexes during replacement. Strict loading rejects missing pairs and taxonomy-version mismatches. `course_map.py --allow-partial` is an explicit research exception and emits a warning.

## Coverage and next research

```sh
python3 scripts/catalog_coverage.py --as-of 2026-10-01 \
  --out derived_private/catalog-coverage.json
```

The report contains university and observed school labels, a university/subject matrix, source scopes and dates, classification states, prerequisite and program-role evidence counts, separate material statuses, and a research queue. Counts refer to the saved expansion map, not the separate historical baseline.

The official school, program, and course denominators are not established. Completeness therefore remains unknown. An empty subject cell does not prove that a university lacks the subject. A saved prerequisite statement is not an automatically resolved prerequisite chain. A missing book citation does not mean no materials exist.

First establish official source scope. Then review uncertain labels, capture missing descriptions, map prerequisites, and map named program requirements. Keep source-access failures separate from unsearched courses. This report identifies work; it does not claim that those missing sources have been collected.

## Task fit and checks

Specialties and deliverables both drive selection. Matches quote saved course fields. Candidate labels and optional semantic similarity cannot replace source-text support. Normalized word overlap is reported as lexical fit, not educational coverage. The expert workflow selects only book-backed courses; bookless catalog leads remain research gaps, not usable education.

Briefs can use `institutions`, `academic_areas`, `levels`, `exclude`, `require_reviewed_classifications`, and `require_material_evidence`. Unknown levels do not pass a requested level filter. Child-school filters stay school-specific. Free-form `constraints` remain explicitly unchecked. Prerequisites and core/elective roles stay unmapped unless source evidence supports them against a named program and requirement group.

```sh
python3 scripts/education_graph.py --db derived_private/education.db plan \
  --brief docs/agent-education-brief.json --out derived_private/plan.json
python3 scripts/verify_education_map.py --db derived_private/education.db
python3 scripts/verify_education_map.py --db derived_private/education.db --require-supported-fields
```

The full-map check validates the 12 university identities, course count, C001-C366 preservation, database integrity, search coverage, and six cross-domain discovery cases. These checks need no supplied books, API keys, or provider calls. They are not a professional-performance benchmark.

The report also counts active academic-scope courses with named book evidence and their universe course groups. It separates empty or invalid supported-field lists from older records with no facet metadata. Explicit nondegree courses are excluded; unknown degree scope remains visible. Bookless leads, chapter-only records, and no-textbook statements do not enter this book-backed check. Multiple supported fields do not require a unique primary label. Raw primary labels cannot fill an empty supported-field list.

Use `--require-supported-fields` for the supported-field release gate. It fails if any book-backed academic source identity or course group lacks a saved taxonomy-valid discovery facet, including records without facet metadata. A supported group cannot hide an unresolved source version. The default keeps older pre-overlay databases usable and reports their gaps. A passing gate establishes discovery metadata availability, not model accuracy, current adoption, learned knowledge, or task fit.

More source coverage and representative source review are still required before Topclass can promise reliable selection for any job.
