# Bulk public reading collection

Topclass maps courses to documented book metadata. It does not store a book library. Users supply their own books. This collection uses public sources only: no institutional sign-in, full book downloads, or model calls.

## Source scope

| Source | Collection method | Important limit |
|---|---|---|
| MIT OpenCourseWare | Inspect selected catalog-code candidates, then all dated academic course versions in the public sitemap. Use the official EECS numbering table for supported old-code matches. | Historical source identities remain separate when a current catalog join is unsupported. Printed course dates and URL-year differences remain explicit. PDFs, papers, resource-series pages, and unparsed entries are not claimed as covered books. |
| Carnegie Mellon Libraries | Search public reserves for every registered two-digit course prefix and follow available result pages. | Reserves cover a library subset. They do not establish required readings or an instructor-selected edition. |
| Dartmouth | Parse all 1,321 preserved public Required Materials fields, including supported citations without ISBNs. | Empty and unparsed fields remain gaps. The saved acquisition date is not a new live check. |
| Harvard HOLLIS | Search public course reserves by the registered Harvard subject prefixes and save query outcomes. | Public result limits, participating courses, title conflicts, and unavailable searches remain explicit. |
| Stanford | Inspect bounded public course HTML routes. After the access stop, transcribe literal indexed excerpts from official course and syllabus sources. | Live collection stopped at HTTP 403 after 55 pages. Indexed-only records do not establish live access or current adoption. Dated changed course identities use a separate archive inventory. |
| Columbia | Review public course-description blocks and the official mechanical-engineering syllabus compilation. | Citations must belong to the identified course block or declared syllabus bibliography pages. Individual source dates are separate from the compilation year. Unqualified literary works do not count as books. |

The collection manifests record query or page outcomes and counts. The validated supplement at `data/expansion/reading-enrichment-2026-10-01/` is the input to the consolidated map. A source record without a supported catalog match does not increase course coverage.

The MIT pass inspected all 853 selected candidates and 1,643 HTML pages. It linked 3,702 book mentions to 409 catalog keys across 25 course-code prefixes. Another 424 source records remain unlinked. CMU completed all 46 registered prefix searches and linked 73 reserve associations to 40 catalog keys. Dartmouth reviewed all 1,321 saved fields and retained 90 book mentions plus one course-note reference across 62 source courses. These source totals overlap earlier evidence; they are not net additions or unique books.

Harvard searched all 292 registered subject prefixes and saved 377 public response pages containing 4,795 distinct bibliography records. Of the queries, 291 completed and one reached the anonymous pagination bound. The `IN` query returned 500 of 1,106 reported results; overlapping queries prevent treating the difference as a count of missing books. An offline replay made no network requests. Strict course matching retained 4,623 reserve-book associations at 540 catalog keys. Fifty associations remain unlinked, and 224 unparsed bindings retain their raw metadata separately. Non-book records and unsupported course identities do not increase book coverage.

Each source retains its course code, title, date, exact book citation, and reading role. Missing authors, editions, and ISBNs stay unresolved. Additional chapter citations and reading extent stay attached to a book; a chapter reference does not mean the whole book is assigned.

The targeted Stanford pass retains 33 indexed official sources and 95 book mentions at 30 course keys. Its 16 dated archive identities are not current catalog additions. The targeted Columbia pass retains 72 reading sources: 210 book citations at 66 book-covered keys and 23 separately typed literary-work candidates. Twenty-one unmatched official syllabus identities use a separate archive inventory. These collection counts overlap earlier evidence; use the [main map](reports/universe-2026-10-01.html) for grouped course-to-book totals.

The broader Stanford pass adds 87 Law course-source observations with 122 book citations, eight humanities sources with 46 citations, and 33 STEM sources with 81 citations. They use literal indexed official evidence, not native live verification. Law keeps its school context and exact numeric codes; cross-listed aliases do not add courses. Unmatched sources use separate inventories, including explicit `undated` identities with no established offering date. The earlier Stanford sources remain unchanged. An overlapping humanities source was excluded before integration.

The new `stanford_continuing_readings.py` collector discovers actual linked public Continuing Studies course metadata from the official course list and sitemap. It captures 163 nondegree identities, 60 with 142 named-book mentions. It rejects notify, registration, book-file, and private routes. It retains unparsed instructions as gaps, validates source/header identity and cache hashes, stops on access denial, and does not overwrite existing outputs. Continuing Studies is not degree-course coverage. The [discovery review](notes/2026-10-01-stanford-bulk-discovery.md) records public source limits and the native citation audit.

The CMU vendor host is accepted only for CMU public library discovery records with saved authorization from the official library page. This is not a general vendor-domain allowlist. Harvard records use the university's own HOLLIS host.

