# Stanford public bulk-source discovery

Checked 1 October 2026. Public metadata only. No book files, credentials, private APIs, or access bypasses were used.

## Continuing Studies: working bulk source

The captured official [course-code list](https://continuingstudies.stanford.edu/courses/courses-by-course-code) exposes 163 accepted distinct public course identifiers in its HTML table. Its [robots file](https://continuingstudies.stanford.edu/robots.txt) advertises a [public sitemap](https://continuingstudies.stanford.edu/sitemap.xml). Initial shell discovery counts were preliminary; the final bounded parser and manifest supply the accepted denominator. Courses use public identifiers such as `20261_ARC-118`; collection follows actual linked URLs, not guessed subject codes or years.

Native HTML requests succeeded without login. The [Art and Archaeology of Persia](https://continuingstudies.stanford.edu/courses/detail/20261_ARC-118) page has a literal course code/title and an explicit textbook section with Michael Axworthy's *A History of Iran: Empire of the Mind*, marked Required, ISBN 978-0465098767.

This is Stanford Continuing Studies, an adult-learning, nondegree scope. It must remain separate from Stanford's undergraduate and graduate degree catalog. Its course identifier prefix supplies source-year provenance; no class times or term-planning data are collected. This source cannot resolve missing degree-program reading lists.

The new collector uses HTML bibliography fields, retains unparsed textbook entries as gaps, checks exact URL/header identity, limits responses and discovery volume, uses private hashed checkpoints, stops on denial/rate limits, and publishes only into new or empty snapshot directories. The final collection has 163 course identities, 60 book-covered identities, and 142 book mentions. It has no denial. Its final replay uses zero network calls.

Review corrected a discovery-route error before final publication: notify/wait-list links could sort ahead of their actual course-detail link. Four public notify pages were read in the provisional pass, produced no evidence, and were excluded. The final route whitelist permits only actual course-detail routes and official course category routes. Provisional artifacts remain in private scratch; the committed source outcomes describe only the final correct collection. No registration or account actions occurred.

The independent source-fidelity pass verified all 163 native cached body hashes, all source headers, and each of the 142 literal book citations against its exact source body. It rejected three italicized instructions that were not books, retained them as gaps, and removed the source label `(Choice)` from author fields without inferring a required role. Eleven targeted tests pass, including failing-first regressions for the parser findings, denial persistence, cache integrity, excluded routes, symlinks, overlap, and no-clobber output.

## SearchWorks reserves: scalable but access-limited

Stanford Libraries' [course reserves guide](https://library.stanford.edu/services/course-reserves) explicitly directs students to the public SearchWorks reserve browser. However, a native request to `https://searchworks.stanford.edu/reserves` returned HTTP 200 with a 325-byte “Request Rejected” body. HTTP success is not usable access. Collection stopped; alternative routes on that service were not attempted.

The Libraries' public [SearchWorks source repository](https://github.com/sul-dlss/SearchWorks) documents the useful architecture:

- `app/controllers/course_reserves_controller.rb` loads all active CourseReserve rows.
- `app/views/course_reserves/index.html.erb` renders every course's code, title, and instructors into one HTML table. Pagination is client-side.
- `config/routes.rb` creates course searches through `f[courses_folio_id_ssim][]`.
- `app/services/folio/courses.rb` imports literal FOLIO course codes, names, and source term dates. This is implementation documentation, not a publicly reachable FOLIO API.

If ordinary public access becomes available, one reserve-index page can discover the active course identifiers. Each publicly linked catalog result can then provide course-linked book holdings. Reserve ISBNs and editions must remain library candidates, not assigned editions. No credentials or private FOLIO endpoints should be used.

## Library guides: limited and stopped

The public Guides root returned HTTP 429 through the research browser. Requests to that host stopped. Indexed snippets show course-specific guides for PWR1SBB and PWR1EP with explicit book metadata, but librarian reference suggestions are not proof of required texts. General subject guides do not establish course links.

## Degree-course indexed leads

The following official indexed pages have explicit course-linked bibliographies. They are leads until captured, identity-checked, and registered by the indexed-source workflow. No native retries were made on the blocked Stanford course route.

| Course | Official indexed source | Evidence |
|---|---|---|
| CS144, Spring 2008 | https://www.scs.stanford.edu/08sp-cs144/ | Computer Networks: A Top-Down Approach, Kurose and Ross, fourth edition |
| PHIL151, Winter 2009 | https://cs.stanford.edu/~epacuit/classes/phil151winter09.html | Enderton; Smullyan; Ebbinghaus, Flum, Thomas |
| PHIL152/252, Spring 2009 | https://cs.stanford.edu/~epacuit/classes/phil152spr09.html | Enderton required; Franzen recommended; Boolos, Burgess, Jeffrey additional reading |
| PSYCH45, Spring 2020 | https://web.stanford.edu/class/psych45/syllabus/index.html | Gluck, Mercado, Myers, Learning and Memory, fourth edition, optional |
| PSYCH203, Spring 2003 | https://web.stanford.edu/class/psych203/ | Foundations of Vision |
| PSYCH201S, Summer 2016 | https://web.stanford.edu/class/psych201s/ | Lee and Wagenmakers, Bayesian Cognitive Modeling: A Practice Course |
| CME323, Spring 2016 | https://stanford.edu/~rezab/classes/cme323/S16/ | Parallel Algorithms required; five named optional texts |
| MATH145, Winter 2015 | https://math.stanford.edu/~vakil/15-145/ | Five named algebraic-geometry reference books |
| MATH145, Winter 2017 | https://math.stanford.edu/~vakil/17-145/ | Five named algebraic-geometry reference books |
| MATH216, 2005–06 | https://math.stanford.edu/~vakil/0506-216/ | Mumford, Hartshorne, Eisenbud, Atiyah and MacDonald, Weibel, Freyd |
| MATH205B, Winter 2008 | https://virtualmath1.stanford.edu/~andras/ | Reed and Simon, Functional Analysis, Methods of Mathematical Physics volume 1 |
| STATS200, Autumn 2016 | https://web.stanford.edu/class/stats200/ | Rice, third edition; DeGroot and Schervish, fourth edition; Wasserman |
| MS&E120, Autumn 2017 | https://web.stanford.edu/class/msande120/syllabus.pdf | Ross, A First Course in Probability, ninth edition, required |
| EE359, Winter 2020 | https://web.stanford.edu/class/ee359/pdfs/course_informationWIN20.pdf | Nine named reference books; library-reserve scope |

Unqualified dates inferred only from search publication timestamps, course URL numbers, or an instructor's later affiliation are not acceptable. A Stanford-hosted old Berkeley course page was excluded: institutional hosting alone does not establish Stanford course provenance.
