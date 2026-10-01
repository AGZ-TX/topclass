#!/usr/bin/env python3
"""Build the explicitly unversioned public Weill Cornell PHS course supplement."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import shutil
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
PAGE_URL = "https://phs.weill.cornell.edu/education/course-catalog"
SOURCE_DIR = ROOT / "data/expansion/wcm-phs-course-catalog-undated/source-pages"
INVENTORY_DIR = ROOT / "data/expansion/wcm-phs-course-catalog-undated"
MATERIALS_DIR = ROOT / "data/expansion/wcm-phs-materials-undated"
CLASSIFICATION_DIR = ROOT / "data/expansion/classified-wcm-phs-course-catalog-undated"
CAPTURE_META = {
    "all-programs.html": {
        "capture_id": "all-programs",
        "program_filter": "All programs",
        "url": PAGE_URL,
        "last_modified": "Mon, 28 Sep 2026 06:40:35 GMT",
    },
    "ms-biostatistics-data-science.html": {
        "capture_id": "program-16",
        "program_filter": "MS in Biostatistics and Data Science",
        "url": PAGE_URL + "?related_program=16&course_term=All",
        "last_modified": "Mon, 28 Sep 2026 06:58:02 GMT",
    },
    "ms-health-informatics-ai.html": {
        "capture_id": "program-86",
        "program_filter": "MS in Health Informatics and Artificial Intelligence",
        "url": PAGE_URL + "?related_program=86&course_term=All",
        "last_modified": "Mon, 28 Sep 2026 06:58:03 GMT",
    },
    "ms-health-policy-economics.html": {
        "capture_id": "program-87",
        "program_filter": "MS in Health Policy and Economics",
        "url": PAGE_URL + "?related_program=87&course_term=All",
        "last_modified": "Mon, 28 Sep 2026 06:58:03 GMT",
    },
}
TERM_FILTERS = ["Fall Term", "Spring Term", "Summer Term"]
PROGRAM_FILTERS = [
    "MS in Biostatistics and Data Science",
    "MS in Health Informatics and Artificial Intelligence",
    "MS in Health Policy and Economics",
]


def normalize(value: str) -> str:
    return " ".join(str(value or "").split())


def identity_text(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())


def course_rows(html_bytes: bytes, capture: dict[str, Any]) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html_bytes, "html.parser")
    result = []
    for row_index, block in enumerate(soup.select("div.views-row"), 1):
        code_node = block.select_one(".course__code")
        title_node = block.select_one(".element__toggle")
        if not code_node or not title_node:
            continue
        code = normalize(code_node.get_text(" ", strip=True))
        title = normalize(title_node.get_text(" ", strip=True))
        if not code or not title.endswith(code):
            continue
        title = title[: -len(code)].strip()
        credit_match = re.search(r"\s+\(([^()]*)\)$", title)
        credits = credit_match.group(1).strip() if credit_match else ""
        if credit_match:
            title = title[:credit_match.start()].strip()
        detail = block.select_one(".element__hide")
        description_parts = []
        if detail:
            for paragraph in detail.find_all("p", recursive=False):
                text = normalize(paragraph.get_text(" ", strip=True))
                if not text or re.match(r"^Course Directors?:", text, re.I):
                    continue
                description_parts.append(text)
        result.append({
            "course_code": code,
            "course_title": title,
            "credits_as_stated": credits,
            "description": " ".join(description_parts),
            "source_id": capture["capture_id"],
            "source_url": capture["url"],
            "program_filter": capture["program_filter"],
            "source_page_row": row_index,
            "source_excerpt": normalize(block.get_text(" ", strip=True)),
        })
    return result


def build_inventory(source_dir: Path = SOURCE_DIR, checked_on: str | None = None
                    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    occurrences = []
    captures = []
    archive_path = source_dir / "course-catalog-source-captures.json.xz"
    if archive_path.exists():
        saved = json.loads(lzma.decompress(archive_path.read_bytes()))
        source_pages = [(dict(capture), str(capture.get("html", "")).encode("utf-8"))
                        for capture in saved.get("captures", [])]
    else:
        source_pages = []
        for filename, metadata in CAPTURE_META.items():
            raw = (source_dir / filename).read_bytes()
            source_pages.append(({**metadata, "http_status": 200,
                                  "content_type": "text/html; charset=utf-8",
                                  "response_bytes": len(raw),
                                  "response_sha256": hashlib.sha256(raw).hexdigest()}, raw))
    for metadata, raw in source_pages:
        if "capture_id" not in metadata:
            raise ValueError("PHS source capture is missing its stable capture_id")
        rows = course_rows(raw, metadata)
        capture = {**metadata, "course_rows": len(rows), "html": raw.decode("utf-8", "replace")}
        captures.append(capture)
        occurrences.extend(rows)

    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for occurrence in occurrences:
        code = occurrence["course_code"]
        title = occurrence["course_title"]
        identity = (code, identity_text(title))
        row = grouped.get(identity)
        if row is None:
            digest = hashlib.sha256((code + "\n" + identity[1]).encode()).hexdigest()[:12]
            prefix = re.sub(r"[^a-z0-9]+", "", code.casefold())
            key = f"cornell-wcm:phs:{prefix}:{digest}"
            row = {
                "course_key": key,
                "course_record_id": f"WCM-PHS:{prefix}:{digest}",
                "institution": "Weill Cornell Medicine",
                "university": "Cornell University",
                "college": "Weill Cornell Medicine",
                "school": "Population Health Sciences",
                "code": code,
                "course_code": code,
                "title": title,
                "course_title": title,
                "subject_code": code.split()[0] if len(code.split()) > 1 else "",
                "catalog_department": "Population Health Sciences",
                "catalog_year": "not stated",
                "catalog_snapshot_date": checked_on,
                "catalog_scope": "Public PHS course catalog page; the academic year is not stated and term filters are not year-specific.",
                "description": occurrence["description"],
                "description_status": "present" if occurrence["description"] else "title-only",
                "credits_as_stated": occurrence["credits_as_stated"],
                "term_filters_available": TERM_FILTERS,
                "term_offerings": [],
                "programs_in_source_filter": [],
                "source_url": PAGE_URL,
                "source_urls": [],
                "source_records": [],
                "degree_role": "Not mapped to a named degree requirement",
                "materials_research_status": "not-researched",
                "knowledge_processed": False,
            }
            grouped[identity] = row
        program = occurrence["program_filter"]
        if program != "All programs" and program not in row["programs_in_source_filter"]:
            row["programs_in_source_filter"].append(program)
        source = {
            "source_id": occurrence["source_id"],
            "source_url": occurrence["source_url"],
            "program_filter": program,
            "source_page_row": occurrence["source_page_row"],
            "source_excerpt": occurrence["source_excerpt"],
            "page_year_label": "not stated",
        }
        if source not in row["source_records"]:
            row["source_records"].append(source)
        if occurrence["source_url"] not in row["source_urls"]:
            row["source_urls"].append(occurrence["source_url"])
        if occurrence["description"] and occurrence["description"] != row["description"]:
            variants = row.setdefault("description_variants", [])
            variant = {"source_id": occurrence["source_id"], "description": occurrence["description"],
                       "source_url": occurrence["source_url"]}
            if variant not in variants:
                variants.append(variant)

    code_titles: dict[str, set[str]] = defaultdict(set)
    for code, title in grouped:
        code_titles[code].add(title)
    conflict_codes = {code for code, titles in code_titles.items() if len(titles) > 1}
    for (code, _), row in grouped.items():
        if code in conflict_codes:
            row["parse_status"] = "needs-review"
            row["course_identity_conflict"] = "The unyear-dated public catalog shows distinct title variants under this same course code."

    courses = sorted(grouped.values(), key=lambda row: (row["code"], row["title"], row["course_key"]))
    inventory = {
        "institution": "Weill Cornell Medicine",
        "catalog_year": "not stated",
        "catalog_scope": "Weill Cornell Medicine Population Health Sciences public course catalog. It exposes 3 program filters and Fall/Spring/Summer term filters, but does not state an academic year; it is not a full WCM catalog.",
        "courses": courses,
    }
    source_capture = {
        "institution": "Weill Cornell Medicine",
        "collection_scope": "Raw public WCM PHS course catalog HTML for the all-program view and its 3 program-filtered views.",
        "captures": captures,
    }

    status_counts = Counter("ambiguous" if row.get("parse_status") == "needs-review" else "not-researched"
                            for row in courses)
    membership_counts = Counter(program for row in courses for program in row["programs_in_source_filter"])
    manifest = {
        "institution": "Weill Cornell Medicine",
        "university": "Cornell University",
        "school": "Weill Cornell Medicine - Population Health Sciences",
        "catalog_year": "not stated",
        "checked_on": checked_on,
        "source_kind": "public program course catalog supplement",
        "source_url": PAGE_URL,
        "source_scope": inventory["catalog_scope"],
        "page_year_label": "not stated",
        "source_filter_programs": PROGRAM_FILTERS,
        "source_filter_terms": TERM_FILTERS,
        "capture_count": len(captures),
        "source_course_occurrences": len(occurrences),
        "unique_course_codes": len(code_titles),
        "unique_course_keys": len(courses),
        "source_program_course_memberships": dict(sorted(membership_counts.items())),
        "course_identity_title_variant_codes": sorted(conflict_codes),
        "status_counts": dict(sorted(status_counts.items())),
        "not_a_term_schedule": True,
        "not_a_complete_wcm_catalog": True,
        "catalog_access_limit": "The unified WCM Course Catalog/LEARN course search requires a WCM login; this public PHS program page is a partial supplement.",
        "knowledge_corpus_processed": False,
    }
    return inventory, source_capture, manifest


def materials_payload(inventory: dict[str, Any], checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    materials = []
    statuses = Counter()
    for course in inventory["courses"]:
        generic = []
        description = course.get("description", "")
        for match in re.finditer(r"\b(?:course readings?|textbooks?|books|course materials?|lecture notes?)\b", description, re.I):
            excerpt = description[max(0, match.start() - 70):min(len(description), match.end() + 120)]
            generic.append({
                "material_type": "catalog material statement",
                "source_title_or_citation": "",
                "source_url": PAGE_URL,
                "source_field": "course description",
                "evidence_excerpt": excerpt,
                "recurrence_eligible": False,
                "evidence_scope": "Generic mention only; no individual material title was identified.",
            })
        status = "ambiguous" if generic else "not-researched"
        statuses[status] += 1
        materials.append({
            "course_key": course["course_key"],
            "course_code": course["code"],
            "course_title": course["title"],
            "institution": course["institution"],
            "school": course["school"],
            "status": status,
            "actual_materials_search_status": "not-researched",
            "status_evidence": "The public course catalog excerpt was captured, but no course-specific bookstore, syllabus, library reserve, or LMS material search was made.",
            "checked_on": checked_on,
            "materials": [],
            "catalog_material_mentions_without_citation": generic,
            "sources_checked": [{
                "source_title": "WCM Population Health Sciences public course catalog",
                "source_url": PAGE_URL,
                "source_scope": "Unversioned course description only; not a course-specific materials source.",
                "lookup_status": "not-researched",
                "checked_on": checked_on,
            }],
            "gaps": ["The page does not state an academic year; the unified WCM course catalog requires a WCM login."],
            "knowledge_processed": False,
        })
    payload = {"institution": "Weill Cornell Medicine", "materials": materials}
    manifest = {
        "institution": "Weill Cornell Medicine",
        "university": "Cornell University",
        "catalog_year": "not stated",
        "checked_on": checked_on,
        "scope": "One not-researched materials status row for each public PHS course catalog identity; no textbook or syllabus lookup performed.",
        "course_rows": len(materials),
        "status_counts": dict(sorted(statuses.items())),
        "actual_materials_search_status_counts": {"not-researched": len(materials)},
        "knowledge_corpus_processed": False,
    }
    return payload, manifest


def write_xz(path: Path, value: Any) -> dict[str, Any]:
    raw = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    compressed = lzma.compress(raw, preset=6)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compressed)
    return {"file": path.name, "compressed_bytes": len(compressed),
            "compressed_sha256": hashlib.sha256(compressed).hexdigest()}


def build(output_inventory: Path = INVENTORY_DIR, output_materials: Path = MATERIALS_DIR,
          source_dir: Path = SOURCE_DIR, checked_on: str | None = None) -> dict[str, Any]:
    checked_on = checked_on or date.today().isoformat()
    inventory, captures, manifest = build_inventory(source_dir, checked_on)
    material_payload, material_manifest = materials_payload(inventory, checked_on)
    for directory in (output_inventory, output_materials):
        if directory.exists():
            existing = list(directory.iterdir())
            allowed = {"source-pages"} if directory == output_inventory else set()
            if any(item.name not in allowed for item in existing):
                raise ValueError(f"Choose a new or empty output directory: {directory}")
        directory.mkdir(parents=True, exist_ok=True)
    files = [
        {**write_xz(output_inventory / "wcm-phs-courses.json.xz", inventory),
         "collection": "courses", "records": len(inventory["courses"])},
        {**write_xz(output_inventory / "course-catalog-source-captures.json.xz", captures),
         "collection": "source-captures", "records": len(captures["captures"])},
    ]
    manifest["files"] = files
    (output_inventory / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    mat_file = {**write_xz(output_materials / "wcm-phs-materials.json.xz", material_payload),
                "collection": "materials", "records": len(material_payload["materials"])}
    material_manifest["files"] = [mat_file]
    (output_materials / "manifest.json").write_text(
        json.dumps(material_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    captured_source_dir = output_inventory / "source-pages"
    if captured_source_dir.exists():
        shutil.rmtree(captured_source_dir)
    print(f"Saved {len(inventory['courses'])} unversioned WCM PHS course identities")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR)
    parser.add_argument("--out", type=Path, required=True, help="New or empty inventory output directory")
    parser.add_argument("--materials-out", type=Path, required=True,
                        help="New or empty materials output directory")
    parser.add_argument("--checked-on", default=None)
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.materials_out, args.source_dir, args.checked_on),
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
