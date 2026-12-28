# Interactive reading-map preview

## Goal

Provide an understandable clickable bubble map through a temporary Cloudflare site. Browse universities, candidate academic fields, course groups, and documented books. Show coverage and source limits without suggesting that books have been read or knowledge extracted.

## Plan

- [x] Export compact public metadata from the saved covered hierarchy and taxonomy.
- [x] Build a responsive university → field → course → books explorer with search, breadcrumbs, and pagination.
- [x] Verify data conservation, source safety, desktop and mobile interaction, and error states.
- [x] Serve only generated preview files through a Cloudflare Quick Tunnel.
- [x] Replace code-first course bubbles with readable course names.
- [x] Repair field classification using source context, preserve genuine uncertainty, and rebuild derived maps.
- [ ] Verify classification quality, conserved evidence, and the revised public explorer.

## Scope

The preview excludes unmatched and explicitly nondegree courses, following the canonical covered map. Field labels come from saved classifications, not newly inferred book knowledge. Missing fields and classification review stay visible. Users supply books; no books or corpus have been processed.

Only generated public reading metadata is exposed. The temporary server does not serve the repository, credentials, local source caches, database, or private scratch files. Cloudflare Quick Tunnels have temporary URLs and remain available only while their processes run. No named tunnel, domain, or Cloudflare account settings are changed. Later Jev processing uses the user's separate authorization for public course metadata and a $4 total maximum.

## Current work

Data export and UI implementation used separate file ownership. The exported manifest and 12 detail files conserve all 4,940 course groups and 31,598 book links. It has 21 taxonomy fields plus a classification-review bucket. Twenty-one displayed field buckets have covered groups; one taxonomy field has no covered readings. Membership can overlap where saved primary classifications conflict. Source data is unchanged.

Browser runtime discovery returned no connected browser; isolated headless Chrome testing was the fallback, without reading the user's browser profile. Desktop and mobile screenshots were inspected. Tests exercised keyboard navigation, field drilldown, course books, indexed-only source evidence, pagination, empty fields, loading failure/retry, search/navigation timing, and the real Cloudflare URL. No page errors occurred. Smaller field labels and mobile touch targets were improved after visual review.

Review caught three issues: public HTTP evidence links were hidden, the represented-field count included a zero-coverage field, and a pending search debounce could close a newly opened course. All were fixed. Fifteen dedicated tests cover data export and interactive link/navigation regressions. Independent re-review passes. The first full local suite passed all 769 tests before the final persistent HTML regression was added; the final run is recorded below. A test-only loading-error fixture initially reused an already cached university, so the test was moved to a fresh page; production code did not require a change.

A task-local Cloudflare executable was downloaded from the official 2026.9.3 release and its SHA-256 matched `77e26d8d900e0b8469f416239d14b5f296525fdf79fee6f511ef55609e3fbac2`. No system installation was changed. The temporary site is `https://admissions-cnet-swaziland-topic.trycloudflare.com`, served from `/tmp/topclass-bubble-preview-GUsmQV/site`. Only index, manifest, and generated university JSON routes are allowed; repository, private binary, and directory-listing requests returned 404 locally and through Cloudflare. Server and tunnel are left running for the user; the URL is not permanent.

The local port is 8765. Private preview helpers, screenshots, dependencies, Cloudflare binary, and test captures are under `/tmp/topclass-bubble-preview-GUsmQV`, outside the served directory. Reproduction is documented in `docs/bubble-map.md`. Existing user planning, provider, README, and decision edits are outside this change.

The completed initial full suite passed 777 tests in 134.324 seconds. Concurrent provider-work tests account for the higher count than the preceding run.

## User feedback and classification repair

The user requested course names, not course codes, as the primary bubble labels. They also requested repair of the underlying classification rather than a renamed review bucket. The initial public map contained 1,534 course groups with missing or unknown primary field labels, including 918 MIT groups. Saved records predominantly used `other-academic-subject`; 81 covered groups had an empty field on at least one source record. Multiple memberships and unresolved source identities remain separate issues. The work now includes classifier and baseline-derived classification repairs, not removal of uncertainty flags.

