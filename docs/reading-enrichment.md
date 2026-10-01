# Course-linked reading enrichment

The current goal is a map of university courses and their documented reading materials. Degree requirements can explain which courses are required or elective in a program. This work does not collect term schedules or build full graduation plans.

## Saved evidence

The initial pass is saved in `data/expansion/reading-enrichment-2026-10-01/`. It uses public university syllabi, reading lists, and course pages. It adds reading evidence to existing course identities; it does not add courses or change the original catalogs.

Each record keeps the source URL, course code and title, source year, exact book citation, reading role, and the saved catalog identity. Authors, editions, and ISBNs remain unknown unless a source states them. An ISBN checksum is not independent proof of an edition.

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
