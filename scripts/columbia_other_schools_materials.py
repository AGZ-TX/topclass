#!/usr/bin/env python3
"""Offline screen of saved Columbia non-Engineering catalog text for material evidence."""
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
CATALOG_DIR = ROOT / "data/expansion/columbia-other-schools-catalog-2026-27"
CATALOG_FILE = CATALOG_DIR / "columbia-other-schools.json.xz"
OUT = ROOT / "data/expansion/columbia-other-schools-materials-2026-27"
URL_RE = re.compile(r"""https?://[^\s<>()\]\["']+""", re.I)
QUOTED_RE = re.compile(r'["“](.{2,120}?)[”"]|[‘\u2018](.{2,120}?)[’\u2019]')
EDITION_RE = re.compile(r"(?i)\b((?:\d{1,2}(?:st|nd|rd|th)|first|second|third)\s+(?:edition|ed\.?))\b")
ISBN_RE = re.compile(r"(?i)\bISBN(?:-10|-13)?\s*[: ]\s*([0-9X-]{10,17})")
NON_RESOURCE_TITLES = {"three crowns", "great books"}

TEXTBOOK_PATTERNS = [
    re.compile(r"(?i)\btextbook\s*:\s*(?P<citation>[^.;\n]+)"),
    re.compile(r"(?i)\btextbook\s+[\"“](?P<title>[^\"”]{2,120})[\"”]"),
    re.compile(r"(?i)\btextbook,\s*(?P<citation>[^.;\n]+?)(?=\s+prior to|\s+published|\.|$)"),
    re.compile(r"(?i)\busing the textbook\s+(?P<citation>[^.;\n]+)"),
    re.compile(r"(?i)\bbasis for the course is a new,?\s*(?:freely available\s*)?textbook,\s*(?P<citation>[^.;\n]+)"),
    re.compile(r"(?i)\bchapters? of\s+(?P<title>[A-Z][^()\n]{2,120})\s*\(the textbook for"),
]
READING_CUE_RE = re.compile(
    r"(?i)\b(?:readings?\s+(?:are|will|include|will include|drawn|selected)|"
    r"primary readings?\s+(?:include|are)|we will read|students will read|"
    r"read and discuss|close reading of|reading and analysis of|"
    r"will watch|course materials? include|textbook)\b"
)
GENERIC_CUES = [
    ("assigned/required material statement", re.compile(
        r"(?i)\b(?:required|assigned|recommended|optional)\s+(?:readings?|texts?|books?|textbooks?|materials?)\b")),
    ("course reading statement", re.compile(
        r"(?i)\b(?:readings?\s+(?:include|includes|are drawn from|will be drawn from|will include|consist of|are selected|are assigned|are required)|"
        r"course readings?|reading list|reading and discussion)\b")),
    ("course reading statement", re.compile(
        r"(?i)\b(?:we|students|you)\s+(?:will\s+)?read\s+(?:the|a|an|selected|classic|primary|secondary|ethnographic|literary|historical|critical|texts?|books?|works?|articles?|papers?|novels?|poems?|films?|stories?)\b")),
    ("textbook/course text statement", re.compile(r"(?i)\btextbooks?\b")),
    ("course material statement", re.compile(
        r"(?i)\bcourse materials?\s+(?:include|are|consist|will|drawn)\b|\blearning materials?\s+(?:include|are|consist)\b")),
    ("course media statement", re.compile(
        r"(?i)\b(?:will watch|will view|watch(?:ing)? (?:a|the|films?|videos?)|"
        r"films? (?:include|will be|are assigned|are shown)|videos? (?:include|will be|are assigned))\b")),
    ("research literature statement", re.compile(
        r"(?i)\b(?:research papers? will be covered|primary research papers? will be discussed|"
        r"read articles?|journal articles|papers? (?:are|will be) assigned)\b")),
    ("case-study material statement", re.compile(
        r"(?i)\b(?:case studies? (?:include|will be used|are used|will examine)|through case studies|case-study materials?)\b")),
    ("course textbook policy statement", re.compile(r"(?i)\bno (?:required )?textbooks?\b")),
]
URL_MATERIAL_CONTEXT = re.compile(
    r"(?i)\b(?:course website|website for|syllabus|course materials?|reading materials?|course readings?|textbook|reading list|resources? for this course)\b")
