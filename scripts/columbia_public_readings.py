#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import html
import json
import lzma
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

try:
    from .reading_enrichment import FORMAT, canonical_isbn, code, plain, supported
except ImportError:
    from reading_enrichment import FORMAT, canonical_isbn, code, plain, supported


ROOT = Path(__file__).resolve().parents[1] / "data" / "expansion"
ABBREVIATIONS = {"intro": "introduction", "introductn": "introduction", "comp": "computer", "sci": "science", "prob": "probability", "stats": "statistics", "stat": "statistics", "differntl": "differential", "diff": "differential", "eqns": "equations", "comple": "complex", "var": "variables", "algeb": "algebra", "alg": "algebra", "geom": "geometry", "anal": "analysis", "anly": "analysis", "anlys": "analysis"}


def checked_url(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in {None, 443} or not (host == "columbia.edu" or host.endswith(".columbia.edu")):
        raise ValueError("Public metadata requires HTTPS on a Columbia host")
    if any(value in parsed.path.casefold() for value in ("courseworks", "login", "signin")):
        raise ValueError("Authenticated routes are outside public collection")
    return url


class PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, response_code, msg, headers, newurl):
        checked_url(newurl)
        return super().redirect_request(req, fp, response_code, msg, headers, newurl)


def prepare_output(output):
    reject_symlinks(output)
    if output.is_symlink() or output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Output must be a fresh or empty regular folder")
    output.mkdir(parents=True, exist_ok=True)


def reject_symlinks(path):
    if any(part.is_symlink() for part in [path, *path.parents]):
        raise ValueError("Path and ancestors must not be symlinks")


def exclusive_json(path, payload):
    reject_symlinks(path)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def atomic_json(path, payload):
    reject_symlinks(path)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    temporary.replace(path)


def is_syllabus_pdf(url):
    path = urlsplit(url).path.casefold()
    return path.endswith(".pdf") and "syllab" in path


def syllabus_text(raw):
    with tempfile.TemporaryDirectory(prefix="topclass-columbia-syllabus-") as folder:
        document = Path(folder) / "syllabus.pdf"
        document.write_bytes(raw)
        result = subprocess.run(["pdftotext", "-layout", str(document), "-"], check=True, capture_output=True, timeout=30)
    return result.stdout.decode("utf-8")


class PublicFetcher:
    def __init__(self, cache, offline=False):
        reject_symlinks(cache)
        if cache.is_symlink():
            raise ValueError("Cache must not be a symlink")
        self.cache = cache
        self.offline = offline
        self.cache.mkdir(parents=True, exist_ok=True)
        self.stop_file = self.cache / "stopped.json"
        if self.stop_file.is_symlink():
            raise ValueError("Cache stop marker must not be a symlink")
        self.stopped = self.stop_file.exists()
        self.network_requests = 0
        self.opener = urllib.request.build_opener(PublicRedirects())

    def fetch(self, url):
        checked_url(url)
        target = self.cache / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if target.is_symlink():
            raise ValueError("Cache checkpoint must not be a symlink")
        if target.exists():
            value = json.loads(target.read_text())
            if value.get("url") != url or value.get("sha256") != hashlib.sha256(value.get("text", "").encode()).hexdigest():
                raise ValueError("Cached metadata integrity mismatch")
            return value
        if self.stopped or self.offline:
            return {"url": url, "status": "not-attempted-access-stop" if self.stopped else "not-cached", "text": ""}
        self.network_requests += 1
        request = urllib.request.Request(url, headers={"User-Agent": "Topclass-public-course-metadata/1.0", "Accept": "text/html"})
        try:
            with self.opener.open(request, timeout=25) as response:
                checked_url(response.url)
                content_type = response.headers.get("Content-Type", "").lower()
                pdf = "pdf" in content_type and is_syllabus_pdf(url) and is_syllabus_pdf(response.url)
                if "html" not in content_type and not pdf:
                    raise ValueError("Only public HTML or explicitly named syllabus PDF metadata is collected")
                limit = 8_000_000 if pdf else 3_000_000
                raw = response.read(limit + 1)
                if len(raw) > limit:
                    raise ValueError("Public metadata body exceeds limit")
                value = {"url": url, "final_url": response.url, "status": "fetched", "http_status": response.status, "content_sha256": hashlib.sha256(raw).hexdigest(), "content_type": content_type, "text": syllabus_text(raw) if pdf else raw.decode(response.headers.get_content_charset() or "utf-8", errors="replace")}
        except urllib.error.HTTPError as error:
            value = {"url": url, "status": "access-stopped" if error.code in {401, 403, 429} else "http-error", "http_status": error.code, "text": ""}
            if error.code in {401, 403, 429}:
                self.stopped = True
                atomic_json(self.stop_file, {"url": url, "http_status": error.code})
        except (OSError, ValueError) as error:
            value = {"url": url, "status": "retrieval-error", "error": str(error), "text": ""}
        value["sha256"] = hashlib.sha256(value["text"].encode()).hexdigest()
        atomic_json(target, value)
        return value


