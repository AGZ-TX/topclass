# University catalog expansion

## Scope and record types

On 27 September 2026 the user expanded the map to every academic subject at the same 12 universities: Berkeley, Brown, Carnegie Mellon, Columbia, Cornell, Dartmouth, Harvard, MIT, Penn, Princeton, Stanford, and Yale. The original v0.4 dataset and C001-C366 identifiers remain unchanged.

The current snapshot contains 84,026 source course rows across 17 dataset pairs and 18 inventory files. Merging identical stable course keys across catalogs and term snapshots produces 82,453 map identities. These totals describe mixed catalogs, school catalogs, and term-specific sources; they are not a count of courses running in one term. The 366 v0.4 records remain a separate historical baseline.

- A **catalog entry** is an institution's description of a course. It does not prove a course is scheduled in a given term.
- A **term offering** is evidence that an institution scheduled a course for a named term. It is distinct from its lecture, lab, discussion, or section rows.
- An **elective relationship** belongs to a named degree program and requirement group. Courses without an official, program-specific requirement link remain unmapped; a course is not globally an elective.
- An **academic-area label** is a Topclass browsing category. A cross-cutting **expertise tag** helps find relevant courses across departments. Neither is a university-issued classification or proof of a course outcome.
- A **resource recurrence** groups bibliographic candidates while retaining every course-to-resource assignment. It does not establish that a source was read or its knowledge extracted.

## Imported source coverage

| University | Source course rows | Imported source scope and limits |
|---|---:|---|
| UC Berkeley | 10,797 | Undergraduate and graduate catalog views yielded the same course identities. Exact repeated rows were removed and both catalog URLs retained. Class Schedule terms are not imported. |
| Stanford | 15,911 | 2026-27 University Bulletin catalog entries. Active catalog presence does not establish current-year scheduling; ExploreCourses terms are not imported. |
| MIT | 6,004 | 2026-27 Bulletin subject listings. 3,706 list term labels and 2,298 are marked not offered in the catalog year. Section schedules are separate. |
| Carnegie Mellon | 6,203 | 4,051 undergraduate catalog records plus 2,152 graduate course identities from decentralized school lists and the public Fall 2026 Graduate schedule. Of the graduate identities, 533 unique exact code/title matches reuse undergraduate course keys, 83 code/title conflicts remain separate for review, and 1,536 have no undergraduate code match. Fall 2026 contributes 1,669 term rows. Some graduate school lists are not year-stamped; Spring 2027 was not in the public schedule options. Physics’s separate graduate list is historical and excluded; class detail pages were not fetched. |
| Cornell | 4,454 | Fall 2026 Class Roster across 176 subjects. This is a term snapshot, not the full annual catalog; 43 roster entries lack descriptions. |
| University of Pennsylvania | 13,200 | Official 2026-27 course catalog across 243 subject pages. 5,799 have term labels; the other 7,401 do not state a term and are not treated as not offered. |
| Yale | 6,084 | Yale College, GSAS, and School of Nursing listings (4,050), plus 2,034 public professional-school records across 11 school scopes. Law and Jackson are term listings; some title-only Divinity references and 120 exact-code/title overlaps with the earlier catalog remain visibly scoped. |
| Harvard | 8,753 | Unique code/title/description rows from 13,874 public course-search entries spanning Fall 2026, Spring 2027, and Summer 2026/2027 across 12 school codes. Syllabus Explorer returned HTTP 401 without authentication. |
| Columbia | 3,567 | Columbia Engineering Bulletin (937), public Columbia College/General Studies pages (2,513), and GSAPP Fall 2026 course identities (117). The additional FAS capture spans 157 linked pages and 8,044 raw blocks; its GSAPP section facts remain term-specific. Other school catalogs or schedules are blocked, internal, title-only, or not year-scoped as detailed in the manifest. Registrar course/textbook feeds have redistribution restrictions and were not copied. |
| Brown | 2,754 | Courses @ Brown Any Term across Fall 2026, Spring 2027, and Winter 2027; 10,614 section rows collapse to course identities. The annual Bulletin course index was under construction; 97 of 113 roster subjects were present in this snapshot. |
| Dartmouth | 6,248 | ORC undergraduate/graduate pages (4,781), Fall 2026 schedule codes (1,321), Tuck MBA core and representative elective cards (115), and Geisel MD curriculum codes (31). Matching identities across sources merge to 5,208 map rows. Tuck's elective cards are representative, not a complete schedule; Geisel's OASIS details require access. |
| Princeton | 51 | Fall 2026 Computer Science offerings only. The full Undergraduate Announcement and Graduate School catalog were not imported; the registrar search is JavaScript-driven and the syllabus library requires a Princeton NetID. A browser-to-local data export was blocked by browser safety controls, so the export was not retried through another path. |
| **Total** | **84,026** | **12 universities represented; not a complete university-wide catalog for every school.** |

