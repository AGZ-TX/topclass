#!/usr/bin/env python3
"""Import public Carnegie Mellon graduate course lists and Fall 2026 offerings."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOG_YEAR = "2026-27"
USER_AGENT = "Topclass public graduate course research/0.5"
MAX_PAGE_BYTES = 25_000_000
CMU_UNDERGRAD = ROOT / "data" / "expansion" / "cmu-catalog-2026-27" / "cmu.json.xz"
SOC_SEARCH = "https://enr-apps.andrew.cmu.edu/open/SOC/SOCServlet/search"

GRAD_SOURCES = [
    {"source_id": "cee-grad-2026-27", "url": "https://cee.engineering.cmu.edu/education/graduate/courses.html",
     "school": "College of Engineering", "department": "Civil and Environmental Engineering",
     "source_scope": "2026-27 graduate course list", "parser": "table",
     "academic_year": CATALOG_YEAR, "level_basis": "Official page title and 2026-2027 heading: Graduate courses.",
     "program_role": "graduate-course-listing"},
    {"source_id": "meche-grad-list", "url": "https://www.meche.engineering.cmu.edu/education/graduate-programs/graduate-courses.html",
     "school": "College of Engineering", "department": "Mechanical Engineering",
     "source_scope": "graduate course listing; year not stated", "parser": "table",
     "academic_year": "not-stated-by-source", "level_basis": "Official page says these are the department's graduate courses.",
     "program_role": "graduate-course-listing"},
    {"source_id": "math-grad-list", "url": "https://www.cmu.edu/math/grad/courses.html",
     "school": "Mellon College of Science", "department": "Mathematical Sciences",
     "source_scope": "graduate and selected program course lists; year not stated", "parser": "math-sequences",
     "academic_year": "not-stated-by-source", "level_basis": "Official Graduate Courses page; selected-course sections retain their listed program affiliation.",
     "program_role": "graduate-course-listing"},
    {"source_id": "chem-grad-list", "url": "https://www.cmu.edu/chemistry/grad/courses.html",
     "school": "Mellon College of Science", "department": "Chemistry",
     "source_scope": "graduate course descriptions; year not stated", "parser": "chem-headings",
     "academic_year": "not-stated-by-source", "level_basis": "Official Graduate Courses page defines the listed graduate-credit courses.",
     "program_role": "graduate-course-listing"},
    {"source_id": "cheme-grad-core", "url": "https://www.cheme.engineering.cmu.edu/education/graduate-programs/core-courses.html",
     "school": "College of Engineering", "department": "Chemical Engineering",
     "source_scope": "master's and Ph.D. core course lists; year not stated", "parser": "table-core",
     "academic_year": "not-stated-by-source", "level_basis": "Official page labels master's and Ph.D. core courses under Graduate courses.",
     "program_role": "graduate-core-course-listing"},
    {"source_id": "bme-grad-catalog", "url": "https://www.cmu.edu/bme/Academics/graduate-programs/Resources/catalog.html",
     "school": "College of Engineering", "department": "Biomedical Engineering",
     "source_scope": "graduate course catalog; year not stated", "parser": "bme-cards",
     "academic_year": "not-stated-by-source", "level_basis": "Official page heading: Graduate Course Catalog; subsection labels distinguish BME courses from preapproved courses in other departments.",
     "program_role": "graduate-course-listing"},
    {"source_id": "ece-grad-list", "url": "https://courses.apps.ece.cmu.edu/",
     "school": "College of Engineering", "department": "Electrical and Computer Engineering",
     "source_scope": "graduate course list; year not stated", "parser": "ece-table",
     "academic_year": "not-stated-by-source", "level_basis": "Official course page's Graduate Courses section.",
     "program_role": "graduate-course-listing"},
]

COURSE_CODE = re.compile(r"(?<!\d)(\d{2})\s*-?\s*(\d{3,4}[A-Za-z]?)(?!\d)")
TITLE_CANCELLED = re.compile(r"\s+This Section Cancelled\s*$", re.I)


class PageParser(HTMLParser):
    """Capture headings, table rows, paragraphs, list text, and bold entry labels."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.heading = ""
        self.heading_tag = ""
        self.heading_parts: list[str] = []
        self.headings: list[tuple[str, str]] = []
        self.tables: list[dict[str, Any]] = []
        self.row: dict[str, Any] | None = None
        self.cell_parts: list[str] | None = None
        self.cell_strong_parts: list[str] | None = None
        self.strong_depth = 0
        self.blocks: list[dict[str, str]] = []
        self.block: dict[str, Any] | None = None
        self.block_tag = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())
        if tag in {"h1", "h2", "h3", "h4"}:
            self.heading_tag, self.heading_parts = tag, []
        if tag == "tr":
            self.row = {"cells": [], "strongs": [], "heading": self.heading}
        elif self.row is not None and tag in {"td", "th"}:
            self.cell_parts, self.cell_strong_parts = [], []
        if tag in {"p", "li"}:
            self.block = {"tag": tag, "class": attr.get("class", ""), "parts": [], "heading": self.heading}
            self.block_tag = tag
        if tag == "br" and self.block is not None:
            self.block["parts"].append("\n")
        if self.cell_parts is not None and tag == "strong":
            self.strong_depth += 1
        if self.block is not None and tag == "strong":
            self.block.setdefault("strong_depth", 0)
            self.block["strong_depth"] += 1

    def handle_data(self, data: str) -> None:
        if self.heading_tag:
            self.heading_parts.append(data)
        if self.cell_parts is not None:
            self.cell_parts.append(data)
            if self.strong_depth:
                self.cell_strong_parts.append(data)
        if self.block is not None:
            self.block["parts"].append(data)
            if self.block.get("strong_depth"):
                self.block.setdefault("strong_parts", []).append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.cell_parts is not None and tag == "strong" and self.strong_depth:
            self.strong_depth -= 1
        if self.block is not None and tag == "strong" and self.block.get("strong_depth"):
            self.block["strong_depth"] -= 1
        if self.row is not None and tag in {"td", "th"} and self.cell_parts is not None:
            self.row["cells"].append(" ".join("".join(self.cell_parts).split()))
            strong_text = " ".join("".join(self.cell_strong_parts or []).split())
            self.row["strongs"].append(strong_text)
            self.cell_parts, self.cell_strong_parts = None, None
            self.strong_depth = 0
        if self.row is not None and tag == "tr":
            self.tables.append(self.row)
            self.row = None
        if self.block is not None and tag == self.block_tag:
            self.blocks.append({"tag": self.block["tag"], "class": self.block["class"],
                               "heading": self.block["heading"],
                               "text": "".join(self.block["parts"]).strip(),
                               "strong": " ".join("".join(self.block.get("strong_parts", [])).split())})
            self.block, self.block_tag = None, ""
        if self.heading_tag == tag:
            value = " ".join("".join(self.heading_parts).split())
            self.headings.append((tag, value))
            self.heading = value
            self.heading_tag, self.heading_parts = "", []


