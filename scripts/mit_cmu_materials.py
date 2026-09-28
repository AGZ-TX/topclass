#!/usr/bin/env python3
"""Screen MIT and CMU catalog descriptions and build a course-keyed evidence ledger."""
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
MIT_FILE = ROOT / "data/expansion/mit-catalog-2026-27/mit.json.xz"
CMU_FILE = ROOT / "data/expansion/cmu-catalog-2026-27/cmu.json.xz"
OUT = ROOT / "data/expansion/mit-cmu-materials-2026-27"
URL_RE = re.compile(r"""https?://[^\s<>()\]\["']+""", re.I)

# Each record is backed by an explicit title and excerpt in the imported
# institution catalog. No title is inferred from a course name.
NAMED: dict[tuple[str, str], list[dict[str, Any]]] = {
    ("MIT", "15.718"): [
        ("book", "Disciplined Entrepreneurship: 24 Steps to a Successful Startup", None,
         "Disciplined Entrepreneurship: 24 Steps to a Successful Startup", "used course book",
         "knowledge imparted by the books Disciplined Entrepreneurship: 24 Steps to a Successful Startup"),
        ("workbook", "Disciplined Entrepreneurship Workbook", None,
         "Disciplined Entrepreneurship Workbook", "used course book/workbook",
         "and the Disciplined Entrepreneurship Workbook"),
    ],
    ("MIT", "11.172"): [
        ("book", "Walking the Clouds", "Grace Dillon",
         "Grace Dillon, Walking the Clouds", "example in course readings",
         "Readings in Indigenous futurisms (e.g., Grace Dillon's Walking the Clouds)"),
    ],
    ("MIT", "11.235"): [
        ("book", "Invisible Cities", "Italo Calvino", "Italo Calvino, Invisible Cities",
         "critical course reading", "Using a critical reading of Italo Calvino's Invisible Cities"),
        ("book", "Good City Form", "Kevin Lynch", "Kevin Lynch, Good City Form",
         "course reading/reference text", "Kevin Lynch's \"Good City Form\""),
        ("book", "The Right to the City", "Henri Lefebvre", "Henri Lefebvre, The Right to the City",
         "course reading/reference text", "Henri Lefebvre's \"The Right to the City\""),
    ],
    ("MIT", "6.7480"): [
        ("book", "Information Theory: From Coding to Learning", None,
         "Recent textbook with the same title as the course; author/edition not given",
         "course text", "Fast-paced journey through a recent textbook with the same title"),
    ],
    ("MIT", "15.620"): [
        ("statute", "Title 35, United States Code", None,
         "Key sections of the US patent statute (Title 35, US Code)", "reading material",
         "Reading materials include key sections of the US patent statute (Title 35, US Code)"),
        ("judicial decisions", None, None, None, "reading material; decisions not individually named",
         "and related judicial decisions"),
    ],
    ("MIT", "21L.320"): [
        ("book", "Moby-Dick", None, "Moby-Dick", "previous-term example; not verified for a current offering",
         "The Big Books taught in previous terms include Moby-Dick"),
        ("book", "Canterbury Tales", None, "Canterbury Tales", "previous-term example; not verified for a current offering",
         "Moby-Dick, Canterbury Tales"),
        ("book", "The Faerie Queene", None, "The Faerie Queene", "previous-term example; not verified for a current offering",
         "and the Faerie Queene"),
    ],
    ("CMU", "09-522"): [
        ("book", "Practical Kinetics and Mechanisms of Chemical and Enzymatic Reactions", "A. D. Ryabov",
         "A. D. Ryabov, Practical Kinetics and Mechanisms of Chemical and Enzymatic Reactions, Cambridge Scholars Publishing",
         "course text", "The course is supplied by the recently published text (A. D. Ryabov \"Practical Kinetics and Mechanisms of Chemical and Enzymatic Reactions\" Cambridge Scholars Publishing"),
    ],
    ("CMU", "09-722"): [
        ("book", "Practical Kinetics and Mechanisms of Chemical and Enzymatic Reactions", "A. D. Ryabov",
         "A. D. Ryabov, Practical Kinetics and Mechanisms of Chemical and Enzymatic Reactions, Cambridge Scholars Publishing",
         "course text", "The course is supplied by the recently published text (A. D. Ryabov \"Practical Kinetics and Mechanisms of Chemical and Enzymatic Reactions\" Cambridge Scholars Publishing"),
    ],
    ("CMU", "15-359"): [
        ("textbook", "Introduction to Probability for Computing", "Harchol-Balter",
         "Introduction to Probability for Computing, by Prof. Harchol-Balter; Chapters 18-27",
         "assigned textbook chapters", "It will cover Chapters 18-27 of the same textbook, \"Introduction to Probability for Computing\", by Prof. Harchol-Balter"),
    ],
    ("CMU", "16-720"): [
        ("recommended textbook", "Computer Vision Algorithms and Applications", "Richard Szeliski",
         "Richard Szeliski, Computer Vision Algorithms and Applications, Springer, ISBN 978-1-84882-934-3",
         "recommended, not required", "Texts recommended but not required: Title: \"Computer Vision Algorithms and Applications\" Author: Richard Szeliski"),
        ("recommended textbook", "Computer Vision: A Modern Approach", "David Forsyth and Jean Ponce",
         "David Forsyth and Jean Ponce, Computer Vision: A Modern Approach, Prentice Hall, ISBN 0-13-085198-1",
         "recommended, not required", "Title: \"Computer Vision: A Modern Approach\" Authors: David Forsyth and Jean Ponce"),
    ],
    ("CMU", "16-735"): [
        ("text; format unspecified", "AI and Humanity", None,
         "AI and Humanity (author, edition, and format not specified)",
         "course draws upon this text; role/edition unspecified", "It will draw upon \"AI and Humanity\" as well as numerous other texts"),
        ("book", "Mindless", "Simon Head", "Simon Head, Mindless",
         "included course text", "including Mindless by Simon Head"),
        ("book", "Drone Theory", "Gr and #233;goire Chamayou",
         "Drone Theory by Gr and #233;goire Chamayou (catalog spelling preserved)",
         "included course text", "Drone Theory by Gr and #233;goire Chamayou"),
        ("news articles", None, None, None, "included course texts; article titles not listed", "and news articles"),
    ],
    ("CMU", "33-226"): [
        ("textbook", "The Physics of Energy", None, "The Physics of Energy",
         "course follows the textbook; author/edition not stated",
         "The course will closely follow a widely praised textbook The Physics of Energy"),
    ],
    ("CMU", "54-103"): [
        ("textbook", "Speak with Distinction", "Edith Skinner", "Edith Skinner, Speak with Distinction",
         "course textbook", "as presented by Edith Skinner in her textbook SPEAK WITH DISTINCTION"),
    ],
    ("CMU", "79-248"): [
        ("primary source", "The Constitution of the United States", None, "U.S. Constitution",
         "required reading", "Readings will include the U.S. Constitution"),
        ("primary source collection", "The Federalist Papers", None, "Selections from The Federalist Papers",
         "required reading", "selections from The Federalist Papers"),
        ("book", "Lincoln's Constitution", "Daniel Farber", "Daniel Farber, Lincoln's Constitution",
         "short book in assigned readings", "short books including Daniel Farber's book Lincoln's Constitution"),
        ("book", "The Law of Presidential Impeachment", "Michael Gerhardt",
         "Michael Gerhardt, The Law of Presidential Impeachment", "short book in assigned readings",
         "Michael Gerhardt's book The Law of Presidential Impeachment"),
    ],
    ("CMU", "82-237"): [
        ("novel", "Strange Tales from a Chinese Studio", None, "Strange Tales from a Chinese Studio",
         "close reading and analysis",
         "Through reading and analysis of the 17th-century literary masterpiece, Strange Tales from a Chinese Studio"),
    ],
    ("CMU", "82-439"): [
        ("video game", "Black Myth: Wukong", None, "Black Myth: Wukong",
         "course material analyzed alongside the novel",
         "This course explores Chinese culture, literature, and language through both the video game \"Black Myth: Wukong\" and the novel \"Journey to the West.\""),
        ("novel", "Journey to the West", None, "Journey to the West",
         "close reading of key selections", "a close reading of the novel \"Journey to the West\" as a cornerstone of Chinese literature"),
    ],
}

