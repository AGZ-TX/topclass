# Expert education and direct source memory

Recorded 1 October 2026 from the user's clarification. This preserves the requirements and the gaps found before implementation.

The beginning flow and provider/source foundations are now implemented. See [education matching](../expert-education.md), [provider controls](../provider-runtime.md), [source memory](../source-memory.md), and the [fresh validation report](../reports/2026-10-01-course-product-validation.md). The earlier gaps below describe the starting state. The user prioritizes reliable course matching before further book-processing improvements. Small live provider tests were subsequently authorized; Jev succeeded, while both supplied Google keys returned `API_KEY_INVALID`.

## Approved mission

Topclass helps agents guide users with the best practices, methods, and workflows taught in university courses. Agents draw directly from the original learning materials to help users make better decisions, build skills, and improve their work.

## Confirmed product requirements

- The user describes the kind of domain expert an agent needs to be and the work it must do.
- The selecting agent matches that description to documented courses and electives at the existing twelve universities.
- The education report separates must-have courses and their books from useful supplemental courses and electives. Each selection explains its task relevance and supporting course evidence.
- A Topclass must-have selection is separate from a university's required-reading or program requirement. Preserve original reading roles, editions, source dates, relationships, and unresolved evidence.
- The user obtains and supplies the materials.
- Topclass owns an automated processing workflow, with review at key steps. Exporting jobs for the user to run manually is insufficient for the intended experience.
- Processing must support embeddings, content classification, useful RAG, semantic knowledge graphs, and PageIndex access to supplied books.
- Agents must retrieve and use knowledge taught in the original books when their current work needs it. Useful content includes thinking processes, methods, teachings, advice, best practices, examples, and other kinds discovered in the sources.
- Book summaries are not the desired output or memory. Do not introduce a book-summary workflow or use AI summaries as the authoritative retrieval corpus.
- The retrieval system must preserve direct access to original source content, including relevant text, pages, figures, tables, equations, and surrounding context.
- Reading and representation methods must adapt to actual content. Design, hardware engineering, and medicine/health cannot be forced through one fixed extraction checklist. Mixed-content books may need several methods.
- The central mission is to help users discover and apply course-material teachings in real work. Agents should use source evidence to suggest useful workflows and skills, explain relevant methods, and check proposed work against applicable advice, conditions, and exceptions.
- Use Google's multimodal `gemini-embedding-2` for embeddings with user-supplied Google keys. Support free and paid tiers through appropriate pacing, accounting, budgets, and resumable jobs.
- Support TypeSafe Jev optionally for processing and retrieval decisions, using user-supplied TypeSafe keys. Read official Google and TypeSafe documentation; see [provider research](../provider-research.md).
- Use a user-selected Gemini reading model for open-ended reading, visual inspection, and discovery of new concepts and relationships. It uses the user's Google key. Model choice remains configurable; the selected model must support each assigned job.

## Proposed design direction

Preserve an exact source layer with file hashes, editions, physical page numbers, printed page labels where available, original page images, and text coordinates or offsets. Keep supplied books and derived content private.

Build search and navigation views over that source layer. Embeddings locate relevant regions. Extensible labels identify topics and content types. Graph links connect source-backed concepts, methods, examples, prerequisites, conditions, and disagreements. PageIndex helps navigate the original document. These views must retain anchors to actual source material and must not become substitute summaries.

Retrieve original evidence for the agent's current task. Expand the retrieved region when a method spans pages or depends on adjacent definitions, figures, warnings, or exceptions. Return source identity, edition, page locations, and visible extraction or reading gaps. Keep original text and page images available so the agent can verify an index result.

Treat generated labels and interpreted graph edges as derived metadata. Preserve the difference between a source statement, a relationship inferred by Topclass, and an agent's task-specific application. Similarity alone does not establish a factual graph relationship or prove understanding.

Use extensible processing methods with a shared evidence and versioning contract. Detect the needs of actual regions, preserve useful content outside existing categories, and revisit blocked or uncertain material. Source changes must invalidate dependent retrieval views rather than leave stale evidence active.

## Gaps recorded before implementation

- `scripts/education_selection.py` currently returns ranked candidates with a common selection role. It does not implement the requested must-have and supplemental tiers.
- `scripts/source_education.py` supports registration, reading-job exports and imports, refinement, explicit review, and packaging. It does not run the automated processing workflow.
- `scripts/gemini_education.py` supplies optional embedding and retrieval operations; these do not constitute an automated reading service or end-to-end source-memory experience.
- `scripts/pageindex_education.py` supplies optional tree import, indexing, and source-page access. Its treatment of generated summaries needs assessment against the direct-source requirement.
- No real supplied book corpus has been processed or validated for this experience. Existing fixtures do not demonstrate useful recall during real agent work.

## Open decisions

- At review points, should automated checks and a separate agent review publish acceptable source indexes while escalating uncertain cases, or should the user approve every book's completed package? A question is pending.
- The embedding model is `gemini-embedding-2`; the reading model is user-selected Gemini; Jev is optional. Operating budgets, deployment shape, and the agent retrieval interface remain to be specified. Designing these adapters does not itself authorize paid model calls or uploads in this session.

## Validation direction

Test source retrieval rather than summary quality. Use questions and work tasks that require the books' actual teachings, including details that a short summary would omit. Check that retrieval returns the correct edition and original supporting regions, retains meaningful visuals and conditions, exposes missing evidence, and keeps conflicting source statements visible. Evaluate varied content types before making claims about broad domain support.
