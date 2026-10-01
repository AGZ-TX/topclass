#!/usr/bin/env python3
"""Capture publicly listed Cornell Library course-reserve metadata.

The Cornell Library's public Course Reserves page populates a course selector
and reserve-item table through its public WordPress AJAX client. This importer
follows those page calls, records bibliographic metadata only, and joins reserve
course codes to the official Cornell annual catalog/roster keys when they match
exactly. A reserve listing is not treated as proof that an item is required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

try:
    from .cornell_materials import _canonical_isbn
except ImportError:
    from cornell_materials import _canonical_isbn

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATHS = (
    ROOT / "data" / "expansion" / "cornell-roster-2026-27" / "cornell.json.xz",
    ROOT / "data" / "expansion" / "cornell-catalog-2026-27" / "cornell-catalog.json.xz",
)
PAGE_URL = "https://www.library.cornell.edu/study/course-reserves/"
AJAX_URL = "https://www.library.cornell.edu/wp-admin/admin-ajax.php"
USER_AGENT = "Topclass public course materials research/0.5 (course catalog citations)"
COURSE_CODE_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{1,8})\s*([0-9]{3,4}[A-Z]?)(?![A-Z0-9])", re.I)
DEFAULT_OUT = ROOT / "data" / "expansion" / "cornell-library-reserves-2026-27"
DEFAULT_CACHE = Path("/tmp/topclass-cornell-library-reserves-cache")


class SourceError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None,
                 retry_after: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def load_course_keys(paths: tuple[Path, ...] = CATALOG_PATHS) -> set[str]:
    keys: set[str] = set()
    for path in paths:
        with lzma.open(path, "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        keys.update(str(row["course_key"]) for row in payload.get("courses", [])
                     if row.get("course_key"))
    return keys


def course_key_matches(course_number: str, available_keys: set[str]) -> tuple[list[str], list[str]]:
    """Return exact subject/number matches and all parsed course-code candidates."""
    candidates = []
    for match in COURSE_CODE_RE.finditer(course_number or ""):
        key = f"cornell:{match.group(1).upper()}:{match.group(2).upper()}"
        if key not in candidates:
            candidates.append(key)
    return [key for key in candidates if key in available_keys], candidates


def _course_page_nonce() -> str:
    request = urllib.request.Request(PAGE_URL, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            html = response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SourceError(f"Could not load the public course-reserves page: {exc}") from exc
    match = re.search(r"var my_ajax_obj\s*=\s*(\{[^;]+\});", html)
    if not match:
        raise SourceError("The public course-reserves page did not expose its AJAX client configuration")
    try:
        config = json.loads(match.group(1))
        if config.get("ajax_url") != AJAX_URL or not config.get("nonce"):
            raise ValueError("unexpected AJAX URL or missing nonce")
        return str(config["nonce"])
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise SourceError(f"Could not read course-reserves page configuration: {exc}") from exc


class CornellReservesClient:
    """Respectful client for the exact public requests made by Cornell's page."""

    def __init__(self, cache_dir: Path = DEFAULT_CACHE, delay: float = 1.0) -> None:
        self.cache_dir = cache_dir
        self.delay = max(0.0, delay)
        self.last_request = 0.0
        self.request_count = 0
        self.cache_hits = 0
        self.nonce = ""
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _get(self, params: dict[str, Any]) -> Any:
        if not self.nonce:
            self.nonce = _course_page_nonce()
        query = {"_ajax_nonce": self.nonce, **params}
        url = AJAX_URL + "?" + urllib.parse.urlencode(query)
        wait = self.delay - (time.monotonic() - self.last_request)
        if wait > 0:
            time.sleep(wait)
        request = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                status = response.status
                retry_after = response.headers.get("Retry-After")
                raw = response.read(20_000_001)
        except urllib.error.HTTPError as exc:
            self.last_request = time.monotonic()
            self.request_count += 1
            raise SourceError(f"Cornell Library reserves returned HTTP {exc.code}", status=exc.code,
                              retry_after=exc.headers.get("Retry-After")) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            self.last_request = time.monotonic()
            self.request_count += 1
            raise SourceError(f"Cornell Library reserves request failed: {exc}") from exc
        self.last_request = time.monotonic()
        self.request_count += 1
        if retry_after:
            raise SourceError("Cornell Library reserves signaled Retry-After; pass stopped without retry",
                              status=status, retry_after=retry_after)
        if status < 200 or status >= 300:
            raise SourceError(f"Cornell Library reserves returned HTTP {status}", status=status)
        if len(raw) > 20_000_000:
            raise SourceError("Cornell Library reserves response exceeded 20 MB", status=status)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SourceError(f"Cornell Library reserves returned invalid JSON: {exc}", status=status) from exc

    def get_cached(self, cache_name: str, params: dict[str, Any]) -> Any:
        cache_path = self.cache_dir / cache_name
        if cache_path.exists():
            self.cache_hits += 1
            try:
                return json.loads(cache_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise SourceError(f"Invalid cached Cornell reserves response {cache_name}: {exc}") from exc
        value = self._get(params)
        cache_path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
                              encoding="utf-8")
        return value