class ChemCourseParser(HTMLParser):
    """Capture Chemistry course headings and text through the next h3."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, str]] = []
        self.heading_parts: list[str] | None = None
        self.current: dict[str, Any] | None = None
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "h3":
            self._finish()
            self.heading_parts = []
        elif tag == "br" and self.current is not None:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self.heading_parts is not None:
            self.heading_parts.append(data)
        elif self.current is not None:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h3" and self.heading_parts is not None:
            heading = " ".join("".join(self.heading_parts).split())
            match = re.match(r"^(\d{2}-\d{3,4}[A-Za-z]?)\s+(.+)$", heading)
            if match:
                self.current = {"code": match.group(1), "title": match.group(2)}
                self.parts = []
            self.heading_parts = None

    def close(self) -> None:
        super().close()
        self._finish()

    def _finish(self) -> None:
        if self.current is not None:
            self.rows.append({**self.current, "description": " ".join("".join(self.parts).split())})
        self.current = None
        self.parts = []


class ScheduleFormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_semester = False
        self.term_options: dict[str, str] = {}
        self.option_value = ""
        self.option_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "select" and attr.get("name") == "SEMESTER":
            self.in_semester = True
        elif self.in_semester and tag == "option":
            self.option_value = attr.get("value") or ""
            self.option_parts = []

    def handle_data(self, data: str) -> None:
        if self.in_semester and self.option_value:
            self.option_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self.option_value:
            self.term_options[self.option_value] = " ".join("".join(self.option_parts).split())
            self.option_value, self.option_parts = "", []
        elif tag == "select" and self.in_semester:
            self.in_semester = False


class ScheduleRowsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, str]] = []
        self.department = ""
        self.in_department = False
        self.department_parts: list[str] = []
        self.in_schedule_table = False
        self.in_row = False
        self.in_cell = False
        self.cells: list[str] = []
        self.cell_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())
        if tag == "h4" and "department-title" in classes:
            self.in_department = True
            self.department_parts = []
        elif tag == "table" and attr.get("id") == "search-results-table":
            self.in_schedule_table = True
        if self.in_schedule_table and tag == "tr":
            self.in_row = True
            self.cells = []
        elif self.in_row and tag == "td":
            self.in_cell = True
            self.cell_parts = []

    def handle_data(self, data: str) -> None:
        if self.in_department:
            self.department_parts.append(data)
        if self.in_cell:
            self.cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h4" and self.in_department:
            self.department = " ".join("".join(self.department_parts).split())
            self.in_department = False
        elif tag == "td" and self.in_cell:
            self.cells.append(" ".join("".join(self.cell_parts).split()))
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            if len(self.cells) == 10 and self.cells[0].isdigit():
                self.rows.append({"department": self.department, "class_id": self.cells[0],
                                  "title": self.cells[1], "units": self.cells[2],
                                  "section": self.cells[3], "mini": self.cells[4],
                                  "days": self.cells[5], "begin": self.cells[6],
                                  "end": self.cells[7], "location": self.cells[8],
                                  "delivery_mode": self.cells[9]})
            self.in_row = False
        elif tag == "table" and self.in_schedule_table:
            self.in_schedule_table = False


class CourseDetailParser(HTMLParser):
    """Capture public schedule course descriptions and labeled metadata."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_desc = False
        self.desc_depth = 0
        self.description_parts: list[str] = []
        self.in_dt = False
        self.in_dd = False
        self.dt_parts: list[str] = []
        self.dd_parts: list[str] = []
        self.fields: dict[str, str] = {}
        self.in_related = False
        self.related_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "div" and attr.get("id") == "course-detail-description":
            self.in_desc = True
            self.desc_depth = 1
        elif self.in_desc and tag == "div":
            self.desc_depth += 1
        elif tag == "dt":
            self.in_dt = True
            self.dt_parts = []
        elif tag == "dd":
            self.in_dd = True
            self.dd_parts = []
        elif self.in_related and tag == "a":
            pass

    def handle_data(self, data: str) -> None:
        if self.in_desc:
            self.description_parts.append(data)
        if self.in_dt:
            self.dt_parts.append(data)
        if self.in_dd:
            self.dd_parts.append(data)
        if self.in_related:
            self.related_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "div" and self.in_desc:
            self.desc_depth -= 1
            if self.desc_depth <= 0:
                self.in_desc = False
        elif tag == "dt" and self.in_dt:
            self.in_dt = False
        elif tag == "dd" and self.in_dd:
            label = " ".join("".join(self.dt_parts).split()).rstrip(":")
            value = " ".join("".join(self.dd_parts).split())
            if label and value:
                self.fields[label] = value
            if label.casefold() == "related urls":
                self.in_related = True
            elif self.in_related:
                self.in_related = False
            self.in_dd = False

    @property
    def description(self) -> str:
        return " ".join("".join(self.description_parts).split())


