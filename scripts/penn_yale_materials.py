#!/usr/bin/env python3
"""Create separate course-keyed materials evidence/status ledgers for Penn and Yale."""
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
PENN_INPUT = ROOT / "data" / "expansion" / "penn-catalog-2026-27" / "penn.json.xz"
YALE_INPUT = ROOT / "data" / "expansion" / "yale-catalog-2026-27" / "yale.json.xz"
PENN_BOOKSTORE_URL = "https://www.business-services.upenn.edu/faculty-course-materials"
PENN_ALMANAC_URL = "https://almanac.upenn.edu/articles/isbns-and-price-information-available-for-required-recommended-books"
PENN_RESERVES_URL = "https://www.library.upenn.edu/instruction-and-course-support/course-reserves/course-reserves-and-copyright"
PENN_CANVAS_URL = "https://infocanvas.upenn.edu/students/access-canvas-log-in-students/"
YALE_SYLLABI_POLICY_URL = "https://catalog.yale.edu/handbook-instructors-undergraduates-yale-college/courses/online-syllabi/"
YALE_SYLLABUS_REPOSITORY_URL = "https://syllabus.yale.edu/support/finding-a-syllabus"
YALE_COURSE_SEARCH_URL = "https://registrar.yale.edu/curriculum/yale-course-search"
CATALOG_YEAR = "2026-27"

PENN_SOURCES = [PENN_BOOKSTORE_URL, PENN_ALMANAC_URL, PENN_RESERVES_URL, PENN_CANVAS_URL]
YALE_SOURCES = [YALE_SYLLABI_POLICY_URL, YALE_SYLLABUS_REPOSITORY_URL, YALE_COURSE_SEARCH_URL]

NO_TEXTBOOK_RE = re.compile(
    r"\b(?:no textbook is required|no textbook required|no textbooks? (?:are )?required|"
    r"no required textbooks?|no required books? to purchase|no required textbook)\b",
    re.I,
)
ASSIGNED_READINGS_RE = re.compile(r"\bassigned readings? include\b", re.I)
READING_ASSIGNMENTS_RE = re.compile(r"\breading assignments? (?:will be available|are available|include)\b", re.I)
REQUIRED_READING_RE = re.compile(r"\brequired reading for every class\b", re.I)
READ_THIS_BOOK_RE = re.compile(r"\b(?:students|we) will read (?:this|the) book\b", re.I)
TEXTBOOK_FIELD_RE = re.compile(r"\bTextbooks?\s*:", re.I)
COURSE_METADATA_RE = re.compile(
    r"(?:Fall|Spring|Not Offered Every Year|Mutually Exclusive:|Prerequisite:|\d+ Course Units?)",
    re.I,
)


def sentence_excerpt(text: str, match: re.Match[str], *, max_chars: int = 900) -> str:
    start = text.rfind(".", 0, match.start()) + 1
    stop_candidates = [position for mark in (".", "!", "?")
                       if (position := text.find(mark, match.end())) >= 0]
    end = min(stop_candidates) + 1 if stop_candidates else min(len(text), start + max_chars)
    excerpt = " ".join(text[start:end].split())
    if len(excerpt) > max_chars:
        excerpt = excerpt[:max_chars].rstrip() + "…"
    return excerpt


def add_evidence(course: dict[str, Any], materials: list[dict[str, Any]],
                 *, material_type: str, citation: str, wording: str,
                 excerpt: str, checked_on: str, suffix: str = "",
                 resource_title: str = "", recurrence_eligible: bool = False) -> None:
    source_url = str(course.get("source_url") or "")
    evidence_url = source_url
    material_id = "PENNYALE-MAT-" + hashlib.sha256(
        (course["course_key"] + "\0" + evidence_url + "\0" + citation + "\0" + suffix).encode()
    ).hexdigest()[:16]
    materials.append({
        "material_id": material_id,
        "type": material_type,
        "source_title_or_citation": citation,
        "resource_title": resource_title,
        "recurrence_eligible": recurrence_eligible,
        "assigned_vs_suggested_wording": wording,
        "source_title": f"{course['institution']} {CATALOG_YEAR} course description",
        "source_url": evidence_url,
        "evidence_location": "Annual catalog course description",
        "evidence_excerpt": excerpt,
        "evidence_scope": "catalog_description_only; a term syllabus/adoption record was not accessed",
        "checked_on": checked_on,
    })


