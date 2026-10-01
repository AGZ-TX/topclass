# Covered course map and review

Snapshot: 1 October 2026. Public sources only.

[Open the searchable map](universe-2026-10-01.html). [Download the covered hierarchy](universe-2026-10-01.json.xz). The hierarchy uses university → courses → books and retains exact book evidence. It contains metadata, not book files.

## New map

| University | Saved academic-scope groups | Usable course groups | Course-to-book links |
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
| Stanford, excluding explicit nondegree scope | 16,061 | 194 | 484 |
| Yale | 5,998 | 17 | 40 |
| **Total** | **96,460** | **4,940** | **31,598** |

Mapped courses are conservative groups of saved source records, not verified distinct current courses. School and title conflicts stay separate. A covered course has at least one documented book candidate; it does not have a proven complete reading list. Book links can repeat the same book across courses and keep different editions separate. They are not unique book totals or confirmed current requirements.

The saved map contains only usable course groups. Unmatched catalog entries are research gaps, not coverage. Explicit nondegree courses are excluded by default and remain available with `--include-nondegree`. Unknown degree scope is retained, not claimed as verified degree status. The first count column comes from the separate `--include-unmatched` diagnostic export.

## Latest Stanford pass

Academic-scope coverage increases from 165 to 194 groups and from 391 to 484 course-to-book links. These groups have 189 distinct exact course codes. Five codes have conflicting saved titles and therefore remain separate version groups. Six Law title families also have possible section suffixes; saved evidence does not yet justify collapsing them. Neither 194 groups nor 189 codes is a verified distinct-current-course total.

The accepted batch has six humanities source lists with 20 citations and 23 science source lists with 73 citations. It adds 23 archive identities and matches six existing identities. All 97,120 previous source keys and 43,534 material dictionaries remain intact. Three redundant observations were removed from the new inputs; their earlier evidence remains unchanged. All other universities retain their covered-group and book-link counts.

The default command now implements university → courses → books. Use `--include-unmatched` to research the 91,520 academic-scope groups without named books. Continuing Studies remains a separate opt-in scope with 60 covered groups and 142 links. The main map does not count them toward Stanford academic coverage.

The full test suite passes all 706 tests. The rebuilt inventory verifier passes 102,834 source rows across 33 dataset pairs and 34 inventory files. Seven new science classifications remain flagged for review. Indexed-only labels, unknown reading roles, literal source typos, and missing ISBNs remain explicit. No current adoption or processed-book knowledge is claimed.

The public bulk-source investigation found useful ordinary public syllabi, but no checked source supports thousands of usable Stanford courses. Bookstore access returned 403, and the historical exhibit catalog returned an access challenge; both collections stopped. Fifteen core book records in four native-public bibliography candidates remain discovery leads, not additions to accepted coverage. See [the source review](../notes/2026-10-01-stanford-next-bulk-discovery.md).

## Earlier broader Stanford expansion

| Scope | Covered course groups, before → now | Course-to-book links, before → now |
|---|---:|---:|
| Academic courses, including source archives | 42 → 165 | 142 → 391 |
| Continuing Studies, nondegree | 0 → 60 | 0 → 142 |
| Combined Stanford display | 42 → 225 | 142 → 533 |

Academic coverage uses Law, STEM, humanities, and philosophy course-linked bibliographies. Continuing Studies is a different nondegree scope, not a substitute for degree-course reading lists. Its school context remains in course identity and its HTML heading shows `Nondegree`. The full Stanford projection has 16,038 academic groups and 163 nondegree groups. Its combined 225 covered groups must not be reported as 225 degree courses.

The pass adds 87 Law course-source observations with 122 citations, eight humanities sources with 46 citations, and 33 STEM sources with 81 citations. These are indexed-only, not native live verification. Law retains exact numeric course codes, school context, and source section codes. The 163 public Continuing Studies identities have 60 book-covered keys and 142 citations audited against native cached HTML. Cross-listed aliases do not create extra courses. Review removed a duplicated humanities source and three italicized instructions mistaken for books; instructions remain gaps. Unknown editions, ISBNs, and reading roles are not invented.

The registered inventories add 279 source identities. All 96,841 prior source keys and 43,143 material dictionaries remain intact. All 11 other universities retain their previous covered-course and book-link counts. Native collection stopped on SearchWorks request rejection, Law login/access denial, and library-guide rate limits. These limits explain remaining source gaps; they do not imply no books are used. Indexed Law source typos, including `They Myth` and `Economies`, remain literal review candidates rather than silent bibliography corrections.

## Earlier targeted expansion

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

The updated compressed hierarchy contains 4,940 usable course groups and 33,698 academic-scope book-evidence rows. It omits uncovered and explicitly nondegree courses; use the diagnostic exports to measure gaps or restore nondegree scope. Neither export downloads books or calls a model. Archive identities and indexed-only verification limits are visible in the map.

## Remaining gaps and inconsistencies

| Finding | Count | Meaning |
|---|---:|---|
| Academic-scope groups without named books | 91,520 | No documented book link in the saved map; not evidence that no books are used. |
| Links without a valid course-stated ISBN | 9,251 | Includes publisher-resolved and library-candidate metadata; do not replace an unknown assigned edition. |
| Candidate-only ISBN links | 1,782 | A candidate ISBN exists, but no valid assigned ISBN is established. |
| Links with invalid or conflicting source ISBNs | 105 | Preserve the raw value and review the source. |
| Links with an unstated reading role in at least one source | 21,833 | Required, optional, and historical source roles cannot be flattened into one claim. |
| ISBN metadata variant groups | 2,040 | Includes author abbreviations, subtitles, and source editions; these are review candidates, not proven errors. |
| Reused course-code variant groups | 906 | Different school or title contexts remain separate pending evidence. |
| Citation groups spanning several book candidates | 154 | Review missing metadata or edition differences before any further merge. |

No link establishes current adoption. No book knowledge has been processed. The review compares source evidence; it does not independently verify every bibliography or reread each live page.

Berkeley, Penn, Stanford, and Yale remain especially thin. Columbia improved but still covers only a small public-source subset; CMU and Dartmouth are also thin. Historical MIT coverage is much broader, but current adoption and complete university denominators remain unknown. Additional archived identities can increase both coverage and uncovered-course counts. Two uncached MIT reading lists remain explicit gaps. Further collection should establish public school and department sources and supported course identities, not infer books from course topics.

## Verification

Real academic-scope diagnostic and covered HTML exports were run. Independent checks match every retained source reference and all 33,698 academic-scope book evidence rows, check stable group identities, verify library-only assignment boundaries, and reconcile rendered courses and books with the hierarchy. The compressed JSON round-trip matches the covered view exactly.

Independent projection, audit, and HTML reviews passed. Comment Sicko found no explanatory comments, docstrings, or suppressions. Automated tests cover HTML escaping, URL restrictions, and executable search behavior. No browser was available, so visual browser verification remains unperformed.

All 706 tests pass. Exact preservation retains all 97,120 previous course keys and 43,534 previous material dictionaries. All original curated evidence and registered dataset pairs are preserved. The combined inventory verifies 102,834 source rows across 33 dataset pairs and 34 files. Original source snapshots remain unchanged.

The previous independently checked SQLite snapshot has 97,120 course nodes and 43,534 assignment nodes. Its read-only checks confirmed all 163 Continuing Studies nodes, zero current-adoption or processed-knowledge claims, database integrity `ok`, and no foreign-key errors. That snapshot predates the latest 23 identities and 93 material records; rebuild it for the latest data. This pass changes the map command and source data, not the SQL schema. Private database and source-cache files are not part of the repository.
