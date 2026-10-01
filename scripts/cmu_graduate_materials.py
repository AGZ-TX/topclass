#!/usr/bin/env python3
"""Offline evidence screen of saved CMU graduate course descriptions."""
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
CATALOG_DIR = ROOT / "data/expansion/cmu-graduate-catalog-2026-27"
CATALOG_FILE = CATALOG_DIR / "cmu-graduate.json.xz"
UNDERGRAD_DIR = ROOT / "data/expansion/cmu-catalog-2026-27"
UNDERGRAD_FILE = UNDERGRAD_DIR / "cmu.json.xz"
OUT = ROOT / "data/expansion/cmu-graduate-materials-2026-27"
URL_RE = re.compile(r"https?://[^\s<>()\]\[\"']+", re.I)
WHITESPACE_RE = re.compile(r"\s+")

# These candidates are retained only when their literal evidence is present in
# the saved official course description. The listed role is the source's wording.
NAMED_RESOURCES: dict[str, list[dict[str, Any]]] = {
    "cmu:09-710:ac762f711e8a": [
        {
            "title": "Sustainability Compass", "author": "Collins",
            "type": "named framework or guiding tool", "role": "Students will be introduced to this named guiding tool.",
            "evidence": 'Collins "Sustainability Compass"', "recurrence": False,
        },
        {
            "title": "Code of Sustainability Ethics", "author": "Collins",
            "type": "named framework or guiding tool", "role": "Students will be introduced to this named guiding tool.",
            "evidence": '"Code of Sustainability Ethics"', "recurrence": False,
        },
        {
            "title": "Framework for Strategic Sustainable Development (FSSD)", "author": "Robért/Broman",
            "type": "named framework or guiding tool", "role": "Students will be introduced to this named guiding tool.",
            "evidence": 'Robért/Broman "Framework for Strategic Sustainable Development (FSSD)"',
            "recurrence": False,
        },
        {
            "title": "Bookcase of Green Science Challenges", "author": "Collins",
            "type": "named course content organizer", "role": "The description says this named organizer organizes the technical content.",
            "evidence": 'Collins "Bookcase of Green Science Challenges"', "recurrence": False,
        },
    ],
    "cmu:16-720:8098437779ea": [
        {
            "title": "Computer Vision Algorithms and Applications", "author": "Richard Szeliski",
            "type": "recommended textbook", "role": "Recommended but not required; series, publisher, and ISBN are stated.",
            "evidence": 'Texts recommended but not required:  Title: "Computer Vision Algorithms and Applications" Author: Richard Szeliski Series: Texts in Computer Science Publisher: Springer ISBN: 978-1-84882-934-3',
            "isbn": "978-1-84882-934-3", "recurrence": True,
        },
        {
            "title": "Computer Vision: A Modern Approach", "author": "David Forsyth and Jean Ponce",
            "type": "recommended textbook", "role": "Recommended but not required; publisher and ISBN are stated.",
            "evidence": 'Title: "Computer Vision: A Modern Approach" Authors: David Forsyth and Jean Ponce Publisher: Prentice Hall ISBN: 0-13-085198-1',
            "isbn": "0-13-085198-1", "recurrence": True,
        },
    ],
    "cmu-graduate:16-722:1a6bca9afdff5802": [
        {
            "title": "Arduino kit", "author": None, "type": "course tool or kit",
            "role": "Students will purchase a kit for take-home labs in lieu of purchasing a textbook; no model or vendor is specified.",
            "evidence": 'take-home labs" done with an Arduino kit that students will purchase in lieu of purchasing a textbook',
            "recurrence": False,
        },
    ],
    "cmu:16-725:1c9b4bacb399": [
        {
            "title": "Insight Toolkit (ITK)", "author": "National Library of Medicine",
            "type": "named software library", "role": "Used for student projects; the description refers to the latest version.",
            "evidence": "National Library of Medicine Insight Toolkit ( ITK ) and SimpleITK", "recurrence": False,
        },
        {
            "title": "SimpleITK", "author": None,
            "type": "named software library", "role": "Named with the Insight Toolkit as software used for student projects.",
            "evidence": "Insight Toolkit ( ITK ) and SimpleITK, a popular open-source software library", "recurrence": False,
        },
    ],
}

