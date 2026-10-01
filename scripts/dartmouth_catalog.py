#!/usr/bin/env python3
"""Import Dartmouth's 2026-27 ORC catalog and Fall 2026 timetable records."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ORC_ROOT = "https://dartmouth.smartcatalogiq.com/en/current/orc/"
ORC_TREE_URL = "https://dartmouth.smartcatalogiq.com/Institutions/Dartmouth/json/current/orc.json"
ORC_UG_INDEX = urljoin(ORC_ROOT, "departments-programs-undergraduate")
ORC_GR_INDEX = urljoin(ORC_ROOT, "departments-programs-graduate")
TIMETABLE_ROOT = "https://courses.dartmouth.edu/"
TIMETABLE_TERM = "202609"
TIMETABLE_LABEL = "Fall 2026"
CATALOG_YEAR = "2026-27"
USER_AGENT = "Topclass public catalog research/0.5 (course catalog preservation)"
MAX_PAGE_BYTES = 10_000_000
COURSE_H1 = re.compile(r"^([A-Z&]{2,8})\s*([0-9]{1,3}(?:\.[0-9]{1,2})?[A-Z]?)\s+(.+)$")
COURSE_TREE_NAME = re.compile(r"^[A-Z&]{2,8}(?:\s+|-)?\d{1,3}(?:\.\d{1,2})?[A-Z]?$", re.I)


class PageParser(HTMLParser):
    """Extract source links, the page H1, and plain text inside the main content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self._link: dict[str, Any] | None = None
        self._main_depth = 0
        self._main_started = False
        self._h1_depth = 0
        self._ignored_depth = 0
        self._h1_parts: list[str] = []
        self._main_parts: list[str] = []
        self._desc_depth = 0
        self._desc_parts: list[str] = []
        self._offered_depth = 0
        self._offered_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        classes = set((attrs_map.get("class") or "").split())
        if tag in {"script", "style", "noscript"}:
            self._ignored_depth += 1
            return
        if self._ignored_depth:
            return
        if "desc" in classes:
            self._desc_depth += 1
        elif self._desc_depth and tag not in {"br", "img", "input", "meta", "link"}:
            self._desc_depth += 1
        if "offered" in classes:
            self._offered_depth += 1
        elif self._offered_depth and tag not in {"br", "img", "input", "meta", "link"}:
            self._offered_depth += 1
        if tag == "a" and attrs_map.get("href"):
            self._link = {"href": attrs_map["href"] or "", "class": " ".join(classes), "text": ""}
        if tag == "main" or attrs_map.get("id") == "main":
            self._main_started = True
            self._main_depth += 1
        elif self._main_started and tag not in {"br", "img", "input", "meta", "link"}:
            self._main_depth += 1
        if tag == "h1":
            self._h1_depth = 1
        elif self._h1_depth and tag not in {"br", "img", "input"}:
            self._h1_depth += 1
        if self._main_depth and tag in {"p", "br", "div", "li", "h2", "h3", "dt", "dd"}:
            self._main_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._ignored_depth:
            if tag in {"script", "style", "noscript"}:
                self._ignored_depth -= 1
            return
        if tag == "a" and self._link is not None:
            self.links.append({"href": self._link["href"], "class": self._link["class"],
                               "text": clean_text(self._link["text"])})
            self._link = None
        if self._h1_depth:
            self._h1_depth -= 1
        if self._desc_depth:
            self._desc_depth -= 1
        if self._offered_depth:
            self._offered_depth -= 1
        if self._main_depth:
            if tag == "main":
                self._main_depth = 0
            else:
                self._main_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored_depth:
            return
        if self._link is not None:
            self._link["text"] += data
        if self._h1_depth:
            self._h1_parts.append(data)
        if self._main_depth:
            self._main_parts.append(data)
        if self._desc_depth:
            self._desc_parts.append(data)
        if self._offered_depth:
            self._offered_parts.append(data)

    @property
    def h1(self) -> str:
        return clean_text(" ".join(self._h1_parts))

    @property
    def main_text(self) -> str:
        return clean_text(" ".join(self._main_parts))

    @property
    def description(self) -> str:
        return clean_text(" ".join(self._desc_parts))

    @property
    def offered_text(self) -> str:
        return clean_text(" ".join(self._offered_parts))


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def same_catalog_host_url(url: str, base_url: str) -> str:
    absolute = urljoin(base_url, url)
    if absolute.startswith("http://dartmouth.smartcatalogiq.com/"):
        absolute = "https://" + absolute[len("http://"):]
    return absolute


