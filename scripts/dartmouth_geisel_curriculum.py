#!/usr/bin/env python3
"""Import the public Geisel 2026-27 MD curriculum matrix and materials-access status."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
from collections import OrderedDict
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CURRICULUM_URL = "https://geiselmed.dartmouth.edu/registrar/wp-content/uploads/sites/143/2026/04/2026-27-Geisel-Curriculum-Current-Rev-4-20-2026_with-credits-002.pdf"
OASIS_SELECTOR_URL = "https://geisel-oasis.dartmouth.edu/public/courses/select_student_level.html"
OASIS_CATALOG_URL = "https://geisel-oasis.dartmouth.edu/public/courses/"
CATALOG_TITLE = "Geisel School of Medicine 2026-2027 Courses and Credits"

# Values transcribed from the official two-page 2026-27 curriculum matrix.
OCCURRENCES = [
    ("MDFD 111", "Foundations of Medical Science and Practice: Applicat. to Cancer", "M1 Fall", "4"),
    ("MDFD 121", "Infection, Inflammation, and Immunity", "M1 Fall", "6"),
    ("MDFD 122", "Hematology", "M1 Fall", "2"),
    ("MDFD 181", "Medical Learning Science", "M1 Fall", "1**"),
    ("MDED 116", "On Doctoring", "M1 Fall", "6**"),
    ("MDED 118", "Population Health", "M1 Fall", "2**"),
    ("MDFD 131", "Cardiovascular Medicine", "M1 Spring", "4"),
    ("MDFD 132", "Respiratory Medicine", "M1 Spring", "3"),
    ("MDFD 141", "GI, Metabolism, and Nutrition", "M1 Spring", "5"),
    ("MDFD 142", "Endocrinology", "M1 Spring", "2"),
    ("MDFD 143", "Reproductive Medicine", "M1 Spring", "3"),
    ("MDFD 181", "Medical Learning Science", "M1 Spring", "1"),
    ("MDED 116", "On Doctoring", "M1 Spring", "6"),
    ("MDED 118", "Population Health", "M1 Spring", "2"),
    ("MDFD 251", "Derm-Rheum-Ortho", "M2 Fall", "4"),
    ("MDFD 252", "Fluids, Electrolytes, and Renal Medicine", "M2 Fall", "3"),
    ("MDFD 261", "Neuroscience and Neurology", "M2 Fall", "4**"),
    ("MDFD 262", "Psychiatry", "M2 Fall", "3**"),
    ("MDED 281", "Medical Learning Science", "M2 Fall", "1**"),
    ("MDED 216", "On Doctoring", "M2 Fall", "3**"),
    ("MDED 218", "Population Health", "M2 Fall", "1**"),
    ("MDFD 261", "Neuroscience and Neurology", "M2 Spring", "4"),
    ("MDFD 262", "Psychiatry", "M2 Spring", "3"),
    ("MDFD 271", "Medical Science Integrations: Application through Clinical Cases", "M2 Spring", "1"),
    ("MDED 281", "Medical Learning Science", "M2 Spring", "1"),
    ("MDED 216", "On Doctoring", "M2 Spring", "3"),
    ("MDED 218", "Population Health", "M2 Spring", "1"),
    ("CFM 306", "Family Medicine", "Phase 2", "6"),
    ("MEDI 301", "Inpatient Medicine", "Phase 2", "8"),
    ("OBGY 304", "OB/GYN", "Phase 2", "6"),
    ("PEDS 305", "Pediatrics", "Phase 2", "8"),
    ("PSCH 302", "Psychiatry", "Phase 2", "6"),
    ("SURG 303", "Surgery", "Phase 2", "8"),
    ("ICX 308", "Clinical Education Intersessions", "Phase 2", "2"),
    ("MEDI 307", "Advanced Ambulatory Medicine", "Phase 3", "4*"),
    ("NEUR 401", "Neurology", "Phase 3", "4"),
    ("EMER 402", "Acute Care Medicine", "Phase 3", "4"),
    ("MDED 401", "Transition to Residency", "Phase 3", "4"),
    ("MDED 402", "Scholarly Project in Medicine", "Phase 3", "1"),
]
CURRICULUM_CATEGORIES = [
    {"name": "Sub-Internship", "phase": "Phase 3", "credits": "4"},
    {"name": "Clinical Electives", "phase": "Phase 3", "credits": "12"},
    {"name": "Additional Electives", "phase": "Phase 3", "credits": "8"},
]
PHASE_TOTALS = {"Phase 1 M1": "38", "Phase 1 M2": "20", "Phase 2": "44", "Phase 3": "41", "Current MD Curriculum": "143"}


def normalize_code(code: str) -> str:
    return " ".join(code.split())


def build_curriculum(checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    grouped: OrderedDict[str, dict[str, Any]] = OrderedDict()
    for raw_code, title, term, credits in OCCURRENCES:
        code = normalize_code(raw_code)
        key = f"dartmouth:geisel:{code.casefold()}"
        course = grouped.setdefault(key, {
            "course_key": key,
            "course_record_id": "DART-GEISEL:2026-27:" + code,
            "institution": "Dartmouth College",
            "school": "Geisel School of Medicine",
            "program": "MD curriculum",
            "code": code,
            "title": title,
            "description": "",
            "catalog_year": "2026-27",
            "catalog_status": "Listed in the Geisel 2026-27 public MD curriculum matrix",
            "offering_status": "curriculum-term-sequence-listed; not a section schedule",
            "curriculum_occurrences": [],
            "curriculum_totals": PHASE_TOTALS,
            "source_url": CURRICULUM_URL,
            "source_urls": [CURRICULUM_URL],
            "source_page_numbers": [],
            "materials_research_status": "Official course detail/reading list was not available from the public catalog check",
            "knowledge_processed": False,
        })
        if course["title"] != title:
            raise ValueError(f"Conflicting Geisel titles for {code}: {course['title']} / {title}")
        page = 2 if term == "Phase 3" else 1
        course["curriculum_occurrences"].append({"phase_or_term": term, "credits_as_printed": credits,
                                                 "source_page": page})

    courses = list(grouped.values())
    for course in courses:
        course["source_page_numbers"] = sorted({occ["source_page"] for occ in course["curriculum_occurrences"]})
        course["source_evidence_excerpt"] = "; ".join(
            f"{occ['phase_or_term']}: {course['code']} {course['title']} ({occ['credits_as_printed']} credits)"
            for occ in course["curriculum_occurrences"])
    payload = {"institution": "Dartmouth College", "school": "Geisel School of Medicine",
               "program": "MD curriculum", "catalog_year": "2026-27", "courses": courses,
               "unmapped_elective_categories": CURRICULUM_CATEGORIES}
    ledger_rows = []
    for course in courses:
        ledger_rows.append({
            "course_key": course["course_key"],
            "institution": "Dartmouth College",
            "school": "Geisel School of Medicine",
            "course_code": course["code"],
            "course_title": course["title"],
            "term": "2026-27 MD curriculum sequence",
            "status": "source-access-limited",
            "materials": [],
            "source_title": CATALOG_TITLE,
            "source_url": CURRICULUM_URL,
            "evidence_location": "Geisel public curriculum matrix, page(s) " + ", ".join(map(str, course["source_page_numbers"])),
            "evidence_excerpt": course["source_evidence_excerpt"],
            "checked_on": checked_on,
            "status_note": "The public curriculum matrix lists codes, titles, sequence, and credits only. The Geisel OASIS 2026-27 course-catalog links redirected to the year/student-level selector and returned no course detail or reading list; no materials were inferred.",
        })
    ledger = {"institution": "Dartmouth College", "school": "Geisel School of Medicine",
              "program": "MD curriculum", "courses": ledger_rows}
    manifest = {
        "institution": "Dartmouth College",
        "school": "Geisel School of Medicine",
        "program": "MD curriculum",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "source_title": CATALOG_TITLE,
        "source_url": CURRICULUM_URL,
        "source_updated": "2026-04-20",
        "source_pages_visually_checked": [1, 2],
        "deduplicated_course_records": len(courses),
        "course_occurrences": len(OCCURRENCES),
        "program_curriculum_categories_without_course_codes": CURRICULUM_CATEGORIES,
        "phase_credit_totals_as_printed": PHASE_TOTALS,
        "materials_scope": "The curriculum matrix contains no book list or source reading assignments. OASIS course detail links did not return publicly viewable course records during this check.",
        "offering_scope": "MD curriculum sequence only; this is not the term section schedule or a list of every clinical elective section.",
    }
    return payload, ledger, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], ledger: dict[str, Any],
                   manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name, value in [("geisel-md.json.xz", payload), ("materials-ledger.json.xz", ledger)]:
        raw = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        (out_dir / name).write_bytes(compressed)
        files.append({"file": name, "records": len(value.get("courses", [])),
                      "compressed_bytes": len(compressed),
                      "compressed_sha256": hashlib.sha256(compressed).hexdigest()})
    manifest["files"] = files
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Geisel MD curriculum records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "dartmouth-geisel-md-2026-27")
    args = parser.parse_args()
    try:
        payload, ledger, manifest = build_curriculum()
        write_snapshot(args.out, payload, ledger, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
