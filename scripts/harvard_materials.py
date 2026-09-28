#!/usr/bin/env python3
"""Scan imported public Harvard course descriptions for cited materials."""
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
INPUT = ROOT / "data" / "expansion" / "harvard-offerings-2026-27" / "harvard.json.xz"
OUTPUT = ROOT / "data" / "expansion" / "harvard-materials-2026-27"
CATALOG_YEAR = "2026-27"
MAX_DESCRIPTION_CHARS = 500

NO_TEXTBOOK_RE = re.compile(
    r"\b(?:no textbook is required|no textbooks? (?:are )?required|no required textbooks?|"
    r"no textbook required|no required books?(?: to purchase)?)\b", re.I,
)
TEXTBOOK_FIELD_RE = re.compile(
    r"\b(?:(required|recommended|suggested)\s+)?textbooks?(?:\(s\))?\s*:", re.I,
)
NUMBERED_ITEM_RE = re.compile(r"\(\d+\)\s*")
READING_STATEMENT_RE = re.compile(
    r"\b(?:assigned|course|shared|weekly|required|selected)?\s*readings?\b"
    r"(?:\s+(?:will|may|are|include|consist|draw|come|be|from|selected|provided))?",
    re.I,
)
READING_LIST_RE = re.compile(
    r"\b(?:readings?|texts?)\s+(?:will\s+)?include(?:\s+but\s+are\s+not\s+limited\s+to)?\s+",
    re.I,
)
ITALIC_TITLE_RE = re.compile(r"<em>([^<>]{2,160})</em>", re.I)
QUOTED_TITLE_RE = re.compile(r"[\"“]([^\"”]{3,160})[\"”]")
AUTHOR_YEAR_TITLE_RE = re.compile(
    r"(?P<author>[A-Z][\w’'.-]+(?:\s+[A-Z][\w’'.-]+){0,3})[’']s\s+"
    r"(?P<title>.+?)\s+\((?P<year>(?:18|19|20)\d{2})\)", re.UNICODE,
)
AUTHOR_QUOTED_TITLE_RE = re.compile(
    r"(?P<author>[A-Z][\w’'.-]+(?:\s+[A-Z][\w’'.-]+){0,3})[’']s\s+"
    r"[\"“](?P<title>[^\"”]{3,160})[\"”]", re.UNICODE,
)
AUTHOR_UNQUOTED_TITLE_RE = re.compile(
    r"(?P<author>[A-Z][\w’'.-]+(?:\s+[A-Z][\w’'.-]+){0,3})[’']s\s+"
    r"(?P<title>[A-Z][A-Za-z0-9’'!?-]*(?:\s+[A-Z][A-Za-z0-9’'!?-]*){0,10})",
    re.UNICODE,
)
AUTHOR_TITLE_PAIR_RE = re.compile(
    r"(?P<author>[A-Z][\w’'.-]+(?:\s+[A-Z][\w’'.-]+){0,3})[’']s\s+"
    r"(?P<title>.+?)(?=\s+and\s+[A-Z][\w’'.-]+[’']s\s+|\s*[,.;!?]*\s*$)",
    re.UNICODE,
)
URL_RE = re.compile(r"https?://[^\s)>,]+", re.I)


def description_is_truncated(text: str) -> bool:
    return text.rstrip().endswith(("…", "...")) or len(text) >= MAX_DESCRIPTION_CHARS


def excerpt_at(text: str, start: int, end: int, *, radius: int = 160) -> tuple[str, str]:
    left = max(0, start - radius)
    right = min(len(text), max(end, start + 1) + radius)
    return text[left:right], f"Public course description characters {left}-{right}"


def normalized_title(value: str) -> str:
    return " ".join(value.strip().strip(" \t\r\n.,;:\"“”()").split())


