#!/usr/bin/env python3
"""Capture the public 2026-27 Weill Cornell PA clinical-year course list."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://teach.weill.cornell.edu/sites/default/files/2026-01/2026.01.09%202027%20Clinical%20Year%20Guidelines%20-%20FINAL_0.pdf"
INVENTORY_DIR = ROOT / "data/expansion/wcm-pa-clinical-year-2026-27"
MATERIALS_DIR = ROOT / "data/expansion/wcm-pa-materials-2026-27"
COURSES = [
    ("MEDC6001", "Internal Medicine I", "Prof. LeFauve"),
    ("MEDC6002", "Internal Medicine II", "Prof. LeFauve"),
    ("SURG6001", "Surgery I", "Dr. Fiore"),
    ("SURG6002", "Surgery II", "Dr. Fiore"),
    ("PRCM6001", "Family Medicine/Primary Care", "Prof. LeFauve"),
    ("PEDS6001", "Pediatrics", "Prof. LeFauve"),
    ("OBGY6001", "Women’s Health", "Dr. Fiore"),
    ("EMER6001", "Emergency Medicine", "Dr. Fiore"),
    ("MEDC6004", "Internal Medicine III", "Prof. LeFauve"),
    ("PSYC6001", "Behavioral & Mental Health", "Prof. LeFauve"),
]
EVIDENCE = "The rotation schedule for the 2026-2027 clinical year includes ten required supervised clinical practice experiences and five elective SCPEs; the table lists the ten required rotations as four weeks each."


def course_records() -> list[dict[str, Any]]:
    rows = []
    for code, title, director in COURSES:
        key = f"wcm-pa:{code.casefold()}"
        rows.append({
            "course_key": key,
            "course_record_id": f"WCM-PA:{code}",
            "institution": "Weill Cornell Medicine",
            "university": "Cornell University",
            "school": "Weill Cornell Medicine",
            "college": "Weill Cornell Medicine",
            "program": "Master of Science in Health Sciences for Physician Assistants",
            "code": code,
            "course_code": code,
            "title": title,
            "course_title": title,
            "catalog_department": "Physician Assistant clinical rotations",
            "catalog_year": "2026-27",
            "catalog_scope": "Program-specific PA clinical-year required rotation; not a general WCM course catalog or Registrar section schedule.",
            "description": "",
            "course_director": director,
            "rotation_duration": "Four-weeks",
            "term_offerings": [],
            "degree_role": "Required supervised clinical practice experience in the named WCM PA clinical-year program",
            "program_requirement_group": "Required SCPEs",
            "source_url": SOURCE_URL,
            "source_urls": [SOURCE_URL],
            "source_records": [{
                "source_title": "2026-2027 Clinical Year Guidelines - Physician Assistant Program",
                "source_url": SOURCE_URL,
                "source_location": "Printed page 10, Rotation Specifics for 2026–2027 table; web reader lines 331–347",
                "evidence_excerpt": f"{code} {title} {director} Four-weeks",
                "source_scope": "One required four-week PA clinical rotation; term and section assignment are not stated.",
            }],
            "source_scope_status": "program-curriculum-only",
            "materials_research_status": "source-access-limited",
            "knowledge_processed": False,
        })
    return rows


def build(checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    courses = course_records()
    requirements = [{
        "requirement_key": "wcm-pa:clinical-year:five-elective-scpe-slots",
        "institution": "Weill Cornell Medicine",
        "program": "Master of Science in Health Sciences for Physician Assistants",
        "requirement_group": "Elective SCPEs",
        "requirement_count": 5,
        "named_course_keys": [],
        "source_url": SOURCE_URL,
        "source_location": "Printed page 10, Rotation Specifics for 2026–2027; web reader lines 361–363",
        "evidence_excerpt": "The remaining five clinical rotations are Elective supervised clinical practice rotations. Students may select from the currently available elective rotation catalog at NewYork-Presbyterian Hospital/Weill Cornell Medicine and/or affiliated sites or external sites.",
        "status": "named offerings not exposed by this guide",
        "knowledge_processed": False,
    }]
    source_capture = {
        "source_title": "2026-2027 Clinical Year Guidelines - Physician Assistant Program",
        "source_url": SOURCE_URL,
        "source_year_label": "Rotation specifics for 2026–2027; class of 2027",
        "source_location": "Printed page 10, Rotation Specifics for 2026–2027; web reader lines 331–347 and 361–363",
        "evidence_excerpt": EVIDENCE,
        "no_student_level_rotation_schedule": True,
        "materials_access_note": "Course-specific learning outcomes and syllabi are directed to Canvas; no course-specific materials list was retrieved.",
    }
    inventory = {
        "institution": "Weill Cornell Medicine",
        "university": "Cornell University",
        "catalog_year": "2026-27",
        "catalog_scope": "Ten required four-week rotations in the WCM MS for Physician Assistants clinical-year guide; five elective slots are unnamed, and this is not a full university course catalog.",
        "courses": courses,
    }
    requirements_payload = {
        "institution": "Weill Cornell Medicine",
        "university": "Cornell University",
        "catalog_year": "2026-27",
        "program_requirements": requirements,
    }
    materials = []
    for course in courses:
        materials.append({
            "course_key": course["course_key"],
            "course_code": course["code"],
            "course_title": course["title"],
            "institution": course["institution"],
            "school": course["school"],
            "status": "source-access-limited",
            "actual_materials_search_status": "not-researched",
            "status_evidence": "The program guide directs course-specific learning outcomes and syllabi to Canvas; no course-specific books or materials list was retrieved.",
            "checked_on": checked_on,
            "materials": [],
            "sources_checked": [{
                "source_title": source_capture["source_title"],
                "source_url": SOURCE_URL,
                "source_scope": "Program curriculum only; no textbook/adoption lookup performed.",
                "lookup_status": "not-researched",
                "checked_on": checked_on,
                "evidence_excerpt": "Course-specific objectives and syllabus are on Canvas.",
            }],
            "gaps": ["The full WCM catalog is login-gated; PA course-specific learning outcomes and syllabi are in Canvas."],
            "knowledge_processed": False,
        })
    material_payload = {"institution": "Weill Cornell Medicine", "materials": materials}
    manifest = {
        "institution": "Weill Cornell Medicine",
        "university": "Cornell University",
        "school": "Master of Science in Health Sciences for Physician Assistants",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "source_kind": "program-specific clinical-year curriculum guide",
        "source_url": SOURCE_URL,
        "source_scope": inventory["catalog_scope"],
        "course_rows": len(courses),
        "required_rotation_rows": len(courses),
        "unnamed_elective_slots": 5,
        "not_a_general_course_catalog": True,
        "not_a_term_section_schedule": True,
        "program_requirements_file": "pa-program-requirements.json.xz",
        "source_capture": source_capture,
        "knowledge_corpus_processed": False,
    }
    material_manifest = {
        "institution": "Weill Cornell Medicine",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "course_rows": len(materials),
        "status_counts": {"source-access-limited": len(materials)},
        "actual_materials_search_status_counts": {"not-researched": len(materials)},
        "knowledge_corpus_processed": False,
    }
    return inventory, requirements_payload, material_payload, manifest, material_manifest


def write_xz(path: Path, payload: Any) -> dict[str, Any]:
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    compressed = lzma.compress(raw, preset=6)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compressed)
    return {"file": path.name, "records": len(payload.get("courses", payload.get("materials", payload.get("program_requirements", [])))),
            "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}


def build_to(root: Path = ROOT, checked_on: str | None = None) -> dict[str, Any]:
    inv, requirements, materials, manifest, material_manifest = build(checked_on)
    inventory_dir = root / "data/expansion/wcm-pa-clinical-year-2026-27"
    material_dir = root / "data/expansion/wcm-pa-materials-2026-27"
    if (inventory_dir.exists() and any(inventory_dir.iterdir())) or (material_dir.exists() and any(material_dir.iterdir())):
        raise ValueError("Choose new or empty WCM PA output directories")
    inventory_dir.mkdir(parents=True, exist_ok=True)
    material_dir.mkdir(parents=True, exist_ok=True)
    courses_file = {**write_xz(inventory_dir / "wcm-pa-clinical-rotations.json.xz", inv), "collection": "courses"}
    requirements_file = {**write_xz(inventory_dir / "pa-program-requirements.json.xz", requirements),
                         "collection": "program-requirements"}
    capture_file = {**write_xz(inventory_dir / "source-capture.json.xz", {"captures": [manifest["source_capture"]]}),
                    "collection": "source-captures", "records": 1}
    manifest["files"] = [courses_file, requirements_file, capture_file]
    (inventory_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                                 encoding="utf-8")
    materials_file = {**write_xz(material_dir / "materials-ledger.json.xz", materials), "collection": "materials"}
    material_manifest["files"] = [materials_file]
    (material_dir / "manifest.json").write_text(json.dumps(material_manifest, indent=2, ensure_ascii=False) + "\n",
                                                encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checked-on", default=None)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    print(json.dumps(build_to(args.root, args.checked_on), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
