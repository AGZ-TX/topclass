#!/usr/bin/env python3
"""Capture public Fall 2026 coursebook adoptions from Princeton's official eCampus.

The eCampus pages are public through Princeton's official online bookstore. This
script reads the public course selector and the linked course result cards; it
does not sign in, shop, or buy books. It writes a per-course evidence ledger and
keeps the bookstore's Fall 2026 scope distinct from annual catalog entries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

try:
    from .course_map import load_course_map
    from .materials_ledger import canonical_isbn
except ImportError:
    from course_map import load_course_map
    from materials_ledger import canonical_isbn

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "expansion" / "princeton-materials-2026-27"
DISCOVERY_PATH = OUT_DIR / "ecampus-fall-2026-selector.json"
BOOKSTORE = "https://princeton.ecampus.com"
COURSE_SELECTOR_URL = BOOKSTORE + "/shop-by-course"
COURSE_OPTIONS_URL = BOOKSTORE + "/include/get-course-levels-options"
COURSE_LIST_URL = BOOKSTORE + "/course-list"
PROVIDER_EVIDENCE_URL = "https://canvas.princeton.edu/course-materials"
SYLLABUS_LIBRARY_URL = "https://canvas.princeton.edu/news/princetons-new-syllabus-library"
TERM_ID = "149803"
TERM_LABEL = "Fall 2026"
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
              "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36")
MAX_RESPONSE_BYTES = 20_000_000
COURSE_DATASETS = (
    ("princeton-cs-fall-2026", "classified-princeton-cs-fa26"),
    ("princeton-ua-catalog-2026-27", "classified-princeton-ua-2026-27"),
    ("princeton-graduate-catalog-2026-27", "classified-princeton-grad-2026-27"),
)


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def normalized_text(value: str) -> str:
    return clean_text(value).casefold()


def normalized_code(value: str) -> str:
    raw = clean_text(value).replace(" ", "").upper()
    match = re.fullmatch(r"([A-Z&]{2,8})([0-9][A-Z0-9.]*)", raw)
    if not match:
        return raw.casefold()
    subject, number = match.groups()
    if "." not in number:
        number = re.sub(r"^0+(?=\d)", "", number)
    return f"{subject} {number}".casefold()


class SelectorTerms(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.select_id = ""
        self.option_value = ""
        self.option_text: list[str] = []
        self.options: dict[str, list[tuple[str, str]]] = defaultdict(list)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "select":
            self.select_id = values.get("id") or ""
        elif tag == "option" and self.select_id:
            self.option_value = values.get("value") or ""
            self.option_text = []

    def handle_data(self, data: str) -> None:
        if self.option_value:
            self.option_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self.option_value:
            self.options[self.select_id].append((self.option_value, clean_text("".join(self.option_text))))
            self.option_value, self.option_text = "", []
        elif tag == "select":
            self.select_id = ""


class EcampusResultsParser(HTMLParser):
    """Parse the official bookstore's course cards and individual adopted books."""

    VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, set[str], str]] = []
        self.course: dict[str, Any] | None = None
        self.book: dict[str, Any] | None = None
        self.courses: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        target = ""
        if tag == "div" and "course-wrapper" in classes:
            selection_id = (values.get("id") or "").removeprefix("course-wrapper-")
            self.course = {"selection_id": selection_id, "code_parts": [], "section_parts": [],
                           "term_parts": [], "name_parts": [], "instructor_parts": [], "books": []}
        elif self.course is not None and tag == "div" and "course-book" in classes:
            item_id = (values.get("id") or "").removeprefix("course-book-wrapper-")
            self.book = {"bookstore_item_id": item_id, "role_parts": [], "title_parts": [],
                         "author_parts": [], "isbn_parts": [], "edition_parts": [],
                         "publisher_parts": [], "copyright_parts": []}

        if self.course is not None:
            if tag == "span" and "levels1-2" in classes:
                target = "course_code"
            elif tag == "span" and "levels3-4" in classes:
                target = "section"
            elif tag == "span" and "semester" in classes:
                target = "term"
            elif tag == "div" and "course-name-inst" in classes:
                target = "course_title"
            elif tag == "span" and "course-inst" in classes:
                target = "instructors"

        if self.book is not None:
            if tag == "div" and "importance" in classes:
                target = "role"
            elif tag == "h3":
                target = "title"
            elif tag == "div" and "author" in classes:
                target = "authors"
            elif tag == "div" and "isbn" in classes:
                target = "isbn"
            elif tag == "div" and "edition" in classes:
                target = "edition"
            elif tag == "div" and "publisher" in classes:
                target = "publisher"
            elif tag == "div" and "cl-copyright" in classes:
                target = "copyright"

        if tag not in self.VOID_TAGS:
            self.stack.append((tag, classes, target))

    def handle_data(self, data: str) -> None:
        if self.course is not None:
            course_targets = [target for _, _, target in self.stack if target in {
                "course_code", "section", "term", "course_title", "instructors"}]
            for target in course_targets:
                if target == "course_title" and "instructors" in course_targets:
                    continue
                key = {"course_code": "code_parts", "section": "section_parts", "term": "term_parts",
                       "course_title": "name_parts", "instructors": "instructor_parts"}[target]
                self.course[key].append(data)
        if self.book is not None:
            book_targets = [target for _, _, target in self.stack if target in {
                "role", "title", "authors", "isbn", "edition", "publisher", "copyright"}]
            if book_targets:
                target = book_targets[-1]
                key = {"role": "role_parts", "title": "title_parts", "authors": "author_parts",
                       "isbn": "isbn_parts", "edition": "edition_parts", "publisher": "publisher_parts",
                       "copyright": "copyright_parts"}[target]
                self.book[key].append(data)

    def handle_endtag(self, tag: str) -> None:
        match_index = next((index for index in range(len(self.stack) - 1, -1, -1)
                            if self.stack[index][0] == tag), None)
        if match_index is None:
            return
        popped = self.stack[match_index:]
        del self.stack[match_index:]
        for element_tag, classes, _ in reversed(popped):
            if self.book is not None and element_tag == "div" and "course-book" in classes:
                self._finish_book()
            if self.course is not None and element_tag == "div" and "course-wrapper" in classes:
                self._finish_course()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def _finish_book(self) -> None:
        if self.course is not None and self.book is not None:
            row = dict(self.book)
            for raw, parts in (("role", "role_parts"), ("title", "title_parts"), ("authors", "author_parts"),
                               ("isbn", "isbn_parts"), ("edition", "edition_parts"),
                               ("publisher", "publisher_parts"), ("copyright", "copyright_parts")):
                row[raw] = clean_text("".join(row.pop(parts)))
            self.course["books"].append(row)
        self.book = None

    def _finish_course(self) -> None:
        if self.course is not None:
            row = dict(self.course)
            row["code"] = clean_text("".join(row.pop("code_parts")))
            row["section"] = clean_text("".join(row.pop("section_parts")))
            row["term"] = clean_text("".join(row.pop("term_parts")))
            row["instructors"] = re.sub(r"^[-–—]\s*", "", clean_text("".join(row.pop("instructor_parts"))))
            full_name = clean_text("".join(row.pop("name_parts")))
            display_name = full_name
            if row["instructors"] and full_name.endswith(row["instructors"]):
                display_name = clean_text(full_name[:-len(row["instructors"])])
                display_name = re.sub(r"\s*[-–—]\s*$", "", display_name)
            row["course_title_as_displayed_raw"] = full_name
            row["course_title_as_displayed"] = display_name
            row["code_key"] = normalized_code(row["code"])
            self.courses.append(row)
        self.course = None
        self.book = None


