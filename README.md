# Topclass

An education layer for existing AI agents: select a professional curriculum, identify source materials, then digest the supplied knowledge before deriving ways an agent can use it.

## The intended experience

Describe the work the agent will do. Topclass proposes relevant university courses and electives and produces a materials report. The user obtains the selected books or other sources. Topclass then maps, refines, and organizes the actual supplied content. Later, it can produce source-grounded reference packages, skills, and trigger specifications for an existing agent.

The university background is an important part of the product: a documented educational foundation, not a claim of university endorsement or an actual degree.

## Start here

- [Project decisions](docs/decisions.md): the current scope and what supersedes earlier proposals.
- [Course and material selection](docs/source-selection.md): expert profiles, elective choices, and explicit alternatives when a preferred source is unavailable.
- [Three-pass knowledge processing](docs/knowledge-pipeline.md): map sources, refine the knowledge, then draft useful agent resources.
- [Knowledge record contract](docs/knowledge-records.md): preserve source evidence, conditions, relationships, and uncertainty.
- [Progress and limitations](docs/status.md): saved research versus planned capabilities.
- [University catalog expansion](docs/catalog-expansion.md): source scope, current coverage, and the difference between a catalog entry and a scheduled offering.
- [Resource overlap and recurrence](docs/resource-recurrence.md): repeated books and topics, with edition and assignment evidence preserved.
- [Materials report template](templates/expert-materials-report.md).

## Saved research baseline

The last completed research release is **0.4**, checked 26 September 2026. It contains 366 course/offering records across 12 schools; 196 book/reference assignment records; 36 teaching-material records; 169 source/lookup entries; 118 research actions; 33 instructor-guidance entries; 40 selected reading mappings; and 14 proposed agent profiles.

This is a useful starting sample, not an exhaustive university catalog. The 196 records are course-to-reference relationships, not 196 downloaded books. Named references are linked to 64 course records. The saved coverage ledger still has 275 courses without a recorded book lookup. Do not describe all 366 as fully enriched.

The canonical data retain historical course versions, assignment roles, unresolved bibliography details, and source URLs. Existing proposed agent methods remain proposals; they are not knowledge extracted from unread books.

## 2026-27 catalog expansion

The v0.4 dataset remains unchanged. The expansion has 100,714 source course rows across the same 12 universities, 24 dataset pairs, and 25 course inventory files; stable-key merging produces 94,657 map identities. This includes 100,179 year-labelled catalog, offering, and program-curriculum rows, 487 Fall 2026 Princeton bookstore-only identities with Registrar status unverified, and 48 Weill Cornell Population Health Sciences records whose catalog page does not state an academic year. Catalogs, school catalogs, bookstore selectors, and term snapshots have different scopes, so this is not a count of courses confirmed to run in one term or a complete catalog across all schools. See [the coverage and limitations](docs/catalog-expansion.md) and the inventory under [data/expansion](data/expansion/).

Course records carry a primary academic-area candidate and cross-cutting expertise tags. Term schedules and catalog entries remain separate facts, program-specific elective requirements remain mostly unmapped, and 2,674 source rows need classification review, including the 487 Princeton bookstore-only identities deliberately left unmapped. The per-course material ledger preserves citations and access gaps; a missing listing is not treated as proof that a class has no books. The course-map CLI can filter by university, area, expertise, term, materials status, or resource title/author/ISBN.

## Executable education workflow (this branch)

See [curriculum and source knowledge graphs](docs/education-graph.md) for the implemented SQLite evidence graph, candidate curriculum/materials plans, anchored TXT/Markdown/PDF reading jobs, map/refine/review/reference packaging, and opt-in Gemini Embedding 2 indexing. Run the workflow from a complete checkout; private sources, databases, jobs, and packages stay outside Git.

This is an initial implementation, not evidence that a textbook corpus was processed. Live provider validation requires a Gemini key; a real digestion run requires supplied materials. Skills/hooks, host integrations, and professional-performance claims remain outside this implementation.

## Research boundaries

No book downloading, paid processing, agent integrations, or benchmark runs are part of this work. Assignments are not required. Lectures are optional when useful and available. GLiNER, Jev, a particular embedding service, and a graph database are not requirements.

The original processing documents remain architectural guidance; the executable subset and its limits are documented in `docs/education-graph.md`. No book corpus has been digested, and no knowledge recurrence or agent expertise is claimed.

## Local checks

```sh
python3 scripts/catalog.py verify
python3 scripts/catalog.py recurrence
python3 scripts/verify_expansion.py
python3 scripts/course_map.py --institution Massachusetts --expertise ai-data --format csv --out /tmp/mit-ai.csv
python3 -m unittest discover -s tests -v
```