The official sources are linked from each course record and the import manifests under data/expansion. Examples include [Berkeley's course catalog](https://undergraduate.catalog.berkeley.edu/courses), [Brown Courses @ Brown](https://cab.brown.edu/), [Cornell's Class Roster](https://classes.cornell.edu/), [Harvard public course search](https://my.harvard.edu/?app_id=102&public=true&type=getdata), [Penn's course catalog](https://catalog.upenn.edu/courses/), and [Princeton's 2026-27 Undergraduate Announcement](https://ua.princeton.edu/).

The all-12 request is represented in the inventory, but coverage remains partial where a source is school-specific, term-specific, incomplete, or inaccessible. In particular, Columbia covers Engineering only; Princeton covers CS only; Yale excludes other professional schools; and Cornell, Brown, Harvard, and Dartmouth snapshots have the limits listed above. Do not describe this snapshot as all courses offered across all schools at all 12 universities.

## Academic and expertise labels

Each imported course has a primary academic-area candidate and may have several cross-cutting expertise tags. The taxonomy has 21 broad academic-area categories plus an explicit unmapped bucket, and the 14 expertise domains already used in the project. Classification evidence stores source department/school labels, matched terms, and the fields used. The rules do not infer learning outcomes from titles.

The current taxonomy version is 1.2. Verification covers all 84,026 source rows. There are 1,903 rows marked for review, including title-only references, unmatched subjects, uncertain cross-catalog matches, and parser review cases. This review count is over source rows, so the same underlying course can appear in more than one source view. Course filters and exports are available through scripts/course_map.py; supported filters include university, academic area, expertise, term, material status, resource, and keyword.

## Course materials and repeated resources

The consolidated per-course evidence index is data/expansion/course-materials-2026-27/course-materials.json.xz. It carries an explicit research status, source links, named materials when found, and unresolved gaps for each mapped course identity. It is not a section-by-section adoption ledger and does not assume every section shares one reading list. Blank catalog fields and failed or restricted lookups are not converted into “no textbook.” The status counts and compressed-data hash are in that directory's manifest. The course-map utility can also filter by materials status or a book/resource title, citation, author, edition, or ISBN.

For Cornell, the public Fall 2026 Store selector exposed 16,308 section options for the 4,454 roster identities. A previously cached AAS 2620 lookup identifies three required books; a cached CS 1110 `items:null` response is ambiguous. The full-inventory adoption-item request then stopped with HTTP 400, “Script Execution Usage Limit Exceeded,” before any batch returned item records; those gaps are recorded on the affected course rows, with no retry. Columbia’s added College/General Studies descriptions have their own per-course scan; GSAPP’s title-only section list has no descriptions and remains unresearched for materials.

Repeated book or resource candidates are grouped by validated ISBN or normalized title/author/edition evidence. Candidate groups preserve the separate course links, assignment roles, editions, source URLs, and excerpts. Course identities use university plus the primary course code, so repeated mentions from two saved catalog versions of the same course are reported separately from cross-course recurrence. ISBN checks validate number format only; they do not prove title, author, or edition identity. Compound or unparsed reading-list text stays in the course record and is excluded from resource recurrence until it can be separated reliably.

No book or lecture corpus has been processed into knowledge records. Therefore the project can report repeated material mentions, but cannot claim that concepts or methods recur in books that have not been read, or that an agent has used them. See [resource overlap and recurrence](resource-recurrence.md) for the evidence boundaries.

## Reproduce and verify

~~~sh
python3 scripts/verify_expansion.py
python3 scripts/course_map.py --institution Massachusetts --expertise ai-data --format csv --out /tmp/mit-ai.csv
python3 scripts/course_map.py --resource "The Color of Money" --format json --out /tmp/color-of-money-courses.json
python3 scripts/materials_ledger.py --out /tmp/course-materials-snapshot
python3 scripts/catalog.py verify
python3 scripts/catalog.py recurrence
python3 -m unittest discover -s tests -v
~~~
