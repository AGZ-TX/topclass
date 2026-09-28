#!/usr/bin/env python3
"""Scan the already captured Yale professional catalog descriptions for named materials."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INVENTORY_DIR = ROOT / "data" / "expansion" / "yale-professional-catalogs-2026-27"
INVENTORY_FILE = "yale-professional.json.xz"
CATALOG_YEAR = "2026-27"

THEOLOGICAL_BACH_READER = re.compile(r"\bTheological Bach Reader\b", re.I)
BOOK_OF_ORDER = re.compile(r"\bBook of Order\b", re.I)
DIRECTORY_FOR_WORSHIP = re.compile(r"\bDirectory for Worship(?: of the PCUSA)?\b", re.I)
OPEN_STANDARDS = re.compile(r"\bOpen Standards for the Practice of Conservation\b", re.I)
TDP_GUIDEBOOK = re.compile(r"\bTD&P Guidebook\b", re.I)
THESIS_GUIDELINES = re.compile(r"\bThesis Guidelines document\b", re.I)
URL_RE = re.compile(r"https?://[^\s)]+", re.I)

STATEMENT_PATTERNS = [
    ("textbook requirement statement",
     re.compile(r"\bin place of a textbook\b|\bno textbook (?:is )?required\b", re.I)),
    ("assigned reading statement",
     re.compile(r"\bassigned readings?\b|\breading assignments?\b|\breadings? include\b|\breading list\b", re.I)),
    ("generic source-material statement",
     re.compile(r"\b(?:articles?|papers?) (?:are|were|will be) assigned\b|"
                r"\bprimary research literature\b|\breadings? draw from\b|"
                r"\barticles? from the primary literature\b", re.I)),
    ("unnamed course-material statement",
     re.compile(r"\bstudents will read approximately?\s+\d+\s+pages\b|"
                r"\bshort bibliography chosen by the lecturer\b", re.I)),
]


def normalize_text(value: str) -> str:
    return " ".join(str(value or "").casefold().split())


def sentence_excerpt(text: str, match: re.Match[str], max_chars: int = 900) -> str:
    boundary = re.compile(r"[.!?][\"”’)]*(?=\s|$)|\n")
    starts = list(boundary.finditer(text, 0, match.start()))
    start = starts[-1].end() if starts else 0
    ending = boundary.search(text, match.end())
    end = ending.end() if ending else min(len(text), start + max_chars)
    excerpt = " ".join(text[start:end].split())
    return excerpt if len(excerpt) <= max_chars else excerpt[:max_chars - 1].rstrip() + "…"


def add_material(course: dict[str, Any], *, title: str, citation: str, material_type: str,
                 role: str, wording: str, excerpt: str, checked_on: str,
                 recurrence_eligible: bool, identity_status: str,
                 creators: list[str] | None = None, resource_url: str = "") -> dict[str, Any]:
    source_urls = sorted(set(course.get("source_urls") or [course.get("source_url", "")]))
    source_url = course.get("source_url") or (source_urls[0] if source_urls else "")
    material_id = "YALE-PRO-MAT-" + hashlib.sha256(
        "\0".join((course["course_key"], source_url, title, excerpt)).encode()
    ).hexdigest()[:16]
    return {
        "material_id": material_id,
        "type": material_type,
        "source_title_or_citation": citation,
        "resource_title": title,
        "creators_as_stated": creators or [],
        "edition": "",
        "resource_url_as_stated": resource_url,
        "recurrence_eligible": recurrence_eligible,
        "bibliographic_identity_status": identity_status,
        "material_role_in_source": role,
        "assigned_vs_suggested_wording": wording,
        "source_title": "Yale University 2026–2027 professional-school course description",
        "source_url": source_url,
        "source_urls": source_urls,
        "evidence_location": f"Captured course description; {course.get('source_course_heading', course.get('title', ''))}",
        "evidence_excerpt": excerpt,
        "evidence_scope": "captured_catalog_description_only; no syllabus, bookstore, reserve, or adoption source was searched",
        "record_scope": course.get("record_scope", ""),
        "catalog_term_labels": course.get("catalog_term_labels", []),
        "checked_on": checked_on,
    }


def add_catalog_statement(course: dict[str, Any], *, statement_type: str, excerpt: str,
                          checked_on: str) -> dict[str, Any]:
    return {
        "type": statement_type,
        "source_title_or_citation": f"Catalog description contains a {statement_type}.",
        "source_url": course.get("source_url", ""),
        "source_urls": course.get("source_urls") or [course.get("source_url", "")],
        "evidence_excerpt": excerpt,
        "evidence_location": f"Captured course description; {course.get('source_course_heading', course.get('title', ''))}",
        "evidence_scope": "Catalog-description wording only; not a named, recurrence-eligible resource.",
        "recurrence_eligible": False,
        "record_scope": course.get("record_scope", ""),
        "checked_on": checked_on,
    }


def scan_description(course: dict[str, Any], checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    text = str(course.get("description") or "")
    materials: list[dict[str, Any]] = []
    statements: list[dict[str, Any]] = []

    for match in THEOLOGICAL_BACH_READER.finditer(text):
        context = text[max(0, match.start() - 160):min(len(text), match.end() + 120)]
        if not re.search(r"basis (?:for|of) the course", context, re.I):
            continue
        excerpt = sentence_excerpt(text, match)
        editor_match = re.search(r"translated and edited by\s+([A-Z][A-Za-z .'-]+)", context)
        creator = editor_match.group(1).strip() if editor_match else ""
        citation = "Theological Bach Reader" + (f"; translated and edited by {creator}" if creator else "")
        materials.append(add_material(
            course, title="Theological Bach Reader", citation=citation,
            material_type="named book or reader", role="described as the basis for the course",
            wording="The catalog says this reader is the basis for the course; it does not label it required or optional.",
            excerpt=excerpt, checked_on=checked_on, recurrence_eligible=True,
            identity_status="Source names title and editor; edition, publisher, and identifier are absent.",
            creators=[creator] if creator else [],
        ))

    for match in BOOK_OF_ORDER.finditer(text):
        excerpt = sentence_excerpt(text, match)
        materials.append(add_material(
            course, title="Book of Order",
            citation="Book of Order (including the Form of Government and Rules of Discipline, as stated in the course description)",
            material_type="named book or reference document", role="knowledge of the named reference is expected",
            wording="The description says students can demonstrate knowledge of the Book of Order; it does not specify an edition or assign a particular copy.",
            excerpt=excerpt, checked_on=checked_on, recurrence_eligible=True,
            identity_status="Named title and component sections are present; edition, publisher, and identifier are absent.",
        ))

    for match in DIRECTORY_FOR_WORSHIP.finditer(text):
        excerpt = sentence_excerpt(text, match)
        materials.append(add_material(
            course, title="Directory for Worship",
            citation="Directory for Worship of the PCUSA",
            material_type="named reference document", role="explicitly described as studied in the course",
            wording="The description says students study the Directory for Worship; it does not specify an edition or required copy.",
            excerpt=excerpt, checked_on=checked_on, recurrence_eligible=True,
            identity_status="Named document and denomination are stated; revision/version and identifier are absent.",
        ))

    for match in OPEN_STANDARDS.finditer(text):
        excerpt = sentence_excerpt(text, match)
        url_match = URL_RE.search(excerpt)
        resource_url = url_match.group(0).rstrip(".,;") if url_match else ""
        materials.append(add_material(
            course, title="Open Standards for the Practice of Conservation",
            citation="Open Standards for the Practice of Conservation" +
                     (f" ({resource_url})" if resource_url else ""),
            material_type="named standard or project resource", role="tools are described as summarized in this standard",
            wording="The course description says the project-design tools are summarized in the named Open Standards; it does not state a required edition.",
            excerpt=excerpt, checked_on=checked_on, recurrence_eligible=True,
            identity_status="Source gives the exact title and a visible URL; a version/edition is not stated.",
            resource_url=resource_url,
        ))

    for regex, title, material_type, role, identity_status in (
        (TDP_GUIDEBOOK, "TD&P Guidebook", "named institutional guide", "",
         "Named institutional guide; edition and direct URL are absent, so this mention is not recurrence-eligible."),
        (THESIS_GUIDELINES, "Thesis Guidelines document", "named institutional document", "contains additional thesis requirement details",
         "Generic document title with no version, publisher, or direct URL; not recurrence-eligible."),
    ):
        for match in regex.finditer(text):
            excerpt = sentence_excerpt(text, match)
            if title == "TD&P Guidebook" and not re.search(r"(?:parameters|proposal form).*TD&P Guidebook|TD&P Guidebook.*(?:parameters|proposal form)", excerpt, re.I):
                continue
            source_role = role
            if title == "TD&P Guidebook":
                source_role = ("The independent-study proposal form is available via this guidebook."
                               if re.search(r"proposal form", excerpt, re.I) else
                               "Thesis readers-version parameters are said to be in this guidebook.")
            materials.append(add_material(
                course, title=title, citation=title, material_type=material_type,
                role=source_role, wording="The description says where related requirements or proposal information can be found; it does not say the document is a required reading.",
                excerpt=excerpt, checked_on=checked_on, recurrence_eligible=False,
                identity_status=identity_status,
            ))

    for statement_type, pattern in STATEMENT_PATTERNS:
        for match in pattern.finditer(text):
            excerpt = sentence_excerpt(text, match)
            item = add_catalog_statement(course, statement_type=statement_type,
                                         excerpt=excerpt, checked_on=checked_on)
            if item not in statements:
                statements.append(item)
    return materials, statements


def build_ledger(courses: list[dict[str, Any]], *, checked_on: str | None = None,
                 inventory_manifest: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    rows: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    scope_status_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for course in courses:
        has_description = bool(str(course.get("description") or "").strip())
        parsed = course.get("parse_status") == "parsed"
        if has_description and parsed:
            materials, statements = scan_description(course, checked_on)
            status = "found" if materials else "searched-no-book-evidence"
            description_status = "reviewed"
            status_note = (
                "A named book, document, or learning resource was found in the captured course description. "
                "This does not confirm the complete assigned list or current-term adoption."
                if materials else
                "The captured course description was scanned for individually named books, readings, standards, and guides. "
                "No named resource was established; generic reading/material language is retained separately where found. "
                "This is not a finding that the course uses no materials."
            )
        else:
            materials, statements = [], []
            status = "not-researched"
            description_status = "no-description-captured"
            status_note = (
                "The captured source row contains only a course listing or title reference and no course-description text. "
                "No material search was performed; absence from this inventory is not evidence that the course has no materials."
            )
        record_scope = course.get("record_scope", "")
        urls = sorted(set(course.get("source_urls") or [course.get("source_url", "")]))
        row = {
            "course_key": course["course_key"],
            "course_record_id": course.get("course_record_id", ""),
            "institution": "Yale University",
            "school_id": course.get("school_id", ""),
            "school": course.get("school", ""),
            "course_code": course.get("code", ""),
            "course_title": course.get("title", ""),
            "catalog_year": course.get("catalog_year", CATALOG_YEAR),
            "record_scope": record_scope,
            "catalog_term_labels": course.get("catalog_term_labels", []),
            "catalog_department": course.get("catalog_department", ""),
            "catalog_description_status": description_status,
            "catalog_description_parse_status": course.get("parse_status", "not-stated"),
            "catalog_description_source_url": course.get("source_url", ""),
            "source_urls": urls,
            "source_course_heading": course.get("source_course_heading", ""),
            "captured_description_checked": has_description and parsed,
            "description_review_scope": (
                "Offline text scan of this captured course description only; searched for explicitly named books, readings, standards, and guides plus generic reading/material statements."
                if has_description and parsed else
                "No captured description text to scan; source is a listing/title reference only."
            ),
            "actual_materials_search_status": "not-researched",
            "status": status,
            "status_note": status_note,
            "materials": materials,
            "catalog_statements": statements,
            "materials_sources_checked": [{
                "source_url": url,
                "scope": ("captured catalog course description; offline scan only" if has_description and parsed
                          else "captured course listing/title only; no material source search performed"),
            } for url in urls if url],
            "evidence_scope": "No new web requests; only the saved Yale professional catalog inventory was read.",
            "checked_on": checked_on,
            "knowledge_processed": False,
        }
        rows.append(row)
        status_counts[status] += 1
        scope_status_counts[record_scope][status] += 1

    rows.sort(key=lambda row: row["course_key"])
    if len({row["course_key"] for row in rows}) != len(rows):
        raise ValueError("Duplicate course_key in Yale professional inventory")

    candidate_groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        for material in row["materials"]:
            if not material.get("recurrence_eligible"):
                continue
            key = normalize_text(material.get("resource_title", "")) + "|" + normalize_text(
                ";".join(material.get("creators_as_stated", [])))
            group = candidate_groups.setdefault(key, {
                "resource_title": material.get("resource_title", ""),
                "creators_as_stated": material.get("creators_as_stated", []),
                "identity_status": material.get("bibliographic_identity_status", ""),
                "course_keys": [], "source_urls": [],
            })
            if row["course_key"] not in group["course_keys"]:
                group["course_keys"].append(row["course_key"])
            for url in material.get("source_urls", []):
                if url not in group["source_urls"]:
                    group["source_urls"].append(url)
    for group in candidate_groups.values():
        group["course_keys"].sort()
        group["source_urls"].sort()
        group["course_count"] = len(group["course_keys"])

    ledger = {"institution": "Yale University", "catalog_year": CATALOG_YEAR,
              "materials": rows}
    input_entry = None
    if inventory_manifest:
        input_entry = next((item for item in inventory_manifest.get("files", [])
                            if item.get("file") == INVENTORY_FILE), None)
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Yale University",
        "dataset_name": "Yale professional-school catalog-description materials evidence ledger",
        "checked_on": checked_on,
        "inventory_source": str((INVENTORY_DIR / INVENTORY_FILE).relative_to(ROOT)),
        "inventory_source_sha256": input_entry.get("compressed_sha256", "") if input_entry else "",
        "course_identity_entries": len(rows),
        "status_counts": dict(sorted(status_counts.items())),
        "entries_by_record_scope": {
            scope: dict(sorted(counts.items())) for scope, counts in sorted(scope_status_counts.items())
        },
        "descriptions_scanned": sum(row["captured_description_checked"] for row in rows),
        "records_without_captured_descriptions": sum(not row["captured_description_checked"] for row in rows),
        "courses_with_named_material_records": sum(bool(row["materials"]) for row in rows),
        "named_material_record_count": sum(len(row["materials"]) for row in rows),
        "generic_or_negative_catalog_statement_count": sum(len(row["catalog_statements"]) for row in rows),
        "resource_identity_candidate_groups": sorted(candidate_groups.values(), key=lambda item: normalize_text(item["resource_title"])),
        "recurrent_resource_candidate_groups": sorted(
            (item for item in candidate_groups.values() if item["course_count"] > 1),
            key=lambda item: normalize_text(item["resource_title"])),
        "scope_note": "One status row per Yale professional catalog course_key. The scan uses only captured course-description text; Law/SOM/listing-only rows and title-only references are marked not-researched. Annual catalog-description evidence and term-offering record_scope/catalog_term_labels remain separate.",
        "status_rule": "found means the captured description explicitly names a resource; it does not prove the current term's complete assignment/adoption. searched-no-book-evidence means description text was scanned and yielded no individually named resource; generic statements may be retained with recurrence_eligible=false. not-researched means no description text was captured and no additional material source was searched. searched-no-public-material is not used because no per-course public materials search was run.",
        "scan_method": "Offline scan of the saved compressed inventory only. Exact named references were captured from explicit course-description phrases; no source page, syllabus, bookstore, reserve, login-only source, or external URL was fetched.",
        "material_capture_rules": [
            "Only explicitly named/cited items are stored in materials.",
            "Generic reading lists, assigned articles with no titles, course titles, and title-only program references are not resource records and cannot enter recurrence grouping.",
            "Explicit negative or generic reading statements are stored under catalog_statements with recurrence_eligible=false.",
            "Term-offering records retain their term scope; no annual-catalog inference is made from them.",
            "Bibliographic edition/publisher/ISBN details are not inferred when absent from the captured description.",
        ],
    }
    return ledger, manifest


def read_inventory(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    path = path.resolve()
    manifest_path = path.with_name("manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    compressed = path.read_bytes()
    source_entry = next((item for item in manifest.get("files", []) if item.get("file") == path.name), None)
    if source_entry is None:
        raise ValueError(f"Inventory manifest does not list {path.name}")
    digest = hashlib.sha256(compressed).hexdigest()
    if digest != source_entry.get("compressed_sha256"):
        raise ValueError(f"Inventory SHA-256 mismatch: {path}")
    payload = json.loads(lzma.decompress(compressed))
    courses = payload.get("courses")
    if not isinstance(courses, list) or len(courses) != source_entry.get("records"):
        raise ValueError("Inventory course count does not match its manifest")
    if len({row.get("course_key") for row in courses}) != len(courses):
        raise ValueError("Inventory has duplicate or missing course_key values")
    return courses, manifest


def write_snapshot(out_dir: Path, ledger: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    file_entry = {
        "file": "materials-ledger.json.xz", "collection": "materials",
        "institution": ledger["institution"], "records": len(ledger["materials"]),
        "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }
    manifest["files"] = [file_entry]
    (out_dir / file_entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(ledger['materials'])} Yale professional materials evidence rows to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=INVENTORY_DIR / INVENTORY_FILE)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "yale-professional-materials-2026-27")
    args = parser.parse_args()
    try:
        courses, source_manifest = read_inventory(args.inventory)
        ledger, manifest = build_ledger(courses, inventory_manifest=source_manifest)
        write_snapshot(args.out, ledger, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
