#!/usr/bin/env python3
"""Capture Stanford's public syllabus archive term/subject search at a polite pace.

Uses only the public endpoints called by the saved official Syllabus Archive
front end. Each successful subject response is compressed and written before
the next request. A login/access/rate error stops the run and disables resume
network access; already cached responses are reused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/expansion/stanford-berkeley-course-materials-2026-27"
SOURCE_DIR = OUT / "source-captures"
SEARCH_DIR = SOURCE_DIR / "stanford-syllabus-search-F26"
TERMS_FILE = SOURCE_DIR / "stanford-syllabus-active-terms.json"
SUBJECTS_FILE = SOURCE_DIR / "stanford-syllabus-subjects.json"
CS_CACHE_FILE = SOURCE_DIR / "stanford-syllabus-F26-CS.json"
CS_HTTP_FILE = SOURCE_DIR / "stanford-syllabus-F26-CS-http.json"
ARCHIVE_APP_FILE = SOURCE_DIR / "stanford-syllabus-archive-app.js"
TERM = "F26"
CHECKED_ON = "2026-09-28"
PAUSE_SECONDS = 1.0
MAX_RESPONSE_BYTES = 3_000_000
USER_AGENT = "Mozilla/5.0 Topclass public syllabus research"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def request_one(subject_id: str) -> tuple[int | None, bytes, str | None, bool]:
    url = f"https://syllabus.stanford.edu/syllabus/searchCourses/{TERM}/{quote(subject_id, safe='')}/"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"})
    try:
        with urlopen(request, timeout=25) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            return response.status, body, response.headers.get("Content-Type"), len(body) > MAX_RESPONSE_BYTES
    except HTTPError as exc:
        return exc.code, b"", exc.headers.get("Content-Type") if exc.headers else None, False
    except (OSError, URLError, TimeoutError, ValueError) as exc:
        return None, b"", None, False


def load_seed_data() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    terms = read_json(TERMS_FILE)
    subjects = read_json(SUBJECTS_FILE)
    if not any(item.get("term") == TERM and item.get("title") == "Fall 2026" for item in terms):
        raise ValueError(f"Saved Stanford public term list does not include {TERM} Fall 2026")
    if not all(isinstance(item.get("id"), str) and item.get("id") for item in subjects):
        raise ValueError("Saved Stanford subject selector list has invalid entries")
    if not ARCHIVE_APP_FILE.exists():
        raise FileNotFoundError(ARCHIVE_APP_FILE)
    app_text = ARCHIVE_APP_FILE.read_text(encoding="utf-8", errors="replace")
    if "/syllabus/searchCourses/" not in app_text:
        raise ValueError("The saved public app bundle does not contain its searchCourses route")
    return terms, subjects


def course_summary(courses: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "course_rows": len(courses),
        "orig_course_ids": sorted({item.get("origCourseId") for item in courses if item.get("origCourseId")}),
        "syllabus_visibility_counts": dict(sorted(Counter(str(item.get("syllabusVisibility") or "NOT_STATED") for item in courses).items())),
        "has_syllabus_counts": dict(sorted(Counter(str(bool(item.get("hasSyllabus"))).lower() for item in courses).items())),
        "public_syllabus_rows": sum(item.get("syllabusVisibility") == "PUBLIC" and item.get("hasSyllabus") for item in courses),
        "institution_only_rows": sum(item.get("syllabusVisibility") == "INSTITUTION" and item.get("hasSyllabus") for item in courses),
        "course_only_rows": sum(item.get("syllabusVisibility") == "COURSE" and item.get("hasSyllabus") for item in courses),
        "rows_without_syllabus_flag": sum(not item.get("hasSyllabus") for item in courses),
    }


def build_capture(query_network: bool = True) -> dict[str, Any]:
    terms, subjects = load_seed_data()
    SEARCH_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = SEARCH_DIR / "manifest.json"
    old_manifest = read_json(manifest_path) if manifest_path.exists() else {}
    if old_manifest.get("stopped_on_access_or_rate_error"):
        query_network = False

    metadata_by_subject = {item["subject_id"]: item for item in old_manifest.get("subject_responses", [])}
    stop_status: dict[str, Any] | None = old_manifest.get("stop_status")
    network_requests = int(old_manifest.get("network_requests_in_this_sweep", 0))
    if stop_status:
        query_network = False

    # The first Computer Science response was saved before the sweep began.
    if "CS" not in metadata_by_subject and CS_CACHE_FILE.exists() and CS_HTTP_FILE.exists():
        body = CS_CACHE_FILE.read_bytes()
        data = json.loads(body)
        response = read_json(CS_HTTP_FILE)
        metadata_by_subject["CS"] = {
            "subject_id": "CS",
            "subject_title": next((item["title"] for item in subjects if item["id"] == "CS"), "Computer Science"),
            "request_url": "https://syllabus.stanford.edu/syllabus/searchCourses/F26/CS/",
            "status_code": response.get("status_code"),
            "content_type": response.get("content_type"),
            "body_file": str(CS_CACHE_FILE.relative_to(OUT)),
            "body_bytes": len(body),
            "body_sha256": sha256(body),
            "result_count": len(data),
            "course_summary": course_summary(data),
            "request_method": "single public UI-route GET; cached before this subject sweep",
        }

    ordered_subjects = sorted(subjects, key=lambda item: item["id"].casefold())
    for subject in ordered_subjects:
        subject_id = subject["id"]
        if subject_id in metadata_by_subject:
            continue
        if not query_network:
            break
        time.sleep(PAUSE_SECONDS)
        request_url = f"https://syllabus.stanford.edu/syllabus/searchCourses/{TERM}/{quote(subject_id, safe='')}/"
        status, body, content_type, truncated = request_one(subject_id)
        network_requests += 1
        outcome = {
            "subject_id": subject_id,
            "subject_title": subject["title"],
            "request_url": request_url,
            "status_code": status,
            "content_type": content_type,
            "checked_on": CHECKED_ON,
            "body_bytes": len(body),
            "truncated": truncated,
        }
        if status == 200 and not truncated:
            try:
                data = json.loads(body)
            except json.JSONDecodeError as exc:
                outcome.update({"result_count": 0, "outcome": f"invalid JSON: {exc}"})
                stop_status = {"subject_id": subject_id, "status_code": status, "reason": "invalid-json-response"}
                query_network = False
            else:
                cache_file = SEARCH_DIR / f"{subject_id}.json.xz"
                compressed = lzma.compress(body, preset=6)
                cache_file.write_bytes(compressed)
                outcome.update({
                    "result_count": len(data) if isinstance(data, list) else 0,
                    "body_file": str(cache_file.relative_to(OUT)),
                    "compressed_bytes": len(compressed),
                    "compressed_sha256": sha256(compressed),
                    "outcome": "saved-public-course-search-response" if isinstance(data, list) else "unexpected-json-shape",
                })
                if isinstance(data, list):
                    outcome["course_summary"] = course_summary(data)
                if not isinstance(data, list):
                    stop_status = {"subject_id": subject_id, "status_code": status, "reason": "unexpected-json-shape"}
                    query_network = False
        elif status in {401, 403, 429} or (status is not None and status >= 500) or status is None or truncated:
            outcome["outcome"] = "access-or-rate-limited; no retry"
            stop_status = {"subject_id": subject_id, "status_code": status, "reason": "access-rate-transport-or-size-limit"}
            query_network = False
            if body:
                partial = SEARCH_DIR / f"{subject_id}.partial"
                partial.write_bytes(body)
                outcome["partial_file"] = str(partial.relative_to(OUT))
                outcome["partial_sha256"] = sha256(body)
        elif status == 404:
            outcome["outcome"] = "not-found-subject-route; no course rows inferred"
        else:
            outcome["outcome"] = "unexpected-status; stopped without retry"
            stop_status = {"subject_id": subject_id, "status_code": status, "reason": "unexpected-http-status"}
            query_network = False

        metadata_by_subject[subject_id] = outcome
        manifest = make_manifest(terms, subjects, metadata_by_subject, stop_status)
        manifest["network_requests_in_this_sweep"] = network_requests
        write_json(manifest_path, manifest)
        print(f"{subject_id}: HTTP {status}; rows={outcome.get('result_count', 0)}; cached", flush=True)
        if stop_status:
            break

    manifest = make_manifest(terms, subjects, metadata_by_subject, stop_status)
    manifest["network_requests_in_this_sweep"] = network_requests
    write_json(manifest_path, manifest)
    return manifest


def make_manifest(terms: list[dict[str, Any]], subjects: list[dict[str, Any]],
                  metadata_by_subject: dict[str, dict[str, Any]], stop_status: dict[str, Any] | None) -> dict[str, Any]:
    response_summaries = [item.get("course_summary", {}) for item in metadata_by_subject.values()]
    visibility = Counter()
    syllabus_flags = Counter()
    orig_ids = set()
    row_count = 0
    public_syllabus = institution_only = course_only = no_syllabus = 0
    for summary in response_summaries:
        row_count += int(summary.get("course_rows", 0))
        orig_ids.update(summary.get("orig_course_ids", []))
        visibility.update(summary.get("syllabus_visibility_counts", {}))
        syllabus_flags.update(summary.get("has_syllabus_counts", {}))
        public_syllabus += int(summary.get("public_syllabus_rows", 0))
        institution_only += int(summary.get("institution_only_rows", 0))
        course_only += int(summary.get("course_only_rows", 0))
        no_syllabus += int(summary.get("rows_without_syllabus_flag", 0))
    response_hashes = [item.get("compressed_sha256") or item.get("body_sha256") for item in metadata_by_subject.values() if item.get("compressed_sha256") or item.get("body_sha256")]
    return {
        "institution": "Stanford University",
        "academic_term": "Fall 2026",
        "term_id": TERM,
        "checked_on": CHECKED_ON,
        "source_url": "https://syllabus.stanford.edu/syllabus/",
        "search_endpoint_template": "https://syllabus.stanford.edu/syllabus/searchCourses/{term}/{subject}/",
        "capture_scope": "The public Stanford Syllabus Archive's current Fall 2026 term and subject selector, queried by each subject. Course search rows are section-level archive metadata; only PUBLIC syllabusVisibility rows may be opened as syllabus content.",
        "official_active_terms": terms,
        "subject_selector_count": len(subjects),
        "subject_selector_ids": [item["id"] for item in subjects],
        "subjects_queried": len(metadata_by_subject),
        "responses_cached": len(response_hashes),
        "stop_status": stop_status,
        "stopped_on_access_or_rate_error": bool(stop_status),
        "network_requests_in_this_sweep": 0,
        "course_rows": row_count,
        "unique_orig_course_ids": len(orig_ids),
        "syllabus_visibility_counts": dict(sorted(visibility.items())),
        "has_syllabus_counts": dict(sorted(syllabus_flags.items())),
        "public_syllabus_rows": public_syllabus,
        "institution_only_rows": institution_only,
        "course_only_rows": course_only,
        "rows_without_syllabus_flag": no_syllabus,
        "seed_input_sha256": {
            str(path.relative_to(OUT)): sha256(path.read_bytes())
            for path in [TERMS_FILE, SUBJECTS_FILE, ARCHIVE_APP_FILE]
        },
        "subject_responses": [metadata_by_subject[key] for key in sorted(metadata_by_subject)],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Recompute summary from saved per-subject responses without requests.")
    args = parser.parse_args()
    try:
        manifest = build_capture(query_network=not args.offline)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps({key: manifest.get(key) for key in (
        "term_id", "subject_selector_count", "subjects_queried", "network_requests_in_this_sweep",
        "course_rows", "public_syllabus_rows", "institution_only_rows", "course_only_rows",
        "rows_without_syllabus_flag", "stop_status"
    )}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