def extract_materials(course: dict[str, Any], checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract named resources and separate generic catalog statements."""
    text = str(course.get("description") or "")
    materials: list[dict[str, Any]] = []
    statements: list[dict[str, Any]] = []
    seen_materials: set[tuple[str, str]] = set()
    source_url = str(course.get("source_url") or "")

    def add_statement(kind: str, match: re.Match[str], excerpt: str | None = None) -> None:
        start, end = match.span()
        snippet, location = excerpt_at(text, start, end)
        entry = {
            "type": kind,
            "evidence_excerpt": excerpt or snippet,
            "evidence_location": location,
            "source_url": source_url,
            "source_title": f"Harvard {CATALOG_YEAR} public course description",
            "recurrence_eligible": False,
            "checked_on": checked_on,
        }
        signature = (kind, entry["evidence_excerpt"])
        if signature not in {(item["type"], item["evidence_excerpt"]) for item in statements}:
            statements.append(entry)

    def add_material(title: str, material_type: str, wording: str,
                     start: int, end: int, *, author: str = "", suffix: str = "",
                     recurrence_eligible: bool = True) -> None:
        citation = normalized_title(title)
        if not citation or citation.endswith(("…", "...")):
            return
        key = (material_type, citation.casefold())
        if key in seen_materials:
            return
        seen_materials.add(key)
        excerpt, location = excerpt_at(text, start, end)
        identity = hashlib.sha256(
            (course["course_key"] + "\0" + source_url + "\0" + material_type + "\0" + citation + "\0" + suffix).encode()
        ).hexdigest()[:16]
        materials.append({
            "material_id": "HARVARD-MAT-" + identity,
            "type": material_type,
            "resource_title": citation,
            "source_title_or_citation": f"{citation} — {author}" if author else citation,
            "assigned_vs_suggested_wording": wording,
            "source_title": f"Harvard {CATALOG_YEAR} public course description",
            "source_url": source_url,
            "evidence_location": location,
            "evidence_excerpt": excerpt,
            "evidence_scope": "Imported public course-description text only; current-term syllabus and bookstore records were not searched.",
            "recurrence_eligible": recurrence_eligible,
            "checked_on": checked_on,
        })

    # Preserve no-textbook claims separately. They are not resources and do not
    # establish that the course uses no readings or other learning materials.
    for match in NO_TEXTBOOK_RE.finditer(text):
        add_statement("no-textbook statement", match)

    # Required/recommended/suggested textbook fields are the strongest direct
    # catalog evidence. Keep each fully named numbered item separate.
    for field_index, match in enumerate(TEXTBOOK_FIELD_RE.finditer(text)):
        field_scope = match.group(1) or "listed"
        tail = text[match.end():]
        numbered = list(NUMBERED_ITEM_RE.finditer(tail))
        if numbered:
            items = []
            for index, item_match in enumerate(numbered):
                start = item_match.end()
                end = numbered[index + 1].start() if index + 1 < len(numbered) else len(tail)
                items.append((tail[start:end], match.end() + item_match.start(), match.end() + end))
        else:
            items = [(tail, match.end(), len(text))]
        for item_index, (raw_item, start, end) in enumerate(items):
            item = " ".join(raw_item.split()).strip(" \t\r\n.;,")
            if not item:
                continue
            if item.endswith(("…", "...")):
                add_statement("partial textbook-list entry", match, excerpt=text[match.start():min(len(text), end)])
                continue
            # Catalog annotations after the citation are retained only when
            # they look bibliographic; unrelated prerequisite prose is excluded.
            item = re.split(r"\s+(?:Prerequisite:|Note:|Not open to|Jointly offered|Offered jointly)", item, maxsplit=1, flags=re.I)[0]
            wording = {
                "required": "Required textbook, as labeled in the course description.",
                "recommended": "Recommended textbook, as labeled in the course description.",
                "suggested": "Suggested textbook, as labeled in the course description.",
            }.get(field_scope.casefold(), "Listed in the course-description Textbook(s) field; the excerpt does not state whether it is required or suggested.")
            add_material(item, "textbook", wording, start, end,
                         suffix=f"field-{field_index}-item-{item_index}")

    # Titles explicitly listed as readings, rather than author names or broad
    # reading categories. Only high-confidence title lists are expanded.
    for match in READING_LIST_RE.finditer(text):
        tail = text[match.end():]
        if re.match(r"\s*(?:from\s+)?(?:authors?|writers?)\s+(?:like|such as|including|by)\b", tail, re.I):
            continue
        boundary = len(tail)
        for stopper in ("…", "...", ". ", ";", ", edited by", ", together with", ", informed by", ", and a range", ", as well as"):
            position = tail.find(stopper)
            if position >= 0:
                boundary = min(boundary, position)
        candidate_list = tail[:boundary].strip(" \t\r\n.,;:")
        candidate_list = re.sub(r"^(?:selections?\s+from|excerpts?\s+from)\s+", "", candidate_list, flags=re.I)
        candidate_list = re.sub(r"\band\s*$", "", candidate_list, flags=re.I).rstrip(" ,;:")
        if not candidate_list:
            continue
        if AUTHOR_YEAR_TITLE_RE.search(candidate_list):
            continue
        # Exclude broad categories and explicit author lists. A leading article,
        # bibliography cue, or the exact "but are not limited to" construction
        # supports treating the individual list entries as named works.
        prefix = text[match.start():match.end()].casefold()
        segments = re.split(r",\s*|\s+and\s+|\s+&\s+", candidate_list, flags=re.I)
        segments = [normalized_title(segment) for segment in segments if normalized_title(segment)]
        strong_list = "but are not limited to" in prefix or any(
            re.match(r"^(?:The|A|An)\s+", segment) for segment in segments
        ) or bool(re.search(r"edited by|\byear\b", tail[:boundary], re.I))
        if not strong_list or len(segments) < 1:
            continue
        for index, title in enumerate(segments):
            title = re.sub(r"^and\s+", "", title, flags=re.I)
            if title.casefold() in {"and", "or", "selections", "a range of modern novels"}:
                continue
            # Do not turn a generic list of authors into named books.
            if re.search(r"\b(?:by|authors? like|writers? such as)\b", candidate_list, re.I):
                continue
            add_material(title, "named reading", "Identified as a reading in the course description; term-level assignment and edition were not independently verified.",
                         match.start(), match.end() + boundary,
                         suffix=f"reading-list-{match.start()}-{index}")

    # Author-title citations with years are direct bibliographic references.
    for match in AUTHOR_YEAR_TITLE_RE.finditer(text):
        cue = text[max(0, match.start() - 240):match.start()].casefold()
        if not re.search(r"\b(?:texts?|readings?|novels?|books?|works?|films?)\s+(?:will\s+)?(?:include|consist|feature|such as)\b", cue):
            continue
        title = normalized_title(match.group("title"))
        # Restrict this pattern to plausible book/film title spans and preserve
        # the author's name and year in the citation.
        if 2 <= len(title) <= 160:
            add_material(title, "named reading", "Identified as a course text; the course description supplies this author and year but no term syllabus was checked.",
                         match.start(), match.end(), author=f"{match.group('author')} ({match.group('year')})",
                         suffix=f"author-year-{match.start()}")

    for match in re.finditer(r"\b(?:early|history) play,\s*(?P<title>Richard III)\b", text, re.I):
        add_material(match.group("title"), "named reading",
                     "Identified as Shakespeare's history play in the public course description.",
                     match.start(), match.end(), suffix=f"richard-iii-{match.start()}")

    # Author-title pairs following a colon after "key texts" are direct citations.
    for lead in re.finditer(r"\b(?:key\s+)?texts?\b[^.!?]{0,100}:\s*", text, re.I):
        tail = text[lead.end():]
        stop = re.search(r"[.!?…]", tail)
        citation_span = tail[:stop.start()] if stop else tail
        for index, match in enumerate(AUTHOR_TITLE_PAIR_RE.finditer(citation_span)):
            title = normalized_title(match.group("title"))
            if len(title) < 3 or len(title) > 160:
                continue
            add_material(title, "named reading", "Named as one of the course's key texts in the public course description; edition and term assignment were not checked.",
                         lead.end() + match.start(), lead.end() + match.end(),
                         author=match.group("author"), suffix=f"key-text-{lead.start()}-{index}")

    # A named work without quotes is captured only after a material noun such as
    # "screenwriting texts such as"; technical methods are not book citations.
    for match in AUTHOR_UNQUOTED_TITLE_RE.finditer(text):
        cue = text[max(0, match.start() - 110):match.start()].casefold()
        if not re.search(r"\b(?:texts?|readings?|books?|works?|novels?|screenplays?|poems?|films?|plays?)\s+such as\b", cue):
            continue
        # Quoted and italicized works are handled below with their own exact span.
        if "<em>" in match.group(0).casefold():
            continue
        title = normalized_title(match.group("title"))
        add_material(title, "named reading", "Named as a course text in the course description; exact term assignment and edition were not checked.",
                     match.start(), match.end(), author=match.group("author"),
                     suffix=f"author-title-{match.start()}")

    # Quoted and italicized works are included only when nearby wording says they
    # are read, discussed, or used as a text/resource.
    for regex, quoted in ((ITALIC_TITLE_RE, False), (QUOTED_TITLE_RE, True)):
        for match in regex.finditer(text):
            before = text[max(0, match.start() - 150):match.start()].casefold()
            local_before = before.rsplit(". ", 1)[-1][-120:]
            material_context = re.search(
                r"\b(?:read(?:ing)?\s+(?:of|from)|readings?\s+(?:include|will include|from)|"
                r"required textbooks?\s*:|textbooks?\s*:|(?:course )?texts?\s+(?:include|such as)|"
                r"novels?\s+such as|novellas?\s+from|screenwriting texts?\s+such as|books?\s+such as|"
                r"(?:works?|fragments?|epics?|plays?|poems?|screenplays?)\s+(?:include|such as|as)|"
                r"tales?\s+of)\b",
                local_before,
            ) or re.search(r"\bwill read\b.{0,55}$", local_before, re.I)
            author_match = AUTHOR_QUOTED_TITLE_RE.search(text[max(0, match.start() - 120):match.end() + 5]) if quoted else None
            title_words = re.findall(r"[A-Za-zÀ-ž]+", match.group(1))
            title_like = (
                bool(re.match(r"^(?:The|A|An)\s+", match.group(1)))
                or (len(title_words) >= 2 and all(word[:1].isupper() for word in title_words))
            )
            if not author_match and not (material_context and title_like):
                continue
            title = match.group(1)
            if quoted and author_match:
                title = author_match.group("title")
                suffix_text = text[match.end():min(len(text), match.end() + 50)]
                if title.casefold() == "preface" and re.match(r"\s+to\s+Lyrical Ballads\b", suffix_text, re.I):
                    title += " to Lyrical Ballads"
                start = max(0, match.start() - 120) + author_match.start()
                author = author_match.group("author")
                author_context = text[max(0, start - 40):start]
                if re.search(r"Wordsworth\s+and\s+Coleridge['’]s\s*$", author_context, re.I):
                    author = "Wordsworth and Coleridge"
            else:
                start, author = match.start(), ""
            add_material(title, "named reading", "Named as a course text or reading in the course description; exact term use is not confirmed.",
                         start, match.end(), author=author,
                         suffix=f"quoted-title-{match.start()}")

    # Explicitly named canonical texts in close-reading descriptions.
    for match in re.finditer(
        r"\b(?:(?:close\s+and\s+rapid|close\s+critical|close|rapid|critical)\s+)?"
        r"reading(?:\s+in\s+English)?\s+of\s+the\s+(?P<title>books?\s+of\s+[A-Z][A-Za-zÀ-ž’'-]+(?:\s+and\s+[A-Z][A-Za-zÀ-ž’'-]+)?|book\s+of\s+[A-Z][A-Za-zÀ-ž’'-]+)",
        text, re.I,
    ):
        title = normalized_title(match.group("title"))
        title = re.sub(r"^books?\b", lambda m: "Book" if m.group(0).casefold() == "book" else "Books", title, flags=re.I)
        add_material(title, "named primary text", "Explicitly identified as a text for close reading in the public course description.",
                     match.start(), match.end(), suffix=f"canonical-text-{match.start()}",
                     recurrence_eligible=" and " not in title.casefold())

    for match in re.finditer(r"\b(?:eighty-five|85)\s+(?P<title>Federalist Papers)\b", text, re.I):
        add_material(match.group("title"), "named primary-source collection",
                     "The course description says the seminar focuses on these essays and that students will read them closely.",
                     match.start(), match.end(), suffix=f"federalist-papers-{match.start()}")

    for match in re.finditer(r"\bHesiodic\s+(?P<title>Theogony|Works and Days)\b", text, re.I):
        add_material(match.group("title"), "named primary text",
                     "Identified as reading material in the public course description.",
                     match.start(), match.end(), suffix=f"hesiodic-{match.start()}")
    for match in re.finditer(r"\b,\s*(?P<title>Works and Days)\b", text, re.I):
        if re.search(r"Hesiodic\s+Theogony[^.]{0,30}$", text[max(0, match.start() - 70):match.start()], re.I):
            add_material(match.group("title"), "named primary text",
                         "Identified in the course description's list of readings from Hesiodic works.",
                         match.start(), match.end(), suffix=f"hesiodic-works-days-{match.start()}")
    for match in re.finditer(r"\bHomeric\s+(?P<title>Iliad|Odyssey)\b", text, re.I):
        add_material(match.group("title"), "course-mentioned primary text",
                     "The public course description identifies this as a related text; it does not state that it is assigned reading.",
                     match.start(), match.end(), suffix=f"related-homeric-text-{match.start()}",
                     recurrence_eligible=False)
    for match in re.finditer(r"\b(?:added )?readings? from the (?P<title>Homeric Hymns)\b", text, re.I):
        add_material(match.group("title"), "named primary text",
                     "Identified as reading material in the public course description.",
                     match.start(), match.end(), suffix=f"homeric-hymns-{match.start()}")

    for match in re.finditer(r"\bcentered on the (?P<title>Khamsa of Niẓāmī Ganjawī)\b", text, re.I):
        add_material(match.group("title"), "named primary text",
                     "The course description says the semester will be centered on this named text.",
                     match.start(), match.end(), suffix=f"khamsa-{match.start()}")

    for match in re.finditer(r"\b(?P<title>Pyramid Texts)\b", text):
        if re.search(r"including[^.]{0,100}$", text[max(0, match.start() - 110):match.start()], re.I):
            add_material(match.group("title"), "named primary text",
                         "Named among the literary genres and source materials examined in the public course description.",
                         match.start(), match.end(), suffix=f"pyramid-texts-{match.start()}")

    for match in re.finditer(r"\bopera\s+(?P<title>La Bohème)\b", text):
        add_material(match.group("title"), "possible example work",
                     "Named as an opera example in the course description; the excerpt does not establish it as assigned reading.",
                     match.start(), match.end(), suffix=f"opera-example-{match.start()}",
                     recurrence_eligible=False)

    for match in re.finditer(r"\bexamples may include\s+([^.;!?…]{4,180})", text, re.I):
        names = re.split(r",\s*|\s+and\s+", match.group(1))
        names = [re.sub(r"^and\s+", "", normalized_title(item), flags=re.I) for item in names if normalized_title(item)]
        if not any(re.match(r"^(?:The|A|An)\s+", name) for name in names):
            continue
        for index, title in enumerate(names):
            if title.casefold() in {"and", "or"}:
                continue
            add_material(title, "possible example work",
                         "The course description says this is a possible example; it does not establish that it is assigned or used in every term.",
                         match.start(), match.end(), suffix=f"possible-example-{match.start()}-{index}",
                         recurrence_eligible=False)

    # Harvard catalogue URLs are counted as learning resources only when the
    # visible description itself identifies an actual course overview/reference.
    for match in URL_RE.finditer(text):
        before = text[max(0, match.start() - 120):match.start()]
        cue = re.search(r"(?:course overview|Giza Project[^)]*\(and website:|readings? at|resource at|reference at|\bsee)\s*(?:here\s*)?$", before, re.I)
        if not cue:
            url = match.group(0).rstrip(".,;:!")
            url = re.sub(r"/(?:Do|What|This|People)$", "", url)
            lower_url = url.casefold()
            if not any(domain in lower_url for domain in ("popularmechanics.com/", "forkinganddividing.com/")):
                continue
            label = "Linked external reference; the description does not state whether it is assigned."
        else:
            label = cue.group(0).strip() or "Linked course reference"
            url = match.group(0).rstrip(".,;:!")
            url = re.sub(r"/(?:Do|What|This|People)$", "", url)
        add_material(url, "linked learning resource", f"Linked from the course description in the context '{label}'; use is not confirmed by a term syllabus.",
                     match.start(), match.end(), suffix=f"url-{match.start()}")

    # Generic reading mentions and access/course-site statements remain searchable
    # evidence but are never material records or recurrence candidates.
    for match in READING_STATEMENT_RE.finditer(text):
        excerpt, location = excerpt_at(text, match.start(), match.end())
        if re.search(r"\b(?:include|selected|assigned|required|draw|from|available|provided)\b", excerpt, re.I):
            entry = {
                "type": "unnamed reading statement",
                "evidence_excerpt": excerpt,
                "evidence_location": location,
                "source_url": source_url,
                "source_title": f"Harvard {CATALOG_YEAR} public course description",
                "recurrence_eligible": False,
                "checked_on": checked_on,
            }
            if not any(item["type"] == entry["type"] and item["evidence_excerpt"] == excerpt for item in statements):
                statements.append(entry)
    return materials, statements


def build_ledger(courses: list[dict[str, Any]], checked_on: str = "2026-09-27") -> tuple[dict[str, Any], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    counts = Counter()
    for course in courses:
        text = str(course.get("description") or "")
        materials, statements = extract_materials(course, checked_on)
        truncated = description_is_truncated(text) if text else False
        if materials:
            status = "found"
            status_note = "One or more individually named books, readings, or learning resources were found in the imported public course-description text. The course description may be truncated; term-level use and editions were not checked."
        elif not text or truncated:
            status = "source-access-limited"
            status_note = "The imported public course description is absent or ends at the source's 500-character truncation. No named resource was established from the available text. The syllabus/materials source was not accessed."
        else:
            status = "searched-no-book-evidence"
            status_note = "The complete description text available in the public-search import was scanned for individually named resources; none was identified. This is not a finding that the course uses no materials."
        row = {
            "course_key": course["course_key"],
            "course_record_id": course.get("course_record_id", ""),
            "institution": "Harvard University",
            "course_code": course.get("code", ""),
            "course_title": course.get("title", ""),
            "college": course.get("college", ""),
            "catalog_year": CATALOG_YEAR,
            "catalog_term_labels": course.get("catalog_term_labels", []),
            "catalog_description_source_url": course.get("source_url", ""),
            "catalog_description_source_urls": course.get("source_urls", []),
            "catalog_description_characters": len(text),
            "catalog_description_review_status": "scanned-partial" if text and truncated else ("scanned-complete-imported-text" if text else "not-present"),
            "catalog_description_truncated_at_500_chars": bool(text and truncated),
            "status": status,
            "materials": materials,
            "catalog_statements": statements,
            "actual_materials_search_status": "source-access-limited",
            "catalog_imported_materials_research_status": course.get("materials_research_status", ""),
            "catalog_imported_materials_research_note": course.get("materials_research_note", ""),
            "actual_materials_search_note": "Only the already-imported public course-description text was scanned. Harvard Syllabus Explorer required authentication; the imported catalog records report an unauthenticated API HTTP 401. No retry or alternate route to restricted content was attempted.",
            "syllabus_explorer_url_observed_not_accessed": course.get("syllabus_explorer_url", ""),
            "checked_on": checked_on,
            "status_note": status_note,
        }
        rows.append(row)
        counts[status] += 1
    rows.sort(key=lambda row: row["course_key"])
    keys = [row["course_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Harvard input contains duplicate course_key values")
    ledger = {"catalog_year": CATALOG_YEAR, "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Harvard University",
        "source_catalog": "Public cross-school course search offerings imported from my.harvard.edu; no further course-page or syllabus retrieval was performed.",
        "input_catalog": str(INPUT.relative_to(ROOT)),
        "input_course_identities": len(courses),
        "source_catalog_snapshot_date": next((c.get("catalog_snapshot_date") for c in courses if c.get("catalog_snapshot_date")), ""),
        "course_rows": len(rows),
        "unique_course_keys": len(set(keys)),
        "status_counts": dict(sorted(counts.items())),
        "descriptions_present": sum(bool(c.get("description")) for c in courses),
        "descriptions_truncated_or_at_500_chars": sum(bool(c.get("description")) and description_is_truncated(str(c.get("description"))) for c in courses),
        "descriptions_missing": sum(not bool(c.get("description")) for c in courses),
        "truncated_descriptions_with_named_evidence": sum(row["catalog_description_truncated_at_500_chars"] and row["status"] == "found" for row in rows),
        "no_textbook_statements": sum(statement["type"] == "no-textbook statement" for row in rows for statement in row["catalog_statements"]),
        "material_records": sum(len(row["materials"]) for row in rows),
        "recurrence_eligible_named_resources": sum(item["recurrence_eligible"] for row in rows for item in row["materials"]),
        "generic_catalog_statements": sum(len(row["catalog_statements"]) for row in rows),
        "actual_syllabus_or_bookstore_source_limited_rows": len(rows),
        "checked_on": checked_on,
        "access_limitation": "The existing Harvard import records that Harvard Syllabus Explorer's course API returned HTTP 401 without authentication. This ledger uses only descriptions already imported from the public course-search feed. It does not retry that API, fetch restricted content, or claim a course-by-course syllabus/adoption audit.",
        "status_rule": "found means an individually named book, reading, or learning resource was captured in the public course description. searched-no-book-evidence means the imported description text was complete and scanned but no individually named resource was identified; it does not mean no materials are used. source-access-limited means the description was missing or truncated. No per-course searched-no-public-material claim was made.",
        "materials_scope": "Course-description statements are separate from individually named resources. Generic syllabus/access/no-textbook/unnamed-reading statements are not books and are never recurrence-eligible.",
    }
    return ledger, manifest


def read_catalog(path: Path = INPUT) -> list[dict[str, Any]]:
    with lzma.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)["courses"]


def write_snapshot(out_dir: Path, ledger: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    digest = hashlib.sha256(compressed).hexdigest()
    (out_dir / "materials-ledger.json.xz").write_bytes(compressed)
    manifest["files"] = [{"file": "materials-ledger.json.xz", "records": len(ledger["courses"]),
                          "compressed_bytes": len(compressed), "compressed_sha256": digest}]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(ledger['courses'])} Harvard course materials rows to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--checked-on", default="2026-09-27")
    args = parser.parse_args()
    try:
        ledger, manifest = build_ledger(read_catalog(args.input), checked_on=args.checked_on)
        write_snapshot(args.out, ledger, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
