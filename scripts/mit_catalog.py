#!/usr/bin/env python3
"""Import all course-description pages from MIT's public 2026-27 subject catalog."""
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

ROOT = Path(__file__).resolve().parents[1]
CATALOG_URL = "https://catalog.mit.edu/subjects/"
CATALOG_NAME = "MIT Bulletin Subjects 2026-27"
MAX_PAGE_BYTES = 8_000_000
USER_AGENT = "Topclass public catalog research/0.5"
FIELD_CLASSES = {
    "courseblocktitle": "title",
    "courseblockextra": "extra",
    "courseblockcluster": "cross_listing",
    "courseblockprereq": "prerequisite",
    "courseblockterms": "terms",
    "courseblockhours": "units",
    "courseblockdesc": "description",
    "courseblockoptional": "notes",
}


class SubjectIndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: dict[str, str] = {}
        self._anchor_href = ""
        self._anchor_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href") or ""
            if re.fullmatch(r"/subjects/[^/]+/", href) and href != "/subjects/":
                self._anchor_href = href
                self._anchor_parts = []

    def handle_data(self, data: str) -> None:
        if self._anchor_href:
            self._anchor_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor_href:
            label = " ".join("".join(self._anchor_parts).split())
            self.links.setdefault(self._anchor_href, label)
            self._anchor_href = ""
            self._anchor_parts = []


class CourseBlockParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, str]] = []
        self.current: dict[str, list[str]] | None = None
        self.div_depth = 0
        self.active_fields: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = set((dict(attrs).get("class") or "").split())
        if tag == "div" and "courseblock" in classes and self.current is None:
            self.current = defaultdict(list)
            self.div_depth = 1
        elif self.current is not None and tag == "div":
            self.div_depth += 1
        if self.current is not None:
            for class_name, field in FIELD_CLASSES.items():
                if class_name in classes:
                    self.active_fields.append((tag, field))

    def handle_data(self, data: str) -> None:
        if self.current is None:
            return
        for _, field in self.active_fields:
            self.current[field].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        for index in range(len(self.active_fields) - 1, -1, -1):
            if self.active_fields[index][0] == tag:
                self.active_fields.pop(index)
                break
        if tag == "div":
            self.div_depth -= 1
            if self.div_depth == 0:
                self.rows.append({key: " ".join("".join(parts).split())
                                  for key, parts in self.current.items()})
                self.current = None
                self.active_fields = []


def get_text(url: str, *, delay: float = 0.0) -> str:
    if delay:
        time.sleep(delay)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urlopen(request, timeout=45) as response:
            raw = response.read(MAX_PAGE_BYTES + 1)
            if len(raw) > MAX_PAGE_BYTES:
                raise RuntimeError(f"HTML page exceeded {MAX_PAGE_BYTES} bytes: {url}")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"MIT catalog request failed for {url}: {exc}") from exc
    return raw.decode("utf-8", "replace")


def subject_pages(index_html: str) -> list[dict[str, str]]:
    parser = SubjectIndexParser()
    parser.feed(index_html)
    return [{"url": urljoin(CATALOG_URL, path), "department": label,
             "subject_path": path}
            for path, label in sorted(parser.links.items())]


def parse_level_and_terms(raw_terms: str) -> tuple[list[str], list[str], str]:
    if re.search(r"not offered", raw_terms, re.I):
        return [], [], "not-offered-in-catalog-year"
    level_part = raw_terms.split("(", 1)[0]
    levels = []
    if re.search(r"\bU\b", level_part):
        levels.append("Undergraduate")
    if re.search(r"\bG\b", level_part):
        levels.append("Graduate")
    terms = [term for term in ("Fall", "IAP", "Spring", "Summer")
             if re.search(rf"\b{term}\b", raw_terms)]
    status = "terms-listed-in-catalog" if terms else "not-established"
    return levels, terms, status


