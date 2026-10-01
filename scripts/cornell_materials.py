#!/usr/bin/env python3
"""Build an evidence ledger for Cornell Fall 2026 books and course materials.

The official class roster is used for course identities and descriptions. The
Cornell Store's public "View Textbooks by Course" service is queried for
Fall 2026 section adoptions. The importer never treats a missing listing as
proof that a course has no books or readings.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import lzma
import re
import ssl
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
INVENTORY_DIR = ROOT / "data" / "expansion" / "cornell-roster-2026-27"
DEFAULT_OUT = ROOT / "data" / "expansion" / "cornell-materials-2026-27"
STORE_URL = "https://www.cornellstore.com/adoption-search"
TEXTBOOKS_POLICY_URL = "https://courses.cornell.edu/general-information/textbooks/"
RESERVES_URL = "https://www.library.cornell.edu/study/course-reserves/"
STORE_FACULTY_URL = "https://www.cornellstore.com/textbook-course-materials-ordering"
API_URL = (
    "https://www.cornellstore.com/sca-dev-2025-1-0/extensions/"
    "CampusStores/AdoptionSearchExtension/1.2.6/services/AdoptionSearch.Service.ss"
)
CATALOG_YEAR = "2026-27"
ROSTER = "FA26"
CHECKED_ON = date.today().isoformat()
USER_AGENT = "Topclass public course materials research/0.5 (course catalog citations)"
MAX_RESPONSE_BYTES = 20_000_000
MAX_ADOPTION_IDS = 20  # 60-section batches hit a Store execution limit; 20 is below the successful 23-section probe.

MATERIAL_CUE = re.compile(
    r"\b(?:textbooks?|course readers?|course packets?|readings?|reading list|"
    r"required books?|assigned books?|texts?\s+(?:include|are|from)|books?\s+(?:include|are)|"
    r"materials?\s+(?:include|are|on|available)|(?:we|students|the class|the course)\s+will read|"
    r"readings?\s+(?:include|are|will include)|course materials?|syllabi?)\b",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
ISBN_RE = re.compile(r"\bISBN(?:-1[03])?\s*[:#]?\s*([0-9Xx][0-9Xx\- ]{8,16})", re.I)
QUOTED_MATERIAL_RE = re.compile(
    r"\b(?:(?:read|reading)\s+|(?:assigned|required|recommended|course\s+)?"
    r"(?:book|textbook|text|novel|poem|article|chapter|essay|work)"
    r"(?:\s+(?:is|called|titled))?\s+)[\"'\u2018\u2019\u201c\u201d]"
    r"([^\"'\u2018\u2019\u201c\u201d]{3,140})[\"'\u2018\u2019\u201c\u201d]",
    re.IGNORECASE,
)
GENERIC_RESOURCE_RE = re.compile(
    r"^(?:all |various |selected |assigned )?(?:readings?|materials?|articles?|papers?|"
    r"texts?|books?|resources?)(?:\s+(?:on|in|from|provided|available|to be selected).*)?$|"
    r"^(?:canvas|course website|instructor|instructors|library reserves)\b",
    re.IGNORECASE,
)


class SourceError(RuntimeError):
    def __init__(self, message: str, *, url: str, status: int | None = None,
                 retry_after: str | None = None) -> None:
        super().__init__(message)
        self.url = url
        self.status = status
        self.retry_after = retry_after


class CornellStoreClient:
    """Read-only Cornell Store client with response caching and no retries."""

    def __init__(self, cache_dir: Path, delay: float = 1.0) -> None:
        self.cache_dir = cache_dir
        self.delay = max(0.0, delay)
        self.last_request = 0.0
        self.request_count = 0
        self.cache_hits = 0
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._host = urlsplit(API_URL).hostname or "www.cornellstore.com"
        self._path = urlsplit(API_URL).path
        self._connection: http.client.HTTPSConnection | None = None

    @staticmethod
    def url(params: dict[str, Any]) -> str:
        return API_URL + "?" + urlencode(params, doseq=True)

    def get(self, params: dict[str, Any]) -> tuple[Any, str]:
        url = self.url(params)
        digest = hashlib.sha256(url.encode()).hexdigest()
        cache_path = self.cache_dir / f"{digest}.json"
        if cache_path.exists():
            self.cache_hits += 1
            try:
                return json.loads(cache_path.read_text(encoding="utf-8")), url
            except (OSError, json.JSONDecodeError) as exc:
                raise SourceError(f"Invalid cached response: {exc}", url=url) from exc
        wait = self.delay - (time.monotonic() - self.last_request)
        if wait > 0:
            time.sleep(wait)
        if self._connection is None:
            self._connection = http.client.HTTPSConnection(self._host, timeout=35, context=ssl.create_default_context())
        target = self._path + "?" + urlencode(params, doseq=True)
        try:
            self._connection.request("GET", target,
                                     headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            response = self._connection.getresponse()
            self.last_request = time.monotonic()
            self.request_count += 1
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise SourceError(f"Response exceeded {MAX_RESPONSE_BYTES} bytes", url=url,
                                  status=response.status)
            retry_after = response.getheader("Retry-After")
            if retry_after:
                raise SourceError("Cornell Store signaled Retry-After; request pass stopped without retry",
                                  url=url, status=response.status, retry_after=retry_after)
            if response.status < 200 or response.status >= 300:
                raise SourceError(f"Cornell Store returned HTTP {response.status}", url=url,
                                  status=response.status, retry_after=retry_after)
            value = json.loads(raw)
        except SourceError:
            raise
        except (http.client.HTTPException, OSError, TimeoutError, ssl.SSLError, json.JSONDecodeError) as exc:
            self.last_request = time.monotonic()
            self.request_count += 1
            raise SourceError(f"Cornell Store request failed: {exc}", url=url) from exc
        if isinstance(value, dict) and value.get("errorStatusCode"):
            retry_after = response.getheader("Retry-After")
            raise SourceError(
                f"Cornell Store API error {value.get('errorStatusCode')}: {value.get('errorMessage', '')}",
                url=url, status=int(value["errorStatusCode"]) if str(value["errorStatusCode"]).isdigit() else None,
                retry_after=retry_after,
            )
        cache_path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
                              encoding="utf-8")
        return value, url


def load_inventory(directory: Path = INVENTORY_DIR) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest.get("files", [])
    if not entries:
        # The Cornell roster snapshot predates the generic course-inventory file index.
        path = directory / "cornell.json.xz"
        raw = path.read_bytes()
        payload = json.loads(lzma.decompress(raw))
        courses = payload.get("courses", [])
    else:
        courses = []
        for entry in entries:
            raw = (directory / entry["file"]).read_bytes()
            if entry.get("compressed_sha256") and hashlib.sha256(raw).hexdigest() != entry["compressed_sha256"]:
                raise ValueError(f"Inventory SHA-256 mismatch: {entry['file']}")
            payload = json.loads(lzma.decompress(raw))
            courses.extend(payload.get("courses", []))
    keys = [row.get("course_key") for row in courses]
    if not keys or any(not key for key in keys) or len(keys) != len(set(keys)):
        raise ValueError("Cornell inventory must have one non-empty, unique course_key per row")
    return manifest, courses


def plain_description(value: str) -> str:
    text = html.unescape(value or "").replace("\xa0", " ").replace("\u200b", "")
    return re.sub(r"<[^>]*>", " ", text)


def description_evidence(course: dict[str, Any], checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep explicit description statements; only resource identifiers are recurrence-eligible."""
    description = " ".join(plain_description(course.get("description", "")).split())
    source_urls = course.get("source_urls") or [course.get("source_url", "")]
    source_urls = [url for url in source_urls if url]
    statements: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    # Descriptions are generally prose, so preserve each material-specific sentence verbatim.
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'\u2018\u201c\u2014])", description)
    seen: set[str] = set()
    for sentence in sentences:
        excerpt = " ".join(sentence.split()).strip()
        if not excerpt or not MATERIAL_CUE.search(excerpt):
            continue
        if excerpt.casefold() in seen:
            continue
        seen.add(excerpt.casefold())
        urls = URL_RE.findall(excerpt)
        isbn_match = ISBN_RE.search(excerpt)
        quoted = [match.group(1).strip() for match in QUOTED_MATERIAL_RE.finditer(excerpt)]
        candidates: list[tuple[str, str]] = []
        for url in urls:
            candidates.append((url.rstrip(".,);"), "explicit_url"))
        if isbn_match:
            candidates.append((isbn_match.group(0).strip(), "explicit_isbn"))
        for title in quoted:
            if not GENERIC_RESOURCE_RE.match(title):
                candidates.append((title, "quoted_title"))
        for candidate, method in candidates:
            if any(item.get("source_title_or_citation", "").casefold() == candidate.casefold()
                   and item.get("evidence_excerpt", "").casefold() == excerpt.casefold() for item in items):
                continue
            if method == "explicit_url":
                recurrence_eligible = bool(re.search(
                    r"(?:\.pdf(?:$|[?#])|/doi/|doi\.org/|arxiv\.org/|isbn=|isbn/|/book/|/books/|/article/|/chapter/)",
                    candidate, re.I))
            elif method == "explicit_isbn":
                recurrence_eligible = bool(_canonical_isbn(candidate))
            else:
                recurrence_eligible = True
            items.append({
                "material_type": "course material URL" if method == "explicit_url" else "catalog-named material",
                "source_title_or_citation": candidate,
                "resource_title": candidate if method != "explicit_isbn" else "",
                "assigned_vs_suggested_wording": "Explicitly mentioned in the official course description; required/suggested status is not stated unless the excerpt says so.",
                "source_url": source_urls[0] if source_urls else "",
                "source_urls": source_urls,
                "evidence_excerpt": excerpt,
                "evidence_location": f"Official Cornell Class Roster course description; {course['course_key']}",
                "evidence_scope": "Annual roster description. This does not establish a Fall 2026 section assignment.",
                "identification_method": method,
                "checked_on": checked_on,
                "recurrence_eligible": recurrence_eligible,
                "recurrence_key": (f"url:{candidate.casefold()}" if method == "explicit_url" else
                                   f"isbn:{_canonical_isbn(candidate)}" if method == "explicit_isbn" and _canonical_isbn(candidate) else
                                   f"title:{candidate.casefold()}" if method == "quoted_title" and recurrence_eligible else ""),
            })
        if not candidates:
            statements.append({
                "type": "catalog material statement",
                "source_title_or_citation": "",
                "evidence_excerpt": excerpt,
                "evidence_location": f"Official Cornell Class Roster course description; {course['course_key']}",
                "source_url": source_urls[0] if source_urls else "",
                "checked_on": checked_on,
                "recurrence_eligible": False,
                "evidence_scope": "The description mentions materials or reading activity but does not individually identify a resource.",
            })
    return items, statements


