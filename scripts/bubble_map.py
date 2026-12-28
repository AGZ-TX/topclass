import argparse
from collections import Counter
import json
import lzma
import math
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlsplit


ROOT = Path(__file__).resolve().parents[1]
BOOK_FIELDS = (
    "authors", "assigned_editions", "publisher_editions", "library_editions", "assigned_isbns",
    "publisher_matched_isbns", "publisher_candidate_isbns", "library_candidate_isbns", "assignment_roles",
)
EVIDENCE_FIELDS = (
    "course_source_url", "bibliographic_source_url", "source_year", "source_verification_status",
    "course_citation", "assignment_role", "assigned_isbn_raw", "knowledge_processed", "current_adoption_verified",
)
SHORT_NAMES = {"berkeley": "Berkeley", "brown": "Brown", "carnegie-mellon": "Carnegie Mellon",
               "cmu": "Carnegie Mellon", "columbia": "Columbia", "cornell": "Cornell",
               "dartmouth": "Dartmouth", "harvard": "Harvard", "mit": "MIT", "penn": "Penn",
               "princeton": "Princeton", "stanford": "Stanford", "yale": "Yale"}
PRIMARY_REVIEW_REASONS = {"unmapped-area", "conflicting-primary-areas", "description-only-area",
    "conflicting-source-classifications", "jev-subject-needs-review", "low-model-confidence",
    "insufficient-subject-evidence", "choice-distribution-conflict", "jev-rule-field-disagreement",
    "jev-invalid-answer", "jev-classification-not-completed"}
SCOPE_NOTES = [
    "This is a public course-to-book metadata map, not a processed knowledge library. Users supply their own books.",
    "Only saved course groups with named books appear. Explicitly nondegree courses are excluded in the source snapshot.",
    "Fields are Topclass candidate labels from saved classifications, not official university labels or verified course outcomes.",
    "Model confidence is model-reported, not measured accuracy. Strong source-grounded rule labels can remain after an uncertain model decision; field labels do not clear source or identity warnings.",
    "Supported discovery field memberships can overlap. A course counts once in each supported field but once in total coverage. Multiple supported fields do not force a unique primary subject; unresolved primary or source warnings remain separate from field navigation.",
    "Saved course groups can contain historical versions or conflicting identities. Counts do not establish distinct current courses or complete reading lists.",
    "Dates and source verification statuses describe evidence. Current adoption and live access are not established by this map.",
    "Assigned ISBNs and editions stay separate from publisher matches and unresolved library or publisher candidates.",
    "Mapped and unmatched diagnostic groups, when supplied, are research coverage counts, not usable courses.",
]


def read_json(path):
    opener = lzma.open if path.suffix == ".xz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        return json.load(source)


def course_fields(course, labels):
    records = course.get("source_records", []) or [{}]
    if any("discovery_academic_areas" in record for record in records):
        fields = {area.get("id") for record in records for area in record.get("discovery_academic_areas", [])
                  if isinstance(area, dict) and area.get("id") in labels and area["id"] != "needs-review"}
        return sorted(fields) or ["needs-review"]
    fields = {record.get("primary_academic_area") for record in records}
    return sorted(field if isinstance(field, str) and field in labels else "needs-review" for field in fields)


def public_book(book):
    result = {"id": book["id"], "title": book["title"]}
    result.update({field: book.get(field, []) for field in BOOK_FIELDS})
    result["evidence"] = [
        {field: row.get(field, False if field in ("knowledge_processed", "current_adoption_verified") else "")
         for field in EVIDENCE_FIELDS}
        for row in book.get("evidence", [])
    ]
    for row in result["evidence"]:
        if row["knowledge_processed"]:
            raise ValueError("This public reading-metadata preview requires unprocessed book evidence")
        for field in ("course_source_url", "bibliographic_source_url"):
            check_public_url(row[field])
    return result