def fetch_html(url: str, *, delay: float = 0, cache_dir: Path | None = None,
               max_bytes: int = MAX_PAGE_BYTES) -> str:
    host = urlsplit(url).hostname or ""
    if urlsplit(url).scheme != "https" or not (host == "cmu.edu" or host.endswith(".cmu.edu")):
        raise ValueError(f"Refusing non-CMU or non-HTTPS source: {url}")
    cache_path = cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".html") if cache_dir else None
    if cache_path and cache_path.exists():
        return cache_path.read_text(encoding="utf-8", errors="replace")
    if delay:
        time.sleep(delay)
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urlopen(req, timeout=45) as response:
            raw = response.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise RuntimeError(f"CMU page exceeded {max_bytes} bytes: {url}")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"CMU public source request failed for {url}: {exc}") from exc
    text = raw.decode("utf-8", "replace")
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return text


def fetch_schedule_html(semester: str, *, cache_dir: Path | None = None) -> str:
    params = {"SEMESTER": semester, "MINI": "NO", "GRAD_UNDER": "G",
              "PRG_LOCATION": "All", "DEPT": "All", "BEG_TIME": "All",
              "KEYWORD": "", "TITLE_ONLY": "NO", "SUBMIT": "Retrieve Schedule"}
    body = urlencode(params).encode()
    cache_url = SOC_SEARCH + "?" + urlencode(params)
    cache_path = cache_dir / (hashlib.sha256(cache_url.encode()).hexdigest() + ".html") if cache_dir else None
    if cache_path and cache_path.exists():
        return cache_path.read_text(encoding="utf-8", errors="replace")
    request = Request(SOC_SEARCH, data=body, headers={
        "User-Agent": USER_AGENT, "Accept": "text/html",
        "Content-Type": "application/x-www-form-urlencoded", "Referer": SOC_SEARCH,
    })
    try:
        with urlopen(request, timeout=90) as response:
            raw = response.read(50_000_001)
            if len(raw) > 50_000_000:
                raise RuntimeError("CMU Schedule of Classes result exceeded 50 MB")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"CMU public Schedule of Classes request failed for {semester}: {exc}") from exc
    text = raw.decode("ISO-8859-1", "replace")
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return text


def normalize_code(raw: str) -> str:
    match = COURSE_CODE.search(str(raw or "").strip())
    if match:
        return f"{match.group(1)}-{match.group(2)}"
    digits = re.fullmatch(r"\s*(\d{2})(\d{3,4}[A-Za-z]?)\s*", str(raw or ""))
    return f"{digits.group(1)}-{digits.group(2)}" if digits else str(raw or "").strip()


def normalize_text(value: str) -> str:
    return " ".join(re.sub(r"\s+", " ", str(value or "").replace("\u200b", "")).casefold().split())


def code_title_from_sequence(text: str) -> list[dict[str, str]]:
    matches = list(COURSE_CODE.finditer(text))
    result = []
    for index, match in enumerate(matches):
        stop = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        tail = " ".join(text[match.end():stop].split()).strip(" ,;\n")
        title = tail
        term = ""
        term_match = re.search(r"\((Fall|Spring|Intermittent|Every Other Spring)(?:\s+[^)]*)?\)\s*$", tail, re.I)
        if term_match:
            term = term_match.group(1)
            title = tail[:term_match.start()].strip()
        if title:
            result.append({"code_raw": match.group(0), "code": normalize_code(match.group(0)),
                           "title": title, "term_pattern": term})
    return result


def _course_identity(code: str, title: str,
                     base_index: dict[tuple[str, str], list[dict[str, Any]]],
                     base_code_index: dict[str, list[dict[str, Any]]]) -> tuple[str, str, list[str], str]:
    key = (normalize_code(code).casefold(), normalize_text(title))
    existing = base_index.get(key, [])
    if existing:
        base_keys = sorted({item["course_key"] for item in existing})
        if len(base_keys) == 1:
            return (base_keys[0], "unique exact course code and normalized title match in the 4,051-row CMU undergraduate-catalog snapshot",
                    base_keys, "exact-match-unique")
        return (f"cmu-graduate:{normalize_code(code)}:{hashlib.sha256((normalize_code(code) + chr(0) + normalize_text(title)).encode()).hexdigest()[:16]}",
                "multiple undergraduate course keys share the exact code and normalized title; kept separate for review",
                base_keys, "ambiguous-exact-match")
    same_code = base_code_index.get(normalize_code(code).casefold(), [])
    if same_code:
        base_keys = sorted({item["course_key"] for item in same_code})
        fingerprint = hashlib.sha256((normalize_code(code) + "\0" + normalize_text(title)).encode()).hexdigest()[:16]
        return (f"cmu-graduate:{normalize_code(code)}:{fingerprint}",
                "course code exists in undergraduate snapshot but titles conflict; kept separate for review",
                base_keys, "code-title-conflict")
    fingerprint = hashlib.sha256((normalize_code(code) + "\0" + normalize_text(title)).encode()).hexdigest()[:16]
    return (f"cmu-graduate:{normalize_code(code) or 'unparsed'}:{fingerprint}",
            "new graduate-level source identity not matched by undergraduate course code and title", [], "no-baseline-match")


