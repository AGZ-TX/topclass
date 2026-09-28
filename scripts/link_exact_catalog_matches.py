#!/usr/bin/env python3
"""Transfer reviewable area labels across exact Harvard-MIT course identities."""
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


def read_file(folder: Path, entry: dict[str, Any], field: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    compressed = (folder / entry["file"]).read_bytes()
    if hashlib.sha256(compressed).hexdigest() != entry["compressed_sha256"]:
        raise ValueError(f"SHA-256 mismatch: {folder / entry['file']}")
    payload = json.loads(lzma.decompress(compressed))
    rows = payload.get(field)
    if not isinstance(rows, list) or len(rows) != entry["records"]:
        raise ValueError(f"Record count mismatch: {folder / entry['file']}")
    return payload, rows


def normalized_code(value: str) -> str:
    value = re.sub(r"^MIT\s+", "", value.strip(), flags=re.I)
    value = re.sub(r"\s*\.\s*", ".", value)
    return re.sub(r"\s+", "", value).casefold()


def normalized_title(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())


def identity_key(course: dict[str, Any]) -> tuple[str, str]:
    return normalized_code(str(course.get("code") or "")), normalized_title(str(course.get("title") or ""))


def link_classifications(target_courses: list[dict[str, Any]], target_labels: list[dict[str, Any]],
                         reference_courses: list[dict[str, Any]], reference_labels: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    reference_by_identity: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    reference_by_code: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    reference_by_subject: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    reference_label_map = {row["course_key"]: row for row in reference_labels}
    for course in reference_courses:
        label = reference_label_map[course["course_key"]]
        reference_by_identity.setdefault(identity_key(course), []).append((course, label))
        reference_by_code.setdefault(normalized_code(str(course.get("code") or "")), []).append((course, label))
        reference_by_subject.setdefault(str(course.get("subject_code") or "").casefold(), []).append((course, label))

    prefix_areas: dict[str, tuple[str, str, int, list[str]]] = {}
    for subject, members in reference_by_subject.items():
        areas = {label["primary_academic_area"] for _, label in members}
        if len(areas) != 1 or not subject:
            continue
        area_id = next(iter(areas))
        area_label = next((area["label"] for _, label in members for area in label["academic_areas"]
                           if area["id"] == area_id), area_id)
        source_urls = sorted({course.get("source_url", "") for course, _ in members if course.get("source_url")})
        prefix_areas[subject] = (area_id, area_label, len(members), source_urls)

    target_course_map = {row["course_key"]: row for row in target_courses}
    linked = 0
    output: list[dict[str, Any]] = []
    for label in target_labels:
        course = target_course_map[label["course_key"]]
        candidates = reference_by_identity.get(identity_key(course), [])
        basis = ["normalized course code", "normalized exact title"]
        title_equal = True
        if len(candidates) != 1:
            code_candidates = reference_by_code.get(normalized_code(str(course.get("code") or "")), [])
            if len(code_candidates) == 1:
                candidates = code_candidates
                basis = ["normalized course code"]
                title_equal = False
            else:
                candidates = []
        if course.get("catalog_department") == "Mass Institute of Technology" and len(candidates) == 1:
            reference_course, reference_label = candidates[0]
            # Exact code and title transfer the full candidate classification.
            # A unique code with a changed title transfers the area as a review
            # candidate and keeps the title conflict visible.
            label = dict(label)
            label["academic_areas"] = reference_label["academic_areas"]
            label["primary_academic_area"] = reference_label["primary_academic_area"]
            label["expertise_tags"] = reference_label["expertise_tags"]
            label["classification_status"] = "candidate" if title_equal else "needs-review"
            label["classification_method"] = (
                "exact MIT course-code-and-title match; area labels inherited from the MIT catalog classification"
                if title_equal else
                "unique MIT course-code match with title difference; area label is a review candidate"
            )
            evidence = dict(label.get("classification_evidence", {}))
            evidence["cross_catalog_identity_match"] = {
                "institution": reference_course.get("institution", "Massachusetts Institute of Technology"),
                "course_key": reference_course["course_key"],
                "code": reference_course["code"],
                "title": reference_course["title"],
                "match_fields": basis,
                "title_equal": title_equal,
                "source_url": reference_course.get("source_url", ""),
            }
            label["classification_evidence"] = evidence
            linked += 1
        elif course.get("catalog_department") == "Mass Institute of Technology" and not candidates:
            raw_code = str(course.get("code") or "")
            match = re.match(r"^MIT\s+(.+)$", raw_code, flags=re.I)
            if match:
                mit_code = re.sub(r"\s*\.\s*", ".", match.group(1).strip())
                prefix = mit_code.split(".", 1)[0].replace(" ", "").casefold()
                prefix_match = prefix_areas.get(prefix)
                if prefix_match:
                    area_id, area_label, source_course_count, source_urls = prefix_match
                    label = dict(label)
                    existing_areas = list(label.get("academic_areas", []))
                    if not any(area.get("id") == area_id for area in existing_areas):
                        existing_areas.append({
                            "id": area_id, "label": area_label,
                            "matched_department_terms": [], "matched_title_terms": [],
                            "basis": "MIT numeric subject-code prefix; exact course identity not established",
                        })
                    label["academic_areas"] = existing_areas
                    label["primary_academic_area"] = area_id
                    label["classification_status"] = "needs-review"
                    label["classification_method"] = "MIT subject-code prefix mapped from current MIT catalog classifications; exact course identity not established"
                    evidence = dict(label.get("classification_evidence", {}))
                    evidence["cross_catalog_department_prefix"] = {
                        "institution": "Massachusetts Institute of Technology",
                        "subject_code": prefix,
                        "primary_academic_area": area_id,
                        "reference_course_count": source_course_count,
                        "source_urls": source_urls,
                    }
                    label["classification_evidence"] = evidence
        output.append(label)
    return output, linked


def update_harvard_index(root: Path) -> int:
    target_dir = root / "classified-harvard-2026-27"
    reference_dir = root / "classified-mit-2026-27"
    target_inventory_dir = root / "harvard-offerings-2026-27"
    reference_inventory_dir = root / "mit-catalog-2026-27"
    target_manifest_path = target_dir / "manifest.json"
    target_manifest = json.loads(target_manifest_path.read_text(encoding="utf-8"))
    reference_manifest = json.loads((reference_dir / "manifest.json").read_text(encoding="utf-8"))
    target_entries = {item["file"]: item for item in target_manifest["files"]}
    reference_entries = {item["file"]: item for item in reference_manifest["files"]}
    target_inventory_manifest = json.loads((target_inventory_dir / "manifest.json").read_text(encoding="utf-8"))
    reference_inventory_manifest = json.loads((reference_inventory_dir / "manifest.json").read_text(encoding="utf-8"))
    target_course_entries = {item["file"]: item for item in target_inventory_manifest["files"]}
    reference_course_entries = {item["file"]: item for item in reference_inventory_manifest["files"]}
    linked_total = 0
    for filename, label_entry in target_entries.items():
        if filename not in target_course_entries:
            raise ValueError(f"Harvard inventory missing classification file {filename}")
        target_payload, target_labels = read_file(target_dir, label_entry, "classifications")
        target_inventory, target_courses = read_file(target_inventory_dir, target_course_entries[filename], "courses")
        if len(reference_entries) != 1 or len(reference_course_entries) != 1:
            raise ValueError("Expected one current MIT course inventory and classification file")
        ref_file = next(iter(reference_entries))
        reference_payload, reference_labels = read_file(reference_dir, reference_entries[ref_file], "classifications")
        ref_inventory_entry = reference_course_entries[ref_file]
        reference_inventory, reference_courses = read_file(reference_inventory_dir, ref_inventory_entry, "courses")
        updated, linked = link_classifications(target_courses, target_labels, reference_courses, reference_labels)
        linked_total += linked
        primary_counts = Counter(row["primary_academic_area"] for row in updated)
        expertise_counts = Counter(tag["id"] for row in updated for tag in row["expertise_tags"])
        payload = {"institution": target_payload["institution"], "classifications": updated}
        raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        entry = dict(label_entry)
        exact_matches = sum(
            row.get("classification_evidence", {}).get("cross_catalog_identity_match", {}).get("title_equal") is True
            for row in updated
        )
        entry.update({
            "primary_area_counts": dict(sorted(primary_counts.items())),
            "expertise_tag_counts": dict(sorted(expertise_counts.items())),
            "review_needed": sum(row["classification_status"] == "needs-review" for row in updated),
            "cross_catalog_identity_matches": linked,
            "cross_catalog_exact_matches": exact_matches,
            "cross_catalog_prefix_area_mappings": sum(
                "cross_catalog_department_prefix" in row.get("classification_evidence", {})
                for row in updated
            ),
            "compressed_bytes": len(compressed),
            "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
        })
        (target_dir / filename).write_bytes(compressed)
        target_manifest["files"] = [entry if item["file"] == filename else item
                                     for item in target_manifest["files"]]
    target_manifest["cross_catalog_classification_source"] = "Unique MIT code matches linked to Harvard cross-registration entries; code-only title conflicts remain flagged for review"
    target_manifest["cross_catalog_identity_match_count"] = linked_total
    target_manifest["cross_catalog_prefix_area_mapping_count"] = sum(
        entry.get("cross_catalog_prefix_area_mappings", 0) for entry in target_manifest["files"]
    )
    target_manifest_path.write_text(json.dumps(target_manifest, indent=2, ensure_ascii=False) + "\n",
                                    encoding="utf-8")
    return linked_total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "expansion")
    args = parser.parse_args()
    try:
        count = update_harvard_index(args.root)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(f"Linked {count} exact Harvard-MIT course identities")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
