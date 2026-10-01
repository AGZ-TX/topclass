#!/usr/bin/env python3
"""Build an additive, source-cited Columbia course-materials evidence ledger.

This pass uses saved official captures and catalog identities only. It does not
query Columbia's restricted Registrar feeds, download materials, or infer
materials from course titles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CAPTURE_FILE = ROOT / "data/expansion/columbia-course-materials-source-captures-2026-27/public-material-source-captures.json"
OTHER_MATERIALS = ROOT / "data/expansion/columbia-other-schools-materials-2026-27/columbia-other-schools-materials.json.xz"
OTHER_CATALOG = ROOT / "data/expansion/columbia-other-schools-catalog-2026-27/columbia-other-schools.json.xz"
PUBLIC_SCHOOL_COURSES = ROOT / "data/expansion/columbia-public-school-course-catalog-2026-27/columbia-public-school-courses.json.xz"
PUBLIC_SCHOOL_CAPTURES = ROOT / "data/expansion/columbia-public-school-course-captures-2026-27/web-reader-excerpts.json"
OUT = ROOT / "data/expansion/columbia-supplemental-materials-2026-27"
CHECKED_ON = "2026-09-28"

STATUS_VALUES = {
    "found", "searched-no-public-material", "searched-no-book-evidence",
    "source-access-limited", "ambiguous", "not-researched",
}


def clean(value: Any) -> str:
    return " ".join(str(value or "").replace("\xa0", " ").replace("\u200b", "").split())


def normalized(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean(value).casefold()).strip()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_xz(path: Path) -> dict[str, Any]:
    return json.loads(lzma.decompress(path.read_bytes()))


def reader_chunks(text: str) -> list[str]:
    chunks = []
    for raw in text.splitlines():
        markers = list(re.finditer(r"(?<!\S)L\d+(?:@P\d+(?:-\d+)?)?:\s*", raw))
        if not markers:
            if clean(raw):
                chunks.append(raw)
            continue
        for index, marker in enumerate(markers):
            end = markers[index + 1].start() if index + 1 < len(markers) else len(raw)
            chunks.append(raw[marker.start():end].strip())
    return chunks


def load_saved_inputs() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    fas_rows = read_xz(OTHER_MATERIALS)["courses"]
    other_catalog_rows = read_xz(OTHER_CATALOG)["courses"]
    public_rows = read_xz(PUBLIC_SCHOOL_COURSES)["courses"]
    courses = {row["course_key"]: row for row in [*fas_rows, *public_rows]}
    sources = json.loads(CAPTURE_FILE.read_text())
    public_captures = json.loads(PUBLIC_SCHOOL_CAPTURES.read_text())
    source_by_id = {item["source_id"]: item for item in sources["sources"]}
    public_source_by_id = {item["source_id"]: item for item in public_captures["sources"]}
    source_by_id.update(public_source_by_id)
    other_catalog_by_key = {row["course_key"]: row for row in other_catalog_rows}
    return courses, source_by_id, sources, public_captures, other_catalog_by_key


def short_source_line(source: dict[str, Any], needle: str, location_hint: str = "") -> tuple[str, str]:
    """Return exact captured line text and the reader line/page location."""
    text = source.get("reader_excerpt") or source.get("reader_result") or ""
    wanted = normalized(needle)
    if not wanted:
        return "", "No matching text in saved capture"
    lines = reader_chunks(text)
    for index, line in enumerate(lines):
        context = clean(" ".join(lines[index:index + 3]))
        context_norm = normalized(context)
        if f" {wanted} " not in f" {context_norm} ":
            continue
        location = ""
        marker = re.match(r"(L\d+(?:@P\d+(?:-\d+)?)?):", line)
        if marker:
            location = marker.group(1)
        # PDF references sometimes break a title/citation across adjacent lines.
        excerpt = clean(" ".join(lines[index:index + 3]))
        excerpt = re.sub(r"\ue200cite\ue202[^\ue201]+\ue201", "", excerpt)
        return excerpt[:700], location or "Captured official source text"
    requested_lines = [int(value) for value in re.findall(r"\bL(\d+)\b", location_hint)]
    if requested_lines:
        start, end = min(requested_lines), max(requested_lines)
        selected = []
        for line in lines:
            marker = re.match(r"L(\d+)(?:@P\d+(?:-\d+)?)?:", line)
            if marker and start <= int(marker.group(1)) <= end:
                selected.append(line)
        if selected:
            excerpt = clean(" ".join(selected))
            excerpt = re.sub(r"\ue200cite\ue202[^\ue201]+\ue201", "", excerpt)
            return excerpt[:1000], location_hint
    return "", "No matching text in saved capture"


def identity_key(title: str, author: str = "", edition: str = "", isbn: str = "") -> str:
    # Candidate key only: an ISBN is strong bibliographic evidence; otherwise
    # preserve exact title/author/edition components without asserting identity.
    basis = "\0".join((normalized(title), normalized(author), normalized(edition), clean(isbn).casefold()))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:20]


class LedgerBuilder:
    def __init__(self, courses: dict[str, dict[str, Any]], sources: dict[str, dict[str, Any]]):
        self.courses = courses
        self.sources = sources
        self.rows: dict[str, dict[str, Any]] = {}

    def row(self, course_key: str, *, status: str, source_ids: list[str], note: str,
            generic_mentions: list[dict[str, Any]] | None = None, gaps: list[str] | None = None) -> dict[str, Any]:
        course = self.courses[course_key]
        row = self.rows.get(course_key)
        if row is None:
            code = course.get("course_code") or ""
            title = course.get("course_title") or ""
            school = course.get("school") or course.get("school_scope") or ""
            terms = course.get("source_term_labels_observed") or course.get("term_offerings") or []
            if isinstance(terms, str):
                terms = [terms]
            terms = [item.get("term") or item.get("term_name") or "" if isinstance(item, dict) else item
                     for item in terms]
            source_urls = course.get("source_urls") or [
                course.get("source_url") or course.get("catalog_description_source_url") or ""
            ]
            row = {
                "course_key": course_key,
                "course_record_id": course.get("course_record_id"),
                "institution": "Columbia University",
                "school_scope": school,
                "course_code": code,
                "course_title": title,
                "catalog_year": course.get("catalog_year") or "2026-27",
                "offering_terms_observed": sorted(set(terms)),
                "course_source_urls": sorted({url for url in source_urls if url}),
                "description_status": course.get("description_status") or course.get("catalog_description_material_check_status"),
                "description_excerpt": clean(course.get("description") or ""),
                "status": status,
                "materials": [],
                "generic_material_mentions": [],
                "source_checks": [],
                "gaps": [],
                "checked_on": CHECKED_ON,
                "knowledge_processed": False,
            }
            self.rows[course_key] = row
        else:
            # A course may have more than one official source/status. Keep the
            # strongest material evidence while retaining each source check.
            if row["status"] != "found" and status == "found":
                row["status"] = status
            elif row["status"] == "not-researched" and status in {"source-access-limited", "searched-no-book-evidence", "searched-no-public-material"}:
                row["status"] = status

        for source_id in source_ids:
            source = self.sources.get(source_id)
            if source is None:
                raise KeyError(f"Missing saved source capture {source_id}")
            url = source.get("source_url") or source.get("url") or ""
            source_status = source.get("status") or "saved-public-excerpt"
            check = {
                "source_id": source_id,
                "source_title": source.get("source_title") or source.get("title") or source_id,
                "source_url": url,
                "source_status": source_status,
                "scope": source.get("scope") or "Official public course-page excerpt; only the captured text was reviewed.",
                "checked_on": source.get("checked_on") or CHECKED_ON,
            }
            if check not in row["source_checks"]:
                row["source_checks"].append(check)
        if generic_mentions:
            for mention in generic_mentions:
                if mention not in row["generic_material_mentions"]:
                    row["generic_material_mentions"].append(mention)
        if gaps:
            for gap in gaps:
                if gap not in row["gaps"]:
                    row["gaps"].append(gap)
        if note and note not in row["gaps"]:
            row["gaps"].append(note)
        return row

    def add(self, course_key: str, source_id: str, title: str, *, role: str,
            kind: str = "book or learning resource", author: str = "", publisher: str = "",
            year: str = "", edition: str = "", isbn: str = "", material_url: str = "",
            location: str = "", needle: str = "", recurrence_eligible: bool = True,
            source_term: str = "", title_scope: str = "", exact_role: str = "") -> None:
        if course_key not in self.courses:
            raise KeyError(f"Course key is absent from saved Columbia inventories: {course_key}")
        source = self.sources[source_id]
        source_url = source.get("source_url") or source.get("url") or ""
        evidence, reader_location = short_source_line(source, needle or title, location)
        resource = {
            "material_identity_key": identity_key(title, author, edition, isbn),
            "identity_basis": "Exact source title plus only the author/edition/ISBN details present in the cited source; candidate identity is not externally verified.",
            "bibliographic_identity_confirmed": bool(isbn),
            "exact_source_title": title,
            "resource_type": kind,
            "author_or_editor": author or None,
            "publication_year": year or None,
            "edition": edition or None,
            "isbn": isbn or None,
            "publisher": publisher if kind in {"book", "textbook", "report"} else None,
            "publication_or_venue": publisher or None,
            "citation": "; ".join(part for part in (author, title, publisher, year, edition, ("ISBN " + isbn) if isbn else "") if part),
            "citation_as_listed": evidence,
            "assignment_role": role,
            "assigned_or_suggested": exact_role or role,
            "term_scope": source_term or "Undated source; current adoption unverified.",
            "source_academic_term": source_term.split(" syllabus")[0] if source_term.startswith(("Spring ", "Fall ")) else ("Undated" if source_term else None),
            "title_scope_note": title_scope or None,
            "source_id": source_id,
            "source_title": source.get("source_title") or source_id,
            "source_url": source_url,
            "material_url": material_url or None,
            "evidence_excerpt": evidence,
            "evidence_location": location or reader_location,
            "evidence_scope": "Official-source capture; the evidence states only the recorded list entry and role. No book contents were downloaded or processed.",
            "recurrence_eligible": bool(recurrence_eligible),
            "checked_on": source.get("checked_on") or CHECKED_ON,
        }
        row = self.row(course_key, status="found", source_ids=[source_id], note="Named material recorded only where the captured official source provides a title and course connection.")
        # Merge repeated mentions of the exact title in one course, while keeping
        # their separate evidence locations and roles. This is not cross-course
        # bibliographic deduplication.
        key = (normalized(title), normalized(author), normalized(edition), clean(isbn).casefold())
        previous = next((item for item in row["materials"] if item.get("_merge_key") == key), None)
        if previous is None:
            same_title = [item for item in row["materials"]
                          if normalized(item["exact_source_title"]) == key[0]
                          and (not item.get("author_or_editor") or not author
                               or normalized(item.get("author_or_editor")) == key[1])
                          and (not item.get("edition") or not edition
                               or normalized(item.get("edition")) == key[2])
                          and (not item.get("isbn") or not isbn
                               or clean(item.get("isbn")).casefold() == key[3])]
            if len(same_title) == 1:
                previous = same_title[0]
        if previous is None:
            resource["supporting_evidence"] = [{
                "source_url": source_url,
                "source_title": resource["source_title"],
                "evidence_location": resource["evidence_location"],
                "evidence_excerpt": resource["evidence_excerpt"],
                "assignment_role": role,
            }]
            resource["_merge_key"] = key
            row["materials"].append(resource)
        else:
            previous["_merge_key"] = key
            if not previous.get("author_or_editor") and author:
                previous["author_or_editor"] = author
            if not previous.get("publisher") and publisher:
                previous["publisher"] = publisher
            if not previous.get("publication_year") and year:
                previous["publication_year"] = year
            if not previous.get("edition") and edition:
                previous["edition"] = edition
            if not previous.get("isbn") and isbn:
                previous["isbn"] = isbn
            previous["citation"] = "; ".join(part for part in (
                previous.get("author_or_editor") or "", previous["exact_source_title"],
                previous.get("publication_or_venue") or "", previous.get("publication_year") or "",
                previous.get("edition") or "", ("ISBN " + previous["isbn"]) if previous.get("isbn") else ""
            ) if part)
            previous["material_identity_key"] = identity_key(
                previous["exact_source_title"], previous.get("author_or_editor") or "",
                previous.get("edition") or "", previous.get("isbn") or "")
            if not previous.get("bibliographic_identity_confirmed") and isbn:
                previous["bibliographic_identity_confirmed"] = True
            evidence_record = {
                "source_url": source_url,
                "source_title": resource["source_title"],
                "evidence_location": resource["evidence_location"],
                "evidence_excerpt": resource["evidence_excerpt"],
                "assignment_role": role,
            }
            if evidence_record not in previous["supporting_evidence"]:
                previous["supporting_evidence"].append(evidence_record)
            if role not in previous.get("additional_assignment_roles", []):
                previous.setdefault("additional_assignment_roles", []).append(role)
            previous["recurrence_eligible"] = previous["recurrence_eligible"] or resource["recurrence_eligible"]

    def mention(self, course_key: str, source_id: str, text: str, *, role: str,
                location: str = "", needle: str = "", recurrence_eligible: bool = False) -> None:
        source = self.sources[source_id]
        evidence, reader_location = short_source_line(source, needle or text, location)
        row = self.row(course_key, status="searched-no-book-evidence", source_ids=[source_id],
                       note="A generic material statement is retained separately; no specific title was inferred.")
        item = {
            "type": "generic course-material statement",
            "statement": text,
            "assignment_role": role,
            "source_id": source_id,
            "source_url": source.get("source_url") or source.get("url"),
            "evidence_excerpt": evidence,
            "evidence_location": location or reader_location,
            "recurrence_eligible": bool(recurrence_eligible),
            "checked_on": source.get("checked_on") or CHECKED_ON,
        }
        if item not in row["generic_material_mentions"]:
            row["generic_material_mentions"].append(item)

    def outcome(self, course_key: str, *, status: str, source_ids: list[str], note: str,
                gaps: list[str] | None = None, mention: dict[str, Any] | None = None) -> None:
        if status not in STATUS_VALUES:
            raise ValueError(status)
        generic = [mention] if mention else []
        self.row(course_key, status=status, source_ids=source_ids, note=note,
                 generic_mentions=generic, gaps=gaps)


def build_supplemental_sources(existing: dict[str, Any], public_captures: dict[str, Any],
                               other_catalog_by_key: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Capture the new official source-page scope and access-path evidence."""
    sources = list(existing["sources"])
    sources.extend({
        "source_id": item["source_id"],
        "source_url": item.get("url"),
        "source_title": item.get("source_title") or item["source_id"],
        "status": item.get("status"),
        "checked_on": public_captures.get("checked_on") or CHECKED_ON,
        "scope": "Source excerpt is retained in data/expansion/columbia-public-school-course-captures-2026-27/web-reader-excerpts.json.",
        "capture_file": "data/expansion/columbia-public-school-course-captures-2026-27/web-reader-excerpts.json",
    } for item in public_captures.get("sources", []))
    sources.extend([
        {
            "source_id": "sipa-course-materials-channel",
            "source_url": "https://www.sipa.columbia.edu/sipa-education/courses",
            "source_title": "Courses | Columbia SIPA",
            "status": "public-page-capture",
            "checked_on": CHECKED_ON,
            "reader_excerpt": "L203: Vergil lists registration details, syllabus, and textbook information. L205: SIPA syllabi can be accessed through Vergil before registration; enrolled students use CourseWorks. L206: Previous syllabus archive links to CourseWorks.",
            "scope": "Official SIPA page describing the course-material access channels; this page is not itself a course-specific reading list.",
        },
        {
            "source_id": "fas-laboratory-safety-page",
            "source_url": "https://biology.columbia.edu/content/laboratory-safety",
            "source_title": "Laboratory Safety | Biology",
            "status": "public-page-capture",
            "checked_on": CHECKED_ON,
            "reader_excerpt": "L24-L26: Manuals on laboratory safety: Health and Safety Manual; Laboratory Safety. L30-L32: Laboratory Chemical Safety Summaries from HHMI and EPA Chemical Substances Fact Sheets.",
            "scope": "Official Biology page linked from BIOL UN2600; its items are generic safety resources and are not individually selected by the course page.",
        },
    ])
    biol_3050 = other_catalog_by_key["columbia:fas:BIOL UN3050:c7ff52b603b7"]
    site_marker = "Examples of past projects can be found on the course website:"
    marker_index = biol_3050["description"].find(site_marker)
    excerpt = biol_3050["description"][marker_index:] if marker_index >= 0 else biol_3050["description"]
    sources.append({
        "source_id": "fas-biol-un3050-catalog-description",
        "source_url": biol_3050["source_url"],
        "source_title": "Columbia 2026-27 Bulletin course description: BIOL UN3050",
        "status": "saved-official-catalog-description",
        "checked_on": "2026-09-27",
        "reader_excerpt": excerpt,
        "scope": "Saved official 2026-27 catalog text; the course-site URL explicitly states a cunix login is required.",
        "evidence_location": "Biological Sciences Bulletin, BIOL UN3050 course description",
    })
    return {
        "institution": "Columbia University",
        "checked_on": CHECKED_ON,
        "capture_method": "Saved official reader excerpts, prior source-access outcomes, and two additional public official page excerpts. No Registrar feed payload was accessed or retained.",
        "sources": sources,
        "source_access_gaps": [
            {
                "source_id": "columbia-bookstore-course-search",
                "source_url": "https://columbia.bncollege.com/",
                "status": "blocked-by-robots",
                "note": "The public web reader rejected the official bookstore domain by robots.txt; no alternate route was used.",
            },
            {
                "source_id": "sipa-current-and-archived-syllabi",
                "source_url": "https://www.sipa.columbia.edu/sipa-education/courses",
                "status": "current-syllabus-not-researched; archive-CAS-redirect",
                "note": "SIPA states current syllabi are available through Vergil and prior syllabi through CourseWorks. The prior-syllabus archive was previously followed to CAS login; no retry was made. Individual SIPA syllabi were not retrieved in this pass.",
            },
            {
                "source_id": "columbia-courseworks-textbooks-by-course",
                "source_url": "https://courseworks.columbia.edu/txtbooks_faq.html",
                "status": "course-specific-textbook-links-not-researched",
                "note": "The official FAQ says per-course textbook information is linked from the Directory of Classes and does not require login, but the saved public captures did not include individual course links. No course-specific entry was invented or queried through a private channel.",
            },
            {
                "source_id": "columbia-registrar-textbook-feed",
                "source_url": "https://opendataservice.columbia.edu/textbooks",
                "status": "not-accessed-redistribution-restricted",
                "note": "The published feed terms prohibit modification or redistribution. No feed payload was accessed or retained.",
            },
            {
                "source_id": "gsapp-plan6923-syllabus",
                "source_url": "https://d37vpt3xizf75m.cloudfront.net/api/file/eD17YhzRxattvCKGqAoA?&fit=max",
                "status": "reader-error-no-retry",
                "note": "The official Fall 2026 course list linked the syllabus; the one saved reader open returned an internal error. No retry was made.",
            },
            {
                "source_id": "gsapp-plan6928-syllabus",
                "source_url": "https://d37vpt3xizf75m.cloudfront.net/api/file/HFrHQD61S5SErJGwv3ch?&fit=max",
                "status": "reader-error-no-retry",
                "note": "The official Fall 2026 course list linked the syllabus; the one saved reader open returned an internal error. No retry was made.",
            },
        ],
    }