def parse_table_source(page: dict[str, Any], html: str) -> tuple[list[dict[str, Any]], int]:
    parser = PageParser()
    parser.feed(html)
    out = []
    seen = set()
    for index, row in enumerate(parser.tables, 1):
        cells = row["cells"]
        if page["parser"] == "bme-cards":
            if not cells:
                continue
            label = row["strongs"][0] if row["strongs"] else cells[0]
            header = re.match(
                r"^\s*(\d{5})\s*\|\s*(.*?)\s*\|\s*(Fall and Spring|Fall|Spring|Summer|Intermittent|All Semesters|Not currently offered)\s*\.?\s*$",
                label, re.I,
            )
            if not header:
                continue
            raw_code, title, term = header.groups()
            whole = " ".join(cells)
            prefix = re.match(
                r"^\s*\d{5}\s*\|\s*.*?\s*\|\s*(?:Fall and Spring|Fall|Spring|Summer|Intermittent|All Semesters|Not currently offered)\s*\.?\s*",
                whole, re.I,
            )
            description = whole[prefix.end():].strip() if prefix else ""
            section = row.get("heading", "")
            if section not in {"Graduate courses offered by CMU Biomedical Engineering",
                               "Graduate courses offered by other CMU departments"}:
                continue
            out.append({"code_raw": raw_code, "code": normalize_code(raw_code), "title": title,
                        "description": description, "term_pattern": term,
                        "source_status": "not-currently-offered" if normalize_text(term) == "not currently offered" else "listed",
                        "units": "", "location": "", "source_section": section,
                        "department": page["department"],
                        "source_record_id": f"{raw_code}:{index}"})
            continue
        if len(cells) < 2:
            continue
        first = cells[0].strip()
        code_match = COURSE_CODE.match(first) or re.match(r"(\d{2})-?(\d{3,4}[A-Za-z]?)$", first)
        if not code_match:
            continue
        code_raw = first
        code = normalize_code(code_raw)
        if page["parser"] == "ece-table" and normalize_text(row.get("heading", "")) != "graduate courses":
            continue
        if page["parser"] == "table-core" and not ("core courses for master's students" in normalize_text(row.get("heading", "")) or
                                                      "core courses for ph.d. students" in normalize_text(row.get("heading", ""))):
            continue
        title = cells[1].strip()
        units = cells[3].strip() if len(cells) > 3 else ""
        location = cells[2].strip() if len(cells) > 2 else ""
        term = cells[4].strip() if len(cells) > 4 else ""
        if page["parser"] == "table-core":
            term = cells[4].strip() if len(cells) > 4 else ""
        dedupe_key = (code, normalize_text(title), normalize_text(row.get("heading", "")))
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        source_section = page["department"] if page["parser"] == "table" else row.get("heading", "")
        out.append({"code_raw": code_raw, "code": code, "title": title,
                    "description": "", "term_pattern": term, "units": units,
                    "source_status": "past-designated-in-source" if normalize_text(term) == "past" else "listed",
                    "location": location, "source_section": source_section,
                    "department": page["department"],
                    "source_record_id": f"{code}:{index}"})
    if page["parser"] == "bme-cards":
        section = "Graduate courses offered by CMU Biomedical Engineering"
        paragraph_index = 0
        for block in parser.blocks:
            text = block["text"].strip()
            if text.casefold().startswith("graduate courses offered by other cmu departments"):
                section = "Graduate courses offered by other CMU departments"
                continue
            if section != "Graduate courses offered by other CMU departments":
                continue
            label = block.get("strong", "") or text.splitlines()[0]
            match = re.match(r"^\s*(\d{2}\s*-?\s*\d{3,4}[A-Za-z]?)\s*\|\s*(.+?)\s*$", label)
            if not match:
                continue
            raw_code, title = match.groups()
            description = text.replace(label, "", 1).strip()
            paragraph_index += 1
            out.append({"code_raw": raw_code, "code": normalize_code(raw_code), "title": title,
                        "description": description, "term_pattern": "", "units": "", "location": "",
                        "source_section": section, "department": page["department"],
                        "source_record_id": f"other:{normalize_code(raw_code)}:{paragraph_index}"})
    return out, len(out)


def parse_math_source(page: dict[str, Any], html: str) -> tuple[list[dict[str, Any]], int]:
    parser = PageParser()
    parser.feed(html)
    out = []
    seen = set()
    for block_index, block in enumerate(parser.blocks, 1):
        subsection = block.get("heading") or "Mathematical Sciences"
        for item in code_title_from_sequence(block.get("text", "")):
            key = (item["code"], normalize_text(item["title"]))
            if key in seen:
                continue
            seen.add(key)
            school = ("Tepper School of Business" if subsection == "Tepper School of Business" else
                      "School of Computer Science" if subsection == "School of Computer Science" else
                      "Dietrich College of Humanities and Social Sciences" if subsection == "Department of Statistics" else
                      page["school"])
            out.append({**item, "description": "", "units": "", "location": "",
                        "source_section": subsection, "department": subsection, "school": school,
                        "source_record_id": f"{item['code']}:{block_index}"})
    return out, len(out)


def parse_chem_source(page: dict[str, Any], html: str) -> tuple[list[dict[str, Any]], int]:
    parser = ChemCourseParser()
    parser.feed(html)
    out = []
    for index, block in enumerate(parser.rows, 1):
        body = block.get("description", "")
        term = ""
        units = ""
        marker = re.match(r"(Fall|Spring|Intermittent|Mini\s+\d+|Alternate Spring[^\n]*):?\s*(\d+(?:-\d+)? units?)?", body, re.I)
        if marker:
            term = marker.group(1)
            units = marker.group(2) or ""
            body = body[marker.end():].strip()
        out.append({"code_raw": block["code"], "code": normalize_code(block["code"]),
                    "title": block["title"], "description": body, "term_pattern": term,
                    "units": units, "location": "", "source_section": page["department"],
                    "source_record_id": f"{block['code']}:{index}"})
    return out, len(out)


def discover_soc_terms(html: str) -> dict[str, str]:
    parser = ScheduleFormParser()
    parser.feed(html)
    return parser.term_options


