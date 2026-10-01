# Resource overlap and recurrence

`python3 scripts/catalog.py recurrence` reports repeated work-level links and exact repeated reading-map topic labels from the saved v0.4 evidence.

The 2026-27 expansion has a consolidated per-course evidence ledger at data/expansion/course-materials-2026-27/course-materials.json.xz. Its manifest provides status counts, source hash, resource-evidence counts, and the meaning of each status. The ledger includes the mapped catalog identities and separately keyed v0.4 rows. It preserves course links and assignment roles even when a recurring-resource candidate group is present.

The expansion separates cross-course recurrence from repeated mentions tied to the same university/course code across saved catalog records. Compare the group’s identity scope, authors, editions, ISBN evidence, and course links before treating it as one acquisition.

## How to read the report

- A **reference record** is one bibliography relationship. It is not automatically a required purchase, a unique edition, or proof the material was read.
- A **distinct course record** is a different stable catalog row linked to the work. Repeated rows inside one course are surfaced as same-course overlap candidates, not silently deleted.
- A **work ID** groups records believed to refer to the same intellectual work. Edition strings and each original assignment relationship remain separate. A title match alone does not prove edition identity.
- A shared checksum-valid ISBN is reported as a deduplication candidate. It still needs bibliographic verification; a checksum validates the number's format, not the book's identity.
- A generic statement such as “assigned readings include” or a subject-area mention such as “case studies” is retained as course evidence but is not a book/resource identity. Compound unparsed reading lists remain visible in the course row and are excluded from overlap counts.
- Assignment categories remain visible so required, optional, supplementary, and background mentions are not conflated.
- Repeated reading-topic labels are matched exactly after case and whitespace normalization. Similar but differently worded topics are not merged.

## Current evidence limits

The v0.4 catalog has 196 course-to-reference records grouped into 180 work IDs. Repeated work links are evidence of recurring bibliography mentions, not evidence that any book was acquired, read, or used by an agent. A repeated topic label in the 40 selected reading mappings likewise does not establish that the underlying knowledge was extracted.

## v0.4 findings

The report finds **12 work groups mentioned in at least two reference records**. Ten recur across distinct course identities; two recur within one course identity.

| Work | Reference records | Distinct courses | Schools | Reading-list interpretation |
|---|---:|---:|---:|---|
| The C Programming Language | 4 | 4 | 4 | Brown, Carnegie Mellon, MIT, Yale |
| Computer Systems: A Programmer's Perspective | 3 | 3 | 3 | Brown, Carnegie Mellon, Cornell |
| The Practice of Programming | 3 | 3 | 2 | Princeton and Yale |
| A Data-Centric Introduction to Computing | 2 | 2 | 1 | Two Brown courses |
| A Tour of C++ | 2 | 2 | 2 | Columbia and Cornell |
| An Introduction to the Mechanics of Solids | 2 | 2 | 1 | Two MIT courses; different cited years/editions |
| Beginning Linux Programming | 2 | 2 | 2 | Dartmouth and Yale |
| Discrete Mathematics and Its Applications | 2 | 2 | 2 | Brown and Dartmouth |
| JavaScript: The Definitive Guide | 2 | 2 | 2 | Princeton and Stanford; different editions |
| Mathematics for Computer Science | 2 | 2 | 2 | Dartmouth and MIT; different revisions |
| Database System Concepts | 2 | 1 | 1 | One CMU course code across two catalog records/terms |
| Manufacturing Engineering and Technology | 2 | 1 | 1 | Same MIT 2.008 offering has conflicting edition metadata; review before deduplication |

Two exact ISBN matches are good acquisition-deduplication candidates: `B041`/`B123` for *The C Programming Language* (both resolve to ISBN 9780131103627) and `B018`/`B136` for *Database System Concepts* (ISBN 9780078022159). The original rows, course links, assignment roles, terms, and editions remain separate in the report.

## 2026-27 expansion findings

The consolidated material index contains **95,023** per-course status rows: 94,657 searchable map identities plus the separate 366-row v0.4 baseline. It stores **18,073** course-material evidence records; 2,608 course rows contain specific resource evidence, and 6,344 contain material mentions or status evidence that are not a single identified resource. Current statuses are 2,894 found, 38,868 searched with no named book evidence in the recorded scope, 2,440 checked public course-material sources with no named resource, 31,131 source-access-limited, 12,783 not researched, 6,652 ambiguous, 191 explicit no-textbook statements, and 64 v0.4 saved-reference rows. “Found” means a public source exposed a named item or materials statement; it does not mean the complete reading list was captured. Earlier source statuses remain separate evidence when a new source changes the current status.

Across the 2026-27 expansion, the index has **8,123 source-labeled book evidence rows**, deduplicating to **7,058 course-to-book candidate links** and **5,274 bibliographic identity candidates across 2,247 course identities**. Including the v0.4 baseline, those figures are 8,310 evidence rows, 7,242 course links, 5,452 identity candidates, and 2,302 course identities. The expansion includes **942** repeated book-candidate groups across distinct course identities; the combined index has **946**. Across all resource types, there are **1,072** repeated-resource candidate groups: 1,069 across distinct course identities and 3 repeated within one course identity across saved records.

The follow-up [1 October reading-enrichment pass](reading-enrichment.md) adds 295 source book mentions at 123 additional course keys, plus one online guide. Compared with the initial 103-mention supplement, the combined snapshot gains 294 course-to-book candidate links, 276 bibliographic identity candidates, and 122 grouped course identities with their first named-book evidence. Fifteen sources remain unlinked and excluded from these totals. These are evidence candidates, not independently verified unique books or current editions. Historical reading lists keep their dates and do not establish current adoption. All 17,777 earlier material dictionaries remain preserved. The new [reading-coverage report](reading-enrichment.md#check-reading-coverage) separates source inspection from book mentions and catalog scope.

Current examples of repeated book candidates include:

| Candidate | Distinct course identities | Match basis and limit |
|---|---:|---|
| *A Pocket Style Manual* | 61 | Normalized title, author, and 10th-edition evidence; compare source roles and ISBN details before acquisition merging. |
| iClicker 2 / iClicker | 27 | Checksum-valid ISBN 9781319644444; course-response system, not necessarily a book purchase. |
| *Fun Home* | 8 | Checksum-valid ISBN 9780618871711; course roles and versions remain on individual source records. |
| *The Reluctant Fundamentalist* | 7 | Checksum-valid ISBN 9780156034029; assignment roles and course links remain separate. |

Identity candidates use a checksum-valid ISBN or normalized title/author/edition; title-only candidates remain visibly uncertain. A checksum validates the ISBN format, not the book title, author, edition, or item type. Required, optional, recommended, background, reserve, and unspecified roles stay on each source record. Repeated citations show repeated mentions, not that a book was read or used. The index has zero processed-book knowledge records and zero knowledge-recurrence claims.

The 40 selected reading-map entries contain **zero repeated exact topic labels** under the strict normalization above. That is not evidence that course knowledge is non-overlapping: the labels may differ, and the source books have not been processed.

No source book has been processed into a knowledge corpus. Therefore the catalog cannot yet report concepts or methods repeatedly present across full texts. After sources are supplied and mapped, knowledge recurrence should be calculated from reviewed, source-anchored records and should retain each source/version, page or time anchor, and the distinction between source claims and synthesis.

The expansion ledger also distinguishes a named resource from a catalog statement about materials. A catalog description that says a reading list exists does not reveal the titles; a course-material page that requires login is an access gap; and a blank field does not mean no materials are used. The per-course status, checked source, evidence excerpt, and gap notes must be reviewed before selecting books or claiming a course's complete reading list.