NO_REQUIRED_TEXTBOOK = {("MIT", "15.087"): "No required textbook."}

GENERIC_CUES = [
    ("reading materials", re.compile(r"\breading materials include\b", re.I),
     "Catalog description identifies reading materials but does not give a complete item list."),
    ("textbook chapters", re.compile(r"\btextbook chapters?\b", re.I),
     "Catalog description identifies textbook chapters but does not name the book."),
    ("textbook or workbook", re.compile(r"\b(?:textbooks?|workbooks?)\b", re.I),
     "Catalog description identifies textbook/workbook material but does not name the source."),
    ("required/assigned books", re.compile(r"\b(?:required|assigned) readings?\b[^.;]{0,150}\bbooks?\b|\bshort books\b", re.I),
     "Catalog description identifies books as readings but does not give all titles."),
    ("research papers", re.compile(r"\b(?:read|reading|readings|discuss|present|review)[^.;]{0,100}\b(?:research )?papers?\b|\bpaper-based course\b", re.I),
     "Catalog description identifies research papers as reading/discussion material; individual titles are not stated."),
    ("course readings", re.compile(r"\b(?:course |weekly |supplemental |selected |assigned |foundational )?readings?\b", re.I),
     "Catalog description identifies course readings but does not give a complete source list."),
    ("case studies", re.compile(r"\bcase studies\b|\bcase discussion\b|\bcases and readings\b", re.I),
     "Catalog description identifies cases as instructional material; individual case titles are not listed."),
    ("articles", re.compile(r"\b(?:journal |research |assigned |required )?articles\b", re.I),
     "Catalog description identifies articles as course material; individual titles are not listed."),
    ("films or videos", re.compile(r"\b(?:films?|videos?)\b", re.I),
     "Catalog description identifies film/video material; individual titles are not listed."),
    ("standards", re.compile(r"\bstandards\b", re.I),
     "Catalog description identifies standards as a resource; exact standard titles are not listed."),
]


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def resource_key(title: str | None, citation: str | None, resource_type: str, course_key: str) -> str:
    if title:
        basis = "\0".join((clean_text(title).casefold(), clean_text(citation or "").casefold()))
    else:
        basis = "\0".join((course_key, resource_type.casefold(), clean_text(citation or "")))
    return hashlib.sha256(basis.encode()).hexdigest()[:20]


