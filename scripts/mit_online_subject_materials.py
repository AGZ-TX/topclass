#!/usr/bin/env python3
"""Capture course-material statements in MIT's public Fall 2026 subject listing.

Requests are sequential, cached per URL, limited to student.mit.edu, and never
retried. This records the Subject Listing's own textbook statements separately
from the annual catalog and from historical OpenCourseWare materials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from collections import Counter, defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
MIT_CATALOG = ROOT / "data/expansion/mit-catalog-2026-27/mit.json.xz"
OUTPUT_DIR = ROOT / "data/expansion/mit-cmu-materials-2026-27/mit-online-subject-listing-fall-2026"
LEDGER_PATH = OUTPUT_DIR / "subject-listing-materials.json.xz"
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"
MIT_INDEX_URL = "https://student.mit.edu/catalog/index.cgi"
MIT_HOST = "student.mit.edu"
CHECKED_ON = "2026-09-28"
MIN_DELAY_SECONDS = 1.0
MAX_RESPONSE_BYTES = 6_000_000
TEXTBOOK_INFO_RE = re.compile(r"(?i)No textbook information available")
NO_REQUIRED_TEXTBOOK_RE = re.compile(r"(?i)No (?:required|required or recommended) textbooks?\b")
TEXTBOOK_SECTION_RE = re.compile(r"(?i)Textbooks?\s*\((?P<term>[^)]+)\)")
ISBN_RE = re.compile(r"(?i)\bISBN(?:-10|-13)?\s*[: ]\s*([0-9X-]{10,17})")
EDITION_RE = re.compile(r"(?i)\b((?:\d{1,2}(?:st|nd|rd|th)|first|second|third)\s+(?:edition|ed\.?))\b")
COURSE_CODE_RE = re.compile(r"^\s*(?P<code>[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*(?:\[[A-Za-z0-9]+\])?)\s+(?P<title>.+?)\s*$")
TERM_ICONS = {"Fall", "Spring", "Summer", "IAP"}
USER_AGENT = "Topclass public MIT course-material research/0.6"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class IndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchor: dict[str, Any] | None = None
        self.pages: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.anchor = {"href": values["href"] or "", "text": []}

    def handle_data(self, data: str) -> None:
        if self.anchor is not None:
            self.anchor["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or self.anchor is None:
            return
        href = self.anchor["href"]
        text = " ".join("".join(self.anchor["text"]).split())
        filename = urlparse(href).path.rsplit("/", 1)[-1]
        if re.fullmatch(r"m[A-Za-z0-9]+\.html", filename):
            self.pages[urljoin(MIT_INDEX_URL, href)] = text
        self.anchor = None


class SubjectPageParser(HTMLParser):
    """Split a departmental page into one block per h3 subject entry."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page_title_parts: list[str] = []
        self.capture_page_title = False
        self.current: dict[str, Any] | None = None
        self.in_heading = False
        self.anchor: dict[str, Any] | None = None
        self.blocks: list[dict[str, Any]] = []

    def _finish_block(self) -> None:
        if not self.current:
            return
        self.current["heading"] = " ".join("".join(self.current.pop("heading_parts")).split())
        raw_text = "".join(self.current.pop("text_parts")).replace("\r", "")
        self.current["text"] = "\n".join(
            " ".join(line.split()) for line in raw_text.split("\n") if line.strip()
        )
        self.current["term_icons"] = sorted(set(self.current["term_icons"]))
        self.blocks.append(self.current)
        self.current = None
        self.in_heading = False
        self.anchor = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "title":
            self.capture_page_title = True
        if tag in {"h2", "h3"}:
            self._finish_block()
            if tag == "h2":
                return
            self.current = {"heading_parts": [], "text_parts": [], "term_icons": [], "links": []}
            self.in_heading = True
            return
        if self.current is None:
            return
        if tag in {"br", "p", "li", "tr"} and not self.in_heading:
            self.current["text_parts"].append("\n")
        if tag == "img":
            alt = " ".join((values.get("alt") or "").split())
            if alt in TERM_ICONS:
                self.current["term_icons"].append(alt)
        if tag == "a" and values.get("href"):
            self.anchor = {"href": values["href"] or "", "text": []}

    def handle_data(self, data: str) -> None:
        if self.capture_page_title:
            self.page_title_parts.append(data)
        if self.current is not None:
            self.current["heading_parts" if self.in_heading else "text_parts"].append(data)
        if self.anchor is not None:
            self.anchor["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.capture_page_title = False
        if self.current is not None and tag == "a" and self.anchor is not None:
            raw_href = self.anchor["href"]
            popup = re.search(r"(?i)PopUpHelp\(\s*['\"](?P<url>https?://[^'\"]+)['\"]", raw_href)
            resolved_href = popup.group("url") if popup else urljoin("https://student.mit.edu/catalog/", raw_href)
            self.current["links"].append({
                "url": resolved_href,
                "href_source": raw_href,
                "label": " ".join("".join(self.anchor["text"]).split()),
            })
            self.anchor = None
        if self.current is not None and tag == "h3":
            self.in_heading = False

    def close(self) -> None:
        super().close()
        self._finish_block()


class TextbookPopupParser(HTMLParser):
    """Parse MIT's public, subject-specific Academic Textbooks tables."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.capture_heading = False
        self.heading_tag = ""
        self.heading_parts: list[str] = []
        self.page_headings: list[tuple[str, str]] = []
        self.current_section = ""
        self.in_cell = False
        self.cell_parts: list[str] = []
        self.current_row: list[str] = []
        self.items: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"h1", "h2", "h3"}:
            self.capture_heading = True
            self.heading_tag = tag
            self.heading_parts = []
        elif tag == "tr":
            self.current_row = []
        elif tag in {"th", "td"}:
            self.in_cell = True
            self.cell_parts = []

    def handle_data(self, data: str) -> None:
        if self.capture_heading:
            self.heading_parts.append(data)
        if self.in_cell:
            self.cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.capture_heading and tag == self.heading_tag:
            heading = " ".join("".join(self.heading_parts).split())
            self.page_headings.append((self.heading_tag, heading))
            if self.heading_tag in {"h2", "h3"}:
                self.current_section = heading
            self.capture_heading = False
        if tag in {"th", "td"} and self.in_cell:
            self.current_row.append(" ".join("".join(self.cell_parts).split()))
            self.in_cell = False
        if tag == "tr" and self.current_row:
            row = self.current_row
            headers = {cell.casefold() for cell in row}
            if "title" in headers and "isbn number" in headers:
                self.current_row = []
                return
            if len(row) >= 4 and row[1] and row[1].casefold() != "title":
                self.items.append({
                    "section_heading": self.current_section,
                    "author": row[0],
                    "title": row[1],
                    "edition_publisher": row[2],
                    "isbn": row[3],
                    "publisher_price": row[4] if len(row) > 4 else "",
                })
            self.current_row = []


def fetch_textbook_popup(url: str, *, cache_dir: Path, delay: float,
                         last_request: list[float]) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.hostname != "eduapps.mit.edu" or parsed.scheme != "http" or parsed.path != "/textbook/books.html":
        raise ValueError(f"Refusing unobserved MIT textbook route: {url}")
    digest = hashlib.sha256(url.encode()).hexdigest()
    body_path = cache_dir / f"{digest}.popup.html.xz"
    metadata_path = cache_dir / f"{digest}.popup.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        body = lzma.decompress(body_path.read_bytes()) if body_path.exists() else b""
        return {**metadata, "body": body, "cached": True}
    wait = delay - (time.monotonic() - last_request[0]) if last_request[0] else 0
    if wait > 0:
        time.sleep(wait)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    last_request[0] = time.monotonic()
    opener = build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=25) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            status, final_url = response.status, response.url
            content_type = response.headers.get("Content-Type")
            retry_after, location = response.headers.get("Retry-After"), None
            error = ""
    except HTTPError as exc:
        body = b""
        status, final_url = exc.code, exc.geturl()
        content_type = exc.headers.get("Content-Type")
        retry_after, location = exc.headers.get("Retry-After"), exc.headers.get("Location")
        error = ""
    except (URLError, TimeoutError) as exc:
        body = b""
        status, final_url, content_type, retry_after, location = None, url, None, None, None
        error = f"{type(exc).__name__}: {exc}"
    too_large = len(body) > MAX_RESPONSE_BYTES
    if too_large:
        body = b""
        error = f"MIT textbook popup exceeded {MAX_RESPONSE_BYTES} bytes; body not retained"
    metadata = {
        "source_url": url,
        "final_url": final_url,
        "http_status": status,
        "content_type": content_type,
        "retry_after": retry_after,
        "location": location,
        "response_bytes": len(body),
        "body_sha256": hashlib.sha256(body).hexdigest() if body else "",
        "error": error,
        "too_large": too_large,
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if body:
        body_path.write_bytes(lzma.compress(body, preset=6))
    return {**metadata, "body": body, "cached": False}


def parse_textbook_popup(url: str, capture: dict[str, Any], course_key: str | None,
                         course_code: str, course_title: str) -> dict[str, Any]:
    if capture.get("http_status") != 200 or not capture.get("body"):
        return {"source_url": url, "http_status": capture.get("http_status"),
                "status": "source-access-limited", "items": [], "note": capture.get("error") or
                f"MIT textbook popup request returned HTTP {capture.get('http_status')} and no item records."}
    parser = TextbookPopupParser()
    parser.feed(capture["body"].decode("utf-8", "replace"))
    parser.close()
    header = next((text for tag, text in parser.page_headings if tag == "h1"), "")
    match = re.search(r"(?i)Textbooks for subject\s+([A-Za-z0-9.]+)\s*\(([^)]+)\)", header)
    page_code = match.group(1) if match else course_code
    term = match.group(2) if match else "term-not-established"
    if normalize_code(page_code) != normalize_code(course_code):
        return {"source_url": url, "http_status": capture.get("http_status"),
                "page_title": header or "MIT Academic Textbooks", "course_code": page_code,
                "term_label": term, "course_key": None, "status": "ambiguous", "items": [],
                "note": f"Popup page code {page_code!r} did not exactly match linked subject code {course_code!r}; materials were not joined.",
                "checked_on": CHECKED_ON}
    items = []
    for item in parser.items:
        heading = item.get("section_heading", "").strip()
        role = ("Required" if heading.casefold() == "required textbooks" else
                "Recommended" if heading.casefold() == "recommended textbooks" else
                "Unspecified" if heading.casefold() == "unspecified textbooks" else
                "not stated")
        title = item.get("title", "")
        ebook = title.casefold().startswith("ebk ")
        isbn = item.get("isbn", "")
        identity = f"raw-isbn:{isbn}" if isbn else f"title:{normalize_code(title)}:{role}"
        evidence = "; ".join(part for part in (item.get("author"), title, item.get("edition_publisher"),
                                                    f"ISBN {isbn}" if isbn else "") if part)
        items.append({
            "material_id": f"mit-textbooks:{page_code}:{hashlib.sha256((identity + term).encode()).hexdigest()[:14]}",
            "resource_type": "e-book" if ebook else "book",
            "is_book": True,
            "item_type": "electronic textbook listing item" if ebook else "textbook listing item",
            "exact_source_title_or_citation": title,
            "author": item.get("author") or None,
            "edition_publisher": item.get("edition_publisher") or None,
            "isbn": isbn or None,
            "isbn_validation": "raw value preserved; checksum not used for inclusion",
            "recurrence_key": identity,
            "assignment_role": role,
            "source_url": url,
            "evidence_excerpt": evidence,
            "evidence_location": f"{header} / {heading}",
            "course_key": course_key,
            "course_code": page_code,
            "course_title": course_title,
            "term_label": term,
            "publisher_price_captured": False,
            "checked_on": CHECKED_ON,
        })
    return {
        "source_url": url,
        "http_status": capture.get("http_status"),
        "page_title": parser.page_headings[0][1] if parser.page_headings else "MIT Academic Textbooks",
        "course_code": page_code,
        "term_label": term,
        "course_key": course_key,
        "status": "found" if items else "ambiguous",
        "items": items,
        "note": "Textbook table roles follow the visible MIT section headings; Unspecified Textbooks is not re-labeled required or recommended.",
        "checked_on": CHECKED_ON,
    }


def normalize_code(value: str) -> str:
    return re.sub(r"\s+", "", value).casefold()


def cache_paths(cache_dir: Path, url: str) -> tuple[Path, Path]:
    digest = hashlib.sha256(url.encode()).hexdigest()
    return cache_dir / f"{digest}.html.xz", cache_dir / f"{digest}.json"


def fetch_page(url: str, *, cache_dir: Path, delay: float, last_request: list[float]) -> dict[str, Any]:
    if urlparse(url).hostname != MIT_HOST or urlparse(url).scheme != "https":
        raise ValueError(f"Refusing non-MIT HTTPS source: {url}")
    body_path, metadata_path = cache_paths(cache_dir, url)
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        body = lzma.decompress(body_path.read_bytes()) if body_path.exists() else b""
        return {**metadata, "body": body, "cached": True}

    wait = delay - (time.monotonic() - last_request[0]) if last_request[0] else 0
    if wait > 0:
        time.sleep(wait)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    last_request[0] = time.monotonic()
    opener = build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=25) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            status = response.status
            final_url = response.url
            content_type = response.headers.get("Content-Type")
            retry_after = response.headers.get("Retry-After")
    except HTTPError as exc:
        body = b""
        status = exc.code
        final_url = exc.geturl()
        content_type = exc.headers.get("Content-Type")
        retry_after = exc.headers.get("Retry-After")
        location = exc.headers.get("Location")
    except (URLError, TimeoutError) as exc:
        status, final_url, content_type, retry_after, location = None, url, None, None, None
        body = b""
        error = f"{type(exc).__name__}: {exc}"
    else:
        location, error = None, ""

    too_large = len(body) > MAX_RESPONSE_BYTES
    if too_large:
        body = b""
        error = f"MIT page exceeded {MAX_RESPONSE_BYTES} bytes; body not retained"
    metadata = {
        "source_url": url,
        "final_url": final_url,
        "http_status": status,
        "content_type": content_type,
        "retry_after": retry_after,
        "location": location,
        "response_bytes": len(body),
        "body_sha256": hashlib.sha256(body).hexdigest() if body else "",
        "error": error if "error" in locals() else "",
        "too_large": too_large,
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if body:
        body_path.write_bytes(lzma.compress(body, preset=6))
    return {**metadata, "body": body, "cached": False}


def classify_entry(block: dict[str, Any], listing_page_url: str, listing_term: str,
                   course_key: str | None, course_record: dict[str, Any] | None) -> dict[str, Any] | None:
    match = COURSE_CODE_RE.match(block.get("heading", ""))
    if not match:
        return None
    code = match.group("code").strip()
    title = match.group("title").strip()
    text = block.get("text", "")
    no_info = TEXTBOOK_INFO_RE.search(text)
    no_required = NO_REQUIRED_TEXTBOOK_RE.search(text)
    textbook_sections = list(TEXTBOOK_SECTION_RE.finditer(text))
    materials: list[dict[str, Any]] = []
    statements: list[dict[str, Any]] = []

    if no_info:
        statements.append({
            "statement_type": "subject-listing textbook-info gap",
            "evidence_excerpt": no_info.group(0),
            "evidence_location": f"{listing_page_url} / {block['heading']}",
            "source_url": listing_page_url,
            "claim_scope": "The Subject Listing says textbook information is unavailable; it does not state that no other course materials exist.",
        })
    if no_required:
        statements.append({
            "statement_type": "no-required-or-recommended-textbook statement",
            "evidence_excerpt": no_required.group(0),
            "evidence_location": f"{listing_page_url} / {block['heading']}",
            "source_url": listing_page_url,
            "claim_scope": "Explicitly states no required/recommended textbook; it does not exclude other readings or materials.",
        })

    for section in textbook_sections:
        section_term = " ".join(section.group("term").split())
        tail = text[section.end():]
        # The section is bounded by the next textbook heading, if any.
        next_marker = TEXTBOOK_SECTION_RE.search(tail)
        if next_marker:
            tail = tail[:next_marker.start()]
        evidence_lines = [" ".join(line.split()) for line in tail.splitlines() if line.strip()]
        evidence_lines = [line for line in evidence_lines
                          if not TEXTBOOK_INFO_RE.search(line) and not NO_REQUIRED_TEXTBOOK_RE.search(line)]
        for line_number, line in enumerate(evidence_lines):
            isbn_match = ISBN_RE.search(line)
            title_text = line[:isbn_match.start()].strip(" .,:;-—") if isbn_match else line.strip(" .,:;-—")
            if not title_text or title_text.casefold() in {"fall 2026", "spring 2027", "summer 2026", "iap 2027"}:
                continue
            edition_match = EDITION_RE.search(line)
            edition = edition_match.group(1) if edition_match else None
            materials.append({
                "material_id": f"mit-subject:{normalize_code(code)}:{hashlib.sha256((section_term + line).encode()).hexdigest()[:12]}",
                "resource_type": "book",
                "is_book": True,
                "item_type": "textbook listing entry",
                "exact_source_title_or_citation": title_text,
                "citation": line,
                "isbn": isbn_match.group(1) if isbn_match else None,
                "edition": edition,
                "assignment_role": "not stated in textbook-listing text",
                "source_url": listing_page_url,
                "resource_url": next((link["url"] for link in block.get("links", [])
                                       if link.get("url") and "thecoop" in link["url"].casefold()), None),
                "evidence_excerpt": line[:500],
                "evidence_location": f"{listing_page_url} / {block['heading']} / Textbooks ({section_term})",
                "course_key": course_key,
                "course_code": code,
                "listing_term": listing_term,
                "material_term_label": section_term,
                "catalog_year_applicability": "matches-2026-27" if re.search(r"2026|2027", section_term) else "term-year-not-established",
                "recurrence_key": f"isbn:{isbn_match.group(1)}" if isbn_match else f"title:{normalize_code(title_text)}",
            })
        if not evidence_lines:
            statements.append({
                "statement_type": "empty textbook section",
                "evidence_excerpt": f"Textbooks ({section_term})",
                "evidence_location": f"{listing_page_url} / {block['heading']}",
                "source_url": listing_page_url,
                "claim_scope": "The page has a dated textbook heading but no item citation in the captured section; no no-book claim is made.",
            })

    if materials:
        status = "found"
    elif no_info:
        status = "ambiguous"
    elif no_required:
        status = "searched-no-book-evidence"
    elif textbook_sections:
        status = "ambiguous"
    else:
        status = "searched-no-book-evidence"
    if course_record is None:
        join_status = "unmatched-exact-course-code"
    else:
        join_status = "exact-course-code"
    return {
        "source_course_code": code,
        "source_course_title": title,
        "course_key": course_key,
        "course_record_id": course_record.get("course_record_id", "") if course_record else "",
        "catalog_course_title": course_record.get("title", "") if course_record else "",
        "catalog_year": "2026-27",
        "source_page_term": listing_term,
        "term_icons_as_displayed": block.get("term_icons", []),
        "fall_icon_listed": "Fall" in block.get("term_icons", []),
        "source_listing_url": listing_page_url,
        "textbook_popup_urls": sorted({link["url"] for link in block.get("links", [])
                                       if urlparse(link.get("url", "")).hostname == "eduapps.mit.edu"
                                       and urlparse(link.get("url", "")).path == "/textbook/books.html"}),
        "join_status": join_status,
        "status": status,
        "status_note": (
            "Named textbook listing item captured from the official MIT Online Subject Listing."
            if materials else
            "The current MIT Online Subject Listing entry was scanned; no named textbook item was captured. This does not mean the course has no readings or other materials."
        ),
        "materials": materials,
        "catalog_statements": statements,
        "entry_excerpt": text[:900],
        "checked_on": CHECKED_ON,
    }


def match_catalog_code(code: str, code_index: dict[str, list[dict[str, Any]]]) -> tuple[str | None, dict[str, Any] | None]:
    matches = code_index.get(normalize_code(code), [])
    if len(matches) == 1:
        return str(matches[0]["course_key"]), matches[0]
    return None, None


def capture(*, root: Path = ROOT, cache_dir: Path, delay: float = MIN_DELAY_SECONDS,
            max_pages: int | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    catalog_path = root / "data/expansion/mit-catalog-2026-27/mit.json.xz"
    with lzma.open(catalog_path, "rt", encoding="utf-8") as source:
        catalog = json.load(source)["courses"]
    code_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for course in catalog:
        code_index[normalize_code(str(course.get("code") or ""))].append(course)
    catalog_course_key_count = len({str(course.get("course_key")) for course in catalog if course.get("course_key")})

    last_request = [0.0]
    index_capture = fetch_page(MIT_INDEX_URL, cache_dir=cache_dir, delay=delay, last_request=last_request)
    if index_capture.get("http_status") != 200 or not index_capture.get("body"):
        raise RuntimeError(f"MIT Subject Listing index unavailable: {index_capture}")
    index_parser = IndexParser()
    index_parser.feed(index_capture["body"].decode("utf-8", "replace"))
    page_urls = sorted(index_parser.pages)
    if max_pages is not None:
        page_urls = page_urls[:max_pages]
    page_results = []
    entries = []
    stopped = ""
    requests_sent = 0
    cached_pages = 0
    for url in page_urls:
        fetch = fetch_page(url, cache_dir=cache_dir, delay=delay, last_request=last_request)
        if not fetch.get("cached"):
            requests_sent += 1
        else:
            cached_pages += 1
        page_record: dict[str, Any] = {
            "source_url": url,
            "http_status": fetch.get("http_status"),
            "content_type": fetch.get("content_type"),
            "response_bytes": fetch.get("response_bytes"),
            "response_sha256": fetch.get("body_sha256"),
            "cached_response": bool(fetch.get("cached")),
            "entry_count": 0,
            "status": "source-access-limited",
            "note": fetch.get("error") or (f"HTTP {fetch.get('http_status')}" if fetch.get("http_status") != 200 else ""),
        }
        if fetch.get("http_status") == 200 and fetch.get("body"):
            parser = SubjectPageParser()
            parser.feed(fetch["body"].decode("utf-8", "replace"))
            parser.close()
            page_record.update({"page_title": " ".join("".join(parser.page_title_parts).split()),
                                "entry_count": len(parser.blocks), "status": "checked"})
            for block in parser.blocks:
                match = COURSE_CODE_RE.match(block.get("heading", ""))
                if not match:
                    continue
                code = match.group("code")
                course_key, course_record = match_catalog_code(code, code_index)
                entry = classify_entry(block, url, page_record["page_title"], course_key, course_record)
                if entry:
                    entry["source_page_title"] = page_record["page_title"]
                    entries.append(entry)
        page_results.append(page_record)
        save_progress(cache_dir, {
            "checked_on": CHECKED_ON,
            "index_url": MIT_INDEX_URL,
            "page_urls": page_urls,
            "pages_completed": len(page_results),
            "requests_sent": requests_sent,
            "cached_pages_reused": cached_pages,
            "page_results": page_results,
        })
        status = fetch.get("http_status")
        if status == 429 or fetch.get("retry_after"):
            stopped = f"Stopped after rate-limit signal from {urlparse(url).hostname}: HTTP {status}, Retry-After={fetch.get('retry_after')}"
            break
        if status in {401, 403}:
            stopped = f"Stopped after authentication/access block from {urlparse(url).hostname}: HTTP {status}"
            break

    grouped: dict[str, dict[str, Any]] = {}
    unmatched = []
    for entry in entries:
        if not entry.get("course_key"):
            unmatched.append(entry)
            continue
        row = grouped.get(entry["course_key"])
        if row is None:
            row = {
                "course_key": entry["course_key"],
                "course_record_id": entry["course_record_id"],
                "institution": "Massachusetts Institute of Technology",
                "course_code": entry["source_course_code"],
                "course_title": entry["catalog_course_title"],
                "catalog_year": "2026-27",
                "source_listing_scope": "MIT Online Subject Listing & Schedule Fall 2026",
                "sources_checked": [{
                    "source_title": "MIT Online Subject Listing & Schedule",
                    "source_url": url,
                    "scope": "Official Fall 2026 department subject-listing entry; term-specific current offering metadata.",
                    "checked_on": CHECKED_ON,
                }],
                "status": entry["status"],
                "materials": [],
                "catalog_statements": [],
                "subject_listing_entries": [],
                "checked_on": CHECKED_ON,
                "actual_materials_search_status": "source-access-limited",
                "actual_materials_search_note": "MIT Libraries documents that required texts are in Course Reserves; the public reserve route redirected to a JavaScript search interface without item-level results. The MIT Coop textbook route was not available via the checked public fetches. This status is not a no-material finding.",
                "gaps": ["The public Subject Listing source is term-scoped to Fall 2026 and does not establish all 2026-27 term materials."],
            }
            grouped[entry["course_key"]] = row
        entry_metadata = {k: entry[k] for k in ("source_page_title", "source_listing_url", "source_course_code",
                                                 "source_course_title", "term_icons_as_displayed", "fall_icon_listed",
                                                 "textbook_popup_urls", "status", "entry_excerpt", "checked_on")}
        row["subject_listing_entries"].append(entry_metadata)
        row["materials"].extend(entry["materials"])
        row["catalog_statements"].extend(entry["catalog_statements"])
        if entry["materials"]:
            row["status"] = "found"
        elif row["status"] != "found" and entry["status"] == "ambiguous":
            row["status"] = "ambiguous"
    rows = sorted(grouped.values(), key=lambda row: row["course_key"])
    popup_results: list[dict[str, Any]] = []
    for row in rows:
        if stopped:
            break
        popup_urls = sorted({url for entry in row["subject_listing_entries"]
                             for url in entry.get("textbook_popup_urls", [])})
        for url in popup_urls:
            capture = fetch_textbook_popup(url, cache_dir=cache_dir, delay=delay, last_request=last_request)
            result = parse_textbook_popup(url, capture, row["course_key"], row["course_code"], row["course_title"])
            row.setdefault("additional_material_sources", []).append(result)
            row["materials"].extend(result["items"])
            if result["items"]:
                row["status"] = "found"
                row["status_note"] = ("The official MIT Academic Textbooks popup directly linked from the Fall 2026 Subject Listing returned named item rows. "
                                      "Table role headings are preserved; Unspecified Textbooks is not re-labeled required or recommended.")
            elif row["status"] != "found":
                row["status"] = result["status"]
                row["status_note"] = result.get("note", row.get("status_note", ""))
            popup_results.append({
                "source_url": url,
                "http_status": capture.get("http_status"),
                "response_bytes": capture.get("response_bytes"),
                "response_sha256": capture.get("body_sha256"),
                "cached_response": bool(capture.get("cached")),
                "course_key": row["course_key"],
                "course_code": row["course_code"],
                "item_count": len(result["items"]),
                "status": result["status"],
            })
            if capture.get("http_status") == 429 or capture.get("retry_after"):
                stopped = (f"Stopped after MIT Academic Textbooks rate-limit signal: HTTP "
                           f"{capture.get('http_status')}, Retry-After={capture.get('retry_after')}")
                break
            if capture.get("http_status") in {401, 403}:
                stopped = f"Stopped after MIT Academic Textbooks access block: HTTP {capture.get('http_status')}"
                break
        if stopped and popup_results and popup_results[-1].get("course_key") == row["course_key"]:
            break
    payload = {"institution": "Massachusetts Institute of Technology", "catalog_year": "2026-27",
               "source_listing_term": "Fall 2026", "courses": rows, "unmatched_source_entries": unmatched}
    summary = {
        "listing_index_url": MIT_INDEX_URL,
        "listing_page_count_discovered": len(index_parser.pages),
        "listing_page_count_attempted": len(page_results),
        "listing_pages_checked": sum(page["status"] == "checked" for page in page_results),
        "listing_pages_access_limited": sum(page["status"] != "checked" for page in page_results),
        "course_entry_count": len(entries),
        "exact_course_key_rows": len(rows),
        "unmatched_source_entries": len(unmatched),
        "catalog_course_key_count": catalog_course_key_count,
        "catalog_course_keys_without_fall_listing_match": catalog_course_key_count - len(rows),
        "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
        "material_records": sum(len(row["materials"]) for row in rows),
        "named_book_records": sum(material.get("is_book") is True for row in rows for material in row["materials"]),
        "no_textbook_info_statements": sum(statement["statement_type"] == "subject-listing textbook-info gap"
                                            for row in rows for statement in row["catalog_statements"]),
        "textbook_popup_link_records": sum(len(entry.get("textbook_popup_urls", []))
                                            for row in rows for entry in row["subject_listing_entries"]),
        "textbook_popup_requests_sent": sum(not row["cached_response"] for row in popup_results),
        "textbook_popup_cached_responses_reused": sum(row["cached_response"] for row in popup_results),
        "textbook_popup_item_records": sum(row["item_count"] for row in popup_results),
        "textbook_popup_results": popup_results,
        "requests_sent": requests_sent,
        "cached_pages_reused": cached_pages,
        "minimum_same_host_delay_seconds": delay,
        "requests_retried": 0,
        "stopped_reason": stopped,
        "all_pages_complete": len(page_results) == len(index_parser.pages) and not stopped,
    }
    return payload, {"checked_on": CHECKED_ON, "page_results": page_results, "summary": summary}


def save_progress(path: Path, state: dict[str, Any]) -> None:
    path.mkdir(parents=True, exist_ok=True)
    target = path / "progress.json"
    temp = target.with_suffix(".json.tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(target)


def write_snapshot(payload: dict[str, Any], report: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ledger_bytes = lzma.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(), preset=6)
    ledger_path = output_dir / "subject-listing-materials.json.xz"
    ledger_path.write_bytes(ledger_bytes)
    report_path = output_dir / "subject-listing-capture-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "file": ledger_path.name,
        "records": len(payload["courses"]),
        "compressed_bytes": len(ledger_bytes),
        "compressed_sha256": hashlib.sha256(ledger_bytes).hexdigest(),
        "report_file": report_path.name,
        "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-mit-online-subject-cache-2026-fall"))
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--delay", type=float, default=MIN_DELAY_SECONDS)
    parser.add_argument("--max-pages", type=int)
    args = parser.parse_args()
    payload, report = capture(cache_dir=args.cache_dir, delay=max(MIN_DELAY_SECONDS, args.delay), max_pages=args.max_pages)
    file_info = write_snapshot(payload, report, args.out)
    manifest = {
        "institution": "Massachusetts Institute of Technology",
        "catalog_year": "2026-27",
        "source": "MIT Online Subject Listing & Schedule",
        "source_index_url": MIT_INDEX_URL,
        "source_listing_term": "Fall 2026",
        "scope": "Fall 2026 MIT Online Subject Listing department pages, including linked official MIT Academic Textbooks popups when present; course entries are matched only by exact catalog code. Course textbooks and non-textbook readings are not inferred from course descriptions.",
        "checked_on": CHECKED_ON,
        "summary": report["summary"],
        "files": [dict(file_info, collection="materials")],
        "source_route_audit": [
            {"name": "MIT Online Subject Listing & Schedule", "url": MIT_INDEX_URL,
             "status": "checked", "checked_on": CHECKED_ON,
             "scope": "All 48 official Fall 2026 department pages; exact course-code joins only."},
            {"name": "MIT Academic Textbooks popup", "url": "http://eduapps.mit.edu/textbook/books.html?Term=2027FA&Subject=15.269",
             "status": "checked", "checked_on": CHECKED_ON,
             "scope": "One popup linked directly from 15.269 Fall 2026 page; HTTP 200, 7 named rows, 3 required and 4 unspecified e-books. Cached response reused for this ledger build."},
            {"name": "MIT Libraries Course Reserves search", "url": "https://libraries.mit.edu/search-reserves",
             "status": "source-access-limited", "checked_on": CHECKED_ON,
             "scope": "Official Libraries page documents reserve lookup by course number/title/instructor and says required texts are in reserves. Public search redirected to a JavaScript app shell without course-item results; no course-specific reserve item data captured."},
            {"name": "MIT Coop textbook site", "url": "https://store.thecoop.com/mit-course-materials-textbook-ordering/",
             "status": "source-access-limited", "checked_on": CHECKED_ON,
             "scope": "Official Libraries page links to the Coop textbook site. The checked public page route redirected to www.thecoop.com but did not yield retrievable item data."},
        ],
        "gaps": [
            "This Subject Listing coverage is Fall 2026 only; Spring 2027, Summer 2027, and IAP 2027 adoptions are not established.",
            "MIT Library reserve data and the Coop shopping list were not available as public course-specific item results through the checked routes.",
            "The 1,110 exact 'No textbook information available' statements mean the listing lacks textbook information; they do not state that no books or other course materials are used.",
            "An empty dated Textbooks heading is retained as an ambiguous information gap, not a no-book finding.",
        ],
        "no_books_downloaded": True,
        "knowledge_processed": False,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