NON_MATERIAL_URL_CONTEXT = re.compile(
    r"(?i)\b(?:registration|add/drop|permission to register|course description|department website|wait ?list|program requirements|course schedule)\b")


def clean(value: Any) -> str:
    return " ".join(str(value or "").replace("\xa0", " ").replace("\u200b", "").split())


def normalize_title(value: str) -> str:
    return clean(value).strip(" \t\r\n.,;:!?\"“”‘’()[]")


def is_title_like(value: str) -> bool:
    tokens = re.findall(r"[A-Za-zÀ-ž0-9]+(?:['’][A-Za-z]+)?", value)
    stop = {"the", "a", "an", "and", "of", "in", "to", "for", "with", "on", "as", "by",
            "from", "at", "or", "but", "is", "are", "was", "were", "de", "la", "le",
            "du", "del", "el", "der", "die", "das", "von", "im", "und"}
    content = [token for token in tokens if token.casefold() not in stop]
    if len(content) >= 2:
        return sum(token[0].isupper() for token in content) >= max(2, int(len(content) * 0.7))
    return len(content) == 1 and content[0][0].isupper() and len(content[0]) > 3


def excerpt(text: str, start: int, end: int, radius: int = 180) -> str:
    return clean(text[max(0, start - radius):min(len(text), end + radius)])[:480]


def sentence_prefix(text: str, position: int) -> str:
    boundaries = [text.rfind(mark, 0, position) for mark in ".;!?\n"]
    return text[max(boundaries) + 1:position]


def citation_parts(value: str) -> tuple[str, str]:
    citation = normalize_title(value)
    match = re.match(r"(?P<title>.+?)\s*,?\s+by\s+(?P<author>.+)$", citation, re.I)
    return ((normalize_title(match.group("title")), normalize_title(match.group("author")))
            if match else (citation, ""))


def identity_key(title: str, author: str = "", edition: str = "") -> str:
    basis = "\0".join((normalize_title(title).casefold(), clean(author).casefold(), clean(edition).casefold()))
    return hashlib.sha256(basis.encode()).hexdigest()[:20]


