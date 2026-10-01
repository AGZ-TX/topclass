#!/usr/bin/env python3
"""Build Princeton annual-catalog course inventories from official web-reader captures.

The Undergraduate Announcement and Graduate School Fields of Study are annual
catalog sources. Their course labels are not Registrar term-section schedules.
The capture files contain line-numbered excerpts returned by the official web
reader; this importer never makes network requests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATALOG_YEAR = "2026-27"
DEFAULT_CAPTURE_DIR = ROOT / "data" / "expansion" / "princeton-catalog-2026-27"
UA_INDEX_URL = "https://ua.princeton.edu/fields-study"
GRAD_INDEX_URL = "https://gradschool.princeton.edu/academics/degrees-requirements/fields-study"
COURSE_HEADING = re.compile(
    r"^###\s+([A-Z]{2,5})\s+([0-9][0-9A-Z.]*(?:-[0-9][0-9A-Z.]*)?)\s+-\s+(.+)$"
)
COURSE_CODE = re.compile(r"^[A-Z]{2,5}\s+[0-9][0-9A-Z.]*(?:-[0-9][0-9A-Z.]*)?$")
ALIAS = re.compile(r"\(also\s+([^)]*)\)", re.I)
TERM_SUFFIX = re.compile(
    r"\s+(Not offered this year|Fall/Spring|Spring|Fall)"
    r"((?:\s+(?:QCR|EC|HA|LA|STN|SEL|SA|EM|CD|SEN)(?:\s+or\s+(?:QCR|EC|HA|LA|STN|SEL|SA|EM|CD|SEN))?)*)\s*$",
    re.I,
)
DISTRIBUTION_SUFFIX = re.compile(
    r"(?:\s+(?:QCR|EC|HA|LA|STN|SEL|SA|EM|CD|SEN)(?:\s+or\s+(?:QCR|EC|HA|LA|STN|SEL|SA|EM|CD|SEN))?)+\s*$",
    re.I,
)
ALIAS_CODE = re.compile(r"([A-Z]{2,5})\s*([0-9][0-9A-Z.]*(?:-[0-9][0-9A-Z.]*)?)", re.I)


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def normalized_title(value: str) -> str:
    return clean_text(unicodedata.normalize("NFKC", value)).casefold()


def parse_heading(subject: str, number: str, heading_tail: str) -> dict[str, Any]:
    """Parse only facts explicit in a course heading; keep its original text too."""
    tail = clean_text(heading_tail)
    aliases: list[str] = []
    for group in ALIAS.findall(tail):
        for match in ALIAS_CODE.finditer(group):
            aliases.append(f"{match.group(1).upper()} {match.group(2).upper()}")
    without_alias = clean_text(ALIAS.sub("", tail))
    term_match = TERM_SUFFIX.search(without_alias)
    term_label = ""
    qualifier = ""
    title = without_alias
    if term_match:
        term_label = clean_text(term_match.group(1))
        qualifier = clean_text(term_match.group(2))
        title = clean_text(without_alias[:term_match.start()])
    else:
        before_distribution = DISTRIBUTION_SUFFIX.sub("", without_alias)
        qualifier = clean_text(without_alias[len(before_distribution):])
        title = clean_text(before_distribution)

    term_status = "not-offered-this-year" if term_label.casefold() == "not offered this year" else (
        "catalog-term-label-present" if term_label else "no-catalog-term-label")
    if term_label.casefold() == "fall/spring":
        term_labels = ["Fall", "Spring"]
    elif term_label and term_label.casefold() != "not offered this year":
        term_labels = [term_label]
    else:
        term_labels = []
    code = f"{subject.upper()} {number.upper()}"
    return {
        "code": code,
        "subject_code": subject.upper(),
        "course_number": number.upper(),
        "title": title,
        "crosslisted_codes": list(dict.fromkeys(aliases)),
        "catalog_heading_term_text": term_label,
        "catalog_term_labels": term_labels,
        "catalog_term_status": term_status,
        "catalog_heading_qualifiers": qualifier,
    }


def _source_lines(reader_excerpt: str) -> tuple[dict[int, str], int]:
    values: dict[int, set[str]] = defaultdict(set)
    for match in re.finditer(r"^L(\d+): ?(.*)$", reader_excerpt, re.M):
        values[int(match.group(1))].add(match.group(2))
    conflicts = sum(len(options) > 1 for options in values.values())
    lines = {number: sorted(options, key=lambda item: (not bool(item), item))[0]
             for number, options in values.items()}
    return lines, conflicts


def extract_page_records(page: dict[str, Any], *, catalog_scope: str,
                         checked_on: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    reader_excerpt = str(page.get("reader_excerpt") or "")
    lines, line_conflicts = _source_lines(reader_excerpt)
    heads: list[tuple[int, re.Match[str]]] = []
    for line_number, text in sorted(lines.items()):
        match = COURSE_HEADING.match(text)
        if match:
            heads.append((line_number, match))

    title = str(page.get("title") or "")
    source_title = title.split(" (https://", 1)[0].strip()
    field_name = source_title.split(" | ", 1)[0].strip()
    source_url = str(page.get("url") or "")
    records: list[dict[str, Any]] = []
    for position, (line_number, heading_match) in enumerate(heads):
        end_line = heads[position + 1][0] if position + 1 < len(heads) else int(page.get("total") or 0) + 1
        body_lines = [(number, text) for number, text in sorted(lines.items())
                      if line_number < number < end_line and text.strip()
                      and text.strip().casefold() not in {"back to", "top"}]
        parsed = parse_heading(*heading_match.groups())
        excerpt_lines = [{"line": line_number, "text": lines[line_number]}]
        excerpt_lines.extend({"line": number, "text": text} for number, text in body_lines)
        description = clean_text(" ".join(text for _, text in body_lines))
        end_location = body_lines[-1][0] if body_lines else line_number
        code = parsed["code"]
        records.append({
            **parsed,
            "_identity": (code.casefold(), normalized_title(parsed["title"])),
            "_department_source_label": field_name,
            "_source_record": {
                "source_title": source_title,
                "source_url": source_url,
                "catalog_scope": catalog_scope,
                "source_location": f"Web-reader lines {line_number}-{end_location}",
                "source_line_start": line_number,
                "source_line_end": end_location,
                "course_heading": lines[line_number],
                "description_excerpt": description,
                "source_excerpt_lines": excerpt_lines,
                "catalog_term_labels": parsed["catalog_term_labels"],
                "catalog_term_status": parsed["catalog_term_status"],
                "catalog_heading_qualifiers": parsed["catalog_heading_qualifiers"],
                "checked_on": checked_on,
            },
            "description": description,
            "description_status": "catalog-description-present" if description else "title-only-reference",
            "parse_status": "parsed" if description else "title-only-reference",
        })

    page_status = {
        "source_page_id": page.get("id"),
        "source_title": source_title,
        "source_url": source_url,
        "page_lines_reported_by_reader": page.get("total"),
        "reader_capture_chars": len(reader_excerpt),
        "reader_line_conflicts": line_conflicts,
        "course_heading_count": len(records),
        "status": "course-records-exposed" if records else "no-course-records-exposed",
    }
    return records, page_status


def read_capture(path: Path, *, expected_count: int) -> list[dict[str, Any]]:
    pages = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(pages) != expected_count:
        raise ValueError(f"{path.name}: expected {expected_count} page captures, found {len(pages)}")
    ids = [page.get("id") for page in pages]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path.name}: duplicate source-page IDs")
    if any(not page.get("url") or not page.get("reader_excerpt") for page in pages):
        raise ValueError(f"{path.name}: a page is missing its URL or reader capture")
    return pages


def _department_mapping(records: list[dict[str, Any]]) -> tuple[dict[str, str], dict[str, Any]]:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in records:
        counts[row["subject_code"]][row["_department_source_label"]] += 1
    mapping: dict[str, str] = {}
    evidence: dict[str, Any] = {}
    for subject, labels in sorted(counts.items()):
        ranked = sorted(labels.items(), key=lambda item: (-item[1], item[0].casefold()))
        top = ranked[0][1]
        winners = [label for label, count in ranked if count == top]
        if len(winners) == 1:
            mapping[subject] = winners[0]
        evidence[subject] = {
            "selected_department": winners[0] if len(winners) == 1 else "",
            "selection_status": "frequency-selected" if len(winners) == 1 else "tied-source-labels",
            "source_field_heading_counts": {label: count for label, count in ranked},
            "method": "Most frequent official field-page title among captured course entries beginning with this primary subject code.",
        }
    return mapping, evidence


def consolidate_records(records: list[dict[str, Any]], *, institution: str,
                        catalog_year: str, catalog_scope: str,
                        source_index_url: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    department_map, department_evidence = _department_mapping(records)
    titles_by_code: dict[str, set[str]] = defaultdict(set)
    for row in records:
        titles_by_code[row["code"].casefold()].add(row["_identity"][1])

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        grouped[row["_identity"]].append(row)

    consolidated: list[dict[str, Any]] = []
    for (normalized_code, title_key), occurrences in sorted(grouped.items()):
        code = occurrences[0]["code"]
        title = occurrences[0]["title"]
        code_conflict = len(titles_by_code[normalized_code]) > 1
        if code_conflict:
            digest = hashlib.sha256(title_key.encode("utf-8")).hexdigest()[:10]
            key = f"princeton:{normalized_code}:{digest}"
        else:
            key = f"princeton:{normalized_code}"
        department = department_map.get(occurrences[0]["subject_code"], "")
        source_records = [row["_source_record"] for row in occurrences]
        source_urls = list(dict.fromkeys(item["source_url"] for item in source_records if item["source_url"]))
        term_labels = list(dict.fromkeys(label for item in source_records
                                         for label in item["catalog_term_labels"]))
        term_statuses = list(dict.fromkeys(item["catalog_term_status"] for item in source_records))
        term_status_conflict = ("not-offered-this-year" in term_statuses and
                                "catalog-term-label-present" in term_statuses)
        descriptions = list(dict.fromkeys(row["description"] for row in occurrences if row["description"]))
        description = next((row["description"] for row in occurrences if row["description"]), "")
        consolidated.append({
            "course_key": key,
            "course_record_id": (f"PRINCETON:{'UA' if catalog_scope.startswith('2026-27 Undergraduate') else 'GS'}:"
                                 f"{code.replace(' ', '')}" + (f":{hashlib.sha256(title_key.encode()).hexdigest()[:10]}"
                                                                 if code_conflict else "")),
            "institution": institution,
            "code": code,
            "title": title,
            "description": description,
            "subject_code": occurrences[0]["subject_code"],
            "catalog_department": department,
            "catalog_department_mapping_status": "frequency-selected" if department else "needs-review",
            "catalog_department_mapping_evidence": department_evidence[occurrences[0]["subject_code"]],
            "catalog_field_pages": list(dict.fromkeys(row["_department_source_label"] for row in occurrences)),
            "crosslisted_codes": list(dict.fromkeys(alias for row in occurrences for alias in row["crosslisted_codes"])),
            "catalog_year": catalog_year,
            "catalog_scope": catalog_scope,
            "record_scope": "annual-catalog-course",
            "catalog_term_labels": term_labels,
            "catalog_term_statuses": term_statuses,
            "not_offered_this_catalog_year": term_statuses == ["not-offered-this-year"],
            "catalog_term_status_conflict": term_status_conflict,
            "catalog_term_scope_note": "Annual catalog heading labels only; not section-level Registrar term offerings.",
            "offering_status": "Annual catalog entry; term/availability wording is preserved from the source heading.",
            "source_url": source_urls[0] if source_urls else source_index_url,
            "source_urls": source_urls,
            "catalog_source_records": source_records,
            "catalog_identity_status": "same-code-different-title-review" if code_conflict else "exact-code-title",
            "catalog_description_status": "catalog-description-present" if description else "title-only-reference",
            "description_variants": [{"description": value} for value in descriptions] if len(descriptions) > 1 else [],
            "parse_status": "needs-review" if code_conflict or term_status_conflict or not description else "parsed",
            "knowledge_processed": False,
            "catalog_snapshot_date": date.today().isoformat(),
        })
    return consolidated, department_evidence


def _archive_payload(institution: str, records: list[dict[str, Any]]) -> bytes:
    payload = {"institution": institution, "courses": records}
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    return lzma.compress(raw, preset=6)


def build_inventory(*, pages: list[dict[str, Any]], institution: str, catalog_scope: str,
                    source_index_url: str, capture_file: str, expected_pages: int,
                    checked_on: str, out_dir: Path, filename: str,
                    scope_note: str, exclusions: list[str]) -> dict[str, Any]:
    occurrences: list[dict[str, Any]] = []
    page_status: list[dict[str, Any]] = []
    for page in pages:
        parsed, status = extract_page_records(page, catalog_scope=catalog_scope, checked_on=checked_on)
        occurrences.extend(parsed)
        page_status.append(status)
    consolidated, department_evidence = consolidate_records(
        occurrences, institution=institution, catalog_year=CATALOG_YEAR,
        catalog_scope=catalog_scope, source_index_url=source_index_url)
    compressed = _archive_payload(institution, consolidated)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / filename).write_bytes(compressed)
    conflict_count = sum(row["catalog_identity_status"] != "exact-code-title" for row in consolidated)
    status_counts = Counter(item["status"] for item in page_status)
    manifest = {
        "institution": institution,
        "catalog_year": CATALOG_YEAR,
        "catalog_scope": catalog_scope,
        "checked_on": checked_on,
        "source_index_url": source_index_url,
        "source_scope_evidence": ([{
            "source_url": "https://ua.princeton.edu/",
            "source_location": "Web-reader lines 51 and 72",
            "excerpts": [
                "The Undergraduate Announcement is the central catalog of the University’s academic regulations, programs of study, general education requirements and course offerings.",
                "Notice. Plans of study, course descriptions, faculty lists and assignments of lecturers apply to the academic year 2026-27 to the best of our knowledge as of September 14, 2026.",
            ],
        }] if catalog_scope.startswith("2026-27 Undergraduate") else [{
            "source_url": "https://gradschool.princeton.edu/academics/degrees-requirements/fields-study/psychology",
            "source_location": "Permanent Courses, Web-reader lines 422-424",
            "excerpts": [
                "Courses listed below are graduate-level courses that have been approved by the program’s faculty as well as the Curriculum Subcommittee of the Faculty Committee on the Graduate School as permanent course offerings.",
                "Not listed below are undergraduate courses and one-time-only graduate courses, which may be found for a specific term through the Registrar’s website. Also not listed are graduate-level independent reading and research courses, which may be approved by the Graduate School for individual students.",
            ],
        }]),
        "source_capture_file": capture_file,
        "source_capture_method": "Official Princeton web-reader line-numbered text; importer performs no network requests.",
        "source_scope": scope_note,
        "source_pages_in_index": expected_pages,
        "source_pages_captured": len(pages),
        "source_page_status_counts": dict(sorted(status_counts.items())),
        "source_pages_without_exposed_course_records": [item for item in page_status if item["course_heading_count"] == 0],
        "source_pages_with_line_conflicts": [item for item in page_status if item["reader_line_conflicts"]],
        "course_heading_instances_before_deduplication": len(occurrences),
        "unique_course_identities": len(consolidated),
        "duplicate_exact_code_title_occurrences_collapsed": len(occurrences) - len(consolidated),
        "same_code_different_title_course_rows_needing_review": conflict_count,
        "department_mapping_method": "Frequency-selected official field-page label per primary subject code; tied labels stay unmapped and flagged.",
        "department_mapping_evidence": department_evidence,
        "catalog_term_note": "Term labels from annual catalog headings are not evidence of Registrar class sections, schedules, or current-term enrollment.",
        "registrar_term_source_gap": {
            "source_url": "https://registrar.princeton.edu/course-offerings",
            "official_reader_note": "The Registrar page requires JavaScript to search term offerings.",
            "documented_api_source_url": "https://www.cs.princeton.edu/courses/archive/fall26/cos333/datasources.html",
            "documented_api_endpoint": "https://api.princeton.edu/student-app/1.0.3/courses/courses?term={term}&subject={subject}&fmt=json",
            "public_request_result_without_oauth": "HTTP 401 observed on 2026-09-27; do not treat the annual catalogs as term-section data.",
            "legacy_feed_url": "https://etcweb.princeton.edu/webfeeds/courseofferings/?fmt=json&term=current&subject=all",
            "legacy_feed_result": "DNS lookup failed in the capture environment on 2026-09-27.",
            "existing_partial_term_inventory": "princeton-cs-fall-2026 remains a separate 51-course Computer Science Fall 2026 schedule inventory.",
        },
        "scope_gaps": exclusions,
        "course_entries": len(consolidated),
        "files": [{
            "file": filename,
            "collection": "courses",
            "records": len(consolidated),
            "compressed_bytes": len(compressed),
            "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
        }],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                           encoding="utf-8")
    return manifest


def isolate_term_title_conflicts(catalog_dir: Path, *, catalog_file: str,
                                 term_inventory: Path) -> dict[str, Any]:
    """Keep catalog titles separate from topic-specific Registrar offerings."""
    term_file = term_inventory / "princeton-cs-fall-2026.json.xz"
    if not term_file.exists():
        return {"status": "no-existing-term-inventory", "conflicts": []}
    term_payload = json.loads(lzma.decompress(term_file.read_bytes()))
    term_by_code: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in term_payload.get("courses", []):
        term_by_code[str(row.get("code", "")).casefold()].append({
            "title": str(row.get("title", "")),
            "source_url": str(row.get("source_course_url") or row.get("source_url") or ""),
        })

    manifest_path = catalog_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["files"] if item["file"] == catalog_file)
    path = catalog_dir / catalog_file
    payload = json.loads(lzma.decompress(path.read_bytes()))
    conflicts = []
    for row in payload["courses"]:
        code_key = str(row.get("code", "")).casefold()
        term_rows = term_by_code.get(code_key, [])
        incompatible = [item for item in term_rows
                        if normalized_title(item["title"]) != normalized_title(row.get("title", ""))]
        if not incompatible:
            continue
        old_key = row["course_key"]
        digest = hashlib.sha256(normalized_title(row["title"]).encode("utf-8")).hexdigest()[:10]
        prefix = f"princeton:{code_key}"
        row["course_key"] = f"{prefix}:{digest}"
        row["course_record_id"] = f"{row['course_record_id']}:{digest}"
        row["catalog_identity_status"] = "shared-code-different-term-title-review"
        row["catalog_identity_conflicts"] = [{
            "other_inventory": "princeton-cs-fall-2026",
            "other_scope": "Computer Science Fall 2026 Registrar schedule",
            "other_code": row["code"],
            "other_title": item["title"],
            "other_source_url": item["source_url"],
            "identity_rule": "Shared course number with a different exact title; kept as separate records pending review.",
        } for item in incompatible]
        row["parse_status"] = "needs-review"
        conflicts.append({
            "old_course_key": old_key,
            "new_course_key": row["course_key"],
            "code": row["code"],
            "catalog_title": row["title"],
            "term_titles": [item["title"] for item in incompatible],
            "catalog_source_urls": row.get("source_urls", []),
            "term_source_urls": list(dict.fromkeys(item["source_url"] for item in incompatible if item["source_url"])),
        })

    if conflicts:
        compressed = _archive_payload(payload["institution"], payload["courses"])
        path.write_bytes(compressed)
        entry["records"] = len(payload["courses"])
        entry["compressed_bytes"] = len(compressed)
        entry["compressed_sha256"] = hashlib.sha256(compressed).hexdigest()
        manifest["same_code_different_title_course_rows_needing_review"] += len(conflicts)
        manifest["cross_inventory_code_title_conflicts"] = conflicts
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"status": "checked", "conflicts": conflicts}


def build_all(capture_dir: Path, root: Path, *, checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    ua_pages = read_capture(capture_dir / "ua-reader-pages.jsonl", expected_count=95)
    grad_pages = read_capture(capture_dir / "grad-reader-pages.jsonl", expected_count=69)
    ua = build_inventory(
        pages=ua_pages, institution="Princeton University",
        catalog_scope="2026-27 Undergraduate Announcement course listings",
        source_index_url=UA_INDEX_URL, capture_file="princeton-catalog-2026-27/ua-reader-pages.jsonl",
        expected_pages=95, checked_on=checked_on,
        out_dir=root / "princeton-ua-catalog-2026-27", filename="undergraduate-courses.json.xz",
        scope_note=("Annual undergraduate catalog course entries exposed across the linked Fields of Study pages. "
                    "Course-heading term labels are annual catalog labels, not section-level schedule records."),
        exclusions=[
            "14 of 95 linked field pages had no course-record headings in the captured official reader output; these pages are listed in the manifest and no course rows were inferred from their titles.",
            "This is an annual catalog description inventory, not the Registrar's term-by-term section schedule.",
            "Catalog courses explicitly labeled 'Not offered this year' are retained with that exact status and are not treated as active offerings.",
            "Only the linked 2026-27 Undergraduate Announcement fields exposed by its official Fields of Study index are represented.",
        ],
    )
    grad = build_inventory(
        pages=grad_pages, institution="Princeton University",
        catalog_scope="2026-27 Graduate School permanent course listings",
        source_index_url=GRAD_INDEX_URL, capture_file="princeton-catalog-2026-27/grad-reader-pages.jsonl",
        expected_pages=69, checked_on=checked_on,
        out_dir=root / "princeton-graduate-catalog-2026-27", filename="graduate-permanent-courses.json.xz",
        scope_note=("Graduate School Fields of Study permanent graduate course entries exposed across the linked "
                    "2026-27 field/program pages; permanent catalog entries do not assert term scheduling."),
        exclusions=[
            "11 of 69 linked field/program pages had no course-record headings in the captured official reader output; these pages are listed in the manifest and no courses were inferred.",
            "The Graduate School states that this permanent-course list omits undergraduate courses, one-time-only graduate courses, and individual graduate reading/research courses; those categories are not inferred or represented.",
            "The public Registrar term schedule and OAuth-protected StudentApp course feed are separate from this permanent annual catalog inventory.",
        ],
    )
    conflict_audit = isolate_term_title_conflicts(
        root / "princeton-graduate-catalog-2026-27",
        catalog_file="graduate-permanent-courses.json.xz",
        term_inventory=root / "princeton-cs-fall-2026",
    )
    grad["cross_inventory_code_title_conflicts"] = conflict_audit["conflicts"]
    grad["same_code_different_title_course_rows_needing_review"] = (
        len(grad.get("cross_inventory_code_title_conflicts", [])) +
        sum(row["catalog_identity_status"] == "same-code-different-title-review"
            for row in json.loads(lzma.decompress((root / "princeton-graduate-catalog-2026-27" /
                                                   "graduate-permanent-courses.json.xz").read_bytes()))["courses"])
    )
    return ua, grad


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path, default=DEFAULT_CAPTURE_DIR)
    parser.add_argument("--out-root", type=Path, default=ROOT / "data" / "expansion")
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        ua, grad = build_all(args.capture_dir, args.out_root, checked_on=args.checked_on)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps({"undergraduate": ua, "graduate": grad}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
