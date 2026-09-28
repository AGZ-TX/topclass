#!/usr/bin/env python3
"""Import Yale's additional public professional-school course catalogs for 2026–27."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from collections import defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

try:
    from .yale_catalog import CourseBlocks, LinkIndex
except ImportError:
    from yale_catalog import CourseBlocks, LinkIndex

ROOT = Path(__file__).resolve().parents[1]
CATALOG_YEAR = "2026-27"
USER_AGENT = "Topclass public catalog research/0.5"
MAX_PAGE_BYTES = 8_000_000

INDEXES = [
    ("divinity", "Yale Divinity School", "https://catalog.yale.edu/div/areas-courses-study/", "areas and course categories"),
    ("architecture", "Yale School of Architecture", "https://catalog.yale.edu/architecture/study-areas-course-descriptions/", "study-area course descriptions"),
    ("public-health", "Yale School of Public Health", "https://catalog.yale.edu/ysph/course-descriptions/", "department course descriptions"),
    ("art", "Yale School of Art", "https://catalog.yale.edu/art/course-descriptions/", "department course descriptions"),
    ("medicine", "Yale School of Medicine", "https://catalog.yale.edu/medicine/departments-sections/", "department and section course descriptions"),
    ("management", "Yale School of Management", "https://catalog.yale.edu/management/courses/", "public program/course listings"),
]

COURSE_CODE = re.compile(r"[A-Z][A-Z0-9&]{1,8}\s+\d[\d()]*[A-Za-z]*(?:/[A-Za-z0-9()]+)?")
LAW_CODE = re.compile(r"\((\d{5})\)")
TERM_BY_PATH = {
    "fall-term": "Fall 2026", "spring-term": "Spring 2027",
    "fall": "Fall 2026", "spring": "Spring 2027",
}


class ParagraphBlocks(HTMLParser):
    """Capture paragraph text, its strong text, class, aria-label, and nearest heading."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict[str, str]] = []
        self.current: dict[str, Any] | None = None
        self.strong_depth = 0
        self.heading_tag: str | None = None
        self.heading_parts: list[str] = []
        self.heading = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag in {"h2", "h3", "h4"}:
            self.heading_tag, self.heading_parts = tag, []
        if tag == "p":
            self.current = {"class": attr.get("class", ""), "aria_label": attr.get("aria-label", ""),
                            "parts": [], "strong": [], "strong_depth": 0, "heading": self.heading}
        elif self.current is not None and tag == "strong":
            self.current["strong_depth"] += 1

    def handle_data(self, data: str) -> None:
        if self.heading_tag:
            self.heading_parts.append(data)
        if self.current is not None:
            self.current["parts"].append(data)
            if self.current["strong_depth"]:
                self.current["strong"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is not None and tag == "strong" and self.current["strong_depth"]:
            self.current["strong_depth"] -= 1
        if tag == "p" and self.current is not None:
            row = self.current
            self.blocks.append({
                "class": row["class"], "aria_label": row["aria_label"], "heading": row["heading"],
                "text": " ".join("".join(row["parts"]).split()),
                "strong": " ".join("".join(row["strong"]).split()),
            })
            self.current = None
        if self.heading_tag == tag:
            self.heading = " ".join("".join(self.heading_parts).split())
            self.heading_tag, self.heading_parts = None, []


def fetch_html(url: str, *, delay: float = 0, cache_dir: Path | None = None) -> str:
    parsed = urlsplit(url)
    hostname = parsed.hostname or ""
    if parsed.scheme != "https" or not (hostname == "yale.edu" or hostname.endswith(".yale.edu")):
        raise ValueError(f"Refusing non-Yale or non-HTTPS source: {url}")
    cache_path = None
    if cache_dir is not None:
        cache_path = cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".html")
        if cache_path.exists():
            return cache_path.read_text(encoding="utf-8")
    if delay:
        time.sleep(delay)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urlopen(request, timeout=35) as response:
            raw = response.read(MAX_PAGE_BYTES + 1)
            if len(raw) > MAX_PAGE_BYTES:
                raise RuntimeError(f"Yale catalog page exceeded {MAX_PAGE_BYTES} bytes: {url}")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"Yale catalog request failed for {url}: {exc}") from exc
    page = raw.decode("utf-8", "replace")
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(page, encoding="utf-8")
    return page


