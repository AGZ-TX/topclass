#!/usr/bin/env python3
"""One-pass, rate-limited scan of publicly linked MIT/CMU course pages."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

import mit_cmu_materials

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data/expansion/mit-cmu-materials-2026-27"
LEDGER_PATH = OUT_DIR / "mit-cmu-materials.json.xz"
MANIFEST_PATH = OUT_DIR / "manifest.json"
MAX_HTML_BYTES = 2_000_000

SKIP_HOSTS = (
    "canvas.cmu.edu", "canvas.andrew.cmu.edu", "piazza.com", "gradescope.com",
    "docs.google.com", "drive.google.com", "forms.gle", "form.jotform.com",
    "tinyurl.com", "bit.ly", "goo.gl", "cmu.box.com",
)
SKIP_EXTENSIONS = (".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".zip")
MATERIAL_WORDS = re.compile(
    r"(?i)(required (?:readings?|texts?|books?|textbooks?|materials)|assigned (?:readings?|texts?|books?|textbooks?|materials)|"
    r"recommended (?:readings?|texts?|books?|textbooks?|materials)|optional (?:readings?|texts?|books?|textbooks?|materials)|reading|textbook|course materials|"
    r"bibliography|references|books for|course readings|papers assigned)"
)
GENERIC_LINKS = {"here", "click here", "read more", "pdf", "download", "website", "course website"}
ISBN_RE = re.compile(r"(?i)\bISBN(?:-10|-13)?\s*[: ]\s*([0-9X-]{10,17})")
EDITION_RE = re.compile(r"(?i)\b((?:\d{1,2}(?:st|nd|rd|th)|first|second|third)\s+(?:edition|ed\.?))\b")


def is_generic_link(label: str) -> bool:
    lowered = label.casefold().strip()
    return lowered in GENERIC_LINKS or "cmu library" in lowered or lowered.startswith("library catalog")


class RedirectBlocked(Exception):
    def __init__(self, target: str, status: int, retry_after: str | None):
        self.target = target
        self.status = status
        self.retry_after = retry_after
        super().__init__(target)


class NoRedirect(HTTPRedirectHandler):
    """Do not follow redirects; the source URL gets one request only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RedirectBlocked(newurl, code, headers.get("Retry-After"))


class MaterialPageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.title_parts: list[str] = []
        self.heading = ""
        self.heading_parts: list[str] = []
        self.capture_title = False
        self.capture_heading = False
        self.full_text: list[str] = []
        self.blocks: list[dict[str, Any]] = []
        self.block: dict[str, Any] | None = None
        self.anchor: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag == "title":
            self.capture_title = True
            self.title_parts = []
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.capture_heading = True
            self.heading_parts = []
        elif tag in {"li", "p", "tr"} and self.block is None:
            self.block = {"tag": tag, "heading": self.heading, "text": [], "links": []}
        if tag == "a" and attrs_dict.get("href"):
            self.anchor = {"href": attrs_dict["href"] or "", "text": []}

    def handle_data(self, data: str) -> None:
        self.full_text.append(data)
        if self.capture_title:
            self.title_parts.append(data)
        if self.capture_heading:
            self.heading_parts.append(data)
        if self.block is not None:
            self.block["text"].append(data)
        if self.anchor is not None:
            self.anchor["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.anchor is not None and tag == "a":
            self.block["links"].append({
                "href": self.anchor["href"],
                "text": mit_cmu_materials.clean_text(" ".join(self.anchor["text"])),
            }) if self.block is not None else None
            self.anchor = None
        if tag == "title" and self.capture_title:
            self.title = mit_cmu_materials.clean_text(" ".join(self.title_parts))
            self.capture_title = False
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self.capture_heading:
            self.heading = mit_cmu_materials.clean_text(" ".join(self.heading_parts))
            self.capture_heading = False
        if self.block is not None and tag == self.block["tag"]:
            self.block["text"] = mit_cmu_materials.clean_text(" ".join(self.block["text"]))
            self.blocks.append(self.block)
            self.block = None


def page_resources(page: dict[str, Any], page_url: str) -> list[dict[str, Any]]:
    resources = []
    for block in page.get("blocks", []):
        text = block.get("text", "")
        heading = block.get("heading", "")
        context = f"{heading} {text}"
        if not MATERIAL_WORDS.search(context):
            continue
        heading_is_material = bool(MATERIAL_WORDS.search(heading))
        block_is_material = bool(re.search(
            r"(?i)(required|assigned|recommended|optional) (readings?|books?|texts?|papers?)|"
            r"(readings?|textbooks?|course materials|bibliography|references) (include|are|for|:)", text))
        if not heading_is_material and not block_is_material:
            continue
        block_links = block.get("links", [])
        links = [link for link in block_links if not is_generic_link(link.get("text", ""))]
        library_links = [link for link in block_links if "library" in link.get("text", "").casefold()]
        role = "optional" if re.search(r"(?i)optional", context) else "not stated"
        if re.search(r"(?i)\bwe will assign|\bassigned (?:chapters|readings?)", text):
            role = "assigned reading/chapters"
        elif re.search(r"(?i)\b(?:read|watch) before\b", text):
            role = "assigned pre-class reading/viewing"
        elif re.search(r"(?i)recommended|not required", context):
            role = "recommended or reference; not required in the catalog/site wording"
        elif re.search(r"(?i)reference", text):
            role = "reference material; assignment status not stated"
        elif "textbook" in heading.casefold() or heading.casefold().strip() == "textbooks":
            role = "listed in a Textbooks section; assignment status not stated"
        elif re.search(r"(?i)(required|assigned)", context):
            role = "required/assigned wording appears; exact role depends on the linked item"
        for link in links:
            title = link["text"]
            source_urls = [link["href"]]
            if len(links) == 1:
                source_urls.extend(item["href"] for item in library_links)
            isbn_match = ISBN_RE.search(text)
            edition_match = EDITION_RE.search(text)
            identity_basis = (isbn_match.group(1) if isbn_match else
                              f"{title}\0{edition_match.group(1) if edition_match else ''}")
            resources.append({
                "material_identity_key": hashlib.sha256(normalize(identity_basis).encode()).hexdigest()[:20],
                "resource_type": "linked reading/resource item",
                "exact_source_title": title,
                "citation": text[:600] if title.casefold() in text.casefold() else title,
                "edition": edition_match.group(1) if edition_match else None,
                "isbn": isbn_match.group(1) if isbn_match else None,
                "identity_basis": "ISBN" if isbn_match else "title and stated edition" if edition_match else "title candidate; edition/ISBN not found",
                "bibliographic_identity_confirmed": bool(isbn_match),
                "assignment_role": role,
                "assigned_or_suggested": role,
                "source_url": link["href"],
                "source_urls": list(dict.fromkeys(source_urls)),
                "evidence_excerpt": text[:260],
                "evidence_location": f"{page.get('title') or page_url} / {heading or block.get('tag')}",
            })
        negative_book_statement = bool(re.search(r"(?i)(no|without) (?:a )?(?:required )?(?:textbook|book)(?: is|required)?\b", text))
        if not links and block_is_material and text and not negative_book_statement:
            resources.append({
                "material_identity_key": hashlib.sha256(
                    (page_url + "\0" + heading + "\0" + text).encode()).hexdigest()[:20],
                "resource_type": "course-site material entry; exact title not supplied",
                "exact_source_title": None,
                "citation": None,
                "assignment_role": role,
                "assigned_or_suggested": role,
                "source_url": page_url,
                "evidence_excerpt": text[:260],
                "evidence_location": f"{page.get('title') or page_url} / {heading or block.get('tag')}",
            })
    return resources


def skip_reason(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return "unvisited: source URL is HTTP-only; no scheme upgrade attempted"
    host = (parsed.hostname or "").casefold()
    if any(host == blocked or host.endswith("." + blocked) for blocked in SKIP_HOSTS):
        return "unvisited: login, form, cloud-file, forum, or short-link endpoint"
    if host == "coursecatalog.web.cmu.edu":
        return "unvisited: duplicate of the catalog source already imported and screened"
    if parsed.path.casefold().endswith(SKIP_EXTENSIONS):
        return "unvisited: direct binary file; no file was downloaded"
    if re.search(r"(?i)/(login|signin|oauth|auth)(/|$)", parsed.path):
        return "unvisited: authentication endpoint"
    return None


def linked_courses(catalogs: dict[str, dict[str, Any]]) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    mapping: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_urls = set()
    for institution_key in ("MIT", "CMU"):
        for course in catalogs[institution_key]["courses"]:
            for url in mit_cmu_materials.urls_in_description(course.get("description", "")):
                all_urls.add(url)
                mapping[url].append({
                    "institution_key": institution_key,
                    "course_key": course["course_key"],
                    "course_code": course["code"],
                    "course_title": course["title"],
                    "source_url": course["source_url"],
                })
    return mapping, [{"url": url, "courses": mapping[url]} for url in sorted(all_urls)]


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", ascii_text)


def page_is_course_specific(result: dict[str, Any], association: dict[str, Any],
                            association_count: int) -> bool:
    raw_identifiers = result.get("title", "") + " " + urlparse(result["source_url"]).path
    page_identifiers = normalize(raw_identifiers)
    code = normalize(association.get("course_code", ""))
    title = normalize(association.get("course_title", ""))
    if ((code and len(code) >= 5 and code in page_identifiers)
            or (title and len(title) >= 12 and title in page_identifiers)):
        return True
    original_code = association.get("course_code", "")
    split_code = re.match(r"^([A-Z0-9]+-)([0-9]{3})$", original_code, re.I)
    if split_code and re.search(
            re.escape(split_code.group(1)) + r"[0-9]{3}/" + re.escape(split_code.group(2)),
            raw_identifiers, re.I):
        return True
    generic_index = re.search(r"(?i)(course descriptions|course catalog|/academics/courses/?$|/courses/?$)",
                              result.get("title", "") + " " + urlparse(result["source_url"]).path)
    return association_count == 1 and not generic_index


def source_term_context(page: dict[str, Any]) -> dict[str, str | None]:
    value = f"{page.get('title', '')} {page.get('source_url', '')}"
    patterns = [
        (re.compile(r"(?i)\b([FS])\s?(20\d{2})\b"), "abbrev-long"),
        (re.compile(r"(?i)\b([FS])\s?(\d{2})\b"), "short"),
        (re.compile(r"(?i)\b(Fall|Spring|Summer)\s?(20\d{2})\b"), "long"),
        (re.compile(r"(?i)\b(20\d{2})[-_ ](fall|spring|summer)\b"), "reverse"),
    ]
    for pattern, kind in patterns:
        match = pattern.search(value)
        if not match:
            continue
        if kind == "abbrev-long":
            term = {"F": "Fall", "S": "Spring"}[match.group(1).upper()]
            year = int(match.group(2))
        elif kind == "short":
            term = {"F": "Fall", "S": "Spring"}[match.group(1).upper()]
            year = 2000 + int(match.group(2))
        elif kind == "long":
            term, year = match.group(1).title(), int(match.group(2))
        else:
            year, term = int(match.group(1)), match.group(2).title()
        catalog_match = (year == 2026 and term in {"Fall", "Summer"}) or (year == 2027 and term in {"Spring", "Summer"})
        return {"source_term": f"{term} {year}",
                "catalog_year_applicability": "matches-2026-27" if catalog_match else "historical-or-prior-to-2026-27"}
    return {"source_term": None, "catalog_year_applicability": "term-not-established"}


def non_material_reason(candidate: dict[str, Any]) -> str | None:
    """Identify linked labels that name teaching activities/models, not sources."""
    title = normalize(candidate.get("exact_source_title") or "").strip(" .,:;-'\"“”()")
    exact_activity = re.compile(
        r"(?i)(?:the )?(?:flipped classroom(?: model| of instruction)?|"
        r"one[- ]minute papers?|minute papers?|surveys?|assessments?|"
        r"quizzes?|exams?|homework|course evaluations?|peer evaluations?|"
        r"participation|attendance)"
    )
    if title and exact_activity.fullmatch(title):
        return "The linked label names a teaching method or course activity, not an individually identified learning resource."
    excerpt = candidate.get("evidence_excerpt", "")
    location = candidate.get("evidence_location", "")
    if (re.search(r"(?i)\bAssessments?\b", location) and
            re.search(r"(?i)(?:ungraded.{0,80}(?:survey|one[- ]minute paper)|"
                      r"(?:survey|one[- ]minute paper).{0,80}ungraded|"
                      r"flipped classroom model of instruction)", excerpt)):
        return "The linked label appears in assessment or instructional-model prose, not as a reading/resource citation."
    return None


def sanitize_site_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove course-directory links that a broad heading misclassified as reading items."""
    material_context = re.compile(r"(?i)(reading|textbook|book|paper|slide|video|syllabus|bibliograph|reference|material|resource)")
    for page in results:
        page["source_term_context"] = source_term_context(page)
        is_course_directory = bool(re.search(r"(?i)(course descriptions|/academics/courses/?$)",
                                             page.get("title", "") + " " + urlparse(page["source_url"]).path))
        if is_course_directory:
            page["resource_candidates"] = []
            page["status"] = "checked-no-material-entry"
            page["note"] = "This is a general course directory; its linked course-title entries are not course reading/material records."
            continue
        candidates = []
        excluded = list(page.get("excluded_non_material_evidence", []))
        for candidate in page.get("resource_candidates", []):
            source_url = candidate.get("source_url", "")
            parsed_source = urlparse(source_url)
            if parsed_source.hostname in {"google.com", "www.google.com"} and parsed_source.path == "/url":
                target = parse_qs(parsed_source.query).get("q", [""])[0]
                candidate["listed_destination_url_not_opened"] = target or None
                candidate["source_urls"] = [page["source_url"]]
                candidate["source_url"] = page["source_url"]
                candidate["source_link_followup_status"] = "not-researched; Google redirect was not followed"
            elif parsed_source.hostname and any(
                    parsed_source.hostname == host or parsed_source.hostname.endswith("." + host)
                    for host in ("drive.google.com", "docs.google.com", "cmu.box.com")):
                candidate["source_link_followup_status"] = "not-researched; cloud document was not opened"
            title = (candidate.get("exact_source_title") or "").casefold()
            context = f"{candidate.get('evidence_location', '')} {candidate.get('evidence_excerpt', '')}"
            if "cmu library" in title or title.startswith("2nd edition in the cmu library"):
                sibling = next((item for item in candidates
                                if item.get("evidence_excerpt") == candidate.get("evidence_excerpt")
                                and item.get("exact_source_title")), None)
                if sibling:
                    sibling.setdefault("source_urls", [sibling["source_url"]])
                    if candidate.get("source_url") not in sibling["source_urls"]:
                        sibling["source_urls"].append(candidate["source_url"])
                continue
            exclusion_reason = non_material_reason(candidate)
            if exclusion_reason:
                excluded.append({
                    "evidence_type": "course assessment/pedagogy statement",
                    "course_page_link_label": candidate.get("exact_source_title"),
                    "source_url": page["source_url"],
                    "source_urls": candidate.get("source_urls", [page["source_url"]]),
                    "listed_destination_url_not_opened": candidate.get("listed_destination_url_not_opened"),
                    "evidence_excerpt": candidate.get("evidence_excerpt", ""),
                    "evidence_location": candidate.get("evidence_location", ""),
                    "recurrence_eligible": False,
                    "exclusion_reason": exclusion_reason,
                })
                continue
            term = page["source_term_context"]
            candidate["source_term_context"] = term
            candidate.setdefault("recurrence_eligible", bool(candidate.get("exact_source_title")))
            if term["catalog_year_applicability"] == "historical-or-prior-to-2026-27":
                candidate["current_2026_27_assignment_confirmed"] = False
            assignment_context = f"{candidate.get('evidence_location', '')} {candidate.get('evidence_excerpt', '')}"
            if re.search(r"(?i)\bread before\b", assignment_context):
                candidate["assignment_role"] = "assigned pre-class reading"
            elif re.search(r"(?i)\bwatch before\b", assignment_context):
                candidate["assignment_role"] = "assigned pre-class viewing"
            elif re.search(r"(?i)we will assign multiple chapters", assignment_context):
                candidate["assignment_role"] = "assigned chapters"
            elif re.search(r"(?i)no (?:required )?textbook", assignment_context):
                candidate["assignment_role"] = "no required textbook; page says slides/references are provided, titles not stated"
            elif re.search(r"(?i)not required,? but reading .*assignments? .*drawn from this book", assignment_context):
                candidate["assignment_role"] = "used for reading/homework; purchase not required"
            elif re.search(r"(?i)recommended textbooks|recommended but not required|references you may find useful", assignment_context):
                candidate["assignment_role"] = "recommended reference; not required"
            elif re.search(r"(?i)reference text|concise reference", assignment_context):
                candidate["assignment_role"] = "reference text; assignment status not stated"
            elif re.search(r"(?i)optional readings?", assignment_context):
                candidate["assignment_role"] = "optional reading material"
            elif "textbooks" in candidate.get("evidence_location", "").casefold():
                candidate["assignment_role"] = "listed in a Textbooks section; assignment status not stated"
            if not candidate.get("exact_source_title") and not material_context.search(context):
                continue
            candidates.append(candidate)
        page["resource_candidates"] = candidates
        if excluded:
            # Preserve source wording for audit, outside the named-resource set.
            unique = {}
            for item in excluded:
                key = (item.get("evidence_type"), item.get("evidence_excerpt"),
                       item.get("evidence_location"))
                unique[key] = item
            page["excluded_non_material_evidence"] = list(unique.values())
        if page.get("status") == "material-evidence-found" and not candidates:
            page["status"] = "checked-no-material-entry"
            page["note"] = ("The page text contained no individually named course materials after screening its list blocks. "
                             "Assessment/pedagogy excerpts, if present, are retained separately as non-resource evidence.")
    return results


def matching_course_keys(page_text: str, associations: list[dict[str, Any]]) -> tuple[list[str], bool]:
    if len(associations) == 1:
        return [associations[0]["course_key"]], False
    page_norm = normalize(page_text)
    matched = []
    for course in associations:
        code = normalize(course["course_code"])
        title = normalize(course["course_title"])
        if (code and len(code) >= 5 and code in page_norm) or (title and len(title) >= 12 and title in page_norm):
            matched.append(course["course_key"])
    return matched, not matched


def fetch_page(url: str, timeout: int) -> dict[str, Any]:
    request = Request(url, headers={
        "User-Agent": "Topclass public course-site review (read-only; source URLs recorded)",
        "Accept": "text/html,application/xhtml+xml,text/plain",
    })
    opener = build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            result = {"source_url": url, "status": "checked", "http_status": status,
                      "final_url": response.geturl(), "content_type": content_type,
                      "title": "", "resource_candidates": [], "evidence_excerpt": ""}
            if response.headers.get("Retry-After"):
                result["status"] = "rate-limited"
                result["retry_after_seen"] = True
                return result
            if status == 429:
                result["status"] = "rate-limited"
                return result
            if response.headers.get("Content-Length", "").isdigit() and int(response.headers["Content-Length"]) > MAX_HTML_BYTES:
                result["status"] = "source-access-limited"
                result["note"] = "Response exceeds the 2 MB HTML read cap; body was not read."
                return result
            if not any(content_type.casefold().startswith(t) for t in ("text/html", "application/xhtml+xml", "text/plain")):
                result["status"] = "source-access-limited"
                result["note"] = "Response is not HTML/text; body was not read."
                return result
            body = response.read(MAX_HTML_BYTES + 1)
            if len(body) > MAX_HTML_BYTES:
                result["status"] = "source-access-limited"
                result["note"] = "Response exceeds the 2 MB HTML read cap; body was not parsed."
                return result
            parser = MaterialPageParser()
            parser.feed(body.decode("utf-8", "replace"))
            page = {"title": parser.title, "blocks": parser.blocks}
            full_text = mit_cmu_materials.clean_text(" ".join(parser.full_text))
            result["title"] = parser.title
            result["resource_candidates"] = page_resources(page, response.geturl())
            result["evidence_excerpt"] = full_text[:260]
            result["full_text_for_match"] = full_text
            if re.search(r"(?i)(sign in to continue|log in to view|please log in|authentication required)", full_text):
                result["status"] = "source-access-limited"
                result["note"] = "Page content indicates authentication is required; no login attempted."
                result["resource_candidates"] = []
            elif result["resource_candidates"]:
                result["status"] = "material-evidence-found"
            else:
                result["status"] = "checked-no-material-entry"
            return result
    except RedirectBlocked as exc:
        result = {"source_url": url, "status": "source-access-limited",
                "http_status": exc.status,
                "note": "Redirect to a different host or non-HTTPS URL was not followed.",
                "redirect_target": exc.target}
        if exc.retry_after:
            result["status"] = "rate-limited"
            result["retry_after_seen"] = True
        return result
    except HTTPError as exc:
        result = {"source_url": url, "status": "source-access-limited",
                  "http_status": exc.code, "note": f"HTTP {exc.code}; no retry."}
        if exc.code == 429 or exc.headers.get("Retry-After"):
            result["status"] = "rate-limited"
            result["retry_after_seen"] = bool(exc.headers.get("Retry-After"))
        return result
    except (URLError, TimeoutError, OSError) as exc:
        return {"source_url": url, "status": "source-access-limited",
                "note": f"Request failed once ({type(exc).__name__}); no retry."}


def write_progress(path: Path, results: list[dict[str, Any]], requests_sent: int,
                   eligible_total: int, stopped_reason: str = "") -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"pages": results, "requests_sent": requests_sent,
                                "eligible_total": eligible_total,
                                "stopped_reason": stopped_reason},
                               ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8")
    temp.replace(path)


def scan_sites(url_rows: list[dict[str, Any]], progress_path: Path,
               delay: float = 1.0, timeout: int = 12) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    results = []
    blocked_hosts: set[str] = set()
    last_request: dict[str, float] = {}
    eligible = []
    requests_sent = 0
    for entry in url_rows:
        url = entry["url"]
        reason = skip_reason(url)
        if reason:
            results.append({"source_url": url, "status": "not-researched",
                            "note": reason, "associated_courses": entry["courses"]})
        else:
            eligible.append(entry)
    write_progress(progress_path, results, 0, len(eligible))
    stopped = ""
    for index, entry in enumerate(eligible, 1):
        url = entry["url"]
        host = (urlparse(url).hostname or "").casefold()
        if host in blocked_hosts:
            results.append({"source_url": url, "status": "not-researched",
                            "note": "Not requested after an access-denied response from the same host.",
                            "associated_courses": entry["courses"]})
            write_progress(progress_path, results, requests_sent, len(eligible))
            continue
        previous = last_request.get(host)
        if previous is not None:
            wait = delay - (time.monotonic() - previous)
            if wait > 0:
                time.sleep(wait)
        last_request[host] = time.monotonic()
        requests_sent += 1
        result = fetch_page(url, timeout)
        result["associated_courses"] = entry["courses"]
        page_text = result.get("full_text_for_match", "")
        if page_text:
            matched, ambiguous = matching_course_keys(page_text, entry["courses"])
        elif len(entry["courses"]) == 1:
            # The official catalog itself directly links this unique course to the URL.
            matched, ambiguous = [entry["courses"][0]["course_key"]], False
        else:
            matched, ambiguous = [], len(entry["courses"]) > 1
        result["matched_course_keys"] = matched
        result["course_page_match_ambiguous"] = ambiguous
        result.pop("full_text_for_match", None)
        results.append(result)
        write_progress(progress_path, results, requests_sent, len(eligible))
        if result["status"] == "source-access-limited" and result.get("http_status") in {401, 403}:
            blocked_hosts.add(host)
        if result["status"] == "rate-limited" or result.get("retry_after_seen"):
            stopped = f"Stopped on rate-limit signal from {host}; no retries or further requests were made."
            for remaining in eligible[index:]:
                results.append({"source_url": remaining["url"], "status": "not-researched",
                                "note": "Not requested after scan stopped on a rate-limit signal.",
                                "associated_courses": remaining["courses"]})
            write_progress(progress_path, results, requests_sent, len(eligible), stopped)
            break
        if index % 10 == 0:
            print(f"Checked {index}/{len(eligible)} eligible linked pages; {len(results)} URLs classified.", flush=True)
    summary = {
        "unique_urls": len(url_rows),
        "eligible_urls_before_scan": len(eligible),
        "requests_sent": requests_sent,
        "classified_urls": len(results),
        "status_counts": dict(sorted(Counter(row["status"] for row in results).items())),
        "hosts_blocked_after_401_403": sorted(blocked_hosts),
        "stopped_reason": stopped,
        "minimum_same_host_delay_seconds": delay,
        "timeout_seconds_per_request": timeout,
        "requests_retried": 0,
        "requests_retried_within_replacement_pass": 0,
        "redirects_followed": 0,
        "response_body_cap_bytes": MAX_HTML_BYTES,
    }
    return results, summary


def enrich_ledger(ledger: dict[str, Any], scan_results: list[dict[str, Any]],
                  checked_on: str) -> dict[str, Any]:
    scan_results = sanitize_site_results(scan_results)
    rows_by_key = {row["course_key"]: row for row in ledger["courses"]}
    status_by_course: dict[str, list[str]] = defaultdict(list)
    for result in scan_results:
        result_id = hashlib.sha256(result["source_url"].casefold().encode()).hexdigest()[:16]
        matched = set(result.get("matched_course_keys", []))
        associations = result.get("associated_courses", [])
        if not matched and len(associations) == 1:
            matched = {associations[0]["course_key"]}
        for association in associations:
            key = association["course_key"]
            row = rows_by_key[key]
            page_specific = page_is_course_specific(result, association, len(associations))
            is_matched = key in matched and page_specific
            check_status = result["status"]
            if check_status in {"checked-no-material-entry", "material-evidence-found"} and not is_matched:
                check_status = "ambiguous" if not page_specific else "not-researched"
            check = {
                "source_url": result["source_url"],
                "status": check_status,
                "page_title": result.get("title", ""),
                "http_status": result.get("http_status"),
                "source_result_id": result_id,
                "course_specific_match": is_matched,
                "source_term_context": result.get("source_term_context"),
                "checked_on": checked_on if result["status"] not in {"not-researched"} else None,
                "note": result.get("note", ""),
            }
            row.setdefault("linked_course_site_checks", []).append(check)
            if is_matched or check_status in {"ambiguous", "source-access-limited"}:
                status_by_course[key].append(check_status)
            if is_matched:
                for statement in result.get("excluded_non_material_evidence", []):
                    evidence = statement.get("evidence_excerpt", "")
                    evidence_location = statement.get("evidence_location", "")
                    identity = hashlib.sha256(
                        (result["source_url"] + "\0" + evidence_location + "\0" + evidence).encode()
                    ).hexdigest()[:20]
                    if any(item.get("material_identity_key") == identity for item in row["materials"]):
                        continue
                    row["materials"].append({
                        "material_identity_key": identity,
                        "resource_type": statement.get("evidence_type", "course-site non-resource evidence"),
                        "exact_source_title": None,
                        "citation": None,
                        "assignment_role": "not an assigned reading/resource",
                        "assigned_or_suggested": "Course assessment/pedagogy statement; not a reading/resource.",
                        "source_url": result["source_url"],
                        "source_page_url": result["source_url"],
                        "source_urls": list(dict.fromkeys(statement.get("source_urls", [result["source_url"]]))),
                        "listed_destination_url_not_opened": statement.get("listed_destination_url_not_opened"),
                        "evidence_excerpt": evidence,
                        "evidence_location": f"Linked course page: {evidence_location}",
                        "evidence_scope": statement.get(
                            "exclusion_reason", "Generic course assessment/pedagogy evidence; not a named resource."),
                        "recurrence_eligible": False,
                    })
                for material in result.get("resource_candidates", []):
                    candidate = dict(material)
                    candidate["evidence_location"] = f"Linked course page: {candidate['evidence_location']}"
                    cited_source = material.get("source_url") or result["source_url"]
                    candidate["source_url"] = result["source_url"]
                    candidate["source_page_url"] = result["source_url"]
                    candidate["source_urls"] = list(dict.fromkeys(
                        material.get("source_urls", [cited_source]) + [cited_source, result["source_url"]]))
                    evidence = candidate.get("evidence_excerpt", "")
                    title = candidate.get("exact_source_title") or ""
                    if title and title.casefold() in evidence.casefold():
                        candidate["citation"] = evidence[:600]
                    isbn_match = ISBN_RE.search(evidence)
                    edition_match = EDITION_RE.search(evidence)
                    candidate["isbn"] = isbn_match.group(1) if isbn_match else candidate.get("isbn")
                    candidate["edition"] = edition_match.group(1) if edition_match else candidate.get("edition")
                    identity_basis = ("isbn:" + candidate["isbn"] if candidate.get("isbn") else
                                      "title:" + normalize(title) + "|edition:" + normalize(candidate.get("edition") or ""))
                    candidate["material_identity_key"] = hashlib.sha256(identity_basis.encode()).hexdigest()[:20]
                    candidate["identity_is_bibliographically_confirmed"] = bool(candidate.get("isbn"))
                    candidate.setdefault("recurrence_eligible", bool(title))
                    candidate["material_link_followup_status"] = "not-researched; external item URL was recorded but not opened"
                    candidate["assignment_role"] = candidate.get("assignment_role", "not stated in page")
                    candidate["assigned_or_suggested"] = candidate.get("assigned_or_suggested", "Listed on linked course page; assignment status not inferred.")
                    row["materials"].append(candidate)
                    row["status"] = "found"
                    row["status_scope"] = "official_catalog_description_and_linked_course_site"
                    row["gaps"] = [gap for gap in row["gaps"] if "no named book citation" not in gap.casefold()]
    for key, statuses in status_by_course.items():
        row = rows_by_key[key]
        row["course_specific_material_search_status"] = (
            "found" if "material-evidence-found" in statuses
            else "source-access-limited" if "source-access-limited" in statuses
            else "ambiguous" if "ambiguous" in statuses
            else "searched-no-public-material" if "checked-no-material-entry" in statuses
            else "not-researched")
    return ledger


def write_enriched(ledger: dict[str, Any], scan_results: list[dict[str, Any]],
                   summary: dict[str, Any], checked_on: str) -> None:
    scan_results = sanitize_site_results(scan_results)
    summary["status_counts"] = dict(sorted(Counter(row["status"] for row in scan_results).items()))
    summary["course_pages_with_material_evidence"] = sum(row["status"] == "material-evidence-found" for row in scan_results)
    summary["course_pages_checked_without_material_entries"] = sum(row["status"] == "checked-no-material-entry" for row in scan_results)
    # Page excerpts and resource links are stored once here; course rows point to them.
    site_payload = {"checked_on": checked_on, "pages": scan_results}
    site_raw = (json.dumps(site_payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    site_compressed = lzma.compress(site_raw, preset=6)
    (OUT_DIR / "linked-course-site-checks.json.xz").write_bytes(site_compressed)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["course_site_scan"] = summary
    manifest["course_site_page_evidence_file"] = "linked-course-site-checks.json.xz"
    manifest["consolidated_course_status_counts"] = dict(sorted(Counter(
        row["status"] for row in ledger["courses"]).items()))
    manifest["course_site_followup_row_status_counts"] = dict(sorted(Counter(
        row.get("course_specific_material_search_status", "not-researched")
        for row in ledger["courses"]).items()))
    all_materials = [item for row in ledger["courses"] for item in row.get("materials", [])]
    site_materials = [item for item in all_materials
                      if item.get("evidence_location", "").startswith("Linked course page")]
    named_materials = [item for item in all_materials if item.get("exact_source_title")]
    manifest["consolidated_material_record_count"] = len(all_materials)
    manifest["consolidated_named_material_record_count"] = len(named_materials)
    manifest["consolidated_recurrence_eligible_named_material_record_count"] = sum(
        bool(item.get("recurrence_eligible")) for item in named_materials)
    manifest["consolidated_unique_named_material_identity_candidates"] = len({
        item["material_identity_key"] for item in named_materials if item.get("material_identity_key")
    })
    manifest["linked_course_site_material_record_count"] = len(site_materials)
    manifest["linked_course_site_named_material_record_count"] = sum(
        bool(item.get("exact_source_title")) for item in site_materials)
    ledger_raw = (json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    ledger_compressed = lzma.compress(ledger_raw, preset=6)
    ledger_entry = {"file": "mit-cmu-materials.json.xz", "records": len(ledger["courses"]),
                    "compressed_bytes": len(ledger_compressed),
                    "compressed_sha256": hashlib.sha256(ledger_compressed).hexdigest()}
    manifest["files"] = [
        ledger_entry,
        {"file": "linked-course-site-checks.json.xz", "records": len(scan_results),
         "compressed_bytes": len(site_compressed),
         "compressed_sha256": hashlib.sha256(site_compressed).hexdigest()},
    ]
    (LEDGER_PATH).write_bytes(ledger_compressed)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delay", type=float, default=1.0, help="minimum seconds between requests to the same host")
    parser.add_argument("--timeout", type=int, default=12)
    parser.add_argument("--apply-saved-results", action="store_true",
                        help="reconcile an existing persisted site scan without making network requests")
    parser.add_argument("--summary-file", type=Path,
                        help="saved scan summary JSON used with --apply-saved-results")
    args = parser.parse_args()
    output_checks = OUT_DIR / "linked-course-site-checks.json.xz"
    progress_path = OUT_DIR / "course-site-scan-progress.json"
    if args.apply_saved_results:
        if not output_checks.exists() or not args.summary_file or not args.summary_file.exists():
            parser.exit(1, "ERROR: saved site results and --summary-file are required; no network requests made.\n")
        with lzma.open(LEDGER_PATH, "rt", encoding="utf-8") as stream:
            ledger = json.load(stream)
        with lzma.open(output_checks, "rt", encoding="utf-8") as stream:
            site_payload = json.load(stream)
        summary = json.loads(args.summary_file.read_text(encoding="utf-8"))
        ledger = enrich_ledger(ledger, site_payload["pages"], site_payload["checked_on"])
        write_enriched(ledger, site_payload["pages"], summary, site_payload["checked_on"])
        print("Reconciled saved course-site evidence without network requests.", flush=True)
        return 0
    if output_checks.exists():
        parser.exit(1, f"ERROR: site scan already exists; refusing to retry course URLs: {output_checks}\n")
    if progress_path.exists():
        parser.exit(1, f"ERROR: incomplete site-scan checkpoint exists; refusing to re-request URLs: {progress_path}\n")
    catalogs = {"MIT": mit_cmu_materials.load_catalog(mit_cmu_materials.MIT_FILE, "MIT"),
                "CMU": mit_cmu_materials.load_catalog(mit_cmu_materials.CMU_FILE, "CMU")}
    with lzma.open(LEDGER_PATH, "rt", encoding="utf-8") as stream:
        ledger = json.load(stream)
    _, url_rows = linked_courses(catalogs)
    # The 10-703 link was already tested once via the public course URL and returned 404.
    # Preserve that result and never request it again.
    prechecked_url = "https://cmudeeprl.github.io/703website/"
    scan_input = [item for item in url_rows if item["url"] != prechecked_url]
    results, summary = scan_sites(scan_input, progress_path, args.delay, args.timeout)
    associations = next((item["courses"] for item in url_rows if item["url"] == prechecked_url), [])
    results.append({
        "source_url": prechecked_url,
        "status": "source-access-limited",
        "http_status": 404,
        "title": "",
        "resource_candidates": [],
        "evidence_excerpt": "",
        "associated_courses": associations,
        "matched_course_keys": [row["course_key"] for row in associations],
        "course_page_match_ambiguous": False,
        "note": "Previously checked on 2026-09-27; HTTP 404. Not requested again.",
    })
    write_progress(progress_path, results, summary["requests_sent"], summary["eligible_urls_before_scan"],
                   summary.get("stopped_reason", ""))
    summary["unique_urls"] = len(url_rows)
    summary["prechecked_urls_not_retried"] = 1
    summary["replacement_pass_due_to_prior_unpersisted_results"] = True
    summary["prior_pass_page_results_persisted"] = False
    summary["site_requests_in_this_replacement_pass_per_url"] = "at most one; no retries"
    summary["classified_urls"] = len(results)
    summary["status_counts"] = dict(sorted(Counter(row["status"] for row in results).items()))
    checked_on = date.today().isoformat()
    ledger = enrich_ledger(ledger, results, checked_on)
    write_enriched(ledger, results, summary, checked_on)
    progress_path.unlink(missing_ok=True)
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
