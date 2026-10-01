# Stanford, MIT, and Columbia expansion

Expand public course-to-book evidence for Stanford, MIT, and Columbia. Keep the university → courses → books hierarchy. Users supply their own books.

Use official public metadata only. Do not download book files, bypass access controls, or infer assignments from catalog titles. Distinguish historical course archives and indexed-only evidence from current verified adoption. Preserve every existing course identifier, reading relationship, source version, and unresolved finding.

Each school has a separate collector and evidence folder. The coordinator registers supported historical inventories, builds classification indexes, compiles reading evidence, and rebuilds the shared ledger and map. Source artifacts remain immutable.

Before this expansion, the map contains 14 covered Stanford courses with 51 book links, 446 covered MIT courses with 3,704 book links, and 24 covered Columbia courses with 33 book links. These are conservative displayed course groups, not raw mentions or current-adoption counts.

Acceptance requires collector tests, strict source identity checks, preservation checks, full repository verification, and regenerated map reports. Changes remain on the feature branch and go through the existing pull request. Do not merge the default branch.

## Collection state

The first combined collector check passed 52 tests. MIT is inspecting dated academic OCW versions across its public sitemap, using cached responses where available. Resource-series pages without a supported academic subject identity remain outside the course inventory.

Stanford's bounded live HTML sweep stopped at HTTP 403 after 55 pages. The denial remains recorded, and the route will not be retried. Literal official search-indexed metadata is a separate, explicitly indexed-only evidence scope.

Columbia's public departmental catalog descriptions and official mechanical-engineering syllabus compilation provide additional candidates. The compilation year is not automatically the adoption year of each embedded syllabus. Exact course headers and reading sections must be checked before inclusion.

The original ledger, curated evidence folder, dataset index, and map reports have local before-state copies. Before-state verification confirms 95,023 course keys and 26,562 material dictionaries. Integration and updated coverage totals remain pending the final MIT replay.

## Review decisions

Stanford's accepted pass has 33 indexed sources, 95 book mentions, and 16 dated archive rows. Its 26 tests cover identity, classification schema, access stops, path overlap, and late-file preservation. New indexed-only evidence does not count as live inspection and remains visibly labelled through compilation, exports, and HTML.

Columbia's accepted pass has 72 reading sources, 210 book citations at 66 book-covered keys, and 23 non-book literary-work candidates. Twenty-one source-bound syllabus identities are registered separately. Independent review found five citations extracted from course headers or topic prose; the corrected collector selects literal bibliography entries instead. Its 19 tests cover PDF course/page boundaries, HTML course-block boundaries, path protection, and no-clobber writes. Unknown syllabus dates remain undated; the compilation year is separate.

MIT completed the public dated-course sweep without an access denial. Offline replay applies conservative author and excerpt parsing, hash-bound caches and inputs, exclusive publication, and printed-header date checks. Input snapshots are captured before acquisition so later file changes cannot misstate provenance. A source URL year is not substituted for a conflicting printed course year.

Independent shared-code and school reviews pass. Final Comment Sicko review found zero explanatory comments, docstrings, or suppressions to remove. All 679 tests pass; baseline preservation, compilation, reading reproduction, and the full inventory verifier pass.

## Integrated result

The accepted MIT snapshot retains 2,077 sources and 16,253 book mentions at 1,502 source keys, with 1,781 historical inventory identities. Two uncached reading lists remain gaps. Final evidence SHA-256 is `f4b6891fb2d9e4c7cff0c2f3f866aa61b1262332f88b52b8c739be9bee27aa89`.

Preservation checks keep all 95,023 previous source keys, all 26,562 material dictionaries, all registered dataset pairs, and all original curated evidence bytes. The expansion adds 1,818 keys and 16,581 materials. The full inventory verifies 102,532 source rows across 27 dataset pairs and 28 files; 18,658 classification rows remain review candidates.

The main map now has 96,325 conservative course groups, 4,788 covered groups, and 31,256 course-to-book links. Stanford grows from 14 to 42 covered groups and 51 to 142 links; MIT from 446 to 1,857 and 3,704 to 19,189; Columbia from 24 to 84 and 33 to 243. Other universities retain their covered-group and link totals.

Independent export checks reconcile all 96,841 source references and 33,356 book-evidence rows, stable IDs, library-only assignment boundaries, HTML element counts, and compressed JSON round-trip. Actual HTML contains the indexed-only and archive warnings. The map groups 2,100 repeated evidence rows under book candidates and retains 2,334 separately recorded title transformations. Covered HTML is 13,649,642 bytes; compressed JSON is 4,170,200 bytes. No browser visual check was performed.

The first full test run exposed an outdated assertion that every source key must have a book. Data tracing confirmed six Columbia keys with only literary-work candidates. The test now checks the exact keys containing book-typed material instead of falsely promoting literary works to books. The subsequent full run passed 679 tests in 112.566 seconds.

The actual SQLite build contains 96,841 course nodes and 43,143 assignment records. Database integrity and foreign-key checks pass. Changes remain scoped to the existing feature branch and PR #5; no main merge is authorized by repository instructions.
