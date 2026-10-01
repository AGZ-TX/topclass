#!/usr/bin/env python3
"""Add reviewable subject-area and cross-cutting expertise candidates to a catalog."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY_PATH = ROOT / "data" / "expansion" / "expertise-taxonomy-v1.json"


def contains(text: str, term: str) -> bool:
    text = " ".join(text.replace("\u200b", "").casefold().split())
    term = " ".join(term.replace("\u200b", "").casefold().split())
    if not term:
        return False
    if " " in term or "-" in term or "&" in term:
        return term in text
    return re.search(rf"\b{re.escape(term)}\b", text) is not None


def department_labels(course: dict[str, Any]) -> list[str]:
    values = [course.get("catalog_department", ""), course.get("academic_subject", ""),
              course.get("subject_code", "")]
    values.extend(course.get("subject_areas", []) if isinstance(course.get("subject_areas"), list) else [])
    for department in course.get("departments", []):
        if isinstance(department, dict):
            values.extend((department.get("displayName", ""), department.get("name", ""),
                           department.get("id", ""), department.get("sisId", "")))
        elif isinstance(department, str):
            values.append(department)
    return list(dict.fromkeys(value.strip() for value in values if isinstance(value, str) and value.strip()))


def school_labels(course: dict[str, Any]) -> list[str]:
    values = [course.get(key, "") for key in ("school", "college")]
    return list(dict.fromkeys(value.strip() for value in values
                              if isinstance(value, str) and value.strip()))


def course_code(course: dict[str, Any]) -> Any:
    return course.get("code") or course.get("course_code")


def course_title(course: dict[str, Any]) -> Any:
    return course.get("title") or course.get("course_title")


def classify_course(course: dict[str, Any], taxonomy: dict[str, Any]) -> dict[str, Any]:
    departments = department_labels(course)
    schools = school_labels(course)
    department_text = " | ".join(departments)
    scope_text = " | ".join(schools)
    code = course_code(course)
    title = course_title(course)
    title_text = " | ".join(str(value or "") for value in (code, title, course.get("subject_code")))
    content_text = " | ".join(str(value or "") for value in
                              (code, title, course.get("description"), course.get("subject_code")))
    matched_areas = []
    for area in taxonomy["academic_areas"]:
        department_matches = sorted({term for term in area["department_terms"]
                                     if contains(department_text, term)})
        title_matches = sorted({term for term in area["department_terms"]
                                if contains(title_text, term)})
        scope_matches = sorted({term for term in area["department_terms"]
                                if contains(scope_text, term)})
        if department_matches or title_matches or scope_matches:
            matched_areas.append({
                "id": area["id"], "label": area["label"],
                "matched_department_terms": department_matches,
                "matched_title_terms": title_matches,
                "matched_school_or_program_terms": scope_matches,
                "basis": ("official_department" if department_matches else
                         "official_school" if scope_matches else
                         "course_title_or_subject_code"),
            })

    parse_status = str(course.get("parse_status") or course.get("catalog_description_status") or "").casefold()
    parse_needs_review = parse_status in {
        "needs-review", "source-page-unavailable", "unparsed", "incomplete", "title-only-reference",
    }
    unmatched = not matched_areas
    if unmatched:
        matched_areas = [{"id": "other-academic-subject", "label": "Other academic subject",
                          "matched_department_terms": [], "matched_title_terms": [],
                          "basis": "unmapped"}]
    matched_areas.sort(key=lambda area: (
        area["id"] == "interdisciplinary-general",
        {"official_department": 0, "official_school": 1,
         "course_title_or_subject_code": 2, "unmapped": 3}.get(area["basis"], 2),
        area["id"],
    ))

    expertise_tags = []
    for domain in taxonomy["expertise_domains"]:
        matches = sorted({term for term in domain["terms"] if contains(content_text, term)})
        if matches:
            expertise_tags.append({"id": domain["id"], "label": domain["label"],
                                  "matched_terms": matches})

    return {
        "institution": course.get("institution") or course.get("university"),
        "code": code,
        "title": title,
        "course_record_id": course.get("course_record_id", ""),
        "source_urls": course.get("source_urls") or ([course["source_url"]] if course.get("source_url") else []),
        "academic_areas": matched_areas,
        "primary_academic_area": matched_areas[0]["id"],
        "expertise_tags": expertise_tags,
        "classification_method": "department-name and course-text rules v1",
        "classification_status": "needs-review" if unmatched or parse_needs_review else "candidate",
        "classification_evidence": {
            "official_department_labels": departments,
            "official_school_labels": schools,
            "title_fields_used": [field for field, value in (("code" if course.get("code") else "course_code", code),
                                                               ("title" if course.get("title") else "course_title", title),
                                                               ("subject_code", course.get("subject_code"))) if value],
            "expertise_text_fields_used": [field for field, value in (
                ("code" if course.get("code") else "course_code", code),
                ("title" if course.get("title") else "course_title", title),
                ("description", course.get("description")),
                ("subject_code", course.get("subject_code"))) if value],
            "source_parse_status": course.get("parse_status") or course.get("catalog_description_status"),
        },
    }


def classify_inventory(source_dir: Path, taxonomy_path: Path = TAXONOMY_PATH) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    output_manifest = {key: value for key, value in manifest.items() if key != "files"}
    output_manifest["classification_version"] = taxonomy["version"]
    output_manifest["classification_note"] = taxonomy["review_policy"]
    files = []
    for entry in manifest["files"]:
        if entry.get("collection", "courses") != "courses":
            continue
        compressed = (source_dir / entry["file"]).read_bytes()
        if hashlib.sha256(compressed).hexdigest() != entry["compressed_sha256"]:
            raise ValueError(f"SHA-256 mismatch: {entry['file']}")
        payload = json.loads(lzma.decompress(compressed))
        rows = payload["courses"]
        counts: Counter[str] = Counter()
        tag_counts: Counter[str] = Counter()
        status_counts: Counter[str] = Counter()
        classification_rows = []
        for row in rows:
            classification = classify_course(row, taxonomy)
            counts[classification["primary_academic_area"]] += 1
            tag_counts.update(tag["id"] for tag in classification["expertise_tags"])
            status_counts[classification["classification_status"]] += 1
            classification_rows.append({
                key: row.get(key) for key in (
                    "course_key", "institution", "course_record_id", "code", "title",
                    "subject_code", "catalog_department", "career", "college", "source_urls"
                )
            } | classification)
        output = {"institution": payload["institution"], "classifications": classification_rows}
        raw = (json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        data = lzma.compress(raw, preset=6)
        files.append({"file": entry["file"], "institution": entry.get("institution", payload.get("institution", "")),
                      "records": len(rows), "primary_area_counts": dict(sorted(counts.items())),
                      "expertise_tag_counts": dict(sorted(tag_counts.items())),
                      "classification_status_counts": dict(sorted(status_counts.items())),
                      "review_needed": status_counts.get("needs-review", 0),
                      "unmapped_area_count": counts.get("other-academic-subject", 0),
                      "compressed_bytes": len(data), "compressed_sha256": hashlib.sha256(data).hexdigest(),
                      "data": data})
    output_manifest["files"] = [{key: value for key, value in entry.items() if key != "data"}
                                for entry in files]
    return output_manifest, files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path,
                        default=ROOT / "data" / "expansion" / "course-inventory-2026-27")
    parser.add_argument("--out", type=Path,
                        default=ROOT / "data" / "expansion" / "classified-2026-27")
    args = parser.parse_args()
    try:
        manifest, files = classify_inventory(args.source)
        out = args.out.resolve()
        if out.exists() and any(out.iterdir()):
            raise ValueError(f"Choose a new or empty output directory: {out}")
        out.mkdir(parents=True, exist_ok=True)
        for entry in files:
            (out / entry["file"]).write_bytes(entry["data"])
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
        print(f"Classified {sum(x['records'] for x in manifest['files'])} catalog courses to {out}")
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
