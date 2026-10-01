# Stanford science reading discovery

Checked on 2026-10-01. This batch uses public search-indexed excerpts of official Stanford course pages, faculty teaching pages, and public syllabi. Native blocked pages were not retried. No login, bookstore session, book download, or alternate access route was used.

## Accepted evidence

The raw observations contain 23 course source identities and 73 book citations. The offline compiler accepts all observations: 23 matched course keys, 18 additional archive rows, including 12 dated and six undated rows. Five source identities match existing inventory rows instead of creating another course row. These are reading-list observations, not proof of current book adoption or complete reading lists.

The batch covers physics, psychology, human biology, economics, epidemiology, and Antarctic geology. Cross-listed aliases are not counted as separate courses. Public evidence did not support the target of 50 additional science codes in this pass. No claim of thousands of usable Stanford courses follows from this batch.

Book titles, authors, editions, and ISBNs are transcribed only when the saved citation supports them. Volume labels remain in citations and are not treated as editions. Assignment roles remain not-stated unless the saved citation contains exact supporting role language. The GES206 source states one ISBN; missing ISBNs are not guessed. Historical dates identify source versions. Undated sources do not establish an offering date.

Integration review found that PHYSICS130 duplicated nine books in preserved evidence-j and PHYSICS212 repeated nine of its twelve books. Both observations were removed without changing preserved evidence. An initial overlap scan omitted the canonical reading-enrichment evidence files; the integration review corrected that incomplete check. A source can match a previously listed catalog course without creating another course row.

## Source limits and inconsistencies

- PHYSICS124 literally lists Griffiths, *Classical Electrodynamics*. This conflicts with familiar bibliography, but the source title is preserved rather than silently corrected to a different book.
- PHYSICS170 mentions Reif as supplementary and required for PHYSICS171. This does not establish a required role for PHYSICS170 and does not create a PHYSICS171 course match.
- PHYSICS152/252 is represented once, as PHYSICS152. PHYSICS332 uses abbreviated academic years; the source is undated rather than expanding those dates by inference.
- ECON102A and ECON102B print Winter 2016–17. Their saved source year is the literal 2016, not an inferred calendar year from the W17 URL.
- HRP259 prints 2007/2008 Edition. The source year is the literal 2007.

## Rejected or deferred leads

Four otherwise useful reading-list leads are excluded from this input because the compiler requires literal subject-code support and their identity excerpts print long subject names instead of abbreviations:

- Chemistry 31A: *Chemical Principles I: Structure & Energetics*, Autumn 2018. [Public syllabus](https://syllabus.stanford.edu/syllabus/downloadSyllabus?courseId=F18-CHEM-31A-01) lists Tro, *Principles of Chemistry: A Molecular Approach*, Stanford Custom Version, 2nd Edition.
- Chemistry 31B: *Chemical Principles II: Reactivity & Energetics*. [Public syllabus](https://syllabus.stanford.edu/syllabus/downloadSyllabus?courseId=W18-CHEM-31B-01) prints Winter 2017 but an update date of 1/23/2018 and a W18 URL. It lists the same Tro text. These dates need explicit reconciliation, not silent correction.
- Chemistry 33: *Structure and Reactivity of Organic Molecules*, Summer 2024. The public Stanford Summer Session syllabus lists David R. Klein, *Organic Chemistry as a Second Language, First Semester Topics*.
- Economics 155: *Environmental Economics and Policy*, Winter Quarter 2019–2020. The public Goulder syllabus lists Callan, Scott J. and Janet M. Thomas, *Environmental Economics and Management*, sixth edition.

STATS366/256–BIOS221 names *Modern Statistics for Modern Biology*, but the indexed title phrase “Applied Statistics for Biology” is descriptive prose rather than an unambiguous formal course title. It is deferred rather than registering a potentially false course identity.

PHYSICS14N has a named quantum computing text but lacked a supported literal course title in the captured excerpt. PHYSICS451 had course identity but no captured book assignment. Neither is included. A Stanford-hosted BIOL7014 page explicitly identifies CSUH; former Berkeley ECON100B teaching and continuing-studies biology are also excluded from Stanford academic degree-course evidence.

## Verification

Validation used the current compiler without code changes:

```sh
.venv/bin/python scripts/stanford_public_readings.py \
  --indexed-observations data/expansion/stanford-science-indexed-readings-2026-10-01/indexed-observations.json \
  --output /tmp/topclass-stanford-science-kakK3LoN/compiled-dedup \
  --archive-output /tmp/topclass-stanford-science-kakK3LoN/archive-dedup \
  --archive-inventory stanford-science-course-archives-2026-10-01 \
  --cache /tmp/topclass-stanford-science-kakK3LoN/cache --offline
```

The command exits successfully. Scratch evidence and manifests are not canonical data until the integration step registers them. The raw observation hash is `7d5df20f30a7a8d363e6f6821cb38d09f8b6e498f43aba037c34939f960bc224`.
