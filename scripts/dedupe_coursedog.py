#!/usr/bin/env python3
"""Create a lossless, provenance-preserving course view from Coursedog snapshots."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "data" / "expansion" / "coursedog-2026-27"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def core_record(row: dict[str, Any]) -> dict[str, Any]:
    provenance_fields = {
        "catalog_key", "catalog_scope", "catalog_name", "catalog_id", "source_url"
    }
    body = {key: value for key, value in row.items() if key not in provenance_fields}
    if not body.get("catalog_department"):
        departments = body.get("departments") or []
        if departments and isinstance(departments[0], dict):
            body["catalog_department"] = departments[0].get("displayName") or departments[0].get("name") or ""
    return body


def load_snapshots(folder: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    snapshots = []
    for entry in manifest.get("catalogs", []):
        compressed = (folder / entry["file"]).read_bytes()
        if digest(compressed) != entry["compressed_sha256"]:
            raise ValueError(f"SHA-256 mismatch: {entry['file']}")
        payload = json.loads(lzma.decompress(compressed))
        if len(payload.get("courses", [])) != entry["records"]:
            raise ValueError(f"Row count mismatch: {entry['file']}")
        snapshots.append(payload)
    return manifest, snapshots


def deduplicate(snapshots: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Collapse exact repeated rows and identical course records across catalog views."""
    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    source_stats = []
    raw_count = 0
    within_view_removed = 0

    for snapshot in snapshots:
        source = snapshot["source"]
        seen_in_view: set[tuple[str, str]] = set()
        view_duplicate_counts: dict[tuple[str, str], int] = defaultdict(int)
        for row in snapshot["courses"]:
            raw_count += 1
            body = core_record(row)
            body_hash = digest(json.dumps(body, ensure_ascii=False, sort_keys=True,
                                          separators=(",", ":")).encode())
            identity = (str(row.get("course_record_id") or ""), body_hash)
            if identity in seen_in_view:
                view_duplicate_counts[identity] += 1
                within_view_removed += 1
                continue
            seen_in_view.add(identity)

            group_key = (source["institution"], identity[0], body_hash)
            group = groups.get(group_key)
            view = {
                "catalog_key": source["key"],
                "catalog_scope": source["catalog_scope"],
                "catalog_name": source["catalog_display_name"],
                "catalog_id": source["catalog_id"],
                "effective_date": source["effective_date"],
                "checked_on": source["checked_on"],
                "source_url": source["root_url"] + "/courses",
            }
            if group is None:
                group = {
                    "institution": source["institution"],
                    **body,
                    "course_key": f"{source['key'].split('-')[0]}:{identity[0]}:{body_hash[:8]}",
                    "catalog_views": [],
                    "source_urls": [],
                    "source_duplicate_observations": [],
                }
                groups[group_key] = group
            if view not in group["catalog_views"]:
                group["catalog_views"].append(view)
            if view["source_url"] not in group["source_urls"]:
                group["source_urls"].append(view["source_url"])
            if view["source_url"] not in group:
                group["source_url"] = view["source_url"]
        # Preserve the number of exact duplicate rows observed within each view.
        for identity, duplicate_count in view_duplicate_counts.items():
            group_key = (source["institution"], identity[0], identity[1])
            group = groups[group_key]
            group["source_duplicate_observations"].append({
                "catalog_key": source["key"], "extra_rows": duplicate_count
            })

        source_stats.append({
            "key": source["key"],
            "institution": source["institution"],
            "catalog_name": source["catalog_display_name"],
            "source_records": len(snapshot["courses"]),
            "unique_records_in_view": len(seen_in_view),
            "exact_duplicate_rows_removed": sum(view_duplicate_counts.values()),
            "source_url": source["root_url"] + "/courses",
        })

    records = list(groups.values())
    records.sort(key=lambda row: (row["institution"], row.get("subject_code", ""),
                                  row.get("code", ""), row["course_record_id"], row["course_key"]))
    output = {
        "raw_source_records": raw_count,
        "exact_duplicate_rows_removed_within_views": within_view_removed,
        "unique_course_records": len(records),
        "identical_records_merged_across_catalog_views": sum(
            max(0, len(row["catalog_views"]) - 1) for row in records
        ),
        "source_views": source_stats,
        "institutions": sorted({row["institution"] for row in records}),
    }
    return records, output


def write_output(out_dir: Path, records: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    by_school: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        slug = "uc-berkeley" if row["institution"] == "UC Berkeley" else "stanford-university"
        by_school[slug].append(row)
    file_entries = []
    for slug, rows in sorted(by_school.items()):
        raw = (json.dumps({"institution": rows[0]["institution"], "courses": rows},
                          ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        filename = f"{slug}.json.xz"
        (out_dir / filename).write_bytes(compressed)
        file_entries.append({
            "file": filename,
            "institution": rows[0]["institution"],
            "records": len(rows),
            "compressed_bytes": len(compressed),
            "compressed_sha256": digest(compressed),
        })
    manifest = {"catalog_year": "2026-27", **summary, "files": file_entries}
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved {summary['unique_course_records']} deduplicated course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source_dir", type=Path, default=SOURCE_DIR)
    parser.add_argument("--out", type=Path,
                        default=ROOT / "data" / "expansion" / "course-inventory-2026-27")
    args = parser.parse_args()
    try:
        _, snapshots = load_snapshots(args.source_dir)
        records, summary = deduplicate(snapshots)
        write_output(args.out, records, summary)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
