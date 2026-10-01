#!/usr/bin/env python3
"""Snapshot Brown's public academic-year course offerings and source-linked materials evidence."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import lzma
import re
import sys
import time
from collections import defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
COURSES_URL = "https://cab.brown.edu/"
SEARCH_API_URL = "https://cab.brown.edu/api/?page=fose&route=search"
DETAILS_API_URL = "https://cab.brown.edu/api/?page=fose&route=details"
ACADEMIC_YEAR = "2026-27"
ANY_TERM_CODE = "999999"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
MAX_RESPONSE_BYTES = 40_000_000
RESOURCE_FIELDS = ("resources_materials_html", "resources_syllabus_html")


class SelectOptions(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.select_id = ""
        self.option_value: str | None = None
        self.option_text: list[str] = []
        self.options: dict[str, list[tuple[str, str]]] = defaultdict(list)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs = dict(attrs)
        if tag == "select":
            self.select_id = attrs.get("id") or ""
        elif tag == "option" and self.select_id:
            self.option_value = attrs.get("value") or ""
            self.option_text = []

    def handle_data(self, data: str) -> None:
        if self.option_value is not None:
            self.option_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self.option_value is not None:
            text = clean_text("".join(self.option_text))
            self.options[self.select_id].append((self.option_value, text))
            self.option_value = None
            self.option_text = []
        elif tag == "select":
            self.select_id = ""


class TextAndLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[dict[str, str]] = []
        self._href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._link_text = []

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self._href is not None:
            self._link_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append({"title": clean_text("".join(self._link_text)), "url": self._href})
            self._href = None
            self._link_text = []


def clean_text(value: str) -> str:
    return " ".join(html.unescape(value).replace("\xa0", " ").split())


def parse_source_options(page_html: str) -> tuple[dict[str, str], dict[str, str]]:
    parser = SelectOptions()
    parser.feed(page_html)
    subjects = {}
    for code, label in parser.options.get("crit-subject", []):
        if code:
            suffix = f" ({code})"
            subjects[code] = label.removesuffix(suffix) if label.endswith(suffix) else label
    terms = {code: label for code, label in parser.options.get("crit-srcdb", []) if code}
    if terms.get(ANY_TERM_CODE) != f"Any Term ({ACADEMIC_YEAR})":
        raise ValueError(f"Brown Courses @ Brown no longer identifies Any Term ({ACADEMIC_YEAR})")
    if not subjects:
        raise ValueError("Brown course-search subject list was not present")
    return subjects, terms


def canonical_course_key(code: str, title: str) -> str:
    normalized_title = clean_text(title).casefold()
    digest = hashlib.sha256(normalized_title.encode("utf-8")).hexdigest()[:10]
    return f"brown:{clean_text(code)}:{digest}"


def plain_html(value: str) -> str:
    parser = TextAndLinks()
    parser.feed(value or "")
    return clean_text(" ".join(parser.text))


def find_course_materials(html_value: str, *, course_key: str, term: str, crns: list[str], source_url: str,
                         checked_on: str) -> list[dict[str, Any]]:
    """Extract only material names and citations explicitly present in Brown's materials field."""
    if not html_value:
        return []
    parser = TextAndLinks()
    parser.feed(html_value)
    text = plain_html(html_value)
    if not text and not parser.links:
        return []
    assignment_wording = []
    for match in re.finditer(r"\b(required|assigned|recommended|suggested|optional|recommended reading)\b", text, re.I):
        assignment_wording.append(match.group(0))
    specific_links = [link for link in parser.links if link["title"] and link["title"].casefold() not in {
        "course materials", "course material", "materials", "textbooks", "books", "purchase books"
    }]
    title = "; ".join(link["title"] for link in specific_links) or text
    return [{
        "material_type": "course_material_reference",
        "exact_source_title_or_citation": title,
        "source_link_titles": specific_links,
        "assigned_vs_suggested_wording": assignment_wording or "Not stated in the public materials field",
        "source_url": source_url,
        "evidence_excerpt": html_value,
        "evidence_location": "Courses @ Brown detail field resources_materials_html",
        "checked_on": checked_on,
        "term_code": term,
        "section_crns": crns,
        "course_key": course_key,
    }]