def parse_course_list_html(html_text: str) -> list[dict[str, Any]]:
    parser = EcampusResultsParser()
    parser.feed(html_text)
    if parser.course is not None:
        parser._finish_course()
    return parser.courses


def canonical_resource(item: dict[str, Any], *, course_key: str, course_code: str,
                       course_title: str, checked_on: str) -> dict[str, Any] | None:
    title = clean_text(item.get("title", ""))
    if not title:
        return None
    author = clean_text(item.get("authors", ""))
    edition = re.sub(r"^EDITION\s*:\s*", "", clean_text(item.get("edition", "")), flags=re.I)
    publisher = re.sub(r"^PUBLISHER\s*:\s*", "", clean_text(item.get("publisher", "")), flags=re.I)
    copyright = re.sub(r"^COPYRIGHT\s*:\s*", "", clean_text(item.get("copyright", "")), flags=re.I)
    isbn_display = clean_text(item.get("isbn", ""))
    raw_isbn = re.sub(r"^ISBN(?:-?13|-?10)?\s*:\s*", "", isbn_display, flags=re.I).strip()
    canonical = canonical_isbn(raw_isbn)
    role_text = clean_text(item.get("role", ""))
    role = role_text.casefold()
    if "required" in role:
        assignment = "required"
    elif "recommend" in role or "suggest" in role:
        assignment = "recommended"
    elif "optional" in role:
        assignment = "optional"
    else:
        assignment = "not stated by eCampus card"

    details = [f"Title: {title}"]
    if author:
        details.append(f"Author: {author}")
    if edition:
        details.append(f"Edition: {edition}")
    if publisher:
        details.append(f"Publisher: {publisher}")
    if isbn_display:
        details.append(isbn_display)
    if copyright:
        details.append(f"Copyright: {copyright}")
    excerpt = f"{role_text or 'Coursebook card'}; " + "; ".join(details)
    identifier = hashlib.sha256((course_key + "\0" + canonical + "\0" + title + "\0" + role_text).encode()).hexdigest()[:16]
    citation = title
    if author:
        citation += f" — {author}"
    bibliographic = []
    if edition:
        bibliographic.append(edition)
    if publisher:
        bibliographic.append(publisher)
    if canonical:
        bibliographic.append("ISBN-13: " + canonical)
    if bibliographic:
        citation += " (" + "; ".join(bibliographic) + ")"

    return {
        "material_id": "PRIN-EC-F26-" + identifier,
        "type": "coursebook adoption",
        "resource_type": "book or digital coursebook",
        "resource_title": title,
        "exact_source_title_or_citation": citation,
        "source_title_or_citation": citation,
        "authors": author,
        "edition": edition,
        "publisher": publisher,
        "copyright": copyright,
        "isbn": canonical or raw_isbn,
        "isbn_validation": "checksum-valid" if canonical else ("source-isbn-unvalidated" if raw_isbn else "not-provided"),
        "assignment_role": assignment,
        "assigned_vs_suggested_wording": role_text or "No item-level role shown on this eCampus card.",
        "source_title": "Princeton University Official Bookstore (eCampus)",
        "source_url": "",
        "evidence_location": f"Fall 2026 course result {course_code} {item.get('section', '')} > coursebook {item.get('bookstore_item_id', '')}",
        "evidence_excerpt": excerpt,
        "evidence_scope": "Official bookstore adoption card for this Fall 2026 section; the list is not a complete reading list.",
        "course_key": course_key,
        "course_code": course_code,
        "course_title": course_title,
        "course_section_id": item.get("course_selection_id", ""),
        "course_section": item.get("section", ""),
        "term": TERM_LABEL,
        "term_id": TERM_ID,
        "recurrence_eligible": bool(title),
        "checked_on": checked_on,
    }


