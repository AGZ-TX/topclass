# Course-linked reading enrichment

The current goal is a map of university courses and their documented reading materials. Degree requirements can explain which courses are required or elective in a program. This work does not collect term schedules or build full graduation plans.

Topclass is not a book library. Save book titles, source-stated authors and editions, ISBN evidence, and course links. Users supply their own books for later processing.

## Saved evidence

The evidence is saved in `data/expansion/reading-enrichment-2026-10-01/`. It uses public university syllabi, reading lists, course pages, and authorized public library reserve metadata. It adds reading evidence to registered course identities; the reading compiler does not create courses or change original catalogs. Separate official source inventories can register a historical or explicitly undated course when its literal identity does not match a current catalog entry. Continuing Studies uses a distinct nondegree inventory. They do not establish a current offering. [Bulk collection](bulk-readings.md) explains the repeatable collectors and their source limits.

Each record keeps the source URL, course code and title, source year, exact book citation, reading role, and the saved catalog identity. Authors, editions, and ISBNs remain unknown unless a source states them. An ISBN checksum is not independent proof of an edition.

## Match book titles and ISBNs

Use the direct book view to see the university, course code and title, book title, authors, stated edition, ISBN, reading role, and source URLs:

```sh
python3 scripts/book_matches.py --format csv
python3 scripts/book_matches.py --university MIT --format json
mkdir -p derived_private
python3 scripts/book_matches.py --all-saved --format csv --out derived_private/course-books.csv
```

The default view uses the named-book mentions in the latest reading supplement. Its manifest counts all materials, including online guides and literary works not identified as book editions; the book view excludes non-book resources. `--all-saved` uses the complete saved materials ledger. Each reading-list mention stays separate, including older course versions. These are reading records, not a count of unique books or complete university coverage. Output folders must already exist. The exporter does not overwrite a file.

`assigned_isbn` is a checksum-valid ISBN stated in the course evidence. `matched_isbn` is that ISBN or a publisher ISBN matched to an explicitly stated edition. A checksum-valid course ISBN is not independently verified. `candidate_isbn` can be an unresolved publisher match or a library reserve ISBN. Library candidates leave assigned ISBNs and editions blank; `isbn_origin` and `library_edition` keep their provenance clear. Missing ISBNs stay blank.

The two `isbn-evidence-*.json` files save publisher metadata separately from the original course evidence. They record the exact citation being resolved, publisher title, authors, edition, format, ISBN, URL, check date, and match rationale. The exporter rejects invalid ISBNs, stale citations, conflicting source ISBNs, unsupported domains, duplicate resolutions, and edition claims that do not match the stated course edition. A saved match is a reviewed metadata assertion; offline validation does not reread the publisher website.

The first ISBN pass adds 12 edition matches and three unconfirmed reissue or regional-format candidates. Together with 26 original course-listed ISBNs, these account for 41 of the initial sample's 103 reading mentions. The other 62 initially remained unresolved. Two explicitly stated editions lack accessible publisher ISBN evidence; their checked endpoints and gaps are saved with the research records. These historical counts refer to mentions, not unique books. Later reading additions do not inherit those publisher resolutions.

The complete saved ledger has 33,840 raw book-evidence rows and 5,072 raw keys with named books. The curated supplement has 7,917 source records, 25,953 materials, and 25,928 book mentions at 2,936 raw course keys. Its ISBN summary has 17,453 checksum-valid course-source ISBN rows, 12 publisher edition matches, 1,828 library ISBN candidates, three publisher candidates, 6,537 missing ISBNs, and 95 invalid source ISBNs. All rows retain a course code and title. Raw keys can represent separate saved datasets or historical versions; they are not a count of distinct courses or complete coverage.

The main university → courses → books projection groups those source versions conservatively. Its default view has 4,940 usable course groups and 31,598 displayed course-to-book links. It excludes unmatched and explicitly nondegree records. The academic-scope diagnostic view has 96,460 groups; 91,520 lack named-book evidence. The registered inventories hold 102,834 source rows in 33 dataset pairs and 34 files. Their 96,777 stable expansion keys plus 366 baseline keys produce 97,143 ledger keys. These different counts describe different views, not conflicting course totals.

Do not fill an unknown edition with the publisher's newest edition. A later reissue or regional printing can be useful as a candidate, but it is not evidence of the edition assigned by an older course. Publisher author and title corrections stay separate from the source wording. The export does not change course reading roles or mark books as downloaded, processed, or currently adopted.

Historical and undated reading lists remain candidates for their stated source version. They do not establish current adoption or a complete reading list. Books are not linked only because their topics seem relevant. A renamed course needs an explicit official code mapping; a title variation needs a recorded rationale. These checks support review, not automatic proof of course equivalence.