def normalized_title(title):
    words = [ABBREVIATIONS.get(word, word) for word in plain(title).split()]
    return " ".join(word for word in words if word not in {"to", "of", "in", "the", "and"})


def match_courses(source_code, source_title, rows):
    candidates = [row for row in rows if code(row["code"]) == code(source_code) and normalized_title(row["title"]) == normalized_title(source_title)]
    if not candidates:
        return []
    if len({plain(row["title"]) for row in candidates}) != 1:
        return []
    matches = []
    for row in candidates:
        basis = "exact-code-and-title" if plain(row["title"]) == plain(source_title) else "official-code-with-title-variant"
        matches.append(dict(row) | {"match_basis": basis, "identity_rationale": "The official source states the identical course code. The title differs only by common literal abbreviation or function words: source '" + source_title + "'; saved catalog '" + row["title"] + "'. No course number or subject code is inferred." if basis != "exact-code-and-title" else ""})
    return matches


def catalog_rows(root):
    datasets = json.loads((root / "catalog-datasets-2026-27.json").read_text())
    rows = []
    for pair in datasets["dataset_pairs"]:
        inventory = pair["inventory"]
        if not inventory.startswith("columbia-"):
            continue
        folder = root / inventory
        manifest = json.loads((folder / "manifest.json").read_text())
        for entry in manifest["files"]:
            if entry.get("collection", "courses") != "courses":
                continue
            raw = (folder / entry["file"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != entry["compressed_sha256"]:
                raise ValueError("Catalog inventory checksum mismatch")
            for row in json.loads(lzma.decompress(raw))["courses"]:
                rows.append({"inventory": inventory, "course_key": row["course_key"], "code": row.get("code") or row["course_code"], "title": row.get("title") or row["course_title"]})
    return rows


def catalog_candidates(html):
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for block in soup.select(".courseblock"):
        heading = block.select_one(".courseblocktitle")
        descriptions = block.select(".courseblockdesc,.closed")
        if heading is None or not descriptions:
            continue
        for prerequisite in block.select(".prereq,.coreq"):
            prerequisite.decompose()
        header = " ".join(heading.stripped_strings)
        match = re.match(r"([A-Z]{2,6}\s+(?:[A-Z]{1,2})?\d{4})\s+(.+?)\.\s*\d", header)
        if not match:
            continue
        prose = " ".join(fragment for description in descriptions for fragment in description.stripped_strings)
        if not re.search(r"\b(?:read|readings|reading|novels?|plays?|books?|texts?)\b", prose, re.I):
            continue
        books = []
        for element in (element for description in descriptions for element in description.select("i,em")):
            title = " ".join(element.stripped_strings).strip(" ,.;")
            if len(title) < 3 or len(title.split()) > 25 or title.casefold() in {"prerequisites", "prerequisite", "required", "recommended", "not", "or"}:
                continue
            if any(candidate["title"] == title for candidate in books):
                continue
            books.append({"title": title, "citation": prose})
        if books:
            rows.append({"code": match[1], "title": match[2], "identity_excerpt": header, "books": books})
    return rows


def reviewed_material(spec, citation):
    for field in ("title", "authors", "edition", "isbn"):
        if spec.get(field) is not None and not supported(spec[field], citation):
            raise ValueError("Reviewed bibliographic field absent from source: " + field)
    if spec.get("isbn") and not canonical_isbn(spec["isbn"]):
        raise ValueError("Reviewed ISBN is invalid")
    return {"title": spec["title"], "authors": spec.get("authors"), "edition": spec.get("edition"), "isbn": spec.get("isbn"), "resource_type": spec.get("resource_type", "book"), "assignment_role": "not-stated", "role_evidence": "", "citation": citation, "current_adoption_verified": False}


def pdf_citation(text, physical_page, title, needle=None, expected=None):
    pages = text.split("\f")
    if not isinstance(physical_page, int) or physical_page < 1 or physical_page > len(pages):
        raise ValueError("Physical syllabus page is out of bounds")
    lines = pages[physical_page - 1].splitlines()
    normalized = plain(needle or title)
    bibliography = False
    for index, line in enumerate(lines):
        if re.search(r"(?:text\s*books?|references?|bibliography|recommended additional reading|no need to purchase)", line, re.I):
            bibliography = True
        if re.search(r"^\s*(?:Course (?:Description|Objectives|Content)|Grading|Lecture Schedule|Topics Covered|Assessment|Prerequisites)\b", line, re.I):
            bibliography = False
        if bibliography and normalized in plain(line):
            result = line.strip().lstrip("●•0123456789. \u200b")
            indentation = len(line) - len(line.lstrip())
            for following in lines[index + 1:index + 3]:
                if not following.strip() or re.match(r"\s*(?:[●•]|\d+[.)])", following):
                    break
                continuation_indent = len(following) - len(following.lstrip())
                if (continuation_indent > indentation or re.match(r"\s*(?:ISBN|97[89][\d-]+)", following)) and not re.search(r"\b(?:Grading|Homework|Topics|Prerequisites|Website|Required|Recommended)\b", following):
                    result += " " + following.strip()
                else:
                    break
            if expected is None or plain(expected) == plain(result):
                return result
    raise ValueError("Reviewed book title not found on declared physical syllabus page")


def book_metadata(title, citation):
    result = {"title": title, "citation": citation}
    isbn_candidates = re.findall(r"(?i)ISBN(?:\s*-?\s*(?:10|13))?\s*[:\-]?\s*((?:97[89][\s-]*)?(?:\d[\s-]*){9}[\dXx])", citation)
    valid = [candidate.strip() for candidate in isbn_candidates if canonical_isbn(candidate.strip())]
    if len({canonical_isbn(candidate) for candidate in valid}) == 1:
        result["isbn"] = valid[0]
    edition = re.search(r"\b(?:\d+(?:st|nd|rd|th)?\s+(?:edition|ed\.?))", citation, re.I)
    if edition:
        result["edition"] = edition[0]
    return result


def catalog_citation(prose, title):
    expression = re.compile(r"(?<!\w)" + re.escape(title) + r"(?!\w)")
    match = expression.search(prose)
    if match is None:
        raise ValueError("Reviewed exact-case book title not present in official course description: " + title)
    start = max(0, match.start() - 55)
    end = min(len(prose), match.end() + 65)
    if start:
        start = prose.find(" ", start) + 1
    if end < len(prose):
        end = prose.rfind(" ", match.end(), end)
    return prose[start:end].strip()


def registry_from_selections(selection, fetcher, root):
    registry = []
    syllabus_url = checked_url(selection["mechanical_syllabus_url"])
    payload = fetcher.fetch(syllabus_url)
    if payload["status"] == "fetched":
        pages = payload["text"].split("\f")
        for course in selection["pdf_courses"]:
            header_page = course["header_page"]
            header = next(line.strip() for line in pages[header_page - 1].splitlines() if plain(line))
            if not supported(course["title"], header):
                raise ValueError("Reviewed syllabus title not supported by page header")
            book_page = course.get("book_page", header_page)
            if not header_page <= book_page <= course["end_page"]:
                raise ValueError("Reviewed bibliography outside its syllabus page interval")
            materials = []
            for value in course["books"]:
                book = {"title": value} if isinstance(value, str) else value
                citation = pdf_citation(payload["text"], book_page, book["title"], book.get("needle"))
                material = book_metadata(book["title"], citation)
                material["physical_page"] = book_page
                materials.append(material)
            registry.append({"source_url": syllabus_url, "code": course["code"], "title": course["title"], "source_year": course.get("source_year", "undated"), "identity_excerpt": header, "header_page": header_page, "end_page": course["end_page"], "location": "Mechanical Engineering syllabus compilation, physical pages " + str(header_page) + "–" + str(course["end_page"]) + "; bibliography on physical page " + str(book_page), "books": materials})
    folder = root / "columbia-other-schools-catalog-2026-27"
    payload = json.loads(lzma.decompress((folder / "columbia-other-schools.json.xz").read_bytes()))
    saved = {row["course_code"]: row for row in payload["courses"]}
    for source_code, titles in selection["catalog_books"].items():
        row = saved[source_code]
        source = fetcher.fetch(row["source_url"])
        if source["status"] != "fetched":
            continue
        soup = BeautifulSoup(source["text"], "html.parser")
        blocks = []
        for block in soup.select(".courseblock"):
            heading = block.select_one(".courseblocktitle")
            if heading is not None and code(source_code) in code(" ".join(heading.stripped_strings)):
                blocks.append(block)
        signatures = {(plain(block.select_one(".courseblocktitle").get_text(" ")), plain(" ".join(description.get_text(" ") for description in block.select(".courseblockdesc,.closed")))) for block in blocks}
        if not blocks or len(signatures) != 1:
            raise ValueError("Reviewed catalog course block is ambiguous or absent: " + source_code)
        block = blocks[0]
        header = " ".join(block.select_one(".courseblocktitle").stripped_strings)
        prose = " ".join(fragment for description in block.select(".courseblockdesc,.closed") for fragment in description.stripped_strings)
        materials = [book_metadata(title, catalog_citation(prose, title)) for title in titles]
        for material in materials:
            if material["title"] in selection.get("literary_work_titles", []):
                material["resource_type"] = "literary-work-reading-candidate"
        registry.append({"source_url": row["source_url"], "code": source_code, "title": row["course_title"], "source_year": "2026", "identity_excerpt": header, "location": "2026–2027 Bulletin, " + source_code + " course description; selected named readings only", "books": materials})
    return registry


def build_reviewed(registry, fetcher, rows):
    if not isinstance(registry, list) or not registry or len(registry) > 1000:
        raise ValueError("Reviewed registry must contain 1–1000 records")
    linked, quarantined, outcomes = [], [], []
    for spec in registry:
        payload = fetcher.fetch(spec["source_url"])
        outcomes.append({key: value for key, value in payload.items() if key != "text"})
        if payload["status"] != "fetched":
            continue
        soup = BeautifulSoup(payload["text"], "html.parser")
        source_text = html.escape(" ".join(payload["text"].split())) if "pdf" in payload.get("content_type", "") else " ".join(soup.stripped_strings)
        header = spec["identity_excerpt"]
        if "pdf" not in payload.get("content_type", ""):
            blocks = [block for block in soup.select(".courseblock") if block.select_one(".courseblocktitle") is not None and supported(header, block.select_one(".courseblocktitle").get_text(" "))]
            signatures = {plain(block.get_text(" ")) for block in blocks}
            if len(signatures) != 1:
                raise ValueError("Reviewed HTML course block is absent or ambiguous")
            source_text = blocks[0].get_text(" ")
        if not supported(header, source_text):
            outcomes[-1]["parse_status"] = "reviewed-header-not-found"
            continue
        materials = []
        for item in spec["books"]:
            citation = item["citation"]
            if "pdf" in payload.get("content_type", ""):
                pages = payload["text"].split("\f")
                header_page = spec["header_page"]
                book_page = item["physical_page"]
                if not 1 <= header_page <= book_page <= spec["end_page"] <= len(pages) or not supported(header, html.escape(pages[header_page - 1])):
                    raise ValueError("Reviewed syllabus identity/bibliography page bounds are unsupported")
                if not supported(citation, html.escape(pages[book_page - 1])):
                    raise ValueError("Reviewed citation occurs outside its declared syllabus bibliography page")
                qualified = pdf_citation(payload["text"], book_page, item["title"], expected=citation)
                if plain(qualified) != plain(citation):
                    raise ValueError("Reviewed citation is not the declared literal bibliography entry")
                for page in pages[header_page:book_page]:
                    for line in page.splitlines():
                        candidate = re.match(r"^\s*((?:MECE|MECS|MEEC|MEEE|EEME|MEBM|ENGI|APAM|ME)\s*[EW]?\s*\d{4})\b", line)
                        if candidate and code(candidate[1]) != code(spec["code"]):
                            raise ValueError("Reviewed bibliography crosses another syllabus course header")
            if not supported(citation, source_text):
                raise ValueError("Reviewed citation no longer supported: " + item["title"])
            materials.append(reviewed_material(item, citation))
        matches = match_courses(spec["code"], spec["title"], rows)
        record = {"evidence_id": "columbia-public-" + hashlib.sha256(json.dumps([spec["source_url"], spec["code"], spec["title"], spec.get("location")]).encode()).hexdigest()[:18], "institution": "Columbia University", "source_url": spec["source_url"], "source_course_code": spec["code"], "source_course_title": spec["title"], "source_year": spec.get("source_year", "undated"), "source_kind": "official-public-course-reading-list", "source_course_identity_excerpt": header, "evidence_excerpt": " ".join(materials[0]["citation"].split()[:20]), "evidence_location": spec.get("location", "Official public course description or textbook section"), "matches": matches, "materials": materials, "gaps": ["The source is a documented reading candidate, not proof of complete current adoption."]}
        if matches:
            linked.append(record)
        else:
            record["gaps"].append("No exact saved course code and supported title identity; retain unlinked source evidence.")
            quarantined.append(record)
        outcomes[-1]["parse_status"] = "linked" if matches else "quarantined"
    return {"format": FORMAT, "checked_on": "2026-10-01", "collection_scope": "Public Columbia course-linked reading metadata; historical sources stay versioned; no books or schedules collected.", "evidence": linked, "quarantined_evidence": quarantined}, outcomes


def archive_inventory(evidence, archive_name):
    courses = []
    for record in evidence["quarantined_evidence"]:
        if not is_syllabus_pdf(record["source_url"]):
            raise ValueError("Mechanical Engineering archive requires an explicit public syllabus source")
        identity = [record["source_url"], record["source_course_code"], record["source_course_title"], record["source_year"], record["evidence_location"]]
        digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:16]
        course_key = "columbia:public-syllabus:" + code(record["source_course_code"]) + ":" + digest
        row = {"course_key": course_key, "course_record_id": "COLUMBIA-PUBLIC-SYLLABUS:" + digest, "institution": "Columbia University", "university": "Columbia University", "college": "Columbia Engineering", "code": record["source_course_code"], "title": record["source_course_title"], "subject_code": re.match(r"[A-Z]+", record["source_course_code"])[0], "description": "", "description_status": "not-collected; source metadata and named reading evidence only", "catalog_department": "Mechanical Engineering", "catalog_year": record["source_year"], "compilation_year": "2025-2026", "catalog_snapshot_date": "2026-10-01", "catalog_status": "historical-public-syllabus-identity; current catalog or adoption not established", "offering_status": "not-established", "term_offerings": [], "degree_role": "Not mapped to a named degree requirement", "source_url": record["source_url"], "source_urls": [record["source_url"]], "source_description_title": record["source_course_identity_excerpt"], "source_identity_excerpt": record["source_course_identity_excerpt"], "evidence_location": record["evidence_location"], "parse_status": "reviewed-literal-syllabus-header", "materials_research_status": "source-linked-reading-metadata-found", "knowledge_processed": False}
        courses.append(row)
        record["matches"] = [{"inventory": archive_name, "course_key": course_key, "code": row["code"], "title": row["title"], "match_basis": "exact-code-and-title"}]
        record["gaps"] = ["The literal historical syllabus identity is preserved separately because no compatible current catalog identity was established.", "The compilation year is 2025–2026; unknown individual syllabus years remain undated. Current book adoption and offering are not established."]
    evidence["evidence"].extend(evidence["quarantined_evidence"])
    evidence["quarantined_evidence"] = []
    return {"institution": "Columbia University", "catalog_year": "mixed explicit source years and undated", "compilation_year": "2025-2026", "checked_on": "2026-10-01", "catalog_scope": "Literal public Mechanical Engineering syllabus archive identities without a supported existing catalog title/code join; not a current catalog or term schedule.", "courses": courses}


def write_archive(folder, payload):
    raw = lzma.compress((json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode())
    filename = "columbia-public-syllabus-courses.json.xz"
    reject_symlinks(folder / filename)
    with (folder / filename).open("xb") as stream:
        stream.write(raw)
    atomic_json(folder / "manifest.json", {"institution": "Columbia University", "catalog_year": payload["catalog_year"], "compilation_year": payload["compilation_year"], "checked_on": "2026-10-01", "source_kind": "public historical syllabus course identity supplement", "catalog_scope": payload["catalog_scope"], "not_a_current_catalog": True, "not_a_term_schedule": True, "knowledge_corpus_processed": False, "files": [{"file": filename, "collection": "courses", "records": len(payload["courses"]), "compressed_bytes": len(raw), "compressed_sha256": hashlib.sha256(raw).hexdigest()}]})


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect and review public Columbia course-to-book metadata")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--urls", type=Path)
    parser.add_argument("--selections", type=Path)
    parser.add_argument("--archive-output", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    paths = [args.cache, args.output] + ([args.archive_output] if args.archive_output else [])
    for index, left in enumerate(paths):
        if left.is_symlink():
            raise ValueError("Cache and output folders must not be symlinks")
        for right in paths[index + 1:]:
            if left.resolve() == right.resolve() or left.resolve() in right.resolve().parents or right.resolve() in left.resolve().parents:
                raise ValueError("Cache and output folders must be separate, non-overlapping folders")
    prepare_output(args.output)
    if args.archive_output:
        prepare_output(args.archive_output)
    fetcher = PublicFetcher(args.cache, args.offline)
    if args.registry or args.selections:
        registry = json.loads(args.registry.read_text()) if args.registry else registry_from_selections(json.loads(args.selections.read_text()), fetcher, ROOT)
        evidence, outcomes = build_reviewed(registry, fetcher, catalog_rows(ROOT))
        if args.archive_output:
            write_archive(args.archive_output, archive_inventory(evidence, args.archive_output.name))
        exclusive_json(args.output / "reviewed-registry.json", registry)
        exclusive_json(args.output / "evidence.json", evidence)
        summary = {"linked_sources": len(evidence["evidence"]), "quarantined_sources": len(evidence["quarantined_evidence"]), "linked_book_mentions": sum(len(record["materials"]) * len(record["matches"]) for record in evidence["evidence"]), "linked_course_keys": len({match["course_key"] for record in evidence["evidence"] for match in record["matches"]})}
        summary["linked_reading_mentions"] = summary["linked_book_mentions"]
        summary["linked_book_mentions"] = sum(sum(item.get("resource_type", "book") == "book" for item in record["materials"]) * len(record["matches"]) for record in evidence["evidence"])
        summary["book_covered_course_keys"] = len({match["course_key"] for record in evidence["evidence"] if any(item.get("resource_type", "book") == "book" for item in record["materials"]) for match in record["matches"]})
    elif args.urls:
        outcomes, candidates = [], []
        urls = json.loads(args.urls.read_text())
        if not isinstance(urls, list) or len(urls) > 100:
            raise ValueError("Discovery requires at most 100 explicit public metadata URLs")
        for url in dict.fromkeys(urls):
            payload = fetcher.fetch(url)
            outcomes.append({key: value for key, value in payload.items() if key != "text"})
            if payload["status"] == "fetched":
                candidates.extend(dict(candidate, source_url=url) for candidate in catalog_candidates(payload["text"]))
        exclusive_json(args.output / "candidates.json", {"candidates": candidates, "status": "unreviewed; not course-book coverage"})
        summary = {"candidates": len(candidates)}
    else:
        raise ValueError("Choose reviewed registry or discovery URL list")
    files = [{"file": path.name, "collection": "evidence" if path.name == "evidence.json" else "metadata", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in sorted(args.output.iterdir())]
    exclusive_json(args.output / "manifest.json", {"checked_on": "2026-10-01", "network_requests_this_run": fetcher.network_requests, "access_stopped": fetcher.stopped, "source_outcomes": outcomes, "summary": summary, "files": files})
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
