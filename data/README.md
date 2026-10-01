# Preserved curriculum data

This directory stores the **complete, byte-exact canonical JSON** from the completed release 0.4 dataset, compressed as XZ and split into numbered binary parts for transfer through the available GitHub connection. It is not a summary or a selection of rows.

The separate `expansion/` folder stores 2026-27 course catalogs, selected term snapshots, historical course-source inventories, classification indexes, and course-keyed materials evidence. The registered inventory contains 102,834 source rows across 33 dataset pairs and 34 course inventory files. Source rows can overlap across versions; they are not a count of unique courses or confirmed current offerings. See [the source-by-source scope and gaps](../docs/catalog-expansion.md). The expanded map can be filtered or exported with `python3 scripts/course_map.py`; the consolidated books/materials and recurrence evidence are written by `python3 scripts/materials_ledger.py`.

The earlier 100,714-row catalog and offering snapshot remains separate in the coverage documentation. Three historical collections add 1,818 source identities:

- `mit-ocw-course-archives-2026-10-01/`: 1,781 historical MIT OpenCourseWare identities. Printed course-header dates take precedence over URL dates. Historical readings do not prove current book adoption.
- `stanford-public-course-archives-2026-10-01/`: 16 historical official Stanford identities supported by indexed excerpts only. The live source returned HTTP 403; live content and current adoption remain unverified.
- `columbia-public-course-archives-2026-10-01/`: 21 literal public syllabus identities. Individual dates are explicitly stated or `undated`. The separate compilation year, 2025–2026, is not an inferred syllabus date or adoption year.

Each collection has a separate classification index. Their collection date does not establish a 2026–27 offering. The original annual source-count table remains unchanged.

The `expansion/reading-enrichment-2026-10-01/` supplement adds public university reading evidence to existing course keys. Its `evidence-*.json` files preserve exact citations, roles, source years, and course-matching rationale. Its manifest records hashes and counts. Run `python3 scripts/reading_enrichment.py verify` to check reproducibility without network access. See the [reading-enrichment guide](../docs/reading-enrichment.md). Historical sources do not establish current book adoption.

These are reading metadata and source links, not a book library. Users supply their own books. `scripts/reading_coverage.py` reports named books, inspected curated reading sources, unresolved source coverage, and earlier lookup statuses separately. It does not establish complete university reading lists.

Separate `isbn-evidence-*.json` files resolve book metadata against primary publisher records without changing the course citations. Run `python3 scripts/book_matches.py --format csv` for the latest course-to-book-to-ISBN sample, or add `--all-saved` for all saved named-book evidence. Missing and unconfirmed ISBNs remain visible.

The bulk collections keep discovery inputs and source outcomes separate from the validated reading supplement. `mit-ocw-readings-2026-10-01/` records the public MIT collection. `bulk-reading-sources-a-2026-10-01/` records Carnegie Mellon library reserves and access checks at other schools. `bulk-reading-sources-b-2026-10-01/` records Dartmouth field extraction and Harvard public reserve searches. See [bulk reading collection](../docs/bulk-readings.md) for scope and reproduction. Only supported course matches enter the consolidated map.

Library-reserve metadata does not prove a required reading or an instructor-selected edition. Its ISBNs and edition labels remain library bibliography candidates. All raw identifiers remain available when an exact edition cannot be selected.

The targeted collections are `stanford-public-readings-2026-10-01/`, `mit-public-readings-2026-10-01/`, and `columbia-public-readings-2026-10-01/`. They retain discovery inputs, exact reviewed citations, and source outcomes. Accepted evidence is copied into the canonical supplement as `evidence-j.json`, `evidence-k.json`, and `evidence-l.json`. Stanford live and indexed outcomes remain separate.

The broader Stanford collections retain humanities, Law, and STEM indexed observations with their compiled evidence and separate course-identity inventories. Accepted evidence is `evidence-m.json`, `evidence-n.json`, and `evidence-p.json`. Historical and undated identities do not establish current offerings. `stanford-continuing-courses-2026-10-01/` and `stanford-continuing-readings-2026-10-01/` hold a separate nondegree scope; its native textbook evidence is `evidence-o.json`. Every inventory has a registered classification index. No book files are included.

## Read or export it

From the repository root, with Python 3.10 or newer:

```sh
python3 scripts/catalog.py verify
python3 scripts/catalog.py status
python3 scripts/catalog.py courses --school Stanford
python3 scripts/catalog.py courses --domain 'Design'
python3 scripts/catalog.py export --out exports/v0.4
```

No third-party packages, API keys, network access, or model calls are required. The exporter refuses to overwrite a nonempty directory. It writes the exact original JSON, metadata JSON, and 11 CSV tables. CSVs include every field present in each collection; nested lists/objects are encoded as JSON cells. Potential spreadsheet formulas are escaped in CSVs only. Use the canonical JSON for lossless import.

`manifest.json` fixes the part order, sizes, SHA-256 digests, original decompressed size, and expected collection counts. The script checks those values and selected record relationships before exposing the data. These checks verify preservation, not the correctness of university sources or agent performance.

## Collections

| Collection | Records | Contents |
|---|---:|---|
| courses | 366 | Course IDs, schools, titles, offering versions, degree roles, source URLs, book links, limitations |
| books | 196 | Course-reference relationships, authors, assigned editions, assignment roles, scope, evidence, acquisition state |
| materials | 36 | Teaching-resource access and missing-material notes |
| sources | 169 | Official source/lookup entries and retrieval limitations |
| module_recipes | 14 | Historical proposed combinations, not built agents |
| coverage | 12 | School-level coverage notes |
| book_works | 180 | Work grouping with deduplication caveats |
| book_coverage | 366 | Saved per-course research status |
| research_log | 118 | Recorded lookup actions, outcomes, and notes |
| instructor_guidance | 33 | Published methods alongside separately identified agent proposals |
| reading_map | 40 | Selected topic-to-assigned-section relationships |

Metadata is preserved in addition to these tables. Legacy evidence-reference strings are opaque provenance tokens from earlier research sessions, not reusable citations in a new chat; the actual source URLs and offering versions are retained.

## Limits of this snapshot

Release 0.4 source checks are dated 26 September 2026. Archiving on 27 September does not re-verify them. Named references cover 64 courses; 275 have no recorded book lookup; 14 are restricted/unresolved; 10 were inspected without establishing a named book; 3 explicitly use no textbook. Optional references do not become required purchases.

Existing assignment-related fields and earlier agent-method proposals are retained for history, but current scope is governed by `docs/decisions.md`. No books have been acquired or processed. No unmerged all-366 research claims were added as verified data.

The original styled Excel files and historical delivery ZIPs are supplied separately in the downloadable progress backup. They are not represented as committed here. This repository contains their latest cumulative canonical dataset and an offline export path.
