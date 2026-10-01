# Optional PageIndex document map

The user selected VectifyAI/PageIndex on 1 October 2026. The catalog-first work remains in scope. This change prepares an optional document-tree tool; it does not start a supplied-material trial or install an agent hook.

## Acceptance checks

- [x] Pin and install the optional SDK. Keep the catalog tools independent of it.
- [x] Bind a completed tree to the exact registered PDF hash. Preserve its hierarchy and original page anchors.
- [x] Keep generated titles and summaries separate from reviewed source knowledge. Do not change reading or review states.
- [x] Require explicit model-call opt-in. Force local indexing storage and prohibit automatic cloud selection.
- [x] Support offline tree import and original-page reading. Do not infer section ends absent from the public SDK response.
- [x] Test invalid and stale evidence, atomic imports, private cleanup, and the real installed SDK without paid calls.
- [x] Update simple-English documentation, run all tests, and pass independent review and the comment audit.
- [x] Publish through the existing pull request without merging.

## Source checks

The official repository at commit f279431eb4e47884862961b9718df180552f417a declares SDK version 0.2.10. The selected package is pinned to that inspected version, not the newer uninspected PyPI releases. The public local client accepts PDFs and returns a completed tree with physical start-page indices. Its normal indexing calls the selected model for refinement and summaries. Local index storage is not offline model execution.

## Current state

Implementation is complete. All 393 tests pass. The installed SDK parsed a synthetic two-page PDF and returned its public tree response with network access blocked; only the model indexing step was stubbed. Original-page reading, unchanged processing states, tree/search/vector cleanup, and retained SDK files/artifacts pass. `pip check`, compilation, and whitespace checks pass.

Independent review passes. Its provider-error finding was fixed: CLI recovery errors suppress the original provider exception and record only its class, not credentials, provider bodies, or source text. The regression confirms this. Comment Sicko found no comments, docstrings, suppressions, or reshape flags; no deletions or encodings were needed.

One full-suite process reported 393 passing tests but then aborted during interpreter shutdown with signal 6. The local crash report had no assertion or stack trace. No reliable cause was established. Two unchanged full-suite reruns exited cleanly, including one with Python fault reporting enabled. The 18 optional SDK tests also exited cleanly. No shutdown workaround or suppression was added; recurrence needs a captured native stack trace before a fix is selected.

The optional CI job installs the pinned SDK and tests the same API fixture. The ordinary catalog job runs without the SDK. No real material has been indexed. No paid model call or cloud upload was made by this setup.

## Publication

Implementation commit 259981408970095196ce9f44b0c8ff867503a972 and selector fix 5e08d9b are published in [PR #5](https://github.com/AGZ-TX/topclass/pull/5). Main remains unchanged. The [updated CI](https://github.com/AGZ-TX/topclass/actions/runs/36845310433) has passed the optional SDK job; the complete catalog job is still running at this checkpoint. The original catalog CI is green. A redundant cold local scan of the checked 5.2 GB database was stopped; this is not an additional verification result. No files were removed.

## Next work

Keep improving the catalog denominators, source coverage, and reviewed classifications. When the user supplies selected materials and approves processing, index a small text-based PDF and inspect its tree against the original pages before relying on it. Local provider cost, real tree quality, OCR, visuals, section-end recovery, retrieval quality, and agent integration remain unverified or deferred.
