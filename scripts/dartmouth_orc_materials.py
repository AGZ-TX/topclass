#!/usr/bin/env python3
"""Capture named materials stated in imported Dartmouth ORC course descriptions."""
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
INPUT = ROOT / "data" / "expansion" / "dartmouth-catalog-2026-27" / "dartmouth.json.xz"
OUTPUT = ROOT / "data" / "expansion" / "dartmouth-orc-materials-2026-27"
CATALOG_YEAR = "2026-27"

NO_TEXTBOOK_RE = re.compile(
    r"\b(?:no textbooks? (?:are )?required|no required textbooks?|no textbook (?:is )?(?:required|needed|necessary)|"
    r"no required textbook|textbook not required|not required to (?:buy|purchase) textbooks?)\b",
    re.I,
)
TEXT_FIELD_RE = re.compile(r"\b(?:(required|assigned|recommended|suggested|primary)\s+)?(?:texts?|books?|textbooks?|readings?)\s*:", re.I)
RESOURCE_LIST_RE = re.compile(
    r"\b(?:(?:(?:required|assigned|recommended|selected|primary|course|shared|key)\s+)?"
    r"(?:texts?|books?|readings?)\s+(?:will\s+)?(?:include|consist of)|"
    r"(?:may\s+include\s+)?selections?\s+from|"
    r"(?:we|students|the class|the course)\s+will\s+read)\b\s*,?",
    re.I,
)
GENERIC_READING_RE = re.compile(
    r"\b(?:required|assigned|selected|weekly|course|class|shared)?\s*"
    r"(?:reading list|readings?|textbooks?|texts?|books?)\b"
    r"(?:\s+(?:are|is|include|includes|will include|will be|from|selected|drawn|consist|required|assigned|provided))?",
    re.I,
)
QUOTED_RE = re.compile(r"[\"“]([^\"”]{2,180})[\"”]")
PAREN_AUTHOR_TITLE_RE = re.compile(
    r"(?P<title>(?:The|A|An)\s+[^,.;()]{2,120}|[A-Z][A-Za-zÀ-ž0-9’' -]{1,100})\s*"
    r"\((?P<author>[A-Z][A-Za-zÀ-ž0-9 .’'-]{1,90})\)", re.UNICODE,
)

AUTHOR_WORD = r"(?:[A-ZÀ-Ž](?:[A-Za-zÀ-ž.-]|[’'](?!s))+|al-[A-ZÀ-Ž][A-Za-zÀ-ž’'.-]+)"
AUTHOR = rf"{AUTHOR_WORD}(?:\s+(?:{AUTHOR_WORD}|de|da|del|van|von|la|le|al|y)){{0,4}}"
AUTHOR_MULTI = rf"(?:(?:[A-Z]\.\s*){{1,3}}{AUTHOR_WORD}|{AUTHOR_WORD}(?:\s+(?:{AUTHOR_WORD}|de|da|del|van|von|la|le|al|y)){{1,4}})"
AUTHOR_POSSESSIVE_RE = re.compile(rf"(?P<author>{AUTHOR})(?:[’']s|(?<=s)[’'])\s+", re.UNICODE)
AUTHOR_COMMA_TITLE_RE = re.compile(
    rf"(?P<author>{AUTHOR_MULTI})\s*,\s*"
    rf"(?P<title>[^;.!?…]{{2,150}}?)(?=,\s*(?:{AUTHOR}(?:[’']s|(?<=s)[’'])\s+|{AUTHOR}\s*,)|\s*;|[.!?…]|$)",
    re.UNICODE,
)


def normalized_title(value: str) -> str:
    return " ".join(value.strip().strip(" \t\r\n.,;:\"“”").split())


def context_excerpt(text: str, start: int, end: int, radius: int = 170) -> tuple[str, str]:
    left = max(0, start - radius)
    right = min(len(text), max(end, start + 1) + radius)
    return text[left:right], f"ORC course-description characters {left}-{right}"


