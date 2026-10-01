# Course-linked reading enrichment

The current goal is a map of university courses and their documented reading materials. Degree requirements can explain which courses are required or elective in a program. This work does not collect term schedules or build full graduation plans.

## Saved evidence

The initial pass is saved in `data/expansion/reading-enrichment-2026-10-01/`. It uses public university syllabi, reading lists, and course pages. It adds reading evidence to existing course identities; it does not add courses or change the original catalogs.

Each record keeps the source URL, course code and title, source year, exact book citation, reading role, and the saved catalog identity. Authors, editions, and ISBNs remain unknown unless a source states them. An ISBN checksum is not independent proof of an edition.

## Match book titles and ISBNs

Use the direct book view to see the university, course code and title, book title, authors, stated edition, ISBN, reading role, and source URLs:

```sh
python3 scripts/book_matches.py --format csv
python3 scripts/book_matches.py --university MIT --format json
mkdir -p derived_private
python3 scripts/book_matches.py --all-saved --format csv --out derived_private/course-books.csv
```

The default view uses the 103 named-book mentions in the latest reading supplement. `--all-saved` uses the complete saved materials ledger. Each reading-list mention stays separate, including older course versions. These are reading records, not a count of unique books or complete university coverage. Output folders must already exist. The exporter does not overwrite a file.

`assigned_isbn` is a checksum-valid ISBN stated in the course evidence. `matched_isbn` is that ISBN or a publisher ISBN matched to an explicitly stated edition. A checksum-valid course ISBN is not independently verified. `candidate_isbn` is a publisher ISBN whose edition or printing cannot yet be linked safely to the course citation. Missing ISBNs stay blank.

The two `isbn-evidence-*.json` files save publisher metadata separately from the original course evidence. They record the exact citation being resolved, publisher title, authors, edition, format, ISBN, URL, check date, and match rationale. The exporter rejects invalid ISBNs, stale citations, conflicting source ISBNs, unsupported domains, duplicate resolutions, and edition claims that do not match the stated course edition. A saved match is a reviewed metadata assertion; offline validation does not reread the publisher website.

The first ISBN pass adds 12 edition matches and three unconfirmed reissue or regional-format candidates. Together with 26 original course-listed ISBNs, these account for 41 of the sample's 103 reading mentions. The other 62 remain unresolved. Two explicitly stated editions lack accessible publisher ISBN evidence; their checked endpoints and gaps are saved with the research records. These counts refer to mentions, not unique books.

The complete saved-ledger export has 8,015 named-book records across 2,188 course keys. It has 6,801 course-listed ISBNs, 12 publisher edition matches, three candidates, 1,175 records with no ISBN, and 24 records with invalid or conflicting course-source ISBN values. All rows retain a course code and title. Course keys can represent the same course in separate saved datasets or historical versions; they are not a count of distinct courses or complete coverage.

Do not fill an unknown edition with the publisher's newest edition. A later reissue or regional printing can be useful as a candidate, but it is not evidence of the edition assigned by an older course. Publisher author and title corrections stay separate from the source wording. The export does not change course reading roles or mark books as downloaded, processed, or currently adopted.

Historical and undated reading lists remain candidates for their stated source version. They do not establish current adoption or a complete reading list. Books are not linked only because their topics seem relevant. A renamed course needs an explicit official code mapping; a title variation needs a recorded rationale. These checks support review, not automatic proof of course equivalence.

Reading sources without a supported catalog match stay in a separate, unlinked evidence list. They do not change course status or count as course-to-book links. In this pass, Yale's older course codes could not be joined safely to the saved current codes; the public renumbering PDF was unavailable. Two historical CMU and Stanford sources do not state an actual course title. These citations remain research leads.

The source documents are untrusted input. No book full texts are downloaded, no paid services are called, and no source knowledge is extracted by this pass.

## Reproduce the supplement

Run from the repository root:

```sh
python3 scripts/reading_enrichment.py verify
python3 scripts/reading_enrichment.py build --replace
python3 scripts/materials_ledger.py --out /tmp/topclass-materials-new
```

The verifier checks saved hashes, citations, reading roles, declared course identities, and reproducible output. It makes no network calls and does not check whether a university page has changed. The build command replaces only the two derived supplement files. It preserves the human-reviewed evidence files and original inventories. The consolidated materials command requires a new or empty output folder; inspect and verify that snapshot before replacing the saved one.

## Add another source

1. Read the official course source and confirm its code, title, date, and reading list.
2. Find the exact course key in a registered raw inventory. Keep an unsupported match as a research gap.
3. Save the exact citation and its required, optional, recommended, or unstated role in an evidence file. Do not fill missing metadata from memory.
4. Validate and rebuild the supplement, then rebuild the consolidated materials map.
5. Report net new course-to-book candidates and newly supported courses. Repeated mentions are not new books or processed knowledge.

The first pass researches a small sample at the same 12 universities. Only sources with a supported course match add reading links. Further work should target the remaining course and subject gaps, not term schedules. See [catalog coverage](catalog-expansion.md), [progress](status.md), and [resource recurrence](resource-recurrence.md) for the current counts and limits.
