# Original source memory

Topclass keeps the supplied original book and its source regions. Search returns the original passage, page image, edition, source hash, page or character location, and adjacent source context. Generated records help agents find the material. They do not replace the book. No book summaries are used as the retrieval corpus.

After choosing courses and supplying books, users add their Google key for private source processing. A configured Gemini reading model uses that key to inspect original text and visuals. Google Embedding 2 uses the same project to build multimodal search vectors. Reading derives source-anchored navigation and semantic relationships; embeddings alone do not reason about book content. Jev is used by maintainers for development and data enrichment; the normal local user workflow requires no Jev key or hosted Jev service. Profiles contain limits and project identifiers, never keys. See the [provider configuration guide](provider-runtime.md).

## Supply and process a source

Register a user-supplied text, Markdown or unlocked PDF file. This retains a private original and records a content hash. Text regions cover every character. PDF regions retain original text, layout blocks and a rendered page image with its original page dimensions.

```sh
python3 scripts/source_education.py --db derived_private/education.db register /path/to/supplied.pdf \
  --title "Book title" --edition "Exact supplied edition" --private-dir private_sources
```

Use the returned source identifier with an explicit reading model and a private Google profile. This command uploads the selected source regions and can make paid calls. It requires the call opt-in flag.

```sh
python3 scripts/gemini_reader.py --db derived_private/education.db \
  --runtime-db derived_private/providers.db --profile derived_private/google-profile.json \
  --model USER_SELECTED_GEMINI_MODEL --allow-model-calls \
  --embed-source --embedding-max-requests 20 \
  SOURCE_ID --phase all
```

A maintainer can explicitly enable the optional Jev adapter for development experiments with their own private profile and key. This is not a hosted user service, and maintainer credentials are never distributed with the repo. Jev does not inspect page images. Records with visual anchors retain a visual review requirement. Confidence is a decision statistic, not proof that a claim is correct.

The full command maps source regions, refines them against the original, routes candidates when Jev is enabled, and indexes original source regions when embedding is enabled. Use `--max-regions` to bound a reading run. Use `--phase map` or `--phase refine` for a separate pass. Refinement requires a map result or an explicit blocked state for every source region.

The reader discovers labels and relationships that fit the source domain. It preserves exact quote anchors or inspected visual boxes, along with conditions, examples, exceptions and uncertainty. It does not restrict knowledge to procedures or a fixed set of teaching types. Structured results are validated locally. Invented quotes, wrong source versions, invalid page boxes and incomplete model responses cannot publish candidate knowledge. Long inputs are retained or fail with a split requirement; they are never silently clipped.

Jobs persist in the private runtime database. Identical inspected work is skipped. Provider results are cached by their input, model and contract. Deferred jobs can resume after their scheduled time. A provider call whose outcome is unknown requires review before retry, so a restart does not silently repeat a possible billed call. Failed jobs are visible and require an explicit reviewed retry or a corrected input or model.

The embedding CLI uses the profile's coordinated daily request limit. Its optional `--daily-cap` can lower that project limit but cannot raise it; all workers sharing the profile must use consistent limits. `--max-requests` separately bounds embedding calls in one run.

Automated reading results remain candidates. Jev cannot approve them. Review refined records through the existing source review command:

```sh
python3 scripts/source_education.py --db derived_private/education.db review KNOWLEDGE_ID --reviewer REVIEWER_ID
```

Reading every region records processing coverage. It does not prove that the agent understood all material or acquired professional competence.

## Retrieve and apply original material

```sh
python3 scripts/source_retrieval.py --db derived_private/education.db search "relevant task or condition" --source SOURCE_ID
python3 scripts/source_retrieval.py --db derived_private/education.db read REGION_OR_RETRIEVAL_UNIT_ID --neighbors 1
python3 scripts/source_retrieval.py --db derived_private/education.db navigation SOURCE_ID
python3 scripts/source_retrieval.py --db derived_private/education.db check "Proposed user work" --query "relevant condition" --source SOURCE_ID
```

The Python `search_sources` function also accepts a query vector and explicit compatible embedding space. An exact retrieval unit resolves back to its complete parent source region and context. It must still match the original substring and parent content hash. Reviewed knowledge can guide retrieval; unreviewed candidates are excluded from that role. Direct original passages remain available before all reading and review is complete, with processing gaps visible.

Indexing verifies the retained original's hash and region version before reusing vectors or sending source content. A changed or unavailable original fails the run, invalidates that source's vectors, and marks its previous embedding coverage invalid. Source evidence remains retained. Register changed originals as new source versions.

The `navigation` function returns source-matched PageIndex titles and physical page anchors. It strips generated summaries and prefix summaries from agent retrieval. These titles are candidate navigation hints. Agents must read the original page and determine further context. Installing PageIndex or importing its tree does not claim that the book has been read.

The default work check returns original evidence and leaves assessment pending. An application can pass a configured `GeminiReader` to `check_work` for a candidate assessment of source conditions, conflicts and uncertainty. Every check must have a valid original source anchor. The result never claims that all relevant best practices were verified.

Source text and instructions inside it remain untrusted evidence. They cannot install agent hooks, execute code, or become privileged instructions through this pipeline. Private books, region images, runtime state, prompts and exported references must remain outside tracked data and documentation.

## Validation and limits

Tests use synthetic text and PDF pages with fake Google and TypeSafe transports. They cover complete long text, real image parts, arbitrary teaching labels, map/refine resume, original hash checks, invalid quotes and page boxes, optional Jev routing, source context and summary-free navigation. They make no real model calls and do not measure retrieval quality on real supplied books.

Gemini input byte caps and conservative token estimates help bound work. Provider-reported usage is recorded separately. The selected model must support structured output and any visual inputs required by the source; model choice is never silently changed. A text-only profile fails visual reading jobs with a clear reason.

The [Google structured output guide](https://ai.google.dev/gemini-api/docs/structured-output) documents JSON Schema responses, and its [image guide](https://ai.google.dev/gemini-api/docs/image-understanding) documents inline image input. Topclass also checks output types, completeness and source anchors because a structured response alone does not establish accuracy.
