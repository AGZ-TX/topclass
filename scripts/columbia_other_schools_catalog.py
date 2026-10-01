#!/usr/bin/env python3
"""Capture public 2026-27 Columbia College/GS bulletin course descriptions."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/expansion/columbia-other-schools-catalog-2026-27"
CATALOG_YEAR = "2026-27"
INSTITUTION = "Columbia University"
CC_INDEX_URL = "https://bulletin.columbia.edu/columbia-college/departments-instruction/"
GS_INDEX_URL = "https://bulletin.columbia.edu/general-studies/majors-concentrations/"
GS_SPECIAL_PAGES = [
    ("History and Philosophy of Science", "https://bulletin.columbia.edu/general-studies/courses/history-philosophy-science/"),
    ("Colloquia, Interdepartmental Seminars, and Professional School Offerings",
     "https://bulletin.columbia.edu/general-studies/courses/colloquia-interdepartmental-seminars-professional-school-offerings/"),
]
GSAPP_COURSES_URL = "https://www.arch.columbia.edu/courses"
TERM_RE = re.compile(r"\b(Fall|Spring|Summer)\s+(2026|2027)\b", re.I)
POINTS_RE = re.compile(r"\s+([0-9]+(?:\.[0-9]+)?(?:\s*[-–]\s*[0-9]+(?:\.[0-9]+)?)?)\s+points?\s*\.?$", re.I)
COURSE_HEADER_RE = re.compile(
    r"^([A-Z][A-Z0-9&.-]{1,10})\s+([A-Z]{1,2}\d{3,5}[A-Z]?)\s+(.+?)\s*$"
)


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def current_terms(text: str) -> list[str]:
    terms = {f"{match.group(1).title()} {match.group(2)}" for match in TERM_RE.finditer(text)}
    return sorted(terms, key=lambda term: (term.split()[1], term.split()[0]))


class BulletinParser(HTMLParser):
    """Read Acalog course paragraphs and index links without third-party parsers."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.current_link: dict[str, Any] | None = None
        self.current_capture: dict[str, Any] | None = None
        self.events: list[dict[str, str]] = []
        self.courseblock_depth = 0

    @staticmethod
    def _classes(attrs: list[tuple[str, str | None]]) -> set[str]:
        return set((dict(attrs).get("class") or "").split())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag == "a" and attrs_dict.get("href"):
            self.current_link = {"href": attrs_dict["href"] or "", "text": []}
        if tag == "div":
            if self.courseblock_depth:
                self.courseblock_depth += 1
            elif "courseblock" in self._classes(attrs):
                self.courseblock_depth = 1
        if tag in {"p", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.current_capture = {"tag": tag, "class": " ".join(sorted(self._classes(attrs))),
                                    "text": [], "has_strong": False}
        elif tag in {"td", "th"}:
            self.current_capture = {"tag": tag, "class": " ".join(sorted(self._classes(attrs))),
                                    "text": [], "has_strong": False}
        elif tag == "strong" and self.current_capture is not None:
            self.current_capture["has_strong"] = True

    def handle_data(self, data: str) -> None:
        if self.current_link is not None:
            self.current_link["text"].append(data)
        if self.current_capture is not None:
            self.current_capture["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.current_link is not None:
            self.links.append((self.current_link["href"], clean_text(" ".join(self.current_link["text"]))))
            self.current_link = None
        if tag == "p" and self.current_capture is not None and self.current_capture["tag"] == "p":
            self.events.append({"kind": "paragraph", "class": self.current_capture["class"],
                                "text": clean_text(" ".join(self.current_capture["text"])),
                                "has_strong": "true" if self.current_capture["has_strong"] else "false"})
            self.current_capture = None
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self.current_capture is not None:
            self.events.append({"kind": "heading", "class": self.current_capture["class"],
                                "text": clean_text(" ".join(self.current_capture["text"]))})
            self.current_capture = None
        elif tag in {"td", "th"} and self.current_capture is not None:
            self.events.append({"kind": "cell", "class": self.current_capture["class"],
                                "text": clean_text(" ".join(self.current_capture["text"]))})
            self.current_capture = None
        if tag == "div" and self.courseblock_depth:
            self.courseblock_depth -= 1
            if self.courseblock_depth == 0:
                self.events.append({"kind": "courseblock-end", "class": "", "text": ""})


def parse_page(html: str) -> BulletinParser:
    parser = BulletinParser()
    parser.feed(html)
    return parser


def discover_pages(index_html: str, index_url: str, path_prefix: str,
                   source_key: str, exclude_search: bool = False) -> list[dict[str, str]]:
    parser = parse_page(index_html)
    pages: dict[str, str] = {}
    for href, label in parser.links:
        url = urljoin(index_url, href)
        parsed = urlparse(url)
        path = parsed.path.rstrip("/")
        if parsed.scheme != "https" or parsed.netloc != "bulletin.columbia.edu":
            continue
        if not parsed.path.startswith(path_prefix):
            continue
        if path == path_prefix.rstrip("/"):
            continue
        if exclude_search and path.endswith("/search"):
            continue
        pages[url] = label or path.rsplit("/", 1)[-1].replace("-", " ").title()
    return [{"url": url, "department": label, "source_key": source_key}
            for url, label in sorted(pages.items())]


def parse_course_events(events: list[dict[str, str]]) -> tuple[list[dict[str, Any]], list[str]]:
    courses: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    active_heading_terms: list[str] = []
    unparsed_headers: list[str] = []

    def finish() -> None:
        nonlocal current
        if current is None:
            return
        current["description"] = clean_text(" ".join(current.pop("description_parts")))
        current["term_offerings"] = sorted(set(current.pop("term_context") +
                                                   current["heading_terms"] +
                                                   current_terms(current["title_line"] + " " + current["description"])))
        courses.append(current)
        current = None

    for event in events:
        text = event.get("text", "")
        kind = event.get("kind")
        classes = set(event.get("class", "").split())
        if kind == "heading":
            finish()
            terms = current_terms(text)
            if terms:
                active_heading_terms = terms
            continue
        if kind == "cell":
            if current is not None:
                current["term_context"].extend(current_terms(text))
            continue
        if kind == "courseblock-end":
            finish()
            continue
        if kind != "paragraph" or not text:
            continue

        is_course_title = ("courseblocktitle" in classes or
                           (event.get("has_strong") == "true" and bool(COURSE_HEADER_RE.match(text))))
        if is_course_title:
            if COURSE_HEADER_RE.match(text):
                finish()
                current = {"title_line": text, "description_parts": [], "term_context": [],
                           "heading_terms": list(active_heading_terms)}
            elif current is not None:
                # Acalog sometimes marks a continuation sentence inside one
                # courseblock as a courseblocktitle; keep it with that course.
                current["description_parts"].append(text)
            else:
                unparsed_headers.append(text)
            continue
        if current is not None:
            current["description_parts"].append(text)
            current["term_context"].extend(current_terms(text))
    finish()
    return courses, unparsed_headers


def parse_course_block(block: dict[str, Any], page: dict[str, str], checked_on: str) -> dict[str, Any]:
    title_line = clean_text(block["title_line"])
    credits_match = POINTS_RE.search(title_line.rstrip(" ."))
    without_credits = title_line[:credits_match.start()].rstrip(" .") if credits_match else title_line.rstrip(" .")
    match = COURSE_HEADER_RE.match(without_credits)
    if match:
        subject_code, number, title = match.groups()
        code = f"{subject_code} {number}"
        parse_status = "parsed"
    else:
        code = "UNPARSED:" + hashlib.sha256(title_line.encode()).hexdigest()[:12]
        subject_code = ""
        title = without_credits
        parse_status = "needs-review"
    description = clean_text(block.get("description", ""))
    identity = "\0".join((code.casefold(), title.casefold(), description.casefold()))
    fingerprint = hashlib.sha256(identity.encode()).hexdigest()[:12]
    division_match = re.match(r"([A-Z]{1,2})\d{3,5}[A-Z]?", number if match else "")
    division_code = division_match.group(1) if division_match else ""
    population = {
        "0": "Course cannot be credited toward a degree",
        "A": "Architecture, Planning, and Preservation designation",
        "AF": "School of the Arts film designation",
        "AR": "School of the Arts interdisciplinary designation",
        "AS": "School of the Arts sound-arts designation",
        "AT": "School of the Arts theatre designation",
        "AV": "School of the Arts visual-arts designation",
        "AW": "School of the Arts writing designation",
        "BC": "Barnard College course designation",
        "CC": "Columbia College student designation",
        "E": "Engineering course designation",
        "GR": "Graduate student designation",
        "GS": "General Studies student designation",
        "UN": "Undergraduate",
        "GU": "Undergraduate and graduate",
        "PS": "School of Professional Studies student designation",
        "S": "Summer course designation",
        "U": "School of International and Public Affairs designation",
        "V": "Joint Barnard College/Columbia course designation",
        "W": "Other interfaculty course designation",
        "H": "Reid Hall Paris program designation",
        "I": "Berlin Consortium program designation",
        "N": "Noncredit course designation",
        "OC": "Off-campus course open to multiple populations",
        "P": "Public Health course designation",
        "Z": "American Language Program designation",
    }.get(division_code, "Not determined from the course designator")
    credits = credits_match.group(1) if credits_match else ""
    term_offerings = [term for term in block.get("term_offerings", [])
                      if term in {"Fall 2026", "Spring 2027", "Summer 2026", "Summer 2027"}]
    return {
        "course_key": f"columbia:fas:{code}:{fingerprint}",
        "course_record_id": f"COLUMBIA-FAS:{code}:{fingerprint}",
        "university": INSTITUTION,
        "school_scope": "Faculty of Arts and Sciences Bulletin pages for Columbia College and General Studies; official course designators preserve other divisions and affiliate course populations when listed",
        "course_code": code,
        "course_title": clean_text(title.rstrip(" .;")),
        "description": description,
        "subject_code": subject_code,
        "division_code": division_code,
        "division_population_note": population,
        "catalog_department": page["department"],
        "source_index": page["source_key"],
        "source_indexes": page.get("source_indexes", [page["source_key"]]),
        "catalog_year": CATALOG_YEAR,
        "catalog_snapshot_date": checked_on,
        "catalog_status": "Listed in the linked 2026-27 Columbia College or General Studies Bulletin program page",
        "term_offerings": sorted(set(term_offerings)),
        "offering_status": "2026-27-term-row-observed" if term_offerings else "no-2026-27-term-row-observed",
        "offering_status_note": "Term labels are preserved only when present in the course-page text or its section heading; absence is not evidence that the course is not offered.",
        "credits": {"catalog_points": credits} if credits else {},
        "degree_role": "Not mapped to a specific degree requirement",
        "source_url": page["url"],
        "source_urls": [page["url"]],
        "source_description_title": title_line,
        "parse_status": parse_status,
        "materials_research_status": "not-researched-in-this-catalog-import",
        "knowledge_processed": False,
    }


def import_pages(pages: list[dict[str, Any]], checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    grouped: dict[str, dict[str, Any]] = {}
    raw_course_blocks = 0
    unparsed_headers: list[dict[str, Any]] = []
    page_status_counts = Counter(page.get("status", "not-researched") for page in pages)
    for page in pages:
        if page.get("status") != "fetched":
            continue
        raw_course_blocks += len(page.get("course_blocks", []))
        raw_unparsed = page.get("unparsed_headers", [])
        if isinstance(raw_unparsed, list):
            unparsed_headers.extend({"source_url": page["url"], "text": text}
                                    for text in raw_unparsed)
        elif raw_unparsed:
            # Legacy checkpoint stores counts only. Preserve the unresolved
            # count rather than treating it as zero evidence.
            unparsed_headers.extend({"source_url": page["url"], "text": None}
                                    for _ in range(int(raw_unparsed)))
        for block in page.get("course_blocks", []):
            row = parse_course_block(block, page, checked_on)
            old = grouped.get(row["course_key"])
            if old is None:
                grouped[row["course_key"]] = row
                continue
            old["source_urls"] = sorted(set(old["source_urls"] + row["source_urls"]))
            old["source_url"] = old["source_urls"][0]
            source_pages = {item["source_url"]: item for item in old.get("source_pages", [])}
            source_pages[page["url"]] = {"source_url": page["url"],
                                          "department": page["department"],
                                          "source_indexes": page.get("source_indexes", [page["source_key"]])}
            old["source_pages"] = [source_pages[url] for url in sorted(source_pages)]
            old["source_indexes"] = sorted(set(old.get("source_indexes", []) + row.get("source_indexes", [])))
            old["term_offerings"] = sorted(set(old["term_offerings"] + row["term_offerings"]))
            if row["term_offerings"]:
                old["offering_status"] = "2026-27-term-row-observed"
    courses = list(grouped.values())
    for row in courses:
        row["source_pages"] = row.get("source_pages", [{
            "source_url": row["source_url"], "department": row["catalog_department"],
            "source_indexes": row.get("source_indexes", [row["source_index"]])}])
        row["source_departments"] = sorted({item["department"] for item in row["source_pages"]})
    courses.sort(key=lambda row: (row["subject_code"], row["course_code"], row["course_title"], row["course_key"]))
    keys = [row["course_key"] for row in courses]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate course_key after exact course description merge")
    fetched = [page for page in pages if page.get("status") == "fetched"]
    indexed_pages = [page for page in pages if page.get("source_indexes")]
    payload = {
        "institution": INSTITUTION,
        "catalog_year": CATALOG_YEAR,
        "catalog_scope": "Public 2026-27 Columbia College and General Studies Bulletin program/department pages. Course designators are preserved, including shared graduate, professional-school, interfaculty, and affiliate listings; this is not a university-wide schedule.",
        "courses": courses,
    }
    manifest = {
        "institution": INSTITUTION,
        "catalog_year": CATALOG_YEAR,
        "checked_on": checked_on,
        "catalog_sources": [
            {"source_key": "columbia-college-bulletin", "url": CC_INDEX_URL,
             "scope": "2026-27 Columbia College Bulletin department/program course pages"},
            {"source_key": "general-studies-bulletin", "url": GS_INDEX_URL,
             "scope": "2026-27 School of General Studies Bulletin major/program course pages"},
        ],
        "indexed_course_pages": len(indexed_pages),
        "special_course_pages": len(pages) - len(indexed_pages),
        "fetched_course_pages": len(fetched),
        "course_page_status_counts": dict(sorted(page_status_counts.items())),
        "raw_course_blocks": raw_course_blocks,
        "deduplicated_course_records": len(courses),
        "duplicate_course_blocks_merged": raw_course_blocks - len(courses),
        "headers_not_parsed": len(unparsed_headers),
        "unparsed_header_evidence": unparsed_headers,
        "records_needing_parse_review": sum(row["parse_status"] != "parsed" for row in courses),
        "records_with_2026_27_term_rows": sum(bool(row["term_offerings"]) for row in courses),
        "complete_for_public_index_scope": bool(indexed_pages) and
            all(page.get("status") == "fetched" for page in indexed_pages) and not unparsed_headers,
        "complete_for_school_wide_scheduled_courses": False,
        "completeness_note": "If complete_for_public_index_scope is true, every course page linked by the two captured official indexes and the selected special GS pages returned public HTML. This does not establish that the pages list every Columbia course, class section, or 2026-27 offering.",
        "university_wide_schedule_used": False,
        "restricted_registrar_feeds_used": False,
        "term_absence_is_not_negative_offering_evidence": True,
        "school_coverage": other_school_coverage(),
        "no_books_downloaded": True,
        "knowledge_processed": False,
    }
    return payload, manifest


def other_school_coverage() -> list[dict[str, Any]]:
    """Document official school catalog sources and exact scope/access limits."""
    return [
        {"school": "Columbia College / Faculty of Arts and Sciences",
         "status": "imported",
         "source_urls": [CC_INDEX_URL],
         "scope": "All eligible course pages linked from the official departments/programs index; course listings include some non-CC division designators.",
         "complete_for": "linked public index pages only; not term-section schedules or all university classes"},
        {"school": "School of General Studies",
         "status": "imported",
         "source_urls": [GS_INDEX_URL] + [url for _, url in GS_SPECIAL_PAGES],
         "scope": "All eligible major/program pages linked from the public 2026-27 GS Bulletin index, plus two course-description pages.",
         "complete_for": "linked public index pages only; not term-section schedules or all university classes"},
        {"school": "Graduate School of Arts and Sciences",
         "status": "partial",
         "source_urls": [CC_INDEX_URL, GS_INDEX_URL],
         "scope": "Some graduate course designators appear in the shared College/GS subject pages. No distinct comprehensive 2026-27 GSAS course-description index is captured.",
         "complete_for": None},
        {"school": "School of the Arts",
         "status": "partial",
         "source_urls": [CC_INDEX_URL, GS_INDEX_URL,
                         "https://arts.columbia.edu/visual-arts-sound-art/graduate",
                         "https://arts.columbia.edu/film-and-media-studies/curriculum"],
         "scope": "Undergraduate course pages linked from the CC/GS Bulletins are included; discovered graduate course-description pages are program-specific and not year-complete.",
         "complete_for": None},
        {"school": "School of International and Public Affairs",
         "status": "source-access-limited",
         "source_urls": ["https://www.sipa.columbia.edu/sipa-education/bulletin",
                         "https://www.sipa.columbia.edu/sipa-education/bulletin/registration"],
         "http_status": 403,
         "scope": "Official 2026-27 SIPA Bulletin and course registration page; the capture client received 403 once and did not retry.",
         "complete_for": None},
        {"school": "Columbia Law School",
         "status": "source-access-limited",
         "source_urls": ["https://www.law.columbia.edu/academics/courses"],
         "http_status": 200,
         "scope": "The public course-finder shell loaded and lists a 2026-27 year option; one query through its public search form timed out after 20 seconds. No course records were recovered; no retry was made.",
         "complete_for": None},
        {"school": "Columbia Business School",
         "status": "source-access-limited",
         "source_urls": ["https://courses.business.columbia.edu/"],
         "http_status": 403,
         "scope": "Official public course catalog front end; one request returned 403 and was not retried.",
         "complete_for": None},
        {"school": "Mailman School of Public Health",
         "status": "source-access-limited-authentication-required",
         "source_urls": ["https://www.publichealth.columbia.edu/academics/course-directory",
                         "https://vergil.columbia.edu/"],
         "scope": "The official directory states that current active course search in Vergil requires a UNI login; the authenticated catalog was not accessed.",
         "complete_for": None},
        {"school": "Columbia Journalism School",
         "status": "source-access-limited",
         "source_urls": ["https://journalism.columbia.edu/content/cross-registration"],
         "http_status": 403,
         "scope": "Official Fall 2026 cross-registration course page; one request returned 403 and was not retried. This source would be cross-registration-only even when accessible.",
         "complete_for": None},
        {"school": "Columbia School of Social Work",
         "status": "source-access-limited",
         "source_urls": ["https://socialwork.columbia.edu/content/student-enrollment-and-registration"],
         "http_status": 403,
         "scope": "Official page links a current/past CSSW course list; one request returned 403 and was not retried.",
         "complete_for": None},
        {"school": "School of Professional Studies",
         "status": "no-school-wide-public-2026-27-catalog-identified",
         "source_urls": ["https://sps.columbia.edu/academics/visiting-students/university-courses",
                         "https://sps.columbia.edu/students/student-advising-academic-success/course-registration/registration-instructions"],
         "scope": "Official SPS pages direct students to the university Directory of Classes for course information. That separate Registrar catalog/feed was not used.",
         "complete_for": None},
        {"school": "Columbia School of Nursing",
         "status": "not-catalog-year-scoped",
         "source_urls": ["https://www.nursing.columbia.edu/academics/courses",
                         "https://www.nursing.columbia.edu/students/academic-calendar/core-schedule"],
         "scope": "Public course descriptions and a 2026-27 core schedule are discoverable; a school-wide annual course catalog was not established in this pass.",
         "complete_for": None},
        {"school": "Vagelos College of Physicians and Surgeons",
         "status": "not-catalog-year-scoped",
         "source_urls": ["https://www.vagelos.columbia.edu/education/academic-programs/md-program/curriculum/md-curriculum/fundamentals/course-descriptions"],
         "scope": "Public MD curriculum descriptions are available, but the page is not a comprehensive 2026-27 course catalog.",
         "complete_for": None},
        {"school": "College of Dental Medicine",
         "status": "not-catalog-year-scoped",
         "source_urls": ["https://www.dental.columbia.edu/education/dds-program/curriculum/year-one",
                         "https://www.dental.columbia.edu/education/dds-program/curriculum/year-two",
                         "https://www.dental.columbia.edu/education/dds-program/academic-calendars/2026-2027"],
         "scope": "Public year-by-year DDS curriculum descriptions and a 2026-27 academic calendar are available, but not a comprehensive annual course catalog in this source pass.",
         "complete_for": None},
        {"school": "Columbia Climate School",
         "status": "partial-title-only-term-plan",
         "source_urls": ["https://undergrad.climate.columbia.edu/content/2026-glance",
                         "https://www.climate.columbia.edu/course-registration-enrollment"],
         "scope": "Public 2026 undergraduate program schedules list course numbers/titles; full current descriptions are directed to the Directory of Courses/Vergil. No comprehensive 2026-27 school course catalog was imported.",
         "complete_for": None},
        {"school": "Graduate School of Architecture, Planning and Preservation",
         "status": "partial-title-only-term-snapshot",
         "source_urls": [GSAPP_COURSES_URL,
                         "https://www.arch.columbia.edu/courses/10568-6253"],
         "scope": "The public GSAPP course page lists Fall 2026 section titles, instructors, requirements, session/points, and call numbers. Its course-detail page exposes section metadata and a syllabus link but no catalog description text. The Fall 2026 all-program view is imported as term facts; it is not a 2026-27 annual catalog.",
         "complete_for": "Public Fall 2026 all-program results returned by the GSAPP course page only"},
    ]


class GSAPPCourseRows(HTMLParser):
    """Extract public GSAPP Fall course rows and their per-section metadata."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, Any]] = []
        self.row: dict[str, Any] | None = None
        self.cell: dict[str, Any] | None = None
        self.link: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "tr" and values.get("data-href"):
            self.row = {"detail_path": values["data-href"], "cells": []}
        elif tag == "td" and self.row is not None:
            self.cell = {"text": [], "links": []}
        elif tag == "a" and values.get("href") and self.cell is not None:
            self.link = {"href": values["href"] or "", "text": []}

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell["text"].append(data)
        if self.link is not None:
            self.link["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.link is not None and self.cell is not None:
            self.cell["links"].append({"href": self.link["href"],
                                       "text": clean_text(" ".join(self.link["text"]))})
            self.link = None
        elif tag == "td" and self.cell is not None and self.row is not None:
            self.cell["value"] = clean_text(" ".join(self.cell.pop("text")))
            self.row["cells"].append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row["cells"]:
                self.rows.append(self.row)
            self.row = None


def parse_gsapp_offerings(html: str, checked_on: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    parser = GSAPPCourseRows()
    parser.feed(html)
    term_match = re.search(
        r'<option\b[^>]*selected=["\']selected["\'][^>]*value=["\']([^"\']+)["\']', html, re.I)
    term = clean_text(term_match.group(1)) if term_match else "term-not-established"
    courses: dict[str, dict[str, Any]] = {}
    offerings = []
    unparsed = []
    for raw_row in parser.rows:
        cells = raw_row["cells"]
        if len(cells) < 9:
            unparsed.append({"detail_path": raw_row["detail_path"], "cells": cells})
            continue
        full_code = cells[0]["value"].replace("\u2011", "-").replace("\u2013", "-")
        match = re.fullmatch(r"([A-Z][A-Z0-9]*\d{3,5}[A-Z]?)(?:-(\d+))?", full_code)
        title = cells[1]["value"]
        if not match or not title:
            unparsed.append({"detail_path": raw_row["detail_path"], "course_code": full_code,
                             "course_title": title, "cells": cells})
            continue
        code, section = match.groups()
        identity = "\0".join((code.casefold(), title.casefold()))
        fingerprint = hashlib.sha256(identity.encode()).hexdigest()[:12]
        course_key = f"columbia:gsapp:{code}:{fingerprint}"
        course = courses.setdefault(course_key, {
            "course_key": course_key,
            "course_record_id": f"COLUMBIA-GSAPP:{code}:{fingerprint}",
            "university": INSTITUTION,
            "school_scope": "Graduate School of Architecture, Planning and Preservation",
            "course_code": code,
            "course_title": title,
            "description": "",
            "description_status": "not-provided-by-public-term-list",
            "catalog_department": "Graduate School of Architecture, Planning and Preservation",
            "catalog_year": CATALOG_YEAR,
            "catalog_snapshot_date": checked_on,
            "catalog_status": "Course title present in public GSAPP term-specific course list; annual catalog scope not established",
            "term_offerings": [term] if term != "term-not-established" else [],
            "offering_status": "term-specific-section-row-observed" if term != "term-not-established" else "term-not-established",
            "offering_status_note": "This is a section-list fact, not a claim that the course appears in an annual catalog.",
            "source_url": GSAPP_COURSES_URL,
            "source_urls": [GSAPP_COURSES_URL],
            "source_description_title": title,
            "program_codes": [],
            "parse_status": "parsed-title-only-term-row",
            "materials_research_status": "not-researched-in-this-catalog-import",
            "knowledge_processed": False,
        })
        detail_url = urljoin("https://www.arch.columbia.edu", raw_row["detail_path"])
        offer = {
            "offering_key": hashlib.sha256(
                f"{course_key}\0{section or 'unsectioned'}\0{cells[8]['value'] if len(cells) > 8 else ''}\0{term}".encode()
            ).hexdigest()[:20],
            "course_key": course_key,
            "course_code": code,
            "section_code": section or "not-stated",
            "course_title": title,
            "term": term,
            "instructor": cells[3]["value"],
            "syllabus_link": next((link["href"] for link in cells[4].get("links", [])), ""),
            "requirements_and_sequence": [cells[5]["value"]] if cells[5]["value"] else [],
            "location_and_time": cells[6]["value"],
            "session_and_points": cells[7]["value"],
            "call_number": cells[8]["value"] if len(cells) > 8 else "",
            "source_url": GSAPP_COURSES_URL,
            "course_detail_url": detail_url,
            "course_detail_page_checked": False,
        }
        for requirement in offer["requirements_and_sequence"]:
            if requirement not in course["program_codes"]:
                course["program_codes"].append(requirement)
        offer["source_row_count"] = 1
        offerings.append(offer)
    rows = sorted(courses.values(), key=lambda row: (row["course_code"], row["course_title"], row["course_key"]))
    unique_offerings: dict[str, dict[str, Any]] = {}
    for offer in offerings:
        existing = unique_offerings.get(offer["offering_key"])
        if existing is None:
            unique_offerings[offer["offering_key"]] = offer
            continue
        existing["requirements_and_sequence"] = sorted(set(
            existing["requirements_and_sequence"] + offer["requirements_and_sequence"]))
        existing["source_row_count"] += offer["source_row_count"]
    offerings = [unique_offerings[key] for key in sorted(unique_offerings)]
    for row in rows:
        row["program_codes"] = sorted(set(row["program_codes"]))
    return rows, offerings, {"source_url": GSAPP_COURSES_URL, "status": "fetched", "http_status": 200,
                             "checked_on": checked_on, "term": term, "raw_rows": len(parser.rows),
                             "unique_course_records": len(rows), "parsed_offering_rows": len(offerings),
                             "duplicate_program_listing_rows_merged": len(parser.rows) - len(offerings),
                             "unparsed_rows": unparsed, "description_text_provided": False}


def integrate_additional_sources(payload: dict[str, Any], manifest: dict[str, Any],
                                 additional: list[dict[str, Any]]) -> None:
    """Add separately scoped term-list sources without blending them into catalog text."""
    gsapp_record_count = 0
    gsapp_offerings: list[dict[str, Any]] = []
    gsapp_status: dict[str, Any] | None = None
    for source in additional:
        meta = source.get("source", {})
        if meta.get("source_url") != GSAPP_COURSES_URL:
            continue
        gsapp_status = meta
        if meta.get("status") == "fetched":
            new_courses = source.get("course_records", [])
            new_offerings = source.get("term_offerings", [])
            payload["courses"].extend(new_courses)
            payload.setdefault("term_offerings", []).extend(new_offerings)
            gsapp_record_count += len(new_courses)
            gsapp_offerings.extend(new_offerings)
    if gsapp_record_count:
        keys = [row["course_key"] for row in payload["courses"]]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate course_key across FAS and GSAPP records")
        payload["courses"].sort(key=lambda row: (row.get("subject_code", ""), row["course_code"],
                                                   row["course_title"], row["course_key"]))
    fas_records = manifest["deduplicated_course_records"]
    manifest["fas_course_description_records"] = fas_records
    manifest["gsapp_course_identity_records"] = gsapp_record_count
    manifest["gsapp_term_offering_rows"] = len(gsapp_offerings)
    manifest["gsapp_raw_program_listing_rows"] = (gsapp_status or {}).get("raw_rows", 0)
    manifest["gsapp_duplicate_program_listing_rows_merged"] = (
        (gsapp_status or {}).get("duplicate_program_listing_rows_merged", 0))
    manifest["gsapp_unparsed_rows"] = len((gsapp_status or {}).get("unparsed_rows", []))
    manifest["gsapp_offering_source_url"] = GSAPP_COURSES_URL
    manifest["gsapp_offering_term"] = (gsapp_status or {}).get("term")
    manifest["complete_for_gsapp_fall_2026_all_program_view"] = bool(
        gsapp_status and gsapp_status.get("status") == "fetched" and
        gsapp_status.get("term") == "Fall 2026" and not gsapp_status.get("unparsed_rows"))
    manifest["deduplicated_course_records"] = len(payload["courses"])
    manifest["records_with_2026_27_term_rows"] = (
        manifest["records_with_2026_27_term_rows"] + gsapp_record_count)
    manifest["collection_scope_note"] = (
        "The courses collection contains annual FAS course descriptions plus GSAPP Fall 2026 course identities; "
        "GSAPP term-specific section facts are stored in the separate term_offerings array. "
        "GSAPP course descriptions remain empty where the public term list did not provide description text.")
    coverage = next((item for item in manifest["school_coverage"]
                     if item["school"] == "Graduate School of Architecture, Planning and Preservation"), None)
    if coverage and gsapp_status and gsapp_status.get("status") != "fetched":
        coverage["status"] = "source-access-limited"
        coverage["scope"] += " The public Fall 2026 course-list request was not accessible in this capture."


def fetch_html(url: str, timeout: int = 20) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": "Topclass academic catalog research; source URLs retained"})
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(4_000_000)
            return {"status": "fetched", "http_status": response.status,
                    "final_url": response.geturl(), "content_type": response.headers.get("Content-Type", ""),
                    "html": raw.decode("utf-8", "replace")}
    except HTTPError as error:
        return {"status": "source-access-limited" if error.code in {401, 403, 429} else "http-error",
                "http_status": error.code, "final_url": error.geturl(), "error": str(error)}
    except (TimeoutError, URLError, OSError) as error:
        return {"status": "source-access-limited", "http_status": None, "error": str(error)}


def load_checkpoint(path: Path, checked_on: str) -> dict[str, Any]:
    if path.exists():
        return json.loads(lzma.decompress(path.read_bytes()))
    return {"catalog_year": CATALOG_YEAR, "checked_on": checked_on,
            "index_pages": [], "page_specs": [], "course_pages": []}


def save_checkpoint(path: Path, checkpoint: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(checkpoint, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=3)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(compressed)
    temporary.replace(path)


def capture_snapshot(checkpoint_path: Path, checked_on: str,
                     delay_seconds: float = 0.5, timeout: int = 20) -> dict[str, Any]:
    index_specs = [
        {"url": CC_INDEX_URL, "department": "Columbia College departments/programs index",
         "source_key": "columbia-college-bulletin", "prefix": "/columbia-college/departments-instruction/",
         "exclude_search": True},
        {"url": GS_INDEX_URL, "department": "General Studies majors/programs index",
         "source_key": "general-studies-bulletin", "prefix": "/general-studies/majors-concentrations/",
         "exclude_search": False},
    ]
    checkpoint = load_checkpoint(checkpoint_path, checked_on)
    if checkpoint.get("catalog_year") != CATALOG_YEAR:
        raise ValueError(f"Capture checkpoint is for a different catalog year: {checkpoint_path}")
    index_pages = checkpoint.setdefault("index_pages", [])
    page_specs = checkpoint.setdefault("page_specs", [])
    course_pages = checkpoint.setdefault("course_pages", [])
    additional_sources = checkpoint.setdefault("additional_course_sources", [])
    blocked_hosts = {urlparse(row.get("url", "")).hostname
                     for row in index_pages + course_pages
                     if row.get("status") == "source-access-limited" or
                     (row.get("status") == "http-error" and row.get("http_status") in {401, 403, 429})}
    for index_number, spec in enumerate(index_specs):
        if any(row.get("url") == spec["url"] for row in index_pages):
            continue
        host = urlparse(spec["url"]).hostname or ""
        if host in blocked_hosts:
            index_pages.append({"url": spec["url"], "source_key": spec["source_key"],
                                "status": "not-researched-after-source-access-limit"})
            save_checkpoint(checkpoint_path, checkpoint)
            continue
        if index_number:
            time.sleep(delay_seconds)
        result = fetch_html(spec["url"], timeout)
        index_row = {key: value for key, value in result.items() if key != "html"}
        index_row.update({"source_key": spec["source_key"], "department": spec["department"],
                          "checked_on": checkpoint["checked_on"]})
        index_pages.append(index_row)
        if result["status"] == "fetched":
            page_specs.extend(discover_pages(result["html"], spec["url"], spec["prefix"],
                                             spec["source_key"], spec["exclude_search"]))
        elif (result["status"] == "source-access-limited" or
              result.get("http_status") in {401, 403, 429}):
            blocked_hosts.add(host)
        save_checkpoint(checkpoint_path, checkpoint)
    for department, url in GS_SPECIAL_PAGES:
        if not any(item.get("url") == url for item in page_specs):
            page_specs.append({"url": url, "department": department,
                               "source_key": "general-studies-bulletin", "source_indexes": []})
    # A path may be linked from both official indexes; retain one fetch request
    # and annotate all bulletin index provenance on the fetched page.
    unique: dict[str, dict[str, Any]] = {}
    for spec in page_specs:
        old = unique.get(spec["url"])
        if old is None:
            index_keys = spec.get("source_indexes", [spec["source_key"]])
            unique[spec["url"]] = {**spec, "source_indexes": index_keys}
        else:
            old["source_indexes"] = sorted(set(old["source_indexes"] +
                                                spec.get("source_indexes", [spec["source_key"]])))
            old["department"] = "; ".join(sorted(set(old["department"].split("; ") + [spec["department"]])))
    pages_by_url = {page["url"]: page for page in course_pages if page.get("url")}
    stopped = any(page.get("http_status") == 429 for page in index_pages + course_pages)
    for position, spec in enumerate(unique.values()):
        if spec["url"] in pages_by_url:
            continue
        host = urlparse(spec["url"]).hostname or ""
        if position:
            time.sleep(delay_seconds)
        if stopped or host in blocked_hosts:
            page = {**spec, "status": "not-researched-after-source-access-limit"}
            course_pages.append(page)
            pages_by_url[spec["url"]] = page
            save_checkpoint(checkpoint_path, checkpoint)
            continue
        result = fetch_html(spec["url"], timeout)
        if result["status"] != "fetched" and (
                result["status"] == "source-access-limited" or result.get("http_status") in {401, 403, 429}):
            blocked_hosts.add(host)
            if result.get("http_status") == 429:
                stopped = True
        page = {**spec, **{key: value for key, value in result.items() if key != "html"}}
        page["checked_on"] = checkpoint["checked_on"]
        if result["status"] == "fetched":
            parser = parse_page(result["html"])
            blocks, unparsed = parse_course_events(parser.events)
            page["course_blocks"] = blocks
            page["unparsed_headers"] = unparsed
            page["parsed_course_block_count"] = len(blocks)
        course_pages.append(page)
        pages_by_url[spec["url"]] = page
        save_checkpoint(checkpoint_path, checkpoint)
    if not any(item.get("source", {}).get("source_url") == GSAPP_COURSES_URL
               for item in additional_sources):
        time.sleep(delay_seconds)
        host = urlparse(GSAPP_COURSES_URL).hostname or ""
        if stopped or host in blocked_hosts:
            source = {"source_url": GSAPP_COURSES_URL,
                      "status": "not-researched-after-source-access-limit", "checked_on": checkpoint["checked_on"]}
            additional_sources.append({"source": source, "course_records": [], "term_offerings": []})
        else:
            result = fetch_html(GSAPP_COURSES_URL, timeout)
            if result["status"] == "fetched":
                gsapp_courses, gsapp_rows, source = parse_gsapp_offerings(result["html"], checkpoint["checked_on"])
                source.update({"final_url": result.get("final_url"),
                               "content_type": result.get("content_type", "")})
                additional_sources.append({"source": source, "course_records": gsapp_courses,
                                           "term_offerings": gsapp_rows})
            else:
                source = {key: value for key, value in result.items() if key != "html"}
                source.update({"source_url": GSAPP_COURSES_URL, "checked_on": checkpoint["checked_on"]})
                additional_sources.append({"source": source, "course_records": [], "term_offerings": []})
                if source.get("status") == "source-access-limited":
                    blocked_hosts.add(host)
                if source.get("http_status") == 429:
                    stopped = True
        save_checkpoint(checkpoint_path, checkpoint)
    return checkpoint


def validate(payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    rows = payload.get("courses")
    if not isinstance(rows, list):
        raise ValueError("courses must be a list")
    keys = [row.get("course_key") for row in rows]
    if not all(keys) or len(keys) != len(set(keys)):
        raise ValueError("course_key values must be unique and non-empty")
    for row in rows:
        if not row.get("course_code") or not row.get("course_title"):
            raise ValueError(f"course code/title missing for {row.get('course_key')}")
        if not row.get("source_urls") or not all(url.startswith("https://") for url in row["source_urls"]):
            raise ValueError(f"official source URL missing for {row['course_key']}")
        if row.get("catalog_year") != CATALOG_YEAR:
            raise ValueError(f"wrong catalog year for {row['course_key']}")
    if manifest.get("deduplicated_course_records") != len(rows):
        raise ValueError("manifest course count does not match")


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any],
                   checkpoint_path: Path) -> None:
    out_dir = out_dir.resolve()
    checkpoint_path = checkpoint_path.resolve()
    if out_dir.exists() and any(path for path in out_dir.iterdir() if path != checkpoint_path):
        raise ValueError(f"Choose a new or resumable output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    file_entry = {"file": "columbia-other-schools.json.xz", "records": len(payload["courses"]),
                  "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
                  "collection": "courses"}
    data_path = out_dir / file_entry["file"]
    data_path.write_bytes(compressed)
    files = [file_entry]
    if checkpoint_path.exists():
        capture_path = out_dir / "course-page-capture.json.xz"
        capture_bytes = checkpoint_path.read_bytes()
        capture_path.write_bytes(capture_bytes)
        capture_data = json.loads(lzma.decompress(capture_bytes))
        index_count = len(capture_data.get("index_pages", []))
        page_count = len(capture_data.get("course_pages", []))
        additional_count = len(capture_data.get("additional_course_sources", []))
        files.append({"file": capture_path.name,
                      "records": index_count + page_count + additional_count,
                      "index_records": index_count,
                      "course_pages": page_count,
                      "additional_source_records": additional_count,
                      "compressed_bytes": len(capture_bytes),
                      "compressed_sha256": hashlib.sha256(capture_bytes).hexdigest(),
                      "collection": "source-pages"})
        checkpoint_path.unlink()
    manifest["files"] = files
    manifest["source_page_capture_file"] = "course-page-capture.json.xz"
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    print(f"Saved {len(payload['courses'])} public Columbia FAS course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    parser.add_argument("--checkpoint", type=Path,
                        help="Checkpoint file; defaults to a hidden file inside --out and resumes saved per-URL results.")
    args = parser.parse_args()
    try:
        checkpoint_path = args.checkpoint or (args.out / ".capture-progress.json.xz")
        if args.out.exists() and any(path for path in args.out.iterdir()
                                     if path.name not in {checkpoint_path.name, checkpoint_path.name + ".tmp"}):
            parser.exit(1, f"ERROR: output already exists; use the saved capture checkpoint or choose a new directory: {args.out}\n")
        captured = capture_snapshot(checkpoint_path, args.checked_on, args.delay, args.timeout)
        payload, manifest = import_pages(captured["course_pages"], args.checked_on)
        integrate_additional_sources(payload, manifest, captured.get("additional_course_sources", []))
        manifest["index_pages"] = captured["index_pages"]
        manifest["course_page_specs_discovered"] = len(captured["page_specs"])
        manifest["per_page_outcome_checkpointing"] = True
        manifest["capture_checkpoint_resumable"] = False
        manifest["complete_for_public_index_scope"] = (
            manifest["complete_for_public_index_scope"] and
            all(row.get("status") == "fetched" for row in captured["index_pages"]))
        validate(payload, manifest)
        write_snapshot(args.out, payload, manifest, checkpoint_path)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as error:
        parser.exit(1, f"ERROR: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
