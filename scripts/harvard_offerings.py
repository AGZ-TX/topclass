#!/usr/bin/env python3
"""Import Harvard's public 2026-27 cross-school course-search offerings."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SEARCH_URL = "https://my.harvard.edu/search/"
CATALOG_YEAR = "2026-27"
TERMS = ("2026 Summer", "2026 Fall", "2027 Spring", "2027 Summer")
RESULTS_PER_PAGE = 15
USER_AGENT = "Topclass public catalog research/0.5"
MAX_RESPONSE_BYTES = 6_000_000


class CourseCards(HTMLParser):
    """Extract one record per official public-search card."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, Any]] = []
        self.current: dict[str, Any] | None = None
        self.div_depth = 0
        self.anchor: dict[str, Any] | None = None
        self.in_description = 0
        self.description_depth = 0
        self.badge_depth = 0
        self.instructor_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "div" and "course-card" in classes and self.current is None:
            self.current = {
                "course_id": values.get("data-course-id", ""),
                "course_offer_number": values.get("data-crse-offer-nbr", ""),
                "title": "", "code": "", "school": "", "department": "",
                "description_parts": [], "instructors": [], "course_url": "",
                "route_code": "", "sections_url": "",
            }
            self.div_depth = 1
            return
        if self.current is None:
            return
        if (values.get("data-url") or "").startswith("/course/sections/"):
            self.current["sections_url"] = "https://my.harvard.edu" + values["data-url"]
        if tag == "div":
            self.div_depth += 1
            if "course-description" in classes:
                self.in_description += 1
                self.description_depth = self.div_depth
        if tag == "span" and "badge-light" in classes:
            self.badge_depth += 1
        if tag == "a":
            href = values.get("href", "")
            self.anchor = {"href": href, "class": classes, "parts": []}
            if href.startswith("/instructor/"):
                self.instructor_depth += 1

    def handle_data(self, data: str) -> None:
        if self.current is None:
            return
        if self.anchor is not None:
            self.anchor["parts"].append(data)
        if self.in_description:
            self.current["description_parts"].append(data)
        if self.badge_depth and not self.current["code"]:
            self.current["code"] = " ".join(data.split())

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        if tag == "a" and self.anchor is not None:
            href = self.anchor["href"]
            text = " ".join("".join(self.anchor["parts"]).split())
            if href.startswith("/course/") and not href.startswith("/course/sections/"):
                self.current["course_url"] = "https://my.harvard.edu" + href
                parts = [part for part in urlsplit(href).path.split("/") if part]
                if len(parts) >= 5:
                    self.current["route_code"] = parts[1]
                    self.current["route_term"] = parts[2]
                    self.current["session"] = parts[3]
                    self.current["section"] = parts[4]
            if "hu-multi-sections-title" in self.anchor["class"]:
                self.current["title"] = text
            elif href.startswith("/course/") and not href.startswith("/course/sections/") and not self.current["title"]:
                self.current["title"] = text
            elif href.startswith("/school/"):
                self.current["school"] = text
                self.current["school_code"] = href.rstrip("/").split("/")[-1]
            elif "Department%2FField=" in href or "Department/Field=" in href:
                self.current["department"] = text
            elif href.startswith("/instructor/") and text:
                self.current["instructors"].append(text)
            self.anchor = None
        if tag == "a" and self.instructor_depth:
            self.instructor_depth -= 1
        if tag == "span" and self.badge_depth:
            self.badge_depth -= 1
        if tag == "div":
            if self.in_description and self.div_depth == self.description_depth:
                self.in_description -= 1
            self.div_depth -= 1
            if self.div_depth == 0:
                self.current["code"] = self.current["code"] or self.current["route_code"]
                self.current["description"] = " ".join("".join(self.current.pop("description_parts")).split())
                self.current["instructors"] = sorted(set(self.current["instructors"]))
                self.cards.append(self.current)
                self.current = None
                self.anchor = None
                self.in_description = 0
                self.description_depth = 0
                self.badge_depth = 0
                self.instructor_depth = 0


def get_page(term: str, page: int, *, delay: float = 0,
             cache_dir: Path | None = None) -> dict[str, Any]:
    params = {"q": "", "school": "All", "term": "All", "sort": "subject_catalog",
              "page": str(page), "Term": term}
    url = SEARCH_URL + "?" + urlencode(params)
    cache_path = None
    if cache_dir is not None:
        cache_path = cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))
    if delay:
        time.sleep(delay)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=40) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise RuntimeError(f"Harvard response exceeded {MAX_RESPONSE_BYTES} bytes")
            payload = json.loads(raw)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Harvard public course search failed for {term} page {page}: {exc}") from exc
    if not isinstance(payload.get("hits"), str) or not isinstance(payload.get("total_hits"), int):
        raise RuntimeError(f"Unexpected Harvard course-search response for {term} page {page}")
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def normalized_course(card: dict[str, Any], term: str, checked_on: str,
                      search_url: str) -> dict[str, Any]:
    code = " ".join((card.get("code") or "").split())
    school = " ".join((card.get("school") or "").split())
    title = " ".join((card.get("title") or "").split())
    description = " ".join((card.get("description") or "").split())
    school_code = card.get("school_code", "")
    fingerprint = hashlib.sha256(
        (school_code + "\0" + code + "\0" + title + "\0" + description).encode()
    ).hexdigest()[:12]
    term = (card.get("route_term") or term.replace(" ", "-")).replace("-", " ")
    offering = {
        "term": term,
        "session": card.get("session", ""),
        "section": card.get("section", ""),
        "course_id": card.get("course_id", ""),
        "course_offer_number": card.get("course_offer_number", ""),
        "section_details_url": card.get("sections_url", ""),
        "source_url": card.get("course_url") or search_url,
    }
    return {
        "course_key": f"harvard:{school_code}:{code}:{fingerprint}",
        "course_record_id": f"HARVARD:{school_code}:{code}:{fingerprint}",
        "institution": "Harvard University",
        "code": code,
        "title": title,
        "description": description,
        "subject_code": re.match(r"[A-Za-z]+", code).group(0) if re.match(r"[A-Za-z]+", code) else "",
        "catalog_department": card.get("department", ""),
        "departments": [{"name": card.get("department", "")} ] if card.get("department") else [],
        "career": "Not stated in public cross-school search",
        "college": school,
        "school_code": school_code,
        "course_group_id": card.get("course_id", ""),
        "instructors": card.get("instructors", []),
        "catalog_year": CATALOG_YEAR,
        "catalog_term_labels": [term] if term else [],
        "offering_status": "scheduled-in-public-course-search",
        "term_offerings": [offering],
        "catalog_snapshot_date": checked_on,
        "source_url": card.get("course_url") or search_url,
        "source_urls": [card.get("course_url") or search_url],
        "syllabus_explorer_url": f"https://syllabus.harvard.edu/?course_id={card.get('course_id', '')}",
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "source-access-limited",
        "materials_research_note": "The public course page links to Harvard Syllabus Explorer. Its course API returned HTTP 401 without authentication, so syllabus contents and assigned materials were not verified.",
        "knowledge_processed": False,
    }


