#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from .course_map import load_course_map
except ImportError:
    from course_map import load_course_map

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = ROOT / "data" / "expansion" / "expertise-taxonomy-v1.json"
DATASET_INDEX = "catalog-datasets-2026-27.json"
PAIRS = [
    ("course-inventory-2026-27", "classified-2026-27"),
    ("mit-catalog-2026-27", "classified-mit-2026-27"),
    ("cmu-catalog-2026-27", "classified-cmu-2026-27"),
    ("cornell-roster-2026-27", "classified-cornell-fa26"),
    ("cornell-catalog-2026-27", "classified-cornell-catalog-2026-27"),
    ("penn-catalog-2026-27", "classified-penn-2026-27"),
    ("yale-catalog-2026-27", "classified-yale-2026-27"),
    ("harvard-offerings-2026-27", "classified-harvard-2026-27"),
    ("columbia-engineering-2026-27", "classified-columbia-2026-27"),
    ("columbia-other-schools-catalog-2026-27", "classified-columbia-other-schools-2026-27"),
    ("columbia-public-school-course-catalog-2026-27", "classified-columbia-public-schools-2026-27"),
    ("brown-cab-2026-27", "classified-brown-2026-27"),
    ("dartmouth-catalog-2026-27", "classified-dartmouth-2026-27"),
    ("dartmouth-fall-2026", "classified-dartmouth-fa26"),
    ("dartmouth-tuck-catalog-2026-27", "classified-dartmouth-tuck-2026-27"),
    ("dartmouth-geisel-md-2026-27", "classified-dartmouth-geisel-md-2026-27"),
    ("princeton-cs-fall-2026", "classified-princeton-cs-fa26"),
    ("princeton-ua-catalog-2026-27", "classified-princeton-ua-2026-27"),
    ("princeton-graduate-catalog-2026-27", "classified-princeton-grad-2026-27"),
    ("wcm-phs-course-catalog-undated", "classified-wcm-phs-course-catalog-undated"),
    ("wcm-pa-clinical-year-2026-27", "classified-wcm-pa-clinical-year-2026-27"),
]
MATERIAL_STATUSES = {
    "found", "searched-no-public-material", "source-access-limited", "ambiguous",
    "not-researched", "has-saved-reference-records", "explicit-no-textbook-stated",
    "searched-no-book-evidence",
}


def dataset_pairs(root: Path) -> list[tuple[str, str]]:
    index_path = root / DATASET_INDEX
    if not index_path.exists():
        return PAIRS
    index = json.loads(index_path.read_text(encoding="utf-8"))
    return [(row["inventory"], row["classification_index"])
            for row in index["dataset_pairs"]]


def checked_payload(folder: Path, file_entry: dict[str, Any], collection: str) -> dict[str, Any]:
    path = folder / file_entry["file"]
    compressed = path.read_bytes()
    if file_entry.get("compressed_bytes") is not None and len(compressed) != file_entry["compressed_bytes"]:
        raise ValueError(f"Compressed size mismatch: {path}")
    if hashlib.sha256(compressed).hexdigest() != file_entry["compressed_sha256"]:
        raise ValueError(f"SHA-256 mismatch: {path}")
    payload = json.loads(lzma.decompress(compressed))
    rows = payload.get(collection)
    if not isinstance(rows, list) or len(rows) != file_entry["records"]:
        raise ValueError(f"Collection count mismatch: {path} ({collection})")
    return payload


def verify_pair_payload(inventory: dict[str, Any], classified: dict[str, Any],
                        taxonomy: dict[str, Any]) -> dict[str, Any]:
    courses = inventory.get("courses")
    labels = classified.get("classifications")
    if not isinstance(courses, list) or not isinstance(labels, list):
        raise ValueError("Expected courses and classifications arrays")
    course_keys = [row.get("course_key") for row in courses]
    label_keys = [row.get("course_key") for row in labels]
    if any(not key for key in course_keys + label_keys):
        raise ValueError("Missing stable course_key")
    if len(set(course_keys)) != len(course_keys):
        raise ValueError("Duplicate course_key in source inventory")
    if len(set(label_keys)) != len(label_keys):
        raise ValueError("Duplicate course_key in classification index")
    if set(course_keys) != set(label_keys):
        raise ValueError("Classification index does not match source course keys")

    area_ids = {row["id"] for row in taxonomy["academic_areas"]}
    area_ids.add("other-academic-subject")
    expertise_ids = {row["id"] for row in taxonomy["expertise_domains"]}
    area_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()
    review_count = 0
    for row in labels:
        primary = row.get("primary_academic_area")
        if primary not in area_ids:
            raise ValueError(f"Unknown or missing academic area for {row['course_key']}")
        if row.get("classification_status") not in {"candidate", "needs-review"}:
            raise ValueError(f"Invalid classification status for {row['course_key']}")
        if any(area.get("id") not in area_ids for area in row.get("academic_areas", [])):
            raise ValueError(f"Unknown academic area candidate for {row['course_key']}")
        if row.get("primary_resolution") == "unresolved" and row.get("classification_status") != "needs-review":
            raise ValueError(f"Unresolved primary must need review: {row['course_key']}")
        area_counts[primary] += 1
        review_count += row["classification_status"] == "needs-review"
        for tag in row.get("expertise_tags", []):
            if tag.get("id") not in expertise_ids:
                raise ValueError(f"Unknown expertise tag for {row['course_key']}")
            tag_counts[tag["id"]] += 1
    return {"records": len(courses), "primary_area_counts": dict(sorted(area_counts.items())),
            "expertise_tag_counts": dict(sorted(tag_counts.items())),
            "review_needed": review_count}


