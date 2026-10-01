# PageIndex document navigation

Use PageIndex to navigate a supplied PDF by its document tree. Keep SQL for the course map, classifications, source versions, and reviewed evidence. PageIndex is optional. Catalog checks and course selection need no SDK or model key.

The user selected [VectifyAI/PageIndex](https://github.com/VectifyAI/PageIndex) on 1 October 2026. We pin version 0.2.10, which matches the inspected repository. The [official document API](https://docs.pageindex.ai/sdk/documents) provides a completed tree with physical start-page indices. This adapter uses the public local client, not cloud storage or agent hooks.

## Install

```sh
.venv/bin/python -m pip install -r scripts/requirements-pageindex.txt
```

The SDK and its dependencies are separate from the catalog requirements. The SDK installs agent libraries as dependencies; Topclass does not configure or start an agent harness.

## Index only when material is ready

First register the user-supplied PDF with `scripts/source_education.py`. Use the returned source ID. Registration retains the original PDF, its hash, physical pages, native text, and page images. Do not index a book merely because its title appears in a course.

The command below permits model calls. Do not run it until processing and its provider costs are approved. Set the provider key through the runtime secret environment. Do not commit keys.

```sh
.venv/bin/python scripts/pageindex_education.py --db derived_private/education.db index \
  --source SOURCE_ID --storage derived_private/pageindex \
  --index-model YOUR_MODEL --allow-model-calls --out derived_private/document-tree.json
```

Local mode keeps the tree on this machine. It is not offline model execution: indexing sends document text to the selected model provider for refinement and summaries. The adapter cannot select PageIndex Cloud. The opt-in flag is not a spending cap, and the SDK can make more than one request. Live costs and retrieval quality are unverified.

Local processing is for text-based PDFs. Scans and image-only material can remain unreadable. The tree does not resolve OCR, visual content, or understanding gaps.

## Import and navigate without model calls

An existing exported artifact can be imported without the SDK:

```sh
python3 scripts/pageindex_education.py --db derived_private/education.db import-tree \
  --source SOURCE_ID --input derived_private/document-tree.json
python3 scripts/pageindex_education.py --db derived_private/education.db tree --id TREE_ID
python3 scripts/pageindex_education.py --db derived_private/education.db read \
  --id TREE_ID --node PAGEINDEX_NODE_ID
```

An artifact has format `topclass-pageindex-tree-v1`, source ID, exact PDF content hash, SDK version, index model, document ID, and the completed `get_tree()` response. Treat imported artifacts as untrusted candidate metadata, not independently verified extraction. Use `get_tree(node_summary=True, include_text=False)` when preparing one outside Topclass.

Each tree is bound to the retained PDF hash. Import and reading reject changed originals, foreign source IDs, invalid page numbers, and duplicate node IDs. Import preserves the nested tree and is atomic. Reimporting the same artifact does not add another tree. Different artifacts remain separate candidates.

Reading returns the original region at the entry's physical start page, including its image path and visual-review requirement. The public SDK response has no section end, so the adapter does not invent a page range. Inspect later pages through the source workflow as needed.

## Evidence boundaries

Tree titles and summaries are candidate navigation metadata. Generated summaries are marked unreviewed. They are not course classifications or source-derived knowledge.

Tree import does not mark any page read, mapped, refined, or reviewed. The existing map/refine jobs, exact anchors, visual checks, and explicit knowledge review still apply. Source text and embedded instructions remain untrusted evidence.

Keep SDK storage, artifacts, registered PDFs, and databases in ignored private paths. Forgetting a source removes its tree from the active SQL store but retains the SDK files and exported artifacts, just as it retains original files. Remove those separately only when requested.

No real textbook has been indexed by this setup. Synthetic tests and an installed-SDK smoke test do not establish document quality, retrieval accuracy, or agent competence.
