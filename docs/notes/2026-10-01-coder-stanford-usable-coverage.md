# Stanford usable-course coverage

## Goal

Count a course only when it has an identity and named learning material. Keep the main map as university → courses → books. Catalog entries without books are research gaps, not coverage. Users provide their own books. Use public sources only.

## Implementation

The map command now shows book-covered courses by default. `--include-unmatched` exposes catalog gaps. `--include-nondegree` restores explicitly nondegree sources for a separate audit. Unknown degree scope remains unknown. Original data and internal grouping identities remain preserved.

Tests first demonstrated the old unmatched default and the missing nested nondegree filter. The new filter handles direct records, source records, and wrapped evidence records. Independent review found the wrapper gap; a failing regression test preceded its fix. Comment Sicko found no explanatory comments or refactor flags in the changed code.

## Source review

The new indexed humanities batch removes an already saved HISTORY 271A syllabus rather than counting the same source again. Science review removes duplicated PHYSICS 130 and 212 observations. Four sources that print long subject names rather than the compiler's supported course prefixes remain leads. Printed volume numbers remain in citations, not edition claims. Indexed-only sources are not native live verification or verified current adoption.

The bookstore returned HTTP 403. The historical exhibit catalog returned an access challenge. Collection stopped on each host. Ordinary selectors on Stanford's separate public syllabus service were available; content checks used only explicitly public records. The sample does not support thousands of usable courses. See the separate bulk-source discovery note.

Six Stanford Law title families have possible section suffixes. Existing evidence does not establish the suffix meaning well enough to strip it safely. Their source identities remain visible review candidates, not verified distinct current courses. Coverage must not be inflated by catalog totals, nondegree records, syllabus versions, or guessed book assignments.

## Verification

The rebuilt map has 194 Stanford academic-scope groups, 189 distinct exact codes, and 484 course-to-book links. All 706 tests pass. The full inventory verifier passes 102,834 rows across 33 dataset pairs and 34 files. Strict preservation retains 97,120 prior keys and 43,534 material dictionaries; the new ledger has 97,143 keys and 43,627 material dictionaries. The first full suite ran during integration and caught the duplicate humanities evidence ID. That source was removed before the final run. Unrelated README and planning edits from other work remain untouched; only three coverage paragraphs in README belong to this change.