def canonical_course_code(code: str) -> str:
    match = COURSE_H1.match(clean_text(code) + " Placeholder title")
    if not match:
        return clean_text(code)
    subject, number, _ = match.groups()
    if "." in number:
        whole, fraction = number.split(".", 1)
        number = f"{int(whole)}.{fraction}"
    elif number[-1:].isalpha():
        number = f"{int(number[:-1])}{number[-1]}"
    else:
        number = str(int(number))
    return f"{subject} {number}"


def parse_tree_course_code(value: str) -> str:
    match = re.fullmatch(r"([A-Z&]{2,8})(?:\s+|-)(\d{1,3}(?:\.\d{1,2})?[A-Z]?)", clean_text(value), re.I)
    return canonical_course_code(" ".join(match.groups())) if match else ""


def course_key_for_catalog_code(code: str, title: str, description: str,
                               variant_count: int) -> str:
    base_key = f"dartmouth:{canonical_course_code(code).casefold()}"
    if variant_count <= 1:
        return base_key
    fingerprint = hashlib.sha256((clean_text(title).casefold() + "\0" + clean_text(description)).encode()).hexdigest()[:12]
    return f"{base_key}:{fingerprint}"


def match_catalog_course_key(code: str, title: str,
                             catalog_courses: list[dict[str, Any]]) -> tuple[str, str]:
    base = canonical_course_code(code).casefold()
    matches = [row for row in catalog_courses if canonical_course_code(str(row.get("code", ""))).casefold() == base]
    if len(matches) == 1:
        return str(matches[0]["course_key"]), "matched_by_official_code"
    normalized_title = clean_text(title).casefold()
    title_matches = [row for row in matches if clean_text(str(row.get("title", ""))).casefold() == normalized_title]
    if len(title_matches) == 1:
        return str(title_matches[0]["course_key"]), "matched_by_code_and_title"
    if not matches:
        return f"dartmouth:{base}", "no_annual_catalog_code_match"
    title_hash = hashlib.sha256(normalized_title.encode()).hexdigest()[:12]
    return f"dartmouth:{base}:{title_hash}", "ambiguous_catalog_course_code"


def get_bytes(url: str, *, delay: float = 0) -> bytes:
    if delay:
        time.sleep(delay)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json"})
    try:
        with urlopen(request, timeout=45) as response:
            body = response.read(MAX_PAGE_BYTES + 1)
            if len(body) > MAX_PAGE_BYTES:
                raise RuntimeError(f"Dartmouth source page exceeded {MAX_PAGE_BYTES} bytes: {url}")
            return body
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"Dartmouth source request failed for {url}: {exc}") from exc


def fetch_page(url: str, *, delay: float = 0) -> tuple[str, PageParser]:
    raw = get_bytes(url, delay=delay)
    parser = PageParser()
    parser.feed(raw.decode("utf-8", "replace"))
    return raw.decode("utf-8", "replace"), parser


