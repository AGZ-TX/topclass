# Interactive reading atlas

The atlas is a temporary visual view of the saved university → courses → books map. Click a university, choose a candidate field, and open a course to inspect its named books and source evidence. Course names are primary; codes are secondary. The Fields view starts with a subject across universities. Search accepts course names, specialty labels, course codes, book titles, authors, and saved ISBNs. Breadcrumbs and Back return to earlier views.

Every displayed course group has at least one documented book. The atlas excludes unmatched and explicitly nondegree records. It does not establish complete reading lists, distinct current courses, or current book adoption. Zero-coverage fields are research gaps. Unknown labels and conflicting saved primary classifications need review; field counts can overlap.

Books have not been processed into knowledge. Users supply their own materials. Source-listed ISBNs and editions remain separate from publisher matches and unresolved bibliography candidates. Historical dates and indexed-only verification remain visible under each book.

## Create a preview

Choose a new task-owned output folder outside the repository. The exporter refuses to overwrite generated files and does not expose private source caches or credentials.

```sh
.venv/bin/python scripts/bubble_map.py --require-supported-fields --out /tmp/topclass-atlas-preview
cp docs/templates/bubble-map.html /tmp/topclass-atlas-preview/index.html
python3 -m http.server 8765 --bind 127.0.0.1 --directory /tmp/topclass-atlas-preview
```

In another terminal, start a [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/):

```sh
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8765
```

Share the printed temporary URL. Anyone with that URL can access the public preview. It stops working when the server or tunnel stops. Do not serve the repository root, database, source caches, credentials, supplied books, or a folder with private symlinks. No Cloudflare account, permanent domain, or named tunnel is needed.

The optional `--diagnostic` input accepts a full academic-scope universe export for university-level unmatched-group counts. Without it, that denominator remains unknown. Rebuild both exports from the same source snapshot after changing data.

## Model-assisted field candidates

`scripts/jev_classify_map.py` classifies every supplied course identity with Jev. It asks one typed field question per course, with up to twenty independent questions in each request. Each question contains only that course's public metadata. Shared context contains the taxonomy and classification policy. Identical metadata can share an answer, but every course keeps its own identity and source warnings. The earlier three-question helper is available for validation samples, not the full-map run. No book content is sent and no learned skills are inferred. Credentials belong only in the runtime environment, never in a snapshot, report, browser asset, or committed file.

Decisions bind to the exact course metadata, taxonomy, pinned model, and question version. The full-map candidate gate requires both field confidence and the selected field probability to be at least 0.95. These are local conservative thresholds, not measured production accuracy. Unknown results, malformed responses, and stale inputs cannot become accepted candidates. A subject candidate does not remove a registrar-unverified bookstore identity warning. Accepted labels remain model-assisted candidates, not human-reviewed classifications or verified course identities.

The run saves results and provider usage in a private SQLite file. Resume reuses unchanged results and revalidates them under the current gate. Cost reservations cover concurrent calls, retries, and date changes. A configured cost ceiling stops new paid requests. A stopped run reports exactly how many identities remain without valid answers; it must not be described as complete.

## Completed Jev runs, 1 October 2026

The first pass saved valid answers for all 97,143 course identities. The second pass refined all 5,012 academic book-linked source identities plus 18 audit cases. It used explicit boundaries for all 21 fields and a separate specialty question. All 5,030 refinement records have valid field and specialty answers. There are 2,231 high-confidence primary-specialty candidates; unresolved specialties stay unresolved. Specialty acceptance does not require an unambiguous broad primary field.

The second pass is intentionally focused on usable, book-backed courses and reviewed boundary cases, not another paid run over every bookless catalog lead. All three passes use `jev-1.13.0`. After the 705-identity independent-facet pass, configured-rate input cost is approximately $3.12. Conservative reservations total approximately $3.80, including six interrupted requests with unknown saved outcomes and six reviewed retries. Earlier small samples add less than one cent. These are local usage estimates, not a confirmed invoice; the authorized maximum is $4.

`--refine` selects the field-and-specialty pass. Its version binds the field-boundary rubric as well as the source metadata and taxonomy. Compressed public-metadata snapshots retain both passes and their distributions. Strong independently supported rule labels may remain as explicit discovery fallbacks when Jev is uncertain; model uncertainty and disagreements remain visible. Source identity and parse warnings are never removed by a model label.

Grouped discovery now carries field and specialty facets into search and filters. These labels improve recall; they cannot serve as source quotes or establish must-have task coverage. Selected description quotes retain their matching source identity, URL, and literal date metadata. The [review cases](reports/2026-10-01-jev-field-review.json) expose boundary risks and remaining gaps. This is not a measured population-accuracy benchmark or proof of an orders-of-magnitude gain.

## Supported discovery fields

Discovery does not require one primary field. A multidisciplinary course can have several supported fields. Search and filters use `discovery_academic_areas`; an explicit empty list cannot fall back to an unsupported primary label. Primary-field distributions remain separate audit data.

The release check requires supported discovery fields for every book-backed course group and every underlying book-backed source identity. A supported group cannot hide an unresolved version. An unresolved primary field is not itself a discovery gap. Before the targeted facet pass, 242 of 4,940 groups lacked supported fields. Older code-inclusive labels on Registrar-unverified bookstore identities do not pass this check.

The targeted Jev pass checks course text and assigned-book metadata independently for each field. It excludes opaque course codes and existing candidate labels from model input. Accepted model fields require at least 0.95 subject support plus either 0.95 combined probability on eligible source anchors or an explicit field-specific literal phrase in the strongly supported source family. Probability may be shared across several valid anchors. Each result binds the original course metadata, reading context, taxonomy, rubric, and upstream source snapshots. Independent literal and public-source evidence paths remain separately identified; they are not additional Jev approvals.

All 705 requested answers are saved. The final supported-field audit passes for all 4,940 covered groups and 5,012 underlying academic book-backed identities, with zero field gaps at all 12 universities. Public course evidence, literal source context, and 130 exact assigned-reading bindings supply additional candidate fields. A bibliography policy fingerprint binds its subject rules and reviewed identity modes. Four blank-ISBN assignments use exact title/contributor/year context; catalog ISBNs remain explicitly unassigned candidates. Stanford's 2010 and 2023 reading contexts stay separate. Metadata about a novel can support literary reading context, not scientific or clinical coverage from its fictional plot. A supported field helps retrieve a course candidate; it does not establish task fit, learned knowledge, or current book adoption.

The full catalog still contains 2,745 bookless identities without supported fields. They remain an explicit research backlog, not usable courses. Source identity, edition, access, and task-fit warnings remain visible even when subject fields are supported. Preservation and public desktop/mobile browser checks passed. The release candidate still requires a passing cloud test suite and strict full-database verification.

Reading-context labels help retrieval. They do not establish course learning outcomes, current book adoption, or task fit. Empty supported fields remain an evidence gap; they must not be hidden by a renamed bucket.

This follows TypeSafe's [confidence guidance](https://docs.typesafe.ai/confidence), [classification cookbook](https://docs.typesafe.ai/cookbooks/classification_using_confidence), and [documented model limitations](https://docs.typesafe.ai/model-jaggedness/jev-1.13). Keep exact identities, provenance, arithmetic, budgets, and publishing decisions in code. Provider confidence does not prove correctness; representative source review is still required.