def excerpt_for(text: str, start: int, end: int, limit: int = 260) -> str:
    lefts = [text.rfind(mark, 0, start) for mark in (". ", "; ", "? ", "! ")]
    left_pos = max(lefts)
    left = left_pos + 2 if left_pos >= 0 else max(0, start - 60)
    rights = [pos for mark in (". ", "; ", "? ", "! ") if (pos := text.find(mark, end)) >= 0]
    right = min(rights) if rights else min(len(text), end + 180)
    sentence = clean_text(text[left:right])
    return sentence if len(sentence) <= limit else sentence[:limit].rsplit(" ", 1)[0] + "…"


def urls_in_description(text: str) -> list[str]:
    urls = []
    for value in URL_RE.findall(text):
        url = value.rstrip(".,;:!?")
        if url and url not in urls:
            urls.append(url)
    return urls


def named_materials(course: dict[str, Any], institution_key: str) -> list[dict[str, Any]]:
    output = []
    description = course.get("description", "")
    for kind, title, author, citation, role, evidence in NAMED.get((institution_key, course["code"]), []):
        if evidence.casefold() not in description.casefold():
            decoded = evidence.replace("Gr and #233;goire", "Grégoire")
            if decoded.casefold() not in description.casefold():
                raise ValueError(f"Named-source evidence not found for {institution_key} {course['code']}: {evidence}")
        output.append({
            "material_identity_key": resource_key(title, citation, kind, course["course_key"]),
            "resource_type": kind, "exact_source_title": title, "author_or_editor": author,
            "citation": citation, "assignment_role": role, "assigned_or_suggested": role,
            "recurrence_eligible": not role.casefold().startswith("previous-term example"),
            "source_url": course["source_url"], "evidence_excerpt": evidence,
            "evidence_location": f"Official catalog course description for {course['code']} {course['title']}",
        })
    return output


