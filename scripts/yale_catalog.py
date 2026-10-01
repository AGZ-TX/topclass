#!/usr/bin/env python3
"""Import course descriptions published in Yale's public 2026-27 HTML catalogs."""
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
CATALOG_YEAR = "2026-27"
USER_AGENT = "Topclass public catalog research/0.5"
MAX_PAGE_BYTES = 8_000_000
YCPS_COURSES = "https://catalog.yale.edu/ycps/courses/"
GSAS_PROGRAMS = "https://catalog.yale.edu/gsas/degree-granting-departments-programs/"
NURSING_COURSES = "https://catalog.yale.edu/nursing/courses/"
CODE = re.compile(r"[A-Z][A-Z0-9&]{1,7}\s+\d{1,5}[A-Za-z]?")


class LinkIndex(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.href = ""
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.href = dict(attrs).get("href") or ""
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.href:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.href:
            label = " ".join("".join(self.parts).split())
            self.links.append((self.href, label))
            self.href = ""
            self.parts = []


class CourseBlocks(HTMLParser):
    """Read CourseLeaf's courseblock title and description without other page text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, str]] = []
        self.row: dict[str, list[str]] | None = None
        self.depth = 0
        self.field: str | None = None
        self.field_tags: list[tuple[str, str]] = []
        self.skip_instructor = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())
        if tag == "div" and "courseblock" in classes and self.row is None:
            self.row = defaultdict(list)
            self.depth = 1
        elif self.row is not None and tag == "div":
            self.depth += 1
        if self.row is None:
            return
        if tag == "span" and "instructor" in classes:
            self.skip_instructor += 1
        if "courseblocktitle" in classes:
            self.field_tags.append((tag, "title"))
        elif "courseblockdesc" in classes:
            self.field_tags.append((tag, "description"))
        self.field = self.field_tags[-1][1] if self.field_tags else None

    def handle_data(self, data: str) -> None:
        if self.row is not None and self.field and not self.skip_instructor:
            self.row[self.field].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.row is None:
            return
        if tag == "span" and self.skip_instructor:
            self.skip_instructor -= 1
        for index in range(len(self.field_tags) - 1, -1, -1):
            if self.field_tags[index][0] == tag:
                self.field_tags.pop(index)
                break
        self.field = self.field_tags[-1][1] if self.field_tags else None
        if tag == "div":
            self.depth -= 1
            if self.depth == 0:
                self.rows.append({key: " ".join("".join(parts).split())
                                  for key, parts in self.row.items()})
                self.row = None
                self.field = None
                self.field_tags = []
                self.skip_instructor = 0


def get_html(url: str, *, delay: float = 0, cache_dir: Path | None = None) -> str:
    if cache_dir is not None:
        cache_path = cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".html")
        if cache_path.exists():
            return cache_path.read_text(encoding="utf-8")
    else:
        cache_path = None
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
    text = raw.decode("utf-8", "replace")
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return text


def source_pages(*, delay: float = 0, cache_dir: Path | None = None) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    for root, scope, pattern in (
        (YCPS_COURSES, "Yale College", r"/ycps/courses/[^/]+/?$"),
        (GSAS_PROGRAMS, "Graduate School of Arts and Sciences", r"/gsas/degree-granting-departments-programs/[^/]+/?$"),
    ):
        parser = LinkIndex()
        parser.feed(get_html(root, delay=delay, cache_dir=cache_dir))
        paths: dict[str, str] = {}
        for href, label in parser.links:
            url = urljoin(root, href).split("#", 1)[0]
            path = urlsplit(url).path
            if urlsplit(url).netloc == "catalog.yale.edu" and re.fullmatch(pattern, path):
                paths.setdefault(url, label)
        if not paths:
            raise RuntimeError(f"Yale catalog index returned no subject pages: {root}")
        sources.extend({"url": url, "department": label, "catalog_scope": scope}
                       for url, label in sorted(paths.items()))
    sources.append({"url": NURSING_COURSES, "department": "School of Nursing",
                    "catalog_scope": "School of Nursing"})
    return sources


def parse_course_code_title(raw_title: str) -> tuple[str, list[str], str, str]:
    text = raw_title.strip().lstrip("* ").strip()
    matches = list(CODE.finditer(text))
    if not matches or not text[:matches[0].start()].strip() == "":
        return "", [], text, "needs-review"
    codes = [match.group(0).strip() for match in matches]
    # A title can have multiple cross-listed codes, but only codes before the
    # first title separator are identities. Stop if ordinary prose intervenes.
    accepted = [matches[0]]
    for match in matches[1:]:
        between = text[accepted[-1].end():match.start()]
        if re.fullmatch(r"\s*/\s*", between):
            accepted.append(match)
        else:
            break
    codes = [match.group(0).strip() for match in accepted]
    tail = text[accepted[-1].end():]
    tail = re.sub(r"^\s*[,.:;–—-]?\s*", "", tail).strip()
    if not tail:
        return codes[0], codes[1:], text, "needs-review"
    return codes[0], codes[1:], tail, "parsed"


def normalize_course(block: dict[str, str], page: dict[str, str], checked_on: str) -> dict[str, Any]:
    raw_title = block.get("title", "")
    code, aliases, title, parse_status = parse_course_code_title(raw_title)
    description = block.get("description", "")
    fingerprint = hashlib.sha256((code + "\0" + title + "\0" + description).encode()).hexdigest()[:12]
    suffix = re.search(r"([abc])$", code)
    terms = {"a": ["Fall"], "b": ["Spring"], "c": ["Summer"]}.get(suffix.group(1), []) if suffix else []
    if page["catalog_scope"] == "Yale College":
        career = "Undergraduate"
    elif page["catalog_scope"] == "Graduate School of Arts and Sciences":
        career = "Graduate"
    else:
        career = "Nursing course catalog listing"
    return {
        "course_key": f"yale:{code or 'unparsed'}:{fingerprint}",
        "course_record_id": f"YALE:{code or 'unparsed'}:{fingerprint}",
        "institution": "Yale University",
        "code": code or "UNPARSED:" + fingerprint,
        "code_aliases": aliases,
        "title": title,
        "description": description,
        "subject_code": code.split()[0] if code else "",
        "catalog_department": page["department"],
        "departments": [{"name": page["department"], "source_url": page["url"]}],
        "career": career,
        "college": page["catalog_scope"],
        "course_group_id": code,
        "catalog_term_labels": terms,
        "offering_status": "catalog-term-code-indicates-offering" if terms else "not-stated-in-catalog",
        "catalog_year": CATALOG_YEAR,
        "catalog_snapshot_date": checked_on,
        "parse_status": parse_status,
        "source_url": page["url"],
        "source_urls": [page["url"]],
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def import_catalog(*, delay: float = 0.1, checked_on: str | None = None,
                   cache_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    pages = source_pages(delay=delay, cache_dir=cache_dir)
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    source_blocks = 0
    page_counts: list[dict[str, Any]] = []
    for page in pages:
        parser = CourseBlocks()
        parser.feed(get_html(page["url"], delay=delay, cache_dir=cache_dir))
        page_count = 0
        for block in parser.rows:
            if not block.get("title"):
                continue
            row = normalize_course(block, page, checked_on)
            source_blocks += 1
            page_count += 1
            key = (row["code"], row["title"], row["description"])
            prior = grouped.get(key)
            if prior is None:
                grouped[key] = row
            else:
                prior["source_urls"] = sorted(set(prior["source_urls"] + row["source_urls"]))
                prior["departments"] = prior["departments"] + row["departments"]
                prior["code_aliases"] = sorted(set(prior["code_aliases"] + row["code_aliases"]))
                prior["catalog_term_labels"] = sorted(set(prior["catalog_term_labels"] + row["catalog_term_labels"]))
                prior["source_url"] = prior["source_urls"][0]
        page_counts.append({"url": page["url"], "department": page["department"],
                            "catalog_scope": page["catalog_scope"], "course_blocks": page_count})
    rows = list(grouped.values())
    for row in rows:
        row["source_urls"] = sorted(set(row["source_urls"]))
        row["source_url"] = row["source_urls"][0]
        row["departments"] = list({(item["name"], item["source_url"]): item
                                   for item in row["departments"]}.values())
    rows.sort(key=lambda row: (row["subject_code"], row["code"], row["title"]))
    payload = {"institution": "Yale University", "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Yale University",
        "catalog_name": "Yale College Programs of Study, GSAS Programs and Policies, and School of Nursing 2026-27 course listings",
        "catalog_urls": [YCPS_COURSES, GSAS_PROGRAMS, NURSING_COURSES],
        "checked_on": checked_on,
        "source_subject_pages": len(pages),
        "source_course_blocks": source_blocks,
        "deduplicated_course_records": len(rows),
        "duplicate_or_crosslisted_blocks_merged": source_blocks - len(rows),
        "course_page_parse_review_needed": sum(row["parse_status"] != "parsed" for row in rows),
        "term_labels_are_not_section_schedules": True,
        "coverage_note": "Imports Yale College, GSAS degree-granting department pages, and School of Nursing course listings. Other Yale professional-school public bulletins are not represented unless cross-listed on these pages.",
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
    entry = {"file": "yale.json.xz", "institution": payload["institution"],
             "records": len(payload["courses"]), "compressed_bytes": len(compressed),
             "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Yale course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "yale-catalog-2026-27")
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-yale-catalog-cache"))
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args()
    try:
        payload, manifest = import_catalog(delay=args.delay, cache_dir=args.cache_dir)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