def discover_child_pages(root: str, *, delay: float, cache_dir: Path | None) -> list[tuple[str, str]]:
    parser = LinkIndex()
    parser.feed(fetch_html(root, delay=delay, cache_dir=cache_dir))
    root_path = urlsplit(root).path
    found: dict[str, str] = {}
    for href, label in parser.links:
        url = urljoin(root, href).split("#", 1)[0]
        parts = urlsplit(url)
        if (parts.scheme == "https" and parts.netloc == "catalog.yale.edu" and
                parts.path.startswith(root_path) and parts.path != root_path and
                parts.path.count("/") == root_path.count("/") + 1 and
                not parts.path.lower().endswith((".pdf", ".jpg", ".png"))):
            found.setdefault(url, " ".join(label.split()))
    return sorted(found.items())


def build_source_pages(*, delay: float = 0.1, cache_dir: Path | None = None) -> list[dict[str, str]]:
    pages: list[dict[str, str]] = []

    def add(url: str, school_id: str, school: str, department: str, source_scope: str,
            parser: str, source_section: str = "", record_scope: str = "catalog-description") -> None:
        pages.append({"url": url, "school_id": school_id, "school": school,
                      "department": department or school, "source_scope": source_scope,
                      "parser": parser, "source_section": source_section,
                      "record_scope": record_scope})

    for school_id, school, root, source_scope in INDEXES:
        add(root, school_id, school, school, source_scope + " index", "index")
        for url, label in discover_child_pages(root, delay=delay, cache_dir=cache_dir):
            parser = "courseleaf" if school_id in {"divinity", "architecture", "public-health", "art", "medicine"} else "paragraph"
            if school_id == "divinity" and url.endswith("/additional-courses-offered/"):
                parser = "divinity-title-list"
            add(url, school_id, school, label or school, source_scope, parser,
                source_section=label,
                record_scope="title-only-course-reference" if parser == "divinity-title-list" else "catalog-description")

    add("https://catalog.yale.edu/management/phd-courses/", "management",
        "Yale School of Management", "Ph.D. course referral",
        "public doctoral-course referral page; no local course listing", "index",
        source_section="Ph.D. courses")

    law_school = "Yale Law School"
    for slug, term in (("fall-term", "Fall 2026"), ("spring-term", "Spring 2027")):
        add(f"https://catalog.yale.edu/law/course-offerings/{slug}/", "law", law_school,
            "Law School course offerings", "official term course-offering list", "law",
            source_section=term, record_scope="term-offering-listing")

    add("https://catalog.yale.edu/environment/subjects-instruction/", "environment",
        "Yale School of the Environment", "Subjects of Instruction", "course descriptions", "courseleaf")
    add("https://catalog.yale.edu/environment/project-courses/", "environment",
        "Yale School of the Environment", "Project Courses", "project-course references", "courseleaf")

    for slug, term in (("fall", "Fall 2026"), ("spring", "Spring 2027")):
        add(f"https://catalog.yale.edu/global-affairs/course-listings/{slug}/", "jackson",
            "Yale Jackson School of Global Affairs", "Course Listings", "official term course listings", "courseleaf",
            source_section=term, record_scope="term-offering-listing")

    add("https://bulletin.yale.edu/bulletins/music/school-music-2026-2027", "music",
        "Yale School of Music", "School of Music 2026–2027 bulletin", "school bulletin", "index")
    add("https://bulletin.yale.edu/bulletins/music/courses-instruction/", "music",
        "Yale School of Music", "Courses of Instruction", "2026–2027 school bulletin course descriptions", "paragraph")

    drama_root = "https://bulletin.yale.edu/bulletins/drama/david-geffen-school-drama-2026-2027"
    drama_links = discover_bulletin_programs(drama_root, delay=delay, cache_dir=cache_dir)
    add(drama_root, "drama", "David Geffen School of Drama at Yale", "2026–2027 school bulletin",
        "school bulletin program index", "index")
    for url, label in drama_links:
        add(url, "drama", "David Geffen School of Drama at Yale", label,
            "2026–2027 program bulletin course descriptions", "paragraph", source_section=label)

    # Keep one entry per source URL. Discovery pages may repeat menu links under distinct labels.
    unique: dict[str, dict[str, str]] = {}
    for page in pages:
        current = unique.get(page["url"])
        if current is None:
            unique[page["url"]] = page
        elif current["parser"] == "index" and page["parser"] != "index":
            unique[page["url"]] = page
    return sorted(unique.values(), key=lambda page: (page["school_id"], page["url"]))