def local_sentence_prefix(text: str, start: int) -> str:
    """Return nearby context since the last likely sentence break, ignoring initials."""
    prefix = text[max(0, start - 300):start]
    breaks = []
    for match in re.finditer(r"\.\s+(?=[A-Z])", prefix):
        before = prefix[max(0, match.start() - 8):match.start() + 1]
        if re.search(r"(?:\b[A-Z]\.){1,3}$", before):
            continue
        breaks.append(match.end())
    return prefix[max(breaks, default=0):]


def list_stop(text: str, start: int) -> int:
    """Find a nearby administrative/sentence boundary without cutting titles on commas."""
    end = len(text)
    for pattern in (
        r"\bOpen to (?:all|students)", r"\bNot open to\b", r"\bPrerequisite\s*:",
        r"\bDegree Requirement Attributes\b", r"\bDist\s*:", r"\bWCult\s*:",
        r"\bOffered only\b", r"\bTaught in\b", r"\bNo auditors\b",
    ):
        match = re.search(pattern, text[start:], re.I)
        if match:
            end = min(end, start + match.start())
    return end


def extract_materials(course: dict[str, Any], checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    text = str(course.get("description") or "")
    source_url = str(course.get("source_url") or "")
    materials: list[dict[str, Any]] = []
    statements: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_statement(kind: str, start: int, end: int, excerpt: str | None = None) -> None:
        snippet, location = context_excerpt(text, start, end)
        item = {
            "type": kind,
            "evidence_excerpt": excerpt or snippet,
            "evidence_location": location,
            "source_title": f"Dartmouth {CATALOG_YEAR} ORC course description",
            "source_url": source_url,
            "recurrence_eligible": False,
            "checked_on": checked_on,
        }
        signature = (kind, item["evidence_excerpt"])
        if not any((existing["type"], existing["evidence_excerpt"]) == signature for existing in statements):
            statements.append(item)

    def add_material(title: str, start: int, end: int, *, material_type: str = "named reading",
                     wording: str, author: str = "", recurrence_eligible: bool = True,
                     suffix: str = "") -> None:
        citation = normalized_title(title)
        if not citation or citation.endswith(("…", "...")):
            return
        key = citation.casefold()
        if key in seen:
            return
        seen.add(key)
        excerpt, location = context_excerpt(text, start, end)
        material_id = hashlib.sha256(
            (course["course_key"] + "\0" + source_url + "\0" + citation + "\0" + material_type + "\0" + suffix).encode()
        ).hexdigest()[:16]
        materials.append({
            "material_id": "DART-ORC-MAT-" + material_id,
            "type": material_type,
            "resource_title": citation,
            "source_title_or_citation": f"{citation} — {author}" if author else citation,
            "assigned_vs_suggested_wording": wording,
            "source_title": f"Dartmouth {CATALOG_YEAR} ORC course description",
            "source_url": source_url,
            "evidence_location": location,
            "evidence_excerpt": excerpt,
            "evidence_scope": "Annual ORC course description only; no term-specific syllabus or bookstore materials were searched.",
            "recurrence_eligible": recurrence_eligible,
            "checked_on": checked_on,
        })

    if not text:
        return materials, statements

    for match in NO_TEXTBOOK_RE.finditer(text):
        add_statement("no-textbook statement", *match.span())

    # Explicit Textbook(s): fields are treated as assigned only when the field
    # itself says required; a generic Texts: list can instead be authors/topics.
    for index, match in enumerate(TEXT_FIELD_RE.finditer(text)):
        field_role = (match.group(1) or "").casefold()
        if field_role in {"required", "assigned", "recommended", "suggested"}:
            end = list_stop(text, match.end())
            raw = text[match.end():end].strip(" \t\r\n.,;:")
            for item_index, item in enumerate(re.split(r"\s*;\s*|\s*,\s*(?=(?:and\s+)?[A-Z])", raw)):
                citation = normalized_title(item)
                if not citation or citation.casefold() in {"and", "or"}:
                    continue
                if len(citation.split()) == 1 and citation.casefold() in {"fiction", "nonfiction", "poetry", "film", "media"}:
                    continue
                wording = f"{field_role.title()} material, as labeled in the ORC course description."
                add_material(citation, match.start(), end, material_type="textbook" if "textbook" in match.group(0).casefold() else "named reading",
                             wording=wording, suffix=f"field-{index}-{item_index}")
            continue
        # A plain "Texts:" field is often a list of authors or genres, not titles.
        add_statement("generic text-list field", match.start(), match.end())

    # Author-title references are captured only when the same sentence explicitly
    # frames them as course readings or texts.
    for index, match in enumerate(AUTHOR_POSSESSIVE_RE.finditer(text)):
        author = match.group("author").strip()
        if re.match(r"^(?:The|A|An)\s", author):
            continue
        prefix = local_sentence_prefix(text, match.start())
        if re.search(r"(?:[’']s|(?<=s)[’'])\s+The\s*$", prefix, re.I):
            continue
        if re.search(r"\bnovel\s*$", prefix, re.I):
            continue
        cue = re.search(
            r"\b(?:required|assigned|selected|primary|course|shared)?\s*(?:texts?|readings?|books?|novels?|poems?)\s+(?:will\s+)?(?:include|from|such as)|"
            r"\b(?:readings? include|we will read|students will read|the class will read|the course will read|readings? from|close reading of|novels? will include)\b",
            prefix, re.I,
        )
        if not cue:
            continue
        title_start = match.end()
        title_end = list_stop(text, title_start)
        # Stop before the next possessive author in a comma/and-separated bibliography.
        next_author = re.search(rf"(?:,\s*|;\s*|\s+and\s+){AUTHOR}(?:[’']s|(?<=s)[’'])\s+", text[title_start:], re.UNICODE)
        if next_author:
            title_end = min(title_end, title_start + next_author.start())
        # Avoid absorbing explanatory prose after a lone citation.
        prose_tail = re.search(
            r"\s+(?:and\s+)?(?:proceeds|continues|moves|turns|begins|explores|focuses|examines|discusses|uses|centers|asks|considers|charts?|will\s+be|is\s+designed)\b",
            text[title_start:title_end], re.I,
        )
        if prose_tail:
            title_end = min(title_end, title_start + prose_tail.start())
        comma_list_item = re.search(r",\s+(?:and\s+)?(?:the|a|an)\s+[A-Z]", text[title_start:title_end], re.I)
        if comma_list_item:
            title_end = min(title_end, title_start + comma_list_item.start())
        if re.search(r"\breadings?\s+will\s+include,\s+among others\b", prefix, re.I):
            compound_title_author = re.search(rf",\s*{AUTHOR_MULTI}\s*,", text[title_start:title_end], re.UNICODE)
            if compound_title_author:
                title_end = min(title_end, title_start + compound_title_author.start())
        # A few ORC blurbs follow a single named work with explanatory clauses.
        for marker in (", the readings", ", and the readings", ", as well as"):
            pos = text.find(marker, title_start, title_end)
            if pos >= 0:
                title_end = min(title_end, pos)
        # Cut a title when the catalog clearly starts a new sentence immediately after it.
        tail = text[title_start:title_end]
        sentence_tail = re.search(r"\.\s+(?=(?:An|The|This|We|It|Students|Course|Works of anthropology|Central|Open to|Not open)\b)", tail, re.I)
        if sentence_tail:
            title_end = min(title_end, title_start + sentence_tail.start() + 1)
        raw_title = text[title_start:title_end].strip(" \t\r\n,;:")
        title = raw_title
        title = re.sub(r"^(?:novel|autobiography|memoir)\s+", "", title, flags=re.I)
        if raw_title.startswith(("\"", "“")):
            closing = "”" if raw_title.startswith("“") else "\""
            title = raw_title[1:raw_title.find(closing, 1)] if closing in raw_title[1:] else raw_title
        elif re.match(r"^(?:essay|book|novel|poem|play|film|autobiography|memoir)\s+[\"“]", raw_title, re.I):
            quoted = QUOTED_RE.search(raw_title)
            if quoted:
                title = quoted.group(1)
        else:
            title = re.sub(r"^(?:essay|book|novel|poem|play|film)\s+", "", title, flags=re.I)
        title = normalized_title(title)
        if not title or len(title) > 160 or not title[:1].isupper():
            continue
        example = bool(re.search(r"\b(?:such as|for example|e\.g\.|may include)\b", prefix, re.I))
        if title.casefold() == "the hamlet and absalom, absalom":
            for part_index, part in enumerate(("The Hamlet", "Absalom, Absalom")):
                add_material(part, match.start(), title_end,
                             wording="Named as a novel in the ORC course description; edition and term-level assignment were not independently verified.",
                             author=author, suffix=f"faulkner-multiple-works-{index}-{part_index}")
            continue
        two_author_works = re.match(r"(?P<first>.+?)\s+and\s+(?P<second>[A-Z][A-Za-zÀ-ž’' -]{1,90})\s+by\s+(?P<second_author>[A-Z][A-Za-zÀ-ž’'.-]+(?:\s+[A-Z][A-Za-zÀ-ž’'.-]+){0,3})$", title)
        if two_author_works:
            add_material(two_author_works.group("first"), match.start(), title_end,
                         wording="Named as a course reading/text in the ORC description; edition and term-level assignment were not independently verified.",
                         author=author, suffix=f"author-work-list-{index}-0")
            add_material(two_author_works.group("second"), match.start(), title_end,
                         wording="Named as a course reading/text in the ORC description; edition and term-level assignment were not independently verified.",
                         author=two_author_works.group("second_author"), suffix=f"author-work-list-{index}-1")
            continue
        add_material(title, match.start(), title_end,
                     material_type="possible example work" if example else "named reading",
                     wording="Named as an example work; the description does not say it is assigned." if example else "Named as course reading/text in the ORC description; edition and term-level assignment were not independently verified.",
                     author=author, recurrence_eligible=not example,
                     suffix=f"author-title-{index}")

    # Bibliographic lists sometimes use "Author, Title; Author, Title" instead
    # of possessives. Require a direct title-list cue so ordinary name mentions
    # are never promoted into book records.
    for index, match in enumerate(AUTHOR_COMMA_TITLE_RE.finditer(text)):
        author = match.group("author").strip().rstrip(",")
        if re.match(r"^(?:The|A|An)\s", author):
            continue
        prefix = local_sentence_prefix(text, match.start())
        cue = re.search(r"\bprimary\s+texts?\s+(?:include|:)|\breadings?\s+(?:will\s+)?include,\s+among others\b", prefix, re.I)
        if not cue:
            continue
        title = normalized_title(match.group("title"))
        title_start = match.start("title")
        title_end = match.end("title")
        tail = text[title_start:title_end]
        following_author = re.search(
            r",\s*(?:and\s+)?[A-Z][A-Za-zÀ-ž’'. -]{1,70}(?:[’']s|(?<=s)[’'])\s+",
            tail, re.UNICODE,
        )
        if following_author:
            title_end = title_start + following_author.start()
            title = normalized_title(text[title_start:title_end])
        if not title or re.match(r"^(?:and|or|of|by)\b", title, re.I):
            continue
        add_material(title, match.start(), title_end, material_type="named reading",
                     wording="Named as a course text with an author in the ORC description; edition and term-level assignment were not independently verified.",
                     author=author, suffix=f"author-comma-title-{index}")

    # Explicit source lists without author-possessive syntax (e.g. required texts
    # or titles with authors in parentheses).
    for index, match in enumerate(RESOURCE_LIST_RE.finditer(text)):
        list_start = match.end()
        list_end = list_stop(text, list_start)
        candidate = text[list_start:list_end].strip(" \t\r\n,;:")
        if not candidate:
            continue
        direct_read_list = bool(re.match(r"(?:we|students|the class|the course)\s+will\s+read\b", match.group(0), re.I))
        prose_after_list = re.search(r"\s+(?:and\s+)?(?:chart|track|describe|discuss|examine|compare|analyze|study|look|consider|explore)\b", candidate, re.I)
        if prose_after_list:
            candidate = candidate[:prose_after_list.start()]
        if re.match(r"among others\s*,", candidate, re.I):
            continue
        if re.search(r"\band/or\b", candidate, re.I):
            add_statement("author-based reading reference without named works", match.start(), list_end)
            continue
        local_prefix = local_sentence_prefix(text, match.start())
        if re.search(r"\bprimary\s+texts?\s+(?:include|:)|\breadings?\s+will\s+include,\s+among others\b", local_prefix + " " + match.group(0), re.I):
            continue
        if re.search(r"\bsecondary\s+texts?\s+include\b", local_prefix, re.I):
            continue
        if re.match(r"(?:works?|plays?|texts?|books?|criticism|scholarship)\s+(?:by|of|such as)\b|(?:authors?|writers?|thinkers?)\s+(?:such as|like|including)\b|(?:the\s+work\s+of\s+(?:postcolonial\s+)?thinkers?|nonfiction|fiction|poetry|film narratives?)\b", candidate, re.I):
            continue
        if re.match(r"(?:such as|including|for example)\s+", candidate, re.I):
            continue
        if re.match(r"(?:an?\s+(?:entire\s+)?book|the\s+assigned\s+work|books?\s+as\s+tools)\b", candidate, re.I):
            add_statement("unnamed reading/resource statement", match.start(), list_end)
            continue
        parenthetical_entries = list(PAREN_AUTHOR_TITLE_RE.finditer(candidate))
        if parenthetical_entries:
            for item_index, item_match in enumerate(parenthetical_entries):
                title = normalized_title(item_match.group("title"))
                author = normalized_title(item_match.group("author"))
                if not title or author.isdigit():
                    continue
                add_material(title, list_start + item_match.start(), list_start + item_match.end(),
                             wording="Named as a course text with its author in the ORC description; edition and term-level assignment were not independently verified.",
                             author=author, suffix=f"parenthetical-source-{index}-{item_index}")
            continue
        # A sentence may continue after a list; stop at its first sentence end
        # unless the punctuation is part of a title followed by another item.
        sentence_end = None
        for punctuation in re.finditer(r"[.!?](?:\s|$)", candidate):
            preceding = candidate[max(0, punctuation.start() - 8):punctuation.start() + 1]
            if re.search(r"(?:\b[A-Z]\.){1,3}$|\b(?:St|Dr|Mr|Mrs|Prof|e\.g|i\.e)\.$", preceding):
                continue
            following = candidate[punctuation.end():].lstrip()
            if following.startswith((",", ";")) or re.match(r"and\b", following, re.I):
                continue
            sentence_end = punctuation
            break
        if sentence_end:
            candidate = candidate[:sentence_end.start()]
        segments = re.split(r"\s*;\s*|,\s*", candidate)
        segments = [re.sub(r"^(?:and\s+|from\s+|selections? from\s+)", "", normalized_title(item), flags=re.I) for item in segments]
        merged_segments = []
        segment_index = 0
        while segment_index < len(segments):
            if segments[segment_index].casefold() == "go down" and segment_index + 1 < len(segments) and segments[segment_index + 1].casefold() == "moses":
                merged_segments.append("Go Down, Moses")
                segment_index += 2
                continue
            merged_segments.append(segments[segment_index])
            segment_index += 1
        segments = merged_segments
        segments = [item for item in segments if item and item.casefold() not in {"and", "or"}]
        segments = [part for segment in segments for part in re.split(r"\s+and\s+(?=(?:The|A|An)\s+)", segment)]
        if direct_read_list and len(segments) < 2:
            continue
        prefix = text[max(0, match.start() - 45):match.start()].casefold()
        is_selection_list = "selection" in match.group(0).casefold()
        strong = is_selection_list or bool(re.search(r"\b(?:required|assigned|primary|selected)\s+(?:texts?|books?|readings?)\b", prefix)) or any(
            re.match(r"^(?:The|A|An)\s+", item, re.I) for item in segments
        )
        if not strong:
            continue
        for item_index, item in enumerate(segments):
            item = re.sub(r"^(?:the\s+)?(?:satirical|epic|erotic|lyric|short|medieval|classical)\s+(?:poem|romance|novel|text|tale|play|epic)\s+", "", item, flags=re.I)
            item = re.sub(r"^(?:the\s+)?romance\s+", "", item, flags=re.I)
            item = re.sub(r"^the\s+", "The ", item, flags=re.I)
            if item.casefold() in {"the jewish apocrypha", "the writings of josephus", "the new testament"}:
                add_material(item, match.start(), list_end, material_type="named source collection",
                             wording="Named as a source collection/corpus in the ORC description; specific works, edition, and term-level assignment are not identified.",
                             recurrence_eligible=False, suffix=f"source-collection-{index}-{item_index}")
                continue
            # The possessive parser preserves the author and exact citation; do
            # not emit a competing comma-split fragment for that same item.
            if re.search(rf"{AUTHOR}(?:[’']s|(?<=s)[’'])\s+", item, re.UNICODE):
                continue
            # Discard broad categories, assignments, authors, and title-less reading modes.
            if re.match(r"^(?:works?|plays?|texts?|books?|fiction|nonfiction|non-fiction|poetry|film narratives?|novels?)\b", item, re.I):
                continue
            if re.match(
                r"^(?:early|various|selected|several|different|many|a|an|the)\s+"
                r"(?:texts?|works?|readings?|books?|materials?|work|importance|role|codification|global impact|"
                r"neurosciences|history|process|course|selection|series|range|variety|combination|field|nature|"
                r"significance|evolution|meaning|broad range|wide selection|wide array|representative selection|number of|"
                r"work of|roles? that|bleak revolution|what I think)\b|"
                r"^(?:both|all the way|U\.S\.?-American society)\b",
                item, re.I,
            ):
                continue
            if re.match(r"^(?:the|a|an)\s+(?:work|importance|role|codification|global impact|neurosciences|history of|process|course|selection|series|range|variety|combination|field|nature|significance|evolution|meaning|book as a whole)\b", item, re.I):
                continue
            if re.search(r"\b(?:will be|will include|by writers?|by authors?|and others|among others)\b", item, re.I):
                continue
            if re.search(r"\b(?:poetry and literature|historical chronicles|sufi narratives|poetry by prisoners|hadith)\b", item, re.I):
                continue
            if re.search(r"\b(?:of Chinese literary texts|literary texts|speculative fiction|the works of postcolonial thinkers)\b", item, re.I):
                continue
            words = re.findall(r"[A-Za-zÀ-ž0-9]+", item)
            proper = bool(re.match(r"^(?:The|A|An)\s+", item, re.I)) or sum(w[:1].isupper() for w in words) >= 2 or (bool(words) and words[0][:1].isupper() and strong)
            if not proper:
                continue
            example = is_selection_list and bool(re.search(r"\bmay\s+include\b", match.group(0), re.I)) or bool(re.search(r"\b(?:such as|for example|e\.g\.)\b", text[max(0, match.start()-100):list_start], re.I))
            add_material(item, match.start(), list_end,
                         material_type="possible example work" if example else "named reading",
                         wording="Named as a possible/example text in the ORC description; assignment is not established." if example else "Named in a course reading/text list in the ORC description; edition and term-level assignment were not independently verified.",
                         recurrence_eligible=not example,
                         suffix=f"resource-list-{index}-{item_index}")

    # Titled works in quotation marks are added only when nearby wording explicitly
    # marks them as readings, named texts, books, plays, stories, or source works.
    for index, match in enumerate(QUOTED_RE.finditer(text)):
        local = local_sentence_prefix(text, match.start())
        if re.search(r"\bpublished as\s*$", local, re.I):
            continue
        cue = re.search(
            r"\b(?:required|assigned|primary|selected|shared)?\s*(?:texts?|readings?|books?|novels?|poems?|stories|plays|tales?)\s+(?:include|from|such as|of)|"
            r"\b(?:we will read|students will read|the class will read|the course will read|readings? from|close reading of|classical texts such as)\b",
            local, re.I,
        )
        title = normalized_title(match.group(1))
        title_words = re.findall(r"[A-Za-zÀ-ž0-9]+", title)
        title_like = bool(re.match(r"^(?:The|A|An)\s+", title)) or (len(title_words) >= 2 and sum(w[:1].isupper() for w in title_words) >= 2)
        if not cue or not title_like:
            continue
        example = bool(re.search(r"\b(?:such as|for example|e\.g\.)\b", local, re.I))
        add_material(title, match.start(), match.end(),
                     material_type="possible example work" if example else "named reading",
                     wording="Quoted as a possible/example work in the ORC description." if example else "Quoted as a course reading/text in the ORC description; term-level assignment was not independently verified.",
                     recurrence_eligible=not example, suffix=f"quoted-title-{index}")

    # Dartmouth's ASCL 60.26 description puts named manga titles in a sequence
    # of topic parentheses and separately states that students read assigned works.
    if re.search(r"students will carefully read the assigned work", text, re.I):
        for index, match in enumerate(re.finditer(r"\((?P<items>[^()]{8,200})\)", text)):
            context = local_sentence_prefix(text, match.start())
            if not re.search(r"\b(?:gender roles|same-sex intimacy|disabilities|body image)\s*$", context, re.I):
                continue
            names = [normalized_title(item) for item in match.group("items").split(",")]
            for item_index, title in enumerate(names):
                if len(title.split()) > 6 or not title or not title[0].isupper():
                    continue
                add_material(title, match.start(), match.end(),
                             wording="Named manga work in a course-description topic list; the description says assigned works are read, but term-specific selection was not checked.",
                             suffix=f"ascl-topic-manga-{index}-{item_index}")

    # Explicit titles embedded in literary/film example wording that is too
    # descriptive for a generic comma-list parser.
    for title in ("Journey to the West", "Strange Tales from a Chinese Studio"):
        match = re.search(re.escape(title), text)
        if match and re.search(r"supernatural tales from", local_sentence_prefix(text, match.start()), re.I):
            add_material(title, match.start(), match.end(),
                         wording="Named as a course reading/source text in the ORC description.",
                         suffix=f"named-supernatural-tale-{title}")
    for title in ("Still Life", "Hello, Mr. Tree"):
        match = re.search(re.escape(title), text)
        if match and re.search(r"films? such as", local_sentence_prefix(text, match.start()), re.I):
            add_material(title, match.start(), match.end(), material_type="possible example work",
                         wording="Named as an example film in the ORC description; the term-specific viewing assignment was not checked.",
                         recurrence_eligible=False, suffix=f"named-film-example-{title}")

    # Explicit course film lists with director/year credits are captured as
    # visual learning materials and retain the catalog's assigned-vs-example wording.
    for index, header in enumerate(re.finditer(r"\b(?:engagement with|engage with)\s+(?:\w+\s+)?films?\s*:\s*", text, re.I)):
        tail = text[header.end():]
        for item_index, credit in enumerate(re.finditer(
            r"(?P<title>[^;()]{2,160}?)\s*\(Dir\.\s*(?P<director>[^,()]+),\s*(?P<year>\d{4})\)", tail, re.I,
        )):
            title = normalized_title(credit.group("title"))
            cite_author = f"Directed by {credit.group('director').strip()} ({credit.group('year')})"
            add_material(title, header.end() + credit.start(), header.end() + credit.end(),
                         material_type="named film",
                         wording="Named in the course description's stated engagement with course films; viewing requirements were not checked against a term syllabus.",
                         author=cite_author, suffix=f"credited-film-{index}-{item_index}")

    # Generic reading, no-textbook, and syllabus statements are evidence about
    # what the catalog says, but are deliberately kept out of material matching.
    for match in GENERIC_READING_RE.finditer(text):
        around, _ = context_excerpt(text, match.start(), match.end(), radius=80)
        if re.search(r"\b(?:required|assigned|include|included|from|selected|drawn|syllabus|list|available|provided|course materials?)\b", around, re.I):
            kind = "unnamed reading/resource statement"
            if re.search(r"\bsyllabus\b", around, re.I):
                kind = "syllabus/access statement"
            add_statement(kind, match.start(), match.end())

    return materials, statements


def build_ledger(courses: list[dict[str, Any]], checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    rows = []
    counts = Counter()
    for course in courses:
        description = str(course.get("description") or "")
        parse_status = str(course.get("parse_status", "parsed"))
        materials, statements = extract_materials(course, checked_on)
        if materials:
            status = "found"
            status_note = "Named books/readings/resources were found in the imported ORC course description. This is annual-catalog evidence, not a term-specific reading list or bookstore audit."
        elif not description or parse_status != "parsed":
            status = "source-access-limited"
            status_note = "No complete description was available in the ORC import or the course page was marked for parser/source review; no material absence is inferred."
        else:
            status = "searched-no-book-evidence"
            status_note = "The imported ORC course description was scanned for individually named materials, but none was identified. This is not a finding that the course uses no books or learning resources."
        rows.append({
            "course_key": course["course_key"],
            "course_record_id": course.get("course_record_id", ""),
            "institution": "Dartmouth College",
            "course_code": course.get("code", ""),
            "course_title": course.get("title", ""),
            "catalog_department": course.get("catalog_department", ""),
            "career": course.get("career", ""),
            "catalog_year": CATALOG_YEAR,
            "catalog_description_source_url": course.get("source_url", ""),
            "catalog_description_source_urls": course.get("source_urls", []),
            "catalog_description_parse_status": parse_status,
            "catalog_description_status": "captured" if description and parse_status == "parsed" else "missing-or-review-needed",
            "catalog_description_characters": len(description),
            "status": status,
            "materials": materials,
            "catalog_statements": statements,
            "actual_materials_search_status": "not-researched",
            "actual_materials_search_note": "This ledger scans only the imported annual ORC description. It does not search current-term syllabi, bookstore adoptions, Canvas, or login-only systems; Tuck, Geisel, and Fall-schedule material ledgers are separate.",
            "checked_on": checked_on,
            "status_note": status_note,
        })
        counts[status] += 1
    rows.sort(key=lambda row: row["course_key"])
    keys = [row["course_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Dartmouth input contains duplicate course_key values")
    return {"catalog_year": CATALOG_YEAR, "courses": rows}, {
        "catalog_year": CATALOG_YEAR,
        "institution": "Dartmouth College",
        "source_catalog": "Dartmouth Organization, Regulations, and Courses (ORC), undergraduate and graduate course descriptions.",
        "source_catalog_snapshot_date": next((course.get("catalog_snapshot_date") for course in courses if course.get("catalog_snapshot_date")), ""),
        "input_course_identities": len(courses),
        "course_rows": len(rows),
        "unique_course_keys": len(set(keys)),
        "status_counts": dict(sorted(counts.items())),
        "course_description_present": sum(bool(course.get("description")) for course in courses),
        "course_description_missing": sum(not bool(course.get("description")) for course in courses),
        "course_page_parse_review_or_unavailable": sum(course.get("parse_status") != "parsed" for course in courses),
        "catalog_description_parse_status_counts": dict(sorted(Counter(str(course.get("parse_status", "parsed")) for course in courses).items())),
        "material_records": sum(len(row["materials"]) for row in rows),
        "recurrence_eligible_named_resources": sum(item["recurrence_eligible"] for row in rows for item in row["materials"]),
        "generic_catalog_statements": sum(len(row["catalog_statements"]) for row in rows),
        "no_textbook_statements": sum(item["type"] == "no-textbook statement" for row in rows for item in row["catalog_statements"]),
        "term_syllabus_or_bookstore_search_rows": 0,
        "checked_on": checked_on,
        "scope_note": "Only imported Dartmouth undergraduate/graduate ORC course descriptions were scanned. The ORC catalog is not a term schedule. Dartmouth Tuck, Geisel, and Fall-schedule ledgers remain separate.",
        "access_note": "Missing descriptions and pages marked needs-review/source-page-unavailable are labeled source-access-limited. No login-only or external term-material source was accessed.",
        "status_rule": "found means at least one individually named reading/book/resource was present in the ORC description. searched-no-book-evidence means a captured description was scanned without finding an individually named resource; it does not mean the course uses no materials. source-access-limited means the description was missing or its page/parser was flagged for review.",
        "materials_rule": "No-textbook, unnamed reading, syllabus/access, author-only, and generic course-topic statements are kept as catalog_statements, never as books or recurrence candidates. Possible/example and related works are non-recurrence materials.",
    }


def read_catalog(path: Path = INPUT) -> list[dict[str, Any]]:
    with lzma.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)["courses"]


def write_snapshot(out_dir: Path, ledger: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    compressed = lzma.compress((json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), preset=6)
    digest = hashlib.sha256(compressed).hexdigest()
    (out_dir / "materials-ledger.json.xz").write_bytes(compressed)
    manifest["files"] = [{"file": "materials-ledger.json.xz", "records": len(ledger["courses"]),
                          "compressed_bytes": len(compressed), "compressed_sha256": digest}]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(ledger['courses'])} Dartmouth ORC materials rows to {out_dir}")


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
