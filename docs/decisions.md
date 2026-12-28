# Decisions and scope

Recorded 27 September 2026 from the project conversation. These are product decisions, not findings from the books.

## Preserve the central idea

Topclass should let a user request a kind of professional and receive a proposed education based on documented courses, electives, and materials from strong institutions. University provenance is central to the pitch. It does not constitute a real degree, professional license, school endorsement, or proof of model competence.

## Separate three jobs

1. **Select the education.** Understand the intended tasks, identify relevant courses, and issue a materials report.
2. **Digest supplied knowledge.** Read what the user supplies and discover its actual concepts, processes, examples, warnings, thinking methods, tools, conditions, and relationships.
3. **Package useful access.** Later derive reference views, skills, and candidate triggers from that organized knowledge, then integrate with the chosen agent.

Do not skip the second job by writing supposed textbook-derived instructions from course titles.

## Current decisions

- Preserve the v0.4 sample and its C001-C366 identifiers. The user's 27 September 2026 direction supersedes the earlier sample-only scope: expand the catalog map to every academic subject at the same 12 universities.
- Do not add universities as part of this expansion unless requested.
- Do not require full coverage of every degree before trying the concept.
- Prefer task fit and documented educational provenance. Do not invent a universal ranking of courses or institutions.
- If the preferred course has no usable source, consider documented alternatives. Preserve why it was replaced, what matches, and what remains uncovered.
- A no-textbook course may use instructor notes, papers, standards, articles, cases, or optional lectures.
- The user sources the selected books/materials. Downloading 196 books is not the current objective.
- Topclass is a course-to-reading map, not a shared book library. Store reading metadata and evidence. Users supply their own books for later processing.
- Assignments are not required. Preserve existing assignment metadata for history, but do not make it a dependency of future processing.
- Lectures are useful when available, not mandatory.
- No mandatory GLiNER, Jev, embedding provider, vector database, graph database, or framework.
- Start with a source-first, multi-pass method. Mapping and refinement precede any source-derived skill drafting.
- Keep knowledge types open-ended. Not all information should become a rule or an executable instruction.
- Agent integrations and actual hooks are later work. A hook specification is not an installed hook.
- Benchmark research and benchmark execution are parked. Early review can be practical and qualitative; that must not be presented as measured improvement.
- Basic preservation checks (hashes, row counts, and reference integrity) are still appropriate. They are not agent-performance benchmarks.

## Superseded directions

Earlier discussion gave too much priority to assignments, benchmarking, and automatically turning a syllabus into professional procedures. Those are not the present requirements. The historical dataset is preserved without silently rewriting its earlier proposals.

## Catalog expansion rules

- Keep annual catalog entries, term-specific scheduled offerings, and class sections as separate facts. A catalog listing is not proof that a course runs in a particular term.
- A course is not globally an elective. Record elective/core roles only against a named degree program and its official requirement group; until then use an explicit unmapped status.
- Preserve official course codes, cross-list aliases, department labels, catalog year, effective dates, and source URLs. Deduplicate exact duplicate rows and shared course identities only when the source identifiers and content support it.
- Use a broad academic area plus open-ended, cross-cutting expertise tags. Rule-matched labels are candidates for review, not university classifications or claims of verified course outcomes.
- Deduplicate books for acquisition by verified bibliographic identity and edition. Keep course-to-resource links and assignment roles separate. A shared ISBN is a candidate until title, author, and edition identity is checked.
- Count recurrent knowledge only from reviewed, source-anchored knowledge records made from supplied material. Repeated course titles, catalog labels, or book citations are not evidence that the underlying knowledge was extracted or used.
- Report catalog scope and access gaps by school. Do not claim complete 12-university coverage while sources remain uncollected or inaccessible.

## Separate knowledge-processing work

Course expansion does not replace the source-first knowledge pipeline. No books have been processed. When material is supplied, map the actual source regions, revisit gaps in the original, and then draft useful reference resources with source lineage.

## Course and reading enrichment, 1 October 2026

The immediate priority is a map of catalog-listed courses at the same 12 universities and their documented reading materials. Degree and graduate-program requirements are useful context for required courses, elective groups, and prerequisites. They are not a requirement to build a complete graduation plan.

Do not collect term-by-term schedules, class times, or section planning for this work. Preserve the dates, terms, and course versions already saved, and those needed to identify a reading-list source. A historical syllabus can provide a useful reading candidate, but it does not prove current book adoption.

Enrich course-linked books through official public catalogs, syllabi, reading lists, and course pages. Keep required, optional, recommended, and unstated roles separate. Keep exact source citations, authors and editions when stated, dates, and unresolved matches. Do not assign a book to a course only because their topics look similar. Book downloads and source-knowledge processing remain separate actions.

The user clarified that the map must explicitly connect course codes and titles to book titles and ISBNs. Normalize valid ISBN-10 values to ISBN-13. Keep a course-listed ISBN separate from a publisher-resolved ISBN. A publisher match needs evidence for the same book and the stated edition; an unknown edition, later reissue, or unresolved printing stays a candidate. Do not overwrite the source citation or claim that a historical reading list proves current adoption.

The user selected public sources only. Public library reserves can support a course-to-book candidate when course identity is explicit. Their holdings do not establish required readings or instructor-selected editions. Keep library ISBNs and editions separate from assigned metadata. Stop collection on access denials or rate limits; do not bypass sign-in or source restrictions.

## PageIndex selection, 1 October 2026

The user selected VectifyAI/PageIndex for document navigation. Add it as an optional local PDF-tree tool. Keep SQL as the catalog and evidence store. Bind trees to registered source hashes and physical pages. Keep generated summaries unreviewed and return to the original pages before deriving knowledge.

