#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path

from catalog_identity import resolve_institution
from course_map import load_course_map

ROOT = Path(__file__).resolve().parents[1]
UNIVERSITIES = ("Berkeley", "Brown", "Carnegie Mellon", "Columbia", "Cornell", "Dartmouth",
                "Harvard", "MIT", "Penn", "Princeton", "Stanford", "Yale")
UNKNOWN = {"", "unknown", "not mapped", "unmapped", "not stated", "none", "not researched"}


def mapped(value):
    if isinstance(value, str):
        return value.strip().casefold().replace("-", " ").replace("_", " ") not in UNKNOWN
    if isinstance(value, list):
        return any(mapped(item) for item in value)
    if isinstance(value, dict):
        return any(mapped(value.get(field)) for field in ("text", "description", "code", "title", "requirement"))
    return False


def has_program_role(course):
    if course.get("program") and course.get("program_requirement_group") and course.get("degree_role") and course.get("source_url"):
        return True
    relationships = course.get("program_requirements") or course.get("program_roles") or []
    if not isinstance(relationships, list):
        return False
    return any(isinstance(row, dict) and (row.get("program") or row.get("program_id") or row.get("program_name"))
               and row.get("requirement_group") and (row.get("source_url") or row.get("source_urls"))
               and (row.get("role") or row.get("degree_role") or row.get("requirement_role"))
               for row in relationships)


def coverage_report(courses, taxonomy, sources, as_of=None):
    keys = [row["course_key"] for row in courses]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate course keys in coverage input")
    if as_of is not None:
        date.fromisoformat(as_of)
    institutions = {resolve_institution(name)["institution_id"]: resolve_institution(name)
                    for name in UNIVERSITIES}
    groups = {key: [] for key in institutions}
    for course in courses:
        identity = resolve_institution(course.get("institution") or course.get("university") or "")
        key = identity["institution_id"]
        if key not in groups:
            raise ValueError(f"Institution outside the approved 12-university scope: {course.get('institution')}")
        groups[key].append(course)
    summaries, matrix, queue = [], [], []
    for key, identity in sorted(institutions.items()):
        rows = groups[key]
        statuses = Counter((row.get("course_materials") or {}).get("status", "not-researched") for row in rows)
        labels = Counter(row.get("classification_status", "needs-review") for row in rows)
        areas = Counter(tag["id"] for row in rows for tag in row.get("academic_areas", []))
        schools = Counter(str(row.get("school") or row.get("college") or row.get("school_id"))
                          for row in rows if row.get("school") or row.get("college") or row.get("school_id"))
        inventories = sorted({record["inventory"] for row in rows for record in row.get("source_records", [])
                              if record.get("inventory")})
        prerequisites = sum(mapped(row.get("prerequisites") or row.get("prerequisite")) for row in rows)
        program_roles = sum(has_program_role(row) for row in rows)
        descriptions = sum(mapped(row.get("description")) for row in rows)
        summary = {"institution_id": key, "name": identity["institution_name"], "course_identities": len(rows),
                   "official_course_denominator": None, "scope_state": "not-verified-complete",
                   "inventories": inventories, "observed_school_labels": dict(sorted(schools.items())),
                   "classification_status_counts": dict(sorted(labels.items())),
                   "materials_status_counts": dict(sorted(statuses.items())),
                   "descriptions_present": descriptions, "prerequisites_mapped": prerequisites,
                   "program_roles_mapped": program_roles,
                   "material_records_present": sum(bool((row.get("course_materials") or {}).get("materials")) for row in rows)}
        summaries.append(summary)
        for area in taxonomy["academic_areas"]:
            count = areas[area["id"]]
            matrix.append({"institution_id": key, "area_id": area["id"], "course_identities": count,
                           "state": "observed-candidate-labels" if count else "not-observed-in-map",
                           "applicability": "not-established", "official_course_denominator": None})
        actions = [(0, "verify-official-scope", None),
                   (1, "review-classifications", labels.get("needs-review", 0)),
                   (2, "capture-course-descriptions", len(rows) - descriptions),
                   (3, "map-prerequisites", len(rows) - prerequisites),
                   (4, "map-program-requirements", len(rows) - program_roles),
                   (5, "resolve-source-access", statuses.get("source-access-limited", 0)),
                   (6, "research-materials", statuses.get("not-researched", 0))]
        for priority, action, count in actions:
            if count is None or count:
                queue.append({"priority": priority, "institution_id": key, "action": action,
                              "observed_records_affected": count,
                              "source_inventories": inventories,
                              "state": "research-needed"})
    checked_sources = []
    for source in sources:
        entry = dict(source)
        checked = source.get("checked_on")
        entry["age_days"] = ((date.fromisoformat(as_of) - date.fromisoformat(checked)).days
                             if as_of and checked else None)
        entry["freshness_state"] = "dated-snapshot" if checked else "capture-date-unknown"
        checked_sources.append(entry)
    digest = hashlib.sha256()
    digest.update(b"[")
    for index, course in enumerate(courses):
        if index:
            digest.update(b",")
        digest.update(json.dumps(course, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())
    digest.update(b"]")
    return {"report_version": "1", "as_of": as_of, "course_identities": len(courses),
            "map_fingerprint": digest.hexdigest(),
            "complete_university_coverage": False,
            "limits": ["Official school/program/course denominators have not been established.",
                       "A missing subject cell does not prove a university lacks that subject.",
                       "Observed label/evidence counts are not complete university coverage.",
                       "A missing book citation does not mean no learning materials exist.",
                       "The preserved 366-course historical baseline is separate from this expansion report."],
            "institutions": summaries, "subject_matrix": matrix, "sources": checked_sources,
            "research_queue": sorted(queue, key=lambda row: (row["priority"], row["institution_id"]))}


def source_scopes(root):
    index = json.loads((root / "catalog-datasets-2026-27.json").read_text(encoding="utf-8"))
    result = []
    for pair in index["dataset_pairs"]:
        path = root / pair["inventory"] / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        result.append({"inventory": pair["inventory"], "scope": pair["scope"],
                       "manifest": str(path.relative_to(root)),
                       "manifest_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                       "catalog_year": manifest.get("catalog_year"),
                       "checked_on": manifest.get("checked_on") or manifest.get("snapshot_date"),
                       "snapshot_date": index.get("snapshot_date"),
                       "declared_scope_and_limits": {key: value for key, value in manifest.items()
                                                     if any(term in key for term in ("scope", "limit", "access", "note"))},
                       "source_urls": manifest.get("source_urls") or ([manifest["source_url"]] if manifest.get("source_url") else []),
                       "saved_source_scopes": manifest.get("sources", manifest.get("source_views", [])),
                       "scope_state": "not-verified-complete"})
    return result


def main():
    parser = argparse.ArgumentParser(description="Report saved map coverage and research gaps without claiming completeness.")
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "expansion")
    parser.add_argument("--as-of", help="ISO date for reproducible source-age calculations")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    try:
        reviews = json.loads(args.reviews.read_text(encoding="utf-8")) if args.reviews else None
        rows = load_course_map(args.root, reviews=reviews)
        taxonomy = json.loads((args.root / "expertise-taxonomy-v1.json").read_text(encoding="utf-8"))
        report = coverage_report(rows, taxonomy, source_scopes(args.root), args.as_of)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"saved": str(args.out), "course_identities": len(rows),
                          "institutions": len(report["institutions"]),
                          "complete_university_coverage": False}))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")


if __name__ == "__main__":
    main()
