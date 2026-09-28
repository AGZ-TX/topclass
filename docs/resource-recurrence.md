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

The consolidated material index contains 94,536 per-course status rows: 94,170 map identities plus the separate 366-row v0.4 baseline. It stores 11,200 course-material evidence records; 1,890 course rows contain specific resource evidence, and 5,169 contain material mentions or status evidence that are not a single identified resource. Status counts are 2,202 found, 42,035 searched with no named book evidence in the recorded scope, 1,882 checked public course-material pages with no named resource, 27,629 source-access-limited, 13,660 not researched, 6,879 ambiguous, 185 explicit no-textbook statements, and 64 v0.4 saved-reference rows. Read the per-institution status breakdown and status guide in the manifest before interpreting these counts. “Found” means a public source exposed a named item or materials statement; it does not mean the complete reading list was captured.

There are **888 repeated-resource candidate groups**: 886 span distinct university/course-code identities, while 2 represent the same course identity across saved catalog records. Examples include:

| Candidate | Distinct course identities | Match basis and limit |
|---|---:|---|
| iClicker 2 / iClicker | 27 | Checksum-valid ISBN 9781319644444; a course-response tool, so check item type/title before treating as one purchase. |
| Song of Solomon | 11 | Exact title only; some excerpts identify Toni Morrison, but normalized author/edition evidence is missing in some records. |
| Madame Bovary | 8 | Exact title only; author/edition identity is not established in every source. |
| New Testament | 8 | A broad primary-source title; translation/edition is not established. |
| Westworld | 8 | Exact title mentions; format and version may differ. |
| Hebrew Bible | 6 | Broad source collection; no specific edition is established. |
| Ramayana | 5 | Exact title mentions; translation/edition may differ. |
| The Reluctant Fundamentalist | 7 | Checksum-valid ISBN 9780156034029; source roles and course links remain separate. |
| Fun Home | 8 | Checksum-valid ISBN 9780618871711; compare edition and assignment evidence before acquisition merge. |

Title-only groups are discovery candidates, not verified book identities. ISBN matches are also candidates: a checksum validates the ISBN format, not the book title, author, edition, or item type. Required, optional, recommended, background, and unspecified roles stay on each source record. Generic phrases, unparsed multi-title fields, term-history examples, and inaccessible links do not become recurrence candidates. The index has zero processed-book knowledge records and zero knowledge-recurrence claims.

The 40 selected reading-map entries contain **zero repeated exact topic labels** under the strict normalization above. That is not evidence that course knowledge is non-overlapping: the labels may differ, and the source books have not been processed.

No source book has been processed into a knowledge corpus. Therefore the catalog cannot yet report concepts or methods repeatedly present across full texts. After sources are supplied and mapped, knowledge recurrence should be calculated from reviewed, source-anchored records and should retain each source/version, page or time anchor, and the distinction between source claims and synthesis.

The expansion ledger also distinguishes a named resource from a catalog statement about materials. A catalog description that says a reading list exists does not reveal the titles; a course-material page that requires login is an access gap; and a blank field does not mean no materials are used. The per-course status, checked source, evidence excerpt, and gap notes must be reviewed before selecting books or claiming a course's complete reading list.