def _options(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, dict):
        return []
    params = value.get("adoptionSearchParam") or {}
    rows = params.get("Options") or []
    return [{"id": str(row.get("id") or ""), "name": str(row.get("name") or "")}
            for row in rows if isinstance(row, dict) and row.get("id")]


def _course_number_key(value: Any) -> str:
    value = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
    return value.lstrip("0") or "0" if value.isdigit() else value


def _class_crn(option_name: str) -> str:
    match = re.search(r"\bCRN\s*:\s*(\d+)\b", option_name, re.I)
    return match.group(1) if match else ""


def _isbn_digits(value: Any) -> str:
    return re.sub(r"[^0-9Xx]", "", str(value or "")).upper()


def _canonical_isbn(value: Any) -> str:
    digits = _isbn_digits(value)
    if len(digits) == 10:
        total = sum((10 - index) * (10 if char == "X" else int(char))
                    for index, char in enumerate(digits))
        if total % 11:
            return ""
        body = "978" + digits[:9]
        check = (10 - sum(int(char) * (1 if index % 2 == 0 else 3)
                          for index, char in enumerate(body)) % 10) % 10
        return body + str(check)
    if len(digits) == 13 and digits.isdigit():
        check = (10 - sum(int(char) * (1 if index % 2 == 0 else 3)
                          for index, char in enumerate(digits[:12])) % 10) % 10
        return digits if check == int(digits[-1]) else ""
    return ""