GENERIC_CUES = [
    ("research papers", re.compile(
        r"(?i)\b(?:research|primary|classic|current|seminal|journal)\s+papers\b|"
        r"\bpapers? from (?:the )?(?:primary |primarily )?literature\b"),
     "Research-paper material is mentioned, but individual titles are not supplied."),
    ("research articles", re.compile(r"(?i)\bprimary research articles?\b"),
     "Primary research articles are mentioned, but individual titles are not supplied."),
    ("books and articles", re.compile(r"(?i)\bkey books and articles\b"),
     "Books and articles are identified as readings, but no individual titles are supplied."),
    ("graduate-level texts", re.compile(r"(?i)\bgraduate-level texts\b"),
     "Graduate-level texts are mentioned, but individual titles are not supplied."),
    ("case studies", re.compile(r"(?i)\bcase studies?\b"),
     "Case studies are identified as course material or examples; individual case titles are not supplied."),
    ("science-writing examples", re.compile(r"(?i)\bexamples of high-quality science writing\b"),
     "Examples of science writing are mentioned, but the works are not named."),
    ("potential lecture videos", re.compile(r"(?i)\blectures may also be videoed for public distribution\b"),
     "The description says some or all lectures may be videoed; availability is not confirmed."),
    ("syllabus availability statement", re.compile(r"(?i)\bdetailed syllabus of the course is provided on the URL given below\b"),
     "A detailed syllabus is referenced, but no syllabus URL or contents were captured in the saved description."),
]

URL_CONTEXT = re.compile(
    r"(?i)\b(?:please refer to|most recent schedule updates|course comparison|"
    r"go to the .*? website|view .*? course descriptions|website to view)\b")


def clean(value: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(value or "").replace("\xa0", " ").replace("\u200b", "")).strip()


def normalize_title(value: str) -> str:
    return clean(value).strip(" \t\r\n.,;:!?\"“”‘’()[]")


def title_author_key(title: str, author: str | None = None, edition: str | None = None) -> str:
    basis = "\0".join((normalize_title(title).casefold(), clean(author).casefold(), clean(edition).casefold()))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:20]


def context_excerpt(text: str, start: int, end: int, radius: int = 170) -> str:
    return clean(text[max(0, start - radius):min(len(text), end + radius)])[:520]


def description_source_urls(course: dict[str, Any]) -> list[str]:
    urls = [url for url in course.get("source_urls", [])
            if url and "enr-apps.andrew.cmu.edu/open/SOC/SOCServlet/search" not in url]
    if not urls and course.get("source_url"):
        urls = [course["source_url"]]
    return sorted(set(urls))


