import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener

from course_map import read_payload
from materials_ledger import canonical_isbn
from reading_enrichment import plain


CMU_LIBRARY = "https://www.library.cmu.edu/search?q=physics"
CMU_AUTHORIZATION = {
    "source_url": "https://www.library.cmu.edu/services/course-reserves",
    "evidence_excerpt": "https://cmu.primo.exlibrisgroup.com/discovery/search?tab=CourseReserves&sortby=rank&vid=01CMU_INST:01CMU&lang=en",
}
API_HOST = "api-na.hosted.exlibrisgroup.com"
INVENTORY = "cmu-catalog-2026-27"
CHECKED_ON = "2026-10-01"


class AccessLimit(ValueError):
    pass


def checked_public_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in {None, 443}:
        raise ValueError("Only unauthenticated standard HTTPS metadata routes are allowed")
    parameters = dict(parse_qsl(parsed.query))
    if parsed.hostname == "www.library.cmu.edu" and parsed.path == "/search" and parameters == {"q": "physics"}:
        return url
    if parsed.hostname == API_HOST and parsed.path == "/primo/v1/search" and parameters.get("vid") == "01CMU_INST:01CMU" and parameters.get("tab") == "CourseReserves" and parameters.get("scope") == "CourseReserves":
        return url
    raise ValueError("Unapproved public CMU metadata route")


class MetadataRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        checked_public_url(new_url)
        if urlsplit(new_url).hostname != urlsplit(request.full_url).hostname:
            raise ValueError("Cross-host metadata redirect is not permitted")
        return super().redirect_request(request, response, code, message, headers, new_url)


def discover_cmu_route(html):
    match = re.search(r'fetch\("(https://[^"\n]+tab=CourseReserves[^\n]+)', html)
    if not match or '"+encodeURIComponent(st)+"' not in match.group(1):
        raise ValueError("Official CMU page did not expose its public course-reserve request")
    first, last = match.group(1).split('"+encodeURIComponent(st)+"', 1)
    last = last.split('").then', 1)[0].rstrip('" )')
    parsed = urlsplit(first + "physics" + last)
    checked_public_url(parsed.geturl())
    parameters = dict(parse_qsl(parsed.query))
    if parsed.scheme != "https" or parsed.hostname != API_HOST or parsed.path != "/primo/v1/search":
        raise ValueError("Unexpected public library API route")
    if parameters.get("vid") != "01CMU_INST:01CMU" or parameters.get("tab") != "CourseReserves" or parameters.get("scope") != "CourseReserves":
        raise ValueError("Unexpected library or course-reserve scope")
    return parameters | {"endpoint": urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))}


def request_url(route, prefix, offset):
    parameters = {key: value for key, value in route.items() if key != "endpoint"}
    parameters.update(q="any,contains," + prefix, limit="100", offset=str(offset))
    return route["endpoint"] + "?" + urlencode(parameters)


def public_url(url):
    parsed = urlsplit(url)
    parameters = [(key, value) for key, value in parse_qsl(parsed.query) if key.lower() != "apikey"]
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(parameters), ""))


def fetch(url, *, json_result=False):
    checked_public_url(url)
    try:
        with build_opener(MetadataRedirects()).open(url, timeout=30) as response:
            checked_public_url(response.geturl())
            if urlsplit(response.geturl()).hostname != urlsplit(url).hostname:
                raise ValueError("Unexpected cross-host redirect")
            allowed = {"application/json"} if json_result else {"text/html"}
            if response.headers.get_content_type() not in allowed:
                raise ValueError("Unexpected metadata content type")
            raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError("Metadata response exceeds the safety bound")
    except HTTPError as error:
        if error.code in {401, 403, 429}:
            raise AccessLimit("HTTP " + str(error.code)) from None
        raise ValueError("HTTP " + str(error.code)) from None
    except URLError:
        raise ValueError("Network retrieval failed") from None
    if json_result:
        try:
            return json.loads(raw)
        except (ValueError, UnicodeError):
            raise ValueError("Expected public library metadata JSON, not a blocked or login page") from None
    return raw.decode("utf-8")


