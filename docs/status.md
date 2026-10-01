# Progress and limitations

## Main universe view

The main view is university → courses → books. The [covered map](reports/universe-2026-10-01.html) has 3,289 covered course groups and 15,470 course-to-book links at the same 12 universities. The full saved projection has 94,583 conservative course groups; 91,294 have no named-book evidence. These are grouped saved views, not verified distinct current courses or a complete university denominator.

Repeated citations remain evidence under each book, not extra displayed books. Original source keys, citations, and snapshots remain unchanged. All 16,798 book evidence rows remain represented. Library candidates, source editions, invalid ISBNs, and source-version conflicts remain explicit. The [review](reports/universe-review-2026-10-01.md) records improvements and remaining gaps. Source-level counts below are diagnostic counts, not the main view's course or book-link totals.

## Preserved v0.4 baseline

Release 0.4 remains the last completed historical dataset. It contains 366 course/offering records across 12 schools, 196 book/reference relationships, 36 teaching-material records, 169 source/lookup entries, 118 research actions, 33 instructor-guidance entries, 40 selected-reading mappings, and 14 proposed agent profiles. Source checks are dated 26 September 2026; this repository expansion is not a fresh re-verification of every historical entry.

Only 64 of the 366 baseline course records have named references. The saved ledger still has 275 courses without a recorded book lookup, 14 restricted or retrieval-unresolved courses, 10 inspected without a named book, and 3 with an explicit no-textbook statement. A named optional book does not establish complete materials coverage. Work IDs are not exact edition identity, and bibliographic conflicts remain visible.

The 27 September 2026 expansion did not rewrite the baseline or turn an earlier conversational claim of an all-366 audit into saved data. The historical leads on MIT Software Construction, Dartmouth Databases, Princeton numerical-computing/ML mathematics, MIT Computer Systems Security, and Berkeley Databases remain leads unless they are independently represented in saved evidence.

## 2026-27 course map

The current 12-university map has 100,714 source course rows in 24 dataset pairs and 25 course inventory files. Identical stable course keys shared across catalog and term snapshots merge to 94,657 map identities. Of the source rows, 100,179 come from year-labelled catalogs, offerings, or program curricula; 487 are Princeton Fall 2026 eCampus bookstore identities whose Registrar status is unverified; and a separate 48-row PHS catalog supplement is undated. The source records cover mixed scopes: active catalogs, selected school catalogs, bookstore selectors, and term-specific schedules. This is a broad discovery map, not a complete all-school catalog or a claim that every listed course is offered in a particular term.

Coverage by university, source type, and access limit is documented in [catalog expansion](catalog-expansion.md). The Columbia additions remain partial; Princeton now includes annual undergraduate and permanent graduate catalogs, while term-level schedules remain limited to Computer Science. Cornell includes its 2026–27 Ithaca/Tech annual catalog and a separate Weill Cornell public supplement; the unified Weill Cornell catalog requires login. Yale professional-school coverage, CMU graduate coverage, Brown’s annual course index, and selected Harvard/Dartmouth school sources remain partial. Catalog scope is not silently expanded to an entire university.

All source course rows pass key, hash, taxonomy-reference, and classification checks under taxonomy version 2.0 and classifier rules-v2. The rebuilt index has 17,599 source rows marked for review. The larger count exposes equal-strength subject conflicts, description-only subject evidence, parser warnings, and unmapped identities; it does not establish a measured error rate. The 487 Registrar-unverified Princeton bookstore identities remain unmapped. The 21 broad areas and 37 specialty tags are Topclass discovery candidates, not official university labels or verified course outcomes. Merged source views can add further review flags.

## Course materials and overlap

The consolidated course-materials index creates one evidence/status row for every mapped course identity and each of the 366 v0.4 baseline courses. It preserves official source links, named books and other materials when found, search scope, and gaps. Statuses such as not researched, source access limited, ambiguous, or checked without a book citation are not claims that the course has no learning materials.

Named records include books and other learning resources where official course descriptions, term fields, or public course sources exposed them. Bibliographic candidates are grouped without deleting each course's assignment relationship. Unparsed compound lists are preserved as evidence but excluded from recurrence. The per-course file and its manifest are under data/expansion/course-materials-2026-27; [resource overlap and recurrence](resource-recurrence.md) explains identity confidence and current findings.

The earlier [1 October reading-enrichment passes](reading-enrichment.md) built a small supplement of 154 course keys and 398 book mentions. The [bulk public-source pass](bulk-readings.md) now brings the supplement to 8,886 named-book mentions at 1,160 course keys, with 5,518 source records. It inspects MIT OCW HTML, CMU public reserves, all saved Dartmouth materials fields, and Harvard public reserves. The 561 valid unlinked sources and 224 additional unparsed Harvard bindings remain separate from course coverage. Historical, undated, and indexed-only sources do not prove current adoption or live access.

