#!/usr/bin/env python3
"""Write cached Penn/Yale bookstore route outcomes without retrying blocked pages.

The B&N routes returned HTTP 403 to the single current direct request. Penn's
public web-reader page exposed only a cached form shell. This script writes that
access evidence; it does not query terms or infer per-course material results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/expansion/penn-yale-bookstore-access-2026-27"
CHECKED_ON = "2026-09-28"

CAPTURE: dict[str, Any] = {
    "institution_group": ["University of Pennsylvania", "Yale University"],
    "catalog_year": "2026-27",
    "checked_on": CHECKED_ON,
    "capture_scope": "Official bookstore landing/form routes only. No term selector was submitted and no course-specific result card was retrieved.",
    "network_policy": "One direct GET per provided route; no retry, alternate endpoint, feed, or authenticated channel was used after HTTP 403.",
    "course_material_rows": [],
    "sources": [
        {
            "institution": "University of Pennsylvania",
            "source_url": "https://upenn.bncollege.com/course-material/course-finder",
            "source_title": "Find Course Materials | University of Pennsylvania Official Bookstore",
            "checked_on": CHECKED_ON,
            "access_status": "source-access-limited",
            "web_reader_outcome": "A public reader returned the course-finder form shell, but marked its source crawl as 1.9 years old; this is stale form evidence, not a current term result.",
            "web_reader_excerpt": "Term · Department · Course # · Section · Retrieve Materials",
            "web_reader_scope": "Static form labels only; no selected term/course/section and no material cards were visible in the captured response.",
            "direct_http_outcome": {
                "attempts": 1,
                "status_code": 403,
                "result": "HTTP 403 Forbidden",
            },
            "current_term_queries_attempted": [],
            "course_specific_results": [],
            "gap": "The current bookstore route refused the single direct request. No term or course results were recoverable; existing Penn catalog-only rows remain separate.",
        },
        {
            "institution": "Yale University",
            "source_url": "https://yale.bncollege.com/shop/yale/page/find-textbooks",
            "source_title": "Yale Official Bookstore textbook finder",
            "checked_on": CHECKED_ON,
            "access_status": "source-access-limited",
            "web_reader_outcome": "The public web reader reported that the provided URL was not accessible through that tool.",
            "web_reader_excerpt": "URL not accessible via this tool.",
            "web_reader_scope": "No bookstore page content or course form was returned.",
            "direct_http_outcome": {
                "attempts": 1,
                "status_code": 403,
                "result": "HTTP 403 Forbidden",
            },
            "current_term_queries_attempted": [],
            "course_specific_results": [],
            "gap": "The bookstore route refused the single direct request and the web reader could not open it. No term or course results were recoverable; existing Yale catalog-only rows remain separate.",
        },
    ],
    "status_meaning": "source-access-limited means the official current bookstore page/results could not be retrieved. It does not mean a course has no books or materials.",
}


def write_snapshot(out_dir: Path = OUT) -> dict[str, Any]:
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(CAPTURE, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    capture_file = "bookstore-access-outcomes.json"
    (out_dir / capture_file).write_bytes(payload)
    manifest = {
        "institution_group": CAPTURE["institution_group"],
        "catalog_year": CAPTURE["catalog_year"],
        "checked_on": CHECKED_ON,
        "scope_note": CAPTURE["capture_scope"],
        "term_queries_attempted": 0,
        "course_specific_results": 0,
        "status_counts": {"source-access-limited": 2},
        "files": [{
            "file": capture_file,
            "collection": "source-captures",
            "records": len(CAPTURE["sources"]),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }],
        "notes": [
            "The Penn reader response is a stale page-shell capture, not a current offering or adoption result.",
            "Each official route received one direct HTTP request; both returned 403 and were not retried.",
            "This source-capture collection intentionally contains no course rows and must not be merged into the course materials ledger.",
        ],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    manifest = write_snapshot(args.out)
    print(json.dumps({
        "capture_records": manifest["files"][0]["records"],
        "term_queries_attempted": manifest["term_queries_attempted"],
        "course_specific_results": manifest["course_specific_results"],
        "status_counts": manifest["status_counts"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