def course_pages_from_tree(tree: dict[str, Any]) -> list[dict[str, str]]:
    """Read course page identities from Dartmouth's official ORC JSON tree."""
    pages: list[dict[str, str]] = []
    categories = {
        "/current/orc/departments-programs-undergraduate": ("undergraduate", ORC_UG_INDEX),
        "/current/orc/departments-programs-graduate": ("graduate", ORC_GR_INDEX),
    }

    def walk(node: dict[str, Any], career: str, index_url: str,
             department: str | None) -> None:
        path = str(node.get("Path", ""))
        name = clean_text(str(node.get("Name", "")))
        if path.casefold() in categories:
            children = node.get("Children", [])
            if not isinstance(children, list):
                raise ValueError(f"ORC tree node has invalid Children: {path}")
            for department_node in children:
                walk(department_node, *categories[path.casefold()], department=None)
            return
        if department is None:
            department = name
        children = node.get("Children", [])
        if not isinstance(children, list):
            raise ValueError(f"ORC tree node has invalid Children: {path}")
        if not children and COURSE_TREE_NAME.fullmatch(name):
            relative_path = path
            prefix = "/current/orc/"
            if not relative_path.casefold().startswith(prefix):
                return
            pages.append({
                "url": urljoin(ORC_ROOT, relative_path[len(prefix):].lower()),
                "catalog_tree_path": relative_path,
                "tree_name": name,
                "catalog_department": department,
                "career": career,
                "source_index_url": index_url,
                "source_tree_url": ORC_TREE_URL,
            })
            return
        for child in children:
            walk(child, career, index_url, department)

    roots = tree.get("Children")
    if not isinstance(roots, list):
        raise ValueError("Dartmouth ORC JSON did not contain a root Children list")
    for node in roots:
        node_path = str(node.get("Path", "")).casefold()
        if node_path in categories:
            walk(node, *categories[node_path], department=None)
    pages.sort(key=lambda item: item["url"].casefold())
    if not pages:
        raise ValueError("Dartmouth ORC tree contained no course-page identities")
    return pages


