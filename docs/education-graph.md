# Curriculum and source knowledge graphs

Topclass implements an initial executable education workflow using the saved catalog expansion. It does not claim a textbook corpus has been read or that agents have improved.

## Two graphs, one evidence store

The curriculum graph connects institutions, stable course identities, area/specialty candidates, materials-status rows, individual assignment evidence, and bibliographic identity candidates. Each assignment keeps its exact source title, author, edition, role, term, source URL, and unresolved fields. A shared candidate ISBN does not collapse conflicting bibliography or turn an optional reading into a required acquisition.

The source graph connects supplied source versions, anchored source regions, extracted knowledge, open topic labels, and reviewed semantic relationships. A supplied source may be linked to a bibliography candidate through an explicitly inferred user association. Reading an actual source, rather than embedding its title, is the bridge from educational provenance to useful agent knowledge.

```mermaid
flowchart TD
  A["Task and specialties"] --> B["Course candidates"]
  B --> C["Assignment evidence"]
  C --> D["Materials to supply"]
  D --> E["Supplied source version"]
  E --> F["Anchored regions"]
  F --> G["Refined knowledge"]
  G --> H["Reviewed references"]
  G --> I["Semantic relationships"]
```

SQLite stores explicit nodes and typed evidence-bearing edges; FTS5 provides local lexical discovery. Gemini vectors add semantic discovery within a named representation/model/dimension space. Embedding similarity is a retrieval score, not an ontology edge, factual classification, or calibrated probability. No external graph server is needed to begin. JSON reports retain the original evidence so a later graph/vector backend can use the same contract.

## Selecting an education

Use `docs/agent-education-brief.json` to describe a role, specialties, deliverables, institution preferences, exclusions, and constraints. Selection now uses specialties and deliverables with quoted course-field evidence, canonical university filters, and explicit review/area/level filters. Free-form constraints remain unchecked. Candidate labels and similarity cannot replace grounded source text. See [the education map](education-map.md) for the SQL, review, and coverage contracts.

The result contains candidate courses, selection reasons, original course/program metadata, assignment evidence, grouped acquisition candidates, unidentified material statements, and missing coverage. It distinguishes university assignment role from Topclass selection role and marks every unsupplied resource as unprocessed. These are task-fit candidates, not a universal ranking of the best colleges or courses. Prerequisites and core/elective roles remain unresolved where official program evidence is absent.

```sh
# Run from a complete checkout of this branch.
python3 scripts/education_graph.py --db derived_private/education.db build
python3 scripts/education_graph.py --db derived_private/education.db plan \
  --brief docs/agent-education-brief.json --out derived_private/plan.json
python3 scripts/education_graph.py --db derived_private/education.db search 'embedded systems'
python3 scripts/education_graph.py --db derived_private/education.db stats
```

Full builds fail when expected dataset files are missing or ledger identities do not exactly cover the course map and baseline. They never silently build a partial saved map. `build --baseline-only` deliberately builds the preserved 366-course sample instead. The first build needs a fresh database. Later `refresh` operations update owned catalog facts transactionally, retire deleted course views from retrieval, and preserve private source knowledge. Use `backup --out PATH` to make a checked, no-overwrite copy before updates.

## Digestion that an existing agent can execute

1. Register a user-supplied UTF-8 TXT/Markdown source or PDF, with title, edition, and origin. Keep originals and all derived source content in private paths outside Git. PDF processing requires `requirements-education.txt`; native text, physical pages, printed labels, text block coordinates, and rendered pages are retained. Scanned pages stay explicitly in need of OCR/visual reading. HTML, EPUB, audio, and video adapters are future work rather than falsely accepted formats.
2. Export mapping jobs as JSONL. Each job contains the actual original region, exact offsets/page anchors, adjacent text context where applicable, PDF image path, source hash, and a response contract. Give the jobs to the existing Codex/Claude/Grok agent together with the source paths. The model studies source contents as evidence. No second generation API is required.
3. Import results. Exact quote anchors must occur in the original region. Visual-only claims need an explicitly inspected page and bounding box. A PDF result cannot mark a page inspected if it read only flattened text. Unreadable regions remain blocked with a reason; a no-candidate region also needs a reason. Source-claim and synthesis are not conflated.
4. Export refinement jobs after every region has a mapping state. Reopen original text/images, inspect missed material and exceptions, and refine the candidates. Refined outputs supersede pass-1 records while retaining their lineage. Source or extraction-version changes produce a new source identity. Fingerprints reject stale jobs.
5. Review refined candidates against their anchors. Approve explicit knowledge IDs and record a reviewer. Knowledge can be concepts, examples, visuals, equations, principles, procedures, warnings, or new kinds; no closed checklist forces everything into instructions.
6. Optionally add reviewed relationships such as depends-on, explains, example-of, qualifies, contradicts, or applies-under. Both endpoints must be reviewed. Each relationship keeps the underlying source anchors, reviewer, and rationale; it is marked as an interpretation rather than an author statement.
7. Export reviewed references with source manifests, regions, conditions, uncertainty, and a coverage report. The output is a private knowledge package, not an automatically installed hook or claimed professional qualification. Actual skill/trigger drafting remains a separately reviewed application of these references.

