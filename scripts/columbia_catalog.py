#!/usr/bin/env python3
"""Import Columbia Engineering's public 2026-27 Bulletin course descriptions."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://bulletin.columbia.edu/columbia-engineering/"
INDEX_URL = BASE_URL + "academic-departments-programs/"
INTERDISCIPLINARY_URL = BASE_URL + "interdisciplinary-engineering-courses/"
CATALOG_YEAR = "2026-27"
INSTITUTION = "Columbia University"

CODE_RE = re.compile(r"^([A-Z][A-Z0-9&.-]*)\s+([A-Z]{0,2}[0-9][0-9A-Z.-]*)\s+(.+?)\s*$")
POINTS_RE = re.compile(r"\s+([0-9]+(?:\.[0-9]+)?(?:\s*[-–]\s*[0-9]+(?:\.[0-9]+)?)?)\s+points?\s*\.?$", re.I)
TERM_RE = re.compile(r"\b(Fall|Spring|Summer)\s+(2026|2027)\b", re.I)


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


class CatalogPageParser(HTMLParser):
    """Extract course blocks and department links without third-party parsers."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict[str, str]] = []
        self.links: list[tuple[str, str]] = []
        self.current: dict[str, Any] | None = None
        self.div_depth = 0
        self.paragraph_mode = ""
        self.paragraph_depth = 0
        self.anchor_href = ""
        self.anchor_text: list[str] = []

    @staticmethod
    def _has_class(attrs: list[tuple[str, str | None]], name: str) -> bool:
        classes = dict(attrs).get("class") or ""
        return name in classes.split()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag == "a" and attrs_dict.get("href"):
            self.anchor_href = attrs_dict["href"] or ""
            self.anchor_text = []

        if tag == "div":
            if self.current is None and self._has_class(attrs, "courseblock"):
                self.current = {"title": [], "description": [], "all_text": []}
                self.div_depth = 1
            elif self.current is not None:
                self.div_depth += 1

        if self.current is not None and tag == "p":
            classes = attrs_dict.get("class") or ""
            if "courseblocktitle" in classes.split():
                self.paragraph_mode = "title"
                self.paragraph_depth += 1
            elif "courseblockdesc" in classes.split():
                self.paragraph_mode = "description"
                self.paragraph_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.anchor_href:
            self.links.append((self.anchor_href, clean_text(" ".join(self.anchor_text))))
            self.anchor_href = ""
            self.anchor_text = []

        if self.current is not None and tag == "p" and self.paragraph_depth:
            self.paragraph_depth -= 1
            if self.paragraph_depth == 0:
                self.paragraph_mode = ""

        if self.current is not None and tag == "div":
            self.div_depth -= 1
            if self.div_depth == 0:
                self.blocks.append({
                    "title": clean_text(" ".join(self.current["title"])),
                    "description": clean_text(" ".join(self.current["description"])),
                    "all_text": clean_text(" ".join(self.current["all_text"])),
                })
                self.current = None

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current["all_text"].append(data)
            if self.paragraph_mode:
                self.current[self.paragraph_mode].append(data)
        if self.anchor_href:
            self.anchor_text.append(data)


def parse_page(html: str) -> tuple[list[dict[str, str]], list[tuple[str, str]]]:
    parser = CatalogPageParser()
    parser.feed(html)
    return parser.blocks, parser.links


def discover_department_pages(index_html: str) -> list[dict[str, str]]:
    _, links = parse_page(index_html)
    pages: dict[str, str] = {}
    index_path = urlparse(INDEX_URL).path
    for href, label in links:
        url = urljoin(INDEX_URL, href)
        parsed = urlparse(url)
        if parsed.netloc != "bulletin.columbia.edu":
            continue
        if not parsed.path.startswith(index_path):
            continue
        if "key-course-listings" in parsed.path or parsed.path == index_path:
            continue
        pages[url] = label or parsed.path.rstrip("/").split("/")[-1].replace("-", " ").title()
    pages[INTERDISCIPLINARY_URL] = "Interdisciplinary Engineering Courses"
    return [{"url": url, "department": label} for url, label in sorted(pages.items())]