The additional MIT archive pass retains 2,077 linked reading sources, 16,253 book mentions at 1,502 source course keys, and 1,781 separately registered historical course identities. It covers 38 course-code prefixes and source years 1997–2026. Printed course dates take priority over URL dates; mismatches remain explicit. The final offline replay made no network requests. Two uncached reading-list URLs remain gaps. Old quarantined records remain unchanged even when new evidence supports a historical identity.

## Read the results

Run from the repository root:

```sh
python3 scripts/reading_enrichment.py verify
python3 scripts/reading_coverage.py --by-code-prefix --format json
python3 scripts/book_matches.py --all-saved --format csv
```

Coverage groups use saved course-code prefixes, not verified departments. Unknown formats remain in an `unknown` group. Counts of book mentions, course keys with books, and inspected sources are separate. Repeated source versions are not unique books or complete current reading lists.

Library ISBNs are bibliography candidates. The book export leaves their `assigned_isbn` and `assigned_edition` blank, and uses `candidate_isbn`, `library_edition`, and `isbn_origin` to identify their origin. This avoids presenting a library holding as the edition an instructor selected. All source identifiers remain in the saved bibliography when several editions cannot be separated safely.

## Repeat collection safely

Install the check dependencies first. Use a separate output folder and a private cache. Never point a collector at the canonical supplement folder: its manifest belongs to the offline compiler.

MIT can reuse the committed, hash-recorded candidate snapshot:

```sh
python3 scripts/mit_ocw_readings.py \
  --candidates data/expansion/mit-ocw-readings-2026-10-01/candidates.json \
  --cache derived_private/mit-reading-cache \
  --out derived_private/mit-reading-collection
```

To repeat the dated MIT archive pass, use fresh output folders and a separate cache:

```sh
python3 scripts/mit_ocw_readings.py --all-archives \
  --sitemap data/expansion/mit-public-readings-2026-10-01/public-sitemap.xml \
  --catalog data/expansion/mit-catalog-2026-27/mit.json.xz \
  --eecs-mappings data/expansion/mit-ocw-readings-2026-10-01/eecs-renumbering.json \
  --previous-evidence data/expansion/mit-ocw-readings-2026-10-01/evidence-f.json \
  --cache derived_private/mit-reading-cache \
  --out derived_private/mit-archive-readings \
  --archive-out derived_private/mit-archive-courses
```

Use `--offline --reparse` only when every required public response is cached. Offline replay cannot fetch missing pages. Checkpoints bind parser and input hashes. The source manifest records legacy unhashed checkpoints separately; old checkpoints are not silently rewritten.

Stanford's accepted indexed observations can be replayed without network access:

```sh
python3 scripts/stanford_public_readings.py \
  --indexed-observations data/expansion/stanford-public-readings-2026-10-01/indexed-observations.json \
  --output derived_private/stanford-indexed-readings \
  --archive-output derived_private/stanford-archive-courses \
  --cache derived_private/stanford-reading-cache --offline
```

Columbia can replay reviewed selections against its private public-metadata cache:

```sh
python3 scripts/columbia_public_readings.py \
  --selections data/expansion/columbia-public-readings-2026-10-01/reviewed-selections.json \
  --output derived_private/columbia-reading-collection \
  --cache derived_private/columbia-reading-cache --offline
```

The Columbia syllabus collector needs `pdftotext`. It reads bounded official syllabus metadata, not textbook PDFs. Keep source-response caches private. Recheck literal source identity and bibliography sections before accepting a new snapshot. New archive inventories need registered classification pairs before their evidence can compile.

The CMU collector requires a new or empty output folder:

```sh
python3 scripts/university_reading_sources_a.py \
  --cache derived_private/cmu-reading-cache \
  --out derived_private/cmu-reading-collection
```

The Dartmouth parser is offline:

```sh
python3 scripts/university_reading_sources_b.py \
  --output derived_private/dartmouth-reading-collection
```

Harvard public collection uses the same parser:

```sh
python3 scripts/university_reading_sources_b.py \
  --harvard --cache derived_private/harvard-reading-cache \
  --output derived_private/harvard-reading-collection
```

Use `--offline` to replay Harvard checkpoints without network requests. Existing result files require explicit `--replace`; output paths cannot use symlinks. Public collectors preserve access and rate-limit stops. Do not delete a stop marker to retry a denied source.

Review the generated evidence and source outcomes before copying any supported evidence into a new `evidence-*.json` file in the supplement. Rebuild the supplement, then build the consolidated ledger into a fresh folder. Verify preservation and counts before replacing derived files.

## Remaining gaps

The saved access audit describes public routes checked at Berkeley, Stanford, Columbia, Penn, and Yale. A blocked bookstore or reserve source is not proof that the university has no public course pages elsewhere. Those schools still need broader public source discovery and verified course identities. A larger MIT or Harvard collection does not fix their coverage.