def named_book_from_context(text: str, match: re.Match[str]) -> str:
    """Return a work title only when it is explicitly adjacent to the read-book wording."""
    after = text[match.end():match.end() + 200]
    quoted = re.search(r"[\"“]([^\"”]{2,180})[\"”]", after)
    if quoted:
        return " ".join(quoted.group(1).split()).strip(" .,:;")

    before = text[max(0, match.start() - 240):match.start()]
    # Course-description lists sometimes number the book in parentheses.
    numberings = list(re.finditer(r"\(\d+\)\s*", before))
    if numberings:
        candidate = before[numberings[-1].end():].strip(" \t\r\n:,.\"“”")
    else:
        return ""
    return candidate if 3 <= len(candidate) <= 180 else ""


def catalog_description_evidence(course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = str(course.get("description") or "")
    if not text:
        return []
    materials: list[dict[str, Any]] = []

    for match in NO_TEXTBOOK_RE.finditer(text):
        excerpt = sentence_excerpt(text, match)
        add_evidence(course, materials, material_type="textbook requirement statement",
                     citation="Catalog description explicitly states that no textbook is required.",
                     wording="No textbook required, as stated in the catalog description.",
                     excerpt=excerpt, checked_on=checked_on, suffix=str(match.start()))

    for regex, kind, label, wording in [
        (ASSIGNED_READINGS_RE, "assigned reading statement", "Catalog description states that assigned readings include:",
         "Assigned readings, as stated in the catalog description; the excerpt is preserved without expanding unnamed titles."),
        (READING_ASSIGNMENTS_RE, "reading availability statement", "Catalog description statement about reading assignments.",
         "Catalog description says where/how reading assignments are provided; it does not enumerate the readings."),
        (REQUIRED_READING_RE, "required reading statement", "Catalog description states that reading is required for every class.",
         "Required reading, as explicitly stated in the catalog description; the cited works are not identified in the excerpt."),
    ]:
        for match in regex.finditer(text):
            excerpt = sentence_excerpt(text, match)
            add_evidence(course, materials, material_type=kind, citation=label,
                         wording=wording, excerpt=excerpt, checked_on=checked_on,
                         suffix=str(match.start()))

    # Capture official catalog Textbook(s) fields as exact listing blocks, without
    # guessing where one title ends when punctuation or multiple works are ambiguous.
    for index, match in enumerate(TEXTBOOK_FIELD_RE.finditer(text)):
        tail = text[match.end():]
        metadata = COURSE_METADATA_RE.search(tail)
        block = " ".join((metadata and tail[:metadata.start()] or tail).split()).strip(" .;,")
        if not block:
            continue
        resource_text = re.split(r"(?i)\bKanji\s*:|\s+will be covered,?\s+and", block)[0].strip(" .;,")
        is_single_named_item = (
            match.group(0).casefold() == "textbook:"
            or (" and " not in resource_text.casefold() and ";" not in resource_text)
        )
        resource_title = resource_text if is_single_named_item else ""
        excerpt = " ".join(text[match.start():match.end()].split())
        excerpt += " " + block
        if len(excerpt) > 900:
            excerpt = excerpt[:897].rstrip() + "…"
        add_evidence(course, materials, material_type="catalog textbook listing block",
                     citation=block,
                     wording="Listed under the annual catalog's Textbook(s) field; required-versus-suggested status is recorded only if the field states it.",
                     excerpt=excerpt, checked_on=checked_on, suffix="textbook-field-" + str(index),
                     resource_title=resource_title,
                     recurrence_eligible=bool(resource_title))

    # The SSPP catalog description exposes a structured required-textbook block.
    marker = re.search(r"\bTextbooks?\s+", text, re.I)
    if marker and (course.get("school") == "School of Social Policy & Practice" or course.get("code") == "SSPP 6230"):
        tail = text[marker.end():]
        pattern = re.compile(
            r"[\"“](.+?)[\"”]\s+by\s+(.+?)\s+Publisher:\s*(.+?)"
            r"(?=\s+Required\b|\s+ISBN:|\s+[\"“]|Spring\b|Fall\b|Mutually Exclusive:)",
            re.I,
        )
        for index, match in enumerate(pattern.finditer(tail)):
            title, authors, publisher = (part.strip() for part in match.groups())
            after = tail[match.end():].lstrip()
            required = after.startswith("Required")
            isbn = re.match(r"ISBN:\s*([0-9Xx-]+)", after)
            cite = f"{title} — {authors}; {publisher}"
            if isbn:
                cite += f"; ISBN {isbn.group(1)}"
            cite += "."
            add_evidence(course, materials,
                         material_type="required textbook" if required else "catalog textbook listing",
                         citation=cite,
                         wording="Required (catalog Textbooks block)." if required else "Listed in the catalog Textbooks block; required-versus-suggested status is not stated for this item.",
                         excerpt=(match.group(0) + (" Required" if required else (" " + isbn.group(0) if isbn else ""))),
                         checked_on=checked_on,
                         suffix="required-book-" + str(index),
                         resource_title=title, recurrence_eligible=True)

    # Preserve explicitly named works when the description says students will read a book.
    for index, match in enumerate(READ_THIS_BOOK_RE.finditer(text)):
        title = named_book_from_context(text, match)
        excerpt = sentence_excerpt(text, match)
        citation = title or "Catalog description explicitly says students will read a book; title not isolated confidently."
        add_evidence(course, materials, material_type="book assignment statement",
                     citation=citation,
                     wording="Catalog description explicitly says students will read the named book; author/edition is included only when stated in the excerpt.",
                     excerpt=excerpt, checked_on=checked_on, suffix="read-book-" + str(index),
                     resource_title=title, recurrence_eligible=bool(title))

    return materials


def build_ledger(penn_courses: list[dict[str, Any]], yale_courses: list[dict[str, Any]],
                 checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    rows = []
    counts = Counter()
    for school, courses in [("University of Pennsylvania", penn_courses), ("Yale University", yale_courses)]:
        for course in courses:
            course_with_institution = dict(course, institution=school)
            evidence = catalog_description_evidence(course_with_institution, checked_on)
            parse_status = str(course.get("parse_status", "parsed"))
            description_available = bool(course.get("description"))
            description_status = "reviewed" if parse_status == "parsed" and description_available else "needs-review"
            actual_source_status = "source-access-limited"
            if evidence:
                status = "found"
                status_note = "Explicit material language was found in the annual catalog description and is recorded with that narrow evidence scope. The per-course syllabus/adoption source was not accessed, so this does not establish a complete list of materials actually used."
            elif description_status == "reviewed":
                status = "searched-no-book-evidence"
                status_note = "The parsed annual catalog description was checked for explicit textbook, named-book, and reading-assignment statements; none matched. This is catalog-description review only, not a finding that no books or other materials are used. The per-course syllabus/adoption source was not accessed."
            else:
                status = "source-access-limited"
                status_note = "The annual catalog description was absent or marked for parser review, so a complete description-level scan could not be established. The per-course syllabus/adoption source was not accessed."
            if school == "University of Pennsylvania":
                materials_sources = PENN_SOURCES
            else:
                materials_sources = YALE_SOURCES
            row = {
                "course_key": course["course_key"],
                "course_record_id": course.get("course_record_id", ""),
                "institution": school,
                "course_code": course.get("code", ""),
                "course_title": course.get("title", ""),
                "catalog_year": CATALOG_YEAR,
                "catalog_department": course.get("catalog_department", ""),
                "catalog_scope": course.get("career", ""),
                "catalog_description_status": description_status,
                "catalog_description_parse_status": parse_status,
                "catalog_description_source_url": course.get("source_url", ""),
                "catalog_description_review_scope": "Checked parsed description text for explicit no-textbook statements, assigned-reading statements, reading-assignment availability, required reading for every class, and explicit 'will read this book' statements; structured textbook blocks are captured when explicitly marked required.",
                "actual_materials_search_status": actual_source_status,
                "status": status,
                "materials": evidence,
                "materials_sources_checked": materials_sources,
                "evidence_source_scope": "Annual catalog description only; no per-course syllabus, reserves, or bookstore adoption record was searched/accessed.",
                "checked_on": checked_on,
                "status_note": status_note,
            }
            rows.append(row)
            counts[(school, status)] += 1
    rows.sort(key=lambda row: (row["institution"], row["course_key"]))
    ledger = {"catalog_year": CATALOG_YEAR, "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "checked_on": checked_on,
        "course_records": len(rows),
        "institutions": {
            school: {
                "course_identities": sum(row["institution"] == school for row in rows),
                "explicit_catalog_description_evidence_rows": sum(row["institution"] == school and row["status"] == "found" for row in rows),
                "parsed_descriptions_with_no_material_evidence": sum(row["institution"] == school and row["status"] == "searched-no-book-evidence" for row in rows),
                "catalog_description_review_incomplete": sum(row["institution"] == school and row["status"] == "source-access-limited" for row in rows),
                "actual_syllabus_or_bookstore_source_limited": sum(row["institution"] == school and row["actual_materials_search_status"] == "source-access-limited" for row in rows),
                "catalog_description_capture_needs_review": sum(row["institution"] == school and row["catalog_description_status"] == "needs-review" for row in rows),
                "catalog_sources_checked": PENN_SOURCES if school == "University of Pennsylvania" else YALE_SOURCES,
            }
            for school in ["University of Pennsylvania", "Yale University"]
        },
        "scope_note": "One row per Penn/Yale catalog course_key. Explicit material statements are recorded only as annual-catalog-description evidence. This is not a course-by-course syllabus or bookstore adoption audit.",
        "status_rule": "found means an explicit material statement was found in the annual catalog description, not that the current term's complete list was verified. searched-no-book-evidence means the parsed catalog description was checked and no matching material statement was found; it is not a no-material finding. source-access-limited means description review was incomplete or the course-specific actual-material source was unavailable. searched-no-public-material was not assigned because no per-course public syllabus/adoption search was completed.",
        "catalog_description_review_scope": "For rows with a parsed description, the importer checked explicit statements for no textbook, assigned readings, reading-assignment availability, required reading each class, explicit books students will read, and a narrowly recognized structured required-textbook block.",
        "penn_access_scope": "Penn's faculty Bookstore Adoption and Insights Portal requires PennKey. Penn says students can see course materials through its bookstore; the official B&N storefront was inaccessible to this public retrieval (403/robots block). Penn Libraries says electronic reserves are delivered through password-protected Canvas; reserve lists vary by term. These are system-level policy pages, not per-course adoption searches.",
        "yale_access_scope": "Yale Course Search is the official term offering search and exposes limited information to the public; instructors post syllabi to Canvas. Yale says Canvas requires Yale NetID and Syllabus @ Yale is not available to the broader Yale community (registrars only). These are system-level access-policy pages, not per-course syllabus searches.",
    }
    return ledger, manifest


def read_catalog(path: Path) -> list[dict[str, Any]]:
    with lzma.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)["courses"]


def write_snapshot(out_dir: Path, ledger: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    (out_dir / "materials-ledger.json.xz").write_bytes(compressed)
    manifest["files"] = [{"file": "materials-ledger.json.xz", "records": len(ledger["courses"]),
                          "compressed_bytes": len(compressed),
                          "compressed_sha256": hashlib.sha256(compressed).hexdigest()}]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(ledger['courses'])} Penn/Yale course materials status rows to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--penn", type=Path, default=PENN_INPUT)
    parser.add_argument("--yale", type=Path, default=YALE_INPUT)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "penn-yale-materials-2026-27")
    args = parser.parse_args()
    try:
        ledger, manifest = build_ledger(read_catalog(args.penn), read_catalog(args.yale))
        write_snapshot(args.out, ledger, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