class PublicMetadataClient:
    def __init__(self, folder, *, downloader=None, delay=0.25):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.downloader = downloader or fetch
        self.delay = delay
        self.stop_path = self.folder / "public-access-stop.json"

    @property
    def stopped(self):
        return self.stop_path.exists()

    def stop(self, reason):
        self.stop_path.write_text(json.dumps({"checked_on": CHECKED_ON, "status": reason}, sort_keys=True) + "\n")

    def get(self, url, *, json_result=False):
        checked_public_url(url)
        public = public_url(url)
        path = self.folder / ("request-" + hashlib.sha256(public.encode()).hexdigest() + ".json")
        if json_result and path.exists():
            try:
                checkpoint = json.loads(path.read_text())
                payload = checkpoint["payload"]
                encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
                if checkpoint["request_url"] != public or checkpoint["payload_sha256"] != hashlib.sha256(encoded).hexdigest():
                    raise ValueError("Public metadata checkpoint failed hash or route verification")
                return payload
            except (KeyError, ValueError, TypeError):
                self.stop("metadata-checkpoint-integrity-stop")
                raise ValueError("Public metadata checkpoint failed verification") from None
        if self.stopped:
            raise AccessLimit("Persisted public access stop; no new metadata requests")
        try:
            payload = self.downloader(url, json_result=json_result)
            if json_result:
                encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
                client_key = dict(parse_qsl(urlsplit(url).query)).get("apikey")
                if client_key and client_key in encoded.decode():
                    raise ValueError("Response reflects public client key; checkpoint refused")
                checkpoint = {"request_url": public, "checked_on": CHECKED_ON,
                              "payload_sha256": hashlib.sha256(encoded).hexdigest(), "payload": payload}
                path.write_text(json.dumps(checkpoint, ensure_ascii=False, sort_keys=True) + "\n")
            return payload
        except HTTPError as error:
            if error.code in {401, 403, 429}:
                self.stop("HTTP " + str(error.code))
                raise AccessLimit("HTTP " + str(error.code)) from None
            raise ValueError("HTTP " + str(error.code)) from None
        except AccessLimit:
            self.stop("public-access-stopped")
            raise
        except ValueError as error:
            if re.fullmatch(r"HTTP (?:401|403|429)", str(error)):
                self.stop("public-access-stopped")
                raise AccessLimit(str(error)) from None
            self.stop("metadata-integrity-stop")
            raise ValueError("Public metadata retrieval or checkpoint failed") from None
        finally:
            time.sleep(self.delay)


def checked_page(payload, offset, expected_total=None):
    if not isinstance(payload, dict) or not isinstance(payload.get("docs"), list):
        raise ValueError("Missing public reserve records")
    total = payload.get("info", {}).get("total")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise ValueError("Missing reserve search total")
    if expected_total is not None and total != expected_total:
        raise ValueError("Reserve search changed during pagination")
    if offset < total and not payload["docs"]:
        raise ValueError("Reserve pagination ended before the reported total")
    if len(payload["docs"]) > 100 or offset + len(payload["docs"]) > total:
        raise ValueError("Reserve pagination exceeds its reported bounds")
    return total, payload["docs"]


def field_values(container, name):
    if not isinstance(container, dict):
        raise ValueError("Malformed library bibliography container")
    values = container.get(name, [])
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise ValueError("Malformed library bibliography field: " + name)
    return values