def _store_material(item: dict[str, Any], section: dict[str, Any], api_url: str,
                    checked_on: str) -> dict[str, Any]:
    title = str(item.get("longTitle") or item.get("shortTitle") or "").strip()
    author = str(item.get("bookAuthor") or "").strip()
    edition = str(item.get("bookEdition") or "").strip()
    isbn = _isbn_digits(item.get("isbn"))
    canonical_isbn = _canonical_isbn(isbn)
    requirement = str(item.get("courseMaterialRequirement") or "Not stated by the source")
    identified = bool(title and (author or canonical_isbn))
    citation = title
    if author:
        citation += f" / {author}"
    if edition:
        citation += f" / {edition}"
    if isbn:
        citation += f" / ISBN {isbn}"
    excerpt = f"{requirement}: {title}"
    if author:
        excerpt += f"; author: {author}"
    if edition:
        excerpt += f"; edition: {edition}"
    if isbn:
        excerpt += f"; ISBN: {isbn}"
    section_label = str(section.get("title") or section.get("courseName") or "")
    crn = str(section.get("crn") or "")
    if crn:
        section_label += f"; CRN {crn}"
    return {
        "material_type": "book" if str(item.get("isBook", "")).upper() == "T" else "course material",
        "source_title_or_citation": citation,
        "resource_title": title,
        "author": author,
        "edition": edition,
        "isbn": isbn,
        "assigned_vs_suggested_wording": requirement,
        "source_title": "Cornell Store public View Textbooks by Course listing",
        "source_url": STORE_URL,
        "source_api_url": api_url,
        "evidence_excerpt": excerpt,
        "evidence_location": section_label,
        "course_section": section.get("sectionName", ""),
        "crn": crn,
        "checked_on": checked_on,
        "recurrence_eligible": identified,
        "recurrence_key": (f"isbn:{canonical_isbn}" if canonical_isbn else
                           f"title-author:{title.casefold()}|{author.casefold()}|{edition.casefold()}") if identified else "",
    }