def _material_record(course: dict[str, Any], item: dict[str, Any], checked_on: str) -> dict[str, Any]:
    title = " ".join(str(item.get("title") or "").split())
    article_title = " ".join(str(item.get("articleTitle") or "").split())
    author = " ".join(str(item.get("author") or "").split())
    editor = " ".join(str(item.get("editor") or "").split())
    edition = " ".join(str(item.get("edition") or "").split())
    item_format = " ".join(str(item.get("itemFormat") or "").split())
    item_type = " ".join(str(item.get("itemType") or "").split())
    normalized_format = re.sub(r"[^a-z]", "", item_format.casefold())
    is_book = normalized_format in {"book", "ebook", "electronicbook"}
    resource_type = item_format or ("Monograph" if item_type.casefold() == "mon" else
                                    item_type or "Course reserve item")
    source_identifier = " ".join(str(item.get("isxn") or "").split())
    isbn = source_identifier if _canonical_isbn(source_identifier) else ""
    citation = title
    if author:
        citation += f" / {author}"
    if editor:
        citation += f" / editor: {editor}"
    if edition:
        citation += f" / {edition}"
    if isbn:
        citation += f" / ISBN {isbn}"
    if article_title:
        citation += f" / assigned portion: {article_title}"
    if item.get("pages") and str(item["pages"]) not in {"?", ""}:
        citation += f" / pp. {item['pages']}"
    excerpt = citation or title or article_title
    return {
        "reserve_item_id": str(item.get("id") or ""),
        "resource_type": resource_type,
        "is_book_format": is_book,
        "exact_source_title_or_citation": title or article_title,
        "resource_title": title or article_title,
        "article_title_or_assigned_portion": article_title,
        "authors": author,
        "editor": editor,
        "edition": edition,
        "isbn": isbn,
        "source_identifier": source_identifier,
        "call_number": " ".join(str(item.get("callnumber") or "").split()),
        "assignment_role": "Course reserve listing; required/optional status not established",
        "source_url": PAGE_URL,
        "source_item_link": str(item.get("link") or ""),
        "source_course_number": course.get("courseNumber", ""),
        "source_course_name": str(course.get("courseName") or "").strip(),
        "source_instructor": course.get("instructor", ""),
        "source_term": course.get("semester", ""),
        "library_course_id": str(course.get("id") or ""),
        "evidence_excerpt": excerpt,
        "evidence_location": f"Public course-reserves list: {course.get('displayCourseNumber') or course.get('courseNumber', '')}",
        "item_format": item_format,
        "item_type": item_type,
        "document_type": item.get("documentType", ""),
        "publisher": item.get("publisher", ""),
        "publication_date": item.get("pubDate", ""),
        "pages": item.get("pages", ""),
        "location": item.get("location", ""),
        "checked_on": checked_on,
        "recurrence_eligible": bool(title or article_title),
        "recurrence_key": (f"isbn:{_canonical_isbn(source_identifier)}" if isbn else
                           f"citation:{title.casefold()}|{author.casefold()}|{edition.casefold()}" if title else ""),
        "source_scope": "Library reserve listing records availability as a reserve item; it does not establish required/optional course status or a complete reading list.",
    }