def extract_named_resources(description: str, course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = str(description or "")
    location = f"Official 2026-27 Columbia Bulletin course description: {course['course_code']} {course['course_title']}"
    candidates: list[dict[str, Any]] = []

    def add(title: str, author: str, start: int, end: int, method: str, kind: str = "") -> None:
        title = normalize_title(title)
        author = clean(author)
        if not title or not is_title_like(title):
            return
        context = excerpt(text, start, end)
        isbn_match = ISBN_RE.search(context)
        edition_match = EDITION_RE.search(context)
        isbn = isbn_match.group(1) if isbn_match else None
        edition = edition_match.group(1) if edition_match else None
        role = ("Textbook explicitly identified in the course description; required status only as stated in the excerpt."
                if kind == "textbook" else
                "Named in the course description as a reading/work; current syllabus and assignment details not checked.")
        source_url = course.get("source_url", "")
        candidates.append({
            "material_identity_key": identity_key(title, author, edition or ""),
            "resource_type": kind or "named course reading or work",
            "exact_source_title": title,
            "author_or_editor": author or None,
            "citation": f"{title} — {author}" if author else title,
            "edition": edition,
            "isbn": isbn,
            "identity_basis": "normalized exact title, author, and edition candidate; bibliographic identity not externally verified",
            "bibliographic_identity_confirmed": False,
            "assignment_role": role,
            "assigned_or_suggested": role,
            "source_title": "Columbia 2026-27 Bulletin course description",
            "source_url": source_url,
            "source_urls": list(course.get("source_urls", [source_url])),
            "evidence_excerpt": context,
            "evidence_location": location,
            "evidence_scope": "Saved catalog text only; current class syllabus was not checked.",
            "extraction_method": method,
            "recurrence_eligible": True,
            "checked_on": checked_on,
        })

    for pattern in TEXTBOOK_PATTERNS:
        for match in pattern.finditer(text):
            citation = clean(match.groupdict().get("citation") or match.groupdict().get("title") or "").strip(" \t\r\n.,;:")
            title, author = citation_parts(citation)
            if is_title_like(title):
                add(title, author, match.start(), match.end(), "explicit textbook wording", "textbook")

    quoted_prefix = re.compile(
        r"(?i)\b(?:readings?\s+(?:are|will|include|will include|drawn|selected)|we will read|"
        r"students will read|read and discuss|close reading of|reading and analysis of|"
        r"textbook|the novel|the poem|the play|the film|named works? include|"
        r"works? (?:include|such as)|texts? (?:include|such as))\b")
    for match in QUOTED_RE.finditer(text):
        title = normalize_title(next((value for value in match.groups() if value is not None), ""))
        prefix = sentence_prefix(text, match.start())
        if title.casefold() in {"three crowns", "great books"} or not is_title_like(title):
            continue
        if quoted_prefix.search(prefix):
            add(title, "", match.start(), match.end(), "quoted title in explicit course-reading context")

    # Pull author-possessive titles only when they occur inside explicit reading
    # lists. The next comma/semicolon/period ends each citation candidate.
    author_pattern = re.compile(
        r"(?P<author>[A-Z][A-Za-zÀ-ž.&'’\-]+(?:\s+[A-Z][A-Za-zÀ-ž.&'’\-]+){0,3})[’']s\s+")
    author_matches = list(author_pattern.finditer(text))
    for index, match in enumerate(author_matches):
        if not READING_CUE_RE.search(sentence_prefix(text, match.start())):
            continue
        author = normalize_title(match.group("author"))
        if (author.casefold() in {"winter", "summer", "spring", "fall"} or
                author.casefold() in {"the winter", "the summer", "the spring", "the fall"}):
            continue
        recent = text[max(0, match.start() - 120):match.start()]
        textbook_index = recent.casefold().rfind("textbook")
        if textbook_index >= 0 and not re.search(r"[.;]", recent[textbook_index:]):
            continue
        author_prefix = text[max(0, match.start() - 70):match.start()]
        coauthor = re.search(
            r"\b([A-Z][A-Za-zÀ-ž.&'’\-]+(?:\s+[A-Z][A-Za-zÀ-ž.&'’\-]+){1,2})\s+and\s+$",
            author_prefix)
        if coauthor:
            author = coauthor.group(1) + " and " + author
        tail = text[match.end():match.end() + 180]
        positions = [position for position in (tail.find(","), tail.find(";"), tail.find(".")) if position >= 0]
        punctuation_end = min(positions) if positions else len(tail)
        next_author = next((candidate for candidate in author_matches[index + 1:]
                            if candidate.start() < match.end() + len(tail)), None)
        if next_author:
            next_offset = next_author.start() - match.end()
            # Use the conjunction only when the next author occurs in the same
            # citation clause. A later author after a comma belongs to the next
            # item in the list, not to the current title.
            if next_offset < punctuation_end:
                positions.append(next_offset)
                conjunctions = [m.start() for m in re.finditer(r"\s+and\s+", tail[:next_offset], re.I)]
                if conjunctions:
                    positions.append(conjunctions[0])
        end = min(positions) if positions else len(tail)
        title = normalize_title(tail[:end].strip(" \t\r\n,;:.\"“”‘’"))
        if is_title_like(title):
            conjunction_parts = re.split(r"\s+and\s+", title, maxsplit=1, flags=re.I)
            left_tokens = [token for token in re.findall(r"[A-Za-zÀ-ž0-9]+", conjunction_parts[0])
                           if token.casefold() not in {"the", "a", "an", "of", "in", "on"}]
            right_tokens = ([token for token in re.findall(r"[A-Za-zÀ-ž0-9]+", conjunction_parts[1])
                             if token.casefold() not in {"the", "a", "an", "of", "in", "on"}]
                            if len(conjunction_parts) > 1 else [])
            if (len(conjunction_parts) == 2 and len(left_tokens) == 1 and len(right_tokens) >= 3
                    and not re.match(r"(?i)^(?:the|a|an)\b", title)):
                for part in conjunction_parts:
                    add(part, author, match.start(), match.end() + end,
                        "author-and-title in explicit course-reading context")
                continue
            add(title, author, match.start(), match.end() + end,
                "author-and-title in explicit course-reading context",
                kind="")

    # A small, direct pattern for the stated reading sequence in AHUM UN1399.
    if re.search(r"(?i)\bwe will read books, plays, stories, and poems\b", text):
        for match in re.finditer(r"(?i)\bfrom\s+(?:the\s+)?([A-Z][^,.;\n]{2,70}?)\s+to\b", text):
            title = normalize_title(match.group(1))
            if is_title_like(title):
                add(title, "", match.start(1), match.end(1), "named primary text in explicit reading sequence", "primary text")
        for match in re.finditer(r"(?i)\bto\s+(?:the\s+)?([A-Z][A-Za-zÀ-ž]+(?:\s+[A-Z][A-Za-zÀ-ž]+){1,5})", text):
            title = normalize_title(match.group(1))
            if title.casefold() in {"the bhagavad gita", "bhagavad gita"}:
                add(title, "", match.start(1), match.end(1), "named primary text in explicit reading sequence", "primary text")

    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in candidates:
        key = (normalize_title(item["exact_source_title"]).casefold(),
               clean(item.get("edition")).casefold(),
               clean(item.get("author_or_editor")).casefold())
        fallback_key = (key[0], key[1], "")
        existing_key = key if key in unique else fallback_key if fallback_key in unique else None
        if existing_key is None and key[2] == "":
            existing_key = next((candidate_key for candidate_key in unique
                                 if candidate_key[0] == key[0] and candidate_key[1] == key[1]), None)
        if existing_key is not None:
            key = existing_key
        old = unique.get(key)
        if old is None:
            item["supporting_evidence"] = [{
                "source_url": item["source_url"],
                "evidence_location": item["evidence_location"],
                "evidence_excerpt": item["evidence_excerpt"],
                "extraction_method": item["extraction_method"],
            }]
            unique[key] = item
        else:
            if not old.get("author_or_editor") and item.get("author_or_editor"):
                old["author_or_editor"] = item["author_or_editor"]
                old["citation"] = item["citation"]
                old["material_identity_key"] = identity_key(
                    old["exact_source_title"], old["author_or_editor"], old.get("edition", ""))
            old["source_urls"] = sorted(set(old.get("source_urls", []) + item.get("source_urls", [])))
            old["supporting_evidence"].append({
                "source_url": item["source_url"],
                "evidence_location": item["evidence_location"],
                "evidence_excerpt": item["evidence_excerpt"],
                "extraction_method": item["extraction_method"],
            })
            if item["resource_type"] == "textbook":
                old.update({key: item[key] for key in ("resource_type", "assignment_role",
                                                        "assigned_or_suggested", "extraction_method")})
    return [unique[key] for key in sorted(unique)]


def extract_generic_statements(description: str, course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = str(description or "")
    statements: dict[tuple[str, str], dict[str, Any]] = {}
    for statement_type, pattern in GENERIC_CUES:
        for match in pattern.finditer(text):
            text_excerpt = excerpt(text, match.start(), match.end(), 150)
            key = (statement_type, text_excerpt.casefold())
            if key not in statements:
                source_url = course.get("source_url", "")
                statements[key] = {
                    "material_identity_key": hashlib.sha256(
                        (course["course_key"] + "\0" + statement_type + "\0" + text_excerpt).encode()
                    ).hexdigest()[:20],
                    "statement_type": statement_type,
                    "resource_type": statement_type,
                    "exact_source_title": None,
                    "citation": None,
                    "assignment_role": "Course-description material statement; no specific source identified by this statement.",
                    "assigned_or_suggested": text_excerpt,
                    "source_title": "Columbia 2026-27 Bulletin course description",
                    "source_url": source_url,
                    "source_urls": list(course.get("source_urls", [source_url])),
                    "evidence_excerpt": text_excerpt,
                    "evidence_location": f"Official 2026-27 Columbia Bulletin course description: {course['course_code']} {course['course_title']}",
                    "evidence_scope": "Generic catalog statement only; current syllabus or assigned material was not checked.",
                    "recurrence_eligible": False,
                    "checked_on": checked_on,
                }
    return [statements[key] for key in sorted(statements)]


def extract_course_urls(description: str, course: dict[str, Any], checked_on: str) -> list[dict[str, Any]]:
    text = str(description or "")
    items = []
    seen = set()
    for match in URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:)")
        if url in seen:
            continue
        seen.add(url)
        context = excerpt(text, match.start(), match.end(), 150)
        if NON_MATERIAL_URL_CONTEXT.search(context) or not URL_MATERIAL_CONTEXT.search(context):
            continue
        if re.search(r"(?i)\bregistration adjustment form\b|\bwait ?list\b", context):
            continue
        kind = "course syllabus URL" if re.search(r"(?i)syllabus|\.pdf(?:$|[?#])", context + " " + url) else "course website URL"
        source_url = course.get("source_url", "")
        items.append({
            "material_identity_key": hashlib.sha256(("url:" + url.casefold()).encode()).hexdigest()[:20],
            "resource_type": kind,
            "exact_source_title": url,
            "citation": url,
            "assignment_role": "URL listed in course description; target contents were not opened in this materials scan.",
            "assigned_or_suggested": context,
            "source_title": "Columbia 2026-27 Bulletin course description",
            "source_url": source_url,
            "source_urls": list(course.get("source_urls", [source_url])),
            "material_url": url,
            "evidence_excerpt": context,
            "evidence_location": f"Official 2026-27 Columbia Bulletin course description: {course['course_code']} {course['course_title']}",
            "evidence_scope": "The catalog description links to this course site/syllabus; linked content was not opened.",
            "recurrence_eligible": False,
            "material_url_followup_status": "not-researched; no new network requests in the materials pass",
            "checked_on": checked_on,
        })
    return items


def gsapp_syllabus_urls(course: dict[str, Any], offerings: list[dict[str, Any]],
                        checked_on: str) -> list[dict[str, Any]]:
    items = []
    seen = set()
    for offering in offerings:
        if offering.get("course_key") != course["course_key"] or not offering.get("syllabus_link"):
            continue
        url = offering["syllabus_link"]
        if url in seen:
            continue
        seen.add(url)
        excerpt_text = (f"Fall 2026 GSAPP listing for {course['course_code']} {course['course_title']} "
                        f"includes a syllabus link; the linked contents were not opened.")
        items.append({
            "material_identity_key": hashlib.sha256(("url:" + url.casefold()).encode()).hexdigest()[:20],
            "resource_type": "course syllabus URL",
            "exact_source_title": url,
            "citation": url,
            "assignment_role": "Syllabus URL displayed in the public Fall 2026 GSAPP course listing; contents not checked.",
            "assigned_or_suggested": "Syllabus link shown; course materials and assignment details were not opened.",
            "source_title": "GSAPP Fall 2026 public course-section list",
            "source_url": offering.get("source_url", ""),
            "source_urls": [offering.get("source_url", "")],
            "material_url": url,
            "evidence_excerpt": excerpt_text,
            "evidence_location": f"GSAPP Fall 2026 course listing: {course['course_code']} {course['course_title']}",
            "evidence_scope": "A syllabus link is listed, but no syllabus content was retrieved.",
            "recurrence_eligible": False,
            "material_url_followup_status": "not-researched; no new web requests in the materials pass",
            "checked_on": checked_on,
        })
    return items


def screen_course(course: dict[str, Any], checked_on: str,
                  term_offerings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    description = str(course.get("description") or "")
    source_urls = sorted(set(course.get("source_urls", []) or [course.get("source_url", "")]))
    source_url = course.get("source_url") or (source_urls[0] if source_urls else "")
    named = extract_named_resources(description, course, checked_on) if description else []
    statements = extract_generic_statements(description, course, checked_on) if description else []
    course_urls = extract_course_urls(description, course, checked_on) if description else []
    gsapp_urls = gsapp_syllabus_urls(course, term_offerings or [], checked_on)
    materials = named + course_urls + gsapp_urls

    if description and (named or statements or course_urls):
        status = "found"
        status_evidence = "The saved catalog description contains a named resource, generic material statement, or explicit course-resource URL."
    elif description:
        status = "searched-no-book-evidence"
        status_evidence = "The saved course description was scanned and no named book or direct material cue was found; this is not evidence that no materials exist."
    else:
        status = "not-researched"
        status_evidence = "No course-description text was supplied by this source; no materials were inferred from the course title."

    gaps = [
        "Only saved course-description text was screened; current syllabi, LMS pages, bookstore lists, and instructor reading lists were not systematically searched.",
        "Course materials are not proven absent by a missing citation in this catalog description.",
    ]
    if not description and course.get("school_scope", "").startswith("Graduate School of Architecture"):
        gaps.append("GSAPP source is a Fall 2026 section list with no course-description text supplied; displayed syllabus URLs were recorded but not opened.")
    elif not description:
        gaps.append("No course-description text was present in the saved course record; books and readings remain not researched.")
    if any(item.get("resource_type") == "course syllabus URL" for item in materials):
        gaps.append("A course syllabus URL is listed, but its contents were not opened in this offline materials pass.")

    return {
        "course_key": course["course_key"],
        "course_record_id": course.get("course_record_id", ""),
        "university": course.get("university", "Columbia University"),
        "school_scope": course.get("school_scope", ""),
        "course_code": course["course_code"],
        "course_title": course["course_title"],
        "catalog_year": course.get("catalog_year", "2026-27"),
        "catalog_department": course.get("catalog_department", ""),
        "status": status,
        "status_scope": "Saved official catalog text only; no new web requests were made.",
        "status_evidence": status_evidence,
        "catalog_description_material_check_status": "checked" if description else "not-researched",
        "catalog_description_source_url": source_url,
        "sources_checked": source_urls,
        "materials": materials,
        "catalog_material_mentions_without_citation": statements,
        "course_specific_material_search_status": "not-researched",
        "course_specific_material_search_note": "Course-specific syllabi, course sites, and textbook lists were not opened in this materials pass.",
        "syllabus_search_status": "not-researched",
        "term_offerings": course.get("term_offerings", []),
        "term_offering_description_scope": course.get("description_status", "annual catalog course description"),
        "gaps": gaps,
        "checked_on": checked_on,
        "knowledge_processed": False,
    }


def build_ledger(catalog_payload: dict[str, Any], checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    source_rows = catalog_payload.get("courses", [])
    source_keys = [row.get("course_key") for row in source_rows]
    if not all(source_keys) or len(source_keys) != len(set(source_keys)):
        raise ValueError("Source catalog course_key values must be unique and non-empty")
    term_offerings = catalog_payload.get("term_offerings", [])
    rows = [screen_course(course, checked_on, term_offerings) for course in source_rows]
    rows.sort(key=lambda row: row["course_key"])
    all_resources = [item for row in rows for item in row["materials"]]
    statuses = Counter(row["status"] for row in rows)
    source_file = ROOT / "data/expansion/columbia-other-schools-catalog-2026-27/columbia-other-schools.json.xz"
    payload = {
        "institution": "Columbia University",
        "catalog_year": "2026-27",
        "catalog_scope": "Offline scan of saved Columbia non-Engineering catalog descriptions and GSAPP term-list rows; no external resources were fetched.",
        "courses": rows,
    }
    manifest = {
        "institution": "Columbia University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "source_catalog_file": "data/expansion/columbia-other-schools-catalog-2026-27/columbia-other-schools.json.xz",
        "source_catalog_sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
        "total_course_keys": len(rows),
        "unique_course_keys": len(set(source_keys)),
        "status_counts": dict(sorted(statuses.items())),
        "courses_with_description_text": sum(bool(row.get("description")) for row in source_rows),
        "courses_without_description_text": sum(not bool(row.get("description")) for row in source_rows),
        "named_material_records": sum(bool(item.get("exact_source_title")) and item.get("recurrence_eligible") for item in all_resources),
        "named_material_records_including_urls": sum(bool(item.get("exact_source_title")) for item in all_resources),
        "unique_recurrence_eligible_material_identity_keys": len({
            item["material_identity_key"] for item in all_resources
            if item.get("recurrence_eligible") and item.get("material_identity_key")}),
        "generic_material_statement_records": sum(
            len(row["catalog_material_mentions_without_citation"]) for row in rows),
        "course_resource_url_records": sum(item.get("resource_type", "").endswith("URL") for item in all_resources),
        "gsapp_title_only_course_rows": sum(row.get("school_scope", "").startswith("Graduate School of Architecture")
                                             for row in source_rows),
        "gsapp_term_offering_rows": len(term_offerings),
        "syllabi_systematically_searched": 0,
        "new_web_requests": 0,
        "books_downloaded": False,
        "material_deduplication_scope": "Named-source keys use exact normalized titles as recurrence candidates; author, edition, and ISBN are preserved only when present in catalog text. Generic statements and URLs are recurrence-ineligible.",
        "catalog_material_check_scope": "Only imported official 2026-27 course-description text was scanned. Catalog descriptions do not establish complete assigned readings or current-section materials.",
        "gap_note": "Syllabi, CourseWorks/LMS pages, linked sites, bookstore lists, and current section materials were not accessed. GSAPP records have no description text; syllabus links remain unopened.",
    }
    return payload, manifest


def validate(payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    rows = payload.get("courses")
    if not isinstance(rows, list):
        raise ValueError("Material ledger courses must be a list")
    keys = [row.get("course_key") for row in rows]
    if not all(keys) or len(keys) != len(set(keys)):
        raise ValueError("Every source course identity must have one unique material row")
    allowed = {"found", "searched-no-public-material", "searched-no-book-evidence",
               "source-access-limited", "ambiguous", "not-researched"}
    for row in rows:
        if row.get("status") not in allowed:
            raise ValueError(f"Invalid materials status for {row['course_key']}: {row.get('status')}")
        for material in row.get("materials", []):
            if not all(material.get(field) for field in ("source_url", "evidence_excerpt", "evidence_location")):
                raise ValueError(f"Material evidence incomplete for {row['course_key']}")
            if material.get("exact_source_title") and not material.get("citation"):
                raise ValueError(f"Named material lacks citation for {row['course_key']}")
        for statement in row.get("catalog_material_mentions_without_citation", []):
            if not statement.get("evidence_excerpt") or statement.get("recurrence_eligible") is not False:
                raise ValueError(f"Generic statement must be evidence-backed and recurrence-ineligible for {row['course_key']}")
    if len(rows) != manifest.get("total_course_keys"):
        raise ValueError("Materials manifest course count does not match")


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    filename = "columbia-other-schools-materials.json.xz"
    entry = {"file": filename, "records": len(payload["courses"]),
             "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
             "collection": "materials"}
    manifest["files"] = [entry]
    (out_dir / filename).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=CATALOG_FILE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        source_compressed = args.source.read_bytes()
        source = json.loads(lzma.decompress(source_compressed))
        source_manifest = json.loads((args.source.parent / "manifest.json").read_text())
        source_entry = next(entry for entry in source_manifest["files"] if entry["file"] == args.source.name)
        if hashlib.sha256(source_compressed).hexdigest() != source_entry.get("compressed_sha256"):
            raise ValueError("Source catalog checksum does not match its manifest")
        payload, manifest = build_ledger(source, args.checked_on)
        validate(payload, manifest)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as error:
        parser.exit(1, f"ERROR: {error}\n")
    print(f"Saved offline Columbia materials evidence for {len(payload['courses'])} course keys to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