def parse_course_block(block: dict[str, str], page: dict[str, str], checked_on: str) -> dict[str, Any]:
    title_line = clean_text(block.get("title", ""))
    points_match = POINTS_RE.search(title_line)
    without_points = title_line[:points_match.start()].rstrip(" .") if points_match else title_line.rstrip(" .")
    match = CODE_RE.match(without_points)
    if match:
        subject_code, number, course_title = match.groups()
        code = f"{subject_code} {number}"
        parse_status = "parsed"
    else:
        code = "UNPARSED:" + hashlib.sha256(title_line.encode()).hexdigest()[:12]
        subject_code = ""
        course_title = without_points
        parse_status = "needs-review"

    description = clean_text(block.get("description", ""))
    all_text = clean_text(block.get("all_text", ""))
    term_offerings = sorted({f"{m.group(1).title()} {m.group(2)}" for m in TERM_RE.finditer(all_text)
                             if m.group(2) in {"2026", "2027"}})
    credits = clean_text(points_match.group(1)) if points_match else ""
    identity = "\0".join((code, course_title.casefold(), description.casefold()))
    fingerprint = hashlib.sha256(identity.encode()).hexdigest()[:12]
    return {
        "course_key": f"columbia:engineering:{code}:{fingerprint}",
        "course_record_id": f"COLUMBIA-ENG:{code}:{fingerprint}",
        "code": code,
        "title": course_title,
        "description": description,
        "subject_code": subject_code,
        "catalog_department": page["department"],
        "departments": [{"name": page["department"], "subject_code": subject_code,
                         "source_url": page["url"]}],
        "college": "Columbia Engineering",
        "course_group_id": code,
        "credits": {"catalog_points": credits} if credits else {},
        "catalog_year": CATALOG_YEAR,
        "catalog_snapshot_date": checked_on,
        "catalog_status": "Listed in Columbia Engineering's 2026-27 Bulletin",
        "term_offerings": term_offerings,
        "offering_status": "2026-27-term-row-observed" if term_offerings else "no-2026-27-term-row-observed",
        "offering_status_note": "An absent section row is not evidence that the course is not offered.",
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
    source_blocks = 0
    empty_pages: list[str] = []
    for page in pages:
        if not isinstance(page.get("url"), str) or not isinstance(page.get("department"), str):
            raise ValueError("Each page needs url and department fields")
        if not isinstance(page.get("blocks"), list):
            raise ValueError(f"Page {page['url']} has no blocks list")
        if not page["blocks"]:
            empty_pages.append(page["url"])
        for block in page["blocks"]:
            source_blocks += 1
            row = parse_course_block(block, page, checked_on)
            existing = grouped.get(row["course_key"])
            if existing is None:
                grouped[row["course_key"]] = row
            else:
                if page["url"] not in existing["source_urls"]:
                    existing["source_urls"].append(page["url"])
                    existing["departments"].extend(row["departments"])
                existing["term_offerings"] = sorted(set(existing["term_offerings"] + row["term_offerings"]))
                existing["offering_status"] = (
                    "2026-27-term-row-observed" if existing["term_offerings"]
                    else "no-2026-27-term-row-observed"
                )

    courses = list(grouped.values())
    for row in courses:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["source_url"] = row["source_urls"][0]
        row["departments"] = list({(d["name"], d["subject_code"], d["source_url"]): d
                                   for d in row["departments"]}.values())
    courses.sort(key=lambda row: (row["subject_code"], row["code"], row["title"], row["course_key"]))
    payload = {"institution": INSTITUTION, "courses": courses}
    manifest = {
        "institution": INSTITUTION,
        "catalog_name": "Columbia Engineering Bulletin 2026-27",
        "catalog_year": CATALOG_YEAR,
        "catalog_url": BASE_URL,
        "catalog_index_url": INDEX_URL,
        "checked_on": checked_on,
        "department_pages_in_snapshot": len(pages),
        "empty_department_pages": empty_pages,
        "source_course_blocks": source_blocks,
        "deduplicated_course_records": len(courses),
        "duplicate_blocks_merged_on_exact_code_title_description": source_blocks - len(courses),
        "records_needing_course_block_parse_review": sum(r["parse_status"] != "parsed" for r in courses),
        "current_year_term_rows_observed": sum(bool(r["term_offerings"]) for r in courses),
        "term_absence_is_not_negative_offering_evidence": True,
        "catalog_scope": "Columbia Engineering department and interdisciplinary course description pages only; not the university-wide Directory of Classes or other Columbia schools.",
        "feed_restriction": "The Columbia Registrar Course Information and Textbooks Open Data feeds are not redistributed; their published terms prohibit modification or redistribution without permission.",
    }
    return payload, manifest


def fetch(url: str, timeout: int = 30) -> str:
    request = Request(url, headers={"User-Agent": "Topclass research catalog importer (source citation in output)"})
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def capture_snapshot(timeout: int = 30, delay_seconds: float = 0.5) -> list[dict[str, Any]]:
    index_html = fetch(INDEX_URL, timeout)
    page_specs = discover_department_pages(index_html)
    pages = []
    for position, spec in enumerate(page_specs):
        if position:
            time.sleep(delay_seconds)
        html = fetch(spec["url"], timeout)
        blocks, _ = parse_page(html)
        pages.append({**spec, "blocks": blocks})
    return pages


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "columbia-engineering.json.xz", "institution": INSTITUTION,
             "records": len(payload["courses"]), "compressed_bytes": len(compressed),
             "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Columbia Engineering records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "columbia-engineering-2026-27")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--delay", type=float, default=0.5)
    args = parser.parse_args()
    try:
        pages = capture_snapshot(args.timeout, args.delay)
        payload, manifest = import_pages(pages)
        write_snapshot(args.out, payload, manifest)
    except (OSError, URLError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
