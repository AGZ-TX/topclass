#!/usr/bin/env python3
"""Record catalog-description material evidence for Cornell annual-only courses.

Fall 2026 roster course keys keep their separate Store lookup status. This
supplement covers annual 2026-27 catalog identities absent from that roster and
does not infer that catalog inclusion is a term offering or that a catalog
description states all assigned materials.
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

try:
    from .cornell_catalog import DEFAULT_OUT as CATALOG_DIR, FALL_ROSTER_DIR
    from .cornell_materials import description_evidence
except ImportError:
    from cornell_catalog import DEFAULT_OUT as CATALOG_DIR, FALL_ROSTER_DIR
    from cornell_materials import description_evidence

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "expansion" / "cornell-catalog-materials-2026-27"


def load_courses(directory: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    courses: list[dict[str, Any]] = []
    for entry in manifest.get("files", []):
        raw = (directory / entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["compressed_sha256"]:
            raise ValueError(f"Catalog SHA-256 mismatch: {entry['file']}")
        payload = json.loads(lzma.decompress(raw))
        values = payload.get("courses", [])
        if len(values) != entry["records"]:
            raise ValueError(f"Catalog course count mismatch: {entry['file']}")
        courses.extend(values)
    keys = [row.get("course_key") for row in courses]
    if any(not key for key in keys) or len(keys) != len(set(keys)):
        raise ValueError("Catalog courses must have non-empty, unique course keys")
    return manifest, courses


def load_fall_roster_keys(directory: Path = FALL_ROSTER_DIR) -> set[str]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    keys: set[str] = set()
    for entry in manifest.get("files", []):
        raw = (directory / entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["compressed_sha256"]:
            raise ValueError(f"Fall roster SHA-256 mismatch: {entry['file']}")
        payload = json.loads(lzma.decompress(raw))
        rows = payload.get("courses", [])
        if len(rows) != entry["records"]:
            raise ValueError(f"Fall roster course count mismatch: {entry['file']}")
        keys.update(row["course_key"] for row in rows)
    return keys


def make_row(course: dict[str, Any], checked_on: str) -> dict[str, Any]:
    materials, statements = description_evidence(course, checked_on)
    if materials:
        status = "found"
        status_evidence = (
            "The 2026-27 annual catalog description explicitly names a material URL, ISBN, or quoted resource title. "
            "This does not establish a term-specific section assignment."
        )
    elif statements:
        status = "ambiguous"
        status_evidence = (
            "The annual catalog description mentions reading/material activity but does not individually identify "
            "a usable resource. No term-specific adoption is established."
        )
    else:
        status = "catalog-only"
        status_evidence = (
            "Only the annual catalog description was scanned; it contains no explicit material citation. "
            "This does not establish that the course has no books or readings."
        )
    excerpts = [item.get("evidence_excerpt", "") for item in materials]
    excerpts.extend(item.get("evidence_excerpt", "") for item in statements)
    links = course.get("source_urls") or ([course["source_url"]] if course.get("source_url") else [])
    return {
        "institution": "Cornell University",
        "course_key": course["course_key"],
        "course_record_id": course.get("course_record_id", ""),
        "course_code": course.get("code", ""),
        "course_title": course.get("title", ""),
        "catalog_year": "2026-27",
        "term": None,
        "status": status,
        "actual_materials_search_status": "not-researched",
        "status_evidence": status_evidence,
        "checked_on": checked_on,
        "materials": materials,
        "catalog_statements": statements,
        "sources_checked": [{
            "source_title": "Cornell University 2026-27 annual catalog course description",
            "source_type": "annual_catalog_description",
            "source_urls": links,
            "evidence_location": f"Official CourseLeaf Course Description; {course['course_key']}",
            "evidence_excerpt": excerpts[0] if excerpts else "No material-specific phrase found in the catalog description.",
            "source_scope": "Annual catalog only; not a term syllabus or section-level adoption record.",
            "checked_on": checked_on,
        }],
        "gaps": [
            "No course-specific Cornell Store or syllabus search was performed for this annual-only course record.",
            "Annual catalog inclusion does not establish that this course is scheduled in a term or what a section assigns.",
        ],
        "knowledge_processed": False,
    }


def build_material_ledger(catalog_courses: list[dict[str, Any]], roster_keys: set[str],
                          *, checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    annual_only = [course for course in catalog_courses if course["course_key"] not in roster_keys]
    rows = [make_row(course, checked_on) for course in annual_only]
    status_counts = Counter(row["status"] for row in rows)
    actual_counts = Counter(row["actual_materials_search_status"] for row in rows)
    manifest = {
        "institution": "Cornell University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "scope": "Annual-catalog course keys absent from the imported Cornell Fall 2026 Class Roster. The separate roster material ledger retains Store lookup evidence for roster-visible course identities.",
        "annual_catalog_course_keys": len(catalog_courses),
        "fall_roster_course_keys": len(roster_keys),
        "annual_catalog_only_course_keys": len(rows),
        "course_rows": len(rows),
        "unique_course_keys": len({row["course_key"] for row in rows}),
        "status_counts": dict(sorted(status_counts.items())),
        "actual_materials_search_status_counts": dict(sorted(actual_counts.items())),
        "courses_with_catalog_citations": sum(bool(row["materials"]) for row in rows),
        "catalog_material_items": sum(len(row["materials"]) for row in rows),
        "generic_catalog_statement_courses": sum(bool(row["catalog_statements"]) for row in rows),
        "generic_catalog_statement_excerpts": sum(len(row["catalog_statements"]) for row in rows),
        "store_or_syllabus_requests": 0,
        "no_material_inference": True,
        "source_manifest": "data/expansion/cornell-catalog-2026-27/manifest.json",
        "roster_manifest": "data/expansion/cornell-roster-2026-27/manifest.json",
        "limitations": [
            "Annual catalog records absent from the Fall 2026 roster are not necessarily unscheduled; they may be offered in another term or not scheduled in the 2026-27 year.",
            "No section-level Cornell Store, syllabus, library reserve, or LMS query was made for this annual-only subset.",
            "Catalog descriptions are not evidence that a specifically named work is required unless the source wording explicitly says so.",
        ],
    }
    return {"institution": "Cornell University", "materials": rows}, manifest


def write_ledger(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    filename = "cornell-catalog-materials.json.xz"
    (out_dir / filename).write_bytes(compressed)
    manifest["files"] = [{
        "file": filename,
        "collection": "materials",
        "records": len(payload["materials"]),
        "compressed_bytes": len(compressed),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=CATALOG_DIR)
    parser.add_argument("--roster", type=Path, default=FALL_ROSTER_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        _, catalog_courses = load_courses(args.catalog)
        roster_keys = load_fall_roster_keys(args.roster)
        payload, manifest = build_material_ledger(catalog_courses, roster_keys, checked_on=args.checked_on)
        write_ledger(args.out, payload, manifest)
        print(json.dumps({"course_rows": manifest["course_rows"],
                          "status_counts": manifest["status_counts"],
                          "catalog_material_items": manifest["catalog_material_items"],
                          "store_requests": manifest["store_or_syllabus_requests"]}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