The execution environment refreshed while work continued, making the earlier temporary directory and tunnel unavailable. A replacement allowlisted preview runs from `/home/alex-pc/work/research/topclass-atlas-x9RCp4/site` at `https://driver-basics-dispatch-inbox.trycloudflare.com`. The task-local Cloudflare binary has the same verified checksum. No user files or source data were removed. The replacement server and tunnel must stay running for the temporary URL.

The user supplied a TypeSafe credential attachment and authorized Jev processing of public course metadata with a $4 maximum. The credential is read only into process memory and authentication headers; it is not copied into repository files, served assets, or this report. Official TypeSafe API, model, confidence, classification cookbook, and model-limitations documentation were checked. A pilot made 23 requests, retained 21 validated proposals, and rejected two distributions whose rounded probabilities did not meet the adapter's strict sum check. Cached results prevented rebilling when the pilot resumed. Reported input usage was 21,752 tokens; configured-rate cost was approximately $0.000914, not an invoice confirmation. Clear AI/programming labels were confident; mixed-subject titles remained uncertain. This small, selectively sampled pilot does not establish classification accuracy.

The initial helper separates field choice, subject support, and multidisciplinary evidence for validation samples. The user clarified that Jev must classify all courses, not just uncertain records or the pilot. The full run uses one independent typed field question per course and up to twenty questions per request, with pinned `jev-1.13.0`. Public metadata input contains 97,143 unique course identities, including the preserved baseline. Identical metadata yields 97,054 distinct question inputs. The preflight estimated 4,863 requests and $3.022 in reserved input cost. The full-run ceiling is $3.50 to leave margin within the authorized $4, including the pilot. All-days reservations, concurrent workers, resume, stale metadata, malformed answers, and identity warnings pass dedicated tests. The full pass completed with 97,143 valid answers and no missing or invalid answers; 53,635 met the conservative primary-field candidate gate.

Grounded rules preprocessing is taxonomy 2.1 / rules-v3. It restores official MIT subject context and improves title specificity without removing true subject ties or source identity warnings. The rebuilt ledger preserves all 97,143 course keys, all 43,627 material dictionaries and source evidence; 380 immutable expansion files retain their exact SHA-256s. The covered map keeps the same 4,940 stable course groups and 31,598 book links. Rules reduce missing/unresolved primary groups from 1,534 to 832. These are preprocessing results, not a substitute for the requested all-course Jev run.

## Output review and refinement

The user requested a review of Jev output, better task/domain course discovery, and another Jev run. A source-anchored review retained 21 actual course fixtures and four expert-description cases. It found subject-boundary overlap, missing specialization, and an implementation bug: grouped course discovery discarded field and specialty facets before search/filtering. The repair carries candidate facets and provenance for recall, without allowing labels to establish source-anchored task fit or must-have coverage. Description quotes now preserve matching variant identity, literal dates, inventory, and URL; duplicate passages retain all matching sources rather than selecting an arbitrary version.

The second Jev pass refined every academic book-linked source identity (5,012) plus 18 additional audit cases. All 5,030 have valid field and specialty answers. Explicit rubrics cover all 21 fields, with independently evaluated primary specialties from the 37 saved domains. A confident specialty is allowed even when the broad primary remains uncertain. There are 2,231 high-confidence primary-specialty candidates. Raw first-pass decisions, rule classifications, distributions, identity warnings, and review reasons remain retained.

Configured-rate input cost across the full and refinement runs is $2.777504898. Conservative reserved cost is $3.355107126, including six interrupted attempts with unknown saved outcomes; the initial pilot adds under one cent. These are not an invoice confirmation. A local SQLite I/O error stopped the first pass after about 87,700 saves. The database had 120 GB free disk space and passed quick_check. The cause was not conclusively reproduced. A private backup and explicit retry-review ledger retained all original reservations before a single-worker resume and six bounded reviewed retries. All identities subsequently completed; no paid request was silently erased from accounting.

The reviewed cases gained 11 supported specialty candidates. Broad acceptance stayed 14 of 21, with one clear-label gain and one regression. Eight expected specialties remain unaccepted; political-economy vocabulary remains a gap. Fixtures influenced the rubric and are not independent human gold or a population-accuracy benchmark. The work does not establish an orders-of-magnitude accuracy improvement. The machine-readable review reports gains, regressions, raw model answers, and fallback distinctions.

