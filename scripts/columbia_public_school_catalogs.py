#!/usr/bin/env python3
"""Normalize explicitly surfaced public Columbia professional-school course excerpts."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CAPTURE_FILE = ROOT / "data/expansion/columbia-public-school-course-captures-2026-27/web-reader-excerpts.json"
OUT = ROOT / "data/expansion/columbia-public-school-course-catalog-2026-27"
BASE_CATALOGS = (
    ROOT / "data/expansion/columbia-other-schools-catalog-2026-27/columbia-other-schools.json.xz",
    ROOT / "data/expansion/columbia-engineering-2026-27/columbia-engineering.json.xz",
)

COURSE_LINK_RE = re.compile(r"cite\d+†(?P<code>[A-Z]{2,4}[\u00a0 ]+IA\d{4})")
COMBINED_RE = re.compile(r"(?P<code>[A-Z]{2,4}\s+IA\d{4})\s+(?P<title>.+?)\s+(?P<points>\d+(?:\.\d+)?)$")
TERM_RE = re.compile(r"\b(Fall 2026|Spring 2027|Summer 2026)\b", re.I)
CALL_RE = re.compile(r"\b([A-Z0-9]{1,4}/\d{4,6})\b")
BAD_TITLE_LINES = {
    "course number", "section/call number", "time/location", "instructor", "points", "enrollment",
    "fall 2026", "spring 2027", "summer 2026",
}


def clean(value: Any) -> str:
    return " ".join(str(value or "").replace("\xa0", " ").replace("\u200b", "").split())


def normalize_code(value: Any) -> str:
    return re.sub(r"\s+", "", clean(value)).casefold()


def normalize_title(value: Any) -> str:
    return clean(value).casefold().strip(" .,:;!?()[]")


def identity_key(code: str, title: str) -> str:
    return normalize_code(code) + "\0" + normalize_title(title)


def slug_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", clean(code)).strip("-").lower()


def short_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def plain_line(value: str) -> str:
    value = re.sub(r"(?:^|\s)L\d+:\s*", " ", value)
    value = re.sub(r"cite[^]+", "", value)
    return clean(value)


def reader_line_chunks(text: str) -> tuple[list[int], list[str]]:
    numbers, values = [], []
    for raw in text.splitlines():
        matches = list(re.finditer(r"(?<!\S)L(\d+):\s*", raw))
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
            numbers.append(int(match.group(1)))
            values.append(raw[match.end():end].strip())
    return numbers, values


def is_title_candidate(value: str) -> bool:
    value = clean(value)
    folded = value.casefold()
    if not value or folded in BAD_TITLE_LINES or len(value) > 140:
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?(?:/\d+)?", value) or re.fullmatch(r"\d{3}/\d{4,6}", value):
        return False
    if re.fullmatch(r"[A-Z]{2,4}\s+\d{4}", value):
        return False
    if TERM_RE.fullmatch(value):
        return False
    if re.search(r"\b(?:pre-?req|instructor permission|students? will|this course|the course|course number)\b", value, re.I):
        return False
    if len(value) > 95 and re.search(r"[.!?]", value):
        return False
    return bool(re.search(r"[A-Za-z]", value))


def card_title(lines: list[str], line_numbers: list[int], link_index: int, code: str) -> tuple[str, int | None, str | None]:
    # A code/title/points line is the strongest evidence when the web-reader excerpt includes it.
    for index in range(len(lines)):
        if abs(line_numbers[index] - line_numbers[link_index]) > 30:
            continue
        value = plain_line(lines[index]).replace("\u00a0", " ")
        match = COMBINED_RE.match(value)
        if match and normalize_code(match.group("code")) == normalize_code(code):
            return clean(match.group("title")), index, value

    # Some web-reader snippets place the course title immediately before or after its course link.
    candidates = []
    for index in range(len(lines)):
        if index == link_index or abs(line_numbers[index] - line_numbers[link_index]) > 14:
            continue
        value = plain_line(lines[index])
        if is_title_candidate(value):
            name_shape = re.fullmatch(r"[A-Z][A-Za-z.'’-]+(?:\s+[A-Z][A-Za-z.'’-]+){1,2}", value)
            nearby_labels = " ".join(plain_line(lines[prior]).casefold() for prior in range(len(lines))
                                     if line_numbers[index] - 15 <= line_numbers[prior] < line_numbers[index])
            if name_shape and "instructor" in nearby_labels:
                continue
            candidates.append((abs(index - link_index), index, value))
    if not candidates:
        return "", None, None
    _, index, value = min(candidates)
    return value, index, None


def term_facts(lines: list[str], line_numbers: list[int], link_index: int, next_link: int,
               code: str, source_url: str) -> list[dict[str, Any]]:
    short_code = re.sub(r"\s+IA(?=\d{4}$)", " ", clean(code))
    rows = []
    for index in range(link_index + 1, next_link):
        value = plain_line(lines[index]).replace("\u00a0", " ")
        if not re.fullmatch(re.escape(short_code) + r"\s*", value, re.I):
            continue
        row_indices = [j for j in range(index + 1, next_link)
                       if line_numbers[j] - line_numbers[index] <= 24]
        row_text = "\n".join(lines[j] for j in row_indices)
        term_match = TERM_RE.search(row_text)
        if not term_match:
            continue
        calls = sorted({match.group(1) for match in CALL_RE.finditer(row_text)})
        for call in (calls or [None]):
            rows.append({
                "term": term_match.group(1),
                "section_call_number": call,
                "course_code_as_listed": value,
                "source_url": source_url,
                "source_scope": "Term and section facts visible in the official public course-page excerpt; no missing section was inferred.",
            })
    return rows


def parse_web_reader_source(source: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    text = source.get("reader_result", "")
    if not text:
        return [], []
    line_numbers, lines = reader_line_chunks(text)
    links: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = COURSE_LINK_RE.search(line.replace("\u00a0", " "))
        if match:
            links.append((index, clean(match.group("code"))))
    records = []
    gaps = []
    for position, (index, code) in enumerate(links):
        title, title_line, combined = card_title(lines, line_numbers, index, code)
        if not title:
            gaps.append({"source_id": source["source_id"], "course_code": code,
                         "reason": "Course code link surfaced without a reliably adjacent title in the saved web-reader excerpt."})
            continue
        next_link = links[position + 1][0] if position + 1 < len(links) else len(lines)
        # Retain only paragraph-like text from this excerpt. Course-card points and headings are not descriptions.
        description_parts = []
        body_start = (combined and (title_line or index))
        if body_start is None:
            body_start = title_line if title_line is not None else index
        last_source_line = line_numbers[body_start]
        for chunk_index in range(body_start + 1, next_link):
            if line_numbers[chunk_index] - last_source_line > 35:
                break
            line = lines[chunk_index]
            value = plain_line(line)
            if value.casefold() == "course number":
                break
            if not value or value.casefold() in BAD_TITLE_LINES or value == title:
                continue
            if re.fullmatch(r"\d+(?:\.\d+)?(?:/\d+)?", value):
                continue
            if re.fullmatch(r"[A-Z]{2,4}\s+\d{4}", value):
                continue
            description_parts.append(value)
            last_source_line = line_numbers[chunk_index]
        excerpt = clean(" ".join(description_parts))[:1800]
        # A search excerpt may omit the paragraph entirely. Keep title/code evidence without manufacturing a description.
        if len(excerpt) < 28 or re.fullmatch(r"(?:[A-Z]{2,4}\s+\d{4}\s*)+", excerpt):
            excerpt = ""
        offerings = term_facts(lines, line_numbers, index, next_link, code, source["url"])
        terms = sorted({item["term"] for item in offerings})
        calls = sorted({item["section_call_number"] for item in offerings if item.get("section_call_number")})
        records.append({
            "university": "Columbia University",
            "school": "School of International and Public Affairs",
            "course_code": code,
            "course_title": clean(title),
            "description": excerpt,
            "description_status": "partial-public-web-reader-excerpt" if excerpt else "title-only-public-web-reader-excerpt",
            "catalog_year": "2026-27",
            "catalog_scope": "SIPA Bulletin concentration curriculum or registration-page excerpt; not a complete SIPA course catalog.",
            "source_id": source["source_id"],
            "source_title": source.get("source_title", "SIPA public course page web-reader excerpt"),
            "source_url": source["url"],
            "source_term_labels_observed": terms,
            "source_section_call_numbers_observed": calls,
            "term_offerings": offerings,
            "capture_method": "public-web-reader Course Number search excerpt; not a complete page capture",
            "page_course_list_complete": False,
        })
    return records, gaps


def journalism_records() -> list[dict[str, Any]]:
    source_url = "https://journalism.columbia.edu/content/cross-registration"
    scope = "Fall 2026 classes explicitly listed as available for cross-registration by Columbia seniors and graduate students from other divisions; not the full Journalism School offering list."
    rows = [
        ("JOURJ6010", "News Editing", "006", "Bill Grueskin", "Wednesdays, 2-5 p.m., beginning Oct. 28",
         "Through a series of drills, assignments, discussions and lectures, we'll go over the core elements of news editing.", 3.0),
        ("JOURJ6010", "Technology & Business Writing", "008", "Angela Moon", "Wednesday, 2-5 p.m., beginning October 28",
         "In our world, everything is shaped by technology and innovation—and lucky for us, that means everything can be a tech story. Students will learn to think and write critically about how artificial intelligence and the broader tech industry are transforming daily life.", 3.0),
        ("JOURJ6010", "Journalistic Issues in Documentary", "011", "June Cross", "Wednesday, 2-5 p.m., beginning Oct. 28",
         "The perennial question facing documentarians, “What is truth?” has never been more apt. Artificial intelligence has transformed production practice, especially for archival material, raising fundamental questions about the evidentiary reliability of documentary images.", 3.0),
        ("JOURJ6010", "Science & Environmental Writing", "016", "Marguerite Holloway", "Wednesday, 6-9 p.m., beginning Oct. 28",
         "Writing compelling science and environment stories—whether about social justice, ecology, or public health—requires an ability to construct narrative out of close observation and deep reporting about complex issues.", 3.0),
        ("JOURJ6030", "Journalism and Society", "001", "Andie Tucher", "Tuesday, 2:10-4 p.m.",
         "An exploration of the central role of journalism in public life. We'll explore its historical roots, social role, and cultural contexts, and consider how it works in a democracy and what happens if it doesn't.", 3.0),
    ]
    output = []
    for code, title, section, instructor, time_text, description, points in rows:
        output.append({
            "university": "Columbia University", "school": "Columbia Journalism School",
            "course_code": code, "course_title": title, "description": description,
            "description_status": "partial-verbatim-official-public-course-description-excerpt",
            "catalog_year": "2026-27", "catalog_scope": scope,
            "source_id": "journalism-fall-2026-cross-registration",
            "source_title": "Columbia Journalism School Fall 2026 Cross-Registration",
            "source_url": source_url, "source_term_labels_observed": ["Fall 2026"],
            "source_section_call_numbers_observed": [], "capture_method": "partial verbatim excerpt from the official public page",
            "page_course_list_complete": True,
            "term_offerings": [{
                "term": "Fall 2026", "section": section, "course_code_as_listed": code,
                "course_title": title, "instructor": instructor, "meeting_time_as_stated": time_text,
                "points": points, "source_url": source_url,
                "source_scope": "cross-registration availability only",
            }],
            "cross_registration_scope": "only available to Columbia seniors and graduate students from other divisions, subject to request and seat availability",
        })
    return output


SUPPLEMENTAL_SIPA = [{
    "university": "Columbia University", "school": "School of International and Public Affairs",
    "course_code": "GAPP IA2250", "course_title": "Intro to Quantitative Analysis for Global Affairs and Public Policy",
    "description": "This course introduces statistical methods for analyzing data in global affairs and public policy. Students learn to summarize and visualize data, understand probability and sampling, and conduct basic statistical inference, including hypothesis testing and regression analysis.",
    "description_status": "captured-from-official-public-registration-page-search-result",
    "catalog_year": "2026-27", "catalog_scope": "SIPA Bulletin public registration page search-result excerpt; not a complete SIPA course catalog.",
    "source_id": "sipa-registration", "source_title": "Student Course Registration | Columbia SIPA",
    "source_url": "https://www.sipa.columbia.edu/sipa-education/bulletin/registration",
    "source_term_labels_observed": ["Spring 2027"], "source_section_call_numbers_observed": ["001/10169"],
    "capture_method": "official public web-reader course entry excerpt", "page_course_list_complete": False,
    "term_offerings": [{"term": "Spring 2027", "section_call_number": "001/10169",
                        "course_code_as_listed": "GAPP 2250", "course_title": "Intro to Quantitative Analysis for Global Affairs and Public Policy",
                        "instructor": "Rumela Sen", "points": 3.0, "enrollment_as_stated": "0/100",
                        "source_url": "https://www.sipa.columbia.edu/sipa-education/bulletin/registration"}],
}]


def load_existing_identity_keys() -> dict[str, list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    for path in BASE_CATALOGS:
        if not path.exists():
            continue
        with lzma.open(path, "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        for course in payload.get("courses", []):
            code = course.get("course_code") or course.get("code")
            title = course.get("course_title") or course.get("title")
            key = course.get("course_key")
            if code and title and key:
                found[identity_key(code, title)].append(key)
    return found


def combine_sources(captures: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    pages = captures.get("sources", [])
    row_occurrences: list[dict[str, Any]] = []
    parse_gaps: list[dict[str, Any]] = []
    parsed_counts = {}
    for page in pages:
        rows, gaps = parse_web_reader_source(page)
        row_occurrences.extend(rows)
        parse_gaps.extend(gaps)
        parsed_counts[page["source_id"]] = {"course_code_links": len(rows) + len(gaps),
                                              "course_rows_with_title": len(rows), "unresolved_course_code_links": len(gaps)}
    row_occurrences.extend(SUPPLEMENTAL_SIPA)
    row_occurrences.extend(journalism_records())

    existing = load_existing_identity_keys()
    grouped: dict[str, dict[str, Any]] = {}
    for occurrence in row_occurrences:
        code, title = clean(occurrence.get("course_code")), clean(occurrence.get("course_title"))
        if not code or not title:
            parse_gaps.append({"source_id": occurrence.get("source_id", "unknown"), "course_code": code,
                               "reason": "Course identity lacks a source-backed code or title."})
            continue
        key = identity_key(code, title)
        row = grouped.get(key)
        if row is None:
            base_matches = sorted(set(existing.get(key, [])))
            if len(base_matches) == 1:
                course_key = base_matches[0]
                identity_match = {"status": "reused-exact-existing-course-key", "candidate_keys": base_matches}
            elif len(base_matches) > 1:
                course_key = f"columbia:public:{slug_code(code)}:{short_hash(key)}"
                identity_match = {"status": "ambiguous-existing-exact-identity-candidates", "candidate_keys": base_matches}
            else:
                school_prefix = "journalism" if occurrence.get("school") == "Columbia Journalism School" else "sipa"
                course_key = f"columbia:{school_prefix}:{slug_code(code)}:{short_hash(key)}"
                identity_match = {"status": "new-public-source-identity", "candidate_keys": []}
            row = {
                "course_key": course_key, "course_record_id": f"COLUMBIA-PUBLIC:{slug_code(code)}:{short_hash(key)}",
                "course_identity_key": f"columbia-course:{slug_code(code)}:{short_hash(key)}",
                "institution": "Columbia University", "university": "Columbia University",
                "school": occurrence.get("school", ""), "course_code": code, "course_title": title,
                "catalog_department": code.split()[0] if code.split() else "",
                "description": occurrence.get("description", ""),
                "description_status": occurrence.get("description_status", "title-only-public-web-reader-excerpt"),
                "catalog_year": "2026-27", "catalog_scope": occurrence.get("catalog_scope", ""),
                "source_academic_years": ["2026-27"],
                "record_scope": "public-school-course-page-entry-with-limited-school-or-term-scope",
                "source_url": occurrence.get("source_url", ""), "source_urls": [],
                "source_records": [], "term_offerings": [], "term_pattern_as_stated": [],
                "term_scope_status": "term-label-observed-in-source-excerpt" if occurrence.get("source_term_labels_observed") else "term-not-observed-in-saved-excerpt",
                "school_inventory_identity_match": identity_match,
                "knowledge_processed": False,
            }
            grouped[key] = row
        if occurrence.get("description") and len(clean(occurrence["description"])) > len(clean(row.get("description"))):
            row["description"] = occurrence["description"]
            row["description_status"] = occurrence.get("description_status", row["description_status"])
        url = occurrence.get("source_url", "")
        if url and url not in row["source_urls"]:
            row["source_urls"].append(url)
        source_record = {
            "source_id": occurrence.get("source_id", ""), "source_title": occurrence.get("source_title", ""),
            "source_url": url, "school_scope": occurrence.get("school", ""),
            "catalog_scope": occurrence.get("catalog_scope", ""),
            "course_code_as_listed": occurrence.get("course_code", ""),
            "course_title_as_listed": occurrence.get("course_title", ""),
            "description_status": occurrence.get("description_status", ""),
            "evidence_excerpt": occurrence.get("description", ""),
            "capture_method": occurrence.get("capture_method", ""),
            "page_course_list_complete": occurrence.get("page_course_list_complete", False),
        }
        if source_record not in row["source_records"]:
            row["source_records"].append(source_record)
        for term in occurrence.get("source_term_labels_observed", []):
            if term not in row["term_pattern_as_stated"]:
                row["term_pattern_as_stated"].append(term)
        if occurrence.get("source_term_labels_observed"):
            row["term_scope_status"] = "term-label-observed-in-source-excerpt"
        for offering in occurrence.get("term_offerings", []):
            item = {"course_key": row["course_key"], **offering}
            marker = (item.get("term"), item.get("section_call_number") or item.get("section"), item.get("source_url"))
            if not any((old.get("term"), old.get("section_call_number") or old.get("section"), old.get("source_url")) == marker
                       for old in row["term_offerings"]):
                row["term_offerings"].append(item)

    courses = sorted(grouped.values(), key=lambda row: row["course_key"])
    for row in courses:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["term_pattern_as_stated"] = sorted(set(row["term_pattern_as_stated"]))
        row["term_offerings"] = sorted(row["term_offerings"], key=lambda item: (item.get("term") or "", item.get("section_call_number") or item.get("section") or "", item.get("source_url") or ""))
    terms = [item for row in courses for item in row["term_offerings"]]
    unique_gaps = {}
    for gap in parse_gaps:
        unique_gaps[(gap.get("source_id"), gap.get("course_code"), gap.get("reason"))] = gap
    parse_gaps = [unique_gaps[key] for key in sorted(unique_gaps)]
    for gap in parse_gaps:
        if gap.get("source_id") == "sipa-registration" and gap.get("course_code") == "GAPP IA2250":
            gap["resolution_note"] = "A separate official SIPA registration-page search result supplied the course title and description; see the supplemental source record."
    return courses, terms, {"parse_gaps": parse_gaps, "reader_page_course_code_counts": parsed_counts,
                            "reader_page_statuses": {page["source_id"]: page["status"] for page in pages}}


def build_inventory(captures: dict[str, Any], checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    courses, terms, details = combine_sources(captures)
    schools = Counter(row["school"] for row in courses)
    description_statuses = Counter(row.get("description_status", "") for row in courses)
    term_counts = Counter(item.get("term", "unspecified") for item in terms)
    payload = {
        "institution": "Columbia University", "catalog_year": "2026-27",
        "catalog_scope": "Additional Columbia public course entries surfaced in the official SIPA Bulletin web reader and the Journalism School Fall 2026 cross-registration page. Partial school and page scopes only; not a complete Columbia or professional-school catalog.",
        "courses": courses, "term_offerings": terms,
    }
    manifest = {
        "institution": "Columbia University", "catalog_year": "2026-27", "checked_on": checked_on,
        "source_capture_file": str(CAPTURE_FILE.relative_to(ROOT)),
        "source_capture_sha256": hashlib.sha256(CAPTURE_FILE.read_bytes()).hexdigest(),
        "total_course_keys": len(courses), "unique_course_keys": len({row["course_key"] for row in courses}),
        "course_identity_counts_by_school_scope": dict(sorted(schools.items())),
        "description_status_counts": dict(sorted(description_statuses.items())),
        "course_source_occurrences": sum(len(row["source_records"]) for row in courses),
        "supplemental_course_records_from_public_page_search_results": len(SUPPLEMENTAL_SIPA),
        "term_offering_rows": len(terms), "term_offering_counts_by_term": dict(sorted(term_counts.items())),
        "sources": [
            {"source_id": "journalism-fall-2026-cross-registration", "school": "Columbia Journalism School",
             "url": "https://journalism.columbia.edu/content/cross-registration", "scope": "Fall 2026 cross-registration entries for Columbia seniors and graduate students from other divisions.",
             "course_identity_rows": sum(row["school"] == "Columbia Journalism School" for row in courses),
             "complete_for_page_course_and_section_list": True,
             "complete_for_full_descriptions": False, "complete_for_school_wide_catalog": False,
             "prior_capture_note": "The earlier direct capture returned HTTP 403; the official public web reader later exposed this cross-registration page. Stored course descriptions here are short verbatim excerpts."},
            {"source_id": "sipa-2026-27-public-web-reader-excerpts", "school": "School of International and Public Affairs",
             "urls": sorted({source["url"] for source in captures.get("sources", [])}),
             "scope": "Course-number snippets from the official 2026-27 SIPA Bulletin concentration pages plus selected registration-page course cards. Captures are excerpts, not full page data.",
             "complete_for_reader_response_capture": True, "complete_for_source_pages": False,
             "complete_for_school_wide_catalog": False,
             "reader_page_course_code_counts": details["reader_page_course_code_counts"],
             "reader_page_statuses": details["reader_page_statuses"]},
        ],
        "scope_completeness": {
            "journalism_fall_2026_cross_registration_page": True,
            "journalism_school_wide_course_catalog": False,
            "sipa_course_number_search_responses_saved": True,
            "sipa_source_pages_complete": False,
            "sipa_school_wide_course_catalog": False,
            "columbia_university_course_catalog": False,
        },
        "other_columbia_school_gaps": [
            {"school": "School of International and Public Affairs", "source_urls": sorted({source["url"] for source in captures.get("sources", [])}),
             "status": "partial-public-reader-excerpts", "evidence": "The captured 2026-27 SIPA bulletin pages expose course-card excerpts for seven concentration areas and selected registration-page entries. The public-reader query returned no Course Number snippets for HRGE; the CEE page timed out once and was not retried. The page excerpts are not a complete school course catalog. The earlier direct capture of the Bulletin shell returned HTTP 403; public web-reader pages were used for the limited excerpts."},
            {"school": "Columbia Law School", "source_url": "https://www.law.columbia.edu/academics/registration-services/course-selection-registration",
             "status": "course-finder shell plus inaccessible schedule downloads", "evidence": "The public course-finder query timed out in the earlier one-shot capture. Fall 2026 and Spring 2027 tentative schedule links redirect through CampusGroups, which the public reader reports inaccessible. No retry or alternate feed used."},
            {"school": "Columbia Business School", "source_url": "https://courses.business.columbia.edu/",
             "status": "source-access-limited", "evidence": "The public catalog frontend returned HTTP 403 in the earlier capture; no retry was made."},
            {"school": "Mailman School of Public Health", "source_url": "https://www.publichealth.columbia.edu/academics/course-directory",
             "status": "UNI-login-required-for-active-course-search", "evidence": "The official directory directs current and active courses to Vergil and states that users must log in with a UNI."},
            {"school": "Columbia School of Social Work", "source_url": "https://socialwork.columbia.edu/content/student-enrollment-and-registration",
             "status": "source-access-limited", "evidence": "The official page points to a current/past CSSW course list; the earlier public capture returned HTTP 403. No retry was made."},
            {"school": "Columbia School of Nursing", "source_url": "https://www.nursing.columbia.edu/academics/courses",
             "status": "course-page-not-year-scoped", "evidence": "Public course descriptions and a 2026-27 core schedule exist, but no complete 2026-27 all-school course catalog was established."},
            {"school": "School of Professional Studies", "source_url": "https://sps.columbia.edu/academics/visiting-students/university-courses",
             "status": "no-separate-public-school-wide-catalog-identified", "evidence": "Official SPS information directs students to the University Directory of Classes; that Registrar source was not used."},
            {"school": "Vagelos College of Physicians and Surgeons / College of Dental Medicine",
             "status": "public-curriculum-pages-not-annual-course-catalogs", "evidence": "Public curriculum and academic calendar pages are available, but a comprehensive 2026-27 course inventory was not found in the saved source set."},
            {"school": "Graduate School of Arts and Sciences / School of the Arts",
             "status": "partial-existing-fas-gs-subject-pages", "evidence": "Some graduate designators appear in College/GS course pages; no separate comprehensive 2026-27 course-description catalog was captured."},
            {"school": "All Columbia schools", "status": "Registrar feeds not used",
             "evidence_source_file": "data/expansion/columbia-engineering-2026-27/manifest.json",
             "evidence": "The prior Engineering source audit records that the Columbia Registrar course-information and textbook open-data feed terms prohibit redistribution without permission. Those feeds were not used for this inventory."},
        ],
        "parse_gaps": details["parse_gaps"],
        "sipa_reader_page_statuses": details["reader_page_statuses"],
        "restricted_registrar_feeds_used": False, "books_downloaded": False,
        "no_new_direct_registrar_requests": True,
        "scope_note": "Rows represent only course cards recovered from the public-reader excerpts and the complete stated Journalism cross-registration page. A missing course row or term label in these excerpts is not evidence that a course is absent or unscheduled.",
    }
    return payload, manifest


def validate(payload: dict[str, Any], manifest: dict[str, Any], captures: dict[str, Any]) -> None:
    courses = payload.get("courses", [])
    keys = [row.get("course_key") for row in courses]
    if len(keys) != len(set(keys)) or not all(keys):
        raise ValueError("Public Columbia course scope must have unique, non-empty course keys")
    identity_keys = [identity_key(row.get("course_code"), row.get("course_title")) for row in courses]
    if len(identity_keys) != len(set(identity_keys)):
        raise ValueError("Exact normalized course-code/title identities must be merged once")
    for row in courses:
        if not row.get("source_urls") or not row.get("school") or not row.get("catalog_scope"):
            raise ValueError(f"Course row lacks explicit school/source scope: {row.get('course_key')}")
        for source in row.get("source_records", []):
            if not source.get("source_url") or not source.get("source_id"):
                raise ValueError(f"Source evidence incomplete: {row.get('course_key')}")
        for offering in row.get("term_offerings", []):
            if not offering.get("term") or not offering.get("source_url"):
                raise ValueError(f"Term fact lacks a term or source URL: {row.get('course_key')}")
    for row in journalism_records():
        match = next((course for course in courses if course["school"] == "Columbia Journalism School"
                      and course["course_code"] == row["course_code"] and course["course_title"] == row["course_title"]), None)
        if not match or "Fall 2026" not in match.get("term_pattern_as_stated", []):
            raise ValueError(f"Journalism Fall 2026 cross-registration row missing: {row['course_code']} {row['course_title']}")
    if manifest.get("scope_completeness", {}).get("columbia_university_course_catalog") is not False:
        raise ValueError("Partial professional-school sources must not be labeled a complete Columbia catalog")
    if len(courses) != manifest.get("total_course_keys"):
        raise ValueError("Manifest course identity count does not match")


def write_snapshot(out_dir: Path, captures: dict[str, Any], payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for filename, value, collection, rows in (
        ("columbia-public-school-courses.json.xz", {k: v for k, v in payload.items() if k != "term_offerings"}, "courses", payload["courses"]),
        ("columbia-public-school-term-offerings.json.xz", {"institution": payload["institution"], "catalog_year": payload["catalog_year"], "term_offerings": payload["term_offerings"]}, "term-offerings", payload["term_offerings"]),
        ("web-reader-excerpts.json.xz", captures, "source-captures", captures.get("sources", [])),
    ):
        compressed = lzma.compress((json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), preset=6)
        (out_dir / filename).write_bytes(compressed)
        outputs.append({"file": filename, "collection": collection, "records": len(rows),
                        "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()})
    manifest["files"] = outputs
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=CAPTURE_FILE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--checked-on", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        captures = json.loads(args.captures.read_text(encoding="utf-8"))
        payload, manifest = build_inventory(captures, args.checked_on)
        validate(payload, manifest, captures)
        write_snapshot(args.out, captures, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as error:
        parser.exit(1, f"ERROR: {error}\n")
    print(f"Saved {len(payload['courses'])} Columbia professional-school course identities and {len(payload['term_offerings'])} term rows to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
