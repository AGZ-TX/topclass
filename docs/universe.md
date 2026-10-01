# University → courses → books

This is the main Topclass view. It uses the complete saved course-material map, not only the curated reading supplement. It is a reading map, not a book library.

A university contains courses. A course contains its documented books. Each book keeps its citations and source evidence. Repeated citations do not add another book to the same course. The same book can appear under several courses.

## Export the map

Run from the repository root. Output folders must exist. Existing files are not overwritten.

```sh
python3 scripts/universe.py --summary
python3 scripts/universe.py --university MIT --with-books
python3 scripts/universe.py --with-books --format html --out /tmp/covered-course-map.html
python3 scripts/universe.py --with-books --format csv --out /tmp/covered-course-books.csv
python3 scripts/universe.py --out /tmp/usable-universe.json
python3 scripts/universe.py --include-unmatched --include-nondegree --out /tmp/research-universe.json
python3 scripts/universe_review.py --input /tmp/research-universe.json --out /tmp/universe-review.json
```

The default view includes only courses with documented books. A usable course has a course identity and at least one named book. `--with-books` is a compatible explicit form of this default. `--include-unmatched` adds catalog entries that still need reading evidence. They are research gaps, not usable coverage. `--include-nondegree` adds explicitly nondegree sources. Unknown degree scope remains visible and does not establish degree status. `--summary` returns counts without the course lists. `--university` accepts known aliases, and `--course` selects an exact course code.

HTML provides a local searchable page. It needs no server or external libraries. Search accepts known university aliases, course codes, book titles, authors, and ISBNs. Invalid stated ISBNs show as unresolved, not missing.

CSV has one row per displayed course-to-book link. A full-map CSV also keeps a blank-book row for each uncovered course. Source records and book evidence remain attached as JSON values. JSON preserves the university, course, and book hierarchy directly. The full map is large; use university filters or `--with-books` for a smaller export.

## Grouping and counts

The summary counts displayed universities, courses, courses with books, and course-to-book links. It does not count citations as books. It does not claim that every real university course is represented.

Course groups use university, course code, source school context, and normalized title. Safe code prefixes and case or whitespace variations can match. Conflicting titles or school labels remain separate. Unknown codes stay tied to their saved source identity. Group IDs remain stable when input order changes. Compact source records retain course keys, statuses, gaps, and catalog provenance. Detailed audit records remain in the original ledger and can be found by course key.

Book groups retain distinct ISBN, author, and edition identities. Case and whitespace variations, equivalent ISBN-10/ISBN-13 values, and equivalent stated edition labels can match. Missing metadata does not justify guessing that two conflicting records are one book. A group is a display candidate, not independent bibliographic verification. Exact original evidence remains available under the book.

Explicit edition placeholders such as `NA` do not become edition claims. A structured citation ending in ` / author / ISBN` can display only its book title when the literal author and valid assigned ISBN agree. `title_derivations` records that transformation. The exact source title and citation remain in the evidence. The view does not strip ambiguous titles or library metadata using this rule.

Assigned ISBNs, publisher-matched ISBNs, library candidates, and unresolved publisher candidates stay separate. A library holding does not establish an instructor-selected edition. Historical sources do not establish current adoption. Missing book evidence does not mean a course uses no books.

Official historical course archives can add source identities not present in the current catalog. The map groups matching code, title, and school context but retains the dated source records. New indexed-only reading evidence shows `indexed-only; live page not verified` in the book metadata and HTML map. It does not count as live source inspection.

Stanford Continuing Studies is a separate nondegree school context. It is excluded by default and retained in the source data. Use `--include-nondegree` to see it. Its course headings show `Nondegree`; its courses do not merge with undergraduate or graduate courses. Its source-year prefix is identifier provenance, not a class schedule. Report its coverage separately when measuring academic-course coverage.

## Review the map

The review reports coverage gaps, missing or invalid ISBNs, candidate-only bibliography evidence, unstated reading roles, and conflicting identities. Reused course codes and changed reading lists can be valid source-version differences; they are review candidates, not automatic errors. Conflicts are not repaired by deleting citations or inventing an ISBN.

The source-level `book_matches.py` and `reading_coverage.py` exports remain useful for audits. Their saved keys and book mentions are supporting evidence counts, not the main university → courses → books view.

The [saved map](reports/universe-2026-10-01.html), [covered hierarchy](reports/universe-2026-10-01.json.xz), and [review](reports/universe-review-2026-10-01.md) use the 1 October snapshot. The compressed JSON contains only covered courses; it does not establish the missing-course denominator. Read it with `json.loads(lzma.decompress(path.read_bytes()))` in Python. Regenerate exports after changing saved evidence.