def check_public_url(url):
    if not url:
        return
    parsed = urlsplit(url)
    query_names = {name.lower().replace("-", "_") for name, _ in parse_qsl(parsed.query)}
    credential_names = {"access_token", "token", "api_key", "apikey", "password", "secret", "signature", "verifier",
                        "x_amz_signature", "x_goog_signature", "x_amz_credential", "x_goog_credential"}
    if parsed.scheme not in ("https", "http") or not parsed.netloc or parsed.username or parsed.password or query_names & credential_names:
        raise ValueError("Public evidence URLs must not contain credentials or executable schemes")


def public_course(course, labels):
    if not course.get("books"):
        raise ValueError("The preview input must contain only usable courses with named books")
    fields = sorted(set(course_fields(course, labels)))
    books = [public_book(book) for book in course["books"]]
    years = sorted({str(row["source_year"]) for book in books for row in book["evidence"]
                    if row.get("source_year")})
    records = course.get("source_records", [])
    models = [record["model_classification"] for record in records if isinstance(record.get("model_classification"), dict)]
    models.extend(record["facet_classification"] for record in records if isinstance(record.get("facet_classification"), dict))
    confidences = [model.get("answer", {}).get("confidence") for model in models]
    confidences = [value for value in confidences if isinstance(value, (float, int)) and not isinstance(value, bool)
                   and math.isfinite(value) and 0 <= value <= 1]
    review_reasons = sorted({reason for record in records for reason in record.get("review_reasons", [])})
    primary_reasons = sorted(set(review_reasons) & PRIMARY_REVIEW_REASONS)
    source_reasons = sorted(set(review_reasons) - PRIMARY_REVIEW_REASONS)
    classification = {"methods": sorted({record["classification_method"] for record in records if record.get("classification_method")}),
                      "models": sorted({model["resolved_model"] for model in models if model.get("resolved_model")}),
                      "confidence_min": min(confidences) if confidences else None,
                      "confidence_max": max(confidences) if confidences else None,
                      "identity_warning": any(model.get("identity_warning") for model in models) or "bookstore-identity-unverified" in review_reasons,
                      "review_reasons": review_reasons, "primary_review_reasons": primary_reasons,
                      "source_review_reasons": source_reasons, "human_reviewed": False}
    supported_facets = any("discovery_academic_areas" in record for record in records)
    review_needed = (bool(source_reasons) or classification["identity_warning"] if supported_facets else
                     len(fields) > 1 or any(record.get("classification_status") == "needs-review" for record in records))
    expertise = {}
    discovery = {}
    for record in records:
        for area in record.get("discovery_academic_areas", []):
            if not isinstance(area, dict) or area.get("id") not in labels or not area.get("label"):
                continue
            facet = {field: area[field] for field in ("id", "label", "basis", "confidence", "model", "source_fingerprint", "specialty_id",
                     "grounding_version", "grounding_basis", "matched_phrases", "source_evidence_fields",
                     "reading_fingerprint", "taxonomy_fingerprint", "rubric_fingerprint", "source_status",
                     "catalog_metadata_review", "edition_status", "context_version", "context_bases", "record_fingerprints")
                     if field in area}
            facet["human_reviewed"] = False
            if isinstance(area.get("anchor_candidates"), list):
                facet["anchor_candidates"] = [{field: anchor[field] for field in (
                    "id", "kind", "field", "quote", "reading_index", "probability", "source_urls", "source_year",
                    "source_course_versions", "citation", "course_key", "book_id", "covered_group_id", "assignment_role",
                    "assignment_roles", "source_url", "matched_field", "prefix", "locator", "source_term", "lexical_proofs",
                    "bibliographic_source_url", "assigned_isbn", "bibliographic_candidate_isbn", "course_citation", "reviewer", "reviewed_on", "record_fingerprint", "source_text_fingerprint", "phrase_proofs") if field in anchor}
                    for anchor in area["anchor_candidates"] if isinstance(anchor, dict)]
                for anchor in facet["anchor_candidates"]:
                    for url in anchor.get("source_urls", []):
                        check_public_url(url)
                    check_public_url(anchor.get("source_url"))
                    check_public_url(anchor.get("bibliographic_source_url"))
            key = (facet["id"], facet.get("basis", ""), facet.get("source_fingerprint", ""), facet.get("specialty_id", ""))
            discovery[key] = facet
        for tag in record.get("expertise_tags", []):
            if not isinstance(tag, dict) or not tag.get("id") or not tag.get("label"):
                continue
            candidate = {"id": tag["id"], "label": tag["label"], "basis": tag.get("basis", "source-grounded-rules-candidate"),
                         "human_reviewed": False}
            if isinstance(tag.get("confidence"), (float, int)) and not isinstance(tag["confidence"], bool) and math.isfinite(tag["confidence"]) and 0 <= tag["confidence"] <= 1:
                candidate["confidence"] = tag["confidence"]
            key = (candidate["id"], candidate["basis"])
            expertise[key] = candidate
    return {"id": course["id"], "code": course.get("code", ""), "title": course.get("title", ""),
            "school": course.get("school", ""), "field_ids": fields,
            "review_needed": "needs-review" in fields or "other-academic-subject" in fields or review_needed,
            "books": books, "source_years": years, "classification": classification,
            "discovery_academic_areas": [discovery[key] for key in sorted(discovery)],
            "has_supported_facet_metadata": supported_facets,
            "expertise_tags": [expertise[key] for key in sorted(expertise)],
            "primary_expertise_ids": sorted({record["primary_expertise"] for record in records if record.get("primary_expertise")})}