## Supported-field release check

The user requires no missing discovery fields, especially for courses with books. The 10,949 unresolved primary identities are not a supported-field count. Separating independent supported fields from one primary label reduces the remaining book-backed discovery gaps to 242 groups. The audit also found unsupported inference from opaque bookstore subject codes; all prior code-inclusive labels on those identities are excluded from supported discovery fields.

Publication is held pending a source-bound independent-field pass over 705 identities covering every remaining book-backed gap and all book-backed Registrar-unverified bookstore identities. Exact assigned-book titles, authors, assigned editions/ISBNs and citation metadata are allowed; no books are uploaded. Four identities have no exact-key book citation, so they cannot borrow another identity's readings. Independent course and reading support use Noul questions; anchor Choice probability can be shared across compatible sources. Derived labels never become source quotes or proof of task fit.

The coordinated private lifetime ceiling is $3.90 within the user's $4 total authorization. Earlier reservations remain intact across this local limit adjustment; no cost or failed attempt is erased. Conservative preflight for 705 calls reserves about $0.44, leaving a bounded margin for retries. The model rubric and all provenance bindings must be frozen before dispatch.

The first five-course facet pilot retained five valid answers and no accepted fields. These were ambiguous Africana cases, not a representative sample. Bulk dispatch was held. Review found vague field/source references and undescribed anchor choices. The revised prompt names each field directly, defines independent true/false source support, describes eligible anchors, and shares boundaries in state. The evidence gate is unchanged; no threshold is lowered to force coverage.

SQL area edges and full-text search now use supported facets rather than raw primary labels, including explicit empty lists. An unreviewed Jev facet cannot inherit a reviewed edge status from another course label. Regression checks pass. The full local suite passed 946 tests in 111.730 seconds during this iteration; final frozen-schema and published-snapshot checks remain pending.

## Independent facets and remaining evidence gaps

The third paid Jev pass completed all 705 requested identities with valid answers. The final local assessment is `course-discovery-facets-jev-v4-a1c38de220d9`; 120 identities meet its independent model-supported facet gate. The local source-literal policy remains separately versioned. Raw answers and the original paid rubric are retained. Concentrated probability is not measured correctness.

The canonical source audit found that 282 inputs had omitted their original source year: 261 MIT OCW and 21 Stanford archive identities. The years were restored from the unchanged source records. All 705 corrected inputs generate exactly the same provider requests as the paid inputs. A read-only runtime receipt audit verified their original completed calls and raw answers before deriving new source-bound assessments locally. No additional provider calls were made and no provenance fact was discarded to pass validation.

Configured-rate cost across the shared full, refinement, and facet runs is $3.120919494. Conservative reservations are $3.801731094, including interrupted attempts with unknown outcomes. The earlier pilot and separate expert sample add approximately $0.000969. These figures remain below the user's $4 authorization but are local accounting estimates, not an invoice.

The final canonical supported-field audit still has 182 book-backed covered groups without an accepted discovery field: Princeton 152, Harvard 14, Stanford 9, Cornell 3, MIT 2, and Yale 2. The stricter final language guard exposes one additional gap compared with the preceding 181-group diagnostic. Publication remains held. The 10,949 uncertain primary labels are not 10,949 missing independent field sets; neither number should be concealed. Zero unsupported book-backed groups is the release condition. Empty field sets cannot fall back to raw primary labels in SQL, search, discovery, or the public exporter.

Further enrichment uses public assigned-book bibliographic subjects and exact official course evidence only. An initial OpenLibrary pilot returned 29 of 30 assigned ISBNs; four identity mismatches remain held. Genre metadata can support broad literary reading context, not clinical or scientific subject coverage from a fictional plot. Publisher metadata for the exact assigned ISBN of A Pocket Style Manual can support grammar and writing context for 61 currently unplaced groups. Its original assignment, edition, source citation, course identity, and date must remain bound and unchanged. These supplements are being reviewed; they are not yet a completed zero-gap result.

## Final supported-field audit

