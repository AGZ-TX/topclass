# Beginning-flow review — 1 October 2026

Topclass is usable as an offline, manually reviewed course-to-material research aid. The beginning flow does not yet produce a trustworthy prioritized expert education and acquisition report without substantial selecting-agent judgment. Saved assignment evidence and explicit gaps are its strongest parts; lexical candidate selection and unfinished prioritization are the main limitations.

## Scope and method

This review used only this checkout, its documentation, source, and saved data. Read `AGENTS.md`, `README.md`, `docs/decisions.md`, `docs/status.md`, `docs/source-selection.md`, `docs/education-map.md`, `docs/education-graph.md`, `docs/materials-report.md`, `docs/universe.md`, and the expert-workflow note. Followed both the README baseline quick start and the documented full build, with new private databases. Tested the provided embedded-robotics brief and contrasting public-health and historical-research briefs. Stopped at course/material selection.

Audit inputs, generated JSON plans, targeted universe exports, and databases are ignored under `derived_private/beginning-flow-review-2026-10-01/`. This reviewer changed no existing source/data/documentation files or implementation; only this new review and ignored audit artifacts were written. Other work was already active in the shared checkout. No books were supplied, downloaded, processed, or read; no network request, embedding call, paid model call, or provider upload was made. The source URLs below are saved provenance, not independently revalidated live URLs. Course-fit judgments concern the saved descriptions and metadata, not book contents or proven professional competence.

## Reproduction

From the repository root:

```sh
python3 scripts/catalog.py verify
python3 scripts/catalog.py status
python3 scripts/reading_enrichment.py verify
python3 scripts/education_graph.py --db derived_private/beginning-flow-review-2026-10-01/baseline.db build --baseline-only
python3 scripts/education_graph.py --db derived_private/beginning-flow-review-2026-10-01/baseline.db plan --brief docs/agent-education-brief.json --out derived_private/beginning-flow-review-2026-10-01/baseline-robotics-plan.json
python3 scripts/education_graph.py --db derived_private/beginning-flow-review-2026-10-01/full.db build
python3 scripts/education_graph.py --db derived_private/beginning-flow-review-2026-10-01/full.db plan --brief docs/agent-education-brief.json --out derived_private/beginning-flow-review-2026-10-01/full-robotics-plan.json
python3 scripts/education_graph.py --db derived_private/beginning-flow-review-2026-10-01/full.db plan --brief derived_private/beginning-flow-review-2026-10-01/public-health-brief.json --out derived_private/beginning-flow-review-2026-10-01/full-public-health-plan.json
python3 scripts/education_graph.py --db derived_private/beginning-flow-review-2026-10-01/full.db plan --brief derived_private/beginning-flow-review-2026-10-01/history-brief.json --out derived_private/beginning-flow-review-2026-10-01/full-history-plan.json
python3 derived_private/beginning-flow-review-2026-10-01/run-plans.py
python3 scripts/verify_education_map.py --db derived_private/beginning-flow-review-2026-10-01/full.db --out derived_private/beginning-flow-review-2026-10-01/verification.json
python3 scripts/universe.py --university MIT --course 2.14 --with-books --out derived_private/beginning-flow-review-2026-10-01/mit-2-14-universe.json
python3 scripts/universe.py --university MIT --course 2.72 --with-books --out derived_private/beginning-flow-review-2026-10-01/mit-2-72-universe.json
```

The three full-plan CLI commands initially failed because I started them before the build completed: `sqlite3.OperationalError: database is locked` in `Graph.__init__`. This was an audit sequencing mistake, not a failure of the documented sequential path. The successful outputs were subsequently generated through the same `education_plan` function using the saved ignored `run-plans.py`; A later successful robotics CLI rerun produced identical JSON to the direct function. Integrity verification is reported below. The build is transactional and supplies no incremental progress output. Reproduction requires fresh database paths and new universe export paths; the retained artifacts already exist.

