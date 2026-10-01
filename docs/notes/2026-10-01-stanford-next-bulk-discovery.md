# Stanford public academic bulk-source check

Checked 1 October 2026. The target is academic courses with documented learning materials. Catalog-only courses, repeated citations, repeated sections, and Continuing Studies are not additions to academic coverage.

## Official bookstore: native access stopped

The [official textbook selector](https://www.bkstr.com/stanfordstore/shop/textbooks-and-course-materials) is visible in the research browser. Its extracted page has empty JavaScript selectors, not course-linked book records. The first native request returned HTTP 403. Requests to this host stopped. No selector API, alternate route, sign-in, or challenge bypass was attempted.

## Historical syllabus exhibit: large inventory, restricted files

The [historical exhibit](https://exhibits.stanford.edu/syllabi) and its [About page](https://exhibits.stanford.edu/syllabi/about/about) returned native HTTP 200. The exhibit covers 2007–2016. Its year facets include 4,699 records for 2014 and 4,626 for 2013. These are syllabus records, not distinct usable courses.

The About page says most syllabi have Stanford-only access. Following the ordinary catalog link returned HTTP 200 with an access-challenge body rather than records. Collection stopped on that host. The inventory counts cannot be promoted to learning-material coverage.

## Central syllabus selector: public metadata works

The [Stanford Syllabus interface](https://syllabus.stanford.edu/syllabus/) returned native HTTP 200. Its advertised JavaScript bundle documents public selector routes:

- `/syllabus/getAllActiveTerms/`
- `/syllabus/getAllSubjects/`
- `/syllabus/searchCourses/{term}/{subject}/`

The actual term selector has 41 values from Fall 2016 to Fall 2026. The source separates `PUBLIC`, `INSTITUTION`, and `COURSE` syllabus visibility. Content was requested only after a selector row explicitly stated `PUBLIC` and `hasSyllabus: true`. Protected token and authentication routes were not used. The [official visibility policy](https://canvashelp.stanford.edu/hc/en-us/articles/360056258314-Course-syllabus-visibility) explains that public access is an instructor-selected setting.

A bounded native sample queried ten subjects in Fall 2016, Fall 2020, and Fall 2024: ENGLISH, PHIL, EDUC, ECON, EE, CHEM, BIO, ARTHIST, COMPLIT, and STATS. All 30 selector requests succeeded. They returned 1,368 rows, 22 book-unchecked public-syllabus rows, and 20 distinct primary syllabus-version identifiers. Cross-listed BIO 158/258 and CHEM 174/274 rows were not counted twice. This sample is not a university-wide denominator.

| Source term | Selector rows | Rows with an explicitly public syllabus |
|---|---:|---:|
| Fall 2016 | 520 | 14 |
| Fall 2020 | 417 | 7 |
| Fall 2024 | 431 | 1 |

Seven current-term subjects were checked separately: CS, HISTORY, ENGLISH, MATH, LAW, STATS, and PHIL. Their 515 rows yielded only two explicitly public syllabi: MATH 193 and LAW 7161. MATH 193's public content has no named book; problem sets are not book coverage.

An additional historical check of CS, HISTORY, LAW, and MATH found several public sources, including HISTORY 84N, HISTORY 260, HISTORY 288, LAW 2404, and MATH 131P in Fall 2016. Whole-subject responses with absent visibility fields remain unresolved; they do not establish absent readings or authorize content access.

The private checkpoint at `/tmp/topclass-stanford-next-bulk-7Zmmewz7` holds the 30 JSON selector responses and a URL/file/SHA-256 manifest. Public HTML captures have separate hashes and exact source selectors. They are research inputs, not accepted coverage. Raw public pages may contain Canvas download verifier parameters; do not publish those links as credentials or follow protected routes.

## Concrete public reading sources

Native public content supports these course-linked bibliographies:

- BIO 158, Developmental Neurobiology, Fall 2016: *Fundamental Neuroscience*, fourth edition; Squire, Berg, Bloom, du Lac, Ghosh, and Spitzer. The source calls the textbook readings recommended and optional. BIO 258 is a cross-listed graduate version, not a separate bibliography discovery.
- CHINA 371 / COMPLIT 371, Aesthetics, Politics, and Modernity: Critical Theory and China, Autumn 2016: required books include Walter Benjamin's *Illuminations*, Terry Eagleton's *Literary Theory: An Introduction*, the literal source title *The Ideology the Aesthetic*, and Cai Xiang's *Revolution and Its Narratives*. Preserve the source typo. Named chapter-container books are separate from the required-book list.
- EDUC 148, Ingles Personal: Coaching Everyday Community English: a suggested textbook is David M. Donahue and Star Plaxton-Moore's *The Student Companion to Community-Engaged Learning: What You Need to Know for Transformative Learning and Real Social Change*, Stylus Publishing, 2018, with source ISBNs 1620366517 and 9781620366516. The Fall 2020 selector points to content with April meeting dates; preserve the source-version conflict rather than assigning a false adoption date.
- EE 376C, Universal Information Processing, Fall 2024: nine named books appear under the Books heading, including *Elements of Information Theory*, *Prediction, Learning, and Games*, *Rate-Distortion Theory*, *Entropy and Information Theory*, *Large Deviations: Techniques and Applications*, *A Probabilistic Theory of Pattern Recognition*, *Information, Physics, and Computation*, *Ergodic theory*, and *Probability: Theory and Examples*. A conference article follows under the same heading; the heading alone must not turn it into a book. The list does not state required adoption.

Other public HTML responses often contain only attachment links. A public flag does not establish a matching book. EDUC 325A's public content links a file named for EDUC 220D; this is an identity conflict, not usable EDUC 325A coverage.

## Section-count review

The saved 165-group academic display includes 83 Stanford Law School groups. Six groups of matching Law titles retain multiple dotted section codes: 201, 203, 205, 207, 217, and 7821. There are 16 displayed section identities across these six underlying title groups. If official column headings confirm the suffixes as sections, collapsing them would remove ten inflated course counts while preserving all source codes and book evidence. This is a review finding, not an authorized rewrite of raw records.

## Scaling conclusion

No checked public source currently supplies thousands of Stanford academic course-to-book matches. The syllabus selector is a useful bounded discovery source, but most content is institution-only and the public sample contains many attachment-only or duplicate-version records. A broader accepted count requires actual public reading evidence, not multiplying these source versions or importing the restricted exhibit's inventory count.
