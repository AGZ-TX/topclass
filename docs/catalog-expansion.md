# University catalog expansion

## Scope and record types

On 27 September 2026 the user expanded the map to every academic subject at the same 12 universities: Berkeley, Brown, Carnegie Mellon, Columbia, Cornell, Dartmouth, Harvard, MIT, Penn, Princeton, Stanford, and Yale. The original v0.4 dataset and C001-C366 identifiers remain unchanged.

The current registered inventory contains 102,811 source course rows across 31 dataset pairs and 32 course inventory files. This includes the earlier 100,714-row snapshot, 1,818 historical source identities, and 279 broader Stanford source identities added on 1 October 2026. Stanford's latest additions include historical and undated academic identities and a separate nondegree scope. These rows are not courses confirmed to run in 2026–27. The 366 v0.4 records remain a separate historical baseline.

The earlier snapshot contains 100,714 source rows across 24 dataset pairs and 25 inventory files. Merging its stable course keys produces 94,657 map identities. Its sources comprise 100,179 year-labelled catalog, offering, and program-curriculum rows; 487 additional Fall 2026 Princeton eCampus bookstore identities whose Registrar status is unverified; and 48 undated Weill Cornell PHS catalog records. The table below preserves these earlier counts and scopes; it excludes all later source inventories.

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
| Cornell University, Ithaca and Cornell Tech | 17,707 | Official 2026–27 University Catalog Course Descriptions across 196 subject pages (13,253 identities) plus the Fall 2026 Class Roster (4,454 identities). Every roster key overlaps the annual catalog; 8,799 annual-only keys remain distinct catalog entries without a term offering. Weill Cornell Medicine is outside this catalog and has separate scoped sources below. |
| University of Pennsylvania | 13,200 | Official 2026-27 course catalog across 243 subject pages. 5,799 have term labels; the other 7,401 do not state a term and are not treated as not offered. |
| Yale | 6,084 | Yale College, GSAS, and School of Nursing listings (4,050), plus 2,034 public professional-school records across 11 school scopes. Law and Jackson are term listings; some title-only Divinity references and 120 exact-code/title overlaps with the earlier catalog remain visibly scoped. |
| Harvard | 8,753 | Unique code/title/description rows from 13,874 public course-search entries spanning Fall 2026, Spring 2027, and Summer 2026/2027 across 12 school codes. Syllabus Explorer returned HTTP 401 without authentication. |
| Columbia | 3,650 | Columbia Engineering Bulletin (937), public Columbia College/General Studies pages (2,513), GSAPP Fall 2026 identities (117), and 83 public SIPA/Journalism rows (81 new stable keys; 54 term facts). The FAS capture spans 157 linked pages and 8,044 raw blocks. SIPA excerpts are partial and Journalism rows are only Fall cross-registration availability. Other schools remain blocked, internal, title-only, or unversioned as detailed in the manifests. Registrar feeds with redistribution restrictions were not copied. |
| Brown | 2,754 | Courses @ Brown Any Term across Fall 2026, Spring 2027, and Winter 2027; 10,614 section rows collapse to course identities. The annual Bulletin course index was under construction; 97 of 113 roster subjects were present in this snapshot. |
| Dartmouth | 6,248 | ORC undergraduate/graduate pages (4,781), Fall 2026 schedule codes (1,321), Tuck MBA core and representative elective cards (115), and Geisel MD curriculum codes (31). Matching identities across sources merge to 5,208 map rows. Tuck's elective cards are representative, not a complete schedule; Geisel's OASIS details require access. |
| Princeton | 2,858 | 1,557 exact code/title identities from 95 official 2026–27 Undergraduate Announcement field pages, 1,250 permanent graduate identities from 69 Graduate School pages, and 51 Fall 2026 CS schedule rows. Annual catalogs do not establish scheduled sections. Seven COS 597 code/title conflicts remain separate for review; the Registrar schedule API requires OAuth. |
| Princeton eCampus supplement | 487 | Fall 2026 bookstore-listed course-code/title identities absent from the official annual course map. Included as term-only rows with Registrar status unverified and classifications left unmapped. |
| Weill Cornell Medicine supplements | 58 | 48 public Population Health Sciences catalog identities (47 codes, one code with two title variants); the page exposes program and season filters but no academic-year label. Ten coded required PA clinical-year rotations come from the [2026–27 clinical guide](https://teach.weill.cornell.edu/sites/default/files/2026-01/2026.01.09%202027%20Clinical%20Year%20Guidelines%20-%20FINAL_0.pdf); five elective rotation slots are unnamed and stored as program requirements, not course rows. The unified WCM catalog is login-gated. |
| **Total** | **100,714** | **12 universities represented; 100,179 year-labelled catalog/offering/program rows, 487 Princeton bookstore-only term identities, and 48 undated PHS catalog supplements. This is not a complete university-wide catalog for every school.** |

The official sources are linked from each course record and the import manifests under data/expansion. Examples include [Berkeley's course catalog](https://undergraduate.catalog.berkeley.edu/courses), [Brown Courses @ Brown](https://cab.brown.edu/), [Cornell's 2026–27 course descriptions](https://courses.cornell.edu/courses/), [WCM Population Health Sciences course catalog](https://phs.weill.cornell.edu/education/course-catalog), [Harvard public course search](https://my.harvard.edu/?app_id=102&public=true&type=getdata), [Penn's course catalog](https://catalog.upenn.edu/courses/), and [Princeton's Registrar catalogs](https://registrar.princeton.edu/catalogs).

The all-12 request is represented in the inventory, but coverage remains partial where a source is school-specific, term-specific, incomplete, undated, or inaccessible. Princeton annual catalogs are broader than the available term schedule; Columbia SIPA and Journalism sources are partial; Yale still excludes several professional schools; WCM’s unified course catalog requires a login; and Brown, Harvard, Dartmouth, and CMU retain the limits listed above. Do not describe this snapshot as every course offered across all schools at all 12 universities.

## Additional source inventories, 1 October 2026

The first three collections preserve official source identities that do not have a supported join to an existing saved catalog identity. The broader Stanford pass adds three further indexed academic inventories and a distinct nondegree inventory. Each has a separate classification index. They add course evidence, not term schedules or current book-adoption claims.

| Collection | Source rows | Date and access limits |
|---|---:|---|
| `mit-ocw-course-archives-2026-10-01` | 1,781 | Historical MIT OpenCourseWare identities. Printed course-header dates take precedence over dates in URLs. A historical reading list does not prove a current offering or current book adoption. |
| `stanford-public-course-archives-2026-10-01` | 16 | Historical official Stanford identities supported by indexed excerpts only. The live source returned HTTP 403. Live content, current offerings, and current adoption remain unverified. |
| `columbia-public-course-archives-2026-10-01` | 21 | Literal public Mechanical Engineering syllabus identities. An individual syllabus uses its explicitly stated date or `undated`. The separate compilation year is 2025–2026; it is not an inferred course date or adoption year. |
| **Historical additions** | **1,818** | **Preserved separately from the earlier catalog and offering snapshot.** |
| `stanford-humanities-course-archives-2026-10-01` | 8 | Literal historical humanities and philosophy bibliographies; indexed-only, live access unverified. |
| `stanford-law-course-archives-2026-10-01` | 87 | Historical textbook-list identities with literal Stanford Law School context and native course codes; indexed-only, live access unverified. |
| `stanford-stem-course-archives-2026-10-01` | 21 | Dated and explicit undated indexed STEM identities. Twelve other sources match existing catalog identities and add no inventory rows. |
| `stanford-continuing-courses-2026-10-01` | 163 | Public Continuing Studies nondegree identities. Native metadata inspected; kept separate from degree-program coverage. |
| **Broader Stanford additions** | **279** | **Source identities, not distinct current academic courses.** |
| **Combined registered source rows** | **102,811** | **31 dataset pairs and 32 inventory files.** |

Source rows can overlap across versions and do not equal unique course identities. The collection date, 1 October 2026, also does not establish when a course ran. Exact course codes, titles, source dates, URLs, and access limits remain in the source inventories.

## Academic and expertise labels

Each imported course has academic-area candidates and may have several cross-cutting specialty tags. Taxonomy 2.0 has 21 broad areas plus an explicit unmapped bucket, and 37 specialties. Classification evidence stores official labels, matched fields and phrases, and source fingerprints. Equal-strength primary conflicts remain unresolved rather than being decided alphabetically. These rules do not establish learning outcomes. The 487 Princeton eCampus-only rows have no verified Registrar department/course descriptions, so they remain unmapped and flagged for review.

The current verifier passes all 102,811 source rows under taxonomy 2.0 and rules-v2. It reports 18,762 source rows marked for review across the mixed current-catalog, historical, undated, and nondegree scopes. The earlier 100,714-row snapshot had 17,599 review rows. These flags include description-only classifications, conflicting primary subjects, and source/parser gaps; they are not a measured error count. All additions have separate classification indexes. A course can occur in several source views, and merged views can add further review flags. Source-bound reviews, sampling, and evaluation are described in [the education map](education-map.md). Course filters and exports remain available through scripts/course_map.py.

## Course materials and repeated resources

The consolidated per-course evidence index is data/expansion/course-materials-2026-27/course-materials.json.xz. It carries an explicit research status, source links, named materials when found, and unresolved gaps for each mapped course identity. It is not a section-by-section adoption ledger and does not assume every section shares one reading list. Blank catalog fields and failed or restricted lookups are not converted into “no textbook.” The status counts and compressed-data hash are in that directory's manifest. The course-map utility can also filter by materials status or a book/resource title, citation, author, edition, or ISBN.

For Cornell, the public Fall 2026 Store selector returned course-section options for all 16,308 roster section IDs in 816 paced batches. It exposed 3,219 section-item records (3,209 books and 10 other materials) across 1,142 of 4,454 roster course identities. The remaining 3,312 course rows are ambiguous because Store item lists were null or not identifiable; this is not a no-textbook finding. Eight thousand seven hundred ninety-nine annual-only Cornell catalog identities have no Store or syllabus lookup. For Brown, the Fall 2026 Bookstore search returned 1,291 materials records across 392 course identities, while 1,636 roster sections were not exposed by the Store selector and 1,446 identities also offer other terms not queried. The PHS supplement, SIPA excerpts, Journalism cross-registration rows, and PA rotation guide have the narrower material scopes in their source manifests; catalog titles are not treated as book lists.

An additional capture from the [Cornell University Library public course-reserves selector](https://www.library.cornell.edu/study/course-reserves/) checked all 378 reserve lists shown for Fall 2026. Exact subject/course-number matching linked 376 selector rows to 346 catalog course identities (385 links after explicit cross-list codes are retained); two unnumbered reserve entries remain unlinked. The capture contains 2,965 reserve items: 1,822 with the Library's `Book` format, 461 `BookChapter` items, and 682 articles, videos, DVDs, audio, or custom-print items. Fourteen selector rows have item totals that differ from the individual item response; the selector summary totals 2,944 items while the returned records total 2,965. Both counts and the affected course rows are preserved for review. These are instructor-selected reserve materials, not a complete reading list or proof of required/optional status. Electronic materials may require course or Cornell account access. The full source ledger is `data/expansion/cornell-library-reserves-2026-27/`.

For Harvard, a 28 September 2026 route audit sampled one public my.Harvard course detail page from each of 11 school codes. The pages exposed Coop and Syllabus links, but the unauthenticated Coop finder returned HTTP 403/robots denial, Syllabus Explorer's existing content API returned HTTP 401, and course websites led to Canvas or another login. No new course-material citations were obtained; these failures remain access limits, not no-book findings. The exact route evidence is saved in `data/expansion/harvard-materials-2026-27/source-route-audit.json` and its manifest.

Penn and Yale's official bookstores both document course-level textbook finders, but the respective public finder routes returned HTTP 403 during one access check. No term/course queries were made and no course-level material status was changed; these are saved as route-access outcomes only in `data/expansion/penn-yale-bookstore-access-2026-27/`.

Stanford's Fall 2026 public syllabus archive was queried for 148 of its 336 subjects before the endpoint returned HTTP 503; its 1,942 course rows expose one `PUBLIC` syllabus flag, but no syllabus content was opened. Berkeley's current bookstore request timed out, two saved section lookups were “course not located,” and reserve links require bCourses/CalNet. The 1,944 Stanford/Berkeley term rows are kept in a separate access-evidence ledger; they add no named materials or no-book claims. See `data/expansion/stanford-berkeley-course-materials-2026-27/`.

Princeton's public [eCampus bookstore selector](https://princeton.ecampus.com/shop-by-course) exposed 1,517 Fall 2026 section IDs across 1,306 course numbers. Its batched result pages returned 1,249 coursebook cards, linked to 420 registered catalog identities; 487 additional code/title identities absent from the annual catalog are now preserved in a separate term-only course-map pair, with 188 showing book cards. They are marked bookstore-listed/Registrar-unverified, with academic area and expertise left unmapped. Seven ambiguous COS 597 code/title matches remain excluded. The ledger records 1,014 sections with no eCampus book cards as bookstore-specific no-hits; this does not establish that the classes use no readings, reserves, or Canvas materials. Spring materials and NetID-protected syllabi were not included. See `data/expansion/princeton-materials-2026-27/` and `data/expansion/princeton-fall-2026-ecampus-term-only/`.

Brown's extra official-store check found only its Fall 2026 term selector; 1,446 Winter/Spring identities across 1,449 course-term offerings remain unqueried and are marked access-limited. A separate public Brown CS course-site pass captured 66 material links for 10 courses, including six course-book links that deduplicate to five candidate books. Columbia's supplemental public-source ledger captures 237 resource links for 91 course identities, of which 103 are recurrence-eligible candidates; it keeps Spring 2022 BIOL evidence separate from current Fall 2026 GSAPP syllabi. CourseWorks/bookstore access gaps and partial school pages remain explicit. See `data/expansion/brown-additional-terms-materials-2026-27/` and `data/expansion/columbia-supplemental-materials-2026-27/`.

Dartmouth's combined materials ledger covers its 5,208 mapped identities. The Fall 2026 timetable returned 207 named material records for 110 course keys; 806 otherwise listed timetable fields were blank and remain “no public material listed,” not no-reading claims. The same ledger carries 28 named works from two public HUM 1/2 term reading lists, previous ORC citations, Tuck detail checks, and Geisel access gaps. See `data/expansion/dartmouth-materials-2026-27/` for per-source counts and statuses.

MIT's Fall 2026 Online Subject Listing was checked across all 48 official department pages and exact-code joined 3,168 entries to the catalog; the MIT textbook popup for 15.269 listed seven items (three required and four unspecified), while 1,110 other entries stated only “No textbook information available.” That wording remains an information gap, not a no-books result. A separate MIT OCW ledger records 44 historical resources and 56 mentions for 21L.017, As Taught In Spring 2008; these are not current adoptions. CMU's bookstore route returned HTTP 403, and prior public course-site checks retain their rate-limit stop and unvisited pages. See `data/expansion/mit-cmu-materials-2026-27/`.

### Initial public reading sample, 1 October 2026

The bounded supplement at `data/expansion/reading-enrichment-2026-10-01/` adds 103 book mentions to 31 existing course keys. It researches the same 12 universities and several fields without collecting term schedules or adding courses. Degree requirements remain useful course-selection context, not a dependency on a complete graduation plan.

| University | Linked courses | Added book mentions | Unlinked reading sources |
|---|---:|---:|---:|
| Berkeley | 3 | 5 | 0 |
| Brown | 3 | 13 | 0 |
| Carnegie Mellon | 2 | 4 | 1 |
| Columbia | 3 | 3 | 0 |
| Cornell | 3 | 10 | 0 |
| Dartmouth | 3 | 13 | 0 |
| Harvard | 3 | 3 | 0 |
| MIT | 3 | 16 | 0 |
| Penn | 3 | 3 | 0 |
| Princeton | 3 | 20 | 0 |
| Stanford | 2 | 13 | 1 |
| Yale | 0 | 0 | 3 |
| Total | 31 | 103 | 5 |

Each course link is checked against a registered raw course identity. Exact citations, reading roles, source years, title differences, and unknown metadata remain visible. Examples include [MIT's 2021 Game Theory reading list](https://ocw.mit.edu/courses/17-810-game-theory-spring-2021/pages/syllabus/), [Dartmouth's 2023 quantitative sociology syllabus](https://sociology.dartmouth.edu/sites/sociology/files/department_sociology/wysiwyg/socy_54_syllabus_fall_23.pdf), and [Berkeley's 2020 linear algebra course page](https://math.berkeley.edu/~ribet/110/). These versions are reading candidates, not current section adoptions. Brown's quantum-optics citations came from an indexed official syllabus; its live endpoint later required SSO, which remains an access gap.

The five unlinked sources preserve 20 book mentions but do not change course coverage. Yale's historical Open Yale Courses codes lack a verified match to the saved current codes: the official renumbering PDF returned HTTP 404. The two other unlinked sources identify course codes but omit actual course titles. No uncertain match is forced to meet a school quota.

The combined materials index gains 101 course-to-book candidate links, 99 bibliographic identity candidates, and 26 course identities with their first named-book evidence. The expansion-only count gains 27 such course identities; one already had baseline book evidence. All earlier course keys and material records remain preserved. The [enrichment guide](reading-enrichment.md) gives the offline reproduction steps and limits.

### Bulk public reading collection, 1 October 2026

The later [bulk pass](bulk-readings.md) inspects all selected MIT OCW HTML candidates, every registered CMU reserve prefix, all saved Dartmouth materials fields, and all registered Harvard subject-prefix reserve queries. It adds no catalog courses or term schedules. The current saved map has 16,798 book mentions at 3,302 course keys, compared with 8,310 mentions at 2,311 keys before the bulk pass. All 95,023 course keys and 18,073 earlier material dictionaries remain preserved.

MIT now has 3,967 saved book mentions at 456 keys; Harvard has 4,662 at 552 keys. CMU has 116 at 66 keys, and Dartmouth has 192 at 93 keys. These totals include earlier evidence and historical sources; they are not unique books or complete current reading lists. Library ISBNs remain holding candidates, not assigned editions. Berkeley, Columbia, Penn, Stanford, and Yale still have major public-source gaps. The [progress table](status.md#course-materials-and-overlap) shows all 12 universities; `reading_coverage.py --by-code-prefix` exposes saved prefix coverage without inventing department denominators.

Repeated book or resource candidates are grouped by validated ISBN or normalized title/author/edition evidence. Candidate groups preserve the separate course links, assignment roles, editions, source URLs, and excerpts. Course identities use university plus the primary course code, so repeated mentions from two saved catalog versions of the same course are reported separately from cross-course recurrence. ISBN checks validate number format only; they do not prove title, author, or edition identity. Compound or unparsed reading-list text stays in the course record and is excluded from resource recurrence until it can be separated reliably.

No book or lecture corpus has been processed into knowledge records. Therefore the project can report repeated material mentions, but cannot claim that concepts or methods recur in books that have not been read, or that an agent has used them. See [resource overlap and recurrence](resource-recurrence.md) for the evidence boundaries.

## Reproduce and verify

~~~sh
python3 scripts/verify_expansion.py
python3 scripts/reading_enrichment.py verify
python3 scripts/course_map.py --institution Massachusetts --expertise ai-data --format csv --out /tmp/mit-ai.csv
python3 scripts/course_map.py --resource "The Color of Money" --format json --out /tmp/color-of-money-courses.json
python3 scripts/materials_ledger.py --out /tmp/course-materials-snapshot
python3 scripts/catalog.py verify
python3 scripts/catalog.py recurrence
python3 -m unittest discover -s scripts/tests -v
~~~
