# Course planner implementation, 1 October 2026

The user approved subject-strength comparisons, internal matching providers, and an editable HTML course plan leading to the selected book list. Implementation adds a provenance-checked ranking registry, tie-breaking after existing source-fit/book gates, operator profile aliases, and a portable planner with save/import, undo, alternatives, keyboard focus, and book-list export. Original recommendations and university reading roles remain separate from user choices.

Emil Kowalski’s official skills were read from https://github.com/emilkowalski/skills at commit `d16ebe60d09a5ba2afcb7054ede9d0a10c9f6128`. Web design, component selection, animation decisions and review guidance informed the planner. Native app, Swift, Expo and Sonner-specific work does not apply to the standalone HTML stack. Dependencies and downloaded skill copies stay private.

Independent review identified volatile loader timing in selection fingerprints, missing nested rank displays, missing quotation-lineage links, lost keyboard focus, and malformed-priority exceptions. These were fixed. A final review passed the same code checks; rendered visual review remains pending. Repeated HTML editing retains the original plan’s evidence binding.

Validation: the shared checkout passed 896 tests before final refinements. The full saved catalog generated four recommendations; a fresh selection import retained one course with exactly its three book candidates and no removed-course assignments. DOM tests exercised actual annotated ranking records, links, choice controls, focus, optional roles, shared editions, and safe imports. Final release checks are recorded below. No book was processed and no new Gemini/Jev request was made.

The local browser runtime listed no available browser. The explicitly requested cloud visual task was submitted at https://chatgpt.com/codex/tasks/task_e_6abedd50349c8330a0626f24859bf8f7 using the sole configured environment, pace. It ended in an error before producing a review or diff. A Topclass cloud environment ID was requested. No cloud visual check is claimed.

Concurrent database, taxonomy, classifier, source-lineage and bubble-map changes belong to the other agent. They remain preserved and excluded from this commit. Only the root’s subject-strength integration hunks are staged from education_selection.py.

Final checks: the isolated release suite passed 808 tests in 104.406 seconds, using committed data plus owned files. Nine planner tests and seven ownership tests also passed independently after final updates. Independent review passed. A second cloud task at https://chatgpt.com/codex/tasks/task_e_6abedf43614c83308cf6b7c215710090 receives a compressed standalone HTML fixture containing a limited subset of actual public course/book evidence. It needs no Topclass repository access and is pending. No rendered check is claimed yet.

## Local-review correction

The user clarified that Google embedding/Jev use is for building Topclass, not hosted matching. Course matching and the existing agent’s source-anchored review run on the cloned repo on the user’s device. Updated plan metadata, canonical development CLI flags, README and current guides. Older flags remain aliases. No maintainer credentials or required matching server are distributed. The normal workflow constructs no provider runtime. All 34 focused tests passed (7 provider ownership, 18 expert flow, 9 planner including DOM).
