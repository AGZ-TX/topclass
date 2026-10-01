#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

try:
    from .universe import display_title
except ImportError:
    from universe import display_title


FORMAT = "topclass-universe-review-v1"
INPUT_FORMAT = "topclass-university-courses-books-v1"
UNKNOWN_IDENTITIES = {"", "unknown", "n/a", "na", "not stated", "no code listed", "unresolved"}
ORDINALS = {word: str(index) for index, word in enumerate(("first", "second", "third", "fourth", "fifth",
            "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth"), 1)}
GAPS = ("missing_assigned_isbn_links", "candidate_only_links", "invalid_source_isbn_links",
        "role_unstated_links", "current_adoption_unverified_links")


def normalized(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(re.findall(r"\w+", value))


def verified(value):
    return value is True


def metadata_identity(field, value):
    plain = " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())
    if plain in UNKNOWN_IDENTITIES:
        return ""
    if field != "edition":
        return normalized(value)
    plain = re.sub(r"\b(?:edition|ed)\b", "", normalized(value)).strip()
    if plain in ORDINALS:
        return ORDINALS[plain]
    number = re.fullmatch(r"(\d+)(?:st|nd|rd|th)?", plain)
    return number[1] if number else plain


def source_urls(value):
    result = set()
    if isinstance(value, list):
        for item in value:
            result.update(source_urls(item))
    elif isinstance(value, dict):
        url = value.get("source_url")
        if isinstance(url, str) and url:
            result.add(url)
        urls = value.get("source_urls")
        if isinstance(urls, list):
            result.update(url for url in urls if isinstance(url, str) and url)
        for field in ("sources", "source_records", "source_evidence_rows", "source_record"):
            result.update(source_urls(value.get(field)))
    return result


def role_unstated(value):
    role = normalized(value)
    return not role or any(token in role for token in (
        "not stated", "not established", "not specified", "unspecified", "does not label",
        "does not state", "does not specify", "not mandatory status", "not required status"))


def reference(university, course, book, row):
    return {"university": university, "course_id": course["id"], "book_id": book["id"],
            "citation": row.get("course_citation", ""),
            "source_url": row.get("course_source_url", ""),
            "source_year": row.get("source_year", ""), "evidence_id": row.get("evidence_id", "")}


def sorted_unique(values):
    encoded = {json.dumps(value, ensure_ascii=False, sort_keys=True): value for value in values}
    return [encoded[key] for key in sorted(encoded)]


def review_map(universe):
    if not isinstance(universe, dict) or universe.get("format") != INPUT_FORMAT or not isinstance(universe.get("universities"), list):
        raise ValueError("Expected a university-course-book universe export")
    scope = dict(universe.get("scope") or {})
    denominator_available = scope.get("with_books_only") is False
    scope["saved_course_denominator_available"] = denominator_available
    summaries, issues = [], []
    isbn_rows = defaultdict(list)
    total = Counter(dict.fromkeys((*GAPS, "courses", "courses_with_books", "course_book_links"), 0))
    for university in universe["universities"]:
        if not isinstance(university.get("courses"), list):
            raise ValueError("Review requires course details, not a summary export")
        name = university.get("name") or university.get("university") or university.get("id", "")
        counts = Counter(dict.fromkeys(GAPS, 0))
        counts.update(courses=len(university["courses"]), courses_with_books=0, course_book_links=0)
        by_code = defaultdict(list)
        for course in university["courses"]:
            if not isinstance(course.get("books"), list) or not course.get("id"):
                raise ValueError("Each course requires an id and books list")
            books = course["books"]
            code = course.get("code") or course.get("course_code") or ""
            if metadata_identity("code", code):
                by_code[normalized(code)].append(course)
            counts["courses_with_books"] += bool(books)
            counts["course_book_links"] += len(books)
            if not books:
                issues.append({"kind": "course_without_book_evidence", "severity": "gap", "university": name,
                               "course_id": course["id"], "code": code,
                               "title": course.get("title") or course.get("course_title", ""),
                               "interpretation": "No named book is linked in this saved map; this does not establish that the course uses no books."})
            citations = defaultdict(list)
            for book in books:
                rows = book.get("evidence")
                if not isinstance(rows, list) or not book.get("id"):
                    raise ValueError("Each book requires an id and evidence list")
                assigned = any(row.get("assigned_isbn") and row.get("isbn_origin") != "library-bibliography" for row in rows)
                flags = {
                    "missing_assigned_isbn_links": not assigned,
                    "candidate_only_links": not assigned and any(row.get("candidate_isbn") for row in rows),
                    "invalid_source_isbn_links": any(row.get("isbn_status") == "invalid-course-source-isbn" for row in rows),
                    "role_unstated_links": not rows or any(role_unstated(row.get("assignment_role")) for row in rows),
                    "current_adoption_unverified_links": not any(verified(row.get("current_adoption_verified")) for row in rows),
                }
                for key, present in flags.items():
                    counts[key] += present
                if any(flags.values()):
                    issues.append({"kind": "book_link_gaps", "severity": "gap", "university": name,
                                   "course_id": course["id"], "book_id": book["id"],
                                   "gaps": sorted(key for key, present in flags.items() if present),
                                   "evidence": sorted_unique(reference(name, course, book, row) for row in rows)})
                for row in rows:
                    ref = reference(name, course, book, row)
                    citation = normalized(row.get("course_citation"))
                    if citation:
                        citations[citation].append(ref)
                    assigned_isbn = row.get("assigned_isbn") if row.get("isbn_origin") != "library-bibliography" else ""
                    publisher_isbn = row.get("matched_isbn") if row.get("isbn_status") == "publisher-edition-matched" else ""
                    for isbn, edition in ((assigned_isbn, row.get("assigned_edition")),
                                          (publisher_isbn, row.get("publisher_edition")),
                                          (row.get("candidate_isbn"), row.get("library_edition") or row.get("publisher_edition"))):
                        if isbn:
                            title_row = {field: row.get(field, "") for field in ("book_title", "assigned_isbn", "isbn_origin", "authors")}
                            isbn_rows[isbn].append(ref | {"title": display_title(title_row),
                                "source_title": row.get("book_title", ""),
                                "authors": row.get("authors", ""), "edition": edition or ""})
            for citation, refs in sorted(citations.items()):
                ids = sorted({ref["book_id"] for ref in refs})
                if len(ids) > 1:
                    issues.append({"kind": "citation_book_variants", "severity": "review", "university": name,
                                   "course_id": course["id"], "citation_identity": citation, "book_ids": ids,
                                   "source_urls": sorted({ref["source_url"] for ref in refs if ref["source_url"]}),
                                   "evidence": sorted_unique(refs)})
        for code, courses in sorted(by_code.items()):
            variants = {(normalized(course.get("title") or course.get("course_title")), normalized(course.get("school"))) for course in courses}
            if len(variants) > 1:
                issues.append({"kind": "course_identity_variants", "severity": "review", "university": name,
                               "code_identity": code, "course_ids": sorted(course["id"] for course in courses),
                               "variants": sorted_unique({"title": course.get("title") or course.get("course_title", ""),
                                                         "school": course.get("school", "")} for course in courses),
                               "source_urls": sorted(source_urls([course.get("source_records", []) for course in courses])),
                               "interpretation": "Source-version or school distinctions require review; they are not established errors."})
        summary = {"university": name} | dict(counts)
        summary["courses_without_books"] = counts["courses"] - counts["courses_with_books"] if denominator_available else None
        summaries.append(summary)
        total.update(counts)
    for isbn, rows in sorted(isbn_rows.items()):
        fields = [field for field in ("authors", "edition", "title") if len({metadata_identity(field, row[field])
                  for row in rows if metadata_identity(field, row[field])}) > 1]
        if fields:
            issues.append({"kind": "isbn_metadata_conflict", "severity": "review", "isbn": isbn,
                           "conflicting_fields": fields, "evidence": sorted_unique(rows),
                           "interpretation": "Bibliographic spelling, edition, or source differences need review; no source is corrected automatically."})
    summary = dict(total)
    summary["universities"] = len(summaries)
    summary["courses_without_books"] = total["courses"] - total["courses_with_books"] if denominator_available else None
    summary["issues_by_kind"] = dict(sorted(Counter(issue["kind"] for issue in issues).items()))
    return {"format": FORMAT, "scope": scope, "summary": summary,
            "universities": sorted(summaries, key=lambda item: item["university"]), "issues": sorted_unique(issues)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review a university-course-book map without changing source evidence.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.out and (args.out.exists() or args.out.is_symlink()):
        raise FileExistsError("Review output already exists")
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    result = json.dumps(review_map(payload), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(result)
    else:
        sys.stdout.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