def build_ledger(courses: list[dict[str, Any]], *, checked_on: str = CHECKED_ON,
                 store_responses: dict[str, Any] | None = None,
                 store_lookup_status: dict[str, dict[str, Any]] | None = None,
                 store_section_ids: dict[str, list[dict[str, Any]]] | None = None,
                 store_source_state: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build one evidence row per roster identity from already obtained public-store evidence."""
    store_responses = store_responses or {}
    store_lookup_status = store_lookup_status or {}
    store_section_ids = store_section_ids or {}
    store_source_state = store_source_state or {"status": "not-queried"}
    results_by_crn: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for batch in store_responses.values():
        api_url, response = batch
        if isinstance(response, list):
            for result in response:
                if not isinstance(result, dict):
                    continue
                crn = str(result.get("crn") or "")
                if crn:
                    results_by_crn[crn].append({"result": result, "api_url": api_url})

    output_rows = []
    for course in courses:
        key = course["course_key"]
        catalog_items, catalog_statements = description_evidence(course, checked_on)
        materials = list(catalog_items)
        sections = []
        lookup = store_lookup_status.get(key, {"status": "not-researched"})
        for section_ref in store_section_ids.get(key, []):
            section = dict(section_ref)
            crn = str(section.get("crn") or "")
            results = results_by_crn.get(crn, []) if crn else []
            if not results and (lookup.get("unqueried_section_count") or
                                lookup.get("status") in {"source-access-limited", "unqueried-after-access-limit"}):
                section["store_items_status"] = "source-access-limited"
            for result_ref in results:
                result = result_ref["result"]
                if str(result.get("courseName", "")).casefold() != str(section.get("courseName", result.get("courseName", ""))).casefold():
                    # CRNs identify registrations; preserve the actual Store title even if cross-listed.
                    pass
                section.update({
                    "courseName": result.get("courseName", section.get("courseName", "")),
                    "sectionName": result.get("sectionName", section.get("sectionName", "")),
                    "title": result.get("title", section.get("title", "")),
                    "store_items_status": "listed" if isinstance(result.get("items"), list) else "null-or-not-listed",
                })
                if isinstance(result.get("items"), list):
                    for item in result["items"]:
                        if isinstance(item, dict):
                            material = _store_material(item, section, result_ref["api_url"], checked_on)
                            identity = (material["source_title_or_citation"].casefold(), crn,
                                        material["evidence_excerpt"].casefold())
                            if not any((m.get("source_title_or_citation", "").casefold(),
                                        str(m.get("crn", "")), m.get("evidence_excerpt", "").casefold()) == identity
                                       for m in materials):
                                materials.append(material)
            sections.append(section)

        lookup_status = lookup.get("status", "not-researched")
        if lookup_status == "items-found" and not lookup.get("unqueried_section_count"):
            actual_materials_status = "found"
        elif lookup_status in {"queried-no-items", "sections-found", "no-section-options"}:
            actual_materials_status = "ambiguous"
        elif lookup_status in {"source-access-limited", "access-limited", "unqueried-after-access-limit"}:
            actual_materials_status = "source-access-limited"
        elif lookup_status == "no-course-option":
            actual_materials_status = "catalog-only"
        elif store_source_state.get("status") == "not-queried" or lookup_status == "not-researched":
            actual_materials_status = "not-researched"
        else:
            actual_materials_status = "ambiguous"

        source_failure = store_source_state.get("failure") or {}
        failure_status = source_failure.get("http_status")
        failure_message = source_failure.get("message", "Cornell Store source request failed")
        failure_evidence = (
            f"HTTP {failure_status}: {failure_message}. No section-specific item response was received for the full-inventory adoption scan; the failed batch was not retried."
            if failure_status else
            f"{failure_message}. No section-specific item response was received for the full-inventory adoption scan; the failed batch was not retried."
        )

        if any(item.get("source_title") == "Cornell Store public View Textbooks by Course listing"
               and item.get("resource_title") for item in materials):
            status = "found"
            status_evidence = "The Cornell Store's public Fall 2026 course-material listing returned individually identified item records for at least one section."
            if lookup.get("unqueried_section_count"):
                status_evidence += f" {lookup['unqueried_section_count']} section(s) remained unqueried after a source failure."
        elif any(item.get("recurrence_eligible") for item in catalog_items):
            status = "found"
            status_evidence = "The official Cornell Class Roster description explicitly identified a material URL, ISBN, or quoted resource title; a current section adoption is not established by that catalog evidence."
        elif lookup.get("status") in {"source-access-limited", "access-limited"}:
            status = "access-limited"
            status_evidence = lookup.get("evidence", "The official Cornell Store public lookup could not be completed.")
        elif lookup.get("status") == "no-course-option":
            status = "catalog-only"
            status_evidence = "The course is in Cornell's Fall 2026 roster, but no matching subject/catalog-number option was exposed by the public Cornell Store course selector. No materials conclusion is drawn."
        elif catalog_items or catalog_statements or any(section.get("store_items_status") == "null-or-not-listed" for section in sections):
            status = "ambiguous"
            status_evidence = "A catalog statement or Store section record mentions/returns course-material context but does not identify a usable resource; a null Store item list is not interpreted as no materials."
        elif lookup.get("status") == "no-section-options":
            status = "ambiguous"
            status_evidence = "The Cornell Store exposed the course number but no class-section options; no materials conclusion is drawn."
        elif lookup.get("status") in {"queried-no-items", "sections-found"}:
            status = "ambiguous"
            status_evidence = "The public Store lookup returned section options but no item record that could be confirmed for this course; blank/null is not treated as no materials."
        elif lookup.get("status") == "unqueried-after-access-limit":
            status = "access-limited"
            status_evidence = failure_evidence if source_failure else lookup.get("evidence", "Store lookup was not attempted after an access or transport limit halted source requests.")
        elif store_source_state.get("status") == "not-queried" or lookup.get("status") == "not-researched":
            status = "not-researched"
            status_evidence = "The official roster description was scanned, but the public Cornell Store course selector was not queried for this course."
        elif not course.get("description", "").strip():
            status = "not-researched"
            status_evidence = "The roster description is empty and no course-specific Store lookup completed."
        else:
            status = "catalog-only"
            status_evidence = "The official Fall 2026 roster description was checked, and the public Store selector was queried; no individual material was identified. This is not a finding that no material is used."

        checked_sources = [{
            "source_title": "Cornell University Class Roster, Fall 2026",
            "source_url": course.get("source_url", ""),
            "source_scope": "Official term-specific roster description; annual description text is not proof of assigned section material.",
            "evidence_location": f"course description field; {key}",
            "evidence_excerpt": ((catalog_items[0].get("evidence_excerpt") if catalog_items else "") or
                                 (catalog_statements[0].get("evidence_excerpt") if catalog_statements else "") or
                                 "No material-specific phrase was found in the imported course description."),
            "checked_on": checked_on,
        }, {
            "source_title": "The Cornell Store, View Textbooks by Course",
            "source_url": lookup.get("source_url", STORE_URL),
            "source_api_url": lookup.get("request_url", ""),
            "source_scope": "Public Fall 2026 adoption search; course/section listing and item-record coverage are captured separately.",
            "evidence_location": lookup.get("evidence_location", ""),
            "evidence_excerpt": (failure_evidence if actual_materials_status == "source-access-limited" and source_failure
                                 else lookup.get("evidence", "")),
            "checked_on": lookup.get("checked_on", checked_on),
            "lookup_status": actual_materials_status,
        }]
        if store_source_state.get("status") != "not-queried":
            checked_sources.append({
                "source_title": "Cornell University Textbooks policy and course-material access information",
                "source_url": TEXTBOOKS_POLICY_URL,
                "source_scope": "Institution-wide access information only; does not supply course-specific titles.",
                "checked_on": checked_on,
            })
        output_rows.append({
            "institution": "Cornell University",
            "course_key": key,
            "course_record_id": course.get("course_record_id", ""),
            "course_code": course.get("code", ""),
            "course_title": course.get("title", ""),
            "catalog_year": CATALOG_YEAR,
            "term": "Fall 2026",
            "status": status,
            "status_evidence": status_evidence,
            "actual_materials_search_status": actual_materials_status,
            "checked_on": checked_on,
            "materials": materials,
            "catalog_statements": catalog_statements,
            "store_sections": sections,
            "sources_checked": checked_sources,
            "gaps": ["Cornell explains that required undergraduate and some graduate digital materials may be delivered through Canvas; those course sites are not publicly accessible from this research pass.",
                     "Cornell Library digital reserves may require course/Canvas access; this ledger records public evidence only.",
                     *([failure_evidence] if actual_materials_status == "source-access-limited" and source_failure else []),
                     *([f"{lookup['unqueried_section_count']} Store section(s) remained unqueried after a source/transport failure."]
                       if lookup.get("unqueried_section_count") and not source_failure else [])],
            "knowledge_processed": False,
        })

    status_counts = Counter(row["status"] for row in output_rows)
    material_count = sum(len(row["materials"]) for row in output_rows)
    store_material_count = sum(sum(m.get("source_title") == "Cornell Store public View Textbooks by Course listing"
                                   for m in row["materials"]) for row in output_rows)
    store_sections = [section for row in output_rows for section in row["store_sections"]]
    store_resource_keys = {material.get("recurrence_key") for row in output_rows for material in row["materials"]
                           if material.get("source_title") == "Cornell Store public View Textbooks by Course listing"
                           and material.get("recurrence_eligible") and material.get("recurrence_key")}
    manifest = {
        "institution": "Cornell University",
        "catalog_year": CATALOG_YEAR,
        "term": "Fall 2026",
        "checked_on": checked_on,
        "course_rows": len(output_rows),
        "unique_course_keys": len({row["course_key"] for row in output_rows}),
        "status_counts": dict(sorted(status_counts.items())),
        "actual_materials_search_status_counts": dict(sorted(Counter(
            row["actual_materials_search_status"] for row in output_rows).items())),
        "material_items": material_count,
        "public_store_material_items": store_material_count,
        "course_keys_with_materials": sum(bool(row["materials"]) for row in output_rows),
        "catalog_description_statements_without_individual_resource": sum(len(row["catalog_statements"]) for row in output_rows),
        "course_keys_with_catalog_statements": sum(bool(row["catalog_statements"]) for row in output_rows),
        "course_store_lookup_status_counts": dict(sorted(Counter(
            item.get("status", "not-researched") for item in store_lookup_status.values()).items())),
        "section_material_status_counts": dict(sorted(Counter(
            section.get("store_items_status", "not-returned") for section in store_sections).items())),
        "store_resource_recurrence_keys": len(store_resource_keys),
        "store_source_state": store_source_state,
        "sources": [
            {"source_title": "Cornell Class Roster API, Fall 2026", "url": "https://classes.cornell.edu/", "scope": "Term-specific course identity and description; roster course section materials fields were not used as evidence of absence."},
            {"source_title": "Cornell Store, View Textbooks by Course", "url": STORE_URL, "api_endpoint": API_URL, "scope": "Public Fall 2026 course-section materials listings; null or absent item records remain ambiguous."},
            {"source_title": "Cornell University Textbooks", "url": TEXTBOOKS_POLICY_URL, "scope": "Explains public course-by-course booklists, CAMP/Canvas delivery, and that required/optional lists are provided for enrolled courses."},
            {"source_title": "Cornell University Library Course Reserves", "url": RESERVES_URL, "scope": "Physical reserves may be listed publicly; digital reserves can be accessed through Canvas and may be unavailable to this unauthenticated research pass."},
            {"source_title": "The Cornell Store, Textbook & Course Materials Ordering", "url": STORE_FACULTY_URL, "scope": "States the Store displays course-material information for all courses, including those not using materials, and describes term adoption submissions."},
        ],
        "bulk_selector_probe": {
            "checked_on": checked_on,
            "source_url": API_URL,
            "sample_course_keys": ["cornell:AAS:2620", "cornell:AAS:3020"],
            "query_parameters": {"searchAdoptionParameters": "true", "school": "206", "term": "66",
                                 "department": "279", "catalogNmbr": "2620,3020"},
            "response": {"adoptionSearchParam": {"Type": "classNmbr", "Options": None}},
            "interpretation": "A department-wide option query exposes catalog numbers only. A comma-separated multi-course catalog-number query returned no section options; repeated catalogNmbr parameters returned only the first course. No exact bulk section mapping was exposed.",
            "cached_response_path": "/tmp/topclass-cornell-store-materials-cache/18f57ac6a7c3367bc4e9c9cfe462fca9c9dc326c3db08e13bbc12e6abbe64a61.json",
        },
        "source_limitations": [
            "The Store course lookup presents the empty-list state as 'There are currently no textbooks/materials listed, or no textbooks/materials required, for the selected sections.' Because this combines missing listings with materials not required, a null item array is represented as ambiguous, never as no-textbook evidence.",
            "Cornell says undergraduate CAMP and participating graduate Instant Access resources are delivered in Canvas. Private course pages/materials are not represented as public evidence.",
            "A Fall 2026 roster identity is not proof that the bookstore has an adoption for every section; unmatched Store selectors remain catalog-only.",
            "Catalog description references describe intended subject matter; only explicit item citations, ISBNs, or URLs are entered as catalog-identified resources.",
        ],
        "request_policy": "No Cornell Store API request-rate limit was located in the public official documentation checked for this pass. Requests are sequentially spaced by the recorded minimum interval; every successful response is cached before the next request; no failures are retried; HTTP 429 or Retry-After stops the pass.",
        "no_material_inference": True,
        "source_download_policy": "Bibliographic metadata and evidence excerpts only; no books or copyrighted course packets downloaded.",
    }
    return {"institution": "Cornell University", "materials": output_rows}, manifest


def run_store_research(courses: list[dict[str, Any]], client: CornellStoreClient,
                       *, checked_on: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Discover Fall 2026 Store options; stop immediately on the first source failure."""
    lookups: dict[str, dict[str, Any]] = {}
    section_ids: dict[str, list[dict[str, Any]]] = defaultdict(list)
    adoption_responses: dict[str, Any] = {}
    api_requests: dict[str, str] = {}
    failure: dict[str, Any] | None = None

    try:
        schools, schools_url = client.get({"searchAdoptionParameters": "true"})
        school = next((item for item in _options(schools) if item["name"].casefold() == "cornell university"), None)
        if not school:
            raise SourceError("Cornell University was not listed as a Store school", url=schools_url)
        terms, terms_url = client.get({"searchAdoptionParameters": "true", "isAllowed": "true",
                                       "school": school["id"]})
        term = next((item for item in _options(terms) if item["name"].casefold() == "fall 2026"), None)
        if not term:
            raise SourceError("Fall 2026 was not listed as an allowed Cornell Store term", url=terms_url)
        departments, department_url = client.get({"searchAdoptionParameters": "true", "isAllowed": "true",
                                                  "school": school["id"], "term": term["id"]})
    except SourceError as exc:
        failure = {"message": str(exc), "url": exc.url, "http_status": exc.status,
                   "retry_after": exc.retry_after}
        for course in courses:
            lookups[course["course_key"]] = {"status": "source-access-limited", "evidence": str(exc),
                                              "request_url": exc.url, "source_url": STORE_URL, "checked_on": checked_on}
        return adoption_responses, lookups, section_ids, {
            "status": "access-limited", "failure": failure, "courses_with_selector_lookup": 0,
            "courses_with_section_options": 0, "course_sections_for_adoption_query": 0,
            "adoption_batches": 0, "http_requests": client.request_count,
            "cache_hits": client.cache_hits,
        }

    department_by_code = {item["name"].strip().upper(): item for item in _options(departments)}
    courses_by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for course in courses:
        courses_by_subject[str(course.get("subject_code") or "").strip().upper()].append(course)
    store_course_numbers: dict[str, dict[str, str]] = {}
    for subject, subject_courses in sorted(courses_by_subject.items()):
        dept = department_by_code.get(subject)
        if not dept:
            for course in subject_courses:
                lookups[course["course_key"]] = {
                    "status": "no-course-option", "source_url": STORE_URL,
                    "request_url": department_url,
                    "evidence": f"The Fall 2026 Cornell Store department options did not include roster subject {subject}.",
                    "checked_on": checked_on,
                }
            continue
        try:
            values, request_url = client.get({"searchAdoptionParameters": "true", "isAllowed": "true",
                                               "school": school["id"], "term": term["id"],
                                               "department": dept["id"]})
        except SourceError as exc:
            failure = {"message": str(exc), "url": exc.url, "http_status": exc.status,
                       "retry_after": exc.retry_after}
            for course in courses:
                lookups.setdefault(course["course_key"], {
                    "status": "unqueried-after-access-limit", "source_url": STORE_URL,
                    "request_url": exc.url, "evidence": str(exc), "checked_on": checked_on,
                })
            break
        option_by_num = {_course_number_key(row["name"]): row["id"] for row in _options(values)}
        store_course_numbers[subject] = option_by_num
        for course in subject_courses:
            course_key = course["course_key"]
            number = _course_number_key(course.get("catalog_number"))
            catalog_id = option_by_num.get(number)
            if not catalog_id:
                lookups[course_key] = {
                    "status": "no-course-option", "source_url": STORE_URL, "request_url": request_url,
                    "evidence": f"The public Cornell Store Fall 2026 selector did not list {subject} {course.get('catalog_number')} among {subject} catalog numbers.",
                    "evidence_location": "Fall 2026 Store department/catalog-number selector",
                    "checked_on": checked_on,
                }
            else:
                store_course_numbers[course_key] = {"department_id": dept["id"], "catalog_number_id": catalog_id,
                                                    "department_code": subject, "department_url": request_url}

    course_query_rows = [course for course in courses if course["course_key"] in store_course_numbers
                         and "department_id" in store_course_numbers[course["course_key"]]]
    if failure:
        course_query_rows = []
    for index, course in enumerate(course_query_rows, start=1):
        key = course["course_key"]
        ids = store_course_numbers[key]
        try:
            sections, request_url = client.get({"searchAdoptionParameters": "true", "isAllowed": "true",
                                                "school": school["id"], "term": term["id"],
                                                "department": ids["department_id"],
                                                "catalogNmbr": ids["catalog_number_id"]})
        except SourceError as exc:
            failure = {"message": str(exc), "url": exc.url, "http_status": exc.status,
                       "retry_after": exc.retry_after, "stop_after_course_index": index,
                       "course_key": key}
            lookups[key] = {"status": "source-access-limited", "source_url": STORE_URL,
                            "request_url": exc.url, "evidence": str(exc), "checked_on": checked_on}
            remaining = False
            # The Store lookup was stopped after this first failure; do not retry or continue requesting.
            for course in course_query_rows[index:]:
                lookups[course["course_key"]] = {
                    "status": "unqueried-after-access-limit", "source_url": STORE_URL,
                    "request_url": exc.url,
                    "evidence": f"Not queried because the Store source pass stopped after {exc.status or 'a transport'} failure; no retries were issued.",
                    "checked_on": checked_on,
                }
            break
        options = _options(sections)
        for option in options:
            crn = _class_crn(option["name"])
            section_ids[key].append({
                "course_key": key,
                "store_section_id": option["id"],
                "store_option_name": option["name"],
                "crn": crn,
                "department_code": ids["department_code"],
                "catalog_number": course.get("catalog_number", ""),
            })
        lookups[key] = {
            "status": "sections-found" if options else "no-section-options",
            "source_url": STORE_URL,
            "request_url": request_url,
            "evidence": (f"The official Fall 2026 Store selector returned {len(options)} section option(s) for {course.get('code')}.")
                        if options else f"The Store selector returned no section options for {course.get('code')}.",
            "evidence_location": "Fall 2026 Store course-section selector",
            "checked_on": checked_on,
        }
        if index % 100 == 0:
            print(f"Store section lookup: {index}/{len(course_query_rows)} course identities", flush=True)

    flat_ids = [section for key in sorted(section_ids) for section in section_ids[key]]
    completed_section_ids: set[str] = set()
    if not failure:
        for start in range(0, len(flat_ids), MAX_ADOPTION_IDS):
            batch = flat_ids[start:start + MAX_ADOPTION_IDS]
            id_list = ",".join(item["store_section_id"] for item in batch)
            try:
                response, request_url = client.get({"searchAdoptions": "true", "school": school["id"],
                                                    "term": term["id"], "ccId": id_list})
            except SourceError as exc:
                failure = {"message": str(exc), "url": exc.url, "http_status": exc.status,
                           "retry_after": exc.retry_after,
                           "adoption_batch": start // MAX_ADOPTION_IDS + 1}
                break
            adoption_responses[id_list] = (request_url, response)
            completed_section_ids.update(item["store_section_id"] for item in batch)
            if not isinstance(response, list):
                failure = {"message": "Cornell Store returned a non-list adoption response",
                           "url": request_url, "http_status": None,
                           "adoption_batch": start // MAX_ADOPTION_IDS + 1}
                break
            api_requests[id_list] = request_url
            if (start // MAX_ADOPTION_IDS + 1) % 25 == 0:
                print(f"Store adoption lookup: {min(start + len(batch), len(flat_ids))}/{len(flat_ids)} section IDs", flush=True)

    # Mark courses with empty section item fields as ambiguous; rows with item details will be promoted in build_ledger.
    if failure:
        for course in courses:
            lookups.setdefault(course["course_key"], {
                "status": "unqueried-after-access-limit", "source_url": STORE_URL,
                "request_url": failure["url"],
                "evidence": "The Store query sequence stopped after the first source/transport failure; no retry was made.",
                "checked_on": checked_on,
            })
    response_by_crn: dict[str, dict[str, Any]] = {}
    for _, result_list in adoption_responses.values():
        if not isinstance(result_list, list):
            continue
        for result in result_list:
            if isinstance(result, dict) and result.get("crn"):
                response_by_crn[str(result["crn"])] = result
    for key, refs in section_ids.items():
        if not refs:
            continue
        has_items = False
        has_null = False
        has_unqueried_section = False
        for ref in refs:
            result = response_by_crn.get(ref["crn"])
            if ref["store_section_id"] not in completed_section_ids:
                has_unqueried_section = True
            if result is None:
                continue
            if isinstance(result.get("items"), list) and result["items"]:
                has_items = True
            elif result.get("items") is None or result.get("items") == []:
                has_null = True
        if has_items:
            lookups[key]["status"] = "items-found"
        elif has_unqueried_section:
            lookups[key]["status"] = "unqueried-after-access-limit"
        elif has_null:
            lookups[key]["status"] = "queried-no-items"
        else:
            lookups[key]["status"] = "sections-found"
        if has_unqueried_section:
            lookups[key]["unqueried_section_count"] = sum(
                ref["store_section_id"] not in completed_section_ids for ref in refs)
            lookups[key]["access_failure"] = failure or {}
            lookups[key]["request_url"] = failure["url"] if failure else lookups[key].get("request_url", "")
        lookups[key]["evidence"] = (
            f"The public Cornell Store adoption service was queried for {len(refs)} Fall 2026 section(s); "
            f"it returned {'one or more item records' if has_items else 'no identifiable item records for the queried sections'}. "
            + (f"{lookups[key]['unqueried_section_count']} section(s) were not queried after a source failure."
               if has_unqueried_section else ""))
    state = {
        "status": "access-limited" if failure else "completed",
        "failure": failure,
        "school_id": school["id"], "term_id": term["id"],
        "school_source_url": schools_url, "term_source_url": terms_url,
        "department_source_url": department_url,
        "department_options": len(_options(departments)),
        "course_identities_with_store_course_option": len(course_query_rows),
        "course_identities_with_section_options": sum(bool(value) for value in section_ids.values()),
        "course_section_options": sum(len(value) for value in section_ids.values()),
        "courses_without_store_catalog_option": sum(value.get("status") == "no-course-option" for value in lookups.values()),
        "adoption_batches": len(adoption_responses),
        "adoption_sections_returned": sum(len(value[1]) for value in adoption_responses.values()
                                           if isinstance(value[1], list)),
        "http_requests": client.request_count,
        "cache_hits": client.cache_hits,
        "minimum_request_spacing_seconds": client.delay,
        "max_ids_per_adoption_request": MAX_ADOPTION_IDS,
    }
    return adoption_responses, lookups, section_ids, state


def write_ledger(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    filename = "cornell-materials.json.xz"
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
    parser.add_argument("--inventory", type=Path, default=INVENTORY_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-cornell-store-materials-cache"))
    parser.add_argument("--delay", type=float, default=1.0, help="Minimum delay between public Store requests")
    parser.add_argument("--skip-store", action="store_true", help="Create catalog-description-only ledger without querying the Store")
    parser.add_argument("--checked-on", default=CHECKED_ON)
    args = parser.parse_args()
    try:
        inventory_manifest, courses = load_inventory(args.inventory)
        client = CornellStoreClient(args.cache_dir, delay=args.delay)
        if args.skip_store:
            responses, lookups, sections = {}, {}, {}
            state = {"status": "not-queried", "reason": "--skip-store was specified", "http_requests": 0}
        else:
            responses, lookups, sections, state = run_store_research(courses, client, checked_on=args.checked_on)
        payload, manifest = build_ledger(courses, checked_on=args.checked_on,
                                         store_responses=responses, store_lookup_status=lookups,
                                         store_section_ids=sections, store_source_state=state)
        manifest["source_inventory_manifest"] = str((args.inventory / "manifest.json").relative_to(ROOT)) if args.inventory.is_relative_to(ROOT) else str(args.inventory)
        manifest["source_inventory_course_rows"] = inventory_manifest.get("unique_course_records", len(courses))
        manifest["roster_last_updated"] = "2026-09-26T19:07:29-0400"
        write_ledger(args.out, payload, manifest)
        print(json.dumps({"output": str(args.out), "course_rows": manifest["course_rows"],
                          "status_counts": manifest["status_counts"],
                          "material_items": manifest["material_items"],
                          "public_store_material_items": manifest["public_store_material_items"],
                          "store_source_state": state}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
