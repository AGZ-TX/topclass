# Description-to-course hardening

This pass fixes the flow errors found in the saved-catalog comparison, independent code review, and fresh repo-only robotics trial. It does not invent missing course readings or claim that an unread book teaches a requested method.

## Fixed behavior

Original titles and course descriptions now rank ahead of broad labels. In the full 4,940-group saved snapshot, mechanical-design search starts with Elements of Mechanical Design, robotics-control search with Underactuated Robotics, and medieval-history search with Medieval Societies and Cultures. Broad labels still help retrieve candidates; they cannot become task-fit review quotes.

Descriptions preserve compound subjects, scoped optional interests, institution lists, existing knowledge, and exclusions. Comma lists no longer turn excluded or known topics into requirements. Passive wording such as “software architecture and financial forecasting are excluded” is honored. Copula priority wording and sensor-choice task boundaries are handled. Conflicting duplicate structured capability descriptions are rejected.

Course selection distinguishes direct task support, supporting foundations, partial source matches, and unconfirmed work context. A supporting review cannot close an essential gap, and changing its planner priority does not change its evidence. Context-pending courses remain visible and can be resolved by a locally anchored review. Direct context-supported courses keep limited selection slots before pending matches. Code and taxonomy labels cannot anchor task-fit reviews.

Retired courses cannot return through reviews. Bookless research leads respect institution, exclusion, degree-scope, and active-course filters. Named non-book resources remain in original reading evidence but cannot enter the book supply list. Verified shared editions use stable priority: must-have, review-needed, then supplemental. Unknown reading roles and uncertain identities stay visible.

Optional maintainer Jev relevance checks preserve the caller's local-review gate. They cannot promote a supporting review, partial match, or unconfirmed context to essential. Structured nondegree scope reaches the actual catalog loader.

Users can export a keyless local review packet with `--review-out`, then import their agent's exact source decisions with `--reviews`. The packet preserves original fields, course identities, description variants, source records, named-book metadata, and the required review schema. Imported quotes are validated before optional development relevance calls. Unreviewed pairs stay pending.

Book headings and author names use explicit structured titles and remove bound citation/library display tags. Raw bibliography identities and original assignment evidence remain unchanged. Display cleanup cannot merge different original identities or establish an edition.

## Fresh local-agent trial

A fresh agent received only the repository, a robotics work description, and instructions to exercise the local flow. It inspected actual saved descriptions and wrote twelve exact source-anchored reviews. No API, key, book download, or supplied-book content was used.

It kept this five-course selection:

| Priority | Course | Why the saved course text helps |
| --- | --- | --- |
| Essential | MIT 16.06 Principles of Automatic Control | Feedback-control design and robotic experiments |
| Essential | MIT 2.72 Elements of Mechanical Design | Modeling, designing, fabricating, and characterizing a mechanical system |
| Optional | Harvard ECE 152 Circuits, Devices, and Transduction | Sensor/actuator fundamentals; full component-selection instruction remains unconfirmed |
| Optional | MIT 2.12 Introduction to Robotics | Actuators, drives, and transmission |
| Optional | Cornell ECE 5250 Digital Signal Processing and Statistical Inference | Optional real-time sensing/control signal-processing work |

The selection manifest imported correctly, reopened HTML retained its evidence binding, optional DSP stayed optional, and finance courses were absent. The resulting list contains 22 bibliography evidence candidates, not 22 established purchases. All remain unsupplied and unprocessed. The agent removed an ocean-measurement candidate because its transfer to robotic calibration remained unclear and the saved library book did not establish calibration teachings.

The fresh trial also found the passive-exclusion, dangling-priority-word, sensor-choice boundary, and bibliography-display defects described above. The original description now parses with its exclusions and optional signal processing intact; independent review confirmed the fixes.

## Checks

The final shared-checkout suite passed 1,035 tests. The final isolated staged release passed 880 tests, with one optional dependency check skipped. The isolated release uses committed catalog data and the scoped matching changes, excluding concurrent catalog/classifier work.

The final focused matching, bibliography, parsing, and planner run passed 98 tests. Independent final review passed 84 focused tests and separately reproduced the original robotics text and raw-identity preservation checks.

The saved-catalog comparison retained 4,940 usable book-backed groups with stable source manifests. It is a practical sample check, not measured population accuracy or proof of improved agent performance. HTML behavior was checked with DOM tests. Browser discovery returned no browser, so rendered visual verification remains incomplete.

## Evidence that still needs enrichment

Source-backed sensor-and-actuator selection remains partial, and physical sensor calibration remains uncovered in the final chosen plan. Public-health risk communication and historical archival/paleography work also lack complete named-book-backed matches in the tested sample. These require better documented course/reading evidence or a carefully reviewed task paraphrase. Code and labels cannot supply missing evidence.

The separate agent's targeted 705-identity Jev facet pass was not published in the saved snapshot used for this comparison. Its field labels must be rechecked when registered. Library-reserve metadata does not prove current adoption; unknown reading roles, author attribution, and edition identity require source review before acquiring books.

No provider credits were used for this pass. Google/Jev maintainer tools and private user book processing retain their existing ownership boundary.
