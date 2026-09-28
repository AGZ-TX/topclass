#!/usr/bin/env python3
"""Persist Princeton eCampus Fall 2026 identities absent from its catalog map.

The input is the cached public eCampus selector/result capture produced by
``princeton_ecampus_materials.py``. These rows are bookstore-listed, not
Registrar-verified offerings, and deliberately remain academically unmapped.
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

ROOT = Path(__file__).resolve().parents[1]
EXPANSION = ROOT / "data" / "expansion"
SOURCE_DIR = EXPANSION / "princeton-materials-2026-27"
INVENTORY_DIR = EXPANSION / "princeton-fall-2026-ecampus-term-only"
CLASSIFICATION_DIR = EXPANSION / "classified-princeton-ecampus-fall-2026-term-only"
SOURCE_FILE = "term-only-course-identities.jsonl"
OUTPUT_FILE = "princeton-ecampus-fall-2026-term-only.json.xz"
TAXONOMY_PATH = EXPANSION / "expertise-taxonomy-v1.json"
SELECTOR_URL = "https://princeton.ecampus.com/shop-by-course"
TERM_ID = "149803"
TERM = "Fall 2026"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _compress(payload: dict[str, Any]) -> bytes:
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    return lzma.compress(raw, preset=6)


def load_term_only_rows(source_dir: Path = SOURCE_DIR) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in (source_dir / SOURCE_FILE).read_text(encoding="utf-8").splitlines()
            if line.strip()]
    if len(rows) != 487:
        raise ValueError(f"Expected 487 explicitly captured term-only identities; found {len(rows)}")
    keys = [str(row.get("course_key") or "") for row in rows]
    if any(not key for key in keys) or len(keys) != len(set(keys)):
        raise ValueError("Term-only capture has missing or duplicate stable course keys")
    if any(str(row.get("code", "")).upper().startswith("COS 597") for row in rows):
        raise ValueError("Ambiguous COS 597 title mappings must remain outside this term-only pair")
    for row in rows:
        if row.get("term") != TERM or row.get("identity_status") != "not-in-registered-course-map":
            raise ValueError(f"Unexpected non-term-only selector identity: {row.get('course_key')}")
        if not row.get("section_ids") or not row.get("course_result_urls"):
            raise ValueError(f"Missing source section/result identity: {row.get('course_key')}")
    return sorted(rows, key=lambda row: (str(row.get("code", "")).casefold(), row["course_key"]))


def build_course(row: dict[str, Any]) -> dict[str, Any]:
    result_urls = list(dict.fromkeys(str(url) for url in row.get("course_result_urls", []) if url))
    section_ids = list(dict.fromkeys(str(value) for value in row.get("section_ids", []) if value))
    sections = list(dict.fromkeys(str(value) for value in row.get("sections", []) if value))
    code = str(row["code"])
    return {
        "course_key": row["course_key"],
        "course_record_id": row["course_key"],
        "institution": "Princeton University",
        "school": "Unmapped; eCampus selector subject is not an official school/department assignment",
        "catalog_year": "2026-27",
        "code": code,
        "course_code": code,
        "subject_code": code.split()[0] if code.split() else "",
        "title": row["eCampus_course_title_as_displayed"],
        "description": "",
        "source_urls": result_urls,
        "source_url": result_urls[0] if result_urls else "",
        "source_title": "Princeton eCampus Fall 2026 Shop by Course result",
        "source_scope": "Public Princeton eCampus bookstore selector; Fall 2026 section result. Bookstore-listed identity only; Registrar offering not verified.",
        "catalog_term_labels": [TERM],
        "term_offerings": [{
            "term": TERM,
            "term_id": TERM_ID,
            "offering_status": "bookstore-listed/registrar-unverified",
            "sections": sections,
            "section_ids": section_ids,
            "course_result_urls": result_urls,
            "source_url": SELECTOR_URL,
        }],
        "offering_status": "bookstore-listed/registrar-unverified",
        "registrar_offering_status": "not verified",
        "materials_research_status": row.get("status", "ambiguous"),
        "bookstore_cards": int(row.get("bookstore_cards", 0)),
        "bookstore_selection_ids": section_ids,
        "bookstore_sections": sections,
        "bookstore_result_urls": result_urls,
    }


def classify_unmapped(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "course_key": row["course_key"],
        "institution": "Princeton University",
        "course_record_id": row["course_key"],
        "code": row["code"],
        "title": row["eCampus_course_title_as_displayed"],
        "subject_code": str(row["code"]).split()[0] if str(row["code"]).split() else "",
        "source_urls": list(row.get("course_result_urls", [])),
        "academic_areas": [{
            "id": "other-academic-subject",
            "label": "Other academic subject",
            "matched_department_terms": [],
            "matched_title_terms": [],
            "basis": "unmapped",
        }],
        "primary_academic_area": "other-academic-subject",
        "expertise_tags": [],
        "classification_method": "deliberately unmapped; bookstore subject/title is insufficient department evidence",
        "classification_status": "needs-review",
        "classification_evidence": {
            "official_department_labels": [],
            "official_school_labels": [],
            "title_fields_used": [],
            "expertise_text_fields_used": [],
            "source_parse_status": "bookstore-only identity; Registrar and department not verified",
        },
    }


def build_pair(root: Path = EXPANSION, *, checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    source_dir = root / "princeton-materials-2026-27"
    rows = load_term_only_rows(source_dir)
    courses = [build_course(row) for row in rows]
    classifications = [classify_unmapped(row) for row in rows]
    materials_status_counts = dict(sorted(Counter(row.get("status", "ambiguous") for row in rows).items()))
    card_course_count = sum(int(row.get("bookstore_cards", 0)) > 0 for row in rows)
    now = checked_on or date.today().isoformat()

    inventory_payload = {"institution": "Princeton University", "catalog_year": "2026-27", "courses": courses}
    inventory_bytes = _compress(inventory_payload)
    inventory_file = root / "princeton-fall-2026-ecampus-term-only" / OUTPUT_FILE
    inventory_file.parent.mkdir(parents=True, exist_ok=True)
    inventory_file.write_bytes(inventory_bytes)
    inventory_manifest = {
        "institution": "Princeton University",
        "catalog_year": "2026-27",
        "catalog_name": "Princeton eCampus Fall 2026 term-only bookstore identities",
        "checked_on": now,
        "source_url": SELECTOR_URL,
        "source_capture_file": "princeton-materials-2026-27/term-only-course-identities.jsonl",
        "term": TERM,
        "term_id": TERM_ID,
        "source_scope": "487 eCampus selector identities absent from the captured Princeton annual undergraduate/graduate catalog map. Each row preserves the exact eCampus displayed code/title, section IDs and public course result URLs. These are bookstore-listed identities; Registrar offering status is unverified.",
        "registrar_offering_verification": "not performed; eCampus source is not a Registrar schedule",
        "catalog_vs_term_distinction": "Fall 2026 bookstore selector entries are term-scoped and separate from annual catalog course identities.",
        "excluded_ambiguous_catalog_matches": {
            "count": 7,
            "codes": ["COS 597"],
            "note": "Seven ambiguous COS 597 code/title mappings remain in the Princeton material evidence capture and are not promoted into this inventory.",
        },
        "term_only_course_identity_count": len(courses),
        "term_only_courses_with_bookstore_cards": card_course_count,
        "term_only_material_result_status_counts": materials_status_counts,
        "network_capture_reused": True,
        "limitations": [
            "A bookstore selector listing does not establish a Registrar-published offering or enrollment availability.",
            "School and department are not independently verified; the bookstore subject code is preserved as a source fact only.",
            "No description, academic area, or expertise tag is inferred from a bookstore title.",
            "The seven ambiguous COS 597 title mappings remain excluded from this term-only pair.",
        ],
        "files": [{
            "file": OUTPUT_FILE,
            "collection": "courses",
            "records": len(courses),
            "compressed_bytes": len(inventory_bytes),
            "compressed_sha256": hashlib.sha256(inventory_bytes).hexdigest(),
        }],
    }
    _write_json(inventory_file.parent / "manifest.json", inventory_manifest)

    taxonomy = json.loads((root / "expertise-taxonomy-v1.json").read_text(encoding="utf-8"))
    class_payload = {"institution": "Princeton University", "classifications": classifications}
    class_bytes = _compress(class_payload)
    class_file = root / "classified-princeton-ecampus-fall-2026-term-only" / OUTPUT_FILE
    class_file.parent.mkdir(parents=True, exist_ok=True)
    class_file.write_bytes(class_bytes)
    class_manifest = {
        **{key: value for key, value in inventory_manifest.items() if key not in {"files", "limitations"}},
        "classification_version": taxonomy["version"],
        "classification_note": "All bookstore-only term rows remain unmapped pending verified Registrar/department evidence.",
        "files": [{
            "file": OUTPUT_FILE,
            "institution": "Princeton University",
            "records": len(classifications),
            "primary_area_counts": {"other-academic-subject": len(classifications)},
            "expertise_tag_counts": {},
            "classification_status_counts": {"needs-review": len(classifications)},
            "review_needed": len(classifications),
            "unmapped_area_count": len(classifications),
            "compressed_bytes": len(class_bytes),
            "compressed_sha256": hashlib.sha256(class_bytes).hexdigest(),
        }],
    }
    _write_json(class_file.parent / "manifest.json", class_manifest)
    return inventory_manifest, class_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=EXPANSION)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        inventory, classified = build_pair(args.root, checked_on=args.checked_on)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps({"inventory": inventory, "classification": classified}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
