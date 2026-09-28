#!/usr/bin/env python3
"""Fetch public Coursedog university catalogs observed in the official catalog UI."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import time
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCE_CONFIG = ROOT / "data" / "expansion" / "coursedog-sources-2026-27.json"
USER_AGENT = "Topclass public catalog research/0.5"
MAX_RESPONSE_BYTES = 20_000_000


class CatalogFetchError(RuntimeError):
    pass


def request_json(url: str, *, method: str = "GET", body: dict[str, Any] | None = None,
                 origin: str, timeout: float = 45) -> dict[str, Any]:
    payload = None if body is None else json.dumps(body, separators=(",", ":")).encode()
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Origin": origin,
        "X-Requested-With": "catalog",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=payload, headers=headers, method=method)
    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise CatalogFetchError(f"Response exceeded {MAX_RESPONSE_BYTES} bytes")
            value = json.loads(raw)
    except HTTPError as exc:
        raise CatalogFetchError(f"Catalog API returned HTTP {exc.code} for {url.split('?')[0]}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CatalogFetchError(f"Catalog API request failed for {url.split('?')[0]}: {exc}") from exc
    if not isinstance(value, dict):
        raise CatalogFetchError("Catalog API returned a non-object JSON response")
    if "error" in value:
        raise CatalogFetchError(f"Catalog API error: {value['error']}")
    return value


def load_catalog_metadata(source: dict[str, Any], api_base: str) -> dict[str, Any]:
    root_url = source["root_url"]
    url = f"{api_base}/catalogs/urls?url={quote(root_url, safe='')}"
    data = request_json(url, origin=root_url)
    catalog = data.get("catalog")
    school_id = data.get("school")
    if not isinstance(catalog, dict) or not catalog.get("id") or not school_id:
        raise CatalogFetchError(f"Could not resolve catalog metadata for {source['key']}")
    if not catalog.get("effectiveStartDate"):
        raise CatalogFetchError(f"No effective-date anchor for {source['key']}")
    return {
        "school_id": school_id,
        "catalog_id": catalog["id"],
        "catalog_display_name": catalog.get("displayName", ""),
        "effective_date": catalog["effectiveStartDate"],
        "course_search_configuration_id": catalog.get("courseSearchConfigurationId", ""),
    }


def search_page(source: dict[str, Any], metadata: dict[str, Any], api_base: str,
                *, skip: int, limit: int) -> dict[str, Any]:
    school_id = quote(metadata["school_id"], safe="")
    path = f"{api_base}/cm/{school_id}/courses/search/{quote('$filters', safe='')}"
    params = {
        "catalogId": metadata["catalog_id"],
        "skip": str(skip),
        "limit": str(limit),
        "orderBy": source["order_by"],
        "formatDependents": "false",
        "effectiveDatesRange": f"{metadata['effective_date']},{metadata['effective_date']}",
        "ignoreEffectiveDating": "false",
        "ignoreTotalCount": "false",
        "columns": source["columns"],
    }
    url = f"{path}?{urlencode(params)}"
    body = {
        "condition": "AND",
        "filters": [{
            "filters": source["filters"],
            "id": source["filter_group_id"],
            "condition": "and",
        }],
    }
    return request_json(url, method="POST", body=body, origin=source["root_url"])


def normalize_department(value: Any) -> dict[str, Any] | str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        fields = ("id", "sisId", "name", "displayName", "catalogDisplayName", "subjectCodes")
        return {key: value[key] for key in fields if key in value}
    return str(value)


def normalize_course(row: dict[str, Any], source: dict[str, Any], metadata: dict[str, Any],
                     checked_on: str) -> dict[str, Any]:
    departments = [normalize_department(item) for item in row.get("departments", [])]
    primary_department = row.get("department") or ""
    if not primary_department and departments:
        first = departments[0]
        primary_department = (
            first.get("displayName") or first.get("name") or ""
            if isinstance(first, dict) else first
        )
    return {
        "course_record_id": str(row.get("id") or row.get("_id") or ""),
        "code": row.get("code") or row.get("courseNumber") or "",
        "title": row.get("longName") or row.get("displayName") or row.get("name") or "",
        "description": row.get("description") or "",
        "subject_code": row.get("subjectCode") or "",
        "catalog_department": primary_department,
        "departments": departments,
        "career": row.get("career") or "",
        "college": row.get("college") or "",
        "course_group_id": row.get("courseGroupId") or "",
        "course_identifier": row.get("courseIdentifier") or "",
        "alternative_code": row.get("alternativeCode") or "",
        "credits": row.get("credits"),
        "grade_mode": row.get("gradeMode"),
        "components": row.get("components"),
        "cross_listed_courses": row.get("crossListedCourses") or [],
        "catalog_status": row.get("status") or "",
        "effective_start": row.get("effectiveStartDate"),
        "effective_end": row.get("effectiveEndDate"),
        "catalog_key": source["key"],
        "catalog_scope": source["catalog_scope"],
        "catalog_name": metadata["catalog_display_name"],
        "catalog_id": metadata["catalog_id"],
        "catalog_snapshot_date": checked_on,
        "source_url": source["root_url"] + "/courses",
        "degree_role": "Not mapped to a specific degree requirement",
        "term_offerings": [],
        "materials_research_status": "Not researched in this catalog import",
        "knowledge_processed": False,
    }


def fetch_catalog(source: dict[str, Any], api_base: str, *, limit: int = 500,
                  delay: float = 0.25, checked_on: str | None = None) -> dict[str, Any]:
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500 (500 was live-verified)")
    checked_on = checked_on or date.today().isoformat()
    metadata = load_catalog_metadata(source, api_base)
    first = search_page(source, metadata, api_base, skip=0, limit=limit)
    total = first.get("listLength")
    if not isinstance(total, int) or total < 0:
        raise CatalogFetchError("Course search response has no valid listLength")
    if first.get("skip") != 0 or not isinstance(first.get("data"), list):
        raise CatalogFetchError("Unexpected first-page response shape")

    raw_rows = list(first["data"])
    skip = len(raw_rows)
    while skip < total:
        if delay:
            time.sleep(delay)
        page = search_page(source, metadata, api_base, skip=skip, limit=limit)
        if page.get("listLength") != total:
            raise CatalogFetchError("Catalog changed during pagination; discard and recapture the snapshot")
        rows = page.get("data")
        if page.get("skip") != skip or not isinstance(rows, list) or not rows:
            raise CatalogFetchError(f"Unexpected or empty page at skip={skip}")
        raw_rows.extend(rows)
        skip += len(rows)
    if len(raw_rows) != total:
        raise CatalogFetchError(f"Expected {total} catalog rows but received {len(raw_rows)}")

    return {
        "source": {
            **source,
            **metadata,
            "checked_on": checked_on,
            "record_count": total,
            "page_size": limit,
            "source_kind": "active catalog records; term-specific scheduling is a separate source",
        },
        "courses": [normalize_course(row, source, metadata, checked_on) for row in raw_rows],
    }


def write_snapshot(out_dir: Path, snapshots: list[dict[str, Any]]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"catalog_year": "2026-27", "catalogs": []}
    for snapshot in snapshots:
        key = snapshot["source"]["key"]
        raw = (json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        name = f"{key}.json.xz"
        (out_dir / name).write_bytes(compressed)
        manifest["catalogs"].append({
            "key": key,
            "file": name,
            "records": len(snapshot["courses"]),
            "compressed_bytes": len(compressed),
            "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
            "catalog_name": snapshot["source"]["catalog_display_name"],
            "effective_date": snapshot["source"]["effective_date"],
            "checked_on": snapshot["source"]["checked_on"],
            "source_url": snapshot["source"]["root_url"] + "/courses",
        })
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved {sum(x['records'] for x in manifest['catalogs'])} catalog records to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", choices=("all", "berkeley-undergraduate", "berkeley-graduate", "stanford"), default="all")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "coursedog-2026-27")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--delay", type=float, default=0.25, help="Pause between catalog API pages")
    args = parser.parse_args()
    try:
        config = json.loads(SOURCE_CONFIG.read_text(encoding="utf-8"))
        sources = config["sources"]
        if args.catalog != "all":
            sources = [source for source in sources if source["key"] == args.catalog]
        snapshots = [fetch_catalog(source, config["api_base"], limit=args.limit, delay=args.delay)
                     for source in sources]
        write_snapshot(args.out, snapshots)
    except (OSError, ValueError, KeyError, TypeError, CatalogFetchError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