def materials_status(term_evidence: list[dict[str, Any]], materials: list[dict[str, Any]]) -> str:
    if materials:
        return "found"
    if not term_evidence:
        return "not-researched"
    if any(item.get("detail_status") != "ok" for item in term_evidence):
        return "ambiguous" if any(item.get("detail_status") == "ok" for item in term_evidence) else "not-researched"
    if any(item.get("resource_fields_vary") for item in term_evidence):
        return "ambiguous"
    if any(item.get("bookstore_lookup_varies") or len(item.get("section_crns", [])) > 1 for item in term_evidence):
        return "ambiguous"
    if any(item.get("syllabus_link") or item.get("bookstore_lookup_url") for item in term_evidence):
        return "source-access-limited"
    return "searched-no-public-material"


def materials_status_evidence(status: str) -> str:
    return {
        "found": "An explicit citation or material title appears in Brown's public resources_materials_html field.",
        "searched-no-public-material": "All available public course/term detail fields were checked and were empty; no gated source link was exposed.",
        "source-access-limited": "No actual citation was returned; Brown exposed a syllabus or bookstore lookup path whose material contents were not available in this snapshot.",
        "ambiguous": "No citation was returned at course level, and multiple sections or varying resource fields prevent a defensible course-wide finding without section-specific source access.",
        "not-researched": "No successful official detail query was available for this course identity.",
    }[status]


def normalize_section(raw: dict[str, Any], terms: dict[str, str]) -> dict[str, Any]:
    term_code = str(raw.get("srcdb", ""))
    term_label = terms.get(term_code, f"Unknown Brown term {term_code}")
    term_label = term_label.replace(f" ({ACADEMIC_YEAR})", "")
    return {
        "term_code": term_code,
        "term_name": term_label,
        "crn": str(raw.get("crn", "")),
        "section_number": str(raw.get("no", "")),
        "section_id": str(raw.get("key", "")),
        "course_code": clean_text(str(raw.get("code", ""))),
        "title": clean_text(str(raw.get("title", ""))),
        "schedule_type_code": str(raw.get("schd", "")),
        "status_code": str(raw.get("stat", "")),
        "cancelled": str(raw.get("isCancelled", "")).strip().casefold() in {"1", "true", "yes", "y"},
        "meeting_summary": clean_text(str(raw.get("meets", ""))),
        "meeting_times": json.loads(raw["meetingTimes"]) if raw.get("meetingTimes") else [],
        "instructor_as_listed": clean_text(str(raw.get("instr", ""))),
        "start_date": raw.get("start_date") or None,
        "end_date": raw.get("end_date") or None,
        "registration_permission_required": str(raw.get("permreq", "")) or None,
        "repeatable": str(raw.get("rpt", "")) or None,
        "linked_section_crns": [crn for crn in str(raw.get("linked_crns", "")).split(",") if crn],
    }


def html_link(html_value: str, phrase: str) -> str:
    parser = TextAndLinks()
    parser.feed(html_value or "")
    for link in parser.links:
        if phrase.casefold() in link["title"].casefold():
            return link["url"]
    return ""