def build_payload(courses: list[dict[str, Any]], item_responses: dict[str, Any],
                  available_keys: set[str], *, checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    rows = []
    course_material_rows = []
    for course in courses:
        course_number = str(course.get("courseNumber") or "")
        matched, candidates = course_key_matches(course_number, available_keys)
        reserve_id = str(course.get("id") or "")
        response = item_responses.get(reserve_id) or {}
        raw_items = response.get("reserveItemList") or []
        items = [_material_record(course, item, checked_on)
                 for item in raw_items if isinstance(item, dict)]
        rows.append({
            "institution": "Cornell University",
            "reserve_course_id": reserve_id,
            "course_number": course_number,
            "course_title": str(course.get("courseName") or "").strip(),
            "instructor": course.get("instructor", ""),
            "term": course.get("semester", ""),
            "selector_reported_item_count": int(course.get("numItems") or 0),
            "matched_course_keys": matched,
            "parsed_course_key_candidates": candidates,
            "course_match_status": "exact-course-code-match" if matched else "unmatched-course-code",
            "item_count": len(items),
            "items": items,
            "source_url": PAGE_URL,
            "source_scope": "Public Cornell University Library course reserve list; distinct from bookstore adoption evidence.",
            "checked_on": checked_on,
        })
        if matched:
            for course_key in matched:
                course_material_rows.append({
                    "course_key": course_key,
                    "institution": "Cornell University",
                    "code": course_number,
                    "title": str(course.get("courseName") or "").strip(),
                    "catalog_year": "2026-27",
                    "term": course.get("semester", ""),
                    "status": "found" if items else "ambiguous",
                    "actual_materials_search_status": "found" if items else "ambiguous",
                    "status_evidence": (
                        "The public Cornell University Library course-reserves selector exposed named reserve items. "
                        "The listing does not establish required/optional status or a complete course reading list."
                        if items else
                        "The course appeared in the public reserve selector, but no item record was returned; this is not a no-books finding."
                    ),
                    "checked_on": checked_on,
                    "materials": items,
                    "sources_checked": [{
                        "source_title": "Cornell University Library Course Reserves for Students",
                        "source_url": PAGE_URL,
                        "source_course_id": reserve_id,
                        "source_course_number": course_number,
                        "source_term": course.get("semester", ""),
                        "evidence_location": f"Public course-reserves list: {course.get('displayCourseNumber') or course_number}",
                        "evidence_excerpt": f"Reserve selector lists {len(items)} item record(s) for this course." if items else "No item record returned for this reserve-selector course.",
                        "source_scope": "Public library reserve listing; not a complete reading list and not proof of required/optional status.",
                        "checked_on": checked_on,
                    }],
                    "gaps": [
                        "A course-reserve list may cover only selected materials; required/optional status is not established.",
                        "Digital or instructor-provided readings may be available only inside the course Canvas site.",
                    ],
                    "knowledge_processed": False,
                })
    matched_keys = {key for row in rows for key in row["matched_course_keys"]}
    book_items = [item for row in rows for item in row["items"] if item["is_book_format"]]
    all_items = [item for row in rows for item in row["items"]]
    manifest = {
        "institution": "Cornell University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "source_title": "Cornell University Library public Course Reserves selector",
        "source_url": PAGE_URL,
        "source_actions": ["cu_ares_get_courses", "cu_ares_get_items"],
        "source_scope": "All courses exposed by the public Library reserve selector when checked. Each reserve course was matched only by explicit subject/course number against the official Cornell 2026-27 catalog and Fall roster keys.",
        "reserve_course_records": len(rows),
        "exact_course_code_matched_records": sum(bool(row["matched_course_keys"]) for row in rows),
        "unmatched_course_records": sum(not row["matched_course_keys"] for row in rows),
        "distinct_matched_catalog_identities": len(matched_keys),
        "course_identity_links": len(course_material_rows),
        "reserve_item_records": sum(len(row["items"]) for row in rows),
        "selector_reported_item_records": sum(row["selector_reported_item_count"] for row in rows),
        "course_item_count_mismatch_records": sum(
            row["item_count"] != row["selector_reported_item_count"] for row in rows
        ),
        "explicit_book_format_records": len(book_items),
        "book_chapter_records": sum(
            re.sub(r"[^a-z]", "", item["item_format"].casefold()) == "bookchapter"
            for item in all_items
        ),
        "resource_format_counts": dict(sorted(Counter(
            item["item_format"] or "format not stated" for item in all_items
        ).items())),
        "book_resource_ids": len({item["recurrence_key"] for item in book_items if item["recurrence_key"]}),
        "term_counts": dict(sorted(Counter(row["term"] for row in rows).items())),
        "sources": [{
            "source_title": "Cornell University Library Course Reserves for Students",
            "url": PAGE_URL,
            "scope": "The public page exposes a course selector and reserve-item table. Item title, author, edition, item format, and identifiers are metadata from that selector; digital reserve links can lead to Canvas or licensed resources.",
        }],
        "limitations": [
            "A library reserve listing does not prove that an item is required or optional, or that it is the complete reading list.",
            "The reserve selector contained only the course terms reported in term_counts at capture time; other terms and library collections may be absent.",
            "Some selector-reported item totals differ from the individual item responses; both counts and per-course rows are preserved for review.",
            "Electronic reserve material access may be limited to students enrolled in the course or to Cornell NetID holders.",
            "Unmatched reserve rows are preserved but not linked to catalog courses through title similarity alone.",
            "Bibliographic metadata only; reserve content and books were not downloaded.",
        ],
        "request_policy": "Uses the requests exposed by the public page, spaced at least one second apart, caches each successful course response, and stops without retry on errors or Retry-After.",
        "files": [],
    }
    unmatched_rows = [row for row in rows if not row["matched_course_keys"]]
    return {
        "institution": "Cornell University",
        "materials": course_material_rows,
        "reserve_selector_records": rows,
        "unmatched_reserve_records": unmatched_rows,
    }, manifest


def run_research(client: CornellReservesClient, available_keys: set[str], *, checked_on: str,
                 limit: int | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    course_data = client.get_cached(f"course-list-all-{checked_on}.json", {
        "action": "cu_ares_get_courses", "library": "all",
    })
    courses = course_data.get("courseList")
    if not isinstance(courses, list):
        raise SourceError("Public course-reserves response did not contain a courseList")
    if limit is not None:
        courses = courses[:limit]
    item_responses = {}
    for index, course in enumerate(courses, start=1):
        reserve_id = str(course.get("id") or "")
        if not reserve_id:
            raise SourceError("Course-reserves selector returned a course without an ID")
        item_responses[reserve_id] = client.get_cached(f"items-{reserve_id}-{checked_on}.json", {
            "action": "cu_ares_get_items", "library": "all", "course": reserve_id,
        })
        if index % 25 == 0:
            print(f"Fetched {index}/{len(courses)} public course reserve lists", flush=True)
    return build_payload(courses, item_responses, available_keys, checked_on=checked_on)


def write_payload(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    compressed = lzma.compress(raw, preset=6)
    filename = "cornell-library-reserves.json.xz"
    (out_dir / filename).write_bytes(compressed)
    manifest["files"] = [{
        "file": filename,
        "collection": "materials",
        "records": len(payload["materials"]),
        "compressed_bytes": len(compressed),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        client = CornellReservesClient(args.cache_dir, args.delay)
        payload, manifest = run_research(client, load_course_keys(), checked_on=args.checked_on, limit=args.limit)
        manifest["request_stats"] = {"http_requests": client.request_count, "cache_hits": client.cache_hits,
                                     "minimum_request_spacing_seconds": args.delay}
        write_payload(args.out, payload, manifest)
        print(json.dumps({key: value for key, value in manifest.items() if key != "files"}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError, SourceError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