The direct course-to-book view in `scripts/book_matches.py` exports titles, authors, stated editions, ISBNs, roles, and source URLs. The curated view has 3,545 checksum-valid course-listed ISBNs, 12 publisher edition matches, 1,828 library ISBN candidates, three unresolved publisher candidates, 3,475 missing ISBNs, and 23 invalid source ISBNs. Library ISBNs and editions remain separate from assigned metadata. Publisher evidence still binds only the original citations it resolved. No original citation is changed. The optional `--all-saved` view includes all 16,798 saved book mentions. Course-listed ISBNs are checksum-checked, not independently verified bibliographies.

Reading coverage separates named-book evidence from inspected curated reading sources and unresolved lookups. The combined ledger has 95,023 course keys; 3,302 have named-book evidence and 1,160 have a curated source-inspection record. All 18,073 earlier material dictionaries and all course keys remain preserved. Earlier access-limited and no-citation source statuses remain visible even when a later source names a book. Run `python3 scripts/reading_coverage.py --by-code-prefix --format json` for university and saved course-prefix coverage. These prefixes are not verified department boundaries.

| University | Course keys with named books, before → now | Book mentions, before → now |
|---|---:|---:|
| Berkeley | 21 → 21 | 47 → 47 |
| Brown | 374 → 374 | 1,253 → 1,253 |
| Carnegie Mellon | 26 → 66 | 43 → 116 |
| Columbia | 24 → 24 | 33 → 33 |
| Cornell | 1,238 → 1,238 | 5,088 → 5,088 |
| Dartmouth | 47 → 93 | 102 → 192 |
| Harvard | 18 → 552 | 39 → 4,662 |
| MIT | 85 → 456 | 265 → 3,967 |
| Penn | 15 → 15 | 46 → 46 |
| Princeton | 432 → 432 | 1,303 → 1,303 |
| Stanford | 14 → 14 | 51 → 51 |
| Yale | 17 → 17 | 40 → 40 |

The table compares the saved map immediately before and after the bulk pass. It counts source mentions, not unique books or complete required-reading lists. MIT spans 25 course-code prefixes. Harvard reserves include several participating schools, but one public query reached its pagination limit. CMU and Dartmouth improved but remain much smaller. Berkeley, Columbia, Penn, Stanford, and Yale still need broader public source discovery and verified course identities. Restricted or unpublished reading lists remain gaps; those routes were not bypassed. Topclass stores metadata and evidence, not a shared book library. Users supply their own books.

Degree and graduate-program requirements remain useful context for required and elective courses. The current enrichment does not collect term schedules, class times, or full graduation plans. Existing source dates and versions remain preserved.

**No book, lecture, or paper corpus has been processed into knowledge records.** Repeated citations are mentions, not evidence that the underlying concepts were extracted, repeated across books, or used by an agent. This branch adds reading jobs, reference packaging, and an opt-in embedding index as described below. Unattended extraction, automatic skill generation, and installed agent hooks remain unimplemented.

## What is implemented

- Preservation and validation for the exact v0.4 data archive and all C001-C366 source identifiers.
- Compressed source inventories and classification indexes for the 2026-27 snapshots described in the coverage document.
- Stable course-key deduplication across catalog and term source records while retaining source-record variants.
- Filters and JSON/CSV exports for university, academic area, expertise tag, term, and search text.
- A consolidated materials ledger with per-course status, provenance, named resource records, gaps, and recurring-resource candidates.
- Integrity checks for source hashes, course-key alignment, taxonomy version, record counts, and original course/reference relationships.

## Current boundaries

Program-specific core/elective requirement maps are still limited; only roles explicitly stated in a named program source are represented. No source books are downloaded, no paid processing service is used, and no assignments are required. Lectures remain optional. GLiNER, Jev, a specific embedding service, graph database, or agent framework is not mandatory.

The processing documents describe the source-first method. They are not evidence that any textbook has been digested. Agent integrations and performance benchmarks remain deferred.

The user selected [PageIndex](pageindex.md) for optional PDF-tree navigation on 1 October 2026. It does not replace SQL, resolve missing catalog evidence, or prove that material has been read. Setup uses no paid model calls or cloud uploads. Actual document indexing remains an explicit later action.

## Education graph implementation

The [education map](education-map.md) adds stable IDs for the same 12 universities, a Cornell/Weill Cornell school relationship, versioned SQL migration, transactional refresh, checked backups, evidence-bound label reviews, and a coverage/research report. Specialties and deliverables now drive grounded selection with explicit missing requirements and unchecked free-form constraints. Missing school/program denominators, source coverage, prerequisites, and representative label review remain open work. No new catalogs or supplied materials were collected by this hardening pass.

`scripts/education_graph.py` implements typed curriculum/material evidence nodes, candidate bibliography links, local FTS discovery, and explainable candidate plans. `scripts/source_education.py` registers TXT/Markdown/PDF regions and exports/imports map/refine jobs for existing agents; it validates anchors, enforces explicit review, and packages reviewed references. `scripts/gemini_education.py` adds opt-in, resumable Gemini Embedding 2 indexing and compatible-space retrieval with local request budgets.

The reading-job workflow and reference packaging now exist, but no real book corpus has been digested. Unattended extraction workers, automatic skill generation, installed hooks, and agent integration remain unimplemented. See [implementation and operational limits](education-graph.md).
