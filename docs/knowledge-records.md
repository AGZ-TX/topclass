# Knowledge records and provenance

Proposed, extensible data contract. This is not extracted knowledge from a book.

## Source

A source record identifies the actual supplied artifact: source ID, title, author/speaker when known, kind, edition/version/date, origin URL or acquisition reference, content hash, language, access limits, and processing history. Distinguish cataloged, requested, supplied, parsed, mapped, refined, and packaged states.

## Source anchor

An anchor points to material actually inspected. For pages, record the physical page index and printed label separately, with section/region IDs and optional bounding box. For audio/video, record time ranges and associated frames/slides. For HTML or plain text, retain heading paths, offsets or line ranges, and a source version hash. Do not create fake anchors to satisfy a schema.

## Knowledge record

Suggested fields: ID; title; kind(s); content or structured payload; topic labels; source anchors; source-claim/synthesis/proposed-application distinction; assumptions; applicable conditions; exceptions; warnings; examples/visual references; explicit tool mentions; inferred applicability; related record IDs; contradictions; extraction run; review state; unresolved questions.

Kinds remain open-ended. A process can contain ordered steps, a visual example can point to a figure and its explanation, and an equation can preserve notation and units. Empty fields are not evidence of absence; distinguish not found, not yet inspected, and not applicable when it matters.

Do not store a guessed numeric confidence as a calibrated probability. Prefer an explicit evidence/review status and concrete uncertainty notes unless calibration is actually established.

## Relationships

Possible relationships include explains, depends_on, example_of, qualifies, contradicts, derived_from, applies_under, and uses_tool. The vocabulary may grow. Every interpreted relationship needs provenance and an indication that it is inferred where the source did not state it directly. A knowledge graph can later be a view of these records; a separate graph database is not required to begin.

## Derived resource

A skill or trigger draft references its source knowledge IDs, purpose, applicable tasks, prerequisites, conditions, exceptions, instructions if supported, and source/version lineage. It must not be activated automatically merely because generation succeeded.

## Coverage and correction

Record unprocessed regions, extraction failures, duplicate candidates, deliberately excluded regions, and reasons for exclusions. Preserve original anchors when merging candidates. Corrections propagate through derived records and exports; previous versions remain traceable subject to retention requirements.