def generic_materials(course: dict[str, Any], named: list[dict[str, Any]]) -> list[dict[str, Any]]:
    text = clean_text(course.get("description", ""))
    output = []
    named_types = {item["resource_type"] for item in named}
    has_named_book = any(item["resource_type"] in {"book", "textbook", "recommended textbook", "workbook"}
                         for item in named)
    for kind, pattern, wording in GENERIC_CUES:
        match = pattern.search(text)
        if not match:
            continue
        if kind == "course readings" and any(t in named_types for t in {"reading materials", "textbook chapters", "textbook or workbook", "research papers"}):
            continue
        if kind in {"textbook chapters", "textbook or workbook", "required/assigned books"} and has_named_book:
            continue
        if kind == "course readings" and not re.search(
                r"(?i)\b(readings? (?:include|consist|will|are)|required readings?|assigned readings?|readings? and (?:discussion|lectures?)|reading and discussion|read and discuss|students? (?:will|must|are required to) read)\b",
                text):
            continue
        if kind == "case studies" and not re.search(
                r"(?i)\b(case studies? (?:are|is|include|illustrate|cover|involve)|through (?:the use of )?case studies|case-study approach|case discussion|cases and readings|case studies? (?:of|on|from))\b",
                text):
            continue
        if kind == "articles" and not re.search(
                r"(?i)\b(readings? include|read articles|articles? (?:are|will be|as readings)|journal articles|articles? and (?:books|papers))\b",
                text):
            continue
        if kind == "films or videos" and not re.search(
                r"(?i)\b(materials studied include|course materials include|read and view|readings? (?:include|and) (?:films?|videos?)|films? and (?:books|readings?|articles?))\b",
                text):
            continue
        if kind == "standards" and not re.search(
                r"(?i)\b(readings? based on|standards (?:are|will be) (?:read|used|covered)|read .*standards)\b",
                text):
            continue
        excerpt = excerpt_for(text, match.start(), match.end())
        output.append({
            "material_identity_key": resource_key(None, excerpt, kind, course["course_key"]),
            "resource_type": kind, "exact_source_title": None, "author_or_editor": None,
            "citation": None, "assignment_role": "not stated at item level",
            "assigned_or_suggested": wording, "source_url": course["source_url"],
            "recurrence_eligible": False,
            "evidence_excerpt": excerpt,
            "evidence_location": f"Official catalog course description for {course['code']} {course['title']}",
        })
    return output


def screen_course(course: dict[str, Any], institution_key: str, checked_on: str) -> dict[str, Any]:
    institution = ("Massachusetts Institute of Technology" if institution_key == "MIT"
                   else "Carnegie Mellon University")
    named = named_materials(course, institution_key)
    materials = named + generic_materials(course, named)
    sites = urls_in_description(course.get("description", ""))
    site_status = "not-researched"
    site_note = "Any course-site URL printed in the catalog description was not systematically audited for syllabi or reading lists."
    if institution_key == "CMU" and course["code"] == "10-703" and sites:
        site_status = "source-access-limited"
        site_note = "The catalog-linked course site was checked on 2026-09-27 and returned HTTP 404. The catalog description still says an official textbook covers about one quarter of course material and the rest uses recent papers."
    status = "found" if named else "searched-no-book-evidence"
    if institution_key == "CMU" and course["code"] == "10-703":
        status = "source-access-limited"
    no_book = NO_REQUIRED_TEXTBOOK.get((institution_key, course["code"]))
    statements = ([{"statement_type": "no_required_textbook", "statement": no_book,
                    "evidence_excerpt": no_book, "source_url": course["source_url"]}] if no_book else [])
    gaps = ["Catalog-description screening is not a complete syllabus or bibliography.",
            "Course websites, syllabi, LMS materials, instructor pages, and current class sections were not systematically searched."]
    if site_status == "source-access-limited":
        gaps.append("The catalog-linked course site was inaccessible (HTTP 404).")
    return {
        "course_key": course["course_key"], "course_record_id": course["course_record_id"],
        "university": institution, "course_code": course["code"], "course_title": course["title"],
        "catalog_department": course.get("catalog_department", ""),
        "catalog_year": course.get("catalog_year", "2026-27"),
        "catalog_description_source_url": course["source_url"],
        "status": status, "status_scope": "official_catalog_course_description_only",
        "catalog_description_checked_on": checked_on, "catalog_statements": statements,
        "materials": materials, "linked_course_site_urls": sites,
        "course_specific_material_search_status": site_status,
        "course_specific_material_search_note": site_note,
        "syllabus_search_status": "not-researched", "gaps": gaps,
    }


def load_catalog(path: Path, institution_key: str) -> dict[str, Any]:
    with lzma.open(path, "rt", encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data.get("courses"), list):
        raise ValueError(f"Catalog lacks a courses array: {path}")
    expected = ("Massachusetts Institute of Technology" if institution_key == "MIT"
                else "Carnegie Mellon University")
    if data.get("institution") not in (None, expected):
        raise ValueError(f"Expected {expected}; got {data.get('institution')}")
    return data