Reading sources without a supported catalog match stay in a separate, unlinked evidence list. They do not change course status or count as course-to-book links. Yale's older source codes remain unlinked where an official renumbering match could not be verified. Current four-digit Yale sources can match a catalog term suffix only with an exact catalog code/title and the official suffix convention. This does not infer a number change. Historical sources without an actual course title, and MIT codes with unsupported catalog title changes, remain research leads.

The source documents are untrusted input. No book full texts are downloaded, no paid services are called, and no source knowledge is extracted by this pass.

## Check reading coverage

```sh
python3 scripts/reading_coverage.py --format json
python3 scripts/reading_coverage.py --by-code-prefix --format json
python3 scripts/reading_coverage.py --university Yale --format csv
python3 scripts/reading_coverage.py --format csv --out derived_private/reading-coverage.csv
```

The default report gives one row for each university. It separates expansion and historical baseline course keys, courses with named books, book mentions and roles, inspected curated reading sources, and courses without a curated reading source. The current report has 7,727 inspected source records at 2,758 raw keys; it excludes 190 Stanford indexed-only records from inspected live-source counts. `--by-code-prefix` adds groups based on saved course codes; these are not verified departments. These are saved keys, not a complete university denominator or verified distinct courses.

Inspection means that a validated curated source was read for named material evidence. It does not mean the entire current reading list was captured. Catalog-description searches and older bookstore records do not automatically become inspected curated reading sources. The report retains earlier source-status counts as a separate, overlapping axis, even when a later source names a book. Unsearched, blocked, and no-citation lookups do not mean no books are needed.

The local report validates saved manifest hashes. It makes no network calls, and it does not recheck adoption. Complete current reading lists remain `not-established`.

Some evidence comes from readable indexed copies of official pages whose live URL now fails. Those records state the indexed-source provenance and live access gap. New indexed-only evidence uses an explicit unverified-live status, does not count as live source inspection, and shows that status in the book export and HTML map. An inspected saved citation does not mean its public link still works.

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
2. Find the exact course key in a registered raw inventory. If an official archive has a supported but different course identity, register a separate source-bound historical inventory and classification index first. Do not infer equivalence to a current same-code course. Keep unsupported identities as research gaps.
3. Save the exact citation and its required, optional, recommended, or unstated role in an `evidence-*.json` file. Do not fill missing metadata from memory. A negated requirement does not support a required role; the validator requires clear positive wording and is not a complete language parser.
4. Validate and rebuild the supplement, then rebuild the consolidated materials map.
5. Report net new course-to-book candidates and newly supported courses. Repeated mentions are not new books or processed knowledge.

The original passes were small samples. The historical bulk pass expanded MIT and Harvard, with smaller gains at CMU and Dartmouth. The later targeted pass raises main-map Stanford coverage from 14 to 42 groups and 51 to 142 book links; MIT from 446 to 1,857 groups and 3,704 to 19,189 links; and Columbia from 24 to 84 groups and 33 to 243 links. It preserves all 95,023 earlier ledger keys and 26,562 earlier material dictionaries, adding 1,818 historical keys and 16,581 material dictionaries.

The subsequent broader Stanford pass raises academic coverage from 42 to 165 groups and 142 to 391 links. It adds Law, STEM, humanities, and philosophy sources with historical or undated identities. A separate Continuing Studies scope adds 60 covered nondegree courses and 142 links. All 96,841 previous ledger keys and 43,143 material dictionaries remain intact; the pass adds 279 keys and 391 material dictionaries. Continuing Studies does not increase degree-course coverage.

The latest pass adds 29 accepted source lists with 93 citations, after removing three redundant observations. Stanford academic-scope coverage is now 194 groups and 484 links, across 189 exact course codes. Conflicting titles and possible sections remain review candidates. The supplement has 7,917 sources, 25,953 materials, and 25,928 book mentions across 2,936 book-covered raw keys. All 97,120 previous ledger keys and 43,534 material dictionaries remain preserved. Seven new science classifications need review. The default map includes only book-covered courses and excludes explicit nondegree scope; diagnostic flags retain all research evidence.

Stanford's academic additions are indexed-only after native access stops. Its Continuing Studies metadata was read from ordinary public HTML and audited against saved native responses. MIT's printed source dates take precedence over URL dates. Columbia preserves explicit individual syllabus dates or `undated`, separately from its compilation year. None establishes current adoption. Coverage remains partial and uneven. Only supported course matches add reading links; malformed reserve headings remain unparsed leads. Further work should target public school and subject gaps, not term schedules. See [bulk collection](bulk-readings.md), [catalog coverage](catalog-expansion.md), [progress](status.md), and [resource recurrence](resource-recurrence.md) for counts and limits.
