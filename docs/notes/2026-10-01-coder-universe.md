# University → courses → books

## Acceptance checks

- [x] Make the main exported view university → courses → books, using all saved evidence.
- [x] Group repeated citations without losing source records, book evidence, reading roles, ISBN origins, or editions.
- [x] Keep uncertain course and book identities separate. Keep uncovered courses visible in the full map.
- [x] Export the covered course map and review it for gaps and conflicting identities.
- [x] Apply supported grouping improvements; do not guess book assignments or erase conflicts.
- [x] Run real exports, preservation checks, the full test suite, independent review, and Comment Sicko.
- [x] Keep this change on the existing feature branch and PR. Do not merge.

## Scope and ownership

The user requested the simple hierarchy, then asked for a covered-course map, a gap and inconsistency review, an improved map, and the final export. The projection agent owns `scripts/universe.py` and its tests. The audit agent owns `scripts/universe_review.py` and its tests. Root owns integration, real exports, documentation, verification, and publication. No CLAUDE.md exists; repository AGENTS.md provides local instructions.

This change is a read-only projection over the saved snapshots. No book files, new catalog claims, private metadata, paid model services, or term schedules are required. Old source diagnostic APIs remain available.

## Work and review

The initial map grouped 95,023 source identities into 94,583 conservative course groups, including 3,289 covered groups and 15,516 book links. The audit found edition placeholders, citation text presented as titles, oversized duplicated provenance, bibliographic variants, and reused school/course codes. Full source-school context is resolved before compact projection. Original source records remain in the ledger.

Failing-first tests drove placeholder and ordinal edition normalization, supported structured-title cleanup, isolated package imports, compact provenance, CSV formula escaping, and audit corrections. An ISBN/author/title match does not need identical citation wording merely because its edition is unknown; a known author/title/edition can support a candidate group without an ISBN. Unknown or conflicting metadata stays separate. Review caught a regression that split two Harvard missing-ISBN groups; a focused test fixed the metadata fallback before final export.

The first full JSON was 989 MB because it copied detailed ledger audit trees. Compact identity, status, URL, and catalog references reduced the full export to roughly 358 MB. The covered JSON compresses to 2,270,680 bytes; the searchable HTML is 6,813,140 bytes. The initial generated HTML was moved to the temporary work folder without overwrite before the corrected page was generated. No existing user file or source snapshot was removed.

Independent review required invalid stated ISBNs to show as unresolved, not absent, and known aliases such as CMU to work in search. Failing-first tests now cover both. The HTML escapes source text and attributes, permits only credential-free HTTP(S) source links, and uses static local search code. The browser skill found no available browser after its supported recovery check. Search executes in a lightweight Node fixture; page structure is checked against the actual export. No visual browser verification is claimed.

## Verified result

The final map has 3,289 covered course groups and 15,470 course-to-book links across 12 universities. It groups 1,328 extra source citations while retaining all 16,798 book evidence rows exactly. It records 2,334 supported title transformations without changing source citations. All 95,023 original source references match the compact projection, and all displayed course/book IDs match their deterministic grouping identity.

The full review records 91,294 mapped groups without books, 6,157 links without a valid assigned ISBN, 1,782 candidate-only ISBN links, 39 links with invalid source ISBNs, 8,871 links with at least one unstated role, 702 ISBN metadata variant groups, 363 course-code variant groups, and 127 citation/book variant groups. Variants are review candidates, not proven source errors. No current adoption or processed-book claim is added. Reading-source coverage has not increased in this presentation pass.

All 603 tests pass in 70.090 seconds. Baseline verification, compilation, exact evidence/source-reference preservation, library-only assignment boundaries, HTML/course/book reconciliation, and compressed JSON round-trip pass. An actual Brown HISP 0100 CSV has one book link containing four source citations. Independent projection, audit, and final HTML reviews pass. Fresh Comment Sicko found zero comments, docstrings, suppressions, deletions, restores, flags, encoding offers, or open constraints; two executable shebangs were retained. No architecture or encoding work was needed.

Reports are under `docs/reports`. Detailed intermediate exports, review JSON, the initial HTML, verification output, and test log remain at `/tmp/topclass-universe-y1xyijGI`. Full expansion-source verification remains in CI; this turn changes no source snapshots or SQL schema.

Publication target: `feat/reliable-education-map`, PR #5. The change is ready for one atomic commit and normal push. Repository instructions prohibit merging. After publication, check the new CI run; wider public-source collection remains separate work.