def schedule_rows(html: str, term: str) -> list[dict[str, Any]]:
    parser = ScheduleRowsParser()
    parser.feed(html)
    term_label = "Fall 2026" if term == "F26" else "Spring 2027" if term == "S27" else term
    for row in parser.rows:
        row["semester"] = term_label
        row["source_course_code"] = schedule_course_code(row["class_id"])
        canceled_title = TITLE_CANCELLED.search(row["title"])
        row["canceled"] = bool(canceled_title)
        row["clean_title"] = TITLE_CANCELLED.sub("", row["title"]).strip()
        row["detail_url"] = SOC_SEARCH.replace("/search", "") + f"/courseDetails?COURSE={row['class_id']}&SEMESTER={term}"
    return parser.rows


def schedule_course_code(class_id: str) -> str:
    """CMU's public schedule uses the five-digit course number without its display hyphen."""
    if not re.fullmatch(r"\d{5}", str(class_id)):
        return ""
    return str(class_id)[:2] + "-" + str(class_id)[2:]


def parse_course_detail(html: str) -> dict[str, Any]:
    parser = CourseDetailParser()
    parser.feed(html)
    related = parser.fields.get("Related URLs", "")
    codes = re.findall(r"course_detail/(\d{2}-\d{3,4}[A-Za-z]?)", related, re.I)
    cross_listed = parser.fields.get("Cross-Listed Courses", "")
    aliases = [normalize_code(item) for item in re.findall(r"\d{2}-\d{3,4}[A-Za-z]?", cross_listed)]
    return {"description": parser.description, "details": parser.fields,
            "source_code_from_related_url": codes[0] if codes else "",
            "code_aliases_from_detail": sorted(set(aliases))}


