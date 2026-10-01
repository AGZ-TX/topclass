# Course book titles and ISBNs

The user wants an explicit match from a university course to its book title and ISBN. Interpret “isn” as ISBN. Preserve the course citation and its source. Do not select a new edition only because it has an accessible ISBN.

## Acceptance checks

- [x] Export a simple course-to-book view with titles, authors, editions, ISBNs, roles, and source URLs.
- [x] Normalize checksum-valid ISBN-10 and ISBN-13 values without claiming independent bibliographic verification.
- [x] Research missing ISBNs for explicitly stated editions in the latest reading supplement. Save primary publisher evidence separately from course citations.
- [x] Keep edition-confirmed matches, unconfirmed edition candidates, missing ISBNs, and conflicting evidence distinct.
- [x] Preserve original catalogs, citations, reading roles, historical source dates, and unlinked research leads.
- [x] Run targeted and full tests, live exports, preservation checks, independent review, and the no-comments audit.
- [x] Keep the work on the feature branch and prepare one atomic change for the existing pull request. Do not merge.

## Work units

The coding work unit owns `scripts/book_matches.py` and its tests. Two research work units own separate `isbn-evidence-a.json` and `isbn-evidence-b.json` files in the existing reading-enrichment folder. Root owns documentation, live verification, aggregate measurements, and publication.

The default report covers the bounded 103-mention reading supplement. An optional complete saved-ledger report covers existing named-book records. It is not a claim that every catalog-listed course has a complete reading list.

Publisher metadata resolves a bibliography; it does not rewrite what a course source said. Keep the assigned ISBN separate from a publisher match or an unconfirmed edition candidate. A checksum alone is not edition verification. A later reissue or regional printing stays a candidate when its relation to the cited printing is unconfirmed.

## Current state

Primary-source research saved 15 resolutions: 12 edition matches and three unconfirmed reissue or regional-format candidates. Two explicitly stated editions remain research gaps because an accessible publisher record did not establish an ISBN. The sample's original 26 course-listed ISBNs are unchanged. Publisher formats do not become course-required bindings or printings.

The first independent review found two validator gaps. A shared surname let a different co-author pass, and the citation ISBN helper discarded invalid raw tokens, making them appear missing. Root reproduced both paths. The fix requires matching author sets or an explicit identity rationale, and preserves raw citation ISBN tokens before checking them. Missing course authors do not silently establish a confirmed identity. Inverted author names in two research records receive explicit rationale instead of a guessed parser match. These are changes to the new publisher evidence only, not to original citations.

The preceding reading-enrichment commit passed all CI jobs. No new course inventories, term schedules, book full texts, model calls, or knowledge records are part of this change.

Independent re-review passed both fixes and all 58 targeted tests. Root drove the real JSON export and university/course filters, then the complete saved-ledger CSV export. The complete export has 8,015 rows and 2,188 course keys: 6,801 course-listed ISBNs, 12 publisher edition matches, three candidates, 1,175 missing ISBNs, and 24 invalid or conflicting source ISBN values. No row lacks its course code or title. These are source records and dataset keys, not verified unique books or distinct course identities.

The live CSV and JSON artifacts are in `/tmp/topclass-isbn-matches-dWrOufcC/`. They are diagnostic exports, not new canonical data. The original reading supplement reproduces byte-for-byte and the original baseline preservation checks pass. Original inventories, source citations, compressed material snapshots, and their manifests are unchanged.

All 431 tests pass locally. Compilation and whitespace checks pass. Complete expansion verification passes 24 dataset pairs, 25 inventory files, 100,714 source rows, and the 95,023-row materials map. Existing PDF-library deprecation warnings do not fail the tests and are outside this change. Independent code/data review passes. Comment Sicko's final audit found zero deletions, restored comments, refactor flags, encoding offers, or open constraints; only functional shebang/help text was skipped. The final audit also covers both accepted review fixes.

Publication uses one Conventional Commit, `feat(books): Match course book titles to ISBN evidence`, on `feat/reliable-education-map` and the existing [pull request 5](https://github.com/AGZ-TX/topclass/pull/5). Current repository instructions prohibit merging. Remote CI reruns the complete graph workflow after publication; local exports and preservation checks do not substitute for a pending remote result.

The next data work is broader source-backed edition research and review of the 24 invalid or conflicting source ISBN records. Missing editions and inaccessible publishers remain gaps. These do not block the explicit map or justify guessing an assigned ISBN.
