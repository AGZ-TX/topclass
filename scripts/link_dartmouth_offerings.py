#!/usr/bin/env python3
"""Link Fall 2026 course classifications to Dartmouth's annual ORC catalog."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def normalized_code(value: str) -> str:
    value = " ".join(value.upper().split())
    match = re.match(r"^([A-Z&]+)\s+([0-9]+)(.*)$", value)
    if not match:
        return re.sub(r"\s+", "", value)
    number = str(int(match.group(2)))
    suffix = re.sub(r"\s+", "", match.group(3))
    return match.group(1) + number + suffix


def normalized_title(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())


def read_rows(directory: Path, collection: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    entry = next((item for item in manifest["files"] if item.get("collection") == collection), None)
    if entry is None and len(manifest["files"]) == 1:
        entry = manifest["files"][0]
    if entry is None:
        raise ValueError(f"No {collection} file in {directory / 'manifest.json'}")
    compressed = (directory / entry["file"]).read_bytes()
    if hashlib.sha256(compressed).hexdigest() != entry["compressed_sha256"]:
        raise ValueError(f"SHA-256 mismatch: {directory / entry['file']}")
    payload = json.loads(lzma.decompress(compressed))
    rows = payload.get(collection)
    if not isinstance(rows, list) or len(rows) != entry["records"]:
        raise ValueError(f"Record count mismatch: {directory / entry['file']}")
    return entry, rows


def link_offerings(annual_courses: list[dict[str, Any]], annual_labels: list[dict[str, Any]],
                   term_courses: list[dict[str, Any]], term_labels: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    annual_label_map = {row["course_key"]: row for row in annual_labels}
    by_identity: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    by_code: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    by_prefix: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for course in annual_courses:
        label = annual_label_map[course["course_key"]]
        code = normalized_code(str(course.get("code") or ""))
        title = normalized_title(str(course.get("title") or ""))
        by_identity[(code, title)].append((course, label))
        by_code[code].append((course, label))
        prefix_match = re.match(r"^([A-Z&]+)", str(course.get("code") or "").upper())
        if prefix_match:
            by_prefix[prefix_match.group(1).casefold()].append((course, label))

    # A department-code prefix can be used only when the current official ORC
    # catalog has one primary academic area across every course under that code.
    prefix_areas: dict[str, tuple[str, str, int, list[str]]] = {}
    for prefix, members in by_prefix.items():
        area_ids = {label["primary_academic_area"] for _, label in members}
        if len(area_ids) != 1:
            continue
        area_id = next(iter(area_ids))
        area_label = next((area["label"] for _, label in members for area in label["academic_areas"]
                           if area["id"] == area_id), area_id)
        urls = sorted({url for course, _ in members for url in course.get("source_urls", [])})
        prefix_areas[prefix] = (area_id, area_label, len(members), urls)

    term_course_map = {row["course_key"]: row for row in term_courses}
    linked_exact = linked_code_only = linked_prefix = 0
    output = []
    for original_label in term_labels:
        course = term_course_map[original_label["course_key"]]
        code = normalized_code(str(course.get("code") or ""))
        title = normalized_title(str(course.get("title") or ""))
        candidates = by_identity.get((code, title), [])
        basis = ["normalized course code", "normalized exact title"]
        code_only = False
        if len(candidates) != 1:
            code_candidates = by_code.get(code, [])
            if len(code_candidates) == 1:
                candidates = code_candidates
                basis = ["normalized course code"]
                code_only = True
            else:
                candidates = []

        label = dict(original_label)
        if len(candidates) == 1:
            reference_course, reference_label = candidates[0]
            label["academic_areas"] = reference_label["academic_areas"]
            label["primary_academic_area"] = reference_label["primary_academic_area"]
            label["expertise_tags"] = reference_label["expertise_tags"]
            label["classification_status"] = "needs-review" if code_only else "candidate"
            label["classification_method"] = (
                "Dartmouth Fall roster exact code-and-title match to annual ORC course"
                if not code_only else
                "Dartmouth Fall roster unique course-code match to annual ORC; title differs"
            )
            label.setdefault("classification_evidence", {})
            label["classification_evidence"]["cross_catalog_identity_match"] = {
                "institution": "Dartmouth College",
                "course_key": reference_course["course_key"],
                "code": reference_course["code"],
                "title": reference_course["title"],
                "match_fields": basis,
                "title_equal": not code_only,
                "source_urls": reference_course.get("source_urls", []),
            }
            if code_only:
                linked_code_only += 1
            else:
                linked_exact += 1
        else:
            prefix_match = re.match(r"^([A-Z&]+)", str(course.get("code") or "").upper())
            prefix = prefix_match.group(1).casefold() if prefix_match else ""
            mapping = prefix_areas.get(prefix)
            if mapping:
                area_id, area_label, source_count, source_urls = mapping
                areas = list(label.get("academic_areas", []))
                if not any(area.get("id") == area_id for area in areas):
                    areas.append({"id": area_id, "label": area_label,
                                  "matched_department_terms": [], "matched_title_terms": [],
                                  "basis": "unique Dartmouth ORC subject-code-prefix area; exact course identity not established"})
                label["academic_areas"] = areas
                label["primary_academic_area"] = area_id
                label["classification_status"] = "needs-review"
                label["classification_method"] = "Dartmouth ORC subject-code prefix mapped from the annual catalog; exact course identity not established"
                label.setdefault("classification_evidence", {})
                label["classification_evidence"]["cross_catalog_department_prefix"] = {
                    "institution": "Dartmouth College", "subject_code_prefix": prefix,
                    "primary_academic_area": area_id, "reference_course_count": source_count,
                    "source_urls": source_urls,
                }
                linked_prefix += 1
        output.append(label)

    return output, {"exact_identity_matches": linked_exact, "code_only_matches": linked_code_only,
                    "unique_prefix_area_mappings": linked_prefix}


def update_fall_index(root: Path) -> dict[str, int]:
    annual_inventory_dir = root / "dartmouth-catalog-2026-27"
    annual_class_dir = root / "classified-dartmouth-2026-27"
    term_inventory_dir = root / "dartmouth-fall-2026"
    term_class_dir = root / "classified-dartmouth-fa26"
    _, annual_courses = read_rows(annual_inventory_dir, "courses")
    _, annual_labels = read_rows(annual_class_dir, "classifications")
    term_entry, term_courses = read_rows(term_inventory_dir, "courses")
    term_manifest = json.loads((term_inventory_dir / "manifest.json").read_text(encoding="utf-8"))
    class_manifest = json.loads((term_class_dir / "manifest.json").read_text(encoding="utf-8"))
    label_entry = next(item for item in class_manifest["files"] if item["file"] == term_entry["file"])
    term_payload, term_labels = read_rows(term_class_dir, "classifications")
    updated, counts = link_offerings(annual_courses, annual_labels, term_courses, term_labels)
    primary_counts = Counter(row["primary_academic_area"] for row in updated)
    tag_counts = Counter(tag["id"] for row in updated for tag in row["expertise_tags"])
    payload = {"institution": term_payload["institution"], "classifications": updated}
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    new_entry = dict(label_entry)
    new_entry.update({
        "primary_area_counts": dict(sorted(primary_counts.items())),
        "expertise_tag_counts": dict(sorted(tag_counts.items())),
        "review_needed": sum(row["classification_status"] == "needs-review" for row in updated),
        **counts,
        "compressed_bytes": len(compressed),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    })
    (term_class_dir / term_entry["file"]).write_bytes(compressed)
    class_manifest["files"] = [new_entry if item["file"] == term_entry["file"] else item
                                for item in class_manifest["files"]]
    class_manifest["cross_catalog_classification_source"] = "Dartmouth annual ORC course code and subject-prefix mapping; unmatched identities are left visible for review"
    class_manifest["cross_catalog_link_counts"] = counts
    (term_class_dir / "manifest.json").write_text(json.dumps(class_manifest, indent=2, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "expansion")
    args = parser.parse_args()
    try:
        counts = update_fall_index(args.root)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps(counts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
