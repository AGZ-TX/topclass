# Covered course map and review

Snapshot: 1 October 2026. Public sources only.

[Open the searchable map](universe-2026-10-01.html). [Download the covered hierarchy](universe-2026-10-01.json.xz). The hierarchy uses university → courses → books and retains exact book evidence. It contains metadata, not book files.

## New map

| University | Mapped courses | Covered courses | Course-to-book links |
|---|---:|---:|---:|
| Berkeley | 10,793 | 21 | 47 |
| Brown | 2,761 | 373 | 1,148 |
| Carnegie Mellon | 5,698 | 66 | 116 |
| Columbia | 3,571 | 24 | 33 |
| Cornell | 13,318 | 1,237 | 4,312 |
| Dartmouth | 5,235 | 92 | 192 |
| Harvard | 8,733 | 552 | 4,516 |
| MIT | 6,010 | 446 | 3,704 |
| Penn | 13,213 | 15 | 46 |
| Princeton | 3,343 | 432 | 1,265 |
| Stanford | 15,910 | 14 | 51 |
| Yale | 5,998 | 17 | 40 |
| **Total** | **94,583** | **3,289** | **15,470** |

Mapped courses are conservative groups of saved source records, not verified distinct current courses. School and title conflicts stay separate. A covered course has at least one documented book candidate; it does not have a proven complete reading list. Book links can repeat the same book across courses and keep different editions separate. They are not unique book totals or confirmed current requirements.

## Review and improvements

The first hierarchy had 15,516 book links. Reviewing real exports exposed edition placeholders, structured citations presented as titles, an overly large provenance payload, false edition-variant flags, and two HTML display issues.

The final map:

- Groups 1,328 extra citations under their book links instead of counting them as extra books. All 16,798 original book evidence rows remain intact.
- Displays 2,334 source-title transformations separately from author and ISBN text. A transformation requires a literal matching author and valid course-stated ISBN. The raw title and citation remain in evidence.
- Treats explicit `NA` and equivalent placeholders as missing metadata. Equivalent stated edition labels can group. Unknown editions and conflicting authors or ISBNs remain separate.
- Retains explicit school context, including nested source college labels, so reused codes do not silently merge unrelated courses.
- Keeps all 95,023 source identities, statuses, and catalog provenance in compact references. Detailed audit trees remain in the unchanged original ledger.
- Shows invalid stated ISBNs as unresolved with their raw values. Library candidates never become assigned ISBNs or editions.
- Provides local search by university alias, course, title, author, or ISBN. Source text and URLs cannot become active page code.

The compressed covered hierarchy has 3,289 courses and retains the full book-evidence rows. It omits uncovered courses; use the full saved projection to measure gaps. It is about 2.3 MB. The HTML map is about 6.8 MB. Neither file downloads books or calls a model.

## Remaining gaps and inconsistencies

| Finding | Count | Meaning |
|---|---:|---|
| Mapped courses without named books | 91,294 | No documented book link in the saved map; not evidence that no books are used. |
| Links without a valid course-stated ISBN | 6,157 | Includes publisher-resolved and library-candidate metadata; do not replace an unknown assigned edition. |
| Candidate-only ISBN links | 1,782 | A candidate ISBN exists, but no valid assigned ISBN is established. |
| Links with invalid or conflicting source ISBNs | 39 | Preserve the raw value and review the source. |
| Links with an unstated reading role in at least one source | 8,871 | Required, optional, and historical source roles cannot be flattened into one claim. |
| ISBN metadata variant groups | 702 | Includes author abbreviations, subtitles, and source editions; these are review candidates, not 702 proven errors. |
| Reused course-code variant groups | 363 | Different school or title contexts remain separate pending evidence. |
| Citation groups spanning several book candidates | 127 | Review missing metadata or edition differences before any further merge. |

No link establishes current adoption. No book knowledge has been processed. The review compares source evidence; it does not independently verify every bibliography or reread each live page.

The most severe reading gaps remain Berkeley, Columbia, Penn, Stanford, and Yale. CMU and Dartmouth are also thin. Better grouping improves the map's accuracy and usability; it does not add new reading lists. The next collection work should establish public school and department sources and supported course identities, not infer books from course topics.

## Verification

Real full-map and covered HTML exports were run. Independent checks matched every original source reference and all 16,798 book evidence rows, checked stable group identities, verified library-only assignment boundaries, and reconciled every rendered course and book with the hierarchy. The compressed JSON round-trip matches the covered view exactly.

Independent projection, audit, and HTML reviews passed. Comment Sicko found no explanatory comments, docstrings, or suppressions. Automated tests cover HTML escaping, URL restrictions, and executable search behavior. No browser was available, so visual browser verification remains unperformed.

All 603 tests pass. Exact baseline preservation and Python compilation pass. The actual Brown HISP 0100 CSV contains one book link with four source citations, including the preserved placeholder edition variants. No source snapshot changed.