def import_offerings(*, terms: tuple[str, ...] = TERMS, delay: float = 0.1,
                     checked_on: str | None = None,
                     cache_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    grouped: dict[str, dict[str, Any]] = {}
    term_stats: list[dict[str, Any]] = []
    raw_cards = 0
    course_identities = Counter()
    for term in terms:
        first = get_page(term, 1, delay=delay, cache_dir=cache_dir)
        total = first["total_hits"]
        pages = (total + RESULTS_PER_PAGE - 1) // RESULTS_PER_PAGE
        received = 0
        term_page_sizes: list[int] = []
        for page_number in range(1, pages + 1):
            page = first if page_number == 1 else get_page(term, page_number, delay=delay, cache_dir=cache_dir)
            if page["total_hits"] != total:
                raise RuntimeError(f"Harvard result count changed while paging {term}")
            parser = CourseCards()
            parser.feed(page["hits"])
            cards = parser.cards
            search_url = SEARCH_URL + "?" + urlencode({
                "q": "", "school": "All", "term": "All", "sort": "subject_catalog",
                "page": str(page_number), "Term": term,
            })
            expected_on_page = min(RESULTS_PER_PAGE, total - received)
            if len(cards) != expected_on_page:
                raise RuntimeError(
                    f"Harvard page count mismatch for {term} page {page_number}: "
                    f"expected {expected_on_page} cards, got {len(cards)}"
                )
            term_page_sizes.append(len(cards))
            for card in cards:
                if not card.get("code") or not card.get("title") or not card.get("school_code"):
                    raise RuntimeError(f"Harvard course card is missing code, title, or school: {card}")
                row = normalized_course(card, term, checked_on, search_url)
                key = row["course_key"]
                offering = row["term_offerings"][0]
                prior = grouped.get(key)
                if prior is None:
                    grouped[key] = row
                else:
                    identity = (offering["term"], offering["session"], offering["section"], offering["course_id"])
                    existing = {(item["term"], item["session"], item["section"], item["course_id"])
                                for item in prior["term_offerings"]}
                    if identity not in existing:
                        prior["term_offerings"].append(offering)
                    prior["source_urls"] = sorted(set(prior["source_urls"] + row["source_urls"]))
                    prior["source_url"] = prior["source_urls"][0]
                    prior["catalog_term_labels"] = sorted(set(prior["catalog_term_labels"] + row["catalog_term_labels"]))
                raw_cards += 1
                received += 1
                course_identities[key] += 1
        if received != total:
            raise RuntimeError(f"Harvard term count mismatch for {term}: expected {total}, got {received}")
        term_stats.append({"term": term, "expected_result_count": total,
                           "fetched_card_count": received, "pages": pages,
                           "page_size_counts": dict(sorted(Counter(term_page_sizes).items()))})
    rows = list(grouped.values())
    for row in rows:
        row["term_offerings"].sort(key=lambda item: (item["term"], item["session"], item["section"]))
    rows.sort(key=lambda row: (row["college"], row["code"], row["title"]))
    payload = {"institution": "Harvard University", "courses": rows}
    manifest = {
        "catalog_year": CATALOG_YEAR,
        "institution": "Harvard University",
        "catalog_name": "Public cross-school course search offerings",
        "catalog_url": "https://my.harvard.edu/search/",
        "checked_on": checked_on,
        "terms": term_stats,
        "source_offering_cards": raw_cards,
        "deduplicated_course_records": len(rows),
        "cross_term_or_section_records_merged": raw_cards - len(rows),
        "pagination_verified_against_official_total_hits": True,
        "expected_search_result_count": sum(row["expected_result_count"] for row in term_stats),
        "course_page_parse_review_needed": 0,
        "degree_requirement_roles_mapped": False,
        "materials_note": "This source is a schedule/course-search feed; it does not establish textbook assignments or prove knowledge use.",
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "harvard.json.xz", "institution": payload["institution"],
             "records": len(payload["courses"]), "compressed_bytes": len(compressed),
             "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Harvard course records from "
          f"{manifest['source_offering_cards']} offering cards to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "harvard-offerings-2026-27")
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-harvard-search-cache"))
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args()
    try:
        payload, manifest = import_offerings(delay=args.delay, cache_dir=args.cache_dir)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