Public enrichment reduces the 182 field gaps to zero without changing original assignments. All 4,940 covered academic course groups and all 5,012 exact book-backed source identities have supported discovery fields. All 12 schools pass. Of 97,143 total identities, 94,398 have supported fields; 2,745 bookless identities remain a separate evidence backlog, not usable course-plan candidates. Original uncertain primary distributions and source warnings remain separate audit information.

The frozen supplements contain 13 public course records, 56 literal source-context records, and 130 assignment bindings to 68 public bibliographic receipts. Source context is `source-subject-context-v1-ab588dd296aa`. The bibliography policy is `bibliographic-subject-context-v2-6971778d15fe2fae3a29884e9c3e7df8842fca416b16d53b2a74697c888b028d`; its evidence SHA-256 is `815152836b992fd12c094bad5fb7cf610137e9873b6f9a92ed56600d2a4104a3`. Four Stanford assignments with blank ISBNs use separately labelled exact-title/contributor/publication-year context. The 2010 and 2023 editions are not interchangeable. Candidate ISBNs are never promoted to course-assigned ISBNs.

Independent review of the final seven bindings passes 63 stale-source counterfactuals covering course identity, title, author, edition, citation, year, and URL. It found a dropped candidate-ISBN disclosure in both compactors; a failing-first source-to-universe-to-preview regression now passes. Review also found that strict release checks could pass a supported group containing an unresolved source identity. Both database and public exporter gates now reject that case before release. These checks validate bindings and software behavior, not population classification accuracy.

The preceding full local suite passed 1,090 tests. The final frozen implementation suite, full ledger preservation, strict database checks, and refreshed public browser review remain in progress. Canonical publication is held until they pass. No additional paid calls or book-file collection was required for public metadata enrichment.

The frozen implementation passed 1,097 full-suite tests before two final integration regressions. CLI area filters now use explicit supported facets, including empty lists, rather than resurrecting raw primary labels. The SQL baseline builder now copies validated classification evidence for C001–C366; previously it discarded those fields when reconstructing baseline nodes. The failing-first baseline regression and all 39 focused graph/verifier tests pass; independent graph review passes.

Full ledger and strict preview preservation now pass: all 97,143 keys, 43,627 original material dictionaries, source facts, statuses, gaps, citations, source records, classification evidence, 4,940 stable course IDs, and every one of the 31,598 book-link dictionaries remain unchanged. All 400 upstream snapshots match, including 387 expansion inputs and 13 baseline files. The final ledger retains 10,897 unknown single primaries and 487 source identity warnings; these are not missing independent fields. The covered preview retains 188 identity-warning groups separately from its zero field gaps. Canonical publication is approved after this audit; fresh SQL and public-browser checks follow.

## Cloud release candidate

Public browser verification subsequently passed desktop and 320/390-pixel mobile checks, all university drilldowns, source links, edition disclosures, and private-route rejection. The user requested that heavy work leave the local PC. Local full-suite work was stopped; no successful full SQL result was recovered.

Commit `95faedf5c51c4a036b39ffebdb0633083e1a9584` on `cloud/topclass-supported-fields` preserves the classification work without including another contributor's staged discovery changes. GitHub Actions run `36950093099` completed 1,099 tests with one error and two skips. Brown `JUDS 1630` failed exact facet-decision revalidation. PageIndex checks passed; the full SQL build was skipped after the test failure. This run is not release approval. No new paid calls were made.

Release acceptance requires a corrected regression, the full cloud test suite, preserved source counts, and full SQL verification with `--require-supported-fields`. Bookless field gaps are outside the usable-universe release gate. Source and edition uncertainty must remain visible. Prepare a pull request; do not merge the default branch.

The first corrected cloud run, `36952558454`, passed 1,103 tests with two skips, PageIndex checks, catalog and reading verification, fresh strict atlas export, full SQL build, strict source-field checks, and six-domain discovery smoke checks. All 5,012 academic book-backed source identities had nonblank supported fields. Final artifact review caught a reporting mismatch: the SQL report counted 4,936 groups instead of the atlas's 4,940 because it omitted school context held in reading-evidence records. Release remains held until the corrected shared grouping calculation and explicit SQL-to-atlas count check pass. No course, book, or field decisions were changed by these release fixes.
