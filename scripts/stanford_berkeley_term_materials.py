#!/usr/bin/env python3
"""Build a separate 2026-27 Stanford/Berkeley term-materials access ledger.

The annual catalogs stay untouched. Stanford rows come only from cached public
Fall 2026 Syllabus Archive queries; Berkeley rows reuse two exact term-section
lookup outcomes already saved in the existing checkpoint. No endpoint is
retried or substituted after a WAF, timeout, or server error.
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
OUT = ROOT / "data/expansion/stanford-berkeley-course-materials-2026-27"
SOURCE_DIR = OUT / "source-captures"
ARCHIVE_DIR = SOURCE_DIR / "stanford-syllabus-search-F26"
CHECKPOINT = ROOT / "data/expansion/berkeley-stanford-materials-2026-27/manifest.json"
INVENTORY_DIR = ROOT / "data/expansion/course-inventory-2026-27"
CHECKED_ON = "2026-09-28"

TERMS_FILE = SOURCE_DIR / "stanford-syllabus-active-terms.json"
SUBJECTS_FILE = SOURCE_DIR / "stanford-syllabus-subjects.json"
ARCHIVE_SHELL_FILE = SOURCE_DIR / "stanford-syllabus-archive-shell.html"
ARCHIVE_APP_FILE = SOURCE_DIR / "stanford-syllabus-archive-app.js"
SEARCH_MANIFEST_FILE = ARCHIVE_DIR / "manifest.json"
BERKELEY_CLASS_SEARCH = "https://classes.berkeley.edu/"
BERKELEY_STORE = "https://calstudentstore.berkeley.edu/textbooks"
BERKELEY_RESERVES = "https://www.lib.berkeley.edu/find/course-reserves"
BERKELEY_TEXTBOOK_POLICY = "https://ue.berkeley.edu/node/693"
STANFORD_BOOKSTORE = "https://www.bkstr.com/stanfordstore/shop/textbooks-and-course-materials"
STANFORD_ARCHIVE = "https://syllabus.stanford.edu/syllabus/"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm_code(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())


def norm_title(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", " ", " ".join(str(value or "").casefold().split())).strip()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_xz(path: Path) -> Any:
    return json.loads(lzma.decompress(path.read_bytes()))


def catalog_lookup() -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    stanford = read_xz(INVENTORY_DIR / "stanford-university.json.xz")["courses"]
    berkeley = read_xz(INVENTORY_DIR / "uc-berkeley.json.xz")["courses"]
    # Preserve all identities if an institution has multiple catalog records for the same normalized code.
    output: dict[str, dict[str, list[dict[str, Any]]]] = {"Stanford University": {}, "UC Berkeley": {}}
    for school, rows in (("Stanford University", stanford), ("UC Berkeley", berkeley)):
        for row in rows:
            output[school].setdefault(norm_code(row.get("code")), []).append(row)
    return output["Stanford University"], output["UC Berkeley"]


def inventory_match(school: str, code: str, title: str,
                    inventories: tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    by_stanford, by_berkeley = inventories
    candidates = (by_stanford if school == "Stanford University" else by_berkeley).get(norm_code(code), [])
    exact_title = [row for row in candidates if norm_title(row.get("title")) == norm_title(title)]
    resolved = exact_title if exact_title else candidates
    return {
        "catalog_course_key_candidates": sorted(row["course_key"] for row in resolved),
        "catalog_title_match": bool(exact_title),
        "catalog_match_status": "exact-code-and-title" if len(exact_title) == 1 else
        "exact-code-multiple-title-matches" if exact_title else
        "exact-code-only-one-candidate" if len(candidates) == 1 else
        "exact-code-multiple-candidates" if candidates else "no-exact-code-match",
    }


def load_stanford_results() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = read_json(SEARCH_MANIFEST_FILE)
    response_rows: dict[str, dict[str, Any]] = {}
    subject_sources: dict[str, str] = {}
    for response in manifest.get("subject_responses", []):
        subject_id = response["subject_id"]
        body_file = response.get("body_file")
        if not body_file:
            continue
        path = OUT / body_file
        body = lzma.decompress(path.read_bytes()) if path.suffix == ".xz" else path.read_bytes()
        data = json.loads(body)
        if not isinstance(data, list):
            continue
        subject_sources[subject_id] = response["request_url"]
        for source_row in data:
            identity = str(source_row.get("origCourseId") or source_row.get("courseId") or "")
            if not identity:
                continue
            row = response_rows.get(identity)
            if row is None:
                row = dict(source_row)
                row["source_search_subjects"] = []
                row["source_search_urls"] = []
                response_rows[identity] = row
            if subject_id not in row["source_search_subjects"]:
                row["source_search_subjects"].append(subject_id)
            if response["request_url"] not in row["source_search_urls"]:
                row["source_search_urls"].append(response["request_url"])
    return manifest, list(response_rows.values())


def source_policy_capture(search_manifest: dict[str, Any]) -> dict[str, Any]:
    terms = read_json(TERMS_FILE)
    subjects = read_json(SUBJECTS_FILE)
    return {
        "institution_group": ["Stanford University", "UC Berkeley"],
        "catalog_year": "2026-27",
        "checked_on": CHECKED_ON,
        "scope": "Term-specific adoption and syllabus source checks, separate from the annual Berkeley/Stanford catalog checkpoint.",
        "sources": [
            {
                "source_id": "stanford-bookstore-form",
                "institution": "Stanford University",
                "source_url": STANFORD_BOOKSTORE,
                "source_title": "Stanford Textbooks | New, Used, Rental and Digital Textbooks",
                "source_status": "public-form-shell",
                "source_excerpt": "Get Your Textbooks; Make your selections below to find your textbooks; [Select] [Select].",
                "evidence_location": "Current public storefront page, lines 32-40",
                "selectors_exposed": ["two blank Select controls"],
                "term_choices_exposed": [],
                "course_item_results": [],
                "scope_note": "The public page exposes a form shell but the reader did not render term/course options. Prior checkpoint's registrar course-list route encountered a WAF 403; this pass did not query that endpoint again.",
                "previous_checkpoint_reference": "data/expansion/berkeley-stanford-materials-2026-27/manifest.json#material_source_tests.stanford_bookstore",
            },
            {
                "source_id": "stanford-syllabus-archive-shell",
                "institution": "Stanford University",
                "source_url": STANFORD_ARCHIVE,
                "source_title": "Stanford Syllabus Archive",
                "source_status": "public-client-rendered-archive",
                "http_status": 200,
                "source_excerpt": "The official page responds with an Angular app shell; the saved public frontend exposes academic-term and subject selectors and calls getAllActiveTerms, getAllSubjects, and searchCourses.",
                "term_options_exposed": terms,
                "target_academic_year_term_options": [item for item in terms if "2026" in item.get("title", "") or "2027" in item.get("title", "")],
                "spring_2027_option_exposed": any(item.get("title") == "Spring 2027" for item in terms),
                "subject_selector_count": len(subjects),
                "term_course_search_scope": {
                    "term": "F26",
                    "term_title": "Fall 2026",
                    "subjects_queried": search_manifest.get("subjects_queried", 0),
                    "subject_selector_count": search_manifest.get("subject_selector_count", len(subjects)),
                    "course_rows": search_manifest.get("course_rows", 0),
                    "public_syllabus_rows": search_manifest.get("public_syllabus_rows", 0),
                    "stopped_at": search_manifest.get("stop_status"),
                },
                "scope_note": "The active public term list did not include Spring 2027. Search results are only partial because the source returned HTTP 503 for HUMBIO; the sweep stopped without retry.",
            },
            {
                "source_id": "stanford-syllabus-course-search",
                "institution": "Stanford University",
                "source_url": search_manifest.get("search_endpoint_template"),
                "source_title": "Stanford Syllabus Archive current-term subject search",
                "source_status": "partial-public-search-results",
                "source_excerpt": "Only course rows with syllabusVisibility=PUBLIC are eligible for public syllabus-content retrieval. INSTITUTION and COURSE records were not opened.",
                "course_row_counts_by_visibility": search_manifest.get("syllabus_visibility_counts", {}),
                "captured_course_rows": search_manifest.get("course_rows", 0),
                "unique_orig_course_ids": search_manifest.get("unique_orig_course_ids", 0),
                "public_content_fetch_status": "not-attempted-after-503-stop",
                "source_access_gap": "One Fall 2026 ECON 233 entry advertised a PUBLIC syllabus, but the search API returned HTTP 503 while querying HUMBIO before that item could be opened. No same-host follow-up request was made.",
            },
            {
                "source_id": "berkeley-textbook-policy",
                "institution": "UC Berkeley",
                "source_url": BERKELEY_TEXTBOOK_POLICY,
                "source_title": "Textbooks | Undergraduate Education",
                "source_status": "public-policy-page",
                "source_excerpt": "Fall 2026, Spring 2027, and Summer 2027 adoption deadlines are listed; adoptions are submitted through the Adoption and Insights Portal after login.",
                "evidence_location": "Lines 42-71",
                "terms_listed": ["Fall 2026", "Spring 2027", "Summer 2027"],
                "direct_course_records": [],
                "scope_note": "Institution-level policy and term deadlines, not course-specific textbook adoption records.",
            },
            {
                "source_id": "berkeley-course-reserves",
                "institution": "UC Berkeley",
                "source_url": BERKELEY_RESERVES,
                "source_title": "Course reserves | UC Berkeley Library",
                "source_status": "public-policy-page",
                "source_excerpt": "Students find selected required books/videos via bCourses, syllabi, or another course system; UC BEARS materials require CalNet login and expire after the semester.",
                "evidence_location": "Lines 34-59",
                "term_policy_visible": ["Fall 2026", "Spring 2027"],
                "direct_course_records": [],
                "scope_note": "Course-level reserve lists are distributed through course sites; the public page supplies term-level policy only.",
            },
            {
                "source_id": "berkeley-cal-student-store-textbook-search",
                "institution": "UC Berkeley",
                "source_url": BERKELEY_STORE,
                "source_title": "Cal Student Store Textbook Lookup",
                "source_status": "source-access-limited",
                "current_web_reader_outcome": "HTTP-level fetch timed out; no results returned.",
                "previous_checkpoint_reference": "data/expansion/berkeley-stanford-materials-2026-27/manifest.json#material_source_tests.berkeley_class_search.cal_student_store_lookup",
                "scope_note": "No direct textbook items were recovered; no retry or alternate restricted endpoint was used.",
            },
            {
                "source_id": "berkeley-class-search-bnc-lookups",
                "institution": "UC Berkeley",
                "source_url": BERKELEY_CLASS_SEARCH,
                "source_title": "UCB Class Search term-specific course detail and B&N lookup",
                "source_status": "per-section-lookup-not-located",
                "previous_checkpoint_reference": "data/expansion/berkeley-stanford-materials-2026-27/manifest.json#material_source_tests.berkeley_class_search.tested_section_queries",
                "checked_sections": ["COMPSCI 168 001, Fall 2026", "STAT 135 001, Fall 2026"],
                "result": "The B&N virtual bookstore returned 'Course ... was not located' for both exact registrar-passed section lookups; this is unresolved, not a no-textbook result.",
                "scope_note": "Copied from the immutable existing checkpoint; this pass did not repeat those lookups or modify the checkpoint.",
            },
        ],
    }


def build_term_rows() -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    search_manifest, stanford_rows = load_stanford_results()
    inventories = catalog_lookup()
    rows: list[dict[str, Any]] = []
    for source in stanford_rows:
        subject = str(source.get("subject") or "")
        number = str(source.get("courseNum") or "")
        code = f"{subject} {number}".strip()
        visibility = source.get("syllabusVisibility")
        has_syllabus = bool(source.get("hasSyllabus"))
        row_key = str(source.get("origCourseId") or source.get("courseId"))
        match = inventory_match("Stanford University", code, str(source.get("title") or ""), inventories)
        if visibility == "PUBLIC" and has_syllabus:
            archive_status = "public-syllabus-content-not-captured-after-503"
        elif visibility in {"INSTITUTION", "COURSE"} and has_syllabus:
            archive_status = "syllabus-access-restricted-by-visibility"
        elif not has_syllabus:
            archive_status = "no-syllabus-file-listed-in-archive-row"
        else:
            archive_status = "visibility-not-stated"
        rows.append({
            "term_course_key": f"stanford:{search_manifest['term_id']}:{row_key}",
            "institution": "Stanford University",
            "academic_term": "Fall 2026",
            "term_id": search_manifest["term_id"],
            "course_code_as_listed": code,
            "course_title": source.get("title", ""),
            "section_as_listed": source.get("section"),
            "orig_course_id": source.get("origCourseId"),
            "course_id": source.get("courseId"),
            "course_canvas_id": source.get("courseCanvasId"),
            "course_canvas_url": source.get("courseCanvasUrl"),
            "cross_listings": source.get("crossListMulOffList", []),
            "same_offering_cross_listings": source.get("crossListSameOffList", []),
            "instructors_as_listed": source.get("instructorList", []),
            "syllabus_visibility": visibility,
            "has_syllabus": has_syllabus,
            "public_syllabus_content_captured": False,
            "archive_syllabus_status": archive_status,
            "status": "source-access-limited",
            "status_evidence": "The annual bookstore adoption route has no per-course result in the available capture; the public syllabus archive sweep stopped at HTTP 503 before any public syllabus content was opened. Visibility flags are preserved without implying that materials are absent.",
            "materials": [],
            "term_offering_source_urls": sorted(set(source.get("source_search_urls", []))),
            "catalog_identity_match": match,
            "checked_on": CHECKED_ON,
            "knowledge_processed": False,
        })

    checkpoint = read_json(CHECKPOINT)
    berkeley_queries = checkpoint["material_source_tests"]["berkeley_class_search"]["tested_section_queries"]
    for source in berkeley_queries:
        code = f"{source['department']} {source['course_number']}"
        number = f"{source['section_id']}"
        match = inventory_match("UC Berkeley", code, "", inventories)
        rows.append({
            "term_course_key": f"berkeley:{source['term_code']}:{norm_code(code)}:{number}",
            "institution": "UC Berkeley",
            "academic_term": source["term"],
            "term_id": source["term_code"],
            "course_code_as_listed": code,
            "course_title": "",
            "section_as_listed": source["class_section"],
            "class_number": source["section_id"],
            "syllabus_visibility": None,
            "has_syllabus": None,
            "archive_syllabus_status": "not-searched-in-this-pass",
            "status": "source-access-limited",
            "status_evidence": "The saved official Fall 2026 Class Search detail generated the B&N lookup, but the retailer response said the registrar-passed course was not located. This is an unresolved lookup, not evidence that no materials exist.",
            "materials": [],
            "term_offering_source_urls": [source["class_search_url"], source["textbook_page_url"]],
            "catalog_identity_match": match,
            "previous_checkpoint_reference": "data/expansion/berkeley-stanford-materials-2026-27/manifest.json",
            "checked_on": "2026-09-27",
            "knowledge_processed": False,
        })
    rows.sort(key=lambda row: (row["institution"], row["term_course_key"]))
    return rows, search_manifest, checkpoint


def write_snapshot() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    rows, search_manifest, checkpoint = build_term_rows()
    captures = source_policy_capture(search_manifest)
    capture_path = SOURCE_DIR / "official-source-captures.json"
    capture_bytes = (json.dumps(captures, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    capture_path.write_bytes(capture_bytes)

    payload = {"catalog_year": "2026-27", "term_course_rows": rows}
    compressed = lzma.compress((json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"), preset=6)
    ledger_path = OUT / "term-course-offerings.json.xz"
    ledger_path.write_bytes(compressed)

    cache_files = sorted(path for path in SOURCE_DIR.rglob("*") if path.is_file() and path.name != "official-source-captures.json")
    cache_entries = [{
        "file": str(path.relative_to(OUT)),
        "bytes": path.stat().st_size,
        "sha256": digest(path.read_bytes()),
    } for path in cache_files]
    manifest = {
        "institution_group": ["Stanford University", "UC Berkeley"],
        "catalog_year": "2026-27",
        "checked_on": CHECKED_ON,
        "scope_note": "Separate current-term course and public-material-source outcomes; not merged into annual catalog description evidence or the existing checkpoint.",
        "term_rows": len(rows),
        "term_row_counts_by_institution": dict(sorted(Counter(row["institution"] for row in rows).items())),
        "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
        "stanford_archive_scope": {
            "term": "Fall 2026",
            "subjects_available": search_manifest["subject_selector_count"],
            "subjects_queried": search_manifest["subjects_queried"],
            "course_rows": search_manifest["course_rows"],
            "public_syllabus_flags": search_manifest["public_syllabus_rows"],
            "visibility_counts": search_manifest["syllabus_visibility_counts"],
            "stopped_at": search_manifest["stop_status"],
            "public_syllabus_pages_opened": 0,
        },
        "berkeley_course_specific_store_checks": 2,
        "berkeley_textbook_items_found": 0,
        "stanford_named_resource_items_found": 0,
        "no_books_downloaded": True,
        "source_capture_file": str(capture_path.relative_to(OUT)),
        "source_capture_sha256": digest(capture_bytes),
        "existing_checkpoint_sha256": digest(CHECKPOINT.read_bytes()),
        "source_cache_files": cache_entries,
        "files": [
            {
                "file": ledger_path.name,
                "collection": "term-offerings",
                "records": len(rows),
                "compressed_bytes": len(compressed),
                "compressed_sha256": digest(compressed),
            },
            {
                "file": str(capture_path.relative_to(OUT)),
                "collection": "source-captures",
                "records": len(captures["sources"]),
                "bytes": len(capture_bytes),
                "sha256": digest(capture_bytes),
            },
        ],
        "limits": [
            "Stanford's active term list exposed Fall 2026 but did not include Spring 2027 at capture time.",
            "Stanford subject sweep stopped at HTTP 503 for HUMBIO after 148 of 336 subject selectors; no retry was made.",
            "One cached Stanford row marked a Fall 2026 ECON 233 syllabus PUBLIC, but no same-host item-content request was made after the 503 stop.",
            "Stanford institution/course-only syllabus rows were not opened; their visibility is preserved as access-limited.",
            "Stanford bookstore selector options were not rendered by public text retrieval; prior checkpoint's course-list route was WAF-blocked and was not retried.",
            "Berkeley's Cal Student Store lookup timed out in the prior checkpoint and current web retrieval; no retry was made.",
            "Berkeley's two saved Fall 2026 B&N section lookups returned 'Course ... was not located'; these are unresolved rather than no-textbook results.",
            "Berkeley Library course-reserve records are distributed through bCourses and UC BEARS requires CalNet; no authenticated access was attempted.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    manifest = write_snapshot()
    print(json.dumps({
        "term_rows": manifest["term_rows"],
        "term_row_counts_by_institution": manifest["term_row_counts_by_institution"],
        "status_counts": manifest["status_counts"],
        "stanford_archive_scope": manifest["stanford_archive_scope"],
        "berkeley_course_specific_store_checks": manifest["berkeley_course_specific_store_checks"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
