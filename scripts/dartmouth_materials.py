#!/usr/bin/env python3
"""Combine Dartmouth's existing public material checks with item-level Fall 2026 records.

The Banner-derived public Courses@Dartmouth Required Materials field is parsed
without treating a blank or a no-textbook statement as a book. Annual ORC
descriptions, term timetable fields, Tuck detail checks, Geisel access gaps, and
the HUM 1/2 public works lists retain their distinct scope.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import lzma
import re
from collections import Counter, defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

try:
    from .course_map import load_course_map
    from .materials_ledger import canonical_isbn
except ImportError:
    from course_map import load_course_map
    from materials_ledger import canonical_isbn

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "expansion" / "dartmouth-materials-2026-27"
CATALOG_YEAR = "2026-27"
FALL_TERM = "Fall 2026"
DARTMOUTH_DATASETS = (
    ("dartmouth-catalog-2026-27", "classified-dartmouth-2026-27"),
    ("dartmouth-fall-2026", "classified-dartmouth-fa26"),
    ("dartmouth-tuck-catalog-2026-27", "classified-dartmouth-tuck-2026-27"),
    ("dartmouth-geisel-md-2026-27", "classified-dartmouth-geisel-md-2026-27"),
)
TIMETABLE_ROOT = "https://courses.dartmouth.edu/"
HUMS_WORKLIST_URL = "https://www.dartmouth.edu/hums1-2/work-lists/"
HUMS_HOME_URL = "https://www.dartmouth.edu/hums1-2/"
GOVT_SYLLABI_URL = "https://govt.dartmouth.edu/undergraduate/courses"

ISBN13_RE = re.compile(r"(?<!\d)97[89](?:[-\s]?\d){10}(?!\d)")
ISBN10_RE = re.compile(r"(?<!\d)(?:\d[-\s]?){9}[\dXx](?!\d)")
NO_BOOK_RE = re.compile(
    r"\b(?:no (?:required )?(?:text ?books?|books?|texts?)|"
    r"no textbooks? required|textbooks? not required|no required books to purchase|"
    r"does not require a textbook|not required to purchase textbooks?)\b", re.I,
)
PLACEHOLDER_RE = re.compile(r"^\s*(?:n/?a|none|tba|tbd|to be announced|to be determined)\s*[.!]*\s*$", re.I)
SECTION_VARIATION_RE = re.compile(r"\bvaries by section\b", re.I)
EQUIPMENT_RE = re.compile(r"\b(?:keyboard|controller|calculator|laptop|equipment|headphones|instrument|software)\b", re.I)
ACCESS_RE = re.compile(r"\b(?:canvas|login|netid|course site|online course site)\b", re.I)
def clean_text(value: str) -> str:
    return " ".join(html.unescape(value or "").replace("\xa0", " ").replace("\u200b", "").split())


def norm_text(value: str) -> str:
    return clean_text(value).casefold()


class FieldText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[dict[str, str]] = []
        self.link: dict[str, Any] | None = None
        self.emphasis_starts: list[int] = []
        self.emphasized: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag in {"br", "p", "li", "tr"}:
            self.parts.append("\n")
        if tag in {"i", "em"}:
            self.emphasis_starts.append(len(self.parts))
        if tag == "a":
            self.link = {"url": values.get("href") or "", "parts": []}

    def handle_data(self, data: str) -> None:
        self.parts.append(data)
        if self.link is not None:
            self.link["parts"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"p", "li", "tr"}:
            self.parts.append("\n")
        if tag in {"i", "em"} and self.emphasis_starts:
            start = self.emphasis_starts.pop()
            self.emphasized.append({"title": clean_text("".join(self.parts[start:])),
                                    "start": sum(len(part) for part in self.parts[:start]),
                                    "end": sum(len(part) for part in self.parts)})
        if tag == "a" and self.link is not None:
            self.links.append({"url": str(self.link["url"]), "title": clean_text("".join(self.link["parts"]))})
            self.link = None


def parse_html_field(raw: str) -> tuple[str, list[dict[str, str]], list[dict[str, str]]]:
    parser = FieldText()
    parser.feed(raw or "")
    text = html.unescape("".join(parser.parts)).replace("\xa0", " ")
    text = text.replace(r"\n", "\n")
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda match: chr(int(match.group(1), 16)), text)
    text = text.replace("|", "\n")
    return text, parser.links, [{"title": item["title"], "start": item["start"], "end": item["end"]}
                                for item in parser.emphasized]


def canonical_isbn_matches(text: str) -> list[tuple[re.Match[str], str]]:
    found: list[tuple[re.Match[str], str]] = []
    for pattern in (ISBN13_RE, ISBN10_RE):
        for match in pattern.finditer(text):
            isbn = canonical_isbn(match.group(0))
            if isbn and all(not (match.start() < old.end() and old.start() < match.end())
                            for old, _ in found):
                found.append((match, isbn))
    return sorted(found, key=lambda item: item[0].start())


def extract_citation(segment: str) -> tuple[str, str]:
    """Extract a title/author only from a recognizable, source-written citation form."""
    value = clean_text(segment)
    bullet = re.search(r"\u2022\s*(?P<title>[^,;.\u2022]{3,140})", value)
    if bullet:
        candidate = clean_text(bullet.group("title")).strip(" .:-")
        if candidate and not re.search(r"\b(?:required|recommended|optional|supplemental)\b", candidate, re.I):
            return candidate, ""

    labeled = re.search(r"\bTitle\s*:\s*(.+?)(?=\s+(?:Author|Publisher|ISBN|Price)\s*:|\s+https?://|$)", value, re.I)
    if labeled:
        author_match = re.search(r"\bAuthor\s*:\s*([^,;]+)", value, re.I)
        return clean_text(labeled.group(1)), clean_text(author_match.group(1)) if author_match else ""

    value = re.sub(r"^\d+[.)]\s*", "", value)
    value = re.sub(r"\bISBN(?:-?13|-?10)?\s*:?\s*.*$", "", value, flags=re.I)
    value = re.sub(r"^(?:required|recommended|optional)\s+textbook\s+for\s+[^,]+,\s*", "", value, flags=re.I)
    value = value.strip(" ,;.:()\u2022-–—")
    possessive = re.match(r"(.{3,70}?)(?:'s|’s|\\u2019s)\s+(?:(?:18|19|20)\d{2}(?:\s+|\\u00a0))?(.{4,180})$", value)
    if possessive:
        return clean_text(possessive.group(2)), clean_text(possessive.group(1))

    title_then_author = re.match(
        r"(?P<title>[A-Z][^.!?]{3,100}[.!?])\s+(?P<author>[A-Z][^.!?]{4,100})\.\s*(?:18|19|20)\d{2}\b",
        value)
    if title_then_author:
        return clean_text(title_then_author.group("title")).rstrip("."), clean_text(title_then_author.group("author"))
    return "", ""


def _resource_record(*, course: dict[str, Any], source: dict[str, Any],
                     title: str, author: str, edition: str, publisher: str,
                     isbn: str, isbn_verbatim: str, raw_excerpt: str,
                     role: str, resource_type: str, recurrence_eligible: bool,
                     checked_on: str, material_url: str = "") -> dict[str, Any]:
    title = clean_text(title).rstrip(" (")
    author = clean_text(author)
    citation = title or ("ISBN-13: " + isbn if isbn else raw_excerpt)
    if title and author:
        citation = f"{title} — {author}"
    if edition or publisher or isbn:
        suffix = [item for item in (edition, publisher, ("ISBN-13: " + isbn if isbn else "")) if item]
        citation += " (" + "; ".join(suffix) + ")"
    material_id = hashlib.sha256((course["course_key"] + "\0" + source["source_url"] + "\0" + citation + "\0" + role).encode()).hexdigest()[:16]
    return {
        "material_id": "DART-F26-MAT-" + material_id,
        "type": resource_type,
        "resource_type": resource_type,
        "resource_title": title,
        "exact_source_title_or_citation": citation,
        "source_title_or_citation": citation,
        "authors": author,
        "edition": edition,
        "publisher": publisher,
        "isbn": isbn,
        "isbn_verbatim": isbn_verbatim,
        "isbn_validation": "checksum-valid" if isbn else ("source-isbn-unvalidated" if isbn_verbatim else "not-provided"),
        "assignment_role": role,
        "assigned_vs_suggested_wording": role,
        "source_title": source["source_title"],
        "source_url": source["source_url"],
        "material_url": material_url,
        "evidence_location": source["evidence_location"],
        "evidence_excerpt": raw_excerpt,
        "evidence_scope": source["scope"],
        "recurrence_eligible": recurrence_eligible,
        "checked_on": checked_on,
    }


def parse_banner_field(course: dict[str, Any], raw: str, *, source_url: str,
                       checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, str]:
    """Parse explicit books/resources from the public Fall 2026 Required Materials field."""
    if not raw or not raw.strip():
        return [], [], "searched-no-public-material", "The public Fall 2026 Required Materials field was empty; this is not a no-material finding."
    text, links, emphasized = parse_html_field(raw)
    flat = clean_text(text)
    source = {"source_title": f"Courses@Dartmouth Fall 2026 course details — {course.get('code', '')}",
              "source_url": source_url, "scope": "Public Fall 2026 Courses@Dartmouth Required Materials field",
              "evidence_location": "Course details > Required Materials"}
    statements: list[dict[str, Any]] = []
    materials: list[dict[str, Any]] = []
    no_book = NO_BOOK_RE.search(flat)
    placeholder = PLACEHOLDER_RE.match(flat)
    varied = SECTION_VARIATION_RE.search(flat)

    def statement(kind: str, evidence: str) -> None:
        statements.append({"type": kind, "evidence_excerpt": evidence, "source_url": source_url,
                           "source_title": source["source_title"], "evidence_location": source["evidence_location"],
                           "evidence_scope": source["scope"], "recurrence_eligible": False,
                           "checked_on": checked_on})

    if no_book:
        statement("no-textbook statement", raw)
    if placeholder:
        statement("materials status placeholder statement", raw)
        return materials, statements, "ambiguous", "Banner Required Materials field contains a placeholder rather than a bibliography."
    if varied:
        statement("section-specific materials statement", raw)
        return materials, statements, "ambiguous", "Banner says the materials vary by section; a course-wide list cannot be inferred."
    if no_book and not re.search(r"\b(?:recommended|optional|assigned|texts? include|readings? include)\b", flat, re.I):
        return materials, statements, "explicit-no-textbook-stated", "The public field explicitly says no required textbooks; other course materials may still be used."
    isbn_matches = canonical_isbn_matches(text)
    emphasized_titles = [clean_text(item["title"]) for item in emphasized]
    emphasized_by_isbn: list[str] = [""] * len(isbn_matches)
    # A title is paired with an ISBN only when the two explicit source sequences
    # are one-to-one. Otherwise retain the ISBN and full field excerpt without
    # guessing which title belongs to which identifier.
    if len(emphasized_titles) == len(isbn_matches):
        emphasized_by_isbn = emphasized_titles
    parsed_item_fields: list[tuple[str, str, str]] = []
    for index, (match, canonical) in enumerate(isbn_matches):
        title = emphasized_by_isbn[index]
        start = isbn_matches[index - 1][0].end() if index else 0
        prefix_text = text[start:match.start()]
        item_prefix = clean_text(re.split(r"\n+|;\s*(?=[A-Z])", prefix_text)[-1])
        author = ""
        title_span = emphasized[index] if title and len(emphasized_titles) == len(isbn_matches) else None
        if title_span:
            # The name directly before an emphasized title is retained only
            # when the whole local prefix has the conventional "Author," form.
            prefix = text[start:title_span["start"]]
            local_prefix = re.split(r"\n+|;\s*(?=[A-Z])|\.\s+(?=[A-Z])", prefix)[-1].strip(" ,;:")
            author_match = re.fullmatch(r"(.{2,100})", local_prefix)
            if author_match and not re.search(r"\b(?:price|list price|isbn|textbook)\b", local_prefix, re.I):
                author = clean_text(author_match.group(1))
        if not title:
            title, author = extract_citation(item_prefix)
        if not title:
            title, author = extract_citation(prefix_text)
        if not title:
            next_start = isbn_matches[index + 1][0].start() if index + 1 < len(isbn_matches) else len(text)
            title, author = extract_citation(text[match.end():next_start])
        variant = index > 0 and bool(re.fullmatch(r"\s*\(\d+(?:st|nd|rd|th)\)\s*/?\s*", prefix_text, re.I))
        if variant and parsed_item_fields:
            prior_title, prior_author, prior_role = parsed_item_fields[-1]
            title = prior_title
            author = prior_author
        next_start = isbn_matches[index + 1][0].start() if index + 1 < len(isbn_matches) else len(text)
        suffix = text[match.end():next_start]
        edition_match = re.search(
            r"\b(?:(?:\d+|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)"
            r"(?:st|nd|rd|th)?\s+(?:edition|ed\.?))\b", item_prefix, re.I)
        edition = clean_text(edition_match.group(0)) if edition_match else ""
        if not edition:
            edition_marker = re.match(r"\s*\((\d+(?:st|nd|rd|th))\)", suffix, re.I)
            if edition_marker:
                edition = edition_marker.group(1) + " edition (source ISBN notation)"
        publisher_match = re.search(r"\bPublisher\s*:\s*([^\n.;]+)", item_prefix, re.I)
        publisher = clean_text(publisher_match.group(1)) if publisher_match else ""
        role_match = re.search(r"\b(recommended|optional|required|assigned|suggested)\b", item_prefix, re.I)
        role = role_match.group(1).casefold() if role_match else (
            parsed_item_fields[-1][2] if variant and parsed_item_fields else
            "not stated in item text; Banner field is Required Materials")
        if (not role_match and not variant and
                re.search(r"\bFor\s+[A-Z&]{2,8}\s*[\w.]+,\s*required\b", text[:match.start()], re.I) and
                not re.search(r"\bSupplemental\s*\(\s*recommended", text[:match.start()], re.I)):
            role = "required by the source’s preceding materials-section heading"
        parsed_item_fields.append((title, author, role))
        materials.append(_resource_record(
            course=course, source=source, title=title, author=author, edition=edition,
            publisher=publisher, isbn=canonical, isbn_verbatim=match.group(0),
            raw_excerpt=raw, role=role or "not stated in item text; Banner Required Materials field",
            resource_type="textbook or named reading", recurrence_eligible=True,
            checked_on=checked_on,
            material_url=next((link["url"] for link in links if link.get("url")), ""),
        ))

    if isbn_matches:
        statement("raw Required Materials field statement", raw)
        deduplicated: list[dict[str, Any]] = []
        for material in materials:
            isbn = material.get("isbn", "")
            title_norm = norm_text(material.get("resource_title", ""))
            duplicate_index = next((i for i, prior in enumerate(deduplicated)
                                    if isbn and prior.get("isbn") == isbn
                                    and prior.get("assignment_role") == material.get("assignment_role")
                                    and (not title_norm or not norm_text(prior.get("resource_title", ""))
                                         or norm_text(prior.get("resource_title", "")) == title_norm)), None)
            if duplicate_index is not None:
                prior = deduplicated[duplicate_index]
                if not norm_text(prior.get("resource_title", "")) and title_norm:
                    deduplicated[duplicate_index] = material
                continue
            deduplicated.append(material)
        materials = deduplicated
        return materials, statements, "found", "Named ISBN-bearing material records were parsed from the public Fall 2026 field; exact field text is preserved."

    # A few public field entries contain explicit named citations without ISBNs.
    italic_titles = emphasized_titles
    if italic_titles:
        for title in dict.fromkeys(italic_titles):
            if not title or NO_BOOK_RE.search(title):
                continue
            materials.append(_resource_record(
                course=course, source=source, title=title, author="", edition="", publisher="",
                isbn="", isbn_verbatim="", raw_excerpt=raw,
                role="not stated in item text; named in Banner Required Materials field",
                resource_type="named course material", recurrence_eligible=True, checked_on=checked_on,
                material_url=next((link["url"] for link in links if link.get("url")), "")))

    # Explicit title labels and emphasized works are safe to capture without
    # ISBNs; unstructured prose remains a non-resource evidence statement.
    candidates: list[tuple[str, str, str, str]] = []
    title_label = re.search(r"\bTitle\s*:\s*(.+?)(?=\s+(?:Author|Publisher|ISBN|Price)\s*:|\s+https?://|$)", flat, re.I)
    if title_label:
        title = clean_text(title_label.group(1))
        publisher_match = re.search(r"\bPublisher\s*:\s*([^\n<]+)", flat, re.I)
        publisher = clean_text(publisher_match.group(1)) if publisher_match else ""
        author_match = re.search(r"\bAuthor\s*:\s*([^\n<]+)", flat, re.I)
        author = clean_text(author_match.group(1)) if author_match else ""
        candidates.append((title, author, "", publisher))
    if not italic_titles:
        url_resource = re.search(r"(?P<title>OpenStax\s+[A-Z][^\n]+?)\s+(?P<url>https?://\S+)", flat, re.I)
        if url_resource:
            candidates.append((clean_text(url_resource.group("title")), "", "", ""))
    for title, author, edition, publisher in candidates:
        if not title or norm_text(title) in {"n/a", "tba", "tbd", "none", "varies by section"}:
            continue
        role_match = re.search(r"\b(recommended|optional|required|assigned|suggested)\b", flat, re.I)
        role = role_match.group(1).casefold() if role_match else "not stated in item text; Banner Required Materials field"
        materials.append(_resource_record(
            course=course, source=source, title=title, author=author, edition=edition,
            publisher=publisher, isbn="", isbn_verbatim="", raw_excerpt=raw,
            role=role, resource_type="named course material", recurrence_eligible=True,
            checked_on=checked_on, material_url=next((link["url"] for link in links if link.get("url")), "")))

    # Equipment/software items can be important procurement facts but do not
    # enter book/resource recurrence unless the source names a learning resource.
    if not materials and EQUIPMENT_RE.search(flat) and re.search(r"\b(?:recommended model|calculator|controller|software)\b", flat, re.I):
        statement("named equipment or software statement", raw)
        return materials, statements, "found", "The public Required Materials field identifies a specific course equipment/tool item; it is not a book citation."

    if materials:
        statement("raw Required Materials field statement", raw)
        return materials, statements, "found", "Individually named items were captured from the public Fall 2026 Required Materials field."
    if ACCESS_RE.search(flat):
        statement("course material access statement", raw)
        return materials, statements, "source-access-limited", "The field points to Canvas/course-site materials without exposing item-level citations here."
    statement("unparsed Required Materials field", raw)
    return materials, statements, "searched-no-book-evidence", "The public field was nonempty but no individually named resource could be safely parsed."


def parse_hums_worklists(capture_path: Path, *, checked_on: str) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    materials_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    statements_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for course_list in capture.get("course_lists", []):
        key = course_list["course_key"]
        term = course_list["term"]
        for item in course_list.get("materials", []):
            title = str(item.get("title") or "")
            author = str(item.get("author") or "")
            isbn_text = str(item.get("isbn_verbatim") or "")
            isbn = canonical_isbn(isbn_text) if isbn_text else ""
            source = {"source_title": "Dartmouth Humanities 1 & 2 Fall/Winter 2026-27 work list",
                      "source_url": HUMS_WORKLIST_URL,
                      "scope": "Official public Global Humanities term-specific list of works taught"}
            note = str(item.get("bibliographic_note") or "")
            citation = title
            if author:
                citation = f"{title} — {author}"
            if note or isbn:
                details = [value for value in (note, ("ISBN-13: " + isbn if isbn else "")) if value]
                citation += " (" + "; ".join(details) + ")"
            material_id = hashlib.sha256((key + "\0" + title + "\0" + isbn + "\0" + term).encode()).hexdigest()[:16]
            materials_by_key[key].append({
                "material_id": "DART-HUM-" + material_id,
                "type": str(item.get("type") or "named course work"),
                "resource_type": str(item.get("type") or "named course work"),
                "resource_title": title,
                "exact_source_title_or_citation": citation,
                "source_title_or_citation": citation,
                "authors": author,
                "edition": note,
                "isbn": isbn,
                "isbn_verbatim": isbn_text,
                "isbn_validation": "checksum-valid" if isbn else ("source-isbn-unvalidated" if isbn_text else "not-provided"),
                "assignment_role": "not specified at item level",
                "assigned_vs_suggested_wording": "The official list labels this as a work taught in the Global Humanities sequence; it does not distinguish required from optional items.",
                "source_title": source["source_title"],
                "source_url": HUMS_WORKLIST_URL,
                "evidence_location": f"{term} reading list; {item.get('source_location', '')}",
                "evidence_excerpt": item.get("evidence_excerpt", ""),
                "evidence_scope": source["scope"],
                "term": term,
                "recurrence_eligible": True,
                "checked_on": checked_on,
            })
        for statement in course_list.get("catalog_statements", []):
            statements_by_key[key].append({
                **statement,
                "source_title": "Dartmouth Humanities 1 & 2 Fall/Winter 2026-27 work list",
                "source_url": HUMS_WORKLIST_URL,
                "checked_on": checked_on,
            })
    return materials_by_key, statements_by_key


def parse_cs10_source_materials(capture_path: Path, *, checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    course = {"course_key": capture["course_key"], "code": capture["course_code"]}
    source = {
        "source_title": capture["source_title"],
        "source_url": capture["source_url"],
        "scope": f"Official public COSC 10 {capture.get('term', 'Fall 2026')} course page; source-material section only",
        "evidence_location": capture["source_location"],
    }
    materials = [_resource_record(
        course=course, source=source, title=str(item["resource_title"]),
        author=str(item.get("authors") or ""), edition="", publisher="", isbn="",
        isbn_verbatim="", raw_excerpt=str(item["evidence_excerpt"]),
        role=str(item["assignment_role"]), resource_type=str(item["resource_type"]),
        recurrence_eligible=bool(item.get("recurrence_eligible")), checked_on=checked_on,
        material_url=str(item.get("material_url") or ""),
    ) for item in capture.get("materials", [])]
    for item in materials:
        item["term"] = capture.get("term", "Fall 2026")
    statements = [{
        **item,
        "source_title": capture["source_title"],
        "source_url": capture["source_url"],
        "evidence_location": capture["source_location"],
        "evidence_scope": source["scope"],
        "checked_on": checked_on,
    } for item in capture.get("non_resource_mentions", [])]
    return materials, statements


def load_payload(path: Path) -> dict[str, Any]:
    return json.loads(lzma.decompress(path.read_bytes()))


def build_ledger(root: Path, *, checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    course_rows = load_course_map(root, datasets=DARTMOUTH_DATASETS)
    courses = {str(row["course_key"]): row for row in course_rows
               if norm_text(str(row.get("institution") or "")) == "dartmouth college"}
    source_specs = [
        ("dartmouth-orc-materials-2026-27", "materials-ledger.json.xz", "annual ORC description review"),
        ("dartmouth-fall-2026", "materials-ledger.json.xz", "Fall 2026 public Required Materials field"),
        ("dartmouth-tuck-catalog-2026-27", "materials-ledger.json.xz", "public Tuck course detail check"),
        ("dartmouth-geisel-md-2026-27", "materials-ledger.json.xz", "public Geisel curriculum and course access check"),
    ]
    source_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    source_counts: dict[str, Any] = {}
    for folder_name, filename, label in source_specs:
        folder = root / folder_name
        if not (folder / filename).exists():
            continue
        payload = load_payload(folder / filename)
        rows = payload.get("materials", payload.get("courses", []))
        source_counts[label] = {"rows": len(rows), "folder": folder_name, "file": filename}
        for row in rows:
            if row.get("course_key"):
                source_rows[str(row["course_key"])].append({**row, "_source_label": label,
                                                             "_source_file": f"{folder_name}/{filename}"})

    hums_materials, hums_statements = parse_hums_worklists(
        root / "dartmouth-materials-2026-27" / "hums1-2-reading-list-capture.json", checked_on=checked_on)
    cs10_materials, cs10_statements = parse_cs10_source_materials(
        root / "dartmouth-materials-2026-27" / "cosc10-source-material-capture.json", checked_on=checked_on)
    rows_out = []
    total_banner_items = 0
    banner_rows_with_named_items = 0
    banner_blank_fields = 0
    banner_status_counts: Counter[str] = Counter()
    orc_named_keys = set()
    public_term_keys = set()
    govt_keys = set()
    cs10_keys = {"dartmouth:cosc 10"}
    for course_key, course in sorted(courses.items()):
        current_sources = source_rows.get(course_key, [])
        materials: list[dict[str, Any]] = list(hums_materials.get(course_key, []))
        statements: list[dict[str, Any]] = list(hums_statements.get(course_key, []))
        if course_key in cs10_keys:
            materials.extend(cs10_materials)
            statements.extend(cs10_statements)
        sources_checked: list[dict[str, Any]] = []
        evidence_rows: list[dict[str, Any]] = []
        statuses: list[str] = []
        has_orc = False
        has_timetable = False
        has_tuck = False
        has_geisel = False

        for source_row in current_sources:
            label = source_row["_source_label"]
            statuses.append(str(source_row.get("status") or "not-researched"))
            source_url = str(source_row.get("source_url") or source_row.get("catalog_description_source_url") or "")
            if label == "annual ORC description review":
                has_orc = True
                if source_row.get("materials"):
                    orc_named_keys.add(course_key)
                urls = source_row.get("catalog_description_source_urls") or ([source_url] if source_url else [])
                sources_checked.extend({"source_url": url, "scope": label,
                                        "result": source_row.get("status", "not stated")} for url in urls if url)
                evidence_rows.append({"source_record": source_row["_source_file"],
                                      "catalog_description_parse_status": source_row.get("catalog_description_parse_status"),
                                      "status": source_row.get("status"),
                                      "status_note": source_row.get("status_note", ""),
                                      "materials_previously_saved": len(source_row.get("materials", [])),
                                      "catalog_statements": source_row.get("catalog_statements", [])})
                # Existing ORC resources already have their own dedicated ledger.
            elif label == "Fall 2026 public Required Materials field":
                has_timetable = True
                public_term_keys.add(course_key)
                raw_materials = source_row.get("materials") or []
                raw_text = ""
                if raw_materials:
                    raw_text = str(raw_materials[0].get("evidence_excerpt") or "")
                parsed, field_statements, field_status, field_note = parse_banner_field(
                    course, raw_text, source_url=source_url, checked_on=checked_on)
                banner_status_counts[field_status] += 1
                if not raw_text:
                    banner_blank_fields += 1
                if parsed:
                    banner_rows_with_named_items += 1
                total_banner_items += len(parsed)
                materials.extend(parsed)
                statements.extend(field_statements)
                statuses.append(field_status)
                sources_checked.append({"source_url": source_url or TIMETABLE_ROOT,
                                        "scope": "Fall 2026 public timetable Required Materials field",
                                        "term": FALL_TERM, "term_code": source_row.get("term_code", "202609"),
                                        "result": field_status, "status_note": field_note})
                evidence_rows.append({"source_record": source_row["_source_file"],
                                      "term": FALL_TERM, "code": source_row.get("course_code", ""),
                                      "field_status": field_status, "field_evidence_excerpt": raw_text,
                                      "field_note": field_note, "catalog_identity_match_status": source_row.get("catalog_identity_match_status", "")})
            elif label == "public Tuck course detail check":
                has_tuck = True
                sources_checked.append({"source_url": source_url, "scope": label,
                                        "result": source_row.get("status", "not stated")})
                evidence_rows.append({"source_record": source_row["_source_file"], "status": source_row.get("status"),
                                      "status_note": source_row.get("status_note", ""),
                                      "public_course_detail_status": source_row.get("public_course_detail_status", "")})
            elif label == "public Geisel curriculum and course access check":
                has_geisel = True
                sources_checked.append({"source_url": source_url, "scope": label,
                                        "result": source_row.get("status", "source-access-limited")})
                evidence_rows.append({"source_record": source_row["_source_file"], "status": source_row.get("status"),
                                      "status_note": source_row.get("status_note", ""),
                                      "materials_scope": source_row.get("materials_scope", "")})

        code = clean_text(str(course.get("code") or ""))
        if code.split(" ", 1)[0].upper() in {"GOVT", "GOV"}:
            govt_keys.add(course_key)
            sources_checked.append({"source_url": GOVT_SYLLABI_URL, "scope": "Department of Government course syllabi",
                                    "result": "source-access-limited",
                                    "status_note": "The department states its course syllabi require a Dartmouth NetID."})
            evidence_rows.append({"source_url": GOVT_SYLLABI_URL, "source_location": "Course Syllabi section",
                                  "evidence_excerpt": "Our course syllabi can be accessed by logging in with your Dartmouth NetID.",
                                  "status": "source-access-limited"})

        if course_key in hums_materials:
            sources_checked.extend([
                {"source_url": HUMS_HOME_URL, "scope": "Official Humanities sequence term/course mapping",
                 "result": "term-to-course mapping checked"},
                {"source_url": HUMS_WORKLIST_URL, "scope": "Public term-specific Humanities work list",
                 "result": "named works captured"},
            ])
            evidence_rows.append({"source_url": HUMS_HOME_URL, "source_location": "Web-reader line 9",
                                  "evidence_excerpt": "The theme of HUM 1 (Fall 2026) is ‘Intelligent Lives’ and of HUM 2 (Winter 2027) is ‘The Arts of Care’.",
                                  "term": "Fall 2026" if course_key == "dartmouth:hum 1" else "Winter 2027"})
            statuses.append("found")

        if course_key in cs10_keys:
            source_url = "https://www.cs.dartmouth.edu/~devin/courses/cs10/00_course/about/"
            sources_checked.append({"source_url": source_url, "scope": "Public COSC 10 course page source-material section",
                                    "result": "found", "source_location": "Source material for the course section"})
            evidence_rows.append({
                "source_url": source_url,
                "source_location": "Source material for the course; lines 156–161",
                "evidence_excerpt": "The Python 3 documentation is the reference for the language and its standard library, and the documentation of libraries such as Lark and NetworkX is cited where they are used.",
                "named_resource_count": len(cs10_materials),
                "non_resource_mention_count": len(cs10_statements),
            })
            statuses.append("found")

        # Status describes the best course-specific material evidence; the per-source
        # statuses and limitations remain separately recorded above.
        if materials or (course_key in orc_named_keys):
            status = "found"
        elif "ambiguous" in statuses:
            status = "ambiguous"
        elif "source-access-limited" in statuses:
            status = "source-access-limited"
        elif "explicit-no-textbook-stated" in statuses:
            status = "explicit-no-textbook-stated"
        elif "searched-no-public-material" in statuses:
            status = "searched-no-public-material"
        elif "searched-no-book-evidence" in statuses:
            status = "searched-no-book-evidence"
        else:
            status = "not-researched"

        source_urls = list(dict.fromkeys(source.get("source_url", "") for source in sources_checked if source.get("source_url")))
        notes = []
        if has_orc:
            notes.append("Annual ORC description scanned; this does not prove the term-specific syllabus uses the same readings.")
        if has_timetable:
            notes.append("Fall 2026 Required Materials is a public Banner text field; blank or placeholder content is not evidence that no course materials exist.")
        if has_tuck:
            notes.append("Public Tuck detail pages were checked; material coverage is limited to those public details.")
        if has_geisel:
            notes.append("The public MD matrix has course identifiers, while OASIS course-detail/reading pages were not publicly available in this check.")
        if course_key in cs10_keys:
            notes.append("The public COSC 10 course page explicitly names course-note sources and documentation; the earlier course-note lineage mention has no stable title or link and is excluded from recurrence grouping.")
        if not materials and not any(row.get("status") == "found" for row in current_sources):
            notes.append("No individually named source was found in the sources checked; the course may use materials outside those sources.")

        rows_out.append({
            "course_key": course_key,
            "institution": "Dartmouth College",
            "course_code": code,
            "course_title": course.get("title", ""),
            "catalog_department": course.get("catalog_department", ""),
            "catalog_year": CATALOG_YEAR,
            "status": status,
            "actual_materials_search_status": status,
            "materials": materials,
            "catalog_statements": statements,
            "sources_checked": sources_checked,
            "source_evidence_rows": evidence_rows,
            "course_specific_material_search_note": " ".join(notes),
            "gaps": notes,
            "checked_on": checked_on,
        })

    worklist_materials = sum(len(value) for value in hums_materials.values())
    manifest = {
        "institution": "Dartmouth College",
        "catalog_year": CATALOG_YEAR,
        "checked_on": checked_on,
        "course_identity_rows": len(rows_out),
        "source_scope": "Dartmouth ORC annual descriptions, Fall 2026 public timetable Required Materials field, Tuck public course-detail pages, Geisel public curriculum matrix/access checks, public Humanities 1/2 term reading lists, and the public COSC 10 course page.",
        "institutional_material_source_checks": [
            {
                "source_title": "Dartmouth Teaching Resources — Textbooks and Course Materials",
                "source_url": "https://sites.dartmouth.edu/teachingresources/2026/02/11/textbooks-and-course-materials/",
                "scope": "Institution-level policy context only; not a per-course resource search.",
                "evidence_excerpt": "Arts & Sciences, Guarini, and Thayer faculty must enter required or recommended textbook information in Banner.",
                "additional_evidence_excerpt": "With no official Dartmouth bookstore, you may wish to work with a local supplier to make course books locally available to students.",
                "checked_on": checked_on,
            },
            {
                "source_title": "Dartmouth Textbook Tool guide",
                "source_url": "https://www.dartmouth.edu/reg/docs/textbook_tool.pdf",
                "scope": "Banner field behavior and faculty data-entry guidance; not a per-course resource search.",
                "checked_on": checked_on,
            },
            {
                "source_title": "Dartmouth Libraries — Faculty Teaching Support",
                "source_url": "https://www.library.dartmouth.edu/use-library-resources-teaching",
                "scope": "Institution-level course reserves and open educational resources context; no course-specific reserve lookup was run for this ledger.",
                "evidence_excerpt": "Request physical materials to be checked out or digitization of course materials to be placed online in your Canvas course.",
                "checked_on": checked_on,
            },
        ],
        "source_counts": source_counts,
        "course_keys_with_orc_named_materials_in_existing_ledger": len(orc_named_keys),
        "fall_2026_timetable_course_keys": len(public_term_keys),
        "fall_2026_banner_field_blank_count": banner_blank_fields,
        "fall_2026_banner_field_named_material_course_count": banner_rows_with_named_items,
        "fall_2026_banner_parsed_material_records": total_banner_items,
        "fall_2026_banner_status_counts": dict(sorted(banner_status_counts.items())),
        "course_keys_with_tuck_public_detail_checks": sum(any(x.get("_source_label") == "public Tuck course detail check" for x in source_rows.get(key, [])) for key in courses),
        "course_keys_with_geisel_access_checks": sum(any(x.get("_source_label") == "public Geisel curriculum and course access check" for x in source_rows.get(key, [])) for key in courses),
        "course_keys_with_public_hums_work_lists": len(hums_materials),
        "public_hums_named_work_records": worklist_materials,
        "public_cosc10_course_page_material_records": len(cs10_materials),
        "public_cosc10_course_page_non_resource_source_mentions": len(cs10_statements),
        "public_cosc10_course_page_checked_course_keys": len(cs10_keys),
        "government_course_syllabi_login_limit_course_keys": len(govt_keys),
        "status_counts": dict(sorted(Counter(row["status"] for row in rows_out).items())),
        "evidence_scope_notes": [
            "Dartmouth’s official teaching guidance says Arts & Sciences, Guarini, and Thayer instructors enter required/recommended textbook details in Banner. The current public timetable field is term-specific.",
            "The Fall 2026 timetable publishes only that term in this snapshot; it is not a complete year-long materials audit for every ORC course.",
            "No official Dartmouth bookstore exists; public Banner Required Materials data is the course-adoption source for Arts & Sciences, Guarini, and Thayer.",
            "Tuck’s course catalog details and Geisel’s public curriculum matrix are separate from Arts & Sciences Banner data. Geisel course detail/OASIS reading pages were access-limited.",
            "The COSC 10 course-page source-material section is a bounded departmental example, not a comprehensive scan of faculty course sites.",
            "No books were downloaded. Named materials were not inferred from course titles.",
        ],
        "files": [],
    }
    payload = {"institution": "Dartmouth College", "catalog_year": CATALOG_YEAR, "materials": rows_out}
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    out_dir = root / "dartmouth-materials-2026-27"
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / "materials-ledger.json.xz"
    archive.write_bytes(compressed)
    manifest["files"] = [{"file": archive.name, "collection": "materials", "records": len(rows_out),
                          "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "expansion")
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        _, manifest = build_ledger(args.root, checked_on=args.checked_on)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
