#!/usr/bin/env python3
"""Normalize browser-captured course blocks from Penn's public 2026-27 catalog."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATALOG_URL = "https://catalog.upenn.edu/courses/"
CATALOG_YEAR = "2026-27"

TERM_PHRASES = (
    "Fall, Spring, and Summer Terms", "Fall and Spring", "Fall or Spring",
    "Spring or Fall", "Fall, Spring, and Summer", "Fall, Spring", "Fall",
    "Spring", "Summer",
)
TERM_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(re.escape(term) for term in TERM_PHRASES) +
    r")(?=(?:Also Offered As:|Mutually Exclusive:|Prerequisites?:|"
    r"\d{1,2}(?:\.\d+)?(?:\s*-\s*\d{1,2}(?:\.\d+)?)?\s+Course Units?|$))",
    re.IGNORECASE,
)
COURSE_CODE_RE = re.compile(r"\b([A-Z][A-Z0-9&.-]*\s+[0-9][0-9A-Z.\-]*)\b")
UNITS_RE = re.compile(r"(?<![A-Za-z0-9])(\d{1,2}(?:\.\d+)?(?:\s*-\s*\d{1,2}(?:\.\d+)?)?)\s+Course Units?", re.I)
METADATA_RE = re.compile(r"(?:Also Offered As:|Mutually Exclusive:|Prerequisites?:|(?<![A-Za-z0-9])\d{1,2}(?:\.\d+)?(?:\s*-\s*\d{1,2}(?:\.\d+)?)?\s+Course Units?)", re.I)
TERM_ADJACENT_UNITS_RE = re.compile(
    r"(?:Fall, Spring, and Summer Terms|Fall or Spring|Spring or Fall|Fall, Spring|Fall|Spring|Summer)"
    r"(\d{1,2}(?:\.\d+)?(?:\s*-\s*\d{1,2}(?:\.\d+)?)?)\s+Course Units?", re.I
)


def clean_text(value: str) -> str:
    return " ".join(value.replace("\u00a0", " ").replace("\u200b", "").split())


def parse_code_title(first_line: str) -> tuple[str, str, str]:
    line = clean_text(first_line)
    match = re.match(r"^([A-Z][A-Z0-9&.-]*)\s+([0-9][0-9A-Z.\-]*)\s{1,}(.+)$", line)
    if not match:
        return "", "", line
    subject, number, title = match.groups()
    return f"{subject} {number}", subject, clean_text(title)


def extract_metadata(text: str) -> dict[str, Any]:
    term_labels = []
    for match in TERM_RE.finditer(text):
        term = " ".join(match.group(1).split())
        if term.casefold() not in {x.casefold() for x in term_labels}:
            term_labels.append(term)

    def label_value(label: str, next_marker: str) -> str:
        match = re.search(label + r"\s*(.*?)(?=" + next_marker + r"|$)", text, re.I)
        return clean_text(match.group(1)) if match else ""

    next_meta = (r"Also Offered As:|Mutually Exclusive:|Prerequisites?:|"
                 r"(?<![A-Za-z0-9])\d{1,2}(?:\.\d+)?(?:\s*-\s*\d{1,2}(?:\.\d+)?)?\s+Course Units?|"
                 r"(?:Fall, Spring, and Summer Terms|Fall or Spring|Spring or Fall|Fall, Spring|Fall|Spring|Summer)"
                 r"(?=\d{1,2}(?:\.\d+)?(?:\s*-\s*\d{1,2}(?:\.\d+)?)?\s+Course Units?)")
    also_offered_text = label_value(r"Also Offered As:", next_meta)
    mutually_exclusive_text = label_value(r"Mutually Exclusive:", next_meta)
    prerequisite_text = label_value(r"Prerequisites?:", next_meta)
    units = [clean_text(match.group(1)) for match in UNITS_RE.finditer(text)]
    if not units:
        units = [clean_text(match.group(1)) for match in TERM_ADJACENT_UNITS_RE.finditer(text)]
    aliases = list(dict.fromkeys(COURSE_CODE_RE.findall(also_offered_text)))
    return {
        "catalog_term_labels": term_labels,
        "catalog_units": units[-1] if units else "",
        "also_offered_as": aliases,
        "also_offered_as_text": also_offered_text,
        "mutually_exclusive_text": mutually_exclusive_text,
        "prerequisites": prerequisite_text,
        "offering_status": "catalog-term-labels-listed" if term_labels else "not-stated-in-catalog",
    }


def normalize_block(block: str, page: dict[str, str], checked_on: str) -> dict[str, Any]:
    raw = block.replace("\u00a0", " ").replace("\u200b", "")
    lines = [clean_text(line) for line in raw.splitlines() if clean_text(line)]
    first = lines[0] if lines else clean_text(raw)
    code, subject_code, title = parse_code_title(first)
    if not code:
        fingerprint = hashlib.sha256(raw.encode()).hexdigest()[:12]
        code = "UNPARSED:" + fingerprint
        subject_code = ""
        title = first or "Unparsed course block"
        parse_status = "needs-review"
    else:
        parse_status = "parsed"
    body = clean_text(" ".join(lines[1:]))
    metadata = extract_metadata(body)
    department = re.sub(r"\s*\([^()]+\)\s*$", "", page.get("label", "")).strip()
    fingerprint = hashlib.sha256((code + "\0" + title + "\0" + body).encode()).hexdigest()[:10]
    return {
        "course_key": f"penn:{code}:{fingerprint}",
        "course_record_id": f"PENN:{code}:{fingerprint}",
        "code": code,
        "title": title,
        "description": body,
        "subject_code": subject_code,
        "catalog_department": department,
        "departments": [{"name": department, "subject_code": subject_code,
                         "source_url": page["url"]}],
        "career": "Not mapped in course description index",
        "college": "University of Pennsylvania",
        "course_group_id": code,
        "credits": {"catalog_course_units": metadata["catalog_units"]},
        "catalog_term_labels": metadata["catalog_term_labels"],
        "offering_status": metadata["offering_status"],
        "cross_listed_courses": metadata["also_offered_as"],
        "mutually_exclusive_text": metadata["mutually_exclusive_text"],
        "prerequisites": metadata["prerequisites"],
        "parse_status": parse_status,
        "catalog_year": CATALOG_YEAR,
        "catalog_snapshot_date": checked_on,
        "source_url": page["url"],
        "source_urls": [page["url"]],
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def import_snapshot(raw_path: Path, checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    if raw.get("catalog_year") != CATALOG_YEAR or not isinstance(raw.get("pages"), list):
        raise ValueError("Expected a Penn 2026-27 browser snapshot with pages")

    grouped: dict[str, dict[str, Any]] = {}
    source_blocks = 0
    for page in raw["pages"]:
        for block in page.get("blocks", []):
            source_blocks += 1
            row = normalize_block(block, page, checked_on)
            prior = grouped.get(row["course_key"])
            if prior is None:
                grouped[row["course_key"]] = row
            elif row["source_url"] not in prior["source_urls"]:
                prior["source_urls"].append(row["source_url"])
                prior["departments"].extend(row["departments"])

    rows = list(grouped.values())
    for row in rows:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["source_url"] = row["source_urls"][0]
        row["departments"] = list({(d["subject_code"], d["name"]): d for d in row["departments"]}.values())
    rows.sort(key=lambda row: (row["subject_code"], row["code"], row["title"]))
    payload = {"institution": "University of Pennsylvania", "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "University of Pennsylvania",
        "catalog_name": "University of Pennsylvania 2026-27 University Catalog",
        "catalog_url": CATALOG_URL,
        "checked_on": checked_on,
        "source_subject_pages": len(raw["pages"]),
        "source_course_blocks": source_blocks,
        "deduplicated_course_records": len(rows),
        "duplicate_page_records_merged": source_blocks - len(rows),
        "course_page_parse_review_needed": sum(row["parse_status"] != "parsed" for row in rows),
        "catalog_term_labels_are_not_section_schedules": True,
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "penn.json.xz", "institution": payload["institution"],
             "records": len(payload["courses"]), "compressed_bytes": len(compressed),
             "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Penn course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("/tmp/topclass-penn-catalog-raw.json"))
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "penn-catalog-2026-27")
    args = parser.parse_args()
    try:
        payload, manifest = import_snapshot(args.input)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