def build_ledger(catalogs: dict[str, dict[str, Any]], checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    rows = []
    source_counts = {}
    linked_site_rows = 0
    linked_sites: set[str] = set()
    for institution_key in ("MIT", "CMU"):
        courses = catalogs[institution_key]["courses"]
        source_counts[institution_key] = len(courses)
        for course in courses:
            row = screen_course(course, institution_key, checked_on)
            rows.append(row)
            if row["linked_course_site_urls"]:
                linked_site_rows += 1
                linked_sites.update(row["linked_course_site_urls"])
    rows.sort(key=lambda row: row["course_key"])
    keys = [row["course_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate course_key across MIT/CMU ledger")
    status_counts = dict(sorted(Counter(row["status"] for row in rows).items()))
    items = [item for row in rows for item in row["materials"]]
    named = [item for item in items if item["exact_source_title"]]
    payload = {"institutions": ["Massachusetts Institute of Technology", "Carnegie Mellon University"],
               "courses": rows}
    manifest = {
        "catalog_year": "2026-27", "checked_on": checked_on,
        "institution_course_counts": source_counts, "total_course_keys": len(rows),
        "unique_course_keys": len(set(keys)), "status_counts": status_counts,
        "courses_with_catalog_resource_evidence": sum(bool(row["materials"]) for row in rows),
        "resource_records": len(items), "named_material_records": len(named),
        "recurrence_eligible_named_material_records": sum(
            bool(item["exact_source_title"] and item.get("recurrence_eligible")) for item in items),
        "unique_named_material_identity_keys": len({item["material_identity_key"] for item in named}),
        "catalog_descriptions_with_course_site_urls": linked_site_rows,
        "unique_linked_course_site_urls": len(linked_sites),
        "course_site_followup_status_counts": dict(sorted(Counter(row["course_specific_material_search_status"] for row in rows).items())),
        "syllabus_search_rows": len(rows), "syllabi_systematically_searched": 0,
        "catalog_material_check_scope": "Official MIT Bulletin and CMU undergraduate catalog descriptions only. Named sources have explicit title/citation evidence; generic material types retain short excerpts without invented titles.",
        "gap_note": "searched-no-book-evidence means no named book citation was found in the checked catalog description. Course-specific syllabi, instructor sites, LMS content, and current class sections were not systematically searched.",
        "no_books_downloaded": True, "restricted_feeds_used": False,
    }
    return payload, manifest


def validate_ledger(payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    rows = payload.get("courses")
    if not isinstance(rows, list):
        raise ValueError("Ledger courses must be a list")
    keys = [row.get("course_key") for row in rows]
    if not all(keys) or len(keys) != len(set(keys)):
        raise ValueError("Every ledger row must have a unique course_key")
    allowed = {"found", "searched-no-public-material", "searched-no-book-evidence",
               "source-access-limited", "ambiguous", "not-researched"}
    for row in rows:
        if row.get("status") not in allowed:
            raise ValueError(f"Invalid status in {row.get('course_key')}: {row.get('status')}")
        for item in row.get("materials", []):
            if not all(item.get(key) for key in ("source_url", "evidence_excerpt", "evidence_location")):
                raise ValueError(f"Material evidence incomplete for {row['course_key']}")
            if item.get("exact_source_title") and not item.get("citation"):
                raise ValueError(f"Named source lacks citation for {row['course_key']}")
            if "recurrence_eligible" not in item:
                raise ValueError(f"Material recurrence eligibility missing for {row['course_key']}")
    if len(rows) != manifest.get("total_course_keys"):
        raise ValueError("Manifest course count does not match the ledger")


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    compressed = lzma.compress((json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), preset=6)
    entry = {"file": "mit-cmu-materials.json.xz", "records": len(payload["courses"]),
             "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved MIT/CMU materials status for {len(payload['courses'])} course keys to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mit", type=Path, default=MIT_FILE)
    parser.add_argument("--cmu", type=Path, default=CMU_FILE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    try:
        catalogs = {"MIT": load_catalog(args.mit, "MIT"), "CMU": load_catalog(args.cmu, "CMU")}
        payload, manifest = build_ledger(catalogs)
        validate_ledger(payload, manifest)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
