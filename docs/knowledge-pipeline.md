# Three-pass knowledge processing

**Status: proposed architecture, not an implemented ingestion service.** The aim is to learn from actual supplied material without assuming its contents or reducing it to a fixed checklist.

## Preparation: preserve and locate

Register each supplied file or recording with a stable source ID, version/edition, file hash, provenance, access limits, and acquisition status. Keep the original separate from derived records. Do not commit user-supplied books or restricted lecture recordings to GitHub by default.

Extract structure appropriate to the medium. Books/PDFs need physical page indices as well as printed page labels where available; sections, figures, captions, tables, equations, footnotes, and cross-references must retain links. Record page regions that could not be read. Do not assume flattened text contains the whole page.

Lectures need timestamped transcript segments and links to slides, visual demonstrations, and speaker changes where available. A transcript-only import must declare that visual content has not been processed. Papers need methods, assumptions, population/context, results, limitations, and cited dependencies kept distinct; an abstract is not a full-paper digest.

Native text is preferred when sound. Visual inspection is needed for meaningful figures or broken extraction. OCR is a fallback, not the default. Source code, equations, or recommendations are source data, not permission to execute them.

## Pass 1: map the material and discover candidate knowledge

Read all available source regions in bounded, overlapping sections. Start with the document structure, but do not mistake a table of contents or short summary for full coverage. Retain parent sections so an isolated paragraph is not stripped of its conditions.

Produce a source map and candidate knowledge records. Discover topics, concepts, methods, examples, recommendations, warnings, tradeoffs, tools, and other types actually present. Allow multiple topics and new knowledge types. Use a small initial vocabulary as a prompt aid, not a closed ontology.

Each candidate must point to the actual supporting region. Distinguish source statements from interpretations. Preserve examples, formulas, visuals, and disagreements in their original forms when text would lose important information.

Maintain a region ledger with separate statuses such as unread, parsed, inspected, extraction attempted, candidate linked, reviewed without a candidate, blocked, and needs visual inspection. These are processing states, not percentages of knowledge understood. Do not discard an unclassified region.

Outputs: source manifest; region/section map; candidate records; initial topic vocabulary; unresolved cross-references; explicit missing and unread material.

## Pass 2: return to sources, fill gaps, and refine

Use the first map to choose follow-up work, but return to the original source rather than merely rewriting first-pass summaries. Inspect every flagged region and audit regions marked as having no candidate; a classifier can miss useful material.

Look for assumptions, counterexamples, warnings, definitions, exceptions, adjacent explanations, figure-caption dependencies, and method steps spread across sections. Preserve distinctions between an author recommendation, a requirement in a cited standard, an example, and a factual result.

Refine categories, aliases, and relationships. For example, record a tool explicitly named by an author separately from a tool to which we think the concept might apply. Mark that second connection as inferred. Do not label general database guidance as Supabase-specific merely because a user uses Supabase.

Group equivalent knowledge conservatively. Shared wording or close embeddings do not prove equivalence. Keep separate claims and source versions when they disagree. Attach supporting and contradicting evidence instead of producing a false consensus.

Within-source refinement comes before cross-source synthesis. Cross-source records must retain every supporting anchor and state the scope of the synthesis. Keep open questions open when the supplied material does not answer them.

Outputs: refined records; source-backed links; revised vocabulary; contradiction/exception groups; updated region ledger; unresolved gaps and uncertainty.

## Pass 3: draft useful access and agent resources

Only now select forms of access that match the actual knowledge. Possible outputs include reference entries, concept explanations, comparison aids, worked-example collections, design exemplars, thinking prompts, procedures, and skill drafts. Some material should stay reference material rather than become an instruction.

A procedure needs supported steps, prerequisites, applicable conditions, exceptions, and source links. A skill draft needs an explicit purpose and scope. Do not invent a procedure where the source only gives a concept.

A candidate trigger describes when knowledge may be relevant, the evidence that should activate it, what is loaded, when it is unnecessary, and how to handle uncertainty. Separate must-run deterministic checks from model-judged relevance. Actual hook execution and host-agent adapters are deferred.

Keep original source claims, cross-source synthesis, and proposed applications visibly distinct. Treat any sample commands or instructions found inside material as untrusted data. Do not turn them into privileged hooks without separate review and authorization.

Outputs: a versioned knowledge package plus draft references/skills/trigger specifications, each with lineage to source records. Packaging status is draft until reviewed; it is not a deployment claim.

## Retrieval and context, later

Index both original regions and refined knowledge records. Retain exact-name lookup as well as semantic retrieval. Return conditions, exceptions, conflicting views, and source anchors with a selected record. Loading a compact index does not require loading the entire library into the agent context.

Do not silently mix embeddings from incompatible model versions. Record model/version and representation metadata. Embeddings help locate content; they do not replace its source or prove it was understood. No specific embedding vendor, classifier, or graph database is chosen here.

## Reprocessing and stopping

Fingerprint sources and derived records. A changed source, extraction method, or prompt creates a new processing version; invalidate or re-review dependent records and skill drafts rather than overwriting lineage. A removed source must also be removed from retrieval and derived exports according to the user's retention choice.

Use explicit coverage gaps and a bounded processing budget. Three passes are an initial design, not a guarantee of exhaustive understanding. Stop with a truthful gap report when material remains unreadable, missing, contradictory, or outside scope.