def discover_bulletin_programs(root: str, *, delay: float,
                               cache_dir: Path | None) -> list[tuple[str, str]]:
    parser = LinkIndex()
    parser.feed(fetch_html(root, delay=delay, cache_dir=cache_dir))
    allowed = ("acting-mfa-and-certificate", "design-mfa-and-certificate", "directing-mfa-and-certificate",
               "dramaturgy-and-dramatic-criticism-mfa-and-dfa", "playwriting-mfa-and-certificate",
               "stage-management-mfa-and-certificate", "technical-design-and-production-mfa-and-certificate",
               "theater-management-mfa", "technical-internship-training-program")
    found: dict[str, str] = {}
    for href, label in parser.links:
        url = urljoin(root, href).split("#", 1)[0]
        path = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
        if urlsplit(url).netloc == "bulletin.yale.edu" and path in allowed:
            found[url] = " ".join(label.split())
    return sorted(found.items())


def parse_prefixed_title(raw_title: str) -> tuple[str, list[str], str, str, str]:
    raw = " ".join(raw_title.replace("\u200b", "").split())
    text = raw.lstrip("* ").strip()
    marker = "bracketed" if text.startswith("[") else ""
    text = text.strip("[] ")
    matches = list(COURSE_CODE.finditer(text))
    if not matches or text[:matches[0].start()].strip():
        return "", [], text, "needs-review", marker
    accepted = [matches[0]]
    for match in matches[1:]:
        if re.fullmatch(r"\s*/\s*", text[accepted[-1].end():match.start()]):
            accepted.append(match)
        else:
            break
    codes = [" ".join(match.group(0).split()) for match in accepted]
    tail = text[accepted[-1].end():]
    tail = re.sub(r"^\s*[,.:;–—-]?\s*", "", tail).strip()
    return (codes[0], codes[1:], tail or text, "parsed" if tail else "needs-review", marker)


def normalize_text(text: str) -> str:
    return " ".join(text.replace("\u200b", "").split()).casefold()


def source_rows(page: dict[str, str], html: str) -> tuple[list[dict[str, Any]], int]:
    result: list[dict[str, Any]] = []
    if page["parser"] == "courseleaf":
        parser = CourseBlocks()
        parser.feed(html)
        for block in parser.rows:
            if block.get("title", "").strip():
                result.append({"raw_title": block["title"], "description": block.get("description", ""),
                               "listing_text": block.get("title", ""), "section_heading": "", "aria_label": ""})
        return result, len(parser.rows)
    if page["parser"] == "divinity-title-list":
        parser = ParagraphBlocks()
        parser.feed(html)
        items = [block for block in parser.blocks
                 if "hangindent" in block["class"].split() and block["text"]]
        for ordinal, block in enumerate(items, 1):
            result.append({"raw_title": block["text"], "description": "",
                           "listing_text": block["text"], "section_heading": block["heading"],
                           "aria_label": block["aria_label"], "source_entry_ordinal": ordinal})
        return result, len(items)
    if page["parser"] == "index":
        return [], 0

    parser = ParagraphBlocks()
    parser.feed(html)
    candidates = 0
    for block in parser.blocks:
        classes = set(block["class"].split())
        if page["parser"] == "law":
            if not LAW_CODE.search(block["strong"]):
                continue
            candidates += 1
            for title, code in parse_law_heading(block["strong"]):
                result.append({"raw_title": f"{code}, {title}", "code_override": code,
                               "description": "", "listing_text": block["text"],
                               "section_heading": block["heading"], "aria_label": block["aria_label"]})
        elif page["parser"] == "paragraph":
            if "course-desc" in classes and (page["school_id"] in {"music", "drama"}):
                if not COURSE_CODE.match(block["strong"]):
                    continue
                candidates += 1
                title_text = block["strong"]
                desc = block["text"][len(title_text):].strip()
                result.append({"raw_title": title_text, "description": desc,
                               "listing_text": block["text"], "section_heading": block["heading"],
                               "aria_label": block["aria_label"]})
            elif "hangindent" in classes and page["school_id"] == "management":
                if not COURSE_CODE.match(block["strong"]):
                    continue
                candidates += 1
                term = ""
                heading = block["heading"]
                category_text = normalize_text(page["source_section"])
                if re.search(r"fall", heading, re.I) or "fall-term" in category_text or "fall term" in category_text:
                    term = "Fall"
                elif re.search(r"spring", heading, re.I) or "spring-term" in category_text or "spring term" in category_text:
                    term = "Spring"
                result.append({"raw_title": block["strong"], "description": "",
                               "listing_text": block["text"], "section_heading": heading,
                               "term_label": term, "aria_label": block["aria_label"]})
    return result, candidates