def parse_document(document):
    if not isinstance(document, dict) or not isinstance(document.get("pnx"), dict):
        raise ValueError("Malformed public library record")
    pnx = document.get("pnx", {})
    display = pnx.get("display", {})
    control = pnx.get("control", {})
    records = field_values(control, "recordid")
    record_id = records[0] if records else "missing"
    rejection = lambda reason: {"record_id": record_id, "reason": reason}
    if field_values(display, "type") != ["book"]:
        return [], [rejection("not-book")]
    titles = field_values(display, "title")
    courses = field_values(display, "crsinfo")
    if not records or not re.fullmatch(r"[A-Za-z0-9_-]+", record_id) or len(titles) != 1 or not titles[0].strip():
        return [], [rejection("unsupported-book-identity")]
    if not courses:
        return [], [rejection("no-course-reserve-relationship")]
    bibliography = {name: field_values(display, name) for name in ("title", "creator", "edition", "publisher", "identifier", "creationdate") if name in display}
    isbns = field_values(pnx.get("addata", {}), "isbn")
    bibliography["isbn"] = isbns
    normalized = {canonical_isbn(value) for value in isbns}
    valid = normalized - {None, ""}
    selected = next((value for value in isbns if canonical_isbn(value)), None) if len(valid) == 1 and None not in normalized and "" not in normalized else None
    if selected and len(selected.replace("-", "")) == 10:
        selected = next((value for value in isbns if len(value.replace("-", "")) == 13), selected)
    authors = field_values(display, "creator")
    editions = field_values(display, "edition")
    material = {
        "title": titles[0].strip(), "authors": authors[0].split("$$Q", 1)[0].strip() if len(authors) == 1 else None,
        "edition": editions[0].strip() if len(editions) == 1 else None,
        "isbn": selected, "assignment_role": "not-stated", "role_evidence": "",
        "citation": json.dumps(bibliography, ensure_ascii=False, sort_keys=True),
    }
    gaps = ["Course-reserve association does not establish required, optional, recommended, current or complete reading adoption.",
            "Library publication dates describe the book, not the course version; the reserve course year is unstated.",
            "Library ISBN metadata is not an instructor-selected binding or independently verified course edition."]
    if len(valid) > 1:
        gaps.append("Multiple non-equivalent source ISBNs remain unselected; all source identifiers are preserved.")
    if any(not canonical_isbn(value) for value in isbns):
        gaps.append("Invalid library ISBN values are preserved but not selected.")
    candidates, rejected = [], []
    for raw_course in courses:
        code_match = re.search(r"\$\$R(\d{2}-\d{3})(?=\$\$)", raw_course)
        value_match = re.search(r"\$\$V([^$]+)", raw_course)
        title_match = re.search(r"\$\$M([^$]+)", raw_course)
        if not code_match or not value_match or not title_match:
            rejected.append(rejection("unsupported-course-reserve-identity") | {"source_course_identity": raw_course})
            continue
        course_code = code_match.group(1)
        course_title = title_match.group(1).strip()
        header = value_match.group(1).strip()
        if not re.match(re.escape(course_code) + r"\s*:", header) or not course_title or plain(course_title) not in plain(header):
            rejected.append(rejection("conflicting-course-reserve-identity") | {"source_course_identity": raw_course})
            continue
        digest = hashlib.sha256((record_id + "|" + course_code + "|" + plain(course_title)).encode()).hexdigest()[:16]
        candidates.append({
            "evidence_id": "cmu-reserve-" + digest, "institution": "Carnegie Mellon University",
            "source_url": "https://cmu.primo.exlibrisgroup.com/discovery/fulldisplay?docid=" + record_id + "&context=L&vid=01CMU_INST%3A01CMU&lang=en",
            "source_title": "CMU Libraries course reserve: " + material["title"],
            "source_course_code": course_code, "source_course_title": course_title,
            "source_year": "undated", "source_course_identity_excerpt": header,
            "source_kind": "official-library-course-reserve-metadata",
            "official_source_authorization": dict(CMU_AUTHORIZATION),
            "evidence_excerpt": "Course Reserves", "evidence_location": "Public library PNX display.crsinfo, display bibliography and addata.isbn",
            "matches": [], "materials": [dict(material)], "gaps": list(gaps),
            "library_record_id": record_id, "source_course_identity": raw_course,
            "source_isbns": list(isbns), "bibliographic_metadata": bibliography,
            "association_status": "library-course-reserve-candidate",
            "current_adoption_verified": False, "reading_list_complete": False,
        })
    return candidates, rejected


def deduplicate(candidates):
    found = {}
    for candidate in candidates:
        eid = candidate["evidence_id"]
        if eid in found and found[eid] != candidate:
            raise ValueError("Library record changed between source queries")
        found[eid] = candidate
    return [found[key] for key in sorted(found)]


def load_cmu_catalog(root):
    index = json.loads((root / "catalog-datasets-2026-27.json").read_text())
    if INVENTORY not in {pair["inventory"] for pair in index["dataset_pairs"]}:
        raise ValueError("CMU catalog inventory is not registered")
    folder = root / INVENTORY
    manifest = json.loads((folder / "manifest.json").read_text())
    courses = {}
    for entry in manifest["files"]:
        if entry.get("collection", "courses") != "courses":
            continue
        for row in read_payload(folder, entry, "courses")["courses"]:
            course_code = row.get("code") or row.get("course_code")
            courses.setdefault(course_code, []).append({"course_key": row["course_key"], "code": course_code, "title": row.get("title") or row.get("course_title")})
    return courses


def match_candidates(candidates, catalog):
    linked, unresolved = [], []
    for candidate in candidates:
        matches = [row for row in catalog.get(candidate["source_course_code"], []) if plain(row["title"]) == plain(candidate["source_course_title"])]
        value = dict(candidate)
        if len(matches) != 1:
            value["gaps"] = value["gaps"] + ["No unique exact code-and-title match exists in the registered CMU catalog; no fuzzy title or renumbering match is inferred."]
            unresolved.append(value)
            continue
        value["matches"] = [dict(matches[0], inventory=INVENTORY, match_basis="exact-code-and-title", identity_rationale="The library course-reserve code and title match the preserved official catalog exactly after punctuation/case normalization.")]
        linked.append(value)
    return linked, unresolved


