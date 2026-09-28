#!/usr/bin/env python3
"""Retrieve public Brown Bookstore course-material adoptions for Fall 2026."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from .materials_ledger import canonical_isbn
except ImportError:
    from materials_ledger import canonical_isbn

ROOT = Path(__file__).resolve().parents[1]
API_URL = (
    "https://www.shopbrown.com/sca-dev-2022-1-0/extensions/"
    "CampusStores/AdoptionSearchExtension/1.2.6/services/AdoptionSearch.Service.ss"
)
BOOKSTORE_URL = "https://www.shopbrown.com/adoption-search"
CATALOG_PATH = ROOT / "data/expansion/brown-cab-2026-27/brown-courses.json.xz"
MATERIALS_PATH = ROOT / "data/expansion/brown-cab-2026-27/brown-materials.json.xz"
MANIFEST_PATH = ROOT / "data/expansion/brown-cab-2026-27/manifest.json"
TERM_CODE = "202610"
TERM_LABEL = "2026 Fall Brown"
SCHOOL_LABEL = "Brown University"
CHECKED_ON = date.today().isoformat()
MAX_RESPONSE_BYTES = 4_000_000
USER_AGENT = "Topclass course-material research/1.0 (public catalog evidence)"


class BrownBookstoreClient:
    def __init__(self, opener: Callable[..., Any] = urlopen, delay: float = 0.15):
        self.opener = opener
        self.delay = delay

    def fetch(self, params: dict[str, str]) -> Any:
        url = API_URL + "?" + urlencode(params)
        request = Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Referer": BOOKSTORE_URL,
            "Origin": "https://www.shopbrown.com",
            "X-SC-Touchpoint": "shopping",
            "X-Requested-With": "XMLHttpRequest",
        })
        try:
            with self.opener(request, timeout=30) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except (HTTPError, URLError, TimeoutError) as exc:
            raise RuntimeError(f"Brown Bookstore request failed: {exc}") from exc
        finally:
            if self.delay:
                time.sleep(self.delay)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise RuntimeError("Brown Bookstore response exceeded the size limit")
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Brown Bookstore returned a non-JSON response") from exc

    def options(self, *, school: str, term: str, department: str = "", catalog_number: str = "") -> list[dict[str, str]]:
        response = self.fetch({
            "searchAdoptionParameters": "true",
            "isAllowed": "true",
            "school": school,
            "term": term,
            **({"department": department} if department else {}),
            **({"catalogNmbr": catalog_number} if catalog_number else {}),
        })
        payload = response.get("adoptionSearchParam") if isinstance(response, dict) else None
        options = payload.get("Options") if isinstance(payload, dict) else None
        return [option for option in options or [] if isinstance(option, dict)]

    def adoptions(self, class_ids: list[str]) -> list[dict[str, Any]]:
        if not class_ids:
            return []
        response = self.fetch({"searchAdoptions": "true", "ccId": ",".join(class_ids)})
        if not isinstance(response, list):
            raise RuntimeError("Brown Bookstore adoption search did not return a list")
        return [row for row in response if isinstance(row, dict)]


def read_xz_json(path: Path) -> dict[str, Any]:
    return json.loads(lzma.decompress(path.read_bytes()).decode("utf-8"))


def write_xz_json(path: Path, value: Any) -> tuple[int, str]:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = lzma.compress(raw, preset=9)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compressed)
    return len(compressed), hashlib.sha256(compressed).hexdigest()


def course_number(code: str, subject_code: str) -> str:
    prefix = subject_code + " "
    return code[len(prefix):].strip() if code.startswith(prefix) else ""


def term_sections(course: dict[str, Any], term_code: str = TERM_CODE) -> list[dict[str, Any]]:
    return [section for offering in course.get("term_offerings", [])
            if str(offering.get("term_code")) == term_code
            for section in offering.get("sections", [])]


def should_stop_after_error(error: str) -> bool:
    folded = error.casefold()
    return any(token in folded for token in ("429", "too many requests", "usage limit", "403", "forbidden"))


def source_url(crn: str) -> str:
    return ("https://www.shopbrown.com/#adoption-search-adapter?"
            f"crn={crn}&tc={TERM_CODE}&schid=1")


def normalize_identity_code(value: str) -> str:
    return " ".join(str(value or "").casefold().split())


def normalize_identity_title(value: str) -> str:
    text = str(value or "").casefold().replace("&", " and ").replace("+", " and ")
    text = re.sub(r"\brsrch\b", "research", text)
    text = re.sub(r"\band\b", " ", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def normalize_item(course_key: str, crn: str, item: dict[str, Any]) -> dict[str, Any]:
    title = str(item.get("longTitle") or item.get("shortTitle") or item.get("itemDisplayName") or "").strip()
    raw_isbn = str(item.get("isbn") or "").strip()
    valid_isbn = canonical_isbn(raw_isbn)
    evidence = {
        "title": title,
        "author": str(item.get("bookAuthor") or ""),
        "edition": str(item.get("bookEdition") or ""),
        "isbn": raw_isbn,
        "courseMaterialRequirement": str(item.get("courseMaterialRequirement") or ""),
        "itemType": str(item.get("itemType") or ""),
        "isBook": str(item.get("isBook") or ""),
    }
    return {
        "material_id": f"brown-store:{TERM_CODE}:{crn}:{item.get('itemId') or item.get('internalid') or title}",
        "resource_type": "book" if str(item.get("isBook") or "").upper() == "T" else "Brown Bookstore course material",
        "exact_source_title_or_citation": title,
        "authors": evidence["author"],
        "edition": evidence["edition"],
        "isbn": raw_isbn,
        "isbn_validation": "checksum valid" if valid_isbn else "not checksum-validated",
        "recurrence_key": f"isbn:{valid_isbn}" if valid_isbn else "",
        "assignment_role": evidence["courseMaterialRequirement"] or "not_stated",
        "source_url": source_url(crn),
        "source_api_url": API_URL,
        "evidence_excerpt": json.dumps(evidence, ensure_ascii=False, separators=(",", ":")),
        "evidence_location": "Brown Bookstore public course-material search API fields",
        "course_key": course_key,
        "term_code": TERM_CODE,
        "section_crn": crn,
        "store_item_id": str(item.get("itemId") or ""),
        "is_book": str(item.get("isBook") or ""),
        "store_item_type": str(item.get("itemType") or ""),
    }


def merge_course_results(
    inventory: dict[str, Any],
    original_rows: list[dict[str, Any]],
    section_options: dict[str, dict[str, Any]],
    adoption_rows: dict[str, dict[str, Any]],
    errors: dict[str, str],
    checked_on: str,
    option_errors: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    courses = inventory.get("courses", [])
    by_key = {course.get("course_key"): course for course in courses}
    ledger_by_key = {row.get("course_key"): row for row in original_rows}
    crn_to_key: dict[str, str] = {}
    code_title_to_keys: dict[tuple[str, str], list[str]] = defaultdict(list)
    for course in courses:
        course_code = str(course.get("code") or course.get("course_code") or "")
        course_title = str(course.get("title") or course.get("course_title") or "")
        identity = (normalize_identity_code(course_code), normalize_identity_title(course_title))
        if all(identity) and course.get("course_key"):
            code_title_to_keys[identity].append(str(course["course_key"]))
        for section in term_sections(course):
            crn_to_key[str(section.get("crn") or "")] = str(course.get("course_key") or "")
    fall_roster_crns = {crn for crn in crn_to_key if crn}
    mapped_store_crns = {str(option.get("crn") or "") for option in section_options.values()
                         if str(option.get("crn") or "") in crn_to_key}

    store_records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unmapped_sections = []
    section_status_counts: Counter[str] = Counter()
    for class_id, option in section_options.items():
        crn = str(option.get("crn") or "")
        key = crn_to_key.get(crn)
        row = adoption_rows.get(class_id)
        error = errors.get(class_id)
        match_basis = "exact roster CRN" if key else ""
        if not key and row:
            candidate_keys = code_title_to_keys.get((
                normalize_identity_code(str(option.get("course_code") or "")),
                normalize_identity_title(str(row.get("courseName") or "")),
            ), [])
            if len(candidate_keys) == 1:
                key = candidate_keys[0]
                match_basis = "unique exact course-code and normalized-title match; bookstore section CRN absent from captured roster"
        if not key or key not in ledger_by_key:
            unmapped_sections.append({"class_id": class_id, "option": option, "adoption": row, "error": error})
            continue
        if error:
            status = "source-access-limited"
        elif row is None:
            status = "source-access-limited"
        elif not isinstance(row.get("items"), list):
            status = "ambiguous"
        elif row["items"]:
            status = "found"
        else:
            status = "searched-no-book-evidence"
        section_status_counts[status] += 1
        store_records[key].append({"class_id": class_id, "option": option, "adoption": row, "status": status,
                                   "match_basis": match_basis,
                                   "error": error})

    output = []
    course_status_counts: Counter[str] = Counter()
    material_record_count = 0
    for original in original_rows:
        row = dict(original)
        key = str(row.get("course_key") or "")
        course = by_key.get(key, {})
        subject = str(course.get("subject_code") or "")
        number = course_number(str(course.get("code") or ""), subject)
        option_error = (option_errors or {}).get(f"{subject}|{number}")
        fall_sections = term_sections(course)
        records = store_records.get(key, [])
        materials = list(row.get("materials") or [])
        lookup_sources = list(row.get("lookup_sources") or [])
        term_evidence = list(row.get("term_evidence") or [])
        seen_ids = {str(material.get("material_id") or "") for material in materials if isinstance(material, dict)}

        for record in records:
            adoption = record.get("adoption") or {}
            crn = str(adoption.get("crn") or record.get("option", {}).get("crn") or "")
            if crn:
                lookup_source = {
                    "material_type": "Brown Bookstore course adoption lookup",
                    "source_title": "Fall 2026 section materials",
                    "source_url": source_url(crn),
                    "source_api_url": API_URL,
                    "access_status": record["status"],
                    "term_code": TERM_CODE,
                    "section_crn": crn,
                    "bookstore_class_id": record["class_id"],
                    "course_identity_match_basis": record.get("match_basis"),
                    "checked_on": checked_on,
                }
                if lookup_source not in lookup_sources:
                    lookup_sources.append(lookup_source)
            for item in adoption.get("items") or []:
                if not isinstance(item, dict):
                    continue
                material = normalize_item(key, crn, item)
                if material["material_id"] not in seen_ids:
                    materials.append(material)
                    seen_ids.add(material["material_id"])
                    material_record_count += 1
            bookstore_evidence = {
                "term_code": TERM_CODE,
                "term_label": TERM_LABEL,
                "section_crn": crn,
                "bookstore_class_id": record["class_id"],
                "bookstore_section_name": record.get("option", {}).get("name", ""),
                "course_identity_match_basis": record.get("match_basis"),
                "status": record["status"],
                "item_count": len(adoption.get("items") or []) if isinstance(adoption.get("items"), list) else None,
                "course_title": adoption.get("courseName") or "",
                "section_title": adoption.get("title") or "",
                "source_url": source_url(crn) if crn else BOOKSTORE_URL,
                "source_api_url": API_URL,
                "checked_on": checked_on,
                **({"error": record["error"]} if record.get("error") else {}),
            }
            if bookstore_evidence not in term_evidence:
                term_evidence.append(bookstore_evidence)

        matched_statuses = [record["status"] for record in records]
        has_fall = bool(fall_sections)
        other_terms = sorted({str(offering.get("term_code")) for offering in course.get("term_offerings", [])
                              if str(offering.get("term_code")) != TERM_CODE})
        if materials and any(material.get("term_code") == TERM_CODE for material in materials if isinstance(material, dict)):
            status = "found"
            status_evidence = "Brown Bookstore returned named Fall 2026 course-material items; other course sources/terms may list additional materials."
        elif has_fall and option_error:
            status = "source-access-limited"
            status_evidence = "The Brown Bookstore course selector could not be read: " + option_error
        elif has_fall and records and all(value == "searched-no-book-evidence" for value in matched_statuses):
            if other_terms:
                status = "source-access-limited"
                status_evidence = "The Fall 2026 Brown Bookstore lookup returned no named items; other listed terms were not covered by the current bookstore selector."
            else:
                status = "searched-no-book-evidence"
                status_evidence = "The Fall 2026 Brown Bookstore search returned no named items; this does not establish that the course uses no other materials."
        elif has_fall and records and all(value == "ambiguous" for value in matched_statuses):
            status = "ambiguous"
            status_evidence = "Brown Bookstore returned an unresolved item field for the matched Fall 2026 section(s)."
        elif has_fall and (not records or any(value in {"ambiguous", "source-access-limited"} for value in matched_statuses)):
            status = "source-access-limited" if records else "ambiguous"
            status_evidence = "The Fall 2026 bookstore source did not resolve every listed section to a materials result."
        else:
            status = str(row.get("status") or "not-researched")
            status_evidence = str(row.get("status_evidence") or "")

        covered_crns = {str(record.get("adoption", {}).get("crn") or record.get("option", {}).get("crn") or "")
                       for record in records}
        expected_crns = {str(section.get("crn") or "") for section in fall_sections if section.get("crn")}
        missing_crns = sorted(expected_crns - covered_crns)
        gaps = list(row.get("gaps") or [])
        if other_terms and status in {"found", "source-access-limited"}:
            gaps.append(f"Brown Bookstore evidence here is for Fall 2026 only; other listed terms {', '.join(other_terms)} were not checked in the bookstore API.")
        roster_absent_crns = sorted({str(record.get("adoption", {}).get("crn") or record.get("option", {}).get("crn") or "")
                                     for record in records
                                     if record.get("match_basis", "").startswith("unique exact course-code")})
        if roster_absent_crns:
            gaps.append("Bookstore sections not present in the captured Fall roster were linked by unique exact course code and normalized title: " + ", ".join(roster_absent_crns))
        if missing_crns:
            gaps.append("Fall 2026 sections without a matched bookstore response: " + ", ".join(missing_crns))
        if not has_fall and course:
            gaps.append("No Fall 2026 offering is present in the captured Brown roster; the Fall bookstore source was not queried for this course.")
        row.update({
            "status": status,
            "status_evidence": status_evidence,
            "materials": materials,
            "lookup_sources": lookup_sources,
            "term_evidence": term_evidence,
            "checked_on": checked_on,
            "gaps": list(dict.fromkeys(gaps)),
            "knowledge_processed": False,
        })
        course_status_counts[status] += 1
        output.append(row)

    summary = {
        "course_rows": len(output),
        "course_status_counts": dict(sorted(course_status_counts.items())),
        "fall_course_rows": sum(bool(term_sections(by_key.get(row.get("course_key"), {}))) for row in output),
        "fall_section_rows": sum(len(term_sections(course)) for course in courses),
        "fall_course_codes": len({str(course.get("code")) for course in courses if term_sections(course)}),
        "store_class_ids": len(section_options),
        "store_sections_exact_crn_matches": len(mapped_store_crns),
        "fall_roster_sections_without_store_selector": len(fall_roster_crns - mapped_store_crns),
        "store_sections_fallback_code_title_matches": sum(
            record.get("match_basis", "").startswith("unique exact course-code")
            for records in store_records.values() for record in records),
        "store_sections_without_fall_roster_match": len(unmapped_sections),
        "returned_adoption_rows": len(adoption_rows),
        "section_status_counts": dict(sorted(section_status_counts.items())),
        "material_record_count_added": material_record_count,
        "material_record_count_total": sum(len(row.get("materials", [])) for row in output),
        "courses_with_named_resource_evidence": sum(bool(row.get("materials")) for row in output),
        "unmapped_store_sections": len(unmapped_sections),
        "unmapped_section_examples": unmapped_sections[:50],
        "missing_store_class_ids": len(errors),
        "courses_with_found_resources": sum(row.get("status") == "found" for row in output),
        "not_researched_other_terms": sum(bool({str(o.get("term_code")) for o in by_key.get(row.get("course_key"), {}).get("term_offerings", [])} - {TERM_CODE})
                                               for row in output),
        "knowledge_corpus_processed": False,
    }
    return output, summary


def save_checkpoint(path: Path, checkpoint: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(checkpoint, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(path)


def build_scan(inventory: dict[str, Any], checkpoint: dict[str, Any], client: BrownBookstoreClient,
               batch_size: int, checkpoint_path: Path) -> dict[str, Any]:
    if not checkpoint.get("school_id") or not checkpoint.get("term_id"):
        school_options = client.options(school="", term="")
        # The bookstore API's first selector is school; its ``school`` query is optional.
        if not school_options:
            response = client.fetch({"searchAdoptionParameters": "true", "isAllowed": "true"})
            payload = response.get("adoptionSearchParam", {}) if isinstance(response, dict) else {}
            school_options = payload.get("Options") or []
        school_id = next((str(option.get("id")) for option in school_options
                          if str(option.get("name", "")).casefold() == SCHOOL_LABEL.casefold()), "")
        if not school_id:
            raise RuntimeError("Brown Bookstore did not expose a Brown University selector ID")
        terms = client.options(school=school_id, term="")
        term_id = next((str(option.get("id")) for option in terms
                        if str(option.get("name", "")).casefold() == TERM_LABEL.casefold()), "")
        if not term_id:
            raise RuntimeError(f"Brown Bookstore did not expose {TERM_LABEL}")
        checkpoint.update({"school_id": school_id, "term_id": term_id,
                           "school_label": SCHOOL_LABEL, "term_label": TERM_LABEL})
        save_checkpoint(checkpoint_path, checkpoint)

    school_id, term_id = checkpoint["school_id"], checkpoint["term_id"]
    departments = checkpoint.get("departments")
    if departments is None:
        departments = {str(row.get("name")): str(row.get("id"))
                       for row in client.options(school=school_id, term=term_id)
                       if row.get("name") and row.get("id")}
        checkpoint["departments"] = departments
        save_checkpoint(checkpoint_path, checkpoint)

    courses = [course for course in inventory.get("courses", []) if term_sections(course)]
    codes = {}
    for course in courses:
        number = course_number(str(course.get("code") or ""), str(course.get("subject_code") or ""))
        if number and number.casefold() != "xlist":
            codes[(str(course.get("subject_code") or ""), number)] = None

    option_cache = checkpoint.setdefault("course_options", {})
    code_pairs = sorted(codes)
    checkpoint["expected_course_selector_count"] = len(code_pairs)
    consecutive_failures = 0
    for index, (subject, number) in enumerate(code_pairs, 1):
        cache_key = f"{subject}|{number}"
        if cache_key in option_cache:
            continue
        department_id = departments.get(subject)
        if not department_id:
            error = f"Department {subject} not in bookstore selector"
            option_cache[cache_key] = {"options": [], "error": error}
            checkpoint.setdefault("course_option_errors", {})[cache_key] = error
        else:
            try:
                options = client.options(school=school_id, term=term_id, department=department_id,
                                         catalog_number=number)
                option_cache[cache_key] = {"options": options}
                consecutive_failures = 0
            except RuntimeError as exc:
                option_cache[cache_key] = {"options": [], "error": str(exc)}
                checkpoint.setdefault("course_option_errors", {})[cache_key] = str(exc)
                consecutive_failures += 1
                if should_stop_after_error(str(exc)) or consecutive_failures >= 3:
                    stop_note = "Course selector scan stopped after repeated/API access failure: " + str(exc)
                    for rest_subject, rest_number in code_pairs[index:]:
                        rest_key = f"{rest_subject}|{rest_number}"
                        if rest_key not in option_cache:
                            option_cache[rest_key] = {"options": [], "error": stop_note}
                            checkpoint.setdefault("course_option_errors", {})[rest_key] = stop_note
                    checkpoint["course_selector_scan_stopped"] = stop_note
                    break
        if index % 25 == 0:
            save_checkpoint(checkpoint_path, checkpoint)
            print(f"Brown bookstore course selectors: {index}/{len(codes)}", file=sys.stderr, flush=True)

    section_options: dict[str, dict[str, Any]] = checkpoint.setdefault("section_options", {})
    for (subject, number), _ in sorted(codes.items()):
        cache_key = f"{subject}|{number}"
        result = option_cache.get(cache_key, {})
        code = f"{subject} {number}"
        for option in result.get("options", []):
            class_id = str(option.get("id") or "")
            name = str(option.get("name") or "")
            match = re.search(r"\bCRN:\s*(\d+)\b", name, re.I)
            if not class_id or not match:
                continue
            section_options[class_id] = {"id": class_id, "name": name, "crn": match.group(1),
                                         "course_code": code, "department": subject,
                                         "catalog_number": number, "selector_status": "returned"}

    adoptions = checkpoint.setdefault("adoption_rows", {})
    errors = checkpoint.setdefault("adoption_errors", {})
    ids = sorted(class_id for class_id in section_options if class_id not in adoptions and class_id not in errors)
    checkpoint["expected_adoption_request_count"] = (len(ids) + batch_size - 1) // batch_size
    consecutive_failures = 0
    for start in range(0, len(ids), batch_size):
        batch = ids[start:start + batch_size]
        try:
            rows = client.adoptions(batch)
            section_by_crn = {str(value.get("crn") or ""): class_id for class_id, value in section_options.items()}
            for raw in rows:
                class_id = section_by_crn.get(str(raw.get("crn") or ""))
                if class_id:
                    adoptions[class_id] = raw
            for class_id in batch:
                if class_id not in adoptions:
                    errors[class_id] = "Brown Bookstore adoption response omitted the selected CRN"
            consecutive_failures = 0
        except RuntimeError as exc:
            for class_id in batch:
                errors[class_id] = str(exc)
            consecutive_failures += 1
            if should_stop_after_error(str(exc)) or consecutive_failures >= 3:
                stop_note = "Adoption scan stopped after repeated/API access failure: " + str(exc)
                for rest_batch in range(start + batch_size, len(ids), batch_size):
                    for class_id in ids[rest_batch:rest_batch + batch_size]:
                        errors[class_id] = stop_note
                checkpoint["adoption_scan_stopped"] = stop_note
                break
        if (start // batch_size + 1) % 20 == 0:
            save_checkpoint(checkpoint_path, checkpoint)
            print(f"Brown bookstore adoption lookups: {min(start + batch_size, len(ids))}/{len(ids)} class IDs",
                  file=sys.stderr, flush=True)

    save_checkpoint(checkpoint_path, checkpoint)
    checkpoint["section_options"] = section_options
    return checkpoint


def run(*, checkpoint_path: Path, delay: float = 0.15, batch_size: int = 5,
        checked_on: str = CHECKED_ON, root: Path = ROOT) -> dict[str, Any]:
    if not 1 <= batch_size <= 20:
        raise ValueError("batch_size must be between 1 and 20 to keep service requests bounded")
    inventory = read_xz_json(root / "data/expansion/brown-cab-2026-27/brown-courses.json.xz")
    existing = read_xz_json(root / "data/expansion/brown-cab-2026-27/brown-materials.json.xz")
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8")) if checkpoint_path.exists() else {}
    client = BrownBookstoreClient(delay=delay)
    checkpoint = build_scan(inventory, checkpoint, client, batch_size, checkpoint_path)
    section_options = checkpoint.get("section_options", {})
    adoption_rows = checkpoint.get("adoption_rows", {})
    errors = checkpoint.get("adoption_errors", {})
    option_errors = checkpoint.get("course_option_errors", {})
    rows, summary = merge_course_results(inventory, existing.get("materials", []), section_options,
                                         adoption_rows, errors, checked_on, option_errors)
    missing_departments = {key: value for key, value in option_errors.items()
                           if "not in bookstore selector" in value}
    selector_request_errors = {key: value for key, value in option_errors.items()
                               if key not in missing_departments}
    summary["course_codes_without_store_department_selector"] = len(missing_departments)
    summary["course_selector_request_error_count"] = len(selector_request_errors)
    summary["adoption_error_count"] = len(errors)
    size, digest = write_xz_json(root / "data/expansion/brown-cab-2026-27/brown-materials.json.xz",
                                 {"institution": "Brown University", "materials": rows})
    manifest_path = root / "data/expansion/brown-cab-2026-27/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["bookstore_materials_scan"] = {
        "checked_on": checked_on,
        "term_label": TERM_LABEL,
        "term_code": TERM_CODE,
        "store_term_id": checkpoint.get("term_id"),
        "scope": "Official Brown Bookstore public course-material adoption search for Fall 2026; other course terms remain separately unresearched.",
        "source_url": BOOKSTORE_URL,
        "api_url": API_URL,
        "summary": summary,
        "course_selector_scan_complete": not bool(checkpoint.get("course_selector_scan_stopped")) and not selector_request_errors,
        "course_selector_scope_complete": not bool(checkpoint.get("course_selector_scan_stopped")) and not option_errors,
        "adoption_scan_complete": not bool(checkpoint.get("adoption_scan_stopped")) and not errors,
        "course_selector_scan_stopped": checkpoint.get("course_selector_scan_stopped", ""),
        "adoption_scan_stopped": checkpoint.get("adoption_scan_stopped", ""),
        "file": "brown-materials.json.xz",
        "compressed_bytes": size,
        "compressed_sha256": digest,
        "knowledge_corpus_processed": False,
    }
    manifest["materials_status_counts"] = summary["course_status_counts"]
    manifest["actual_material_records"] = summary["material_record_count_total"]
    for entry in manifest.get("files", []):
        if entry.get("file") == "brown-materials.json.xz":
            entry["records"] = len(rows)
            entry["compressed_bytes"] = size
            entry["compressed_sha256"] = digest
            entry["collection"] = "materials"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest["bookstore_materials_scan"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path,
                        default=Path("/tmp/topclass-brown-bookstore-2026-fall-progress.json"))
    parser.add_argument("--delay", type=float, default=0.15,
                        help="Seconds between requests to the public bookstore API")
    parser.add_argument("--batch-size", type=int, default=5,
                        help="Maximum section IDs per adoption request (1-20)")
    parser.add_argument("--checked-on", default=CHECKED_ON)
    args = parser.parse_args()
    result = run(checkpoint_path=args.checkpoint, delay=max(args.delay, 0), batch_size=args.batch_size,
                 checked_on=args.checked_on)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
