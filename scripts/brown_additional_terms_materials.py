#!/usr/bin/env python3
"""Build Brown's supplemental 2026-27 materials coverage artifacts.

The official public Brown Bookstore selector was checked on 2026-09-28 and
exposed only a Fall 2026 term option. This importer records every Winter 2027
and Spring 2027 course identity as source-access-limited, and inventories
separately checked public course-site materials. It never converts the missing
Store term selector into a no-material finding.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data/expansion/brown-additional-terms-materials-2026-27"
INVENTORY_PATH = ROOT / "data/expansion/brown-cab-2026-27/brown-courses.json.xz"
OPTIONS_PATH = DATA_DIR / "bookstore-term-options.json"
LEDGER_PATH = DATA_DIR / "brown-additional-terms-materials.json.xz"
PUBLIC_MATERIALS_PATH = DATA_DIR / "brown-public-course-materials.json"
MANIFEST_PATH = DATA_DIR / "manifest.json"
BOOKSTORE_URL = "https://www.shopbrown.com/adoption-search"
API_URL = (
    "https://www.shopbrown.com/sca-dev-2022-1-0/extensions/"
    "CampusStores/AdoptionSearchExtension/1.2.6/services/AdoptionSearch.Service.ss"
)
TARGET_TERMS = {"202615": "Winter 2027", "202620": "Spring 2027"}
CHECKED_ON = date.today().isoformat()
LIMITATION = (
    "The official Brown Bookstore public term selector returned only the 2026 Fall Brown option. "
    "No Winter 2027 or Spring 2027 course selector/adoption request was made; this is an access/coverage "
    "gap and does not mean the course has no books or other materials."
)


def read_xz_json(path: Path) -> Any:
    return json.loads(lzma.decompress(path.read_bytes()).decode("utf-8"))


def write_xz_json(path: Path, value: Any) -> tuple[int, str]:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = lzma.compress(raw, preset=9)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compressed)
    return len(compressed), hashlib.sha256(compressed).hexdigest()


def build_ledger(inventory: dict[str, Any], options_evidence: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    observed_options = options_evidence.get("observed_options", [])
    names = {str(option.get("name", "")) for option in observed_options if isinstance(option, dict)}
    if not names or names != {"2026 Fall Brown"}:
        raise ValueError("Saved Brown Bookstore term evidence no longer matches the checked Fall-only result")

    rows: list[dict[str, Any]] = []
    term_counts: Counter[str] = Counter()
    section_counts: Counter[str] = Counter()
    for course in inventory.get("courses", []):
        checks = []
        for offering in course.get("term_offerings", []):
            term_code = str(offering.get("term_code") or "")
            if term_code not in TARGET_TERMS:
                continue
            sections = offering.get("sections") or []
            crns = sorted({str(section.get("crn")) for section in sections if section.get("crn")})
            term_name = TARGET_TERMS[term_code]
            term_counts[term_code] += 1
            section_counts[term_code] += len(sections)
            checks.append({
                "term_code": term_code,
                "term_name": term_name,
                "section_crns": crns,
                "status": "source-access-limited",
                "actual_materials_search_performed": False,
                "materials": [],
                "checked_on": options_evidence["checked_on"],
                "checked_source": {
                    "source_title": "Brown Bookstore public adoption search term selector",
                    "source_url": BOOKSTORE_URL,
                    "source_api_url": API_URL,
                    "request_params": options_evidence["request_params"],
                    "evidence_excerpt": options_evidence["evidence_excerpt"],
                    "evidence_location": "adoptionSearchParam.Options returned by public searchAdoptionParameters API call",
                    "checked_on": options_evidence["checked_on"],
                },
                "gap": LIMITATION,
            })
        if checks:
            rows.append({
                "course_key": str(course["course_key"]),
                "course_code": str(course.get("code") or ""),
                "course_title": str(course.get("title") or ""),
                "status": "source-access-limited",
                "status_evidence": LIMITATION,
                "checked_on": options_evidence["checked_on"],
                "term_checks": checks,
            })

    rows.sort(key=lambda row: row["course_key"])
    if len({row["course_key"] for row in rows}) != len(rows):
        raise ValueError("Supplemental ledger must contain one row per canonical Brown course_key")
    summary = {
        "course_rows": len(rows),
        "course_rows_with_winter_2027": sum(any(check["term_code"] == "202615" for check in row["term_checks"]) for row in rows),
        "course_rows_with_spring_2027": sum(any(check["term_code"] == "202620" for check in row["term_checks"]) for row in rows),
        "course_term_offering_rows": sum(len(row["term_checks"]) for row in rows),
        "section_rows_by_term": dict(sorted(section_counts.items())),
        "course_term_rows_by_term": dict(sorted(term_counts.items())),
        "status_counts": dict(Counter(row["status"] for row in rows)),
        "named_material_links_added": 0,
        "course_keys_with_new_named_materials": 0,
        "materials_search_performed": False,
    }
    return rows, summary


def build_artifacts(root: Path = ROOT) -> dict[str, Any]:
    data_dir = root / "data/expansion/brown-additional-terms-materials-2026-27"
    inventory = read_xz_json(root / "data/expansion/brown-cab-2026-27/brown-courses.json.xz")
    options_path = data_dir / "bookstore-term-options.json"
    options = json.loads(options_path.read_text(encoding="utf-8"))
    public_materials_path = data_dir / "brown-public-course-materials.json"
    public_materials = json.loads(public_materials_path.read_text(encoding="utf-8"))
    rows, summary = build_ledger(inventory, options)
    public_rows = public_materials.get("materials", [])
    if len({row.get("course_key") for row in public_rows}) != len(public_rows):
        raise ValueError("Public Brown materials must contain one row per canonical course_key")
    public_material_records = [material for row in public_rows for material in row.get("materials", [])]
    named_books = [material for material in public_material_records if material.get("is_book") is True]
    public_summary = {
        "course_rows": len(public_rows),
        "status_counts": dict(sorted(Counter(row.get("status", "") for row in public_rows).items())),
        "public_material_records": len(public_material_records),
        "courses_with_material_evidence": sum(bool(row.get("materials")) for row in public_rows),
        "named_book_course_links": len(named_books),
        "unique_named_books_by_recurrence_key": len({material.get("recurrence_key") for material in named_books}),
        "course_keys_with_named_books": len({material.get("course_key") for material in named_books}),
        "scheduled_reading_records": sum(str(material.get("assignment_role", "")).startswith("Scheduled reading")
                                          for material in public_material_records),
        "supplemental_reading_records": sum(str(material.get("assignment_role", "")).startswith("Suplemental")
                                             for material in public_material_records),
        "checked_on": public_materials.get("checked_on"),
    }
    if public_summary["checked_on"] != options["checked_on"]:
        raise ValueError("Bookstore selector evidence and public course-site records must use the same checked date")
    ledger_path = data_dir / "brown-additional-terms-materials.json.xz"
    size, digest = write_xz_json(ledger_path, {
        "institution": "Brown University",
        "academic_year": "2026-27",
        "materials": rows,
    })
    manifest = {
        "institution": "Brown University",
        "academic_year": "2026-27",
        "scope": "Supplemental bookstore coverage for official Winter 2027 and Spring 2027 Brown course offerings, plus a bounded set of public current-term Brown CS course-site materials; the existing Fall 2026 bookstore scan remains in brown-cab-2026-27.",
        "checked_on": options["checked_on"],
        "source_url": BOOKSTORE_URL,
        "api_url": API_URL,
        "term_selector_request": options["request_params"],
        "observed_term_options": options["observed_options"],
        "access_limitation": LIMITATION,
        "public_course_materials_scope": public_materials.get("scope", ""),
        "public_course_materials_summary": public_summary,
        "related_official_material_sources": [
            {
                "source_title": "Courses @ Brown class syllabus action",
                "source_url": "https://cab.brown.edu/",
                "checked_on": "2026-09-27",
                "access_status": "Brown login required by the site action",
                "evidence_excerpt": "<a href=\"#\" data-action=\"login,fetch-syllabus\" data-crn=\"15141\" data-subj-code=\"AFRI\" data-crse-numb=\"0090\">Class Syllabus</a>",
                "evidence_location": "Previously saved AFRI 0090 source row in data/expansion/brown-cab-2026-27/brown-materials.json.xz",
            },
            {
                "source_title": "Brown University Library Course Reserves",
                "source_url": "https://lib.brown.edu/using-library/course-reserves",
                "checked_on": options["checked_on"],
                "access_status": "Course-specific lists are available to students through Canvas or Course Reserves login; no public all-course reading-list index was exposed on the checked page.",
                "evidence_excerpt": "Students enrolled in a course can access course-related resources electronically from the Canvas course page or from the Course Reserves website.",
                "evidence_location": "Students: Access Course Reserves section",
            },
            {
                "source_title": "Brown CourseTools current-term syllabus route probes",
                "source_url": "https://coursetools.brown.edu/syllabus/",
                "checked_on": options["checked_on"],
                "access_status": "Both direct current Fall 2026 syllabus probes redirected to Brown single sign-on; no course materials were received.",
                "probed_course_routes": [
                    "https://coursetools.brown.edu/syllabus/AFRI%3A0090%3A2026-Fall%3AS01",
                    "https://coursetools.brown.edu/syllabus/CSCI%3A0190%3A2026-Fall%3AS01",
                ],
                "redirect_destination_host": "sso.brown.edu",
            },
        ],
        "summary": summary,
        "files": [
            {
                "file": ledger_path.name,
                "records": len(rows),
                "compressed_bytes": size,
                "compressed_sha256": digest,
                "collection": "supplemental non-Fall course materials coverage",
            },
            {
                "file": public_materials_path.name,
                "records": len(public_rows),
                "material_records": len(public_material_records),
                "bytes": public_materials_path.stat().st_size,
                "sha256": hashlib.sha256(public_materials_path.read_bytes()).hexdigest(),
                "collection": "public course-site material citations and access statuses",
            },
            {
                "file": options_path.name,
                "records": len(options.get("observed_options", [])),
                "bytes": options_path.stat().st_size,
                "sha256": hashlib.sha256(options_path.read_bytes()).hexdigest(),
                "collection": "saved official bookstore term-selector response evidence",
            },
        ],
        "knowledge_processed": False,
    }
    (data_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    result = build_artifacts(args.root)
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
