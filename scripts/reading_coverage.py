#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from collections import Counter
from pathlib import Path

from book_matches import load_readings
from catalog_identity import INSTITUTIONS, resolve_institution
from course_map import csv_value
from materials_ledger import is_book_material, material_assignment_role
from reading_enrichment import ROOT


STATUSES = ("found", "has-saved-reference-records", "not-researched", "source-access-limited", "ambiguous",
            "searched-no-book-evidence", "searched-no-public-material", "explicit-no-textbook-stated")
COUNTS = ("course_keys_in_map", "expansion_course_keys", "baseline_course_keys", "courses_with_named_book_evidence",
          "book_evidence_mentions", "courses_with_inspected_reading_sources", "curated_reading_source_records",
          "courses_without_curated_reading_source")
ROLES = ("required", "recommended", "optional", "unstated")
FIELDS = ("university_id", "university", *COUNTS, "reading_list_completeness",
          *("status_" + value for value in STATUSES), *("saved_source_status_" + value for value in STATUSES),
          *("book_role_" + value for value in ROLES))


def assignment_role(material):
    role = material_assignment_role(material).strip().casefold().replace("_", "-")
    return {"required": "required", "assigned": "required", "recommended": "recommended", "suggested": "recommended",
            "optional": "optional"}.get(role, "unstated")


def empty_row(key, name):
    return {"university_id": key, "university": name, **dict.fromkeys(COUNTS, 0),
            "reading_list_completeness": "not-established", "status_counts": dict.fromkeys(STATUSES, 0),
            "saved_source_status_course_counts": dict.fromkeys(STATUSES, 0),
            "named_book_assignment_role_counts": dict.fromkeys(ROLES, 0)}


def course_code_prefix(institution, value):
    if not isinstance(value, str):
        return "unknown"
    value = re.sub(r"^(?:MIT|CMU)\s+", "", value.strip(), flags=re.I)
    if institution == "mit":
        match = re.fullmatch(r"(\d+[A-Za-z]*)\.\w+", value)
    elif institution == "carnegie-mellon":
        match = re.fullmatch(r"(\d{2})-\d{3}", value)
    else:
        match = re.fullmatch(r"([A-Za-z][A-Za-z &-]*?)\s*\d[\w .:-]*", value)
    return match[1].strip().upper() if match else "unknown"


def count_entry(row, entry, books, source_statuses):
    row["course_keys_in_map"] += 1
    row["baseline_course_keys" if entry.get("baseline_course_id") else "expansion_course_keys"] += 1
    row["status_counts"][entry["status"]] += 1
    for value in source_statuses:
        row["saved_source_status_course_counts"][value] += 1
    row["courses_with_named_book_evidence"] += bool(books)
    row["book_evidence_mentions"] += len(books)
    for role, count in Counter(assignment_role(material) for material in books).items():
        row["named_book_assignment_role_counts"][role] += count