Baseline preservation passed. Baseline status is release 0.4, 366 courses, 196 course-reference records; 275 courses have no recorded lookup. Reading-supplement verification passed with 7,888 evidence records and 25,860 material records; it explicitly claims neither current adoption nor processed knowledge.

The full database records expansion import fingerprint `e9828934d3d93b2dcbe71a20341a2dec217d8ffbd47457df4ff7f2cab9bc57cd` and baseline fingerprint `84498488c62cfbe9d24a84fe8740ec8cfe00e1dc65b8e14ce36ebb1f52859c26`. Subsequent concurrent catalog/reading additions were visible in the shared checkout after these runs. Findings refer to this preserved database and the saved universe exports used during the test; newer additions were not reimported or evaluated. All private artifacts are retained.

## Requested experts

- **Provided example:** embedded robotics engineer; embedded systems, robotics control, mechanical design; sensor selection, calibration plan, prototype design. Constraint: document assumptions and evidence gaps. For this review, the useful agent would help a technically literate maker justify prototype hardware and design choices, with visible evidence and unresolved checks. Audience, programming toolchain, hardware platform, and existing mathematical knowledge are absent from the example and remain assumptions.
- **Public-health contrast:** public-health evidence adviser; public health, epidemiology, biostatistics; study design, causal inference, risk communication. Constraint: communicate uncertainty and avoid individual diagnosis or treatment. This is an education-discovery test, not medical advice.
- **Humanities contrast:** historical research adviser; history, historical research, historiography; primary-source interpretation, archive research, historical narrative. Constraint: separate evidence from interpretation and avoid fabricated citations. No period, region, language, or archive was supplied; these omissions matter to educational fit.

## Baseline observations

The README quick start generated nine course candidates, eight acquisition candidates, zero unidentified materials, and 32 gap records. It found full lexical matches for embedded systems and mechanical design, partial matches for robotics control, sensor selection, and prototype design, and no calibration-plan match. Five selected courses have no named material evidence. Every candidate has the same `Topclass candidate` selection role.

Useful candidates include MIT 2.14 Analysis and Design of Feedback Control Systems, MIT 2.72 Elements of Mechanical Design, and MIT 2.017[J] Design of Electromechanical Robotic Systems. Yale CPSC 3340 Creative Embedded Systems and CMU 15-348 Embedded Systems match the embedded wording, but both have only catalog evidence in this baseline; the CMU record says Qatar campus only. Those are discovery leads, not acquisition-ready courses.

Columbia COMS 4995 Design using C++ is selected for mechanical/prototype design through only `design`; its actual title supports a possible programming supplement, not mechanical design. Dartmouth COSC 81 and MIT 2.017[J] match robotic/prototype design words but do not establish robotics-control outcomes in the brief. The reported fractions expose these limitations, but the ordering still requires substantive reviewer judgment.

## Full-map observations

The fresh full build succeeded with 97,120 course nodes, 43,534 assignment nodes, 12 institutions, and no vector space. The resulting SQLite file is 6,217,125,888 bytes (5.79 GiB). File creation at 13:08:23 and final build modification at 13:13:31 Arizona time indicate approximately **5 minutes 8 seconds** from database creation to commit; the tool was not separately instrumented for exact elapsed timing. The build printed counts only on completion. `verify_education_map.py` passed database integrity, preserved all C001–C366 identities, and passed its six single-phrase discovery smoke checks. Those checks prove word matches, not the job-specific adequacy tested here.

| Actual plan | Selected source identities | Acquisition candidates | Unidentified material records | Gap records | Requirement statuses |
|---|---:|---:|---:|---:|---|
| Baseline embedded-robotics example | 9 | 8 | 0 | 32 | 2 full, 3 partial, 1 uncovered |
| Full embedded-robotics example | 16 | 0 | 0 | 48 | All 6 `candidate-match` |
| Full public-health adviser | 15 | 0 | 0 | 44 | All 6 `candidate-match` |
| Full historical-research adviser | 10 | 0 | 0 | 30 | All 6 `candidate-match` |
| Full robotics, `require_material_evidence: true` | 14 | 37 | 3 | 38 | 4 full, 2 partial |