def source_item(builder: LedgerBuilder, course_key: str, source_id: str, title: str, role: str,
                *, kind: str = "book or learning resource", author: str = "", publisher: str = "",
                year: str = "", edition: str = "", isbn: str = "", material_url: str = "",
                location: str = "", needle: str = "", eligible: bool = True, term: str = "",
                note: str = "", exact_role: str = "") -> None:
    builder.add(course_key, source_id, title, role=role, kind=kind, author=author, publisher=publisher,
                year=year, edition=edition, isbn=isbn, material_url=material_url,
                location=location, needle=needle or title, recurrence_eligible=eligible,
                source_term=term, title_scope=note, exact_role=exact_role)


def build_ledger() -> tuple[dict[str, Any], dict[str, Any]]:
    courses, sources, existing_captures, public_captures, other_catalog_by_key = load_saved_inputs()
    captured_sources = build_supplemental_sources(existing_captures, public_captures, other_catalog_by_key)
    source_map = {item["source_id"]: item for item in captured_sources["sources"]}
    # The new Journalism/SIPA source capture is retained separately by the
    # public-school catalog; source IDs identify the precise source snippets.
    builder = LedgerBuilder(courses, source_map)

    # Current Biological Sciences material connected from the independent-research page.
    course = "columbia:fas:BIOL UN2600:f205193172a4"
    builder.outcome(course, status="found", source_ids=["fas-biol-un2600", "fas-laboratory-safety-page"],
                    note="The course page says it is a good idea to read one of the linked online laboratory-safety manuals; the page lists several resources but does not select one as required.")
    safety = [
        ("Health and Safety Manual", "Columbia University", "manual"),
        ("Laboratory Safety", "Columbia University", "manual"),
        ("Laboratory Chemical Safety Summaries", "Howard Hughes Medical Institute", "chemical-safety reference"),
        ("EPA Chemical Substances Fact Sheets", "U.S. Environmental Protection Agency", "chemical-safety reference"),
    ]
    for title, author, kind in safety:
        source_item(builder, course, "fas-laboratory-safety-page", title,
                    "One of the online laboratory-safety manuals is suggested by the course page; this specific item is listed on the linked Biology safety page, but the course does not specify which manual.",
                    kind=kind, author=author, location="Laboratory Safety page, lines 24-32",
                    needle=title, eligible=False, term="Current linked safety page; individual resource selection by BIOL UN2600 is not stated.")
    builder.mention(course, "fas-biol-un2600", "read through one of the on-line manuals of laboratory safety",
                    role="General suggestion; it does not identify a specific manual.", location="L50-L51", needle="manuals of laboratory safety")

    # Historic Spring 2022 BIOL UN3005 syllabus: keep its year and role explicit.
    course = "columbia:fas:BIOL UN3005:b37e471ed125"
    term = "Spring 2022 syllabus; current 2026-27 adoption unverified."
    builder.outcome(course, status="found", source_ids=["fas-biol-un3005-spring-2022-syllabus"],
                    note="The saved public syllabus is for Spring 2022 and is not evidence of current-term adoption.")
    source_item(builder, course, "fas-biol-un3005-spring-2022-syllabus", "Lectures in Neuroscience",
                "Required course text; students were expected to read corresponding chapters for each lecture.",
                kind="book", author="Yuste", publisher="Columbia University Press", year="in press in Spring 2022",
                location="Syllabus p.1, lines 24-26", needle="TEXT 1 (Required)", eligible=True, term=term)
    source_item(builder, course, "fas-biol-un3005-spring-2022-syllabus", "Neuroscience",
                "Recommended course text; syllabus encourages corresponding chapters for each lecture.",
                kind="textbook", author="Purves et al.", publisher="Oxford University Press", year="2018",
                edition="6th edition", isbn="9781605353807",
                material_url="https://global.oup.com/ushe/product/neuroscience-9781605353807?q=purves&lang=en&cc=us",
                location="Syllabus p.1, lines 27-35", needle="TEXT 2 (Recommended)", eligible=True, term=term)
    source_item(builder, course, "fas-biol-un3005-spring-2022-syllabus", "Principles of Neural Science",
                "Recommended course text; syllabus describes it as a reference for in-depth study of selected topics.",
                kind="textbook", author="Kandel et al.", publisher="McGraw Hill", year="2021",
                edition="6th edition", isbn="9781259642234",
                material_url="https://www.bookculture.com/book/9781259642234",
                location="Syllabus p.1, lines 36-41", needle="TEXT 3 (Recommended)", eligible=True, term=term)
    papers = [
        ("Regulation of synaptic efficacy by coincidence of postsynaptic APs and EPSPs", "Markram H.; Lubke J.; Frotscher M.; Sakmann B.", "1997", "Science 275:213-215", "https://science.sciencemag.org/content/275/5297/213/tab-pdf", "L144-L147"),
        ("Computing with neural circuits: a model", "Hopfield JJ; Tank DW", "1986", "Science 233:625-633", "https://science.sciencemag.org/content/233/4764/625.long", "L148-L150"),
        ("Comparison of the effects of unilateral and bilateral eye closure on cortical unit responses in kittens", "Wiesel TN; Hubel DH", "1965", "Journal of Neurophysiology 28(6):1029-1040", "https://www.physiology.org/doi/abs/10.1152/jn.1965.28.6.1029", "L151-L154"),
        ("Energy at the threshold of vision", "Hecht S; Shlaer S; Pirenne MH", "1941", "Science 93(2425):585-587", "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC2142545/pdf/819.pdf", "L156-L159"),
        ("A novel multigene family may encode odorant receptors: A molecular basis for odor recognition", "Linda Buck; Richard Axel", "1991", "Cell 65(1):175-187", "https://www.sciencedirect.com/science/article/pii/009286749190418X?via%3Dihub", "L160-L163"),
        ("Modality and topographic properties of single neurons of cat's somatic sensory cortex", "Mountcastle", "1957", "Journal of Neurophysiology 20(4):408-434", "https://www.physiology.org/doi/abs/10.1152/jn.1957.20.4.408", "L164-L167"),
        ("Midbrain circuits that set locomotor speed and gait selection", "Caggiano V.; Leiras R.; Goñi-Erro H. et al.", "2018", "Nature 553:455-460", "https://www.nature.com/articles/nature25448.pdf", "L169-L172"),
        ("Dopamine neurons report an error in the temporal prediction of reward during learning", "Hollerman J.; Schultz W.", "1998", "Nature Neuroscience 1:304-309; DOI 10.1038/1124", "https://www.nature.com/articles/nn0898_304.pdf", "L173-L176"),
        ("Optogenetic stimulation of a hippocampal engram activates fear memory recall", "Liu X.; Ramirez S.; Pang P. et al.", "2012", "Nature 484:381-385; DOI 10.1038/nature11028", "https://www.nature.com/articles/nature11028", "L177-L180"),
        ("Sleep drives metabolite clearance from the adult brain", "Xie L. et al.", "2013", "Science 342(6156):373-377", "https://www.science.org/doi/10.1126/science.1241224", "L181-L185"),
    ]
    for title, author, year, citation, url, loc in papers:
        source_item(builder, course, "fas-biol-un3005-spring-2022-syllabus", title,
                    "Assigned primary-literature paper for a named Spring 2022 recitation week; students presented and discussed recitation papers.",
                    kind="primary research paper", author=author, year=year, publisher=citation,
                    material_url=url, location=f"Syllabus p.4-5, {loc}", needle=title[:35], eligible=True, term=term)

    # BIOL UN3050 target is inaccessible by its own 2026-27 catalog statement.
    course = "columbia:fas:BIOL UN3050:c7ff52b603b7"
    builder.outcome(course, status="source-access-limited", source_ids=["fas-biol-un3050-catalog-description"],
                    note="The official 2026-27 catalog description for BIOL UN3050 says its example-project course site requires a cunix login; no attempt was made to bypass that access requirement.",
                    gaps=["No named books or course readings were available in the saved catalog evidence; the linked example-project site is login-protected."])

    # BIOT GU4180 course site is explicitly recommended, but its vintage/current status is unknown.
    course = "columbia:fas:BIOT GU4180:40ae34965c44"
    undated = "Undated instructor-maintained BIOT 4180 course site; 2026-27 adoption is unverified."
    builder.outcome(course, status="found", source_ids=["fas-biot-gu4180-books-and-resources", "fas-biot-gu4180-additional-reading", "fas-biot-gu4180-resources-and-links"],
                    note="The instructor-maintained course website lists resources, but carries no academic-year label; listed items are not evidence of current 2026-27 adoption.")
    books = [
        ("Beyond Borders: Ernst & Young Biotechnology Report", "Ernst & Young", "report", "2017", "L14-L16", "Beyond Borders"),
        ("The Pharmagellan Guide to Biotech Forecasting and Valuation", "Frank S. David", "book", "2017", "L17", "The Pharmagellan Guide"),
        ("Hood: Trailblazer of the Genomics Age", "Luke Timmerman", "book", "2016", "L18", "Hood: Trailblazer"),
        ("The Antidote: Inside The World of New Pharma", "Barry Werth", "book", "2014", "L19", "The Antidote"),
        ("Zen in the Martial Arts", "Joe Hyams", "book", "1979", "L21-L22", "Zen in the Martial Arts"),
        ("Harry Belten and the Mendelssohn Violin Concerto", "Barry Targan", "book/story collection", "1975", "L23", "Harry Belten"),
        ("On Writing Well", "William Zinsser", "book", "1976", "L24", "On Writing Well"),
    ]
    for title, author, kind, year, loc, needle in books:
        source_item(builder, course, "fas-biot-gu4180-books-and-resources", title,
                    "Recommended resource; page explicitly states the list is not mandatory.", kind=kind,
                    author=author, year=year, location=f"Books and Resources page, {loc}", needle=needle,
                    eligible=True, term=undated, exact_role="Recommended resources (not mandatory).")
    typical_books = [
        ("The Business of Healthcare Innovation", "Lawton Robert Burns", "Cambridge University Press", "2005", "L43-L44"),
        ("The Portable MBA in Entrepreneurship", "William B. Bygrave and Andrew Zacharakis", "Wiley & Sons", "2009", "L46-L47"),
        ("Entrepreneurship", "William B. Bygrave and Andrew Zacharakis", "Wiley", "2010", "L48"),
        ("The $1,000 Genome: The Revolution in DNA Sequencing and the New Era of Personalized Medicine", "Kevin Davies", "Free Press", "2010", "L50"),
        ("From Alchemy to IPO: The Business of Biotechnology", "Cynthia Robbins-Roth", "Basic Books", "2001", "L52"),
        ("Business Plans That Work: A Guide for Small Business", "Jeffrey A. Timmons; Andrew Zacharakis; Stephen Spinelli", "McGraw Hill", "2004", "L54"),
        ("How to Read a Financial Report: Wringing Vital Signs out of the Numbers", "John A. Tracy", "John Wiley & Sons", "2009", "L56"),
        ("The Billion Dollar Molecule: One Company's Quest for the Perfect Drug", "Barry Werth", "Simon & Schuster", "1995", "L58"),
    ]
    for title, author, publisher, year, loc in typical_books:
        source_item(builder, course, "fas-biot-gu4180-books-and-resources", title,
                    "Listed under 'More Typical Books on Entrepreneurship and/or Biotechnology'; assignment status not stated.",
                    kind="book", author=author, publisher=publisher, year=year,
                    location=f"Books and Resources page, {loc}", needle=title[:40], eligible=False, term=undated)
    media = [
        ("Innervisions", "Stevie Wonder", "album", "L28"),
        ("Breaking Away", "", "film", "L30"),
        ("Sun Gonna Shine in my Backdoor Someday Blues", "John Fahey", "song/recording", "L32"),
        ("3rd Symphony", "Ludwig van Beethoven", "musical work", "L33"),
        ("5th Symphony", "Ludwig van Beethoven", "musical work", "L33"),
        ("Amadeus", "", "film", "L34"),
        ("Annie Hall", "", "film", "L35"),
        ("Chariots of Fire", "", "film", "L36"),
        ("Time Out", "Dave Brubeck Quartet", "album", "L37"),
        ("Kind of Blue", "Miles Davis", "album", "L38"),
        ("Highway 61 Revisited", "Bob Dylan", "album", "L39"),
        ("The Wild, the Innocent & the E Street Shuffle", "Bruce Springsteen", "album", "L40"),
        ("Who's Next", "The Who", "album", "L41"),
        ("Obituary of John Fahey", "The New York Times", "article", "L42"),
    ]
    for title, author, kind, loc in media:
        source_item(builder, course, "fas-biot-gu4180-books-and-resources", title,
                    "Named in the instructor's creativity/cultural reference list; the page does not state a required or assigned role.",
                    kind=kind, author=author, location=f"Books and Resources page, {loc}", needle=title[:34],
                    eligible=False, term=undated)

    additional = [
        ("Don’t Be Naïve: 7 Things to Know Before Taking a Biotech Startup Job", "L15"),
        ("Ten Tips for Raising Startup Capital in Biotech", "L16"),
        ("Five Things That Don't Make You an Entrepreneur and Five Things That Do", "L17"),
        ("Do It Yourself Biotech Labs Running into Trouble", "L18"),
        ("Welcome Back, My Ungrammatical Students", "L19"),
        ("The Math Behind Nate Silver's The Signal and The Noise", "L20"),
        ("The Rule of Seven Touches", "L21"),
        ("Case Study: What Went Wrong at Aveo Pharmaceuticals", "L22"),
        ("Why Does Saline Solution Cost So Much?", "L23"),
        ("Why Good Drugs Fail: The Bexxar Story", "L24"),
        ("The People Side of Biotech Deal-Making", "L26"),
        ("How to Save $200 Billion and Cure Hepatitis C", "L27"),
        ("Ranking 98 Companies' Costs Per New Drug Creation", "L28"),
        ("Leveraging the Power of Biotech Incubators", "L29"),
        ("A Biotech Dream in Harlem", "L30"),
        ("Why Medicare is a Crummy Business Partner", "L31"),
        ("Do Clinical Trials Work?", "L32"),
        ("The Zero Person Biotech Company", "L33"),
        ("Hospitals Prescribe Big Data to Track Doctors at Work", "L34"),
        ("What Biopharma Press Releases Don't Say", "L35"),
        ("The $5 Billion Cost of a New Drug", "L36"),
        ("Crowdfunding for biotech", "L37"),
        ("Value investing and Apple Computer", "L38"),
        ("Venture's most difficult round", "L39"),
        ("Sources of Healthcare spending", "L40"),
        ("On regulating marketing to physicians", "L41"),
        ("Pricing for medical services", "L42"),
        ("Wall Street Deal-Making", "L43"),
        ("Do it Yourself Drug Development", "L44"),
        ("Working for a Biotech Start-up", "L45"),
        ("Testing the Waters of Economic Liberty", "L46"),
        ("On Biotech's Future", "L47"),
        ("Revolution in diagnostics", "L49"),
        ("Present Your Business with Six Slides", "L50"),
        ("When Zinc Fingers Miss the Mark", "L51"),
        ("Business Exits in Biotech", "L52"),
        ("Biotech compensation versus Tech compensation", "L53"),
        ("Trends in Equity Funding in Biotech", "L54"),
        ("Mergers and Acquisition in Biotech", "L55"),
        ("Genome Sequencing", "L56"),
        ("Thoughts on Intrinsic Value", "L57"),
        ("Which Countries Publish the Most", "L58"),
        ("Does the FDA hinder innovation?", "L59"),
        ("Backyard Biotech", "L60"),
        ("Inefficiency in the Boston taxi market", "L61"),
        ("Columbia University versus Illumina on DNA patents", "L62"),
        ("4 To-Dos for the 'Someday' Entrepreneur", "L63"),
        ("4 Lessons for Aspiring Entrepreneurs—from the Women Who’ve Been There", "L64"),
        ("Excellent article on different biotech business models", "L65"),
        ("Pizza price wars", "L66"),
        ("Evolution of VF Funding", "L67"),
    ]
    for title, loc in additional:
        student = loc in {"L62", "L63", "L64"}
        source_item(builder, course, "fas-biot-gu4180-additional-reading", title,
                    "Student recommendation listed in the suggested additional-reading page; not an instructor-assigned work." if student else "Listed on the instructor's 'Suggested additional reading' page.",
                    kind="article or web reading", location=f"Additional reading page, {loc}", needle=title[:38],
                    eligible=not student, term=undated,
                    exact_role="Student recommendation; suggestion source is not instructor assignment." if student else "Suggested additional reading.")

    link_resources = [
        ("CDC National Center for Health Statistics", "L16"), ("CIA World Factbook", "L17"),
        ("Country list by population", "L18"), ("Country list by per capita GDP growth rate", "L19"),
        ("Country list by nominal GDP", "L20"), ("Building your pitch deck (from MARS)", "L22"),
        ("Business structures (Wall Street Journal)", "L23"), ("Damodaran Online", "L24"),
        ("The Entrepreneurship Center at Columbia", "L25"),
        ("How to raise venture capital without losing your soul", "L26"), ("The Incidental Economist", "L26"),
        ("Lies that Entrepreneurs Tell VC's (WSJ)", "L27"),
        ("Life Science VC (Bruce Booth, Atlas Ventures): Lean Biotech", "L28"),
        ("Mars discovery district (Toronto)", "L28"), ("Pitching to VC's", "L29"),
        ("The Rise of Backyard Biotech (The Atlantic)", "L29"), ("Six Slides: the Ideal Presentation", "L30"),
        ("VC's are not your friends", "L31"), ("BIO", "L33"), ("Biotech Industry Overview", "L34"),
        ("Genetics Engineering and Biotechnology News", "L35"), ("The Health Care blog", "L36"),
        ("Health Wonk Review", "L37"), ("Healthcare Cost and Utilization Project", "L37"),
        ("Healthcare costs in the US and OECD Countries 2011", "L38"),
        ("In the Pipeline: Derek Lowe's chemistry blog", "L39"), ("In Vivo blog", "L40"),
        ("Life Science Digest", "L40"), ("TheStreet.com biotechnology columnist Adam Feuerstein", "L41"),
        ("WHO World Health Statistics 2011", "L42"), ("WHO World Health Report 2010", "L43"),
        ("Xconomy Life Sciences", "L43"),
    ]
    for title, loc in link_resources:
        source_item(builder, course, "fas-biot-gu4180-resources-and-links", title,
                    "Course resource link; the page does not state an assigned or required role.",
                    kind="resource link", location=f"Resources and links page, {loc}", needle=title[:38],
                    eligible=False, term=undated)

    # GSAPP Fall 2026 syllabi: schedules and citations keep required/possible/optional roles separate.
    course = "columbia:gsapp:ARCH4441:3f3a15a6dfff"
    term = "Fall 2026 syllabus; current offering-specific evidence."
    builder.outcome(course, status="found", source_ids=["gsapp-arch4441-fall-2026-syllabus"],
                    note="The Fall 2026 syllabus distinguishes scheduled readings from a partial bibliography that may supply excerpts; optional additional references are separately labeled.")
    bibliography = [
        ("On Designing", "Annie Albers", "Wesleyan University Press", "1943", "L274"),
        ("The Honor Code: How Moral Revolutions Happen", "Kwame Anthony Appiah", "W. W. Norton & Co.", "2010", "L275"),
        ("Memory's Execution: (Dis)placing the Dissident Body", "Bernard J. Armada", "Memory's Execution", "2010", "L276"),
        ("What is the Measure of Nothingness", "Karen Barad", "dOCUMENTA 13 / No. 099", "2012", "L277"),
        ("On Dying Ecologically in the Anthropocene", "Joshua T. Barnett", "The Ecological Citizen 2:23-29", "2018", "L278"),
        ("Religion for Atheists: A Non-Believer's Guide to the Uses of Religion", "Alain de Botton", "Vintage International", "2012", "L279"),
        ("Places of Public Memory: The Rhetoric of Museums and Memorials", "Greg Dickinson et al., editors", "University of Alabama Press", "2010", "L281"),
        ("Building on Burial Ground", "Keith Eggner", "PLACES Journal", "2010", "L283"),
        ("Sacred Civics: Building Seven Generation Cities", "Jayne Engle et al.", "Routledge", "2022", "L284"),
        ("Passed On: African American Mourning Stories", "Karla F. C. Holloway", "Duke University Press", "2002", "L285"),
        ("The Dialectics of Death in the Civilian Era: Hans van Houwelingen's Sluipweg", "Mark Jarzombek", "Future Anterior 8:12-19", "2011", "L286"),
        ("A covenant among generations: Keeping trust in the republic and the law", "Bruce Jennings; C. M. Hammack-Aviran", "The Future of the Corpse, pp.198-225; Praeger", "2021", "L288"),
        ("Making Light of Death: At Columbia's DeathLab, the search for a cleaner, smarter alternative to burial is a deeply serious matter", "Eric Kester", "Columbia Magazine", "Spring 2015", "L291"),
        ("Bright Dead Things", "Ada Limón", "Milkweed", "2015", "L293"),
        ("The Hurting Kind", "Ada Limón", "Milkweed", "2022", "L293"),
        ("The Work of the Dead", "Thomas W. Laqueur", "Princeton University Press", "2015", "L294"),
        ("Grave", "Allison C. Meier", "Object Lessons; Bloomberg", "2023", "L295"),
        ("An Urban System of Death", "Allison C. Meier", "Urban Omnibus", "2019", "L296"),
        ("The Five Invitations: Discovering What Death Can Teach Us About Living Fully", "Frank Ostaseski", "", "2017", "L297"),
        ("The Future of the Corpse: Changing Ecologies of Death and Disposition", "Karla Rothstein and Christina Staudt, editors", "ABC-Clio / Praeger", "2021", "L298"),
        ("The New Civic-Sacred: Designing for Life and Death in the Modern Metropolis", "Karla Rothstein", "MIT Design Issues 34(1):29-41", "2018", "L299"),
        ("Living death: confronting mortality and associated practices of care", "Karla Rothstein and Christina Staudt", "The Architectural Review", "2021", "L301"),
        ("Is the Cemetery Dead?", "David Charles Sloan", "University of Chicago Press", "2018", "L303"),
        ("Do Disappearing Monuments Simply Disappear?: The Counter-Monument in Revision", "T. Stubblefield", "Future Anterior 8(2):1-11", "2011", "L304"),
        ("Living on the Edge: Ecological and Cultural Edges as Sources of Diversity for Social-Ecological Resilience", "Nancy J. Turner et al.", "Human Ecology 31(3)", "2003", "L306"),
    ]
    for title, author, publisher, year, loc in bibliography:
        source_item(builder, course, "gsapp-arch4441-fall-2026-syllabus", title,
                    "Possible excerpt in required weekly readings; syllabus says readings may include items from this partial bibliography, so individual assignment is not confirmed.",
                    kind="book chapter, article, or poem", author=author, publisher=publisher, year=year,
                    location=f"Fall 2026 syllabus p.6-7, {loc}", needle=title[:38], eligible=False,
                    term=term, exact_role="Partial bibliography; possible excerpt for required weekly readings.")

    schedule = [
        ("Introduction to The Future of the Corpse: Changing Ecologies of Death and Disposition", "Week 1", "L215-L218"),
        ("What is the Measure of Nothingness", "Week 1", "L217"),
        ("On Care", "Week 1", "L218"), ("Living Death", "Week 1", "L218"),
        ("The Dialectics of Death in the Civilian Era", "Week 2", "L219-L223"),
        ("An Urban System of Death", "Week 2", "L221"),
        ("The New Civic-Sacred: Designing for Life and Death in the Modern Metropolis", "Week 2", "L222"),
        ("The Answer to Almost Everything: Death", "Week 2", "L223"),
        ("Building on Burial Ground: Notes on the Functional and Cultural Significance of American Cemeteries", "Week 3", "L224-L230"),
        ("How the US's Black Cemeteries Are Being Made Visible Once More", "Week 3", "L227"),
        ("Burial Rights", "Week 3", "L228"),
        ("The Black Divers Excavating the Transatlantic Slave Trade", "Week 3", "L229"),
        ("Cemetery for Enslaved People Rediscovered at Andrew Jackson's Tennessee Plantation", "Week 3", "L230"),
        ("On Dying Ecologically in the Anthropocene", "Week 4", "L231-L235"),
        ("A Covenant Among Generations: Keeping Trust in the Republic and the Law", "Week 4", "L233"),
        ("New Mortuary Technologies and Memorial Designs", "Week 4", "L234"),
        ("Heading for Extinction: How the Climate and Ecological Emergency Reframes Mortality", "Week 4", "L235"),
        ("Destroying Confederate Monuments Isn't Erasing History—It's Learning from It", "Week 5", "L236-L240"),
        ("Interview: Mourning Is a Political Act Amid the Pandemic and Its Disparities", "Week 5", "L238"),
        ("Do Disappearing Monuments Simply Disappear?: The Counter-Monument in Revision", "Week 5", "L239"),
        ("Survival and Self in Audre Lorde", "Week 5", "L240"),
        ("The Archipelago Conversations: An Excerpt—Interview with Édouard Glissant", "Week 6", "L241-L243"),
        ("Liminality and Experience: Structuring Transitory Situations and Transformative Events", "Week 6", "L243"),
        ("Preface and Lessons and Legacies in The Honor Code: How Moral Revolutions Happen", "Week 7", "L244-L249"),
        ("Select Poems from After", "Week 7", "L247"),
        ("Bright Dead Things", "Week 8", "L250-L253"),
        ("The Hurting Kind", "Week 8", "L250-L253"),
        ("Shimmer in Arts of Living on a Damaged Planet", "Week 8", "L252"),
        ("The Creative Process", "Week 8", "L253"),
    ]
    for title, week, loc in schedule:
        source_item(builder, course, "gsapp-arch4441-fall-2026-syllabus", title,
                    f"Named on the Fall 2026 schedule under SCHEDULE + READINGS ({week}); full bibliographic citation may be absent.",
                    kind="scheduled reading; citation may be incomplete", location=f"Fall 2026 syllabus p.5-6, {loc}",
                    needle=title[:34], eligible=True, term=term,
                    exact_role=f"Listed as a scheduled reading for {week}.")

    extra_references = [
        ("Monument Lab's National Monument Audit", "L309"), ("The Descendents Project", "L310-L311"),
        ("Slaves Wrecks Project", "L312"),
        ("https://atmos.earth/for-black-archaeologists-the-atlantic-ocean-is-an-ancestral-graveyard/", "L313"),
        ("Poetry Unbound", "L315"), ("Native American Graves Protection and Repatriation Act", "L316"),
        ("Racism in US cemeteries", "L317-L318"),
        ("Building on Burial Ground", "L319"), ("Burial Rights", "L320"),
        ("Ground Truth", "L321"), ("Radical Death Studies: Our Mission", "L322-L325"),
        ("The Arc of Oblivion", "L326-L327"), ("The Perimeter Path", "L328-L329"),
        ("Atmos", "L332-L334"), ("On Being w Krista Tippett, and Poetry Unbound", "L335"),
        ("Cemetery Research Group", "L336-L337"),
    ]
    for title, loc in extra_references:
        source_item(builder, course, "gsapp-arch4441-fall-2026-syllabus", title,
                    "Named under Additional References; specific weekly assignment or required role is not stated.",
                    kind="additional reference", location=f"Fall 2026 syllabus p.7-8, {loc}",
                    needle=title[:34], eligible=False, term=term,
                    exact_role="Additional reference; use not specified.")

    course = "columbia:gsapp:ARCH6982:5b7418788d24"
    term = "Fall 2026 syllabus; current offering-specific evidence."
    builder.outcome(course, status="found", source_ids=["gsapp-arch6982-fall-2026-syllabus"],
                    note="The Fall 2026 syllabus marks six items as required readings; its separate non-exhaustive list is a working document of deeper readings.")
    required = [
        ("The Critical Zone, a Buffer Zone, the Human Habitat", "Jerome Gaillardet", "Critical Zones: The Science and Politics of Landing on Earth; ZKM and MIT Press", "2020", "L108-L111", "The Critical Zone"),
        ("Introduction", "Daniel Jacobs", "Architecture as Environmental Media: Rendering the Planetary; Routledge", "2026", "L112-L113", "Daniel Jacobs"),
        ("The Elements of Media Studies", "Nicole Starosielski", "Media+Environment 1(1)", "2019", "L128-L129", "The Elements of Media Studies"),
        ("Model Environments", "Lisa Moffitt", "Architecture's Model Environments; UCL", "2023", "L130-L131", "Model Environments"),
        ("Scale", "Alenda Y. Chang", "Playing Nature: Ecology in Video Games; Minnesota Press, pp.69-105", "2019", "L136-L140", "Alenda Y. Chang, “Scale”"),
        ("Server Farm", "James Bridle", "https://serverfarm.jamesbridle.com/", "", "L137-L140", "Server Farm"),
    ]
    for title, author, publisher, year, loc, needle in required:
        source_item(builder, course, "gsapp-arch6982-fall-2026-syllabus", title,
                    "Required reading, explicitly labeled in the Fall 2026 syllabus.",
                    kind="book chapter, article, or web reading", author=author, publisher=publisher,
                    year=year, material_url=publisher if publisher.startswith("http") else "",
                    location=f"Fall 2026 syllabus, {loc}", needle=needle, eligible=True, term=term,
                    exact_role="Required reading.")
    deeper = [
        ("Critical Zones: The Science and Politics of Landing on Earth", "Bruno Latour and Peter Weibel, editors", "ZKM and MIT Press", "2020", "L201-L202"),
        ("Visualization and Cognition: Drawing Things Together", "Bruno Latour", "Knowledge and Society 6:1-40", "1986", "L203-L205"),
        ("Architecture and the Death of Carbon Modernity", "Elisa Iturbe", "Log 47: Overcoming Carbon Form, pp.10-23", "2019", "L206-L207"),
        ("Architecture's Model Environments", "Lisa Moffitt", "UCL", "2023", "L208"),
        ("Introduction: In Medias Res", "John Durham Peters", "The Marvelous Clouds: Toward a Philosophy of Elemental Media; University of Chicago Press", "2015", "L209-L210"),
        ("Medium Design", "Keller Easterling", "Strelka", "2018", "L211"),
        ("Code as Creative Medium", "Tega Brain", "MIT Press", "2021", "L212"),
        ("Sites Unseen: Uncovering Hidden Hazards in American Cities", "Scott Frickel and James R. Elliott", "Russell Sage Foundation", "2018", "L213-L214"),
        ("Capitalism and the Web of Life", "Jason Moore", "Verso", "2015", "L215"),
        ("Anthropocene Curriculum", "", "https://www.anthropocene-curriculum.org/", "", "L216"),
        ("Powers of Ten", "Charles and Ray Eames", "Film", "1977", "L218"),
        ("Mesocosm", "Alenda Y. Chang", "Playing Nature: Ecology in Video Games; Minnesota Press, pp.17-67", "2019", "L219-L220"),
        ("Scale", "Alenda Y. Chang", "Playing Nature: Ecology in Video Games; Minnesota Press, pp.69-105", "2019", "L221-L222"),
        ("Bringing the Anthropocene Down to Size, or, How Can We Understand a Gigaton?", "Sarah Nichols", "Journal of Architectural Education 78(2):506-511", "2024", "L223-L224"),
        ("Air as Medium", "Eva Horn", "Grey Room 73:6-25", "2018", "L225"),
        ("Media Hot and Cold", "Nicole Starosielski", "Duke University Press", "2021", "L226"),
        ("Google Earth and Global Intimacy", "Vittoria Di Palma", "Intimate Metropolis: Urban Subjects in the Modern City; Routledge, pp.239-270", "2009", "L227-L228"),
        ("A Prehistory of the Cloud", "Tung-Hui Hu", "", "2015", "L229"),
        ("Cleaning Up?", "", "Urban Omnibus series", "", "L230"),
        ("Becoming Planetary", "Jennifer Gabrys", "e-flux Architecture", "2018", "L231-L232"),
        ("Shade", "Sam Bloch", "Places Journal", "2019", "L233-L234"),
        ("Server Farm", "James Bridle", "https://serverfarm.jamesbridle.com/", "", "L235"),
        ("Ways of Being: Animals, Plants, Machines: The Search for a Planetary Intelligence", "James Bridle", "Picador", "2023", "L236-L237"),
        ("Mushrooms at the End of the World: On the Possibility of Life in Capitalist Ruins", "Anna Tsing", "Princeton University Press", "2015", "L238-L239"),
        ("City Habitats", "", "Urban Omnibus series", "", "L240"),
        ("The Invention of Rivers", "Dilip da Cunha", "University of Pennsylvania Press", "2019", "L241-L242"),
        ("Ganges Water Machine: Designing New India's Ancient River", "Anthony Acciavatti", "", "2015", "L243-L244"),
        ("Data Flows and Water Woes: The Utah Data Center", "Mél Hogan", "Big Data and Society", "2015", "L245-L246"),
        ("An Anticolonial Pollution Science", "Max Liboiron", "Pollution Is Colonialism; Duke University Press, pp.113-156", "2021", "L247-L248"),
        ("A Fish-Eye Episteme: Seeing Below the River's Colonization", "Macarena Gómez-Barris", "The Extractive Zone: Social Ecologies and Decolonial Perspectives; Duke University Press", "2017", "L248-L250"),
        ("A Geology of Media", "Jussi Parikka", "", "", "L251-L252"),
        ("The Aesthetics of Petroleum, after Oil!", "Stephanie LeMenager", "American Literary History 24(1):59-86", "2012", "L253-L254"),
        ("Camera Geologica: An Elemental History of Photography", "Siobahn Angus", "Duke University Press", "2024", "L255"),
        ("How to: Mind the Moon: A Perverted Material Library", "Lev Bratishenko; Francelle Cane; Anastasia Kubrak; Jane Mah Hutton; Marija Marić; Amelyn Ng; Bethany Rigby; Fred Scharmen", "Canadian Centre for Architecture; Down to Earth, Luxembourg Pavilion, 18th Venice Biennale", "2023", "L256-L260"),
        ("Before Blacktop", "Kenneth O'Reilly", "Asphalt: A History; University of Nebraska Press", "2021", "L261-L262"),
        ("The Invisible Bituminous Desert", "Laurence Lumley", "Log: Overcoming Carbon Form, pp.24-30", "2019", "L263-L264"),
        ("Blacktop", "Charles and Ray Eames", "Film", "1952 / 1977", "L265-L266"),
        ("Code and Clay, Data and Dirt: Five Thousand Years of Urban Media", "Shannon Mattern", "University of Minnesota Press", "2017", "L267-L269"),
        ("Geographies of Trash", "Rania Ghosn and El Hadi Jazairy", "Journal of Architectural Education 68(1):68-81", "2014", "L270-L271"),
        ("Soil Times: The Pace of Ecological Care", "María Puig de la Bellacasa", "Matters of Care: Speculative Ethics in More Than Human Worlds; University of Minnesota Press", "2017", "L272-L274"),
        ("To Love a Landfill: The History and Future of Fresh Kills", "Robin Nagle", "Handbook of Regenerative Landscape Design; CRC Press, pp.3-16", "2008", "L275-L276"),
    ]
    for title, author, publisher, year, loc in deeper:
        url = publisher if publisher.startswith("http") else ""
        source_item(builder, course, "gsapp-arch6982-fall-2026-syllabus", title,
                    "Listed in the non-exhaustive deeper-readings working document; the syllabus invites students to bring readings, so this is not labeled assigned.",
                    kind="book chapter, article, film, or web reference", author=author, publisher=publisher,
                    year=year, material_url=url, location=f"Fall 2026 syllabus p.7-9, {loc}",
                    needle=title[:35], eligible=False, term=term,
                    exact_role="Non-exhaustive deeper reading/reference; assignment is not stated.")
    for title, role, loc, url in [
        ("Blender", "Required software for course exercises and tutorials; BYO laptop with Blender downloaded.", "L78-L90", ""),
        ("AfterEffects", "Software used in course tutorials and homework.", "L146-L151", ""),
        ("Movement Lab", "Physical lab and projection resource used for October workshops.", "L93-L95", "https://movement.barnard.edu/using-our-space"),
    ]:
        source_item(builder, course, "gsapp-arch6982-fall-2026-syllabus", title, role,
                    kind="software or lab resource", material_url=url, location=f"Fall 2026 syllabus, {loc}",
                    needle=title, eligible=False, term=term,
                    exact_role="Course resource; not a book or reading.")

    # Columbia Journalism School: descriptions are public, but no named readings are listed.
    journalism_source_id = "journalism-fall-2026-cross-registration"
    journal_source = source_map[journalism_source_id]
    journalism_keys = [key for key, row in courses.items()
                       if row.get("school") == "Columbia Journalism School"]
    for course_key in journalism_keys:
        course_row = courses[course_key]
        description = clean(course_row.get("description"))
        if "read examples of exceptional environmental storytelling" in description.casefold():
            mention = {
                "type": "generic course-material statement",
                "statement": "read examples of exceptional environmental storytelling and nature writing",
                "assignment_role": "Generic reading description; no specific titles are named in the public offer page.",
                "source_id": journalism_source_id,
                "source_url": journal_source["source_url"],
                "evidence_excerpt": "Along the way, you will read examples of exceptional environmental storytelling and nature writing.",
                "evidence_location": "Fall 2026 cross-registration page, JOURJ6010 Science & Environmental Writing description",
                "recurrence_eligible": False,
                "checked_on": CHECKED_ON,
            }
            builder.outcome(course_key, status="searched-no-book-evidence", source_ids=[journalism_source_id],
                            note="The Fall 2026 public cross-registration course description names no specific books or readings; it refers generically to examples of environmental storytelling.",
                            mention=mention,
                            gaps=["No syllabus or individual CourseWorks textbook listing is linked from the saved public course description."])
        else:
            builder.outcome(course_key, status="searched-no-public-material", source_ids=[journalism_source_id],
                            note="The Fall 2026 public cross-registration description was checked and contains no named course books or resource list.",
                            gaps=["The cross-registration description is not a syllabus or materials list; current section readings remain unresearched."])

    # SIPA public bulletin snippets: distinguish partial-description checks from
    # current syllabi, which the official page locates in Vergil.
    sipa_keys = [key for key, row in courses.items()
                 if row.get("school") == "School of International and Public Affairs"]
    for course_key in sipa_keys:
        course_row = courses[course_key]
        desc = clean(course_row.get("description"))
        has_description = bool(desc and course_row.get("description_status") not in {"title-only-public-web-reader-excerpt"})
        source_ids = [item["source_id"] for item in course_row.get("source_records", []) if item.get("source_id")]
        if not source_ids:
            source_ids = ["sipa-registration"]
        if has_description:
            builder.outcome(course_key, status="searched-no-book-evidence", source_ids=source_ids,
            note="Only the saved partial public SIPA Bulletin description snippet was screened; no course-specific syllabus or textbook record was included in that excerpt.",
            gaps=["Current SIPA syllabi are available in Vergil, but individual syllabi were not retrieved. Course-specific textbook links from the Directory of Classes were not present in the saved capture."])
        else:
            builder.outcome(course_key, status="not-researched", source_ids=source_ids,
            note="The saved SIPA public web-reader excerpt is title-only; no course material claim is made from the course title.",
            gaps=["A current syllabus and course-specific textbook listing were not retrieved; this title-only row remains unresearched for materials."])
    # The official shared access-channel page supports the scope note, but is not
    # a per-course material check. Store it at dataset level, not on every class.

    # Preserve known single-attempt inaccessible GSAPP PDFs as course-key gaps.
    gsapp_limited = [
        ("columbia:gsapp:PLAN6923:f84e15b1cb71", "gsapp-plan6923-syllabus"),
        ("columbia:gsapp:PLAN6928:ed798f700c89", "gsapp-plan6928-syllabus"),
    ]
    # These failed pages are represented as source-access gaps only. Course page
    # evidence remains the saved Fall 2026 list; do not try to recover the PDF.
    for course_key, source_id in gsapp_limited:
        course_row = courses[course_key]
        row = builder.row(course_key, status="source-access-limited", source_ids=[],
                          note="The saved public course list links a Fall 2026 syllabus, but the single prior reader open returned an internal error; it was not retried.",
                          gaps=["No course-specific resource titles were recovered from the syllabus link."])
        row["source_checks"].append({
            "source_id": source_id,
            "source_title": "GSAPP Fall 2026 syllabus link",
            "source_url": next(item["source_url"] for item in captured_sources["source_access_gaps"] if item["source_id"] == source_id),
            "source_status": "reader-error-no-retry",
            "scope": "Linked syllabus access outcome only; the course list itself is saved and is not a materials source.",
            "checked_on": "2026-09-27",
        })
        row["source_checks"].append({
            "source_id": "gsapp-fall-2026-course-list",
            "source_title": "GSAPP Fall 2026 public course-section list",
            "source_url": "https://www.arch.columbia.edu/courses",
            "source_status": "public-term-list-captured",
            "scope": "Term listing and syllabus link observed; no book titles inferred from course title.",
            "checked_on": "2026-09-27",
        })

    # Finalize row statuses and deduplicate checks/evidence records deterministically.
    for row in builder.rows.values():
        if row["materials"] and row["status"] != "found":
            row["status"] = "found"
        for material in row["materials"]:
            material.pop("_merge_key", None)
        row["source_checks"].sort(key=lambda item: (item["source_id"], item["source_url"]))
        row["materials"].sort(key=lambda item: (normalized(item["exact_source_title"]), item["material_identity_key"]))
        row["generic_material_mentions"].sort(key=lambda item: (item["source_url"], item["statement"]))
        row["gaps"] = sorted(set(row["gaps"]))

    rows = sorted(builder.rows.values(), key=lambda row: row["course_key"])
    links = [(row["course_key"], item["material_identity_key"]) for row in rows for item in row["materials"]]
    unique_keys = {item["material_identity_key"] for row in rows for item in row["materials"] if item["recurrence_eligible"]}
    data = {
        "institution": "Columbia University",
        "catalog_year": "2026-27",
        "checked_on": CHECKED_ON,
        "ledger_scope": "Supplemental evidence for named books, readings, links, software, and course-specific material-search outcomes surfaced by saved Columbia official captures. This is additive to existing Columbia ledgers, not a complete university-wide materials audit.",
        "method": "Offline construction from saved official source captures, public course identities, and recorded access outcomes. No title inference, restricted feed access, book download, or new per-course portal query.",
        "term_rule": "Evidence term is carried on each source/material. Historical material evidence is not relabeled as current adoption.",
        "course_count": len(rows),
        "course_key_count": len({row["course_key"] for row in rows}),
        "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
        "course_resource_link_count": len(links),
        "unique_material_candidate_count": len({item["material_identity_key"] for row in rows for item in row["materials"]}),
        "unique_recurrence_eligible_candidate_count": len(unique_keys),
        "named_material_record_count": sum(len(row["materials"]) for row in rows),
        "generic_material_mention_count": sum(len(row["generic_material_mentions"]) for row in rows),
        "no_books_downloaded": True,
        "registrar_textbook_feed_accessed": False,
        "sources": [
            {"source_id": item["source_id"], "source_url": item.get("source_url") or item.get("url"),
             "source_status": item.get("status"), "scope": item.get("scope") or "Saved public reader excerpt.",
             "checked_on": item.get("checked_on") or CHECKED_ON}
            for item in captured_sources["sources"]
        ],
        "source_access_gaps": captured_sources["source_access_gaps"],
        "courses": rows,
    }
    return data, captured_sources


