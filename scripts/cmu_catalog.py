#!/usr/bin/env python3
"""Import course descriptions from Carnegie Mellon's public 2026-27 catalog."""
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
CATALOG_ROOT = "https://coursecatalog.web.cmu.edu/"
CATALOG_YEAR = "2026-27"
USER_AGENT = "Topclass public catalog research/0.5"
MAX_PAGE_BYTES = 10_000_000


class CoursePageLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: dict[str, str] = {}
        self.href = ""
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href") or ""
            path = urlsplit(href).path
            if href.startswith("/") and "/courses/" in path:
                self.href = path
                self.text = []

    def handle_data(self, data: str) -> None:
        if self.href:
            self.text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.href:
            self.links.setdefault(self.href, " ".join("".join(self.text).split()))
            self.href = ""
            self.text = []


class CourseBlocks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict[str, str]] = []
        self.current: dict[str, list[str]] | None = None
        self.dl_depth = 0
        self.field: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = set((dict(attrs).get("class") or "").split())
        if tag == "dl" and "courseblock" in classes and self.current is None:
            self.current = {"title": [], "body": []}
            self.dl_depth = 1
            return
        if self.current is None:
            return
        if tag == "dl":
            self.dl_depth += 1
        if tag == "dt":
            self.field = "title"
        elif tag == "dd":
            self.field = "body"

    def handle_data(self, data: str) -> None:
        if self.current is not None and self.field:
            self.current[self.field].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        if tag in {"dt", "dd"}:
            self.field = None
        elif tag == "dl":
            self.dl_depth -= 1
            if self.dl_depth == 0:
                self.blocks.append({key: " ".join("".join(parts).split())
                                    for key, parts in self.current.items()})
                self.current = None
                self.field = None


def get_html(url: str, *, delay: float = 0) -> str:
    if delay:
        time.sleep(delay)
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urlopen(req, timeout=45) as response:
            raw = response.read(MAX_PAGE_BYTES + 1)
            if len(raw) > MAX_PAGE_BYTES:
                raise RuntimeError(f"CMU catalog page exceeded {MAX_PAGE_BYTES} bytes: {url}")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"CMU catalog request failed for {url}: {exc}") from exc
    return raw.decode("utf-8", "replace")


def catalog_pages(index_html: str) -> list[dict[str, str]]:
    parser = CoursePageLinks()
    parser.feed(index_html)
    return [{"url": urljoin(CATALOG_ROOT, path), "label": label}
            for path, label in sorted(parser.links.items())]


def parse_block(block: dict[str, str], page: dict[str, str], checked_on: str) -> dict[str, Any] | None:
    raw_title = block.get("title", "")
    match = re.match(r"^([^\s]+)\s+(.+)$", raw_title)
    if not match:
        return None
    code, title = match.groups()
    subject_code = code.split("-", 1)[0] if "-" in code else ""
    fingerprint = hashlib.sha256((code + "\0" + title + "\0" + block.get("body", "")).encode()).hexdigest()[:12]
    return {
        "course_key": f"cmu:{code}:{fingerprint}",
        "course_record_id": f"CMU:{code}:{fingerprint}",
        "code": code,
        "title": title,
        "description": block.get("body", ""),
        "subject_code": subject_code,
        "catalog_department": page["label"].removesuffix(" Courses").strip(),
        "departments": [{"name": page["label"].removesuffix(" Courses").strip(),
                         "subject_code": subject_code, "source_url": page["url"]}],
        "career": "Level not established by the catalog index",
        "college": "Carnegie Mellon University",
        "course_group_id": code,
        "credits": None,
        "grade_mode": None,
        "components": None,
        "cross_listed_courses": [],
        "catalog_notes": block.get("body", ""),
        "catalog_status": "Listed in the Carnegie Mellon 2026-27 undergraduate catalog",
        "offering_status": "not_term_specific_catalog_entry",
        "term_offerings": [],
        "catalog_year": CATALOG_YEAR,
        "catalog_snapshot_date": checked_on,
        "source_url": page["url"],
        "source_urls": [page["url"]],
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def import_catalog(*, delay: float = 0.15, checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    pages = catalog_pages(get_html(CATALOG_ROOT))
    if not pages:
        raise RuntimeError("CMU catalog index returned no department course pages")
    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    page_counts = []
    source_rows = 0
    for page in pages:
        parser = CourseBlocks()
        parser.feed(get_html(page["url"], delay=delay))
        count = 0
        for block in parser.blocks:
            course = parse_block(block, page, checked_on)
            if course is None:
                continue
            count += 1
            source_rows += 1
            key = (course["code"], course["title"], course["description"])
            prior = groups.get(key)
            if prior is None:
                groups[key] = course
            else:
                if page["url"] not in prior["source_urls"]:
                    prior["source_urls"].append(page["url"])
                    prior["departments"].extend(course["departments"])
        page_counts.append({"department_page": page["label"], "source_url": page["url"],
                            "course_blocks": count})
    rows = list(groups.values())
    for row in rows:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["source_url"] = row["source_urls"][0]
        row["departments"] = list({(d["subject_code"], d["name"]): d for d in row["departments"]}.values())
    rows.sort(key=lambda row: (row["subject_code"], row["code"], row["title"]))
    payload = {"institution": "Carnegie Mellon University", "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Carnegie Mellon University",
        "catalog_name": "Carnegie Mellon University Undergraduate Catalog",
        "catalog_url": CATALOG_ROOT,
        "checked_on": checked_on,
        "catalog_scope": "Published undergraduate catalog course descriptions; not term-specific schedules",
        "source_department_pages": len(pages),
        "source_course_blocks": source_rows,
        "deduplicated_course_records": len(rows),
        "duplicate_page_records_merged": source_rows - len(rows),
        "pages": page_counts,
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "cmu.json.xz", "institution": payload["institution"],
             "records": len(payload["courses"]), "compressed_bytes": len(compressed),
             "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Carnegie Mellon course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "cmu-catalog-2026-27")
    parser.add_argument("--delay", type=float, default=0.15)
    args = parser.parse_args()
    try:
        payload, manifest = import_catalog(delay=args.delay)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