These are source identity counts, not a deduplicated educational sequence. Each default full plan has zero acquisition candidates because every selected identity has no named resource. The full engine prefers rich task-word overlap over materials availability, even though relevant book-covered alternatives exist. This follows its stated tie-breaker policy but leaves the beginning flow unfinished without manual fallback research. Plan generation in the audit driver took approximately 14.4 seconds for robotics, 9.2 seconds for public health, and 12.1 seconds for history on this machine; these are single-run observations, not performance benchmarks.

**Robotics:** Yale MENG 2147b Intermediate Mechanical Design is a useful match: its saved description discusses analyzing, fabricating, and controlling a linkage-based walking robot. CMU 24-354/24-668 explicitly discuss “modeling and selection of sensors and actuators.” CMU 16-322 discusses “sensor calibration and evaluation.” These candidates have no saved books. Conversely, Berkeley STAT165/STAT265 Forecasting provide “calibration training” and “plan our work” and therefore fully match `calibration plan`, although the description concerns probabilistic forecasts, not sensor calibration. CMU 15-104 Introduction to Computing for Creative Practice fully matches `sensor selection` by combining programming “sequencing, selection, iteration” with “using sensor data”; that passage does not establish hardware sensor selection. The report flags lexical fit but still labels the capability `candidate-match`.

**Public health:** Yale PUBH 508a is a strong beginning candidate, with an explicit description covering epidemiologic study designs, bias, confounding, measurement validity, and causal inference. Cornell INFO 6751 also directly describes defining causal questions, defending assumptions, and designing observational studies to mimic experiments. Yet the risk-communication picks include Berkeley NUCENG167/NUCENG267 Risk-Informed Design for Advanced Nuclear Systems, which concern nuclear facilities, licensing criteria, and regulator communication. They are unsuitable default choices for this brief despite full word overlap. The biostatistics list also includes advanced/capstone courses rather than automatically establishing prerequisite foundations; 13 of 15 selected identities report prerequisites not mapped.

**History:** MIT 4.622 Archive Fever: Theory and Method has a relevant description about interpreting and triangulating primary sources and firsthand archival research. Yale HIST 8980a/HSHM 7460a discuss historical writing, archival work, narrative, evidence, and interpretation. Other selections are period/topic-specific rather than general methods, such as Dartmouth twentieth-century US social movements, Penn wartime incarceration, and Stanford Islamic history. They can be supplemental case studies if the user's scope fits. The report does not ask for that scope. Crosslisted Penn ASAM 2100/HIST 3150 and Yale HIST/HSHM versions appear as separate selected identities; preserve provenance, but review them as alternative educational experiences. All ten selections have zero named materials; nine report prerequisites not mapped.

The material-required robotics rerun finds MIT 2.12 Introduction to Robotics, Cornell ECE 4725 Design with Embedded Operating Systems, Stanford EE180 and EE264, and other potentially useful candidates. It also selects Harvard EDU T519 Digital Fabrication and Making in Education with learning/teaching books; its maker context does not make those books robotics foundations. Its calibration choices include process/lean-engineering courses and Machine Learning in Production. Material evidence is a research filter, not a task-fit guarantee or an availability check.

A minimal public-health specialty brief yielded three courses and three acquisition candidates; replacing its detailed role with `Embedded robotics engineer` left the course IDs unchanged. A brief containing only the role fails validation with `Provide a nonempty list of specialty strings`. The user must currently translate their job into specialties/deliverables. The successful robotics CLI rerun exactly matched the direct-function JSON.

## Reviewed example course and materials report