def collect(root, *, cache, maximum_pages=100, pause_seconds=0.25, downloader=None):
    catalog = load_cmu_catalog(root)
    prefixes = sorted({value.split("-", 1)[0] for value in catalog if re.fullmatch(r"\d{2}-\d{3}", value)})
    client = PublicMetadataClient(cache, downloader=downloader, delay=pause_seconds)
    candidates, rejected = [], []
    queries = [{"prefix": prefix, "pages": 0, "source_total": None, "records_received": 0,
                "status": "pending", "errors": []} for prefix in prefixes]
    pages = 0
    if client.stopped:
        queries = [{"prefix": prefix, "pages": 0, "source_total": None, "records_received": 0,
                    "status": "global-access-stopped", "errors": ["Persisted access stop; no network requests"]} for prefix in prefixes]
        return catalog, [], [], queries
    try:
        html = client.get(CMU_LIBRARY)
    except AccessLimit as error:
        for query in queries:
            query["status"] = "not-requested-global-stop"
            query["errors"].append(str(error))
        return catalog, [], [], queries
    route = discover_cmu_route(html)
    for prefix, query in zip(prefixes, queries):
        offset, total = 0, None
        while total is None or offset < total:
            if pages >= maximum_pages:
                query["status"] = "budget-limited"
                for unattempted in queries:
                    if unattempted["status"] == "pending":
                        unattempted["status"] = "not-requested-budget-limit"
                return catalog, deduplicate(candidates), rejected, queries
            try:
                payload = client.get(request_url(route, prefix + "-", offset), json_result=True)
                total, documents = checked_page(payload, offset, total)
                pages += 1
                query["pages"] += 1
                query["source_total"] = total
                query["records_received"] += len(documents)
                for document in documents:
                    values, excluded = parse_document(document)
                    candidates.extend(values)
                    rejected.extend(excluded)
                offset += len(documents)
                query["status"] = "complete-query" if offset >= total else "paginating"
            except AccessLimit as error:
                query["status"] = "global-access-stopped"
                query["errors"].append(str(error))
                for unattempted in queries:
                    if unattempted["status"] == "pending":
                        unattempted["status"] = "not-requested-global-stop"
                return catalog, deduplicate(candidates), rejected, queries
            except ValueError as error:
                query["status"] = "retrieval-or-parse-limited"
                query["errors"].append(str(error))
                break
    return catalog, deduplicate(candidates), rejected, queries


def write_outputs(folder, catalog, candidates, rejected, queries):
    if folder.exists() and (folder.is_symlink() or not folder.is_dir() or any(folder.iterdir())):
        raise ValueError("Output must be a new or empty regular folder")
    folder.mkdir(parents=True, exist_ok=True)
    linked, unresolved = match_candidates(candidates, catalog)
    evidence = {"format": "topclass-reading-evidence-v1", "checked_on": CHECKED_ON, "evidence": linked, "quarantined_evidence": unresolved,
                "research_gaps": [{"institution": "Carnegie Mellon University", "scope": "Public course-reserve searches across registered catalog prefixes", "gap": "Reserve lists are a partial library subset, not complete assigned reading lists. Searches do not establish coverage of unregistered departments or current adoption."}]}
    sources = {"format": "topclass-bulk-reading-sources-v1", "checked_on": CHECKED_ON, "queries": queries, "candidates": candidates, "rejected": rejected}
    files = []
    for name, payload in (("evidence.json", evidence), ("candidates.json", sources)):
        raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        (folder / name).write_bytes(raw)
        files.append({"file": name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)})
    manifest = {"format": "topclass-bulk-reading-source-manifest-v1", "checked_on": CHECKED_ON,
                "source_url": CMU_LIBRARY, "official_source_authorization": CMU_AUTHORIZATION,
                "query_scope": "Every two-digit course prefix in the hash-checked registered CMU catalog; prefix queries may return overlapping library records.",
                "query_count": len(queries), "complete_query_count": sum(query["status"] == "complete-query" for query in queries),
                "pages": sum(query["pages"] for query in queries),
                "library_record_ids": len({row["library_record_id"] for row in candidates}),
                "course_reserve_candidates": len(candidates), "linked_book_mentions": len(linked),
                "linked_course_keys": len({match["course_key"] for row in linked for match in row["matches"]}),
                "unlinked_candidates": len(unresolved), "rejected_record_occurrences": len(rejected),
                "current_adoption_verified": False, "reading_list_complete": False, "files": files}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Collect public CMU library course-reserve bibliography metadata; never download book content.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "expansion")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True, help="Persistent public metadata checkpoints; public client keys are never stored.")
    parser.add_argument("--maximum-pages", type=int, default=100)
    arguments = parser.parse_args()
    if arguments.maximum_pages < 1:
        parser.error("--maximum-pages must be positive")
    if arguments.out.exists() and (arguments.out.is_symlink() or not arguments.out.is_dir() or any(arguments.out.iterdir())):
        parser.error("--out must be a new or empty regular folder")
    if arguments.cache.resolve() == arguments.out.resolve() or arguments.out.resolve() in arguments.cache.resolve().parents:
        parser.error("--cache must be separate from the new snapshot output folder")
    manifest = write_outputs(arguments.out, *collect(arguments.root, cache=arguments.cache, maximum_pages=arguments.maximum_pages))
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