def parse_law_heading(heading: str) -> list[tuple[str, str]]:
    matches = list(LAW_CODE.finditer(heading))
    if not matches:
        return []
    first_title = heading[:matches[0].start()].strip().rstrip(" ,;–—-")
    result = [(first_title, matches[0].group(1))]
    prefix = first_title.rsplit(":", 1)[0].strip() + ":" if ":" in first_title else ""
    for idx, match in enumerate(matches[1:], 1):
        segment = heading[matches[idx - 1].end():match.start()].strip()
        if segment.casefold().startswith("and ") and prefix:
            title = prefix + " " + segment[4:].strip().rstrip(" ,;–—-")
        else:
            title = (segment[4:] if segment.casefold().startswith("and ") else segment).strip().rstrip(" ,;–—-")
        result.append((title, match.group(1)))
    return result


def normalize_row(source: dict[str, Any], page: dict[str, str], checked_on: str) -> dict[str, Any]:
    raw_title = source.get("raw_title", "")
    if source.get("code_override"):
        code, aliases, title, parse_status, marker = source["code_override"], [], raw_title.split(", ", 1)[-1], "parsed", ""
    else:
        code, aliases, title, parse_status, marker = parse_prefixed_title(raw_title)
    title_only = page["parser"] == "divinity-title-list"
    if title_only and not code:
        parse_status = "title-only-reference"
    term_labels = []
    if page["record_scope"] == "term-offering-listing":
        term_labels = [page["source_section"]]
    elif source.get("term_label"):
        term_labels = [source["term_label"]]
    if page["school_id"] == "law":
        subject_code = ""
    else:
        subject_code = code.split()[0] if code else ""
    identity_source = "" if code else (page["url"] + "\0" + source.get("section_heading", "") +
                                       "\0" + str(source.get("source_entry_ordinal", "")))
    fingerprint = hashlib.sha256("\0".join((page["school_id"], code, ",".join(sorted(aliases)),
                                                      normalize_text(title), normalize_text(source.get("description", "")),
                                                      page["record_scope"], "|".join(term_labels), identity_source)).encode()).hexdigest()[:14]
    category = (source.get("section_heading", "") if page["parser"] == "divinity-title-list"
                else page.get("source_section", ""))
    if page["school_id"] == "management":
        if "elective" in category.casefold():
            role = "elective-listing"
        elif "required" in category.casefold() or "core" in category.casefold():
            role = "required-course-listing"
        else:
            role = "unmapped"
    else:
        role = "unmapped"
    availability = ""
    if source.get("aria_label") and "not available" in source["aria_label"].casefold():
        availability = "explicitly-marked-not-available-in-2026-27"
    return {
        "course_key": f"yale-professional:{page['school_id']}:{fingerprint}",
        "course_record_id": f"YALE-PRO:{page['school_id']}:{code or 'title-only'}:{fingerprint}",
        "institution": "Yale University", "school_id": page["school_id"],
        "school": page["school"], "college": page["school"],
        "career": "Professional school catalog listing", "catalog_department": page["department"],
        "departments": [{"name": page["department"], "source_url": page["url"]}],
        "code": "" if title_only else code or "UNPARSED:" + fingerprint, "code_aliases": aliases,
        "title": title, "description": source.get("description", ""),
        "description_status": "present-in-public-source" if source.get("description") else
                              "no-description-text-in-public-source" if page["parser"] == "divinity-title-list" else
                              "not-published-on-public-listing" if page["school_id"] in {"law", "management"} else
                              "no-description-text-in-source-entry",
        "subject_code": subject_code, "course_group_id": code,
        "catalog_year": CATALOG_YEAR, "catalog_snapshot_date": checked_on,
        "catalog_term_labels": term_labels,
        "record_scope": page["record_scope"],
        "offering_status": "term-offering-listed" if page["record_scope"] == "term-offering-listing" else "not-stated-in-catalog",
        "program_or_category": [category] if category else [],
        "program_role_listing": role,
        "program_role_evidence": ([{"category": category, "role": role, "source_url": page["url"]}]
                                  if category else []),
        "source_section_heading": source.get("section_heading", ""),
        "source_listing_text": source.get("listing_text", ""),
        "source_course_heading": raw_title,
        "source_entry_ordinal": source.get("source_entry_ordinal"),
        "source_availability_marker": marker,
        "availability_status": availability or "not-stated",
        "parse_status": parse_status,
        "source_url": page["url"], "source_urls": [page["url"]],
        "source_page_scope": page["source_scope"],
        "source_departments": [{"name": page["department"], "url": page["url"],
                                "section": category, "role": role}],
        "course_identity_basis": ("official course code, source title, exact normalized description, school, record scope, and explicit term when applicable"
                                   if code else "exact public source title, source page, section heading, school, and record scope; no course code is published"),
        "dedup_evidence": [], "overlap_existing_yale_source_course_keys": [],
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def merge_and_deduplicate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    by_identity: dict[tuple[str, str, str, str, str, str], dict[str, Any]] = {}

    def identity_keys(row: dict[str, Any]) -> list[tuple[str, str, str, str, str, str]]:
        codes = [row["code"], *row.get("code_aliases", [])]
        if row["code"].startswith("UNPARSED:"):
            codes = [row["code"]]
        elif not row["code"]:
            codes = [row["course_key"]]
        return [(row["school"], code.casefold(), normalize_text(row["title"]),
                 normalize_text(row["description"]), row["record_scope"],
                 "|".join(row["catalog_term_labels"])) for code in codes]

    for row in rows:
        match = next((by_identity[key] for key in identity_keys(row) if key in by_identity), None)
        if match is None:
            merged.append(row)
            match = row
        else:
            match["source_urls"] = sorted(set(match["source_urls"] + row["source_urls"]))
            match["source_departments"] = list({(item["name"], item["url"], item["section"]): item
                                                for item in match["source_departments"] + row["source_departments"]}.values())
            match["program_role_evidence"] = list({(item["category"], item["role"], item["source_url"]): item
                                                   for item in match["program_role_evidence"] + row["program_role_evidence"]}.values())
            match["code_aliases"] = sorted(set(match["code_aliases"] + row["code_aliases"] +
                                                [code for code in (match["code"], row["code"])
                                                 if code and code != match["code"]]))
            if not match["description"] and row["description"]:
                match["description"] = row["description"]
                match["description_status"] = row["description_status"]
            match["dedup_evidence"].append({
                "source_url": row["source_url"], "basis": "same Yale school, exact shared code or cross-list alias, source title, normalized description, record scope, and term label",
            })
            match["program_or_category"] = sorted(set(match["program_or_category"] + row["program_or_category"]))
            match["source_listing_text"] = match["source_listing_text"] or row["source_listing_text"]
        for key in identity_keys(match):
            by_identity[key] = match
        for key in identity_keys(row):
            by_identity[key] = match

    for row in merged:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["source_url"] = row["source_urls"][0]
        row["source_departments"] = sorted(row["source_departments"], key=lambda item: (item["name"], item["url"], item["section"]))
        row["program_role_evidence"] = sorted(row["program_role_evidence"], key=lambda item: (item["category"], item["role"], item["source_url"]))
        roles = {item["role"] for item in row["program_role_evidence"]}
        if len(roles) > 1:
            row["program_role_listing"] = "multiple-source-listing-roles"
        row["departments"] = row["source_departments"]
        row["source_department_names"] = sorted({item["name"] for item in row["source_departments"]})
    return sorted(merged, key=lambda row: (row["school"], row["subject_code"], row["code"], row["title"], row["catalog_term_labels"]))


def import_catalog(*, delay: float = 0.1, checked_on: str | None = None,
                   cache_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    pages = build_source_pages(delay=delay, cache_dir=cache_dir)
    source_records: list[dict[str, Any]] = []
    page_counts: list[dict[str, Any]] = []
    parse_review: list[dict[str, str]] = []
    for page in pages:
        html = fetch_html(page["url"], delay=delay, cache_dir=cache_dir)
        found, parser_blocks = source_rows(page, html)
        page_records = 0
        for source in found:
            row = normalize_row(source, page, checked_on)
            source_records.append(row)
            page_records += 1
            if row["parse_status"] == "needs-review":
                parse_review.append({"url": page["url"], "source_course_heading": row["source_course_heading"]})
        page_counts.append({"url": page["url"], "school_id": page["school_id"], "school": page["school"],
                            "department": page["department"], "parser": page["parser"],
                            "record_scope": page["record_scope"], "source_section": page["source_section"],
                            "candidate_blocks_or_paragraphs": parser_blocks,
                            "source_records": page_records})
    deduped = merge_and_deduplicate(source_records)

    existing_path = ROOT / "data" / "expansion" / "yale-catalog-2026-27" / "yale.json.xz"
    if existing_path.exists():
        baseline = json.loads(lzma.decompress(existing_path.read_bytes())).get("courses", [])
        by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in baseline:
            for code in [row.get("code", ""), *row.get("code_aliases", [])]:
                if code:
                    by_code[code.casefold()].append(row)
        for row in deduped:
            candidates: dict[str, dict[str, Any]] = {}
            for code in [row["code"], *row["code_aliases"]]:
                for candidate in by_code.get(code.casefold(), []):
                    if normalize_text(candidate.get("title", "")) == normalize_text(row["title"]):
                        candidates[candidate["course_key"]] = candidate
            row["overlap_existing_yale_source_course_keys"] = sorted(candidates)
            row["overlap_match_basis"] = "exact code/alias and normalized title" if candidates else "no exact-code/title match found in Yale College/GSAS/Nursing baseline"

    school_counts: dict[str, int] = defaultdict(int)
    for row in deduped:
        school_counts[row["school_id"]] += 1
    raw_school_counts: dict[str, int] = defaultdict(int)
    for row in source_records:
        raw_school_counts[row["school_id"]] += 1
    payload = {"institution": "Yale University", "catalog_year": CATALOG_YEAR,
               "courses": deduped}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Yale University",
        "dataset_name": "Yale public professional-school course catalogs and term listings 2026–2027",
        "checked_on": checked_on,
        "coverage_scope": "Additional public course description/listing pages for Yale professional schools, kept separate from the existing Yale College/GSAS/School of Nursing inventory. Includes term-specific Law and Jackson listings as term-offering records; catalog entries are not represented as scheduled sections.",
        "not_reimported_baseline_scope": ["Yale College", "Graduate School of Arts and Sciences", "Yale School of Nursing; see yale-catalog-2026-27"],
        "school_scope": sorted({page["school"] for page in pages if page["parser"] != "index"}),
        "source_page_count": len(pages),
        "source_entry_count_before_deduplication": len(source_records),
        "deduplicated_course_record_count": len(deduped),
        "duplicate_or_crosslisted_source_entries_merged": len(source_records) - len(deduped),
        "source_records_by_school_before_deduplication": dict(sorted(raw_school_counts.items())),
        "course_records_by_school_after_deduplication": dict(sorted(school_counts.items())),
        "records_overlapping_existing_yale_catalog_by_exact_code_and_title": sum(bool(row["overlap_existing_yale_source_course_keys"]) for row in deduped),
        "course_page_parse_review_needed": len(parse_review),
        "parse_review": parse_review,
        "access_and_scope_gaps": [
            {"school": "Yale School of Management", "url": "https://catalog.yale.edu/management/courses/", "limit": "Public 2026–2027 page says course descriptions are on the student internal website. This import records public course codes, titles, program categories, units/instructor text when shown; it does not access internal pages or capture unavailable descriptions."},
            {"school": "Yale School of Medicine", "url": "https://catalog.yale.edu/medicine/degree-programs/doctor-medicine/md-program-curriculum/", "limit": "The public bulletin states that elective/subinternship listings and descriptions are on Medical Education and department pages. This import covers those public course blocks; clinical elective offerings hosted on other pages are not inferred or authenticated."},
            {"school": "David Geffen School of Drama at Yale", "url": "https://bulletin.yale.edu/bulletins/drama/david-geffen-school-drama-2026-2027", "limit": "Captures coded course-description paragraphs visible in the public 2026–2027 program bulletin. Program requirement tables and flexible/suggested electives are not treated as term offerings."},
            {"school": "All included schools", "url": "", "limit": "This is a public catalog snapshot, not a full registrar schedule or enrollment record. Login-only schedules and internal syllabi were not accessed."},
        ],
        "source_pages": page_counts,
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "yale-professional.json.xz", "institution": payload["institution"],
             "collection": "courses", "records": len(payload["courses"]),
             "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Yale professional-school course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "yale-professional-catalogs-2026-27")
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-yale-professional-catalog-cache"))
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args()
    try:
        payload, manifest = import_catalog(delay=args.delay, cache_dir=args.cache_dir)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
