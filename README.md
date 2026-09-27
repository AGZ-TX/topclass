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
- [Materials report template](templates/expert-materials-report.md).

## Saved research baseline

The last completed research release is **0.4**, checked 26 September 2026. It contains 366 course/offering records across 12 schools; 196 book/reference assignment records; 36 teaching-material records; 169 source/lookup entries; 118 research actions; 33 instructor-guidance entries; 40 selected reading mappings; and 14 proposed agent profiles.

This is a useful starting sample, not an exhaustive university catalog. The 196 records are course-to-reference relationships, not 196 downloaded books. Named references are linked to 64 course records. The saved coverage ledger still has 275 courses without a recorded book lookup. Do not describe all 366 as fully enriched.

The canonical data retain historical course versions, assignment roles, unresolved bibliography details, and source URLs. Existing proposed agent methods remain proposals; they are not knowledge extracted from unread books.

## Current boundaries

No book downloading, paid processing, agent integrations, or benchmark runs are part of this preservation work. Assignments are not needed. Lectures are optional when useful and available. GLiNER, Jev, a particular embedding service, and a graph database are not requirements.

The processing documents and prompts are a proposed design. They have not digested a book and do not establish that an agent has professional expertise. The next implementation should start with a small user-supplied source set, not more institution-wide expansion.