def field_summaries(course_counts, book_counts, labels):
    return [{"id": field, "label": labels[field], "courses": course_counts[field],
             "course_book_links": book_counts[field]}
            for field in sorted((field for field in labels if field != "needs-review" or course_counts[field]),
                                key=lambda field: labels[field])]


def classification_counts(courses):
    supported = [course for course in courses if course.get("discovery_academic_areas") and "needs-review" not in course["field_ids"]]
    return {"courses_with_supported_fields": len(supported),
            "courses_missing_supported_fields": len(courses) - len(supported),
            "courses_with_multiple_supported_fields": sum(len(course["field_ids"]) > 1 for course in supported),
            "courses_with_primary_review": sum(bool(course["classification"]["primary_review_reasons"]) for course in courses),
            "courses_with_source_warnings": sum(bool(course["classification"]["source_review_reasons"]) for course in courses),
            "courses_with_identity_warnings": sum(course["classification"]["identity_warning"] for course in courses),
            "legacy_classification_courses": sum(not course["has_supported_facet_metadata"] for course in courses)}


def build_preview(payload, taxonomy, snapshot="2026-10-01", diagnostic=None):
    labels = {field["id"]: field["label"] for field in taxonomy["academic_areas"]}
    labels["needs-review"] = "Needs classification review"
    diagnostics = {university["id"]: university.get("summary", {})
                   for university in (diagnostic or {}).get("universities", [])}
    universities = []
    details = {}
    global_courses = Counter()
    global_books = Counter()
    for university in payload["universities"]:
        identifier = university["id"]
        if not re.fullmatch(r"[a-z][a-z0-9-]*", identifier) or identifier in details:
            raise ValueError("University IDs must be unique lowercase public filename identifiers")
        courses = [public_course(course, labels) for course in university["courses"]]
        course_counts = Counter(field for course in courses for field in course["field_ids"])
        book_counts = Counter()
        for course in courses:
            for field in course["field_ids"]:
                book_counts[field] += len(course["books"])
        global_courses.update(course_counts)
        global_books.update(book_counts)
        diagnostic_summary = diagnostics.get(identifier, {})
        mapped = diagnostic_summary.get("courses")
        unmatched = None if mapped is None else mapped - diagnostic_summary["courses_with_books"]
        universities.append({"id": identifier, "name": university["name"],
                             "short_name": SHORT_NAMES.get(identifier, university["name"]),
                             "courses": len(courses), "course_book_links": sum(len(course["books"]) for course in courses),
                             "mapped_groups": mapped, "unmatched_groups": unmatched,
                             "fields": field_summaries(course_counts, book_counts, labels),
                             "classification_summary": classification_counts(courses),
                             "data_url": f"data/{identifier}.json"})
        details[identifier] = {"id": identifier, "name": university["name"], "courses": courses}
    manifest = {"snapshot": snapshot,
                "summary": {"universities": len(universities), "courses": sum(u["courses"] for u in universities),
                            "course_book_links": sum(u["course_book_links"] for u in universities), "processed_books": 0},
                "fields": field_summaries(global_courses, global_books, labels),
                "classification_summary": classification_counts([course for detail in details.values() for course in detail["courses"]]),
                "universities": universities, "scope_notes": list(SCOPE_NOTES)}
    return manifest, details


