#!/usr/bin/env python3
"""Import Cornell's public 2026-27 annual University Catalog course pages.

This annual catalog source is kept separate from the term-specific Class
Roster. An annual catalog entry is not evidence that a course is scheduled in
Fall 2026 or any other term.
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
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOG_YEAR = "2026-27"
CATALOG_HOME = "https://courses.cornell.edu/"
COURSE_INDEX_URL = "https://courses.cornell.edu/courses/"
FULL_CATALOG_PDF_URL = "https://courses.cornell.edu/pdf/Cornell%20University%20Catalog%202026-2027.pdf"
DEFAULT_OUT = ROOT / "data" / "expansion" / "cornell-catalog-2026-27"
FALL_ROSTER_DIR = ROOT / "data" / "expansion" / "cornell-roster-2026-27"
MAX_PAGE_BYTES = 20_000_000
USER_AGENT = "Mozilla/5.0 (compatible; Topclass catalog research/0.5)"
CODE_RE = re.compile(r"\b[A-Z][A-Z0-9&-]{0,11}\s+\d{1,5}[A-Za-z]?(?:\.\d+)?\b")
COURSE_CODE_RE = re.compile(r"^([A-Z][A-Z0-9&-]{0,11})\s+([A-Z0-9][A-Z0-9.-]*)$")

FIELD_NAMES = {
    "courseblockextra": "description",
    "detail-code": "raw_course_code",
    "detail-title": "title",
    "detail-hours_html": "credits_text",
    "detail-prerequisites": "prerequisites",
    "detail-corequisites": "corequisites",
    "detail-forbidden_overlaps": "forbidden_overlaps",
    "detail-recommended_prerequisites": "recommended_prerequisites",
    "detail-enrollment_priority": "enrollment_information",
    "detail-offering": "last_terms_offered_text",
    "detail-outcomes": "learning_outcomes",
    "detail-crosslisted_with": "crosslisted_with_text",
    "detail-distribution_requirements": "distribution_requirements",
    "detail-college_requirements": "college_requirements",
    "detail-grading_basis": "grading_basis",
    "detail-components": "components",
}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
             "meta", "param", "source", "track", "wbr"}


class CatalogError(RuntimeError):
    def __init__(self, message: str, *, url: str, status: int | None = None,
                 retry_after: str | None = None) -> None:
        super().__init__(message)
        self.url = url
        self.status = status
        self.retry_after = retry_after


class CourseIndexParser(HTMLParser):
    """Read the annual catalog's alphabetical list of department course pages."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = 0
        self.href = ""
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "main":
            self.in_main += 1
        if self.in_main and tag == "a":
            href = values.get("href") or ""
            if re.fullmatch(r"/courses/[^/]+/", href):
                self.href = href
                self.parts = []

    def handle_data(self, data: str) -> None:
        if self.href:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.href:
            label = " ".join("".join(self.parts).replace("\u200b", "").split())
            self.links.append((self.href, label))
            self.href, self.parts = "", []
        if tag == "main" and self.in_main:
            self.in_main -= 1