def parse_course(block: dict[str, str], page: dict[str, str]) -> dict[str, Any] | None:
    title_line = block.get("title", "")
    match = re.match(r"^([^\s]+)\s+(.+)$", title_line)
    if not match:
        return None
    code, title = match.groups()
    level, terms, status = parse_level_and_terms(block.get("terms", ""))
    subject_code = code.split(".", 1)[0]
    if "." not in code and re.match(r"^[A-Za-z]+\d", code):
        subject_code = re.match(r"^[A-Za-z]+", code).group(0)
    record_id = f"MIT:{code}"
    return {
        "course_record_id": record_id,
        "code": code,
        "title": title,
        "description": block.get("description", ""),
        "subject_code": subject_code,
        "catalog_department": page["department"],
        "departments": [{"name": page["department"], "subject_code": subject_code,
                         "source_url": page["url"]}],
        "career": "; ".join(level) if level else "Not established in current-year listing",
        "college": "MIT",
        "course_group_id": code,
        "course_identifier": code,
        "alternative_code": "",
        "credits": {"catalog_units": block.get("units", "")},
        "grade_mode": None,
        "components": None,
        "cross_listed_courses": [block["cross_listing"]] if block.get("cross_listing") else [],
        "prerequisites": block.get("prerequisite", ""),
        "catalog_notes": block.get("notes", ""),
        "catalog_status": "Listed in MIT Bulletin 2026-27",
        "offering_status": status,
        "term_offerings": terms,
        "catalog_year": "2026-27",
        "catalog_snapshot_date": date.today().isoformat(),
        "source_url": page["url"],
        "source_urls": [page["url"]],
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def import_catalog(*, delay: float = 0.1, checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    pages = subject_pages(get_text(CATALOG_URL))
    if not pages:
        raise RuntimeError("MIT subject index returned no department pages")
    by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    source_row_count = 0
    page_counts = []
    for page in pages:
        parser = CourseBlockParser()
        parser.feed(get_text(page["url"], delay=delay))
        parsed_count = 0
        for block in parser.rows:
            record = parse_course(block, page)
            if record is None:
                continue
            parsed_count += 1
            source_row_count += 1
            key = (record["code"], record["title"], record["description"],
                   json.dumps(record["term_offerings"], separators=(",", ":")))
            prior = by_key.get(key)
            if prior is None:
                by_key[key] = record
            else:
                if page["url"] not in prior["source_urls"]:
                    prior["source_urls"].append(page["url"])
                    prior["departments"].extend(record["departments"])
        page_counts.append({"department": page["department"], "url": page["url"],
                            "course_blocks": parsed_count})

    rows = list(by_key.values())
    for row in rows:
        row["departments"] = list({(d["subject_code"], d["name"]): d for d in row["departments"]}.values())
        row["source_urls"] = sorted(row["source_urls"])
        row["source_url"] = row["source_urls"][0]
        row["course_key"] = "mit:" + hashlib.sha256(
            (row["code"] + "\0" + row["title"] + "\0" + row["description"]).encode()
        ).hexdigest()[:12]
        row["catalog_snapshot_date"] = checked_on
    rows.sort(key=lambda row: (row["subject_code"], row["code"], row["title"]))
    payload = {"institution": "Massachusetts Institute of Technology", "courses": rows}
    manifest = {
        "catalog_year": "2026-27",
        "institution": "Massachusetts Institute of Technology",
        "catalog_name": "MIT Bulletin Subjects",
        "catalog_url": CATALOG_URL,
        "checked_on": checked_on,
        "source_subject_pages": len(pages),
        "source_course_blocks": source_row_count,
        "deduplicated_course_records": len(rows),
        "duplicate_page_records_merged": source_row_count - len(rows),
        "not_a_term_schedule": True,
        "subject_pages": page_counts,
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {
        "file": "mit.json.xz", "institution": payload["institution"],
        "records": len(payload["courses"]),
        "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} MIT course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "mit-catalog-2026-27")
    parser.add_argument("--delay", type=float, default=0.1, help="Pause between official catalog pages")
    args = parser.parse_args()
    try:
        payload, manifest = import_catalog(delay=args.delay)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