def build_report(entries, supplement, *, university=None, by_code_prefix=False):
    selected = None
    if university is not None:
        identity = resolve_institution(university)
        if not identity["in_scope"]:
            raise ValueError("Unknown university name or alias")
        selected = identity["institution_id"]
    rows = {key: empty_row(key, name) for key, (name, _) in INSTITUTIONS.items()}
    course_institutions = {}
    prefixes = {}
    course_prefixes = {}
    for entry in entries:
        key = entry.get("course_key")
        if not isinstance(key, str) or not key.strip() or key in course_institutions:
            raise ValueError("Consolidated course keys must be nonempty and unique")
        identity = resolve_institution(entry.get("institution"))
        if not identity["in_scope"]:
            raise ValueError("Coverage institution is outside the 12-university scope")
        institution = identity["institution_id"]
        course_institutions[key] = institution
        row = rows[institution]
        status = entry.get("status")
        if status not in STATUSES:
            raise ValueError("Unknown consolidated course-material status: " + str(status))
        statuses = entry.get("evidence_statuses", [])
        if not isinstance(statuses, list):
            raise ValueError("Saved evidence_statuses must be a list")
        source_statuses = {value for value in statuses if isinstance(value, str) and value in STATUSES}
        source_statuses.add(status)
        materials = entry.get("materials", [])
        if not isinstance(materials, list) or any(not isinstance(material, dict) for material in materials):
            raise ValueError("Saved materials must be a list of objects")
        books = [material for material in materials if is_book_material(material)]
        count_entry(row, entry, books, source_statuses)
        if by_code_prefix:
            prefix = course_code_prefix(institution, entry.get("code"))
            group_key = institution, prefix
            course_prefixes[key] = group_key
            if group_key not in prefixes:
                prefixes[group_key] = empty_row(institution, row["university"]) | {"course_code_prefix": prefix}
            count_entry(prefixes[group_key], entry, books, source_statuses)
    inspected = set()
    for source in supplement:
        key = source.get("course_key")
        institution = resolve_institution(source.get("institution"))["institution_id"]
        if key not in course_institutions or course_institutions[key] != institution:
            raise ValueError("Curated reading source must match a consolidated course and institution")
        flag = source.get("reading_source_inspected", False)
        if type(flag) is not bool:
            raise ValueError("reading_source_inspected must be an explicit boolean")
        if not flag:
            continue
        if source.get("reading_source_scope") != "official-named-reading-evidence" or source.get("reading_list_complete") is not False:
            raise ValueError("Curated source inspection must retain its scope and incomplete-list limit")
        rows[institution]["curated_reading_source_records"] += 1
        if by_code_prefix:
            prefixes[course_prefixes[key]]["curated_reading_source_records"] += 1
        inspected.add(key)
    for key in inspected:
        rows[course_institutions[key]]["courses_with_inspected_reading_sources"] += 1
        if by_code_prefix:
            prefixes[course_prefixes[key]]["courses_with_inspected_reading_sources"] += 1
    for row in (*rows.values(), *prefixes.values()):
        row["courses_without_curated_reading_source"] = row["course_keys_in_map"] - row["courses_with_inspected_reading_sources"]
    universities = [row for key, row in sorted(rows.items()) if selected is None or key == selected]
    summary = {field: sum(row[field] for row in universities) for field in COUNTS}
    summary["reading_list_completeness"] = "not-established"
    report = {"format": "topclass-course-reading-coverage-v1", "summary": summary, "universities": universities,
            "scope": {"denominator": "Saved course keys, not distinct real-world courses or a complete university catalog; baseline keys remain separate historical records.",
                      "book_evidence": "Named book mentions, not unique books, required-book totals, or owned materials.",
                      "inspection": "Only validated curated official named-reading sources explicitly marked inspected; catalog lookups and older bookstore/reserve records do not establish this inspection or complete reading lists.",
                      "source_statuses": "Saved status counts are a separate axis. Earlier access limits and no-citation searches remain visible even when another source names a book; source-status course counts can overlap.",
                      "completeness": "Complete current reading lists are not established. Unresolved sources do not mean a course needs no books.",
                      "material_supply": "Users obtain and supply their own books; this report inventories course-reading metadata, not a book library."}}
    if by_code_prefix:
        report["course_code_prefixes"] = [row for (institution, _), row in sorted(prefixes.items())
                                        if selected is None or institution == selected]
        report["scope"]["code_prefixes"] = "Groups use saved course-code prefixes, not verified departments. Unknown or unsupported code formats remain in the unknown group."
    return report


def load_report(root=ROOT, *, university=None, by_code_prefix=False):
    root = Path(root)
    entries = load_readings(root, all_saved=True)
    supplement = load_readings(root)
    return build_report(entries, supplement, university=university, by_code_prefix=by_code_prefix)


def render(report, output_format):
    if output_format == "json":
        return json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    stream = io.StringIO(newline="")
    fields = ("course_code_prefix", *FIELDS) if "course_code_prefixes" in report else FIELDS
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in report.get("course_code_prefixes", report["universities"]):
        values = {key: row[key] for key in fields if key in row}
        for prefix, collection in (("status_", "status_counts"), ("saved_source_status_", "saved_source_status_course_counts"),
                                   ("book_role_", "named_book_assignment_role_counts")):
            values.update({prefix + key: value for key, value in row[collection].items()})
        writer.writerow({key: csv_value(value) for key, value in values.items()})
    return stream.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Report saved course-reading evidence and unresolved sources without claiming complete reading lists.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--university", help="Exact university name or known alias.")
    parser.add_argument("--by-code-prefix", action="store_true", help="Show evidence coverage by saved course-code prefix; these groups are not verified departments.")
    parser.add_argument("--format", choices=("json", "csv"), default="csv")
    parser.add_argument("--out", type=Path, help="Write a new file without overwriting an existing path; otherwise print to standard output.")
    args = parser.parse_args(argv)
    if args.out and (args.out.exists() or args.out.is_symlink()):
        raise FileExistsError("Output already exists: " + str(args.out))
    output = render(load_report(args.root, university=args.university, by_code_prefix=args.by_code_prefix), args.format)
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as handle:
            handle.write(output)
    else:
        print(output, end="")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit("ERROR: " + str(exc))