def verify_taxonomy_version(classified_manifest: dict[str, Any], taxonomy: dict[str, Any]) -> None:
    expected = taxonomy.get("version")
    actual = classified_manifest.get("classification_version")
    if actual != expected:
        raise ValueError(f"Classification taxonomy version mismatch: expected {expected}, got {actual}")


def verify_material_payload(payload: dict[str, Any], manifest: dict[str, Any],
                            expected_course_keys: set[str]) -> dict[str, Any]:
    entries = payload.get("entries")
    if not isinstance(entries, list) or len(entries) != manifest.get("course_identity_entries"):
        raise ValueError("Materials ledger entry-count mismatch")
    keys = [row.get("course_key") for row in entries]
    if any(not key for key in keys) or len(set(keys)) != len(keys):
        raise ValueError("Materials ledger contains missing or duplicate course keys")
    if set(keys) != expected_course_keys:
        raise ValueError("Materials ledger course keys do not match the course map and v0.4 baseline")
    status_counts = Counter(row.get("status") for row in entries)
    if set(status_counts) - MATERIAL_STATUSES:
        raise ValueError(f"Materials ledger contains unknown statuses: {sorted(set(status_counts) - MATERIAL_STATUSES)}")
    if dict(sorted(status_counts.items())) != manifest.get("status_counts"):
        raise ValueError("Materials ledger status counts do not match its manifest")
    return {"course_identity_entries": len(entries),
            "entries_with_material_records": sum(bool(row.get("materials")) for row in entries),
            "status_counts": dict(sorted(status_counts.items())),
            "recurrent_resource_candidate_groups": len(payload.get("recurrent_resources", [])),
            "knowledge_corpus_processed": payload.get("knowledge_corpus_processed")}


def verify_material_index(root: Path, expected_course_keys: set[str]) -> dict[str, Any] | None:
    folder = root / "course-materials-2026-27"
    manifest_path = folder / "manifest.json"
    if not manifest_path.exists():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if len(manifest.get("files", [])) != 1:
        raise ValueError("Expected one consolidated materials file")
    entry = manifest["files"][0]
    compressed = (folder / entry["file"]).read_bytes()
    if entry.get("compressed_bytes") is not None and len(compressed) != entry["compressed_bytes"]:
        raise ValueError("Materials ledger compressed-size mismatch")
    if hashlib.sha256(compressed).hexdigest() != entry["compressed_sha256"]:
        raise ValueError("Materials ledger SHA-256 mismatch")
    payload = json.loads(lzma.decompress(compressed))
    if entry.get("records") != len(payload.get("entries", [])):
        raise ValueError("Materials ledger compressed record-count mismatch")
    return verify_material_payload(payload, manifest, expected_course_keys)


def verify_pair(root: Path, inventory_name: str, classified_name: str,
                taxonomy: dict[str, Any]) -> dict[str, Any]:
    inventory_dir, classified_dir = root / inventory_name, root / classified_name
    inventory_manifest = json.loads((inventory_dir / "manifest.json").read_text(encoding="utf-8"))
    classified_manifest = json.loads((classified_dir / "manifest.json").read_text(encoding="utf-8"))
    verify_taxonomy_version(classified_manifest, taxonomy)
    inventory_entries = [entry for entry in inventory_manifest["files"]
                         if entry.get("collection", "courses") == "courses"]
    classified_files = {entry["file"]: entry for entry in classified_manifest["files"]}
    matched = []
    for entry in inventory_entries:
        name = entry["file"]
        if name not in classified_files:
            raise ValueError(f"No classification output for {inventory_name}/{name}")
        inventory = checked_payload(inventory_dir, entry, "courses")
        classification_entry = classified_files[name]
        classified = checked_payload(classified_dir, classification_entry, "classifications")
        summary = verify_pair_payload(inventory, classified, taxonomy)
        summary["institution"] = inventory["institution"]
        summary["inventory"] = inventory_name
        summary["classification_index"] = classified_name
        matched.append(summary)
    if set(classified_files) != {entry["file"] for entry in inventory_entries}:
        raise ValueError(f"Unexpected classification file in {classified_name}")
    return {"datasets": matched}


def main() -> int:
    parser = argparse.ArgumentParser(description='Verify expanded catalog archives, course keys, and classification references.')
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "expansion")
    args = parser.parse_args()
    try:
        taxonomy = json.loads((args.root / "expertise-taxonomy-v1.json").read_text(encoding="utf-8"))
        pairs = dataset_pairs(args.root)
        results = [verify_pair(args.root, inventory, classified, taxonomy)
                   for inventory, classified in pairs]
        summaries = [item for result in results for item in result["datasets"]]
        total = sum(item["records"] for item in summaries)
        if not summaries:
            raise ValueError("No catalog datasets were verified")
        output = {"verified_dataset_pairs": len(pairs),
                  "verified_institution_files": len(summaries),
                  "course_records": total,
                  "review_needed": sum(item["review_needed"] for item in summaries),
                  "institutions": summaries}
        materials_manifest = args.root / "course-materials-2026-27" / "manifest.json"
        if materials_manifest.exists():
            course_keys = {row["course_key"] for row in load_course_map(args.root, include_materials=False)}
            expected = course_keys | {f"topclass-v0.4:C{index:03d}" for index in range(1, 367)}
            output["materials"] = verify_material_index(args.root, expected)
        print(json.dumps(output, indent=2, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