class CourseBlockParser(HTMLParser):
    """Capture CourseLeaf fields and reference links within annual course blocks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, Any]] = []
        self.current: dict[str, Any] | None = None
        self.div_depth = 0
        self.field_stack: list[dict[str, Any]] = []
        self.element_stack: list[tuple[str, set[str]]] = []
        self.anchor: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "div" and "courseblock" in classes and self.current is None:
            self.current = {"fields": defaultdict(list), "related_links": []}
            self.div_depth = 1
        elif self.current is not None and tag == "div":
            self.div_depth += 1

        if self.current is None:
            return
        if tag not in VOID_TAGS:
            self.element_stack.append((tag, classes))
        for class_name in classes:
            field_name = FIELD_NAMES.get(class_name)
            if field_name is None and class_name.startswith("detail-"):
                field_name = class_name[len("detail-"):]
            if field_name:
                self.field_stack.append({"tag": tag, "depth": len(self.element_stack),
                                         "name": field_name, "parts": []})
        if tag == "a":
            self.anchor = {
                "href": values.get("href") or "",
                "title": values.get("title") or "",
                "class": values.get("class") or "",
                "field": self.field_stack[-1]["name"] if self.field_stack else "",
                "parts": [],
            }

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self.current is None:
            return
        for field in self.field_stack:
            field["parts"].append(data)
        if self.anchor is not None:
            self.anchor["parts"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        if tag == "a" and self.anchor is not None:
            item = dict(self.anchor)
            item["text"] = " ".join("".join(item.pop("parts")).split())
            if item["href"] or item["text"]:
                self.current["related_links"].append(item)
            self.anchor = None
        current_depth = len(self.element_stack)
        for index in range(len(self.field_stack) - 1, -1, -1):
            if (self.field_stack[index]["tag"] == tag and
                    self.field_stack[index]["depth"] == current_depth):
                field = self.field_stack.pop(index)
                text = " ".join("".join(field["parts"]).replace("\u200b", "").split())
                if text:
                    self.current["fields"][field["name"]].append(text)
                break
        classes: set[str] = set()
        if self.element_stack and self.element_stack[-1][0] == tag:
            _, classes = self.element_stack.pop()
        if tag == "div":
            self.div_depth -= 1
            if self.div_depth == 0 and "courseblock" in classes:
                self.rows.append({
                    "fields": {key: " ".join(values) for key, values in self.current["fields"].items()},
                    "related_links": self.current["related_links"],
                })
                self.current = None
                self.field_stack = []
                self.element_stack = []
                self.anchor = None


def _clean(value: str) -> str:
    return " ".join((value or "").replace("\u200b", "").replace("\xa0", " ").split())


def index_pages(html: str, *, index_url: str = COURSE_INDEX_URL) -> list[dict[str, str]]:
    parser = CourseIndexParser()
    parser.feed(html)
    pages = []
    seen: set[str] = set()
    for path, label in parser.links:
        if path in seen:
            continue
        seen.add(path)
        match = re.search(r"\(([A-Z][A-Z0-9&-]{0,11})\)\s*$", label)
        pages.append({
            "url": urljoin(index_url, path),
            "path": path,
            "department": _clean(label),
            "subject_code": match.group(1) if match else "",
            "subject_code_status": "parsed" if match else "needs-review",
        })
    return pages


def load_roster_keys(directory: Path = FALL_ROSTER_DIR) -> set[str]:
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        return set()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    keys = set()
    for entry in manifest.get("files", []):
        raw = (directory / entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["compressed_sha256"]:
            raise ValueError(f"Fall 2026 roster SHA-256 mismatch: {entry['file']}")
        payload = json.loads(lzma.decompress(raw))
        courses = payload.get("courses", [])
        if len(courses) != entry["records"]:
            raise ValueError(f"Fall 2026 roster record-count mismatch: {entry['file']}")
        keys.update(row["course_key"] for row in courses if row.get("course_key"))
    return keys


def course_identity(raw_code: str, title: str, department: dict[str, str]) -> tuple[str, str, str, str]:
    raw_code = _clean(raw_code).rstrip("- ").strip()
    match = COURSE_CODE_RE.fullmatch(raw_code)
    if match:
        subject_code, catalog_number = match.groups()
        subject_code = subject_code.upper()
        return f"cornell:{subject_code}:{catalog_number}", f"{subject_code} {catalog_number}", subject_code, catalog_number
    # Preserve even a malformed source row with an auditable fallback key.
    identity = "\x1f".join((department.get("subject_code", ""), raw_code, _clean(title)))
    suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
    return f"cornell:catalog-unparsed:{suffix}", raw_code, department.get("subject_code", ""), ""


def _field(fields: dict[str, str], name: str) -> str:
    return _clean(fields.get(name, ""))


def _courses_from_links(links: list[dict[str, Any]], *, field: str) -> list[dict[str, str]]:
    result = []
    seen = set()
    for link in links:
        if link.get("field") != field:
            continue
        match = CODE_RE.search(_clean(link.get("title", "") + " " + link.get("text", "")))
        code = _clean(match.group(0)) if match else ""
        item = {"code": code, "label": _clean(link.get("text", "")),
                "href": str(link.get("href", ""))}
        marker = json.dumps(item, sort_keys=True, ensure_ascii=False)
        if marker not in seen:
            result.append(item)
            seen.add(marker)
    return result


def normalize_course_block(block: dict[str, Any], department: dict[str, str], *,
                           checked_on: str) -> dict[str, Any]:
    fields = block.get("fields", {})
    raw_code = _field(fields, "raw_course_code")
    title = _field(fields, "title")
    key, code, subject_code, catalog_number = course_identity(raw_code, title, department)
    parse_status = "parsed" if catalog_number and title else "needs-review"
    links = block.get("related_links", [])
    crosslisted = _courses_from_links(links, field="crosslisted_with_text")
    source_url = department["url"]
    catalog_fields = {name: _field(fields, name) for name in sorted(fields) if _field(fields, name)}
    return {
        "course_key": key,
        "course_record_id": key,
        "institution": "Cornell University",
        "source_kind": "annual_catalog_course_description",
        "code": code,
        "raw_course_code": raw_code,
        "catalog_number": catalog_number,
        "title": title,
        "description": _field(fields, "description"),
        "subject_code": subject_code,
        "catalog_subject_code": department.get("subject_code", ""),
        "catalog_department": department.get("department", ""),
        "departments": [{"name": department.get("department", ""),
                         "subject_code": department.get("subject_code", ""),
                         "source_url": source_url}],
        "credits_text": _field(fields, "credits_text"),
        "prerequisites": _field(fields, "prerequisites"),
        "corequisites": _field(fields, "corequisites"),
        "forbidden_overlaps": _field(fields, "forbidden_overlaps"),
        "recommended_prerequisites": _field(fields, "recommended_prerequisites"),
        "enrollment_information": _field(fields, "enrollment_information"),
        "distribution_requirements": _field(fields, "distribution_requirements"),
        "college_requirements": _field(fields, "college_requirements"),
        "grading_basis": _field(fields, "grading_basis"),
        "components": _field(fields, "components"),
        "learning_outcomes": _field(fields, "learning_outcomes"),
        "last_terms_offered": _field(fields, "last_terms_offered_text"),
        "cross_listing": {
            "catalog_crosslisted": bool(crosslisted),
            "catalog_crosslistings": crosslisted,
        },
        "related_catalog_links": links,
        "catalog_fields": catalog_fields,
        "catalog_year": CATALOG_YEAR,
        "catalog_entry_scope": "Annual catalog description; not proof of a term-specific scheduled offering.",
        "offering_status": "catalog-only; term schedule not established by this annual source",
        "source_url": source_url,
        "source_urls": [source_url],
        "checked_on": checked_on,
        "source_page_last_modified": department.get("last_modified", ""),
        "source_page_etag": department.get("etag", ""),
        "parse_status": parse_status,
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this annual catalog import",
        "knowledge_processed": False,
    }


class CornellCatalogClient:
    """Small public-page fetcher with cache-first behavior and no retries."""

    def __init__(self, cache_dir: Path, *, delay: float = 0.25) -> None:
        self.cache_dir = cache_dir
        self.delay = max(0.0, delay)
        self.last_request = 0.0
        self.request_count = 0
        self.cache_hits = 0
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get(self, url: str) -> tuple[str, dict[str, Any]]:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        html_path = self.cache_dir / f"{digest}.html"
        metadata_path = self.cache_dir / f"{digest}.json"
        if html_path.exists() and metadata_path.exists():
            self.cache_hits += 1
            return html_path.read_text(encoding="utf-8"), json.loads(metadata_path.read_text(encoding="utf-8"))
        wait = self.delay - (time.monotonic() - self.last_request)
        if wait > 0:
            time.sleep(wait)
        request = Request(url, headers={"User-Agent": USER_AGENT,
                                        "Accept": "text/html,application/pdf,*/*"})
        try:
            with urlopen(request, timeout=45) as response:
                raw = response.read(MAX_PAGE_BYTES + 1)
                status = response.status
                headers = response.headers
        except HTTPError as exc:
            self.last_request = time.monotonic()
            self.request_count += 1
            raise CatalogError(f"Cornell annual catalog returned HTTP {exc.code}", url=url,
                               status=exc.code, retry_after=exc.headers.get("Retry-After")) from exc
        except (URLError, TimeoutError) as exc:
            self.last_request = time.monotonic()
            self.request_count += 1
            raise CatalogError(f"Cornell annual catalog request failed: {exc}", url=url) from exc
        self.last_request = time.monotonic()
        self.request_count += 1
        if status != 200:
            raise CatalogError(f"Cornell annual catalog returned HTTP {status}", url=url,
                               status=status, retry_after=headers.get("Retry-After"))
        if headers.get("Retry-After"):
            raise CatalogError("Cornell annual catalog signaled Retry-After; stopped without retry",
                               url=url, status=status, retry_after=headers.get("Retry-After"))
        if len(raw) > MAX_PAGE_BYTES:
            raise CatalogError(f"Page exceeded {MAX_PAGE_BYTES} bytes", url=url, status=status)
        text = raw.decode("utf-8", "replace")
        metadata = {
            "url": url,
            "http_status": status,
            "content_type": headers.get("Content-Type", ""),
            "content_length": len(raw),
            "response_sha256": hashlib.sha256(raw).hexdigest(),
            "last_modified": headers.get("Last-Modified", ""),
            "etag": headers.get("ETag", ""),
        }
        html_path.write_text(text, encoding="utf-8")
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return text, metadata


def _merge_course(prior: dict[str, Any], incoming: dict[str, Any]) -> None:
    for url in incoming["source_urls"]:
        if url not in prior["source_urls"]:
            prior["source_urls"].append(url)
    known_departments = {json.dumps(value, sort_keys=True, ensure_ascii=False)
                         for value in prior.get("departments", [])}
    for department in incoming.get("departments", []):
        marker = json.dumps(department, sort_keys=True, ensure_ascii=False)
        if marker not in known_departments:
            prior.setdefault("departments", []).append(department)
            known_departments.add(marker)
    known_links = {json.dumps(value, sort_keys=True, ensure_ascii=False)
                   for value in prior.get("related_catalog_links", [])}
    for link in incoming.get("related_catalog_links", []):
        marker = json.dumps(link, sort_keys=True, ensure_ascii=False)
        if marker not in known_links:
            prior.setdefault("related_catalog_links", []).append(link)
            known_links.add(marker)
    for code in incoming.get("cross_listing", {}).get("catalog_crosslistings", []):
        existing = prior.setdefault("cross_listing", {}).setdefault("catalog_crosslistings", [])
        marker = json.dumps(code, sort_keys=True, ensure_ascii=False)
        if marker not in {json.dumps(value, sort_keys=True, ensure_ascii=False) for value in existing}:
            existing.append(code)
    if prior.get("description") != incoming.get("description") or prior.get("title") != incoming.get("title"):
        prior.setdefault("catalog_record_variants", []).append({
            "title": incoming.get("title", ""),
            "description": incoming.get("description", ""),
            "source_url": incoming.get("source_url", ""),
        })
        prior["parse_status"] = "needs-review"
    differing_fields = {name: value for name, value in incoming.get("catalog_fields", {}).items()
                        if value and value != prior.get("catalog_fields", {}).get(name, "")}
    if differing_fields:
        prior.setdefault("catalog_field_variants", []).append({
            "source_url": incoming.get("source_url", ""),
            "fields": differing_fields,
        })
    prior["source_urls"] = sorted(prior["source_urls"])
    prior["source_url"] = prior["source_urls"][0]
    prior["cross_listing"]["catalog_crosslisted"] = bool(
        prior["cross_listing"].get("catalog_crosslistings"))


def import_catalog(*, client: CornellCatalogClient,
                   checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    index_html, index_meta = client.get(COURSE_INDEX_URL)
    if "2026-2027 Edition" not in index_html or "Cornell University 2026-2027 Catalog" not in index_html:
        raise RuntimeError("Cornell course index did not identify the 2026-2027 University Catalog edition")
    pages = index_pages(index_html)
    if not pages:
        raise RuntimeError("Cornell 2026-27 course-description index returned no department pages")
    by_key: dict[str, dict[str, Any]] = {}
    page_stats: list[dict[str, Any]] = []
    source_course_rows = 0
    malformed_rows = 0
    failed_pages: list[dict[str, Any]] = []
    stop_failure: dict[str, Any] | None = None
    for page_index, page in enumerate(pages, start=1):
        try:
            page_html, metadata = client.get(page["url"])
        except CatalogError as exc:
            failure = {"url": exc.url, "message": str(exc), "http_status": exc.status,
                       "retry_after": exc.retry_after}
            failed_pages.append(failure)
            if exc.status in {403, 429} or exc.retry_after:
                stop_failure = failure
                for pending in pages[page_index:]:
                    failed_pages.append({"url": pending["url"],
                                         "message": "Not queried after the catalog source signaled an access/rate limit.",
                                         "http_status": None})
                break
            continue
        page["last_modified"] = metadata.get("last_modified", "")
        page["etag"] = metadata.get("etag", "")
        parser = CourseBlockParser()
        parser.feed(page_html)
        parsed_count = 0
        for block in parser.rows:
            record = normalize_course_block(block, page, checked_on=checked_on)
            if not record["title"] or not record["raw_course_code"]:
                malformed_rows += 1
            source_course_rows += 1
            parsed_count += 1
            prior = by_key.get(record["course_key"])
            if prior is None:
                by_key[record["course_key"]] = record
            else:
                _merge_course(prior, record)
        page_stats.append({"subject_code": page.get("subject_code", ""),
                           "department": page["department"], "source_url": page["url"],
                           "http_status": metadata["http_status"],
                           "last_modified": metadata["last_modified"],
                           "etag": metadata["etag"],
                           "response_bytes": metadata["content_length"],
                           "course_blocks": parsed_count})
        if page_index % 25 == 0:
            print(f"Imported Cornell annual catalog pages: {page_index}/{len(pages)}", flush=True)

    rows = list(by_key.values())
    rows.sort(key=lambda row: (row["subject_code"], row["catalog_number"], row["title"]))
    roster_keys = load_roster_keys()
    catalog_keys = {row["course_key"] for row in rows}
    bad_keys = [row["course_key"] for row in rows if row["parse_status"] != "parsed"]
    duplicate_source_rows = source_course_rows - len(rows)
    unmatched_subject_pages = [page for page in pages if not page.get("subject_code")]
    manifest = {
        "institution": "Cornell University",
        "catalog_year": CATALOG_YEAR,
        "source_kind": "official annual University Catalog Course Descriptions pages",
        "source_scope": "Cornell's 2026-27 University Catalog course-description index and its linked academic subject pages for Cornell Ithaca and Cornell Tech catalog units. This is an annual catalog, not a term schedule.",
        "checked_on": checked_on,
        "catalog_home_url": CATALOG_HOME,
        "course_index_url": COURSE_INDEX_URL,
        "full_catalog_pdf_url": FULL_CATALOG_PDF_URL,
        "annual_edition_evidence": {
            "edition_label": "2026-2027 Edition",
            "full_catalog_pdf_link_label": "Cornell University 2026-2027 Catalog",
            "full_catalog_pdf_link_verified_in_course_index": True,
        },
        "index_response": index_meta,
        "subject_pages_indexed": len(pages),
        "subject_pages_fetched": len(page_stats),
        "subject_pages_failed_or_unqueried": len(failed_pages),
        "subject_pages_without_subject_code": len(unmatched_subject_pages),
        "subject_page_stats": page_stats,
        "failed_pages": failed_pages,
        "stop_failure": stop_failure,
        "source_course_block_rows": source_course_rows,
        "duplicate_course_block_rows_merged_by_course_key": duplicate_source_rows,
        "unique_course_records": len(rows),
        "fall_2026_roster_course_keys": len(roster_keys),
        "annual_catalog_roster_overlap_course_keys": len(catalog_keys & roster_keys),
        "annual_catalog_only_course_keys": len(catalog_keys - roster_keys),
        "fall_2026_roster_only_course_keys": len(roster_keys - catalog_keys),
        "course_records_needing_review": len(bad_keys),
        "course_keys_needing_review": bad_keys[:200],
        "malformed_course_blocks_missing_code_or_title": malformed_rows,
        "term_scope_note": "The catalog's 'Last Four Terms Offered' text is retained as historical catalog detail. It is not converted into term_offerings; scheduled offerings remain in the separate Cornell Class Roster source.",
        "coverage_limitations": [
            "The public catalog homepage directs Weill Cornell Medicine users to separate Weill Cornell sites; those catalogs are outside this Cornell University Catalog index.",
            "The Cornell Registrar states CourseLeaf CAT's downstream Catalog API information is available on request. This import uses the public subject pages rather than the access-restricted API.",
            "Annual catalog inclusion does not prove that a course is scheduled in a named term.",
        ],
        "no_material_inference": True,
        "source_download_policy": "Only public catalog course metadata was fetched. No books or copyrighted course materials were downloaded.",
    }
    return {"institution": "Cornell University", "courses": rows}, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    filename = "cornell-catalog.json.xz"
    manifest["files"] = [{
        "file": filename,
        "collection": "courses",
        "institution": payload["institution"],
        "records": len(payload["courses"]),
        "compressed_bytes": len(compressed),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }]
    (out_dir / filename).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} annual Cornell catalog courses to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache-dir", type=Path,
                        default=Path("/tmp/topclass-cornell-annual-catalog-cache"))
    parser.add_argument("--delay", type=float, default=0.2,
                        help="Minimum seconds between uncached official catalog-page requests")
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        client = CornellCatalogClient(args.cache_dir, delay=args.delay)
        payload, manifest = import_catalog(client=client, checked_on=args.checked_on)
        manifest["http_requests"] = client.request_count
        manifest["cache_hits"] = client.cache_hits
        manifest["minimum_request_spacing_seconds"] = client.delay
        write_snapshot(args.out, payload, manifest)
        print(json.dumps({"unique_course_records": manifest["unique_course_records"],
                          "source_course_block_rows": manifest["source_course_block_rows"],
                          "subject_pages_fetched": manifest["subject_pages_fetched"],
                          "subject_pages_failed": manifest["subject_pages_failed_or_unqueried"],
                          "parse_review": manifest["course_records_needing_review"]}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, CatalogError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