def named_resources(course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = clean(course.get("description") or "")
    output = []
    for spec in NAMED_RESOURCES.get(course["course_key"], []):
        match = re.search(re.escape(clean(spec["evidence"])), text, re.I)
        if not match:
            raise ValueError(f"Saved description no longer supports {course['course_key']}: {spec['evidence']}")
        sources = description_source_urls(course)
        isbn = spec.get("isbn")
        output.append({
            "material_identity_key": title_author_key(spec["title"], spec.get("author")),
            "resource_type": spec["type"],
            "exact_source_title": spec["title"],
            "author_or_editor": spec.get("author"),
            "citation": f"{spec['title']} — {spec['author']}" if spec.get("author") else spec["title"],
            "edition": None,
            "isbn": isbn,
            "assignment_role": spec["role"],
            "assigned_or_suggested": spec["role"],
            "source_title": "Saved Carnegie Mellon graduate course description",
            "source_url": sources[0] if sources else "",
            "source_urls": sources,
            "evidence_excerpt": context_excerpt(text, match.start(), match.end()),
            "evidence_location": f"CMU graduate inventory description: {course['code']} {course['title']}",
            "evidence_scope": "Captured official description only; no syllabus or term-specific materials were opened.",
            "recurrence_eligible": bool(spec["recurrence"]),
            "bibliographic_identity_confirmed": False,
            "checked_on": checked_on,
        })
    return output


def generic_materials(course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = clean(course.get("description") or "")
    sources = description_source_urls(course)
    statements: dict[tuple[str, str], dict[str, Any]] = {}
    for kind, pattern, wording in GENERIC_CUES:
        for match in pattern.finditer(text):
            excerpt = context_excerpt(text, match.start(), match.end(), 150)
            key = (kind, excerpt.casefold())
            if key in statements:
                continue
            statements[key] = {
                "material_identity_key": hashlib.sha256(
                    (course["course_key"] + "\0" + kind + "\0" + excerpt).encode("utf-8")
                ).hexdigest()[:20],
                "statement_type": kind,
                "resource_type": kind,
                "exact_source_title": None,
                "citation": None,
                "assignment_role": "Course-description material statement; item-level assignment status is not stated.",
                "assigned_or_suggested": wording,
                "source_title": "Saved Carnegie Mellon graduate course description",
                "source_url": sources[0] if sources else "",
                "source_urls": sources,
                "evidence_excerpt": excerpt,
                "evidence_location": f"CMU graduate inventory description: {course['code']} {course['title']}",
                "evidence_scope": "Generic material statement only; no individual bibliography or syllabus was checked.",
                "recurrence_eligible": False,
                "checked_on": checked_on,
            }
    return [statements[key] for key in sorted(statements)]


def course_resource_urls(course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = clean(course.get("description") or "")
    sources = description_source_urls(course)
    found = []
    seen = set()
    for match in URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:!?)\"'")
        if url in seen:
            continue
        seen.add(url)
        prefix = text[max(0, match.start() - 180):match.start()]
        if not URL_CONTEXT.search(prefix):
            continue
        excerpt = context_excerpt(text, match.start(), match.end(), 150)
        found.append({
            "material_identity_key": hashlib.sha256(("url:" + url.casefold()).encode()).hexdigest()[:20],
            "resource_type": "course resource URL",
            "exact_source_title": url,
            "citation": url,
            "assignment_role": "Course description links to this course/schedule reference; destination was not opened in this offline scan.",
            "assigned_or_suggested": excerpt,
            "source_title": "Saved Carnegie Mellon graduate course description",
            "source_url": sources[0] if sources else "",
            "source_urls": sources,
            "material_url": url,
            "evidence_excerpt": excerpt,
            "evidence_location": f"CMU graduate inventory description: {course['code']} {course['title']}",
            "evidence_scope": "URL captured from catalog description only; its contents were not checked.",
            "material_url_followup_status": "not-researched; no new web requests in this scan",
            "recurrence_eligible": False,
            "checked_on": checked_on,
        })
    return found


def undergraduate_link(course: dict[str, Any], undergraduate_keys: set[str]) -> dict[str, Any]:
    match_status = course.get("undergraduate_catalog_match_status", "not-recorded")
    candidates = course.get("undergraduate_catalog_course_keys", []) or []
    if course.get("undergraduate_catalog_overlap") is True:
        if (match_status != "exact-match-unique" or candidates != [course["course_key"]]
                or course["course_key"] not in undergraduate_keys):
            raise ValueError(f"Invalid exact undergraduate identity link for {course['course_key']}")
        return {
            "status": "exact-shared-course-key",
            "undergraduate_course_key": course["course_key"],
            "match_basis": course.get("undergraduate_catalog_match_basis", ""),
            "candidate_course_keys": candidates,
        }
    status = ("code-title-conflict-no-merge" if match_status == "code-title-conflict"
              else "no-undergraduate-match")
    return {
        "status": status,
        "undergraduate_course_key": None,
        "match_basis": course.get("undergraduate_catalog_match_basis", ""),
        "candidate_course_keys": candidates,
    }


def screen_course(course: dict[str, Any], undergraduate_keys: set[str], checked_on: str) -> dict[str, Any]:
    description = clean(course.get("description") or "")
    sources = description_source_urls(course) if description else []
    named = named_resources(course, checked_on) if description else []
    generic = generic_materials(course, checked_on) if description else []
    urls = course_resource_urls(course, checked_on) if description else []
    materials = named + urls

    if not description:
        status = "not-researched"
        status_evidence = "No course-description text was present in the saved graduate inventory; no materials were inferred from course title or schedule data."
    elif named or generic:
        status = "found"
        status_evidence = "The saved official description contains a named resource or an explicit material-type statement; no complete bibliography was checked."
    else:
        status = "searched-no-book-evidence"
        status_evidence = "The saved official description was scanned and no named book citation or targeted material statement was found; this does not establish absence of course materials."

    gaps = [
        "Only the saved course-description text was scanned; no new web requests were made.",
        "Course-specific syllabi, instructor pages, LMS content, textbook lists, and current section material lists were not researched.",
        "Fall 2026 term offerings are schedule facts stored separately; a listed offering does not establish its readings or books.",
    ]
    if not description:
        gaps.append("This identity has no captured course-description text, so description-based material screening was not performed.")
    if urls:
        gaps.append("One or more URLs are printed in the description; their destinations were not opened.")
    if course.get("catalog_year") == "not-stated-by-source" and description:
        gaps.append("The source description does not state its catalog year; a Fall 2026 schedule row, if present, is kept distinct.")

    return {
        "course_key": course["course_key"],
        "course_record_id": course.get("course_record_id", ""),
        "institution": "Carnegie Mellon University",
        "university": "Carnegie Mellon University",
        "school": course.get("school", ""),
        "course_code": course.get("code", ""),
        "course_title": course.get("title", ""),
        "catalog_department": course.get("catalog_department", ""),
        "catalog_year": course.get("catalog_year", "not-stated-by-source"),
        "catalog_term_labels": course.get("catalog_term_labels", []),
        "source_academic_years": course.get("source_academic_years", []),
        "description_status": course.get("description_status", "not-in-source-row"),
        "catalog_description_material_check_status": "checked" if description else "not-researched",
        "catalog_description_source_url": sources[0] if sources else "",
        "catalog_description_source_urls": sources,
        "status": status,
        "status_scope": "Saved CMU graduate inventory descriptions only; no new source requests or syllabus checks.",
        "status_evidence": status_evidence,
        "undergraduate_identity_link": undergraduate_link(course, undergraduate_keys),
        "term_offering_status": course.get("offering_status", "not-stated"),
        "term_offering_count": len(course.get("term_offerings", [])),
        "term_offering_terms": sorted({item.get("semester", "") for item in course.get("term_offerings", []) if item.get("semester")}),
        "term_offering_source_urls": sorted({item.get("source_url", "") for item in course.get("term_offerings", []) if item.get("source_url")}),
        "materials": materials,
        "catalog_material_mentions_without_citation": generic,
        "course_specific_material_search_status": "not-researched",
        "course_specific_material_search_note": "No course websites or syllabi were opened in this materials scan.",
        "syllabus_search_status": "not-researched",
        "source_records": course.get("source_records", []),
        "gaps": gaps,
        "checked_on": checked_on,
        "knowledge_processed": False,
    }


def build_ledger(inventory: dict[str, Any], undergraduate: dict[str, Any],
                 source_sha256: str, checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    rows = inventory.get("courses", [])
    undergrad_rows = undergraduate.get("courses", [])
    if not isinstance(rows, list) or not isinstance(undergrad_rows, list):
        raise ValueError("CMU inventories must contain courses arrays")
    grad_keys = [course.get("course_key") for course in rows]
    undergraduate_keys = {course.get("course_key") for course in undergrad_rows}
    if not all(grad_keys) or len(grad_keys) != len(set(grad_keys)):
        raise ValueError("Graduate inventory course keys must be unique and non-empty")
    screened = [screen_course(course, undergraduate_keys, checked_on) for course in rows]
    screened.sort(key=lambda row: row["course_key"])
    links = [row for row in screened if row["undergraduate_identity_link"]["status"] == "exact-shared-course-key"]
    source_rows = {row["course_key"]: row for row in rows}
    description_count = sum(bool(source_rows[key].get("description")) for key in grad_keys)
    all_materials = [item for row in screened for item in row["materials"]]
    status_counts = Counter(row["status"] for row in screened)
    payload = {
        "institution": "Carnegie Mellon University",
        "catalog_year": "2026-27",
        "catalog_scope": "Offline materials screen of descriptions captured in the CMU graduate course inventory; descriptions, graduate listings, and Fall 2026 scheduled offerings are distinct source scopes.",
        "courses": screened,
    }
    manifest = {
        "institution": "Carnegie Mellon University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "source_catalog_file": "data/expansion/cmu-graduate-catalog-2026-27/cmu-graduate.json.xz",
        "source_catalog_sha256": source_sha256,
        "source_undergraduate_catalog_file": "data/expansion/cmu-catalog-2026-27/cmu.json.xz",
        "total_course_keys": len(screened),
        "unique_course_keys": len(set(grad_keys)),
        "exact_shared_undergraduate_identity_count": len(links),
        "new_or_unmatched_graduate_identity_count": len(screened) - len(links),
        "code_title_conflict_identity_count": sum(
            row["undergraduate_identity_link"]["status"] == "code-title-conflict-no-merge" for row in screened),
        "status_counts": dict(sorted(status_counts.items())),
        "course_descriptions_with_text": description_count,
        "course_descriptions_not_captured": len(screened) - description_count,
        "named_material_records": sum(bool(item.get("exact_source_title")) and item.get("resource_type") != "course resource URL" for item in all_materials),
        "recurrence_eligible_named_material_records": sum(bool(item.get("exact_source_title")) and bool(item.get("recurrence_eligible")) for item in all_materials),
        "unique_recurrence_eligible_material_identity_keys": len({item["material_identity_key"] for item in all_materials if item.get("recurrence_eligible")}),
        "course_resource_url_records": sum(item.get("resource_type") == "course resource URL" for item in all_materials),
        "generic_material_statement_records": sum(len(row["catalog_material_mentions_without_citation"]) for row in screened),
        "term_offering_rows": sum(row["term_offering_count"] for row in screened),
        "identities_with_term_offerings": sum(bool(row["term_offering_count"]) for row in screened),
        "term_schedule_materials_checked": 0,
        "syllabi_systematically_searched": 0,
        "new_web_requests": 0,
        "books_downloaded": False,
        "identity_link_rule": "Only rows whose CMU graduate catalog manifest says exact-match-unique and whose sole undergraduate_catalog_course_keys element exactly equals course_key receive an undergraduate link. Code/title conflicts stay separate.",
        "catalog_material_check_scope": "Only saved description fields in the finalized CMU graduate inventory were scanned. Named citations are direct-text candidates, not external bibliographic verification. Generic material mentions and course URLs do not establish a complete reading list.",
        "gap_note": "The source inventory covers seven graduate-list source pages plus a Fall 2026 public Schedule of Classes snapshot, not one comprehensive CMU graduate catalog. Of 2,152 identities, only 201 have captured description text. Empty descriptions and term-only rows remain not-researched; no materials were inferred from titles or schedule rows.",
    }
    return payload, manifest


def validate(payload: dict[str, Any], manifest: dict[str, Any], source_keys: set[str] | None = None) -> None:
    rows = payload.get("courses")
    if not isinstance(rows, list):
        raise ValueError("CMU graduate materials courses must be a list")
    keys = [row.get("course_key") for row in rows]
    if not all(keys) or len(keys) != len(set(keys)):
        raise ValueError("Each CMU graduate identity must have exactly one ledger row")
    if source_keys is not None and set(keys) != source_keys:
        raise ValueError("Ledger course keys do not match the graduate inventory")
    allowed = {"found", "searched-no-public-material", "searched-no-book-evidence",
               "source-access-limited", "ambiguous", "not-researched"}
    for row in rows:
        if row.get("status") not in allowed:
            raise ValueError(f"Invalid status for {row['course_key']}: {row.get('status')}")
        link = row.get("undergraduate_identity_link", {})
        if link.get("status") == "exact-shared-course-key" and link.get("undergraduate_course_key") != row["course_key"]:
            raise ValueError(f"Shared undergraduate identity must reuse exact course_key: {row['course_key']}")
        for material in row.get("materials", []):
            if not all(material.get(field) for field in ("source_url", "evidence_excerpt", "evidence_location")):
                raise ValueError(f"Named material lacks direct source evidence: {row['course_key']}")
            if material.get("exact_source_title") and not material.get("citation"):
                raise ValueError(f"Named resource lacks citation: {row['course_key']}")
        for statement in row.get("catalog_material_mentions_without_citation", []):
            if not statement.get("evidence_excerpt") or statement.get("recurrence_eligible") is not False:
                raise ValueError(f"Generic material mention must include evidence and be recurrence-ineligible: {row['course_key']}")
    if len(rows) != manifest.get("total_course_keys"):
        raise ValueError("Manifest course count does not match")


def load_inputs(catalog_path: Path, undergraduate_path: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    compressed = catalog_path.read_bytes()
    catalog_manifest = json.loads((catalog_path.parent / "manifest.json").read_text(encoding="utf-8"))
    entry = next(item for item in catalog_manifest["files"] if item["file"] == catalog_path.name)
    digest = hashlib.sha256(compressed).hexdigest()
    if digest != entry.get("compressed_sha256"):
        raise ValueError("CMU graduate inventory checksum does not match its manifest")
    inventory = json.loads(lzma.decompress(compressed))
    with lzma.open(undergraduate_path, "rt", encoding="utf-8") as stream:
        undergraduate = json.load(stream)
    return inventory, undergraduate, digest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = "cmu-graduate-materials.json.xz"
    compressed = lzma.compress((json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), preset=6)
    manifest["files"] = [{
        "file": filename, "collection": "materials", "records": len(payload["courses"]),
        "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }]
    (out_dir / filename).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=CATALOG_FILE)
    parser.add_argument("--undergraduate", type=Path, default=UNDERGRAD_FILE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        inventory, undergraduate, source_sha = load_inputs(args.catalog, args.undergraduate)
        payload, manifest = build_ledger(inventory, undergraduate, source_sha, args.checked_on)
        validate(payload, manifest, {row["course_key"] for row in inventory["courses"]})
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError, StopIteration) as error:
        parser.exit(1, f"ERROR: {error}\n")
    print(f"Saved offline CMU graduate material evidence for {len(payload['courses'])} course keys to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
