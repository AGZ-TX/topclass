#!/usr/bin/env python3
"""Record bounded Harvard public course-page and materials-route checks.

The source checks are saved observations, not an automated request runner. This
script joins those observations to official course IDs in the imported Harvard
inventory and updates only the Harvard materials manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "data/expansion/harvard-offerings-2026-27/harvard.json.xz"
MATERIALS_DIR = ROOT / "data/expansion/harvard-materials-2026-27"
AUDIT_PATH = MATERIALS_DIR / "source-route-audit.json"
MANIFEST_PATH = MATERIALS_DIR / "manifest.json"
CHECKED_ON = "2026-09-28"

# One sample public detail page for each Harvard school represented by a
# Harvard school_code. NONH is the imported MIT cross-registration example.
SAMPLE_COURSE_IDS = (
    "122910", "200041", "210871", "220747", "129102", "180028",
    "170000", "228551", "214635", "233364", "190012", "209780",
)
HARVARD_SCHOOL_CODES = {
    "FAS", "GSD", "HBSD", "HBSM", "HDS", "HGSE", "HKS", "HLS", "HMS", "HSDM", "HSPH",
}
GENERIC_COOP_URL = "https://harvardcoopbooks.bncollege.com/course-material/course-finder"
LAW_COOP_URL = "https://harvard-lawcoopbooks.bncollege.com/course-material/course-finder"
FAS_SYLLABUS_URL = "https://syllabus.harvard.edu/?course_id=122910"
FAS_WEBSITE_URL = "https://locator.tlt.harvard.edu/course/colgsas-122910/2026/fall/17105"
HBS_CATALOG_URL = "https://coursecatalog.mba.hbs.edu/?code=CATS+1120&details=&srcdb=792148"


def read_catalog(path: Path = CATALOG_PATH) -> list[dict[str, Any]]:
    with lzma.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)["courses"]


def build_audit(courses: list[dict[str, Any]], checked_on: str = CHECKED_ON) -> dict[str, Any]:
    by_course_id: dict[str, list[dict[str, Any]]] = {}
    for course in courses:
        by_course_id.setdefault(str(course.get("course_group_id") or ""), []).append(course)

    samples = []
    for course_id in SAMPLE_COURSE_IDS:
        matches = by_course_id.get(course_id, [])
        if len(matches) != 1:
            raise ValueError(f"Expected one canonical Harvard row for course_id {course_id}, got {len(matches)}")
        course = matches[0]
        school_code = str(course.get("school_code") or "")
        is_harvard = school_code in HARVARD_SCHOOL_CODES
        coop_url = LAW_COOP_URL if school_code == "HLS" else GENERIC_COOP_URL
        labels = ["The Coop", "Syllabus", "Website"] if is_harvard else ["MIT Course Listing"]
        samples.append({
            "course_key": course["course_key"],
            "course_record_id": course.get("course_record_id", ""),
            "course_id": course_id,
            "course_code": course.get("code", ""),
            "course_title": course.get("title", ""),
            "school_code": school_code,
            "college": course.get("college", ""),
            "public_detail_term": str((course.get("term_offerings") or [{}])[0].get("term") or ""),
            "course_detail_url": course.get("source_url", ""),
            "detail_page_status": "public-detail-page-observed",
            "observed_material_link_labels": labels,
            "coop_finder_url": coop_url if is_harvard else "",
            "syllabus_url": f"https://syllabus.harvard.edu/?course_id={course_id}" if is_harvard else "",
            "material_search_status": "source-access-limited" if is_harvard else "ambiguous",
            "materials_returned": False,
            "evidence_excerpt": "### Links: " + "; ".join(labels),
            "evidence_location": "Public my.harvard course detail page > Links",
            "checked_on": checked_on,
            "gap": (
                "The public detail page exposes course links, but no course-specific material item was retrieved from The Coop or Syllabus route."
                if is_harvard else
                "This is a non-Harvard MIT cross-registration row; its public detail page links to MIT Course Listing and does not expose Harvard Coop or Harvard Syllabus links."
            ),
        })

    school_codes = {sample["school_code"] for sample in samples if sample["school_code"] in HARVARD_SCHOOL_CODES}
    if school_codes != HARVARD_SCHOOL_CODES:
        raise ValueError(f"Public course-page sample does not span the 11 Harvard school codes: {school_codes}")

    report = {
        "institution": "Harvard University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "scope": (
            "Public course-detail and course-material route checks sampled one official course page per Harvard school_code represented in the imported inventory, plus one MIT cross-registration page. "
            "This is a 12-page route sample, not a per-course syllabus or bookstore adoption scan."
        ),
        "course_page_samples": samples,
        "route_checks": [
            {
                "source_title": "The Coop course-material finder (Harvard Coop)",
                "source_url": GENERIC_COOP_URL,
                "linked_from_course_detail_url": next(s["course_detail_url"] for s in samples if s["school_code"] == "FAS"),
                "checked_on": checked_on,
                "status": "source-access-limited",
                "observed_http_status": 403,
                "retry_after": None,
                "web_fetch_result": "The public web fetch was denied by robots.txt; a direct HTTP request to the linked finder returned 403.",
                "items_or_isbns_returned": False,
                "request_retried": False,
                "course_key": next(s["course_key"] for s in samples if s["school_code"] == "FAS"),
            },
            {
                "source_title": "The Coop course-material finder (Harvard Law Coop)",
                "source_url": LAW_COOP_URL,
                "linked_from_course_detail_url": next(s["course_detail_url"] for s in samples if s["school_code"] == "HLS"),
                "checked_on": checked_on,
                "status": "source-access-limited",
                "observed_http_status": None,
                "retry_after": None,
                "web_fetch_result": "The public web fetch was denied by robots.txt; no item or ISBN response was received.",
                "items_or_isbns_returned": False,
                "request_retried": False,
                "course_key": next(s["course_key"] for s in samples if s["school_code"] == "HLS"),
            },
            {
                "source_title": "Harvard Syllabus Explorer course route",
                "source_url": FAS_SYLLABUS_URL,
                "linked_from_course_detail_url": next(s["course_detail_url"] for s in samples if s["school_code"] == "FAS"),
                "checked_on": checked_on,
                "status": "source-access-limited",
                "observed_page_result": "The public route returned a JavaScript application shell: ‘You need to enable JavaScript to run this app.’",
                "prior_unauthenticated_api_result": {
                    "http_status": 401,
                    "checked_on": "2026-09-27",
                    "source": "Existing Harvard course import/source investigation; no retry was made in this pass.",
                },
                "materials_or_isbns_returned": False,
                "request_retried": False,
                "course_key": next(s["course_key"] for s in samples if s["school_code"] == "FAS"),
            },
            {
                "source_title": "Harvard course Website link / Canvas destination",
                "source_url": FAS_WEBSITE_URL,
                "linked_from_course_detail_url": next(s["course_detail_url"] for s in samples if s["school_code"] == "FAS"),
                "checked_on": checked_on,
                "status": "source-access-limited",
                "observed_page_result": "The locator route redirected to a Canvas course page that was unavailable from the public fetch; no course material text was received.",
                "materials_or_isbns_returned": False,
                "request_retried": False,
                "course_key": next(s["course_key"] for s in samples if s["school_code"] == "FAS"),
            },
            {
                "source_title": "Harvard Business School public course-catalog route",
                "source_url": HBS_CATALOG_URL,
                "linked_from_course_detail_url": next(s["course_detail_url"] for s in samples if s["school_code"] == "HBSM"),
                "checked_on": checked_on,
                "status": "source-access-limited",
                "observed_page_result": "The public page showed a search panel and SAM Login, but did not return course-specific syllabus or textbook details.",
                "materials_or_isbns_returned": False,
                "request_retried": False,
                "course_key": next(s["course_key"] for s in samples if s["school_code"] == "HBSM"),
            },
        ],
        "summary": {
            "public_detail_pages_sampled": len(samples),
            "harvard_school_codes_sampled": len(school_codes),
            "harvard_school_pages_with_coop_and_syllabus_links": sum(
                "The Coop" in s["observed_material_link_labels"] and "Syllabus" in s["observed_material_link_labels"]
                for s in samples
            ),
            "non_harvard_cross_registration_pages_sampled": sum(s["school_code"] == "NONH" for s in samples),
            "course_specific_material_route_probes": 4,
            "other_official_course_page_routes_checked": 1,
            "named_book_links_added": 0,
            "courses_with_new_named_book_links": 0,
            "recurrence_eligible_resources_added": 0,
            "course_detail_page_sample_scope_complete_for_school_codes": True,
            "course_detail_page_scan_complete_for_all_8753_course_rows": False,
        },
    }
    return report


def write_report(root: Path = ROOT, checked_on: str = CHECKED_ON) -> dict[str, Any]:
    inventory_path = root / "data/expansion/harvard-offerings-2026-27/harvard.json.xz"
    materials_dir = root / "data/expansion/harvard-materials-2026-27"
    audit_path = materials_dir / "source-route-audit.json"
    manifest_path = materials_dir / "manifest.json"
    with lzma.open(inventory_path, "rt", encoding="utf-8") as source:
        courses = json.load(source)["courses"]
    report = build_audit(courses, checked_on)
    audit_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = audit_path.read_bytes()
    manifest["source_route_audit"] = {
        "checked_on": checked_on,
        "summary": report["summary"],
        "scope": report["scope"],
        "file": audit_path.name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    manifest["source_catalog"] = (
        "Public cross-school course search offerings from my.harvard.edu plus a 12-page sample of public course-detail routes; "
        "the Coop, syllabus, and Canvas routes did not expose course-specific material records."
    )
    manifest["access_limitation"] = (
        "The 11 sampled Harvard-school course pages publicly expose The Coop and Syllabus links, but no course-specific items were retrieved. "
        "The general Coop finder returned HTTP 403 and robots denial; the Law Coop route was robots-denied; Syllabus Explorer returned a JavaScript shell and its previously observed unauthenticated API response was HTTP 401; a public Website route redirected to an unavailable Canvas page. "
        "The linked HBS course-catalog route showed a SAM Login page without course-specific material details. These are source-access limits, not no-book findings. The materials ledger continues to preserve the separate public-description evidence and gaps for all 8,753 course identities."
    )
    files = manifest.setdefault("files", [])
    files[:] = [entry for entry in files if entry.get("file") != audit_path.name]
    files.append({"file": audit_path.name, "records": len(report["course_page_samples"]),
                  "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                  "collection": "sampled public Harvard course-detail and materials-route evidence"})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--checked-on", default=CHECKED_ON)
    args = parser.parse_args()
    report = write_report(args.root, args.checked_on)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
