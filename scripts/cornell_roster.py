#!/usr/bin/env python3
"""Import Cornell's public term-specific Class Roster with its documented rate limit."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API_BASE = "https://classes.cornell.edu/api/2.0"
USER_AGENT = "Topclass public course catalog research/0.5"
MAX_RESPONSE_BYTES = 20_000_000


class CornellApi:
    def __init__(self, delay: float = 1.05) -> None:
        self.delay = delay
        self.last_request = 0.0

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        now = time.monotonic()
        wait = self.delay - (now - self.last_request)
        if wait > 0:
            time.sleep(wait)
        url = f"{API_BASE}/{path}.json"
        if params:
            url += "?" + urlencode(params, doseq=True)
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urlopen(req, timeout=45) as response:
                self.last_request = time.monotonic()
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise RuntimeError(f"Response exceeded {MAX_RESPONSE_BYTES} bytes: {path}")
                data = json.loads(raw)
        except HTTPError as exc:
            raise RuntimeError(f"Cornell Class Roster returned HTTP {exc.code}: {path}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cornell Class Roster request failed: {path}: {exc}") from exc
        if not isinstance(data, dict) or data.get("status") != "success":
            raise RuntimeError(f"Cornell Class Roster returned an error for {path}")
        return data


def read_cache(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) and value.get("status") == "success" else None


def fetch_cached(api: CornellApi, cache_dir: Path, path: str,
                 params: dict[str, Any] | None = None) -> dict[str, Any]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    name = path.replace("/", "_")
    if params:
        name += "_" + "_".join(f"{key}-{value}" for key, value in sorted(params.items()))
    cache_path = cache_dir / (name + ".json")
    value = read_cache(cache_path)
    if value is not None:
        return value
    value = api.get(path, params)
    cache_path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
                          encoding="utf-8")
    return value


def normalize_course(course: dict[str, Any], subject: dict[str, Any], roster: str,
                     term_description: str, roster_dttm: str, checked_on: str) -> dict[str, Any]:
    code = str(course.get("catalogNbr") or "").strip()
    subject_code = str(course.get("subject") or subject.get("value") or "").strip()
    title = course.get("titleLong") or course.get("titleShort") or ""
    career_code = str(course.get("acadCareer") or "").strip()
    career = {"UG": "Undergraduate", "GR": "Graduate"}.get(career_code, career_code or "Not established")
    source_url = f"https://classes.cornell.edu/browse/roster/{roster}/subject/{subject_code}"
    return {
        "course_key": f"cornell:{subject_code}:{code}",
        "course_record_id": str(course.get("crseId") or f"{subject_code}:{code}"),
        "code": f"{subject_code} {code}".strip(),
        "catalog_number": code,
        "title": title,
        "description": course.get("description") or "",
        "subject_code": subject_code,
        "catalog_department": subject.get("descrformal") or subject.get("descr") or "",
        "departments": [{"name": subject.get("descrformal") or subject.get("descr") or "",
                         "subject_code": subject_code}],
        "career": career,
        "college": course.get("acadGroup") or "",
        "course_group_id": str(course.get("crseId") or ""),
        "credits": course.get("catalogCredits"),
        "prerequisites": course.get("catalogPrereq") or course.get("catalogPrereqCoreq") or "",
        "corequisites": course.get("catalogCoreq") or "",
        "distribution_attributes": course.get("crseAttrs") or [],
        "attribute_groups": course.get("crseAttrValueGroups") or [],
        "last_terms_offered": course.get("lastTermsOffered") or "",
        "cross_listing": {
            "catalog_crosslisted": course.get("catalogCrosslisted"),
            "catalog_crosslistings": course.get("catalogCrosslistings"),
        },
        "term_offering": {
            "roster": roster,
            "term_description": term_description,
            "roster_last_updated": roster_dttm,
            "course_offer_number": course.get("crseOfferNbr"),
            "enrollment_group_count": len(course.get("enrollGroups") or []),
            "class_attributes": course.get("crseAttrs") or [],
        },
        "source_url": source_url,
        "source_urls": [source_url],
        "checked_on": checked_on,
        "degree_role": "Not mapped to a specific degree requirement",
        "materials_research_status": "Not researched in this roster import",
        "knowledge_processed": False,
    }


def import_rosters(rosters: list[str], *, cache_dir: Path, delay: float = 1.05,
                   checked_on: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    api = CornellApi(delay=delay)
    roster_data = fetch_cached(api, cache_dir, "config/rosters").get("data", {}).get("rosters", [])
    roster_by_code = {row["slug"]: row for row in roster_data}
    for roster in rosters:
        if roster not in roster_by_code:
            raise RuntimeError(f"Roster {roster} is not currently published by Cornell")

    courses: dict[str, dict[str, Any]] = {}
    roster_stats = []
    for roster in rosters:
        roster_info = roster_by_code[roster]
        subject_data = fetch_cached(api, cache_dir, "config/subjects", {"roster": roster})
        subjects = subject_data.get("data", {}).get("subjects", [])
        roster_courses = 0
        roster_versions: set[str] = set()
        for subject in subjects:
            code = str(subject.get("value") or "").strip()
            if not code:
                continue
            response = fetch_cached(api, cache_dir, "search/classes",
                                    {"roster": roster, "subject": code})
            roster_dttm = str(response.get("meta", {}).get("rosterDttm") or "")
            if roster_dttm:
                roster_versions.add(roster_dttm)
            classes = response.get("data", {}).get("classes", [])
            roster_courses += len(classes)
            for item in classes:
                course = normalize_course(item, subject, roster, roster_info.get("descr", roster),
                                          roster_dttm, checked_on)
                key = course["course_key"]
                prior = courses.get(key)
                if prior is None:
                    course["term_offerings"] = [course.pop("term_offering")]
                    courses[key] = course
                else:
                    offering = course.pop("term_offering")
                    if offering not in prior["term_offerings"]:
                        prior["term_offerings"].append(offering)
                    if course["description"] and course["description"] != prior["description"]:
                        prior.setdefault("description_variants", []).append({
                            "roster": roster, "description": course["description"]
                        })
                    for url in course["source_urls"]:
                        if url not in prior["source_urls"]:
                            prior["source_urls"].append(url)
        roster_stats.append({"roster": roster, "description": roster_info.get("descr", roster),
                             "subject_count": len(subjects), "class_course_rows": roster_courses,
                             "roster_data_versions": sorted(roster_versions)})

    rows = list(courses.values())
    rows.sort(key=lambda row: (row["subject_code"], row["catalog_number"], row["title"]))
    payload = {"institution": "Cornell University", "courses": rows}
    manifest = {
        "catalog_year": "2026-27",
        "institution": "Cornell University",
        "source_kind": "term-specific class rosters; only roster-visible courses are returned",
        "checked_on": checked_on,
        "rosters": roster_stats,
        "roster_course_rows": sum(x["class_course_rows"] for x in roster_stats),
        "unique_course_records": len(rows),
        "rate_limit_seconds": delay,
        "source_url": "https://classes.cornell.edu/",
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "cornell.json.xz", "institution": payload["institution"],
             "records": len(payload["courses"]), "compressed_bytes": len(compressed),
             "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Cornell course records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rosters", default="FA26", help="Comma-separated published roster codes")
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/topclass-cornell-roster-cache"))
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "cornell-roster-2026-27")
    parser.add_argument("--delay", type=float, default=1.05,
                        help="Per Cornell API request delay; official guidance is at least 1 second")
    args = parser.parse_args()
    try:
        rosters = [value.strip() for value in args.rosters.split(",") if value.strip()]
        payload, manifest = import_rosters(rosters, cache_dir=args.cache_dir, delay=args.delay)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