```sh
python3 scripts/source_education.py --db derived_private/education.db register \
  private_sources/book.pdf --title 'Supplied title' --edition 'Exact edition' \
  --origin 'User supplied' --private-dir private_sources/registered
# Copy the returned source ID into these commands.
python3 scripts/source_education.py --db derived_private/education.db jobs SOURCE_ID \
  --phase map --out derived_private/map-jobs.jsonl
# An existing agent reads jobs and source regions, then writes contract-compliant results.
python3 scripts/source_education.py --db derived_private/education.db apply derived_private/map-results.jsonl
python3 scripts/source_education.py --db derived_private/education.db jobs SOURCE_ID \
  --phase refine --out derived_private/refine-jobs.jsonl
python3 scripts/source_education.py --db derived_private/education.db apply derived_private/refine-results.jsonl
python3 scripts/source_education.py --db derived_private/education.db review KNOWLEDGE_ID --reviewer 'Reviewer name'
python3 scripts/source_education.py --db derived_private/education.db coverage SOURCE_ID
python3 scripts/source_education.py --db derived_private/education.db package SOURCE_ID \
  --out derived_private/package.json
```

Job execution and review are explicit actions performed by the host agent/person; no unattended model worker is implemented. A valid quote proves an anchor exists, not that a paraphrase is faithful. The review gate exists for that reason. Complete region processing is never reported as complete understanding. Three passes do not guarantee that every useful idea was recovered.

The optional [PageIndex tool](pageindex.md) adds a nested document map for PDFs. It links tree entries to the original start pages. It does not perform the map/refine jobs, approve generated summaries, or replace image inspection. Catalog work remains independent of the SDK.

`forget SOURCE_ID` removes its knowledge, regions, graph edges, and vectors from active retrieval. It retains originals and previously exported packages, identifies this in its response, and does not falsely promise complete deletion of outside exports. Re-register a retained original in a new private registration directory if desired.

## Gemini multimodal embeddings

The adapter uses the currently documented `gemini-embedding-2` REST endpoint, without fallback to an incompatible model. Its retrieval text formatting follows Google's current query/document guidance; it does not use Embedding 1's `taskType` field for Embedding 2. Source page vectors combine one rendered PNG and bounded native text; they keep their physical-page anchor. Text-only course, assignment, and reviewed knowledge vectors have a versioned bounded representation. Truncation affects the vector representation, never the preserved original source or knowledge payload.

One node is embedded per request. Embedding 2 aggregates multiple parts into one vector, so placing several unrelated courses in one request would destroy their separate identities. The adapter uses 768 dimensions by default, with 1536 and 3072 as explicit alternatives. Each space records provider/model/dimensions/format version, and changed node fingerprints invalidate cached vectors.

The current provider documentation allows 8,192 input tokens, at most six images, or one PDF of up to six pages per request. This implementation sends one PNG page at a time with at most 4,000 text bytes, rather than entire books. Audio/video embeddings and direct PDF transport are outside v1. The image byte cap is local operational policy; a provider token-limit rejection is retained as a failed attempt and must be addressed explicitly.

```sh
# Supply GEMINI_API_KEY through your runtime's secret environment; do not commit it.
python3 scripts/gemini_education.py --db derived_private/education.db \
  --max-requests 10 --daily-cap 100 index --kinds course assignment
python3 scripts/gemini_education.py --db derived_private/education.db \
  --max-requests 10 --daily-cap 100 index --kinds region knowledge
python3 scripts/gemini_education.py --db derived_private/education.db \
  plan --brief docs/agent-education-brief.json --out derived_private/semantic-plan.json
python3 scripts/gemini_education.py --db derived_private/education.db search 'calibration assumptions'
python3 scripts/gemini_education.py --db derived_private/education.db usage
```

Indexing commits each successful vector and resumes without repeating unchanged embeddings. Requests have explicit per-run and local UTC-day caps. Failures also consume the local attempt budget because provider billing may have occurred. HTTP failures stop rather than secretly retrying; a numeric Retry-After header is exposed without logging provider bodies, credentials, or source contents. Actual account-level quota remaining/reset is unknown and is never equated with local counters. Other programs or databases can consume the same account quota.

Exact cosine search scans only the chosen compatible space with bounded result memory. It is a correctness-first v1 implementation, not a low-latency ANN service for millions of vectors. Build/search timing on the entire real embedded snapshot must be measured before promising interactive latency. An ANN backend, token accounting service, or provider batch queue can be added behind these contracts without changing provenance.

Official references checked for this implementation:

- https://ai.google.dev/gemini-api/docs/embeddings
- https://ai.google.dev/api/embeddings

## Remaining operational work

- Obtain the Gemini key securely and run a small live embedding smoke test. Mocked transport tests do not verify account access, quotas, or model availability.
- Supply a real source set and execute/review its map and refinement jobs. Synthetic fixture tests are not a textbook digestion result.
- Review curriculum candidates and verify selected bibliography/edition identities; continue filling relevant materials gaps.
- Complete whole-snapshot CI on a complete GitHub checkout. Local tests do not establish that inaccessible oversized connector downloads were imported.
- Add format adapters, an optional job worker, reviewed skill/trigger drafting, agent adapters, and measured performance validation as separate layers.

No books are downloaded and no paid/provider call is made by the offline workflow. Graph building does not modify the original catalog, classifications, or evidence files.