def load_undergraduate_catalog(path: Path = CMU_UNDERGRAD) -> tuple[
        list[dict[str, Any]], dict[tuple[str, str], list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    payload = json.loads(lzma.decompress(path.read_bytes()))
    courses = payload.get("courses", [])
    index: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    code_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in courses:
        code = normalize_code(row.get("code", ""))
        title = normalize_text(row.get("title", ""))
        if code and title:
            index[(code.casefold(), title)].append(row)
            code_index[code.casefold()].append(row)
        for alias in row.get("code_aliases", []):
            normalized_alias = normalize_code(alias)
            if normalized_alias and title:
                index[(normalized_alias.casefold(), title)].append(row)
                code_index[normalized_alias.casefold()].append(row)
    return courses, index, code_index


def _merge_course_identity(courses: dict[tuple[str, str], dict[str, Any]], record: dict[str, Any],
                           page: dict[str, Any], base_index: dict[tuple[str, str], list[dict[str, Any]]],
                           base_code_index: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    code = normalize_code(record.get("code", ""))
    title = " ".join(str(record.get("title", "")).split())
    if not code or not title:
        return None
    identity = (code.casefold(), normalize_text(title))
    course = courses.get(identity)
    if course is None:
        key, match_basis, overlap_keys, match_status = _course_identity(code, title, base_index, base_code_index)
        matched_source = (base_index.get(identity, [{}])[0]
                          if match_status == "exact-match-unique" else {})
        course = {
            "course_key": key,
            "course_record_id": f"CMU-GRAD:{code}:{hashlib.sha256((code + title).encode()).hexdigest()[:12]}",
            "course_identity_key": f"cmu-course:{code.casefold()}:{hashlib.sha256(normalize_text(title).encode()).hexdigest()[:12]}",
            "institution": "Carnegie Mellon University",
            "school": (record.get("school") or page.get("school", "Carnegie Mellon University")),
            "school_id": page.get("school_id", ""),
            "catalog_department": (matched_source.get("catalog_department") or record.get("department") or
                                   page.get("department", "")),
            "departments": [], "career": "Graduate", "college": "Carnegie Mellon University",
            "code": code, "code_aliases": sorted(set(record.get("code_aliases", []))),
            "source_course_code_as_listed": record.get("code_raw", code),
            "title": title, "description": record.get("description", ""),
            "description_status": "captured-from-graduate-source" if record.get("description") else "not-in-source-row",
            "subject_code": code.split("-", 1)[0], "course_group_id": code,
            "catalog_year": ("not-stated-by-source" if page.get("record_scope") == "term-offering-listing"
                             else page.get("academic_year", "not-stated-by-source")),
            "catalog_years": [],
            "source_academic_years": [],
            "catalog_term_labels": [], "term_pattern_as_stated": [],
            "term_offerings": [], "record_scope": "graduate-course-identity",
            "offering_status": "not-stated-in-catalog",
            "source_url": page["url"], "source_urls": [], "source_records": [],
            "graduate_level": "Graduate", "graduate_level_evidence": [],
            "program_affiliations": [],
            "undergraduate_catalog_overlap": match_status == "exact-match-unique",
            "undergraduate_catalog_match_basis": match_basis,
            "undergraduate_catalog_match_status": match_status,
            "undergraduate_catalog_review_needed": match_status in {"ambiguous-exact-match", "code-title-conflict"},
            "undergraduate_catalog_course_keys": overlap_keys,
            "graduate_course_identity_not_in_undergraduate_snapshot": match_status == "no-baseline-match",
            "materials_research_status": "Not researched in this graduate course import",
            "knowledge_processed": False,
        }
        courses[identity] = course
    if record.get("description") and not course.get("description"):
        course["description"] = record["description"]
        course["description_status"] = "captured-from-graduate-source"
    elif record.get("description") and normalize_text(record["description"]) != normalize_text(course.get("description", "")):
        variant = {"source_url": page["url"], "description": record["description"],
                   "source_id": page["source_id"], "record_scope": page["record_scope"]}
        course.setdefault("description_variants", []).append(variant)
    if record.get("term_pattern") and record["term_pattern"] not in course["term_pattern_as_stated"]:
        course["term_pattern_as_stated"].append(record["term_pattern"])
    department_name = record.get("department") or page.get("department", "")
    department_entry = {"name": department_name, "source_url": page["url"]}
    if department_entry not in course["departments"]:
        course["departments"].append(department_entry)
    program_affiliation = {"school": record.get("school") or page.get("school", ""), "department": department_name,
                           "program_or_section": record.get("source_section") or page.get("source_section", ""),
                           "program_role": page.get("program_role", "graduate-course-listing"),
                           "source_url": page["url"]}
    if program_affiliation not in course["program_affiliations"]:
        course["program_affiliations"].append(program_affiliation)
    source_record = {
        "source_record_id": record.get("source_record_id", ""),
        "source_id": page["source_id"], "source_name": page["source_scope"],
        "source_url": page["url"], "school": record.get("school") or page.get("school", ""),
        "department": department_name,
        "program_or_section": record.get("source_section") or page.get("source_section", ""),
        "record_scope": page["record_scope"],
        "catalog_year": ("not-stated-by-source" if page.get("record_scope") == "term-offering-listing"
                         else page.get("academic_year", "not-stated-by-source")),
        "term_academic_year": page.get("academic_year", "") if page.get("record_scope") == "term-offering-listing" else "",
        "level": "Graduate", "level_basis": page["level_basis"],
        "program_role": page.get("program_role", "graduate-course-listing"),
        "term_pattern_as_stated": record.get("term_pattern", ""),
        "units": record.get("units", ""), "location": record.get("location", ""),
        "source_status": record.get("source_status", ""),
    }
    if source_record not in course["source_records"]:
        course["source_records"].append(source_record)
    source_year = page.get("academic_year", "not-stated-by-source")
    if page.get("record_scope") == "term-offering-listing":
        if source_year != "not-stated-by-source" and source_year not in course["source_academic_years"]:
            course["source_academic_years"].append(source_year)
    elif source_year != "not-stated-by-source":
        if source_year not in course["catalog_years"]:
            course["catalog_years"].append(source_year)
        if course.get("catalog_year") == "not-stated-by-source":
            course["catalog_year"] = source_year
    term_pattern = record.get("term_pattern", "")
    if source_year == CATALOG_YEAR and term_pattern:
        for label in re.split(r"\s*(?:,|and)\s*", term_pattern, flags=re.I):
            exact_term = {"fall": "Fall 2026", "spring": "Spring 2027"}.get(label.strip().casefold())
            if exact_term and exact_term not in course["catalog_term_labels"]:
                course["catalog_term_labels"].append(exact_term)
        if course["catalog_term_labels"]:
            course["offering_status"] = "annual-graduate-list-term-pattern"
    if page["url"] not in course["source_urls"]:
        course["source_urls"].append(page["url"])
    if page["level_basis"] not in course["graduate_level_evidence"]:
        course["graduate_level_evidence"].append(page["level_basis"])
    return course


def import_catalog(*, delay: float = 0.05, checked_on: str | None = None,
                   cache_dir: Path | None = None, fetch_details: bool = True,
                   detail_workers: int = 4) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    base_courses, base_index, base_code_index = load_undergraduate_catalog()
    courses: dict[tuple[str, str], dict[str, Any]] = {}
    source_pages: list[dict[str, Any]] = []

    for template in GRAD_SOURCES:
        page = dict(template)
        page.setdefault("record_scope", "graduate-course-listing")
        if page["parser"] == "table-core":
            page["record_scope"] = "graduate-program-core-course-listing"
        page.setdefault("school_id", "cmu-graduate")
        html = fetch_html(page["url"], delay=delay, cache_dir=cache_dir)
        parser = PageParser()
        parser.feed(html)
        if page["parser"] in {"table", "table-core", "ece-table", "bme-cards"}:
            records, candidates = parse_table_source(page, html)
        elif page["parser"] == "chem-headings":
            records, candidates = parse_chem_source(page, html)
        elif page["parser"] == "math-sequences":
            records, candidates = parse_math_source(page, html)
        else:
            records, candidates = [], 0
        for record in records:
            record.setdefault("department", page["department"])
            record.setdefault("school", page["school"])
            record_page = dict(page)
            if page["parser"] == "bme-cards" and record.get("source_section") == "Graduate courses offered by other CMU departments":
                record_page["program_role"] = "BME-preapproved-graduate-course-list"
            _merge_course_identity(courses, record, record_page, base_index, base_code_index)
        source_pages.append({"source_id": page["source_id"], "url": page["url"], "school": page["school"],
                             "department": page["department"], "source_scope": page["source_scope"],
                             "record_scope": page["record_scope"], "parser": page["parser"],
                             "catalog_year": page["academic_year"], "candidate_source_rows": candidates,
                             "imported_source_records": len(records)})

    # A public, course-level Registrar search is term-specific, not a graduate catalog.
    soc_index_html = fetch_html(SOC_SEARCH, delay=delay, cache_dir=cache_dir)
    terms = discover_soc_terms(soc_index_html)
    academic_term_codes = [code for code in terms if code in {"F26", "S27"}]
    term_rows: list[dict[str, Any]] = []
    for term in academic_term_codes:
        result_html = fetch_schedule_html(term, cache_dir=cache_dir)
        term_rows.extend(schedule_rows(result_html, term))
    schedule_source = {"source_id": "soc-graduate-term-search", "url": SOC_SEARCH, "parser": "schedule",
                       "school": "Carnegie Mellon University", "department": "All departments",
                       "source_scope": "Public graduate-only Schedule of Classes search", "parser": "schedule",
                       "academic_year": CATALOG_YEAR, "catalog_year": "not-stated-by-source",
                       "level_basis": "Registrar public search form submitted GRAD_UNDER=G.",
                       "program_role": "term-offering-listing", "record_scope": "term-offering-listing"}
    source_pages.append({"source_id": schedule_source["source_id"], "url": SOC_SEARCH,
                         "school": schedule_source["school"], "department": schedule_source["department"],
                         "source_scope": schedule_source["source_scope"], "record_scope": schedule_source["record_scope"],
                         "parser": "schedule", "catalog_year": "not-stated-by-source",
                         "term_academic_year": CATALOG_YEAR,
                         "available_terms": terms, "included_terms": academic_term_codes,
                         "term_offering_rows": len(term_rows),
                         "distinct_schedule_class_ids": len({row["class_id"] for row in term_rows})})

    schedule_details: dict[str, dict[str, Any]] = {}
    detail_failures: list[dict[str, str]] = []
    need_details = []
    for row in term_rows:
        code, title = row["source_course_code"], row["clean_title"]
        if not code or (code.casefold(), normalize_text(title)) in base_index:
            continue
        if row["canceled"]:
            continue
        identity = (code.casefold(), normalize_text(title))
        existing = courses.get(identity)
        if existing and existing.get("description"):
            continue
        need_details.append(row)

    def get_detail(row: dict[str, Any]) -> tuple[str, dict[str, Any] | None, str]:
        try:
            text = fetch_html(row["detail_url"], delay=0.05, cache_dir=cache_dir)
            return row["class_id"], parse_course_detail(text), ""
        except (OSError, ValueError, RuntimeError) as exc:
            return row["class_id"], None, str(exc)

    if fetch_details and need_details:
        with ThreadPoolExecutor(max_workers=max(1, detail_workers)) as pool:
            futures = [pool.submit(get_detail, row) for row in need_details]
            for index, future in enumerate(as_completed(futures), 1):
                class_id, detail, error = future.result()
                if detail:
                    schedule_details[class_id] = detail
                else:
                    detail_failures.append({"class_id": class_id, "error": error})

    for row in term_rows:
        code = row["source_course_code"]
        title = row["clean_title"]
        detail = schedule_details.get(row["class_id"], {})
        aliases = detail.get("code_aliases_from_detail", [])
        record = {"code_raw": row["class_id"], "code": code, "title": title,
                  "description": detail.get("description", ""), "code_aliases": aliases,
                  "source_code_detail": detail.get("source_code_from_related_url", ""),
                  "source_status": "cancelled" if row["canceled"] else "listed-in-public-search",
                  "term_pattern": "Fall 2026" if row["semester"] == "Fall 2026" else row["semester"],
                  "units": row["units"], "location": row["location"], "section": row["section"],
                  "semester": row["semester"], "source_section": row["department"],
                  "source_record_id": row["class_id"]}
        course = _merge_course_identity(courses, record, schedule_source, base_index, base_code_index)
        if course is None:
            continue
        source_record = next((item for item in reversed(course["source_records"])
                              if item.get("source_id") == schedule_source["source_id"] and
                              item.get("source_record_id") == row["class_id"]), None)
        if source_record is not None:
            source_record["schedule_class_id"] = row["class_id"]
            source_record["course_code_identity_basis"] = (
                "Official public schedule class ID formatted with the CMU two-digit subject prefix and three-digit course number."
            )
            source_record["course_code_from_related_url"] = detail.get("source_code_from_related_url", "")
            source_record["source_code_aliases_from_detail"] = aliases
            source_record["course_detail_capture_status"] = "captured" if detail.get("description") else "not-captured"
            source_record["course_detail_url"] = row["detail_url"]
        course["term_offerings"] = [offer for offer in course["term_offerings"]
                                     if offer.get("class_id") != row["class_id"]]
        course["term_offerings"].append({
            "class_id": row["class_id"], "semester": row["semester"], "section": row["section"],
            "mini": row["mini"], "days": row["days"], "begin": row["begin"], "end": row["end"],
            "units": row["units"], "location": row["location"], "delivery_mode": row["delivery_mode"],
            "status": "cancelled" if row["canceled"] else "listed",
            "source_url": SOC_SEARCH, "detail_url": row["detail_url"],
            "detail_capture_status": "captured" if detail.get("description") else
                                     "request-failed" if any(item["class_id"] == row["class_id"] for item in detail_failures) else
                                     "not-fetched",
        })
        course["catalog_term_labels"] = sorted(set(course["catalog_term_labels"] + [row["semester"]]))
        if detail.get("description"):
            course["description"] = course.get("description") or detail["description"]
            course["description_status"] = "captured-from-public-term-detail"
        if schedule_source["level_basis"] not in course["graduate_level_evidence"]:
            course["graduate_level_evidence"].append(schedule_source["level_basis"])
        if SOC_SEARCH not in course["source_urls"]:
            course["source_urls"].append(SOC_SEARCH)
        if detail.get("description"):
            detail_url = row["detail_url"]
            if detail_url not in course["source_urls"]:
                course["source_urls"].append(detail_url)
        course["term_offerings"].sort(key=lambda item: (item["semester"], item["class_id"], item["section"]))

    rows = sorted(courses.values(), key=lambda item: (item["code"], item["title"]))
    for row in rows:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["source_url"] = row["source_urls"][0] if row["source_urls"] else ""
        row["source_records"].sort(key=lambda item: (item["source_id"], item.get("source_record_id", "")))
        row["program_affiliations"].sort(key=lambda item: (item["department"], item["program_or_section"], item["source_url"]))
        row["graduate_level_evidence"].sort()
        row["term_pattern_as_stated"] = sorted(set(row["term_pattern_as_stated"]))
        row["record_scopes_present"] = sorted({item["record_scope"] for item in row["source_records"]})
        if any(item["record_scope"] == "term-offering-listing" for item in row["source_records"]):
            row["record_scopes_present"] = sorted(set(row["record_scopes_present"] + ["term-offering-listing"]))
        if row["term_offerings"]:
            row["offering_status"] = ("term-offering-listed" if any(item["status"] == "listed"
                                                                       for item in row["term_offerings"])
                                       else "all-listed-sections-cancelled")

    overlapping = [row for row in rows if row["undergraduate_catalog_match_status"] == "exact-match-unique"]
    ambiguous = [row for row in rows if row["undergraduate_catalog_match_status"] == "ambiguous-exact-match"]
    conflicts = [row for row in rows if row["undergraduate_catalog_match_status"] == "code-title-conflict"]
    new_identity = [row for row in rows if row["undergraduate_catalog_match_status"] == "no-baseline-match"]
    term_course_identities = [row for row in rows if row["term_offerings"]]
    sources_by_id: dict[str, dict[str, int]] = defaultdict(lambda: {
        "source_records": 0, "exact_unique_undergraduate_match": 0,
        "ambiguous_baseline_identity": 0, "undergraduate_code_title_conflict": 0,
        "new_identity": 0,
    })
    for row in rows:
        for source in row["source_records"]:
            c = sources_by_id[source["source_id"]]
            c["source_records"] += 1
            match_status = row["undergraduate_catalog_match_status"]
            c["exact_unique_undergraduate_match"] += match_status == "exact-match-unique"
            c["ambiguous_baseline_identity"] += match_status == "ambiguous-exact-match"
            c["undergraduate_code_title_conflict"] += match_status == "code-title-conflict"
            c["new_identity"] += match_status == "no-baseline-match"

    payload = {"institution": "Carnegie Mellon University", "catalog_year": CATALOG_YEAR,
               "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Carnegie Mellon University",
        "catalog_name": "Carnegie Mellon graduate course lists and Fall 2026 public graduate schedule",
        "checked_on": checked_on,
        "undergraduate_baseline": {"inventory": "cmu-catalog-2026-27", "records": len(base_courses),
                                   "source_url": "https://coursecatalog.web.cmu.edu/",
                                   "exact_match_rule": "Reused a baseline course_key only for one unique exact normalized course-code/title identity. Code-only conflicts and multi-key exact matches keep an independent graduate key and are flagged for review."},
        "catalog_scope": "Graduate-only course lists and course-level offerings from public CMU school/department pages; this is not a single centralized graduate catalog.",
        "source_page_count": len(source_pages),
        "source_course_identity_count": len(rows),
        "source_record_count": sum(len(row["source_records"]) for row in rows),
        "graduate_identities_overlapping_undergraduate_snapshot": len(overlapping),
        "graduate_identities_with_ambiguous_undergraduate_baseline_matches": len(ambiguous),
        "graduate_identities_with_undergraduate_code_title_conflicts": len(conflicts),
        "new_graduate_identities_not_in_undergraduate_snapshot": len(new_identity),
        "course_identities_with_Fall_2026_offerings": len(term_course_identities),
        "Fall_2026_offering_rows": sum(len(row["term_offerings"]) for row in rows),
        "Fall_2026_cancelled_schedule_rows": sum(row["canceled"] for row in term_rows),
        "term_schedule_filter": "GRAD_UNDER=G; MINI=NO; all departments and locations; public Schedule of Classes search",
        "term_schedule_available_terms": terms,
        "term_schedule_terms_imported": academic_term_codes,
        "term_schedule_course_detail_failures": detail_failures,
        "course_detail_rows_requested": len(need_details) if fetch_details else 0,
        "course_detail_rows_captured": len(schedule_details),
        "source_record_counts_by_source": {key: value for key, value in sorted(sources_by_id.items())},
        "source_pages": source_pages,
        "exact_exclusions_and_access_gaps": [
            {"source_url": "https://coursecatalog.web.cmu.edu/", "scope": "Undergraduate catalog; already represented in the separate 4,051-row CMU baseline. Graduate-listed course identities that overlap it are only included here when a separate official graduate-level source provides graduate status, program context, or term-offering evidence; their existing course_keys are reused."},
            {"source_url": "https://www.cmu.edu/physics/graduate-program/courses.html", "scope": "Public graduate-course page contains historical dated course instances through prior academic years and directs readers to the Registrar for current offerings; no 2026-27 claims are imported from it."},
            {"source_url": "https://enr-apps.andrew.cmu.edu/open/SOC/SOCServlet", "scope": "The complete semester schedule HTML/PDF option requires a valid Andrew account. This import uses only the public Graduate-filtered search results and public course-detail pages."},
            {"source_url": SOC_SEARCH, "scope": "As checked 2026-09-27, public choices included Fall 2026, Summer 2026, Spring 2026, and Fall 2025. Fall 2026 is imported; Spring 2027 was not yet published and is absent from the public term options."},
            {"source_url": "https://coursecatalog.web.cmu.edu/schools-colleges/schoolofcomputerscience/courses/", "scope": "The 2026-27 SCS page is part of the already imported undergraduate catalog source and includes graduate-numbered descriptions. Those pages are not re-imported as a separate graduate catalog; Fall 2026 graduate term offerings are represented from the public Registrar search."},
            {"source_url": "https://www.cmu.edu/hub/calendar/", "scope": "Heinz, Tepper, and other specialized program calendars are not course inventories. Their Fall 2026 courses appear only where returned by the public Registrar's Graduate filter; no program curriculum is inferred from a calendar."},
        ],
        "level_and_year_policy": "A course is tagged Graduate only when a dedicated official graduate course section/list identifies it as graduate, or it is returned by the public Schedule of Classes with GRAD_UNDER=G. Pages without a year label remain year-not-stated graduate catalog lists; recurring Fall/Spring patterns are not converted to 2026-27 term offerings.",
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    file_entry = {"file": "cmu-graduate.json.xz", "institution": payload["institution"],
                  "collection": "courses", "records": len(payload["courses"]),
                  "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [file_entry]
    (out_dir / file_entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(payload['courses'])} CMU graduate-level course identities to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "cmu-graduate-catalog-2026-27")
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-cmu-graduate-course-cache"))
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--detail-workers", type=int, default=4)
    parser.add_argument("--skip-details", action="store_true", help="Capture public Fall 2026 schedule rows without retrieving public course-detail descriptions.")
    args = parser.parse_args()
    try:
        payload, manifest = import_catalog(delay=args.delay, cache_dir=args.cache_dir,
                                           fetch_details=not args.skip_details,
                                           detail_workers=args.detail_workers)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
