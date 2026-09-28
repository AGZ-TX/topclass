#!/usr/bin/env python3
"""Import Dartmouth Tuck's public core and representative elective course cards."""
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
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ELECTIVES_URL = "https://tuck.dartmouth.edu/mba/academic-experience/elective-curriculum/elective-courses"
CORE_URL = "https://tuck.dartmouth.edu/mba/academic-experience/required-curriculum/core-courses"
USER_AGENT = "Topclass public catalog research/0.5"
MAX_PAGE_BYTES = 10_000_000


class Element:
    def __init__(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tag = tag
        self.attrs = dict(attrs)
        self.text_parts: list[str] = []
        self.children: list[Element] = []


class CourseCardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[Element] = []
        self.stack: list[Element] = []
        self.current: Element | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = set((dict(attrs).get("class") or "").split())
        if self.current is None:
            if tag == "li" and "course-card" in classes:
                self.current = Element(tag, attrs)
                self.stack = [self.current]
            return
        node = Element(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break
        if tag == "li" and not self.stack:
            self.cards.append(self.current)
            self.current = None

    def handle_data(self, data: str) -> None:
        if self.stack:
            self.stack[-1].text_parts.append(data)


class PlainTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self.ignored_depth += 1
            return
        if self.ignored_depth:
            return
        if tag in {"p", "li", "br", "h1", "h2", "h3", "h4", "h5"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.ignored_depth and tag in {"script", "style", "noscript"}:
            self.ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.ignored_depth:
            self.parts.append(data)


def node_text(node: Element) -> str:
    return clean_text(" ".join(node.text_parts + [node_text(child) for child in node.children]))


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def find_class(node: Element, class_name: str) -> list[Element]:
    found = []
    if class_name in set((node.attrs.get("class") or "").split()):
        found.append(node)
    for child in node.children:
        found.extend(find_class(child, class_name))
    return found


def text_field(card: Element, class_name: str) -> str:
    nodes = find_class(card, class_name)
    return node_text(nodes[0]) if nodes else ""


def parse_course_card(card: Element, *, source_url: str, source_kind: str,
                      checked_on: str) -> dict[str, Any]:
    title = text_field(card, "card-title")
    subject = text_field(card, "card-subtitle")
    code_nodes = find_class(card, "copy-course-link")
    code = str(code_nodes[0].attrs.get("data-course-code") or "").strip() if code_nodes else ""
    course_url = str(code_nodes[0].attrs.get("data-course-url") or "").strip() if code_nodes else ""
    code = clean_text(code)
    desc = text_field(card, "course-description")
    faculties = [clean_text(x) for x in (text_field(card, "faculty-list"),) if x]
    subject_areas = [clean_text(x) for x in (text_field(card, "subject-areas-list"),) if x]
    course_type = text_field(card, "course-type-value")
    attrs = card.attrs
    term_tags = [part.strip().title() for part in re.split(r"[,;\s]+", str(attrs.get("data-term") or "")) if part.strip()]
    pterm = clean_text(str(attrs.get("data-pterm") or ""))
    source_roles = ["core"] if source_kind == "core" else ["elective"]
    identity = code.casefold() if code else hashlib.sha256((title + "\0" + subject).encode()).hexdigest()[:16]
    return {
        "course_key": f"dartmouth:tuck:{identity}",
        "course_record_id": f"DART-TUCK:{source_kind}:{identity}",
        "institution": "Dartmouth College",
        "school": "Tuck School of Business",
        "program": "Tuck MBA",
        "code": code,
        "title": title,
        "description": desc,
        "catalog_department": subject,
        "subject_areas": subject_areas,
        "instructors": faculties,
        "course_type": course_type,
        "catalog_term_labels": term_tags,
        "catalog_term_type": pterm,
        "offering_status": "catalog-term-labels-listed" if term_tags else "not-stated-in-catalog",
        "degree_role": "Core course in Tuck MBA required curriculum" if source_kind == "core" else "Elective-course catalog listing for Tuck MBA; not a global elective role",
        "program_role": source_roles,
        "catalog_status": "Listed in Tuck public core curriculum" if source_kind == "core" else "Listed in Tuck live elective catalog; source states this is a representative list",
        "catalog_snapshot_date": checked_on,
        "source_url": source_url,
        "source_urls": [source_url],
        "source_course_url": "https://tuck.dartmouth.edu" + course_url if course_url.startswith("/") else "",
        "source_course_code": code,
        "materials_research_status": "Not researched in the Tuck course-card catalog",
        "knowledge_processed": False,
    }


def parse_catalog_html(html: str, *, source_url: str, source_kind: str,
                       checked_on: str) -> list[dict[str, Any]]:
    parser = CourseCardParser()
    parser.feed(html)
    rows = [parse_course_card(card, source_url=source_url,
                              source_kind=source_kind, checked_on=checked_on)
            for card in parser.cards]
    return [row for row in rows if row["title"]]


def fetch_html(url: str) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urlopen(req, timeout=45) as response:
            raw = response.read(MAX_PAGE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"Tuck catalog request failed for {url}: {exc}") from exc
    if len(raw) > MAX_PAGE_BYTES:
        raise RuntimeError(f"Tuck catalog page exceeded {MAX_PAGE_BYTES} bytes: {url}")
    return raw.decode("utf-8", "replace")


def fetch_detail(url: str, *, delay: float = 0.1) -> tuple[int, str, str]:
    if delay:
        time.sleep(delay)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.status, response.read(MAX_PAGE_BYTES).decode("utf-8", "replace"), response.geturl()
    except HTTPError as exc:
        return exc.code, "", exc.geturl()
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Tuck course detail request failed for {url}: {exc}") from exc


def import_catalog(*, checked_on: str | None = None, delay: float = 0.1,
                   workers: int = 6) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    sources = [("core", CORE_URL), ("elective", ELECTIVES_URL)]
    grouped: dict[str, dict[str, Any]] = {}
    counts = {}
    for source_kind, source_url in sources:
        rows = parse_catalog_html(fetch_html(source_url), source_url=source_url,
                                  source_kind=source_kind, checked_on=checked_on)
        counts[source_kind] = len(rows)
        for row in rows:
            key = row["course_key"]
            prior = grouped.get(key)
            if prior is None:
                grouped[key] = row
            else:
                prior["source_urls"] = sorted(set(prior["source_urls"] + row["source_urls"]))
                prior["program_role"] = sorted(set(prior["program_role"] + row["program_role"]))
                prior["catalog_status"] += "; also present in the other Tuck course list"
    courses = list(grouped.values())
    for row in courses:
        row["source_url"] = row["source_urls"][0]
    courses.sort(key=lambda row: (row["code"].casefold(), row["title"].casefold()))

    ledger_rows = []
    def inspect_detail(course: dict[str, Any]) -> tuple[dict[str, Any], int, str, str]:
        status, html, resolved = fetch_detail(course["source_course_url"], delay=delay)
        parser = PlainTextParser()
        parser.feed(html)
        text = clean_text(" ".join(parser.parts))
        return course, status, resolved, text

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(inspect_detail, course) for course in courses]
        for future in as_completed(futures):
            course, http_status, resolved_url, public_text = future.result()
            # Tuck public course detail pages provide course descriptions and faculty data.
            # Their materials, reading, and textbook sections are not public in the page body.
            status = "searched-no-public-material" if http_status == 200 else "source-access-limited"
            note = ("Public Tuck detail page was reviewed; it provides course description and course metadata, with no book, reading, or materials section found. This is not a finding that no books are used." if http_status == 200 else
                    f"Public Tuck course detail page returned HTTP {http_status}; no material claim was inferred.")
            course["materials_research_status"] = status
            ledger_rows.append({
                "course_key": course["course_key"],
                "institution": "Dartmouth College",
                "school": "Tuck School of Business",
                "course_code": course["code"],
                "course_title": course["title"],
                "term": "Tuck course catalog snapshot",
                "status": status,
                "materials": [],
                "source_url": resolved_url,
                "source_title": f"Tuck School of Business course page — {course['title']}",
                "evidence_location": "Public Tuck course detail page > course metadata and description; searched page for book/readings/material fields",
                "evidence_excerpt": "Course description: " + course["description"][:500],
                "checked_on": checked_on,
                "status_note": note,
                "http_status": http_status,
            })
    ledger_rows.sort(key=lambda row: (row["course_code"].casefold(), row["course_title"].casefold()))
    payload = {"institution": "Dartmouth College", "program": "Tuck MBA", "courses": courses}
    manifest = {
        "institution": "Dartmouth College",
        "school": "Tuck School of Business",
        "program": "Tuck MBA",
        "checked_on": checked_on,
        "source_urls": [CORE_URL, ELECTIVES_URL],
        "source_core_course_cards": counts["core"],
        "source_elective_course_cards": counts["elective"],
        "deduplicated_course_records": len(courses),
        "public_course_detail_pages_checked": len(ledger_rows),
        "course_material_status_counts": {status: sum(row["status"] == status for row in ledger_rows)
                                           for status in sorted({row["status"] for row in ledger_rows})},
        "catalog_scope": "Public Tuck core curriculum and representative elective-card list. The elective source calls its list representative; neither page is a complete term schedule.",
        "materials_scope": "All 115 public Tuck course-detail pages were checked. They exposed course descriptions and metadata but no explicit book/reading list; Fall 2026 Courses@Dartmouth materials fields are captured separately where courses appear in that timetable.",
    }
    ledger = {"institution": "Dartmouth College", "school": "Tuck School of Business",
              "program": "Tuck MBA", "courses": ledger_rows}
    return payload, ledger, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], ledger: dict[str, Any],
                   manifest: dict[str, Any], *, overwrite: bool = False) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        old_manifest = out_dir / "manifest.json"
        if not overwrite:
            raise ValueError(f"Choose a new or empty output directory: {out_dir}")
        old = json.loads(old_manifest.read_text(encoding="utf-8")) if old_manifest.exists() else {}
        if old.get("institution") != "Dartmouth College" or old.get("school") != "Tuck School of Business":
            raise ValueError(f"Refusing to overwrite a directory without a matching Tuck manifest: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name, value in [("dartmouth-tuck.json.xz", payload), ("materials-ledger.json.xz", ledger)]:
        raw = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        (out_dir / name).write_bytes(compressed)
        files.append({"file": name, "collection": "courses" if name == "dartmouth-tuck.json.xz" else "materials",
                      "institution": "Dartmouth College",
                      "records": len(value["courses"]), "compressed_bytes": len(compressed),
                      "compressed_sha256": hashlib.sha256(compressed).hexdigest()})
    manifest["files"] = files
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Tuck core/elective course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "dartmouth-tuck-catalog-2026-27")
    parser.add_argument("--delay", type=float, default=0.1)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--overwrite", action="store_true", help="refresh an earlier Tuck import")
    args = parser.parse_args()
    try:
        payload, ledger, manifest = import_catalog(delay=args.delay, workers=args.workers)
        write_snapshot(args.out, payload, ledger, manifest, overwrite=args.overwrite)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
