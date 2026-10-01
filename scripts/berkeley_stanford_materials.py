#!/usr/bin/env python3
"""Build a source-scoped UC Berkeley and Stanford course-material research ledger."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import lzma
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INVENTORY_DIR = ROOT / "data" / "expansion" / "course-inventory-2026-27"
DEFAULT_OUT = ROOT / "data" / "expansion" / "berkeley-stanford-materials-2026-27"
BERKELEY_CLASS_SEARCH = "https://classes.berkeley.edu/"
BERKELEY_STORE_LOOKUP = "https://calstudentstore.berkeley.edu/textbooks"
BERKELEY_AFFORDABLE_MATERIALS = "https://guides.lib.berkeley.edu/affordable-resources"
STANFORD_EXPLORECOURSES = "https://explorecourses.stanford.edu/"
STANFORD_BOOKSTORE = "https://www.bkstr.com/stanfordstore/shop/textbooks-and-course-materials"
STANFORD_LAW_TEXTBOOKS = "https://law.stanford.edu/education/courses/stanford-law-textbook-lists/"
CATALOG_YEAR = "2026-27"

MATERIAL_CUE = re.compile(
    r"\b(?:textbooks?|course readers?|core texts?|required books?|required texts?|"
    r"assigned readings?|required readings?|course materials?|reading list|"
    r"readings?\s+(?:include|from|consist of|are)|texts?\s+(?:include|from|consist of|are)|"
    r"books?\s+(?:include|from|consist of|are)|(?:we|students|course|class)\s+will\s+read|"
    r"we\s+read|"
    r"there is no textbook)\b",
    re.IGNORECASE,
)
SPECIFIC_WORKS = (
    "In Eynem", "Principles of Neurobiology", "Pattern Breakers", "Shijing", "Chuci",
    "Apology", "Crito", "Gilgamesh", "Aqhat", "Hebrew Bible", "New Testament",
    "Rig-Veda", "Brahmanas", "Upanishads", "Mahabharata", "Ramayana",
    "Pedagogy of the Oppressed", "Waste Tide", "After the Human",
    "Posthumanism: A Critical Analysis", "Eternal Hospital", "Folding Beijing",
    "Reincarnated Giant", "Taking Care of Humanity", "Taking Care of God",
    "Song of Solomon", "Madame Bovary", "Westworld", "The Headstrong Historian",
    "Bhagavad-Gita", "Things Fall Apart", "Hamlet", "As You Like It", "Richard III",
    "Changes in a California Estuary: A Profile of Elkhorn Slough", "MUL.APIN",
    "Kebra Nagast", "Oedipus Rex", "Medea", "The Federalist Papers", "The Fifth Season",
    "Dirty Computer", "Binti", "The Darker Face of the Earth", "Mojada", "Posthman",
    "Mariama Diallo's Master", "Matson et al. 2016",
)
SPECIFIC_WORK_RE = re.compile(
    "|".join(re.escape(item) for item in sorted(SPECIFIC_WORKS, key=len, reverse=True)),
    re.IGNORECASE,
)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'“‘])")

BERKELEY_BNC_FAILURES = {
    "COMPSCI168": {
        "term": "Fall 2026",
        "term_code": "2268",
        "section": "001",
        "class_section": "001 LEC 001",
        "class_search_url": "https://classes.berkeley.edu/content/2026-fall-compsci-168-001-lec-001",
        "textbook_page_url": "https://bncvirtual.com/vb_buy2.php?ACTION=registrar&FVGRP=BER&TERMCOURSES=2268%7CBERKELEY%7CCOMPSCI%20168%20001",
        "course_number": "168",
        "department": "COMPSCI",
        "section_id": "28960",
    },
    "STAT135": {
        "term": "Fall 2026",
        "term_code": "2268",
        "section": "001",
        "class_section": "001 LEC 001",
        "class_search_url": "https://classes.berkeley.edu/content/2026-fall-stat-135-001-lec-001",
        "textbook_page_url": "https://bncvirtual.com/vb_buy2.php?ACTION=registrar&FVGRP=BER&TERMCOURSES=2268%7CBERKELEY%7CSTAT%20135%20001",
        "course_number": "135",
        "department": "STAT",
        "section_id": "20761",
    },
}


def plain_description(value: str) -> str:
    """Decode catalog text while preserving its words, including angle-bracketed titles."""
    return html.unescape(value or "").replace("\xa0", " ").replace("\u200b", "")


def split_sentences(value: str) -> list[str]:
    return [part.strip() for part in SENTENCE_SPLIT.split(value) if part.strip()]


def evidence_sentences(description: str) -> list[str]:
    if not description:
        return []
    found = []
    for sentence in split_sentences(plain_description(description)):
        if MATERIAL_CUE.search(sentence):
            cleaned = " ".join(sentence.split())
            if cleaned not in found:
                found.append(cleaned)
    return found


def matched_works(excerpt: str) -> list[str]:
    result = []
    for match in SPECIFIC_WORK_RE.finditer(excerpt):
        value = match.group(0)
        if value.casefold() not in {item.casefold() for item in result}:
            result.append(value)
    return result


def material_type(excerpt: str) -> str:
    lowered = excerpt.casefold()
    if "textbook" in lowered or "core text" in lowered or "course reader" in lowered:
        return "textbook_or_course_text"
    if "book" in lowered:
        return "book_or_monograph"
    if "reading" in lowered or "texts include" in lowered or "texts from" in lowered:
        return "assigned_reading_reference"
    return "course_material_reference"


def assignment_wording(excerpt: str) -> str:
    match = re.search(r"\b(required|assigned|recommended|suggested|optional)\b", excerpt, re.I)
    if match:
        return match.group(0)
    if re.search(r"\b(?:we|students|course|class)\s+will\s+read\b|\breadings?\s+(?:include|from)\b", excerpt, re.I):
        return "Catalog describes these as readings; required/suggested status is not stated"
    if re.search(r"\b(?:textbook|core text|course reader)\b", excerpt, re.I):
        return "Catalog describes a course text; required/suggested status is not stated"
    return "Not stated in the catalog description"


def source_links(course: dict[str, Any]) -> list[dict[str, Any]]:
    views = course.get("catalog_views") or []
    if views:
        return [{
            "catalog_name": view.get("catalog_name", ""),
            "catalog_scope": view.get("catalog_scope", ""),
            "source_url": view.get("source_url", ""),
            "catalog_id": view.get("catalog_id", ""),
            "checked_on": view.get("checked_on", course.get("catalog_snapshot_date", "")),
        } for view in views]
    return [{
        "catalog_name": course.get("catalog_name", ""),
        "catalog_scope": course.get("catalog_scope", ""),
        "source_url": course.get("source_url", ""),
        "checked_on": course.get("catalog_snapshot_date", ""),
    }]


def extract_description_materials(course: dict[str, Any], checked_on: str) -> tuple[list[dict[str, Any]], list[str]]:
    description = plain_description(course.get("description", ""))
    sentences = evidence_sentences(description)
    items = []
    seen = set()
    links = course.get("source_urls") or [course.get("source_url", "")]
    source_url = links[0] if links else ""
    for excerpt in sentences:
        for work in matched_works(excerpt):
            key = (work.casefold(), excerpt.casefold())
            if key in seen:
                continue
            seen.add(key)
            items.append({
                "material_type": material_type(excerpt),
                "exact_source_title_or_citation": work,
                "assigned_vs_suggested_wording": assignment_wording(excerpt),
                "source_url": source_url,
                "source_urls": links,
                "evidence_excerpt": excerpt,
                "evidence_location": f"Official {course.get('catalog_name') or course.get('catalog_year', CATALOG_YEAR)} course description; {course.get('course_key')}",
                "checked_on": checked_on,
                "source_scope": "Annual catalog description; a term-specific syllabus or bookstore adoption was not verified by this item.",
            })
    return items, sentences


def course_status(course: dict[str, Any], materials: list[dict[str, Any]], mentions: list[str]) -> tuple[str, str]:
    if not course.get("description", "").strip():
        return "not-researched", "The imported catalog record has no description text; no course-specific material source was queried."
    if materials:
        return "found", "The official catalog description explicitly names the material(s) recorded below; term-specific adoption is not established."
    if course.get("institution") == "UC Berkeley" and course.get("code") in BERKELEY_BNC_FAILURES:
        return "source-access-limited", "The official current-term textbook lookup link was tested for a section of this course, but the bookstore did not locate the registrar-passed course. This is not evidence of no textbook."
    if mentions:
        return "ambiguous", "The official catalog description mentions course texts/materials but does not identify a complete source title or citation."
    return "searched-no-book-evidence", "Only the official annual catalog description was checked; it contains no explicit material citation. This does not establish that the course has no textbook or readings."


def make_row(course: dict[str, Any], checked_on: str) -> dict[str, Any]:
    materials, mentions = extract_description_materials(course, checked_on)
    status, status_evidence = course_status(course, materials, mentions)
    school = course.get("institution")
    row = {
        "institution": school,
        "course_key": course["course_key"],
        "course_code": course.get("code", ""),
        "course_title": course.get("title", ""),
        "catalog_year": CATALOG_YEAR,
        "status": status,
        "status_evidence": status_evidence,
        "checked_on": checked_on,
        "materials": materials,
        "sources_checked": [{
            "source_type": "annual_course_catalog_description",
            "source_title": "AY 2026-27 official catalog course description",
            "source_urls": course.get("source_urls", []),
            "source_views": source_links(course),
            "evidence_location": f"Course record description field; {course['course_key']}",
            "evidence_excerpt": mentions[0] if mentions else "No material-specific phrase found in the imported course description.",
            "checked_on": checked_on,
            "scope": "Catalog description only; not a term-specific syllabus/material list.",
        }],
        "catalog_material_mentions_without_citation": [
            excerpt for excerpt in mentions
            if excerpt not in {item["evidence_excerpt"] for item in materials}
        ],
        "knowledge_processed": False,
    }
    if school == "UC Berkeley":
        row["identified_material_lookup"] = {
            "source_url": BERKELEY_STORE_LOOKUP,
            "source_name": "Cal Student Store textbook lookup linked from Berkeley Class Search",
            "status": "System-level store endpoint timed out; not queried course-by-course.",
            "scope": "The official 2026 Fall Class Search detail identifies a B&N lookup action, but the annual catalog records are not term offerings.",
        }
    else:
        row["identified_material_lookup"] = {
            "source_url": STANFORD_BOOKSTORE,
            "source_name": "Stanford Bookstore Find Your Textbooks",
            "status": "Current-term course list became inaccessible behind a WAF 403 challenge before per-course adoptions could be queried.",
            "scope": "Storefront search identified for Autumn 2026; catalog course record is not proof that the course is scheduled in that quarter.",
        }
    test = BERKELEY_BNC_FAILURES.get(course.get("code", "")) if school == "UC Berkeley" else None
    if test:
        row["identified_material_lookup"].update({
            "class_search_url": test["class_search_url"],
            "bookstore_course_url": test["textbook_page_url"],
            "term": test["term"],
            "section": test["class_section"],
            "evidence_excerpt": f"Warning: the following Course passed from your registrar was not located: Term {test['term_code']}: {test['department']} {test['course_number']} {test['section']}. ",
            "status": "The official BNC page loaded, but it did not locate the registrar-passed course; materials remain unresolved.",
        })
    return row


def load_inventory(directory: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    all_courses = []
    for entry in manifest.get("files", []):
        raw = (directory / entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["compressed_sha256"]:
            raise ValueError(f"Inventory SHA-256 mismatch: {entry['file']}")
        payload = json.loads(lzma.decompress(raw))
        courses = payload.get("courses", [])
        if len(courses) != entry["records"]:
            raise ValueError(f"Inventory record count mismatch: {entry['file']}")
        all_courses.extend(courses)
    keys = [course.get("course_key") for course in all_courses]
    if not all(keys) or len(keys) != len(set(keys)):
        raise ValueError("Inventory course_key values must be non-empty and unique")
    return manifest, all_courses


def build_ledger(courses: list[dict[str, Any]], checked_on: str) -> list[dict[str, Any]]:
    return [make_row(course, checked_on) for course in courses]


def build_manifest(inventory_manifest: dict[str, Any], ledger: list[dict[str, Any]], checked_on: str) -> dict[str, Any]:
    statuses = Counter(row["status"] for row in ledger)
    by_school = {}
    for school in sorted({row["institution"] for row in ledger}):
        rows = [row for row in ledger if row["institution"] == school]
        by_school[school] = {
            "course_rows": len(rows),
            "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
            "description_only_rows": sum(any(source["scope"].startswith("Catalog description only") for source in row["sources_checked"]) for row in rows),
            "course_specific_material_items_from_description": sum(len(row["materials"]) for row in rows),
        }
    return {
        "catalog_year": CATALOG_YEAR,
        "checked_on": checked_on,
        "institution_course_rows": len(ledger),
        "unique_course_keys": len({row["course_key"] for row in ledger}),
        "status_counts": dict(sorted(statuses.items())),
        "institutions": by_school,
        "catalog_inventory_source_manifest": "data/expansion/course-inventory-2026-27/manifest.json",
        "coverage_statement": "One materials research-status row is written for every imported UC Berkeley and Stanford course_key. Course descriptions were checked for explicit material mentions. Catalog descriptions are annual catalog evidence, not term-specific syllabus or textbook adoptions.",
        "no_material_inference": True,
        "material_source_tests": {
            "berkeley_class_search": {
                "url": "https://classes.berkeley.edu/content/2026-fall-compsci-168-001-lec-001",
                "http_status": 200,
                "textbook_field": "Generic text: See class syllabus or Cal Student Store for the most current information.",
                "official_script_behavior": "The Class Search page's bn_link method builds a BNC virtual bookstore URL from the term, department, course number, and class number.",
                "cal_student_store_lookup": {
                    "url": BERKELEY_STORE_LOOKUP,
                    "result": "Connection timed out in direct requests and web retrieval during this run.",
                },
                "tested_section_queries": [BERKELEY_BNC_FAILURES[key] for key in sorted(BERKELEY_BNC_FAILURES)],
                "interpretation": "The BNC page was reachable, but its official registrar-passed course lookup returned 'Course ... was not located' for two tested Fall 2026 sections. This does not establish that no textbook or course material exists.",
            },
            "stanford_bookstore": {
                "store_url": STANFORD_BOOKSTORE,
                "catalog_research_url": STANFORD_EXPLORECOURSES,
                "official_catalog_course_materials_url": "https://arthandbook.stanford.edu/teaching/course-preparation",
                "evidence_from_official_guidance": "Stanford describes Canvas as its preferred method for distributing course materials; textbook requests are submitted through the Stanford Bookstore, with required/recommended status.",
                "public_store_api_tests": [
                    {"endpoint": "https://svc.bkstr.com/store/config?storeName=stanfordstore&storeNumber=670&langId=en_US", "http_status": 200, "result": "Store ID 10161; catalog ID 11077."},
                    {"endpoint": "https://svc.bkstr.com/courseMaterial/info?storeId=10161", "http_status": 200, "result": "Stanford University program, Autumn 2026 term ID 100093258."},
                    {"endpoint": "https://svc.bkstr.com/courseMaterial/courses?storeId=10161&termId=100093258", "http_status": 200, "result": "One successful public course-section roster response (290,010 bytes)."},
                    {"endpoint": "https://svc.bkstr.com/courseMaterial/courses?storeId=10161&termId=100093258", "http_status": 403, "result": "PerimeterX response with appId PX6tnJz910 and challenge script; no per-course material response was collected."},
                ],
                "bookstore_results_api": "https://svc.bkstr.com/courseMaterial/results (identified in the public bookstore application; not called because the term course lookup was blocked).",
                "interpretation": "The Stanford Bookstore source is the official course-adoption path, but this run could not consistently retrieve the per-course list. No absence-of-textbook claims are made from the failed lookup.",
            },
            "stanford_law_textbook_lists": {
                "url": STANFORD_LAW_TEXTBOOKS,
                "indexed_coverage": "Stanford Law page identifies 2026-27 Autumn lists for 1L and 2L/3L/Advanced Degree courses.",
                "access_test": "HTTP 403 from web retrieval and requests; guessed direct PDFs returned 404. No Law titles were imported from search snippets.",
            },
        },
        "files": [],
    }


def write_snapshot(out_dir: Path, ledger: list[dict[str, Any]], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {"catalog_year": CATALOG_YEAR, "materials": ledger}
    compressed = lzma.compress((json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"), preset=6)
    filename = "berkeley-stanford-materials.json.xz"
    (out_dir / filename).write_bytes(compressed)
    manifest["files"] = [{
        "file": filename,
        "records": len(ledger),
        "compressed_bytes": len(compressed),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(ledger)} Berkeley/Stanford materials research rows to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=INVENTORY_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        manifest, courses = load_inventory(args.source)
        if set(manifest.get("institutions", [])) != {"UC Berkeley", "Stanford University"}:
            raise ValueError("Expected the shared Berkeley/Stanford 2026-27 course inventory")
        ledger = build_ledger(courses, args.checked_on)
        write_snapshot(args.out, ledger, build_manifest(manifest, ledger, args.checked_on))
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