This is a manually selected, proposed education for the embedded-robotics example, assembled from the actual baseline, full plans, and saved course-to-book projection. The priorities below are this reviewer's judgments for the stated work; the CLI did not generate them. They are neither a university degree plan nor claims about knowledge already learned. Existing knowledge, toolchain, target robot, and budget must be clarified before final acquisition.

### Courses and electives

| Our priority and capability | Course | Saved evidence and reason selected | Materials/program/prerequisite limits |
|---|---|---|---|
| Essential candidate: robot mechanics and control | MIT 2.12 Introduction to Robotics | Full course description explicitly covers kinematics/dynamics, design/control of arms and mobile robots, actuators and transmission; book evidence from Fall 2005 | Prerequisite `2.003[J]`; historical material does not establish current adoption; program role not mapped |
| Essential candidate: feedback control | MIT 2.14 Analysis and Design of Feedback Control Systems | Task is control design; documented Spring 2014 texts make this an acquisition lead | Raw baseline degree role says Course 2 restricted elective, but normalized named-program link remains unmapped; detailed agent suitability requires the actual source |
| Essential candidate: mechanical design | MIT 2.72 Elements of Mechanical Design | Direct mechanical-design identity, with required/recommended materials differentiated in Spring 2009 evidence | Raw baseline Course 2 restricted-elective label; normalized program role unmapped; foundations not established by the example |
| Essential candidate if the target uses embedded Linux | Cornell ECE 4725 Design with Embedded Operating Systems | Description says microcontroller systems using embedded Linux, target-board debugging, application/Linux programming, and hardware interfaces | ECE 3140 prerequisite; 2026–27 catalog plus Fall 2026 reserve metadata; bare-metal/RTOS coverage is not established; reserve books are not instructor-selected editions |
| Essential discovery lead: sensor selection and integration | CMU 24-354 / graduate 24-668 Mechatronics Applications in Mechanical Engineering | Description explicitly discusses modeling/selection of sensors and actuators and subsystem prototypes | Consider as alternatives, not two mandatory courses; no named materials in the default full plan |
| Essential discovery lead: calibration | CMU 16-322 Modern Sensors for Intelligent Systems | Description explicitly says sensor calibration/evaluation and robot sensing | No named materials in the saved selected record; calibration acquisition remains open |
| Supplemental: signal processing | Stanford EE264 Digital Signal Processing | Description addresses sampling, A-to-D conversion, quantization, filters, and DSP applications; useful for sensor signals | Undated indexed-only reading evidence; live page unverified; prerequisite/program links unmapped |
| Supplemental: practical mechanical reference | Recommended references under MIT 2.72 | The source separates recommended reference works from its required text | These are optional resources in this proposed profile, not additional mandatory university courses |

