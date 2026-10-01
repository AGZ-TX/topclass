# Covered course map and review

Snapshot: 1 October 2026. Public sources only.

[Open the searchable map](universe-2026-10-01.html). [Download the covered hierarchy](universe-2026-10-01.json.xz). The hierarchy uses university → courses → books and retains exact book evidence. It contains metadata, not book files.

## New map

| University | Mapped courses | Covered courses | Course-to-book links |
|---|---:|---:|---:|
| Berkeley | 10,793 | 21 | 47 |
| Brown | 2,761 | 373 | 1,148 |
| Carnegie Mellon | 5,698 | 66 | 116 |
| Columbia | 3,592 | 84 | 243 |
| Cornell | 13,318 | 1,237 | 4,312 |
| Dartmouth | 5,235 | 92 | 192 |
| Harvard | 8,733 | 552 | 4,516 |
| MIT | 7,715 | 1,857 | 19,189 |
| Penn | 13,213 | 15 | 46 |
| Princeton | 3,343 | 432 | 1,265 |
| Stanford | 15,926 | 42 | 142 |
| Yale | 5,998 | 17 | 40 |
| **Total** | **96,325** | **4,788** | **31,256** |

Mapped courses are conservative groups of saved source records, not verified distinct current courses. School and title conflicts stay separate. A covered course has at least one documented book candidate; it does not have a proven complete reading list. Book links can repeat the same book across courses and keep different editions separate. They are not unique book totals or confirmed current requirements.

## Targeted expansion

| University | Covered course groups, before → now | Course-to-book links, before → now |
|---|---:|---:|
| Stanford | 14 → 42 | 51 → 142 |
| MIT | 446 → 1,857 | 3,704 → 19,189 |
| Columbia | 24 → 84 | 33 → 243 |

The expansion adds 95 Stanford book mentions, 16,253 MIT book mentions, and 210 Columbia book mentions. Repeated citations and editions explain why these additions are not equal to net new displayed book links. All other universities retain their previous covered-course and book-link counts.

MIT registers 1,781 dated historical OCW identities separately from unsupported current-catalog matches. Printed course dates take priority over conflicting URL dates. Stanford registers 16 dated identities from literal official indexed excerpts; its live sweep stopped at HTTP 403, and indexed-only evidence remains visibly unverified-live. Columbia registers 21 literal syllabus identities and keeps individual dates or undated status separate from the compilation year. Twenty-three non-book literary works remain saved but do not count as books. No current adoption is established.

Source review corrected five Columbia citations that came from headers or topic prose rather than bibliography entries. MIT review tightened author and excerpt parsing, input and cache integrity, and course-date handling. Collector tests protect course boundaries, source identity, access stops, and existing files. No assignments were invented from course topics.

## Earlier map review and improvements

The first hierarchy had 15,516 book links. Reviewing real exports exposed edition placeholders, structured citations presented as titles, an overly large provenance payload, false edition-variant flags, and two HTML display issues.

Before the targeted expansion, the map:

- Groups 1,328 extra citations under their book links instead of counting them as extra books. All 16,798 original book evidence rows remain intact.
- Displays 2,334 source-title transformations separately from author and ISBN text. A transformation requires a literal matching author and valid course-stated ISBN. The raw title and citation remain in evidence.
- Treats explicit `NA` and equivalent placeholders as missing metadata. Equivalent stated edition labels can group. Unknown editions and conflicting authors or ISBNs remain separate.
- Retains explicit school context, including nested source college labels, so reused codes do not silently merge unrelated courses.
- Keeps all 95,023 source identities, statuses, and catalog provenance in compact references. Detailed audit trees remain in the unchanged original ledger.
- Shows invalid stated ISBNs as unresolved with their raw values. Library candidates never become assigned ISBNs or editions.
- Provides local search by university alias, course, title, author, or ISBN. Source text and URLs cannot become active page code.

The updated compressed hierarchy contains the 4,788 covered course groups and all 33,356 book-evidence rows. It omits uncovered courses; use the full saved projection to measure gaps. Neither export downloads books or calls a model. Archive identities and indexed-only verification limits are visible in the map.

## Remaining gaps and inconsistencies

| Finding | Count | Meaning |
|---|---:|---|
| Mapped courses without named books | 91,537 | No documented book link in the saved map; not evidence that no books are used. |
| Links without a valid course-stated ISBN | 8,914 | Includes publisher-resolved and library-candidate metadata; do not replace an unknown assigned edition. |
| Candidate-only ISBN links | 1,782 | A candidate ISBN exists, but no valid assigned ISBN is established. |
| Links with invalid or conflicting source ISBNs | 105 | Preserve the raw value and review the source. |
| Links with an unstated reading role in at least one source | 21,529 | Required, optional, and historical source roles cannot be flattened into one claim. |
| ISBN metadata variant groups | 2,040 | Includes author abbreviations, subtitles, and source editions; these are review candidates, not proven errors. |
| Reused course-code variant groups | 876 | Different school or title contexts remain separate pending evidence. |
| Citation groups spanning several book candidates | 154 | Review missing metadata or edition differences before any further merge. |

No link establishes current adoption. No book knowledge has been processed. The review compares source evidence; it does not independently verify every bibliography or reread each live page.

Berkeley, Penn, Stanford, and Yale remain especially thin. Columbia improved but still covers only a small public-source subset; CMU and Dartmouth are also thin. Historical MIT coverage is much broader, but current adoption and complete university denominators remain unknown. Additional archived identities can increase both coverage and uncovered-course counts. Two uncached MIT reading lists remain explicit gaps. Further collection should establish public school and department sources and supported course identities, not infer books from course topics.

## Verification

Real full-map and covered HTML exports were run. Independent checks match every source reference and all 33,356 book evidence rows, check stable group identities, verify library-only assignment boundaries, and reconcile rendered courses and books with the hierarchy. The compressed JSON round-trip matches the covered view exactly.

Independent projection, audit, and HTML reviews passed. Comment Sicko found no explanatory comments, docstrings, or suppressions. Automated tests cover HTML escaping, URL restrictions, and executable search behavior. No browser was available, so visual browser verification remains unperformed.

All 679 tests pass. Exact baseline preservation and Python compilation pass. All 95,023 previous course keys and 26,562 previous material dictionaries remain intact. All original curated evidence and registered dataset pairs are preserved. The combined inventory verifies 102,532 source rows across 27 dataset pairs and 28 files. The actual SQLite build is checked separately from unit tests. Original source snapshots remain unchanged.