def normalize_detail_evidence(course_key: str, term: str, crns: list[str], detail: Any, checked_on: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    source_url = DETAILS_API_URL
    if not isinstance(detail, dict) or detail.get("fatal"):
        return ({
            "term_code": term,
            "section_crns": crns,
            "checked_on": checked_on,
            "detail_status": "unavailable",
            "error": str(detail.get("fatal") if isinstance(detail, dict) else "Unexpected detail response"),
            "source_url": source_url,
        }, None)

    material_html = str(detail.get("resources_materials_html") or "")
    syllabus_html = str(detail.get("resources_syllabus_html") or "")
    bookstore_html = str(detail.get("bookstore_button") or "")
    vary_fields = detail.get("varyFields") or {}
    varying = [field for field, varies in vary_fields.items() if varies and field in RESOURCE_FIELDS]
    syllabus_url = html_link(syllabus_html, "Class Syllabus")
    bookstore_url = html_link(bookstore_html, "Purchase Books")
    term_record = {
        "term_code": term,
        "section_crns": crns,
        "detail_scope": "one section" if len(crns) == 1 else "aggregated sections; section-specific resource values may be hidden",
        "checked_on": checked_on,
        "detail_status": "ok",
        "resource_fields_vary": varying,
        "bookstore_lookup_varies": bool(vary_fields.get("bookstore_button")),
        "fields_checked": ["resources_materials_html", "resources_syllabus_html", "bookstore_button"],
        "evidence_location": "Courses @ Brown route=details JSON response fields",
        "syllabus_link": {
            "label": plain_html(syllabus_html),
            "url": syllabus_url,
            "access": "Brown login required by the site action" if "login,fetch-syllabus" in syllabus_html else "not stated",
            "evidence_excerpt": syllabus_html,
        } if syllabus_html else None,
        "bookstore_lookup_url": bookstore_url or None,
        "bookstore_lookup_label": plain_html(bookstore_html) or None,
        "materials_field_excerpt": material_html,
        "source_url": source_url,
        "query": {"group": f"code:{detail.get('code') or ''}", "srcdb": term,
                  "matched_sections": crns},
    }
    material_records = find_course_materials(material_html, course_key=course_key, term=term,
                                             crns=crns, source_url=source_url, checked_on=checked_on)
    return term_record, {"description_html": str(detail.get("description") or ""),
                         "description": plain_html(str(detail.get("description") or "")),
                         "course_code": clean_text(str(detail.get("code") or "")),
                         "title": clean_text(str(detail.get("title") or "")),
                         "materials": material_records}


class BrownClient:
    def __init__(self, opener: Callable[..., Any] = urlopen) -> None:
        self.opener = opener

    def _open(self, url: str, *, data: bytes | None = None) -> bytes:
        headers = {
            "User-Agent": USER_AGENT,
            "Referer": COURSES_URL,
            "Origin": "https://cab.brown.edu",
            "Accept": "application/json, text/html, */*",
            "X-Requested-With": "XMLHttpRequest",
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(url, data=data, headers=headers)
        try:
            with self.opener(request, timeout=90) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except (HTTPError, URLError, TimeoutError) as exc:
            raise RuntimeError(f"Brown public request failed for {url}: {exc}") from exc
        if len(body) > MAX_RESPONSE_BYTES:
            raise RuntimeError(f"Brown public response exceeded {MAX_RESPONSE_BYTES} bytes: {url}")
        return body

    def page(self) -> str:
        return self._open(COURSES_URL).decode("utf-8", "replace")

    def api(self, route: str, payload: dict[str, Any]) -> Any:
        url = SEARCH_API_URL if route == "search" else DETAILS_API_URL
        body = quote(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), safe="").encode("ascii")
        try:
            return json.loads(self._open(url, data=body).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Brown {route} endpoint did not return JSON") from exc


def group_offerings(results: list[dict[str, Any]], subjects: dict[str, str], terms: dict[str, str], checked_on: str) -> tuple[list[dict[str, Any]], dict[tuple[str, str], dict[str, list[dict[str, Any]]]]]:
    groups: dict[str, dict[str, Any]] = {}
    detail_groups: dict[tuple[str, str], dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for raw in results:
        code = clean_text(str(raw.get("code", "")))
        title = clean_text(str(raw.get("title", "")))
        if not code or not title or not raw.get("crn"):
            continue
        key = canonical_course_key(code, title)
        subject_code = code.split(" ", 1)[0]
        course = groups.get(key)
        if course is None:
            course = {
                "course_key": key,
                "code": code,
                "title": title,
                "subject_code": subject_code,
                "academic_subject": subjects.get(subject_code, "Subject label not available in source selector"),
                "institution": "Brown University",
                "catalog_year": ACADEMIC_YEAR,
                "catalog_snapshot_date": checked_on,
                "description": "",
                "description_html": "",
                "description_status": "not-yet-researched",
                "term_offerings": {},
                "source_url": COURSES_URL,
                "source_urls": [COURSES_URL, SEARCH_API_URL, DETAILS_API_URL],
                "degree_role": "Not mapped to a specific degree requirement",
            }
            groups[key] = course
        section = normalize_section(raw, terms)
        term = section["term_code"]
        offering = course["term_offerings"].setdefault(term, {
            "term_code": term,
            "term_name": section["term_name"],
            "sections": [],
        })
        offering["sections"].append(section)
        detail_groups[(key, term)]["sections"].append(raw)

    courses = list(groups.values())
    for course in courses:
        offerings = list(course["term_offerings"].values())
        for offering in offerings:
            offering["sections"].sort(key=lambda section: (section["section_number"], section["crn"]))
        offerings.sort(key=lambda offering: offering["term_code"])
        course["term_offerings"] = offerings
    return sorted(courses, key=lambda c: (c["subject_code"], c["code"], c["title"])), detail_groups


def enrich_courses(courses: list[dict[str, Any]], detail_groups: dict[tuple[str, str], dict[str, list[dict[str, Any]]]], *, client: BrownClient,
                   checked_on: str, delay: float = 0.05, progress_every: int = 250) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    course_by_key = {course["course_key"]: course for course in courses}
    material_rows = []
    ordered_groups = sorted(detail_groups.items(), key=lambda item: (item[0][0], item[0][1]))
    total = len(ordered_groups)
    for index, ((course_key, term), group) in enumerate(ordered_groups, 1):
        raw_sections = group["sections"]
        crns = list(dict.fromkeys(str(row.get("crn", "")) for row in raw_sections if row.get("crn")))
        if not crns:
            continue
        key = f"crn:{crns[0]}" if len(crns) == 1 else ""
        payload = {"group": f"code:{course_by_key[course_key]['code']}", "key": key,
                   "matched": "crn:" + ",".join(crns), "srcdb": term}
        try:
            response = client.api("details", payload)
            term_evidence, detail = normalize_detail_evidence(course_key, term, crns, response, checked_on)
        except (RuntimeError, OSError, ValueError, TypeError) as exc:
            term_evidence = {"term_code": term, "section_crns": crns, "checked_on": checked_on,
                             "detail_status": "unavailable", "error": str(exc), "source_url": DETAILS_API_URL}
            detail = None
        course = course_by_key[course_key]
        if detail:
            if not course["description"] and detail["description"]:
                course["description"] = detail["description"]
                course["description_html"] = detail["description_html"]
            offering = next(o for o in course["term_offerings"] if o["term_code"] == term)
            offering["description"] = detail["description"]
            offering["description_html"] = detail["description_html"]
            if detail["materials"]:
                material_rows.extend(detail["materials"])
        group["evidence"] = term_evidence
        if delay:
            time.sleep(delay)
        if progress_every and index % progress_every == 0:
            print(f"Brown detail lookups: {index}/{total}", file=sys.stderr, flush=True)

    ledger = []
    grouped_materials: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in material_rows:
        grouped_materials[item["course_key"]].append(item)
    for course in courses:
        course["description_status"] = "present" if course["description"] else "not-present-in-public-details"
        term_evidence = [detail_groups[(course["course_key"], offering["term_code"])].get("evidence", {})
                         for offering in course["term_offerings"]]
        material_items = grouped_materials.get(course["course_key"], [])
        status = materials_status(term_evidence, material_items)
        lookup_sources = []
        for term_item in term_evidence:
            if term_item.get("syllabus_link"):
                lookup_sources.append({
                    "material_type": "course syllabus",
                    "source_title": term_item["syllabus_link"]["label"],
                    "source_url": COURSES_URL,
                    "access_status": term_item["syllabus_link"]["access"],
                    "evidence_excerpt": term_item["syllabus_link"]["evidence_excerpt"],
                    "evidence_location": "Courses @ Brown detail field resources_syllabus_html",
                    "term_code": term_item["term_code"],
                    "section_crns": term_item["section_crns"],
                    "checked_on": checked_on,
                })
            if term_item.get("bookstore_lookup_url"):
                lookup_sources.append({
                    "material_type": "Brown Bookstore course adoption lookup",
                    "source_title": term_item.get("bookstore_lookup_label") or "Purchase Books",
                    "source_url": term_item["bookstore_lookup_url"],
                    "access_status": "lookup link returned; actual list not retrieved in this snapshot",
                    "evidence_excerpt": term_item.get("bookstore_lookup_label"),
                    "evidence_location": "Courses @ Brown detail field bookstore_button",
                    "term_code": term_item["term_code"],
                    "section_crns": term_item["section_crns"],
                    "checked_on": checked_on,
                })
            elif term_item.get("bookstore_lookup_varies"):
                lookup_sources.append({
                    "material_type": "Brown Bookstore course adoption lookup",
                    "source_title": "Purchase Books link varies by section",
                    "source_url": DETAILS_API_URL,
                    "access_status": "aggregate detail response hides section-level lookup link",
                    "evidence_excerpt": "bookstore_button: varies by section",
                    "evidence_location": "Courses @ Brown detail field varyFields.bookstore_button",
                    "term_code": term_item["term_code"],
                    "section_crns": term_item["section_crns"],
                    "checked_on": checked_on,
                })
        ledger.append({
            "course_key": course["course_key"],
            "course_code": course["code"],
            "course_title": course["title"],
            "status": status,
            "status_evidence": materials_status_evidence(status),
            "checked_on": checked_on,
            "materials": material_items,
            "lookup_sources": lookup_sources,
            "term_evidence": term_evidence,
            "knowledge_processed": False,
        })
    return courses, ledger


def summarize(courses: list[dict[str, Any]], ledger: list[dict[str, Any]], sections: int,
              detail_groups: int, checked_on: str, subject_count: int, term_options: dict[str, str]) -> dict[str, Any]:
    status_counts: dict[str, int] = defaultdict(int)
    for row in ledger:
        status_counts[row["status"]] += 1
    offering_counts: dict[str, int] = defaultdict(int)
    for course in courses:
        for offering in course["term_offerings"]:
            offering_counts[offering["term_code"]] += len(offering["sections"])
    return {
        "institution": "Brown University",
        "catalog_year": ACADEMIC_YEAR,
        "checked_on": checked_on,
        "catalog_scope": "Public Courses @ Brown Any Term (2026-27) snapshot; current scheduled course sections, not the entire annual Bulletin course catalogue",
        "courses_page_url": COURSES_URL,
        "catalog_search_api": SEARCH_API_URL,
        "course_details_api": DETAILS_API_URL,
        "annual_bulletin_course_index_test": {
            "url": "https://bulletin.brown.edu/coursesaz/",
            "http_status": 200,
            "page_title": "Under Construction < Brown University",
            "interpretation": "The annual Bulletin course A-Z index was not a usable course inventory when tested; the public Courses @ Brown Any Term roster is the best official 2026-27 offering source found.",
        },
        "any_term_code": ANY_TERM_CODE,
        "course_records": len(courses),
        "course_sections": sections,
        "detail_queries": detail_groups,
        "represented_subject_codes": len(set(c["subject_code"] for c in courses)),
        "subjects_available_in_search_selector": subject_count,
        "term_sections": dict(sorted(offering_counts.items())),
        "term_options_visible_in_source": term_options,
        "materials_status_counts": dict(sorted(status_counts.items())),
        "actual_material_records": sum(len(row["materials"]) for row in ledger),
        "course_descriptions_missing": sum(not course["description"] for course in courses),
        "course_identity": "Exact Brown course code + title; sections aggregated within a code/title identity; no cross-list merging without source evidence",
        "coverage_limits": [
            "Only terms and sections returned by the public Any Term search are included. The Brown Bulletin /coursesaz/ page returned an Under Construction page when tested.",
            "The C@B syllabus link is a login,fetch-syllabus action; the public detail endpoint exposes the link but not syllabus contents.",
            "The public detail field resources_materials_html was checked for every course/term group. Empty fields are reported as no public material evidence only when no restricted lookup path was exposed.",
            "The Brown Bookstore link exposes a course adoption lookup route. Its documented adapter service path was tested and returned HTTP 404; the Bookstore adoption service could not resolve tested C@B CRNs to current adoption lists. No textbook was inferred from a course title or a purchase link.",
            "Course titles, descriptions, and registration listings are not evidence that the underlying knowledge was read or processed.",
        ],
        "storefront_endpoint_tests": {
            "tested_at": checked_on,
            "adapter_url_pattern": "https://www.shopbrown.com/sca-dev-2022-1-0/extensions/NSeComm/AdoptionSearchAdapter/1.0.0/Modules/Main/SuiteScript2/AdoptionSearch.Adapter.Service.ss?crn={crn}&termCode={term}&schooldId=1",
            "adapter_http_status": 404,
            "adoption_service_url_pattern": "https://www.shopbrown.com/sca-dev-2022-1-0/extensions/CampusStores/AdoptionSearchExtension/1.2.6/services/AdoptionSearch.Service.ss?searchAdoptions=true&ccId={course_id}",
            "tested_crn_as_ccId": "13666 returned a legacy 2023 Spring `COMP` Individual Independent Study record, not the CSCI 0111/2026-Fall class; 1629 returned undefined metadata with null items.",
            "interpretation": "The public bookstore path is not a reliable course-material result source without the unavailable CRN-to-adoption adapter; materials remain unresolved where no explicit C@B materials citation was public.",
        },
        "syllabus_endpoint_test": {
            "tested_at": checked_on,
            "url_pattern": "https://cab.brown.edu/api/?page=sisproxy&action=courseinfo&term_code={term}&crn={crn}&subj_code={subject}&crse_numb={course_number}",
            "tested_course": "AFRI 0090, Fall 2026, CRN 15141",
            "http_status": 200,
            "response": "courseInfo({\"error\":\"Internal processing error\",\"errorDetails\":\"Security Error\"})",
            "interpretation": "The publicly visible syllabus control invokes this proxy, but syllabus content is blocked outside Brown's authorized SAM context.",
        },
        "files": [],
    }


def write_snapshot(out_dir: Path, courses: list[dict[str, Any]], ledger: list[dict[str, Any]], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for filename, payload in (("brown-courses.json.xz", {"institution": "Brown University", "courses": courses}),
                              ("brown-materials.json.xz", {"institution": "Brown University", "materials": ledger})):
        raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        compressed = lzma.compress(raw, preset=6)
        (out_dir / filename).write_bytes(compressed)
        entries.append({"file": filename, "collection": "courses" if "courses" in payload else "materials",
                        "records": len(courses) if "courses" in payload else len(ledger),
                        "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()})
    manifest["files"] = entries
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def import_live(*, out_dir: Path, detail_delay: float = 0.05, checked_on: str | None = None,
                client: BrownClient | None = None) -> dict[str, Any]:
    checked_on = checked_on or date.today().isoformat()
    client = client or BrownClient()
    subjects, terms = parse_source_options(client.page())
    response = client.api("search", {"other": {"srcdb": ANY_TERM_CODE}, "criteria": []})
    if not isinstance(response, dict) or response.get("fatal") or not isinstance(response.get("results"), list):
        raise RuntimeError(f"Brown search API returned an unexpected result: {response!r}")
    results = response["results"]
    if int(response.get("count", -1)) != len(results):
        raise RuntimeError(f"Brown search result count mismatch: API reports {response.get('count')}, received {len(results)}")
    courses, detail_groups = group_offerings(results, subjects, terms, checked_on)
    courses, ledger = enrich_courses(courses, detail_groups, client=client, checked_on=checked_on, delay=detail_delay)
    manifest = summarize(courses, ledger, len(results), len(detail_groups), checked_on, len(subjects), terms)
    write_snapshot(out_dir, courses, ledger, manifest)
    print(f"Saved {len(courses)} Brown course identities, {len(results)} sections, {len(ledger)} materials records to {out_dir}")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "brown-cab-2026-27")
    parser.add_argument("--detail-delay", type=float, default=0.05,
                        help="Pause between per-course/term detail lookups (seconds; default 0.05)")
    args = parser.parse_args()
    try:
        import_live(out_dir=args.out, detail_delay=args.detail_delay)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