def write_outputs() -> dict[str, Any]:
    data, captures = build_ledger()
    OUT.mkdir(parents=True, exist_ok=True)
    json_bytes = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    compressed = lzma.compress(json_bytes, preset=9)
    (OUT / "columbia-supplemental-materials.json.xz").write_bytes(compressed)
    cap_bytes = (json.dumps(captures, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (OUT / "source-captures.json").write_bytes(cap_bytes)
    inputs = [OTHER_MATERIALS, OTHER_CATALOG, PUBLIC_SCHOOL_COURSES, CAPTURE_FILE, PUBLIC_SCHOOL_CAPTURES]
    manifest = {
        "institution": "Columbia University",
        "catalog_year": "2026-27",
        "checked_on": CHECKED_ON,
        "data_file": "columbia-supplemental-materials.json.xz",
        "data_sha256": digest(compressed),
        "source_capture_file": "source-captures.json",
        "source_capture_sha256": digest(cap_bytes),
        "files": [{
            "file": "columbia-supplemental-materials.json.xz",
            "collection": "materials",
            "records": data["course_count"],
            "compressed_bytes": len(compressed),
            "compressed_sha256": digest(compressed),
        }],
        "course_count": data["course_count"],
        "course_key_count": data["course_key_count"],
        "status_counts": data["status_counts"],
        "named_material_record_count": data["named_material_record_count"],
        "course_resource_link_count": data["course_resource_link_count"],
        "unique_material_candidate_count": data["unique_material_candidate_count"],
        "unique_recurrence_eligible_candidate_count": data["unique_recurrence_eligible_candidate_count"],
        "generic_material_mention_count": data["generic_material_mention_count"],
        "input_files": [
            {"file": str(path.relative_to(ROOT)), "sha256": digest(path.read_bytes())}
            for path in inputs
        ],
        "scope_notes": [
            "All source titles, roles, and evidence excerpts are traceable to saved official-source captures.",
            "The ledger adds resources for only named, captured items. It does not claim all readings or all current adoptions are public.",
            "No Columbia Registrar textbook feed payload was accessed or redistributed.",
            "SIPA individual syllabi/current per-course textbook pages were not retrieved; current course cards are partial descriptions or title-only excerpts.",
            "Journalism rows reflect only the public Fall 2026 cross-registration page, not the full school catalog or full course syllabi.",
            "GSAPP PLAN6923 and PLAN6928 syllabus reader errors were not retried.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", nargs="?", choices=["build"], default="build")
    args = parser.parse_args()
    manifest = write_outputs()
    print(json.dumps({key: manifest[key] for key in (
        "course_count", "status_counts", "named_material_record_count",
        "course_resource_link_count", "unique_material_candidate_count",
        "unique_recurrence_eligible_candidate_count", "generic_material_mention_count"
    )}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