This selection does not authorize paid calls, cloud uploads, supplied-material trials, or agent hooks. Indexing is an explicit opt-in command. The catalog map, classification review, and coverage work remain the immediate priority.

## Expert education, source memory, and provider selection, 1 October 2026

The user's latest clarification establishes the target experience and mission:

Topclass helps agents guide users with the best practices, methods, and workflows taught in university courses. Agents draw directly from the original learning materials to help users make better decisions, build skills, and improve their work.

The user describes the expert agent and its intended work. The selecting agent should recommend must-have courses and their documented books, plus useful supplemental courses and electives. Keep Topclass selection priority separate from university-stated reading and program roles.

After the user supplies materials, Topclass should run automated processing with review at key steps. Processing methods and knowledge vocabularies must adapt to actual content across domains and within mixed-content books.

Book summaries are not the target output or the agent's source of truth. Preserve direct retrieval of original passages, pages, figures, tables, equations, and relevant context. Embeddings, classification, semantic graph links, and PageIndex are access paths into the sources. The intended agent workflow includes applying retrieved teachings and checking proposed work against applicable advice, conditions, exceptions, and disagreements. Academic provenance alone does not establish task fit or correctness.

Select Google's multimodal `gemini-embedding-2` for embeddings. Users bring their own Google keys. Support free and paid tiers with resumable work, configured provider limits, local budgets, and explicit accounting. TypeSafe Jev is an optional processing and retrieval decision adapter; users bring their own TypeSafe keys. Jev remains optional and the core workflow must remain usable without it. These choices supersede the earlier provider-neutral embedding direction.

Use a user-selected Gemini reading model for open-ended reading, visual inspection, and discovery of new concepts and relationships, with the same user-supplied Google key. Keep model choice configurable and check its capabilities, availability, limits, and pricing separately from Embedding 2. A user-provided key does not establish the tier or remaining quota.

Read official provider documentation when implementing these adapters. Current findings are in [provider research](provider-research.md). Review policy and the agent interface still need design decisions. No new provider calls, uploads, book processing, or installed integrations are claimed by this clarification.

## Implemented education flow and usable-course rule, 1 October 2026

The user explicitly requested implementation of the expert education plan and provider adapters. Only courses with documented named reading books may enter must-have or supplemental choices or receive coverage credit. Relevant courses without books remain unusable enrichment-backlog leads, preserving their research and access states. A no-textbook statement is not a named reading resource.

Prioritize description-to-course reliability before further digesting improvements. Preserve explicit optional interests, exclusions, institutions, existing knowledge and unchecked behavior constraints. Provider-reviewed selection requires an accepted course/capability decision with a locally validated original quotation. Unreviewed, conflicting and uncertain pairs receive no coverage credit. Course priority and university reading roles remain separate.

The user supplied Google and TypeSafe credentials for small live tests and authorized use of part of the $5 Jev credit. Keys stay outside the repository. A live Jev request passed; both Google credentials were rejected with `API_KEY_INVALID`, independently confirmed by model-list requests. This authorizes bounded validation, not book acquisition or an unbounded processing run. See [education matching](expert-education.md) and [provider controls](provider-runtime.md).

## Editable education plan and provider ownership, 1 October 2026

The latest user instruction supersedes the earlier user-owned Jev requirement. The later clarification below corrects the earlier hosted/internal matching interpretation. Course matching and source-anchored review run on the user’s device. Users supply Google credentials at the book-processing stage. Keep operator and user processes, profiles, budgets, and private databases separate. Never embed credentials in the planner or its exported selections.

Subject-level university strength can help compare courses with equal grounded task fit. It cannot establish course quality, book quality, educational coverage, or professional competence. Record ranking provider, subject, edition year, rank interval, source and methodology. Missing evidence remains unknown. Compare only matching provider/year/subject cohorts; never average incompatible ranks. Courses without named reading books remain unusable enrichment leads.

The editable HTML planner preserves original recommendations and authoritative course evidence. Users can keep, remove, add from eligible alternatives, and change selection priority. Selection exports bind the plan and candidate evidence. The final materials list must be regenerated from selected course assignments, preserving reading roles, uncertain editions, exact citations, and source links. Removed courses receive no coverage credit.

## Local course review clarification, 1 October 2026

The user clarified that internal Google embedding and Jev use means tools used by maintainers to build and improve Topclass’s saved data. It does not mean a hosted matching/review service. Users clone the repository and their existing agent reviews matches locally from the saved course evidence. No Topclass matching server or maintainer credentials are required or distributed. The default CLI does not construct a provider runtime or make provider calls.

Provider review adapters remain explicit development tools for maintainers. Their development flags retain older internal/provider aliases for compatibility. Users supply their own Google key for optional private book reading/embedding after course selection and source supply. This correction supersedes the earlier provider ownership wording, without changing source evidence, reading roles, or course eligibility.

## Supported discovery fields and maintainer Jev budget, 1 October 2026

The user authorized a maximum total of $4 for Jev classification of public course and assigned-reading metadata. This supersedes the earlier small-credit wording for this classification task. Credentials remain private. Users supply book files later; this authorization does not permit collecting or uploading books.

Every book-backed course in the released discovery map must have at least one evidence-supported academic field. Independent fields can coexist; an uncertain single primary is not grounds to discard supported fields. Conversely, an empty supported field set cannot fall back to an unsupported primary label. Preserve genuine metadata, identity, edition, access, and task-fit uncertainty. Do not fabricate a catch-all label, silently drop a course, or mislabel a fictional plot to pass the zero-gap release check.