def check_output(output, targets):
    absolute = output.absolute()
    for path in (absolute, *absolute.parents, absolute / "data"):
        if path.is_symlink():
            raise ValueError("Preview output cannot contain symlinks")
    resolved = absolute.resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        raise ValueError("Preview output must be outside the repository")
    for target in targets:
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Refusing to overwrite {target}")


def export_preview(payload, taxonomy, output, snapshot="2026-10-01", diagnostic=None, *, require_supported_fields=False):
    output = Path(output)
    if require_supported_fields:
        allowed = {area["id"] for area in taxonomy["academic_areas"]} - {"other-academic-subject", "needs-review"}
        for university in payload["universities"]:
            for course in university["courses"]:
                supported_keys = {row.get("course_key") for row in course.get("source_records", [])
                                  if isinstance(row.get("course_key"), str) and row["course_key"].strip()
                                  and any(isinstance(area, dict) and area.get("id") in allowed
                                         and isinstance(area.get("label"), str) and area["label"].strip()
                                         for area in row.get("discovery_academic_areas", []))}
                for book in course.get("books", []):
                    evidence = book.get("evidence", [])
                    if not isinstance(evidence, list) or not evidence or any(
                        not isinstance(row, dict) or not isinstance(row.get("course_key"), str)
                        or not row["course_key"].strip() or row["course_key"] not in supported_keys
                        for row in evidence
                    ):
                        raise ValueError("Public release requires explicit supported fields and bound evidence for every book-backed source identity")
    manifest, details = build_preview(payload, taxonomy, snapshot, diagnostic)
    if require_supported_fields and (manifest["classification_summary"]["courses_missing_supported_fields"]
                                    or manifest["classification_summary"]["legacy_classification_courses"]):
        raise ValueError("Public release requires explicit supported discovery fields for every covered course group")
    targets = [output / "manifest.json", *(output / "data" / f"{identifier}.json" for identifier in details)]
    check_output(output, targets)
    (output / "data").mkdir(parents=True, exist_ok=True)
    for target, content in zip(targets, [manifest, *details.values()]):
        with target.open("x", encoding="utf-8") as destination:
            json.dump(content, destination, ensure_ascii=False, separators=(",", ":"))
            destination.write("\n")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export public course-to-book metadata for a temporary bubble map")
    parser.add_argument("--universe", type=Path, default=ROOT / "docs/reports/universe-2026-10-01.json.xz")
    parser.add_argument("--taxonomy", type=Path, default=ROOT / "data/expansion/expertise-taxonomy-v1.json")
    parser.add_argument("--diagnostic", type=Path, help="Optional full academic-scope diagnostic universe")
    parser.add_argument("--snapshot", default="2026-10-01")
    parser.add_argument("--out", type=Path, required=True, help="New output files in a directory outside the repository")
    parser.add_argument("--require-supported-fields", action="store_true", help="Refuse release if any covered group lacks explicit supported discovery fields")
    args = parser.parse_args(argv)
    manifest = export_preview(read_json(args.universe), read_json(args.taxonomy), args.out, args.snapshot,
                              read_json(args.diagnostic) if args.diagnostic else None,
                              require_supported_fields=args.require_supported_fields)
    print(json.dumps(manifest["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
