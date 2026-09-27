#!/usr/bin/env python3
"""Read, verify, and export the preserved catalog. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import lzma
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_catalog() -> tuple[dict[str, Any], bytes, dict[str, Any]]:
    """Check every part, reassemble the exact snapshot, and check record links."""
    folder = ROOT / "data"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    chunks = []
    for index, part in enumerate(manifest["parts"]):
        name = part["file"]
        require(name == f"catalog.xz.{index:03d}", "Unexpected archive part order/name")
        chunk = (folder / name).read_bytes()
        require(len(chunk) == part["bytes"], f"Size mismatch: {name}")
        require(digest(chunk) == part["sha256"], f"SHA-256 mismatch: {name}")
        chunks.append(chunk)
    compressed = b"".join(chunks)
    require(digest(compressed) == manifest["compressed_sha256"], "Archive hash mismatch")
    # Bound output using the manifest and enforce an independent ceiling.
    limit = int(manifest["decompressed_bytes"])
    require(0 < limit <= 20_000_000, "Unexpected decompressed size")
    decoder = lzma.LZMADecompressor(memlimit=256 * 1024 * 1024)
    raw = decoder.decompress(compressed, max_length=limit + 1)
    require(decoder.eof and not decoder.unused_data, "Incomplete or trailing XZ data")
    require(len(raw) == limit, "Decompressed size mismatch")
    require(digest(raw) == manifest["decompressed_sha256"], "JSON hash mismatch")
    data = json.loads(raw)
    validate(data, manifest)
    return data, raw, manifest


def validate(data: dict[str, Any], manifest: dict[str, Any]) -> None:
    for name, count in manifest["counts"].items():
        require(re.fullmatch(r"[a-z_]+", name) is not None, "Invalid collection name")
        require(isinstance(data.get(name), list), f"Missing collection: {name}")
        require(len(data[name]) == count, f"Count mismatch: {name}")
        require(all(isinstance(row, dict) for row in data[name]), f"Invalid rows: {name}")
    courses = {row["course_id"] for row in data["courses"]}
    books = {row["book_id"] for row in data["books"]}
    sources = {row["source_id"] for row in data["sources"]}
    works = {row["work_id"] for row in data["book_works"]}
    require(courses == {f"C{i:03d}" for i in range(1, 367)}, "Course IDs changed")
    require(len(books) == len(data["books"]), "Duplicate book IDs")
    require(len(sources) == len(data["sources"]), "Duplicate source IDs")
    require(len(works) == len(data["book_works"]), "Duplicate work IDs")
    for collection in manifest["counts"]:
        for row in data[collection]:
            for field, valid in (("course_ids", courses), ("assignment_ids", books)):
                value = row.get(field)
                if isinstance(value, list):
                    require(set(value) <= valid, f"Broken {field} in {collection}")
            value = row.get("source_id")
            if value:
                require(value in sources, f"Unknown source {value} in {collection}")
    for row in data["courses"] + data["book_coverage"]:
        refs = set(re.findall(r"\bB\d{3}\b", str(row.get("book_ids", ""))))
        require(refs <= books, f"Broken book link: {row['course_id']}")
    for row in data["books"]:
        require(row["work_id"] in works, f"Broken work link: {row['book_id']}")
    for row in data["reading_map"]:
        require(row["book_id"] in books, f"Broken reading link: {row['reading_id']}")
    coverage = data["book_coverage"]
    require({r["course_id"] for r in coverage} == courses, "Coverage IDs mismatch")
    statuses = Counter(r["book_research_status"] for r in coverage)
    require(dict(statuses) == manifest["coverage_counts"], "Coverage counts mismatch")


def csv_cell(value: Any) -> Any:
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value  # Neutralize spreadsheet formulas; JSON stays byte-exact.
    return "" if value is None else value


def export(data: dict[str, Any], raw: bytes, manifest: dict[str, Any], out: Path) -> None:
    """Refuse overwrites. Nested CSV values are JSON; canonical JSON is lossless."""
    out = out.resolve()
    require(not out.exists() or (out.is_dir() and not any(out.iterdir())),
            f"Choose a new or empty output directory: {out}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "curriculum_atlas.json").write_bytes(raw)
    (out / "metadata.json").write_text(json.dumps(data["metadata"], indent=2,
                                                ensure_ascii=False) + "\n", encoding="utf-8")
    for name in manifest["counts"]:
        rows = data[name]
        fields = list(dict.fromkeys(key for row in rows for key in row))
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows({key: csv_cell(row.get(key)) for key in fields} for row in rows)
    print(f"Exported exact JSON, metadata, and {len(manifest['counts'])} CSVs to {out}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify", help="Check preservation hashes, counts, and record links")
    sub.add_parser("status", help="Show saved counts, coverage, and limitations")
    listing = sub.add_parser("courses", help="List/filter existing courses, not rank them")
    listing.add_argument("--school", default="", help="Case-insensitive substring")
    listing.add_argument("--domain", default="", help="Case-insensitive substring")
    saving = sub.add_parser("export", help="Export the snapshot into a new/empty folder")
    saving.add_argument("--out", type=Path, default=ROOT / "exports" / "v0.4")
    args = parser.parse_args()
    try:
        data, raw, manifest = load_catalog()
        if args.command == "verify":
            print("PASS: exact snapshot hashes, counts, IDs, and checked links.")
            print("This verifies preservation, not source accuracy or agent performance.")
        elif args.command == "status":
            print(json.dumps({key: manifest[key] for key in
                              ("catalog_version", "source_checked_on", "counts",
                               "coverage_counts", "not_claimed")}, indent=2))
        elif args.command == "courses":
            rows = [r for r in data["courses"]
                    if args.school.casefold() in r["school"].casefold()
                    and args.domain.casefold() in r["domain"].casefold()]
            for row in rows:
                print(f"{row['course_id']} | {row['school']} | {row['course_code']} | "
                      f"{row['title']} | books: {row['book_ids']}")
            print(f"{len(rows)} matching saved records")
        elif args.command == "export":
            export(data, raw, manifest, args.out)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