Course evidence is in the generated JSON plans, keyed by source identities. MIT course descriptions are saved from [its mechanical-engineering catalog](https://catalog.mit.edu/subjects/2/); Cornell's record retains [ECE catalog](https://courses.cornell.edu/courses/ece/) and [Fall 2026 roster](https://classes.cornell.edu/browse/roster/FA26/subject/ECE) provenance. CMU retains its official catalog evidence. These links identify saved sources and were not opened live during this test.

### Materials for the user to source

All rows are **not supplied** and **not processed**. A course being essential does not make every source-linked book essential. Our priority is provisional until its actual contents can be examined. Whole-book assignment and exact chapter scope are generally not established; do not assume every chapter was assigned. ISBNs below are source candidates, not independently verified stock/availability or current adoption.

| Material ID / course link | Title and saved author | Assigned edition / ISBN or separate library candidate | University assignment role | Our selection role | Saved source and acquisition gap |
|---|---|---|---|---|---|
| B077 / MIT 2.12 | *Robot Analysis and Control* — H. Asada; J. J. Slotine | 1986; numbered edition unstated; course ISBN 9780471830290 | Baseline course text/assigned reading; expansion role unstated | Essential candidate for robot mechanics/control | [Fall 2005 syllabus](https://ocw.mit.edu/courses/2-12-introduction-to-robotics-fall-2005/pages/syllabus/); verify edition identity; assigned scope unstated |
| B078 / MIT 2.14 | *Feedback Control of Dynamic Systems* — Gene F. Franklin; J. David Powell; Abbas Emami-Naeini | 6th (2009); course ISBN 9780136019695 | Course text/assigned reading | Essential candidate for feedback control | [Spring 2014 syllabus](https://ocw.mit.edu/courses/2-14-analysis-and-design-of-feedback-control-systems-spring-2014/pages/syllabus/); exact edition candidate identified; assigned scope unstated |
| B079 / MIT 2.14 | *Operational Amplifiers: Theory and Practice* — James K. Roberge | 1975; edition unstated; ISBN missing | Course text/assigned reading | Supplemental analog-electronics candidate | Same saved syllabus says an electronic edition is available; no file fetched; relevance to selected hardware still needs review |
| B084 / MIT 2.72 | *Mechanical Engineering Design* — Joseph Shigley; Charles Mischke; Richard Budynas | 2003; numbered edition unstated; course ISBN 9780072921939 | Required in the historical source | Essential candidate for mechanical-design foundations | [Spring 2009 syllabus](https://ocw.mit.edu/courses/2-72-elements-of-mechanical-design-spring-2009/pages/syllabus/); resolve numbered edition and scope before acquisition |
| B085 / MIT 2.72 | *Design of Machinery: An Introduction to the Synthesis and Analysis of Mechanisms and Machines* — Robert L. Norton | 2007; numbered edition unstated; course ISBN 9780073290980 | Optional/recommended | Supplemental mechanism-design candidate | Same syllabus; do not promote to essential merely because the linked course is essential |
| B086 / MIT 2.72 | *Machinery's Handbook* — Erik Oberg; Franklin D. Jones; Holbrook L. Horton; Henry H. Ryffel | 28th (2008); course ISBN 9780831128005 | Optional/recommended | Supplemental reference candidate | Same syllabus; verify format/edition rather than treating author-string variants as extra purchases |
| Reserve item 275729 / Cornell ECE 4725/5725 | *Embedded Operating Systems, a practical approach* — Holt, Alan | Assigned edition/ISBN unknown; reserve publication date 2014 | Reserve listing; required/optional status unestablished | Essential-source candidate for embedded Linux, pending content and identity review | [Cornell course reserves](https://www.library.cornell.edu/study/course-reserves/); source item link is access-mediated; neither user access nor availability tested |
| Reserve item 275730 / Cornell ECE 4725/5725 | *Hard real-time computing systems: predictable scheduling algorithms and applications* — Giorgio C. Buttazzo | **Library candidate:** 3rd ed., ISBN 9781461406754; instructor-selected edition unknown | Reserve listing; required/optional status unestablished | Supplemental if timing requirements justify it | Same reserve source, Fall 2026; keep library edition distinct from assigned edition |
| Indexed citation / Stanford EE264 | *Discrete-Time Signal Processing* — Alan V. Oppenheim and Ronald W. Schafer | 3/E, Pearson 2010; ISBN missing | Not stated | Supplemental for signal-processing needs | [EE264 course page](https://web.stanford.edu/class/ee264/); indexed-only, live unverified, undated course evidence |

Material IDs B077/B078/B079/B084/B085/B086 were checked against the preserved baseline. No missing ISBN is guessed. No newer edition is silently substituted.

### Alternatives and unresolved capabilities

| Capability | Preferred useful saved match | Why acquisition is incomplete | Reviewed alternative or next step | Remaining difference/gap |
|---|---|---|---|---|
| Robot design/control | Yale MENG 2147b | No named resource; access-limited source record | MIT 2.12 plus 2.14 have documented historical books | These are topic-based alternatives, not verified substitutes for every Yale learning outcome |
| Embedded implementation | Relevant embedded/mechatronic candidates | Several lack any named material | Cornell ECE 4725 plus its reserve candidates | Linux-specific; no proven substitute for bare-metal or another RTOS; exact assigned edition/access remains unknown |
| Sensor selection | CMU 24-354/24-668 | No named materials | Retain as a research gap; inspect actual authorized course-linked sources later | Do not replace with programming `selection` or claim signal-processing books cover hardware selection |
| Sensor calibration | CMU 16-322; Berkeley MECENG206A mentions camera calibration | No named material in these selected records | Target public course materials or another supported sensor-calibration source | Probability forecasting is not a replacement; no acquisition-ready calibration source established here |
| Prototype manufacture | Mechanical/electromechanical courses | Scope and hands-on application depend on hardware | Consider MIT 2.008's documented manufacturing texts only if manufacturing becomes an explicit need | Preserve fourth/eighth editions and the saved eighth-edition/2001 conflict; no substitute chosen |

### Contrasting-domain acquisition examples

The zero-book default plans do not mean these domains lack books. The saved universe contains Harvard ID 201 *Core Principles of Biostatistics and Epidemiology for Public Health Practice*, linked through library records to *Epidemiology: an introduction* (Kenneth J. Rothman) and *Principles of biostatistics* (Marcello Pagano). The latter record's raw library bibliography says third edition, but no assigned edition is established. The author strings retain library control syntax, and user sourcing needs a clean identity review. Treat these as foundation candidates; they do not close the brief's causal-inference and communication gaps automatically.

Cornell HIST 4000 *Introduction to Historical Research* has bookstore-required candidates such as *Silencing the Past: Power and the Production of History* (Michel-Rolph Trouillot), ISBN 9780807080535, and *Firsting and Lasting* (O'Brien), ISBN 9780816665785, with separate library reserve records that provide fuller author/title forms. Edition is not stated. The saved bookstore URL is [adoption search](https://www.cornellstore.com/adoption-search); the library provenance is [course reserves](https://www.library.cornell.edu/study/course-reserves/). These are promising materials to review for a methods foundation or case-study elective, not evidence that their actual teachings have been read. Region, period, language, and archive-work requirements remain unresolved.

## Findings

### High — candidate selection admits irrelevant senses of shared words

The baseline C++ example is reproducible. `match_requirement` accepts any non-generic wanted word, including `design`, as sufficient for a candidate. It normalizes some morphology but does not resolve meanings, task context, or prerequisites. `coverage_fraction` is a ratio of matched words, which is accurately labelled lexical fit; full word overlap can still be a poor educational match. FTS retrieval is bounded to 1,000 candidates per requirement before final task matching, so useful courses may also be excluded.

Proposed improvement: judge each capability against a quoted relevant course passage and explain why that passage addresses the work. Keep weak overlaps as discovery leads rather than selected courses. Apply subject/context checks and report which capabilities remain unsupported; do not simply require every word, since vocabulary differs across courses. Validate with cross-domain reviewer cases that include false matches and useful paraphrases.

### High — the requested must-have/supplemental report is not produced

The expert-workflow note explicitly recognizes this gap. `selected_courses` assigns the same role to every selection; acquisition candidates have university assignment evidence but no Topclass material priority or task-specific selection rationale. There is no CLI that renders the materials-report template. A selecting agent must perform these steps manually. University-required readings must not automatically become essential for this user's expert.

Proposed improvement: add explicit Topclass course/material priorities, capability-specific reasons, dependencies, and unresolved decisions, then render a reviewable report from the plan. Keep those judgments separate from official required/optional readings and named program requirements.

### Medium — described role and constraints do not fully enter selection

The schema requires `specialties`; the actual role-only validation call failed. Changing the role string with other brief fields fixed produced identical selected course IDs. Selection uses specialties and deliverables, not the role string. Free-form constraints are emitted as unchecked, which is honest, but limits such as audience, tools, exclusions, and existing knowledge need a documented translation step into meaningful filters and review criteria.

Proposed improvement: provide a brief-building interaction or documented example that translates the user's job into explicit capabilities, constraints that can be checked, and assumptions that require review. Never imply unchecked constraints were applied.

### Medium — saved bibliography is useful but cannot guarantee an exact acquisition

MIT 2.14 supplies a sixth-edition ISBN for *Feedback Control of Dynamic Systems*. MIT 2.72 distinguishes required *Mechanical Engineering Design* from recommended *Design of Machinery* and *Machinery’s Handbook*. These records support targeted title/author/ISBN searches, but the first two mechanical-design records give a publication year without a numbered edition. *Operational Amplifiers* has no ISBN. MIT 2.008 preserves distinct fourth/eighth-edition citations and an eighth-edition/2001 conflict rather than silently resolving it.

The targeted universe exports show six book candidates for MIT 2.14's two works and seven for MIT 2.72's three works, reflecting spelling/author/edition differences. Parsed author strings include `FPE] = Franklin...`, `JKR] = Roberge...`, and `S&M] = Shigley...`. Conservative grouping is preferable to unsupported merging, but users need an acquisition-level review view so they do not mistake these candidates for six/seven required purchases. The plan groups checksum-valid ISBN candidates with `verify_before_deduplicating: true`; retained assignments must be checked before treating the group as a verified exact edition.

Proposed improvement: separate clean proposed display metadata from unchanged original citations, visibly flag parser artifacts and bibliographic conflicts, and require verified edition identity before confirmed acquisition deduplication. Show source-listed, publisher-resolved, and library-held editions/ISBNs separately.

### High — the default full plans stop before a materials report

All three default job-specific full plans returned zero acquisitions despite relevant saved books. The plan reports missing materials and historical-source limits, but does not actually implement the documented preferred-course → usable-alternative decision ledger. Material availability is a late tie-breaker unless explicitly required. A material-evidence filter means a record exists; it does not prove that the user can obtain the material or that its edition is verified.

Proposed improvement: provide a capability-based fallback table with the unavailable preferred course, evidence-access state, substitute, differences, and remaining gap. Avoid recommending a convenient but irrelevant book-covered course merely to fill an acquisition list.

### Positive — boundaries and uncertainty are mostly explicit

Plans label lexical fit, unverified learning outcomes, unchecked constraints, unknown catalog completeness, acquisition `not supplied`, and processing `not processed`. Historical readings do not become current adoption. Missing lookup does not become no textbook. Exact assignment evidence and differing optional/required roles survive. These are valuable safeguards for a manual selecting agent.

Program roles and prerequisites are conservative: the baseline preserves raw degree-role text such as `Course 2 restricted elective`, but the normalized output says not mapped without a named program/requirement group. Improve structured links when supported; do not relax this into invented global elective/core claims.

## Recommended implementation order

1. Complete a reviewable job-to-capability brief and context-sensitive fit judgment, with explicit unsupported capabilities.
2. Produce Topclass essential/supplemental course and material priorities with quoted evidence and a capability-based fallback ledger.
3. Resolve acquisition candidates against exact edition identity, keeping assigned, publisher, and library metadata distinct; render the materials template automatically.
4. Preserve the existing uncertainty and source-boundary contracts while testing these decisions with varied real briefs. Single-word discovery checks should remain smoke checks, not acceptance evidence for an expert plan.

## Limits and next stage

This is a qualitative beginning-flow review of a few briefs and representative records, not a measured selection-accuracy benchmark, live bibliography verification, catalog-completeness assessment, or expert-performance result. A book title/course description supports candidate selection, not invented knowledge from the book. The reviewed material list ends at acquisition research: every listed resource is **not supplied** and **not processed**. The user would next obtain the chosen versions and supply them; book reading, content mapping, embeddings, PageIndex, and skills remain outside this test.