def discover_orc_pages(*, delay: float = 0) -> tuple[list[dict[str, str]], int]:
    """Fetch the official ORC JSON index and return its course-page identities."""
    try:
        tree = json.loads(get_bytes(ORC_TREE_URL, delay=delay).decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Dartmouth ORC course tree was not valid JSON: {exc}") from exc
    return course_pages_from_tree(tree), 1


def parse_orc_course(html: str, page: dict[str, str], career: str,
                     checked_on: str) -> dict[str, Any]:
    parser = PageParser()
    parser.feed(html)
    header = parser.h1
    match = COURSE_H1.match(header)
    page_status = page.get("page_fetch_status", "available")
    tree_code = parse_tree_course_code(page.get("tree_name", ""))
    if match:
        prefix, number, title = match.groups()
        code = tree_code or f"{prefix} {number}"
        parse_status = "parsed"
    else:
        code = tree_code
        if code:
            title = "Official catalog page unavailable for " + code if page_status == "source-page-unavailable" else header
            if page_status != "source-page-unavailable" and title:
                subject, number = code.split(" ", 1)
                for pattern in (
                    rf"^{re.escape(subject)}\s+{re.escape(subject)}\s+{re.escape(number)}\s*",
                    rf"^{re.escape(subject)}\s*-?\s*{re.escape(number)}(?:\s*/\s*[A-Z]+\s*[0-9.]+)?\s*",
                    rf"^{re.escape(number)}\s+",
                ):
                    stripped = re.sub(pattern, "", title, count=1, flags=re.I).strip()
                    if stripped != title.strip():
                        title = stripped
                        break
            if not title:
                title = "Catalog record without a separate course title"
            parse_status = "source-page-unavailable" if page_status == "source-page-unavailable" else (
                "needs-review" if title == "Catalog record without a separate course title" else "parsed")
        else:
            code = "UNPARSED:" + hashlib.sha256(page["url"].encode()).hexdigest()[:12]
            title = header or "Unparsed Dartmouth catalog record"
            parse_status = "source-page-unavailable" if page_status == "source-page-unavailable" else "needs-review"
    text = parser.main_text
    if header and header in text:
        text = text.split(header, 1)[1].strip()
    attribute_marker = "Degree Requirement Attributes"
    attrs = ""
    if attribute_marker in text:
        text, attrs = text.split(attribute_marker, 1)
        attrs = attrs.split("The Courses@Dartmouth", 1)[0]
    description = parser.description
    term_labels = list(dict.fromkeys(re.findall(r"\b(Fall|Winter|Spring|Summer)\b", parser.offered_text, re.I)))
    term_labels = [label.title() for label in term_labels]
    if not term_labels:
        term_labels = [label.title() for label in re.findall(r"\bOffered:\s*(Fall|Winter|Spring|Summer)\b", description, re.I)]
    fingerprint = hashlib.sha256((code + "\0" + title + "\0" + description).encode()).hexdigest()[:12]
    return {
        "course_key": f"dartmouth:{canonical_course_code(code).casefold()}",
        "course_record_id": f"DART:{CATALOG_YEAR}:{code}:{fingerprint}",
        "code": code,
        "title": clean_text(title),
        "description": description,
        "catalog_department": page["catalog_department"],
        "career": career,
        "college": "Dartmouth College",
        "course_group_id": code,
        "catalog_year": CATALOG_YEAR,
        "catalog_status": "Listed in the Dartmouth ORC 2026-27",
        "catalog_term_labels": term_labels,
        "offering_status": "catalog-term-labels-listed" if term_labels else "not-stated-in-catalog",
        "degree_requirement_attributes_text": clean_text(attrs),
        "parse_status": parse_status,
        "catalog_page_status": page_status,
        "catalog_tree_name": page.get("tree_name", ""),
        "catalog_snapshot_date": checked_on,
        "source_url": page["url"],
        "source_urls": [page["url"]],
        "source_index_url": page["source_index_url"],
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def import_orc_catalog(*, delay: float = 0.1, workers: int = 6,
                       checked_on: str | None = None,
                       cache_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    pages, _ = discover_orc_pages()
    cache_dir = cache_dir or Path("/tmp/topclass-dartmouth-orc-cache")
    cache_dir.mkdir(parents=True, exist_ok=True)

    def load_course_page(page: dict[str, str]) -> tuple[dict[str, str], str]:
        cache_path = cache_dir / (hashlib.sha256(page["url"].encode()).hexdigest() + ".html")
        if cache_path.exists():
            return page, cache_path.read_text(encoding="utf-8")
        try:
            html, _ = fetch_page(page["url"], delay=delay)
        except RuntimeError as exc:
            if "HTTP Error 404" in str(exc):
                missing_page = dict(page, page_fetch_status="source-page-unavailable")
                return missing_page, ""
            raise
        cache_path.write_text(html, encoding="utf-8")
        return page, html

    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(load_course_page, page): page for page in pages}
        completed = 0
        for future in as_completed(futures):
            page, html = future.result()
            completed += 1
            row = parse_orc_course(html, page, page["career"], checked_on)
            key = (row["code"], row["title"], row["description"])
            existing = grouped.get(key)
            if existing is None:
                grouped[key] = row
            else:
                existing["source_urls"].append(row["source_url"])
                existing["catalog_departments"] = sorted(set(existing.get("catalog_departments", [existing["catalog_department"]]) + [row["catalog_department"]]))
                existing["catalog_careers"] = sorted(set(existing.get("catalog_careers", [existing["career"]]) + [page["career"]]))
            if completed % 250 == 0:
                print(f"Fetched {completed} of {len(pages)} Dartmouth ORC course pages", flush=True)
    courses = list(grouped.values())
    variants_by_code: dict[str, list[dict[str, Any]]] = {}
    for course in courses:
        variants_by_code.setdefault(canonical_course_code(course["code"]).casefold(), []).append(course)
    for course in courses:
        variants = variants_by_code[canonical_course_code(course["code"]).casefold()]
        course["course_key"] = course_key_for_catalog_code(course["code"], course["title"],
                                                              course["description"], len(variants))
        course["same_code_catalog_variant_count"] = len(variants)
        course["source_urls"] = sorted(set(course["source_urls"]))
        course["source_url"] = course["source_urls"][0]
        course.setdefault("catalog_departments", [course["catalog_department"]])
        course.setdefault("catalog_careers", [course["career"]])
    courses.sort(key=lambda row: (row["code"].casefold(), row["title"].casefold()))
    payload = {"institution": "Dartmouth College", "courses": courses}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Dartmouth College",
        "catalog_name": "Dartmouth Organization, Regulations, and Courses (ORC) 2026-27",
        "catalog_url": ORC_ROOT,
        "checked_on": checked_on,
        "catalog_scope": "Course pages linked from the ORC undergraduate and graduate departments/programs; catalog listings are not term schedules",
        "source_course_pages": len(pages),
        "deduplicated_course_records": len(courses),
        "course_page_parse_review_needed": sum(row["parse_status"] != "parsed" for row in courses),
        "course_pages_listed_in_tree_but_unavailable": sum(row["catalog_page_status"] == "source-page-unavailable" for row in courses),
        "source_directory_pages_fetched": 1,
        "source_indexes": [ORC_UG_INDEX, ORC_GR_INDEX, ORC_TREE_URL],
        "catalog_role_mapping": "Course requirement roles are not assigned globally; program-specific elective/core roles remain unmapped.",
    }
    return payload, manifest


def api_post(url: str, data: dict[str, Any]) -> dict[str, Any]:
    body = quote(json.dumps(data, separators=(",", ":"))).encode("utf-8")
    request = Request(url, data=body, headers={
        "User-Agent": USER_AGENT,
        "Origin": "https://courses.dartmouth.edu",
        "Referer": TIMETABLE_ROOT,
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=45) as response:
            result = json.loads(response.read(MAX_PAGE_BYTES + 1).decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Dartmouth timetable API request failed for {url}: {exc}") from exc
    if not isinstance(result, dict):
        raise RuntimeError(f"Dartmouth timetable API returned a non-object: {url}")
    return result


def timetable_search_url(term: str = TIMETABLE_TERM) -> str:
    return TIMETABLE_ROOT + "api/?" + urlencode({"page": "fose", "route": "search", "srcdb": term})


def timetable_details_url(term: str = TIMETABLE_TERM) -> str:
    return TIMETABLE_ROOT + "api/?" + urlencode({"page": "fose", "route": "details", "srcdb": term})


def search_term(term: str = TIMETABLE_TERM) -> list[dict[str, Any]]:
    response = api_post(timetable_search_url(term), {
        "criteria": [{"field": "grid__hide", "value": "false"}],
        "other": {"srcdb": term},
    })
    rows = response.get("results")
    if response.get("srcdb") != term or not isinstance(rows, list):
        raise RuntimeError("Dartmouth timetable search returned an unexpected term or result shape")
    if response.get("count") != len(rows):
        raise RuntimeError("Dartmouth timetable search was paginated or truncated unexpectedly")
    return rows


def course_detail(code: str, term: str = TIMETABLE_TERM) -> dict[str, Any]:
    return api_post(timetable_details_url(term), {
        "group": "code:" + code,
        "key": "",
        "matched": "",
        "srcdb": term,
    })


def _section_record(result: dict[str, Any], course_key: str, term: str) -> dict[str, Any]:
    return {
        "course_key": course_key,
        "term_code": term,
        "term": TIMETABLE_LABEL if term == TIMETABLE_TERM else term,
        "crn": result.get("crn", ""),
        "section": result.get("section") or result.get("no", ""),
        "instructor": result.get("instr", ""),
        "meeting_display": result.get("meets", ""),
        "start_date": result.get("start_date", ""),
        "end_date": result.get("end_date", ""),
        "credit_hours": result.get("grid__credit_hours", ""),
        "term_description": result.get("grid__term_description", ""),
        "enrollment_status": result.get("grid__status_code", ""),
        "section_url": TIMETABLE_ROOT + "search/?p=" + quote(result.get("code", "").replace(" ", "")),
        "source_search_url": TIMETABLE_ROOT,
    }


def import_fall_timetable(*, delay: float = 0.08, workers: int = 4,
                          checked_on: str | None = None,
                          cache_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Capture all public Fall 2026 sections and the official materials field per course."""
    checked_on = checked_on or date.today().isoformat()
    sections = search_term(TIMETABLE_TERM)
    by_code: dict[str, list[dict[str, Any]]] = {}
    for section in sections:
        code = clean_text(str(section.get("code", "")))
        if code:
            by_code.setdefault(code, []).append(section)
    if not by_code:
        raise RuntimeError("Dartmouth timetable returned no course codes")

    catalog_courses: list[dict[str, Any]] = []
    catalog_path = ROOT / "data" / "expansion" / "dartmouth-catalog-2026-27" / "dartmouth.json.xz"
    if catalog_path.exists():
        with lzma.open(catalog_path, "rt", encoding="utf-8") as source:
            catalog_payload = json.load(source)
        catalog_courses = catalog_payload.get("courses", [])

    cache_dir = cache_dir or Path("/tmp/topclass-dartmouth-fall26-cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    details: dict[str, dict[str, Any]] = {}

    def load_detail(code: str) -> tuple[str, dict[str, Any]]:
        cache_path = cache_dir / (hashlib.sha256(code.encode()).hexdigest() + ".json")
        if cache_path.exists():
            return code, json.loads(cache_path.read_text(encoding="utf-8"))
        if delay:
            time.sleep(delay)
        data = course_detail(code)
        cache_path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return code, data

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(load_detail, code): code for code in by_code}
        for future in as_completed(futures):
            code, detail = future.result()
            if detail.get("srcdb") != TIMETABLE_TERM or detail.get("code") != code:
                raise RuntimeError(f"Dartmouth detail response did not match {code}/{TIMETABLE_TERM}")
            details[code] = detail

    courses: list[dict[str, Any]] = []
    ledger: list[dict[str, Any]] = []
    for code, course_sections in sorted(by_code.items()):
        detail = details[code]
        display_title = clean_text(str(detail.get("title", course_sections[0].get("title", ""))))
        course_key, catalog_match_status = match_catalog_course_key(code, display_title, catalog_courses)
        section_rows = [_section_record(item, course_key, TIMETABLE_TERM) for item in course_sections]
        section_rows.sort(key=lambda row: (row["section"], row["crn"]))
        timetable_page = TIMETABLE_ROOT + "search/?p=" + quote(code.replace(" ", ""))
        detail_url = timetable_page
        materials_text = str(detail.get("required_materials") or "").strip()
        material_items = []
        if materials_text:
            material_items.append({
                "material_id": "DART-F26-MAT-" + hashlib.sha256((course_key + "\0" + materials_text).encode()).hexdigest()[:12],
                "type": "Required Materials field entry",
                "source_title_or_citation": materials_text,
                "assigned_vs_suggested_wording": "The source field is labeled Required Materials; the field text is preserved verbatim, without inferring per-item role.",
                "source_url": detail_url,
                "source_title": f"Courses@Dartmouth Fall 2026 course details — {code}",
                "source_field": "Required Materials",
                "evidence_location": "Course details > Required Materials",
                "evidence_excerpt": materials_text,
                "checked_on": checked_on,
            })
        courses.append({
            "course_key": course_key,
            "code": code,
            "title": display_title,
            "description": clean_text(re.sub(r"<[^>]+>", " ", str(detail.get("description", "")))),
            "learning_objectives": clean_text(re.sub(r"<[^>]+>", " ", str(detail.get("learning_objectives", "")))),
            "catalog_year": CATALOG_YEAR,
            "offering_term": TIMETABLE_LABEL,
            "term_code": TIMETABLE_TERM,
            "offering_status": "scheduled_in_public_Fall_2026_timetable",
            "section_count": len(section_rows),
            "sections": section_rows,
            "course_cross_listings_text": clean_text(str(detail.get("xlist", ""))),
            "source_url": detail_url,
            "source_catalog_url": ORC_ROOT,
            "source_timetable_url": TIMETABLE_ROOT,
            "catalog_identity_match_status": catalog_match_status,
        })
        ledger.append({
            "course_key": course_key,
            "institution": "Dartmouth College",
            "course_code": code,
            "course_title": display_title,
            "term": TIMETABLE_LABEL,
            "term_code": TIMETABLE_TERM,
            "status": ("ambiguous" if catalog_match_status == "ambiguous_catalog_course_code" else
                       "found" if material_items else "searched-no-public-material"),
            "materials": material_items,
            "source_url": detail_url,
            "source_title": f"Courses@Dartmouth Fall 2026 course details — {code}",
            "evidence_location": "Fall 2026 Courses@Dartmouth course details > Required Materials field",
            "evidence_excerpt": materials_text if materials_text else "Required Materials field returned empty for this course in the public Fall 2026 timetable detail response.",
            "checked_on": checked_on,
            "status_note": "An empty timetable field means no material was recorded in this public field; it is not evidence that the course uses no books or other materials." if not materials_text else "The source labels this field Required Materials; the exact field content and all wording are preserved above.",
            "catalog_identity_match_status": catalog_match_status,
        })
    payload = {"institution": "Dartmouth College", "term": TIMETABLE_LABEL, "courses": courses}
    ledger_payload = {"institution": "Dartmouth College", "term": TIMETABLE_LABEL, "courses": ledger}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Dartmouth College",
        "term": TIMETABLE_LABEL,
        "term_code": TIMETABLE_TERM,
        "checked_on": checked_on,
        "source_url": TIMETABLE_ROOT,
        "api_endpoints": [timetable_search_url(), timetable_details_url()],
        "sections": len(sections),
        "unique_course_codes": len(courses),
        "courses_with_materials_recorded": sum(bool(row["materials"]) for row in ledger),
        "courses_with_empty_public_materials_field": sum(not row["materials"] for row in ledger),
        "courses_with_ambiguous_catalog_course_identity": sum(row["status"] == "ambiguous" for row in ledger),
        "materials_scope": "Public timetable Required Materials field; blank values are not a finding of no materials; private course LMS and other instructor sources were not audited.",
        "section_records_are_term_specific": True,
        "catalog_records_are_not_term_schedules": True,
    }
    return payload, ledger_payload, manifest


def write_files(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any],
                *, ledger_payload: dict[str, Any] | None = None,
                overwrite: bool = False) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        old_manifest = out_dir / "manifest.json"
        if not overwrite:
            raise ValueError(f"Choose a new or empty output directory: {out_dir}")
        if not old_manifest.exists() or json.loads(old_manifest.read_text(encoding="utf-8")).get("institution") != payload.get("institution"):
            raise ValueError(f"Refusing to overwrite a directory without a matching Dartmouth manifest: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    artifacts = [("dartmouth.json.xz", payload)]
    if ledger_payload is not None:
        artifacts.append(("materials-ledger.json.xz", ledger_payload))
    for name, value in artifacts:
        raw = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        (out_dir / name).write_bytes(compressed)
        files.append({"file": name, "collection": "materials" if name.startswith("materials-ledger") else "courses",
                      "records": len(value.get("courses", [])),
                      "compressed_bytes": len(compressed),
                      "compressed_sha256": hashlib.sha256(compressed).hexdigest()})
    manifest["files"] = files
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved Dartmouth data to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("catalog", "fall-2026", "all"), default="all")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--delay", type=float, default=0.1)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--overwrite", action="store_true", help="refresh a prior Dartmouth output in the same directory")
    args = parser.parse_args()
    try:
        if args.source in {"catalog", "all"}:
            catalog_out = args.out or ROOT / "data" / "expansion" / "dartmouth-catalog-2026-27"
            payload, manifest = import_orc_catalog(delay=args.delay, workers=args.workers)
            write_files(catalog_out, payload, manifest, overwrite=args.overwrite)
        if args.source in {"fall-2026", "all"}:
            term_out = args.out if args.source == "fall-2026" and args.out else ROOT / "data" / "expansion" / "dartmouth-fall-2026"
            payload, ledger, manifest = import_fall_timetable(delay=args.delay, workers=args.workers)
            write_files(term_out, payload, manifest, ledger_payload=ledger, overwrite=args.overwrite)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