def code_index(course_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    mapping: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in course_rows:
        code = normalized_code(str(row.get("code") or ""))
        if code:
            mapping[code].append(row)
        aliases = row.get("crosslisted_codes") or []
        if isinstance(aliases, list):
            for alias in aliases:
                alias_code = normalized_code(str(alias))
                if alias_code and row not in mapping[alias_code]:
                    mapping[alias_code].append(row)
    return mapping


def resolve_identity(code_key: str, title: str, mapping: dict[str, list[dict[str, Any]]]) -> tuple[str, str, list[dict[str, Any]]]:
    candidates = mapping.get(code_key, [])
    unique: dict[str, dict[str, Any]] = {str(row["course_key"]): row for row in candidates}
    candidates = list(unique.values())
    if len(candidates) == 1:
        return candidates[0]["course_key"], "exact-course-code", candidates
    if len(candidates) > 1:
        exact = [row for row in candidates if normalized_text(str(row.get("title") or "")) == normalized_text(title)]
        if len(exact) == 1:
            return exact[0]["course_key"], "exact-course-code-and-title", candidates
        display = normalized_text(title)
        prefix = [row for row in candidates if display and (
            normalized_text(str(row.get("title") or "")).startswith(display) or
            display.startswith(normalized_text(str(row.get("title") or ""))))]
        if len(prefix) == 1:
            return prefix[0]["course_key"], "course-code-with-unique-title-prefix", candidates
        return "", "ambiguous-course-code-title", candidates
    return "", "not-in-registered-course-map", []


def capture_sections(discovery: dict[str, Any], *, workers: int = 4,
                     delay: float = 0.05, batch_size: int = 20,
                     checked_on: str = "") -> list[dict[str, Any]]:
    sections = discovery.get("sections", [])
    if not sections:
        raise ValueError("The Princeton eCampus selector snapshot has no Fall 2026 section IDs")
    batches = [sections[index:index + batch_size] for index in range(0, len(sections), batch_size)]
    local = threading.local()

    def get_opener():
        if not hasattr(local, "opener"):
            local.opener = build_opener(HTTPCookieProcessor(CookieJar()))
            request = Request(COURSE_SELECTOR_URL, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
            with local.opener.open(request, timeout=30) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(body) > MAX_RESPONSE_BYTES or response.status != 200:
                    raise RuntimeError("Princeton eCampus course selector bootstrap failed")
                parser = SelectorTerms()
                parser.feed(body.decode("utf-8", "replace"))
                if (TERM_ID, TERM_LABEL.upper()) not in [(value, label.upper()) for value, label in parser.options.get("ddlSemester", [])]:
                    raise RuntimeError("Princeton eCampus selector no longer exposes Fall 2026 under the captured term ID")
        return local.opener

    def fetch_batch(index_batch: tuple[int, list[dict[str, Any]]]) -> dict[str, Any]:
        index, selected = index_batch
        if delay:
            time.sleep(delay)
        ids = [str(item["id"]) for item in selected]
        query = urlencode({"sbc": "1", "c": "|".join(ids)})
        url = COURSE_LIST_URL + "?" + query
        request = Request(url, headers={"User-Agent": USER_AGENT, "Referer": COURSE_SELECTOR_URL,
                                        "Accept": "text/html,application/xhtml+xml"})
        try:
            with get_opener().open(request, timeout=60) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    return {"batch_index": index, "request_url": url, "status": "response-too-large",
                            "requested_section_ids": ids, "courses": [], "response_bytes": len(raw)}
                text = raw.decode("utf-8", "replace")
                courses = parse_course_list_html(text)
                returned = {str(item.get("selection_id", "")) for item in courses}
                return {"batch_index": index, "request_url": url, "status": str(response.status),
                        "checked_on": checked_on,
                        "requested_section_ids": ids, "returned_section_ids": sorted(returned),
                        "missing_section_ids": sorted(set(ids) - returned),
                        "response_sha256": hashlib.sha256(raw).hexdigest(),
                        "response_bytes": len(raw), "courses": courses}
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            return {"batch_index": index, "request_url": url, "status": "source-access-limited",
                    "checked_on": checked_on,
                    "requested_section_ids": ids, "returned_section_ids": [],
                    "missing_section_ids": ids, "error": str(exc), "courses": []}

    results = []
    work = list(enumerate(batches, start=1))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(fetch_batch, item): item[0] for item in work}
        for future in as_completed(futures):
            results.append(future.result())
    return sorted(results, key=lambda item: item["batch_index"])


def _empty_statement(row: dict[str, Any], *, type_name: str, excerpt: str,
                     url: str, location: str, checked_on: str) -> dict[str, Any]:
    return {"type": type_name, "evidence_excerpt": excerpt, "source_url": url,
            "evidence_location": location, "checked_on": checked_on,
            "recurrence_eligible": False,
            "course_key": row["course_key"], "term": TERM_LABEL}


def create_ledger(discovery: dict[str, Any], batches: list[dict[str, Any]], *,
                  root: Path, checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    out_dir = root / "princeton-materials-2026-27"
    catalog_rows = load_course_map(root, datasets=COURSE_DATASETS)
    princeton_rows = [row for row in catalog_rows
                      if normalized_text(str(row.get("institution") or "")) == "princeton university"]
    by_key = {str(row["course_key"]): row for row in princeton_rows}
    code_map = code_index(princeton_rows)

    cs_path = root / "princeton-cs-fall-2026" / "materials-ledger.json.xz"
    cs_rows = []
    if cs_path.exists():
        cs_payload = json.loads(lzma.decompress(cs_path.read_bytes()))
        cs_rows = cs_payload.get("courses", [])
    cs_by_key = {str(row["course_key"]): row for row in cs_rows}

    by_course: dict[str, dict[str, Any]] = {}
    orphan_rows: dict[str, dict[str, Any]] = {}
    eCampus_listing_count = 0
    mapped_count = 0
    ambiguous_sections = 0
    missing_wrapper_count = 0
    section_index = {str(item["id"]): item for item in discovery.get("sections", [])}
    for batch in batches:
        page_status = batch.get("status")
        if page_status != "200":
            limited_sections = batch.get("requested_section_ids", [])
        else:
            limited_sections = batch.get("missing_section_ids", [])
        missing_wrapper_count += len(limited_sections)
        for selection_id in limited_sections:
            section_info = section_index.get(str(selection_id), {})
            code = clean_text(str(section_info.get("subject", "") + " " + section_info.get("number", "")))
            code_key = normalized_code(code)
            resolved_key, resolution, candidates = resolve_identity(code_key, "", code_map)
            keys = ([resolved_key] if resolved_key else [str(row["course_key"]) for row in candidates])
            if not keys:
                digest = hashlib.sha256((code_key + "\0" + str(selection_id)).encode()).hexdigest()[:10]
                keys = [f"princeton:ecampus-fall-2026:{code_key.replace(' ', '-') or 'unknown'}:{digest}"]
            for key in keys:
                course_row = by_key.get(key) or next((row for row in candidates if row["course_key"] == key), None)
                if course_row is None:
                    course_row = {"course_key": key, "institution": "Princeton University", "code": code,
                                  "title": "", "catalog_year": "2026-27"}
                    orphan_rows[key] = orphan_rows.get(key, {"course": course_row, "materials": [], "statements": [],
                                                              "sources": [], "source_rows": [], "statuses": [],
                                                              "evidence_statuses": []})
                    target = orphan_rows[key]
                else:
                    target = by_course.setdefault(key, {"course": course_row, "materials": [], "statements": [],
                                                         "sources": [], "source_rows": [], "statuses": [],
                                                         "evidence_statuses": []})
                status = "ambiguous" if resolution == "ambiguous-course-code-title" else "source-access-limited"
                target["statuses"].append(status)
                item_url = f"{COURSE_LIST_URL}?sbc=1&c={selection_id}"
                target["sources"].append({"source_url": item_url, "scope": "Princeton eCampus Fall 2026 course result",
                                          "result": "section ID exposed by selector but result card was not returned"})
                target["source_rows"].append({"course_code": code, "course_section_id": str(selection_id),
                                              "identity_resolution_status": resolution,
                                              "result_status": page_status,
                                              "batch_url": batch.get("request_url", ""),
                                              "error": batch.get("error", "course wrapper missing from successful response"),
                                              "checked_on": checked_on})
                target["evidence_statuses"].append(
                    "The Fall 2026 eCampus selector exposed this section ID, but the public course-result page did not return its course wrapper; no absence of materials is inferred."
                )
            if page_status != "200":
                continue
        for course in batch.get("courses", []):
            selection_id = str(course.get("selection_id", ""))
            section_info = section_index.get(selection_id, {})
            code = clean_text(str(course.get("code") or section_info.get("subject", "") + " " + section_info.get("number", "")))
            code_key = normalized_code(code)
            title = clean_text(str(course.get("course_title_as_displayed") or ""))
            term = clean_text(str(course.get("term") or TERM_LABEL))
            resolved_key, resolve_status, candidates = resolve_identity(code_key, title, code_map)
            page_url = f"{COURSE_LIST_URL}?sbc=1&c={selection_id}"
            identity_note = {
                "course_code": code,
                "course_title_as_displayed": title,
                "course_section": course.get("section", ""),
                "course_section_id": selection_id,
                "term": term,
                "eCampus_course_name_and_instructors": course.get("course_title_as_displayed", ""),
                "identity_resolution_status": resolve_status,
                "candidate_course_keys": [row["course_key"] for row in candidates],
                "source_url": page_url,
                "source_result_url": batch["request_url"],
                "source_response_sha256": batch.get("response_sha256", ""),
                "checked_on": checked_on,
            }
            books = course.get("books", [])
            eCampus_listing_count += 1
            if resolve_status == "ambiguous-course-code-title":
                ambiguous_sections += 1
                for candidate in candidates:
                    key = str(candidate["course_key"])
                    target = by_course.setdefault(key, {"course": candidate, "materials": [], "statements": [],
                                                        "sources": [], "source_rows": [], "statuses": [],
                                                        "evidence_statuses": []})
                    target["statuses"].append("ambiguous")
                    target["source_rows"].append({**identity_note, "ambiguous_material_cards": books})
                    target["statements"].append(_empty_statement(
                        candidate, type_name="ambiguous course identity statement",
                        excerpt=(f"eCampus Fall 2026 section {code} {course.get('section', '')} had "
                                 f"{len(books)} coursebook card(s), but the code maps to multiple catalog title identities."),
                        url=page_url, location="Fall 2026 course result > course heading and card list",
                        checked_on=checked_on))
                    target["sources"].append({"source_url": page_url, "scope": "Princeton eCampus Fall 2026 course result",
                                              "result": "ambiguous course-code-to-title resolution"})
                continue

            if resolved_key:
                mapped_count += 1
                course_row = by_key[resolved_key]
                target = by_course.setdefault(resolved_key, {"course": course_row, "materials": [], "statements": [],
                                                             "sources": [], "source_rows": [], "statuses": [],
                                                             "evidence_statuses": []})
            else:
                normalized_display = normalized_text(title)
                digest = hashlib.sha256(normalized_display.encode()).hexdigest()[:10]
                fallback_key = f"princeton:ecampus-fall-2026:{code_key.replace(' ', '-') or 'unknown'}:{digest}"
                course_row = {"course_key": fallback_key, "institution": "Princeton University", "code": code,
                              "title": title, "catalog_year": "2026-27",
                              "record_scope": "Fall 2026 bookstore course listing without a registered catalog identity",
                              "catalog_department": code.split(" ", 1)[0] if " " in code else ""}
                target = orphan_rows.setdefault(fallback_key, {"course": course_row, "materials": [], "statements": [],
                                                               "sources": [], "source_rows": [], "statuses": [],
                                                               "evidence_statuses": []})
                target["statuses"].append("ambiguous")
                identity_note["identity_resolution_status"] = "not-in-registered-course-map"

            parsed_resources = []
            for item in books:
                resource = canonical_resource(item, course_key=str(target["course"]["course_key"]),
                                              course_code=code, course_title=str(target["course"].get("title", title)),
                                              checked_on=checked_on)
                if resource is not None:
                    resource["source_url"] = page_url
                    resource["course_section_id"] = selection_id
                    resource["course_section"] = course.get("section", "")
                    resource["term"] = term
                    resource["term_id"] = TERM_ID
                    resource["bookstore_result_batch_url"] = batch["request_url"]
                    resource["bookstore_response_sha256"] = batch.get("response_sha256", "")
                    parsed_resources.append(resource)

            if not books:
                target["statuses"].append("searched-no-public-material")
                target["evidence_statuses"].append("eCampus Fall 2026 result displayed no coursebook cards.")
            elif parsed_resources:
                target["statuses"].append("found")
                target["materials"].extend(parsed_resources)
            else:
                target["statuses"].append("ambiguous")
                target["evidence_statuses"].append("A coursebook card was shown, but it lacked an individually named title and could not be normalized as a resource.")
                target["statements"].append(_empty_statement(
                    target["course"], type_name="unparsed coursebook card statement",
                    excerpt=json.dumps(books, ensure_ascii=False), url=page_url,
                    location="Fall 2026 course result > coursebook card", checked_on=checked_on))

            target["source_rows"].append(identity_note)
            target["sources"].append({"source_url": page_url, "scope": "Princeton official eCampus Fall 2026 course result",
                                      "course_section_id": selection_id, "section": course.get("section", ""),
                                      "result": "named coursebook cards" if books else "no coursebook cards displayed"})

    # Import the established CS public-site material status as a source check, but
    # leave its resource records in its original ledger to avoid duplicate copies.
    for key, row in cs_by_key.items():
        if key not in by_key:
            continue
        target = by_course.setdefault(key, {"course": by_key[key], "materials": [], "statements": [],
                                             "sources": [], "source_rows": [], "statuses": [],
                                             "evidence_statuses": []})
        target["statuses"].append(str(row.get("status", "not-researched")))
        target["sources"].append({"source_url": row.get("source_url", ""),
                                  "scope": "Princeton CS Fall 2026 public course-site material check",
                                  "result": str(row.get("status", "not stated")),
                                  "gaps": row.get("gaps", [])})
        target["source_rows"].append({"source_record": "princeton-cs-fall-2026/materials-ledger.json.xz",
                                       "status": row.get("status"),
                                       "evidence_location": row.get("evidence_location", ""),
                                       "evidence_excerpt": row.get("evidence_excerpt", ""),
                                       "checked_on": row.get("checked_on", "")})

    # Every catalog identity gets one explicit state. If eCampus did not offer a
    # term listing for the catalog code, that is not a bookstore no-hit.
    ledger_rows = []
    all_targets = dict(by_course)
    all_targets.update(orphan_rows)
    for key, course in by_key.items():
        target = all_targets.setdefault(key, {"course": course, "materials": [], "statements": [],
                                              "sources": [], "source_rows": [], "statuses": [],
                                              "evidence_statuses": []})
        source_records = course.get("source_records", [])
        course_sources = []
        for source in source_records:
            for url in source.get("source_urls", []):
                if url:
                    course_sources.append({"source_url": url, "scope": "official 2026-27 course catalog record"})
        if course_sources:
            target["sources"].extend(course_sources)
        if not target["statuses"]:
            target["statuses"].append("not-researched")
            target["evidence_statuses"].append(
                "This annual catalog identity had no linked Fall 2026 eCampus result in the captured selector. Its term-specific course materials were not researched in this snapshot; no absence of materials is inferred."
            )
        materials = []
        seen = set()
        for item in target["materials"]:
            key_id = (item.get("isbn", "") or normalized_text(item.get("resource_title", "")),
                      normalized_text(item.get("edition", "")), normalized_text(item.get("assignment_role", "")))
            if key_id in seen:
                continue
            seen.add(key_id)
            materials.append(item)
        status_values = set(target["statuses"])
        if "found" in status_values and materials:
            status = "found"
        elif "ambiguous" in status_values:
            status = "ambiguous"
        elif "searched-no-public-material" in status_values:
            status = "searched-no-public-material"
        elif "source-access-limited" in status_values:
            status = "source-access-limited"
        elif "found" in status_values:
            status = "found"
        else:
            status = "not-researched"
        gaps = list(dict.fromkeys(target["evidence_statuses"]))
        if status != "found" and not gaps:
            gaps = ["No term-specific bookstore or syllabus evidence is present in the captured public sources for this catalog identity."]
        ledger_rows.append({
            "course_key": key,
            "institution": "Princeton University",
            "course_code": course.get("code", ""),
            "course_title": course.get("title", ""),
            "school": course.get("catalog_department", ""),
            "catalog_year": "2026-27",
            "status": status,
            "actual_materials_search_status": status,
            "materials": materials,
            "catalog_statements": target["statements"],
            "sources_checked": [json.loads(source) for source in dict.fromkeys(
                json.dumps(source, sort_keys=True, ensure_ascii=False) for source in target["sources"])],
            "source_evidence_rows": target["source_rows"],
            "gaps": gaps,
            "checked_on": checked_on,
        })

    for key, target in orphan_rows.items():
        materials = target["materials"]
        ledger_rows.append({
            "course_key": key, "institution": "Princeton University", "course_code": target["course"].get("code", ""),
            "course_title": target["course"].get("title", ""), "catalog_year": "2026-27",
            "status": "found" if materials else "ambiguous", "actual_materials_search_status": "found" if materials else "ambiguous",
            "materials": materials, "catalog_statements": target["statements"],
            "sources_checked": target["sources"], "source_evidence_rows": target["source_rows"],
            "gaps": ["eCampus exposed a Fall 2026 section but this code/title did not match a registered catalog identity; key awaits catalog integration."],
            "checked_on": checked_on,
        })

    ledger_rows.sort(key=lambda row: (row.get("course_code", "").casefold(), row["course_key"]))
    inventory_courses = {row["course_key"] for row in princeton_rows}
    fallback_count = sum(row["course_key"] not in inventory_courses for row in ledger_rows)
    material_count = sum(len(row.get("materials", [])) for row in ledger_rows)
    term_only_rows = []
    for key, target in sorted(orphan_rows.items()):
        source_rows = target["source_rows"]
        sections = list(dict.fromkeys(str(row.get("course_section", "")) for row in source_rows if row.get("course_section")))
        section_ids = list(dict.fromkeys(str(row.get("course_section_id", "")) for row in source_rows
                                         if row.get("course_section_id")))
        term_only_rows.append({
            "course_key": key,
            "code": target["course"].get("code", ""),
            "eCampus_course_title_as_displayed": target["course"].get("title", ""),
            "term": TERM_LABEL,
            "sections": sections,
            "section_ids": section_ids,
            "course_result_urls": list(dict.fromkeys(row.get("source_url", "") for row in source_rows if row.get("source_url"))),
            "bookstore_cards": len(target["materials"]),
            "status": "found" if target["materials"] else "ambiguous",
            "identity_status": "not-in-registered-course-map",
        })
    term_only_path = out_dir / "term-only-course-identities.jsonl"
    term_only_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in term_only_rows),
                              encoding="utf-8")
    all_materials = [material for row in ledger_rows for material in row.get("materials", [])]
    unique_isbns = {str(item.get("isbn")) for item in all_materials
                    if item.get("isbn_validation") == "checksum-valid" and item.get("isbn")}
    resource_count = sum(bool(row.get("materials")) for row in ledger_rows)
    evidence_payload = {"institution": "Princeton University", "catalog_year": "2026-27", "materials": ledger_rows}
    raw = (json.dumps(evidence_payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    compressed = lzma.compress(raw, preset=6)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "materials-ledger.json.xz").write_bytes(compressed)
    capture_path = out_dir / "course-list-captures.jsonl"
    capture_path.write_text("".join(json.dumps(batch, ensure_ascii=False) + "\n" for batch in batches), encoding="utf-8")
    status_counts = Counter(row["status"] for row in ledger_rows)
    manifest = {
        "institution": "Princeton University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "source_provider": "Princeton University Official Bookstore (eCampus)",
        "source_provider_evidence_url": PROVIDER_EVIDENCE_URL,
        "selector_url": COURSE_SELECTOR_URL,
        "selector_api_url": COURSE_OPTIONS_URL,
        "term_id": TERM_ID,
        "term": TERM_LABEL,
        "source_scope": "Public eCampus bookstore course selector and course-list cards for Fall 2026 sections only; named coursebook cards retain the store's item role, ISBN, edition, publisher, and section URL.",
        "catalog_course_identities": len(princeton_rows),
        "eCampus_selector_subjects": len(discovery.get("subjects", [])),
        "eCampus_selector_course_numbers": sum(len(value) for value in discovery.get("subject_courses", {}).values()),
        "eCampus_selector_section_ids": len(discovery.get("sections", [])),
        "eCampus_result_batches": len(batches),
        "eCampus_sections_returned": eCampus_listing_count,
        "eCampus_sections_without_book_cards": sum(
            not item.get("books") for batch in batches for item in batch.get("courses", [])),
        "eCampus_coursebook_cards_parsed": material_count,
        "eCampus_checksum_valid_unique_isbns": len(unique_isbns),
        "course_identities_with_named_books_or_resources": resource_count,
        "course_rows_with_ambiguous_code_title_mapping": ambiguous_sections,
        "course_sections_missing_from_result_pages": missing_wrapper_count,
        "eCampus_sections_mapped_to_registered_course_identities": mapped_count,
        "course_keys_not_in_registered_catalog_map": fallback_count,
        "term_only_course_identity_codes": sorted({row["code"] for row in term_only_rows}),
        "status_counts": dict(sorted(status_counts.items())),
        "discovery_snapshot_file": "ecampus-fall-2026-selector.json",
        "discovery_snapshot_checked_on": discovery.get("checked_on", ""),
        "fetch_policy": {
            "published_request_rate_limit_found": False,
            "published_limit_note": "No public request rate limit was found in the official course-selector pages reviewed.",
            "course_result_batch_size": int(discovery.get("capture_batch_size", 20)),
            "result_fetch_worker_cap": int(discovery.get("capture_workers", 4)),
            "inter_request_delay_seconds_per_worker": float(discovery.get("capture_delay_seconds", 0.05)),
            "selector_discovery_snapshot_cached": True,
        },
        "course_catalog_scan_scope": "Annual undergraduate and permanent graduate course descriptions are preserved separately; this ledger searched only the Fall 2026 eCampus selector, not Spring 2027 materials.",
        "access_and_scope_gaps": [
            "The eCampus selector exposed only Fall 2026 in this snapshot; courses not present in it are not treated as having no materials.",
            "An empty course result means eCampus displayed no coursebook cards for that Fall 2026 section; other readings, library reserves, or Canvas materials may exist.",
            "Princeton's Canvas Syllabus Library is NetID-restricted; it was not accessed.",
            "The Registrar's term course feed is OAuth-protected and remains separate from this public bookstore capture.",
            "Course codes whose bookstore display title could not resolve to one catalog identity are marked ambiguous; their cards are preserved as non-resource evidence rather than linked to a guessed course.",
        ],
        "files": [{"file": "materials-ledger.json.xz", "collection": "materials", "records": len(ledger_rows),
                   "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}],
        "capture_files": [{"file": "ecampus-fall-2026-selector.json", "records": len(discovery.get("sections", []))},
                          {"file": "course-list-captures.jsonl", "records": len(batches),
                           "bytes": capture_path.stat().st_size,
                           "sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest()},
                          {"file": "term-only-course-identities.jsonl", "records": len(term_only_rows),
                           "bytes": term_only_path.stat().st_size,
                           "sha256": hashlib.sha256(term_only_path.read_bytes()).hexdigest()}],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return evidence_payload, manifest


def build_all(*, root: Path, discovery_path: Path, checked_on: str,
              workers: int, delay: float, batch_size: int,
              refresh_course_results: bool = False) -> dict[str, Any]:
    discovery = json.loads(discovery_path.read_text(encoding="utf-8"))
    if discovery.get("term_id") != TERM_ID or discovery.get("term_label") != TERM_LABEL:
        raise ValueError("eCampus selector snapshot does not match Fall 2026 term ID and label")
    output_dir = root / "princeton-materials-2026-27"
    capture_path = output_dir / "course-list-captures.jsonl"
    prior_manifest_path = output_dir / "manifest.json"
    if capture_path.exists() and not refresh_course_results:
        batches = [json.loads(line) for line in capture_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        prior_manifest = (json.loads(prior_manifest_path.read_text(encoding="utf-8"))
                         if prior_manifest_path.exists() else {})
        snapshot_date = str(prior_manifest.get("checked_on") or discovery.get("checked_on") or checked_on)
        for batch in batches:
            batch.setdefault("checked_on", snapshot_date)
        policy = prior_manifest.get("fetch_policy", {})
        discovery["capture_workers"] = int(policy.get("result_fetch_worker_cap", 4))
        discovery["capture_delay_seconds"] = float(policy.get("inter_request_delay_seconds_per_worker", 0.05))
        discovery["capture_batch_size"] = int(policy.get("course_result_batch_size", 20))
    else:
        discovery["capture_workers"] = workers
        discovery["capture_delay_seconds"] = delay
        discovery["capture_batch_size"] = batch_size
        batches = capture_sections(discovery, workers=workers, delay=delay,
                                   batch_size=batch_size, checked_on=checked_on)
    if not batches:
        raise ValueError("No eCampus course result batches were captured")
    if all(batch.get("status") != "200" for batch in batches):
        raise ValueError("Every eCampus result batch failed; preserving the source snapshot and reporting the access gap")
    _, manifest = create_ledger(discovery, batches, root=root, checked_on=checked_on)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "expansion")
    parser.add_argument("--discovery", type=Path, default=DISCOVERY_PATH)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--refresh-course-results", action="store_true",
                        help="Fetch new public eCampus course-list pages instead of using the saved capture.")
    args = parser.parse_args()
    try:
        manifest = build_all(root=args.root, discovery_path=args.discovery, checked_on=args.checked_on,
                             workers=args.workers, delay=args.delay, batch_size=args.batch_size,
                             refresh_course_results=args.refresh_course_results)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
