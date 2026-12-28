#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from catalog_identity import INSTITUTIONS, resolve_institution
from education_graph import Graph, education_plan
from education_selection import has_named_material
from universe import course_identity, explicitly_nondegree

ROOT = Path(__file__).resolve().parents[1]
DISCOVERY_CASES = ("robotics", "public health", "education", "history", "law", "chemistry")


def supported_field_coverage(graph, taxonomy=None):
    if taxonomy is None:
        taxonomy = json.loads((ROOT / "data/expansion/expertise-taxonomy-v1.json").read_text(encoding="utf-8"))
    allowed = {row["id"] for row in taxonomy["academic_areas"]}
    materials = {}
    for row in graph.db.execute("SELECT e.src,n.payload FROM edges e JOIN nodes n ON n.id=e.dst WHERE e.relation='materials-evidence'"):
        materials.setdefault(row["src"], []).append(json.loads(row["payload"]))
    identities, missing, absent, groups = 0, 0, 0, {}
    for row in graph.db.execute("SELECT n.id,n.payload FROM nodes n JOIN catalog_courses c ON c.node_id=n.id JOIN institutions i ON i.id=c.institution_id WHERE c.active=1 AND i.in_scope=1"):
        course = json.loads(row["payload"])
        if explicitly_nondegree(course) or not has_named_material(materials.get(row["id"], [])):
            continue
        identities += 1
        present = "discovery_academic_areas" in course
        facets = course.get("discovery_academic_areas", [])
        supported = isinstance(facets, list) and any(
            isinstance(facet, dict) and facet.get("id") in allowed
            and isinstance(facet.get("label"), str) and facet["label"].strip() for facet in facets)
        missing += int(present and not supported)
        absent += int(not present)
        for evidence in materials[row["id"]]:
            if not has_named_material([evidence]):
                continue
            identity_source = course | evidence
            institution = resolve_institution(identity_source.get("institution") or identity_source.get("university") or "")
            key = course_identity(identity_source, institution)
            group = groups.setdefault(key, {"supported": False, "present": False})
            group["supported"] |= supported
            group["present"] |= present
    return {"book_backed_academic_course_identities": identities,
            "identities_missing_supported_fields": missing,
            "identities_without_facet_metadata": absent,
            "book_backed_academic_course_groups": len(groups),
            "groups_missing_supported_fields": sum(group["present"] and not group["supported"] for group in groups.values()),
            "groups_without_facet_metadata": sum(not group["present"] for group in groups.values()),
            "scope": "Active approved-university courses with named book evidence; explicit nondegree excluded, unknown degree scope retained. Groups use the universe identity rule. Supported means a saved taxonomy-valid discovery facet, not classification accuracy or task fit."}


def atlas_expectations(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    summary = manifest.get("summary") if isinstance(manifest, dict) else None
    if not isinstance(summary, dict):
        raise ValueError("Atlas manifest must contain a summary")
    counts = {key: summary.get(key) for key in ("courses", "universities")}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise ValueError("Atlas course and university counts must be nonnegative integers")
    return counts


def verify_map(graph, expected_courses=None, require_supported_fields=False, *, expected_course_groups=None, expected_universities=None):
    if graph.db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or graph.db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("Database integrity check failed")
    institutions = {row[0] for row in graph.db.execute("SELECT id FROM institutions WHERE in_scope=1")}
    if institutions != set(INSTITUTIONS):
        raise ValueError("The graph does not contain exactly the approved 12 university identities")
    if expected_universities is not None and len(institutions) != expected_universities:
        raise ValueError(f"Atlas university count {expected_universities} differs from SQL count {len(institutions)}")
    count = graph.db.execute("SELECT count(*) FROM catalog_courses WHERE active=1").fetchone()[0]
    if expected_courses is not None and count != expected_courses:
        raise ValueError(f"Expected {expected_courses} active course identities; found {count}")
    historical = {row[0] for row in graph.db.execute("SELECT course_key FROM catalog_courses WHERE course_key LIKE 'topclass-v0.4:%' AND active=1")}
    if historical != {f"topclass-v0.4:C{number:03}" for number in range(1, 367)}:
        raise ValueError("Historical C001-C366 course identities are not preserved")
    if graph.db.execute("SELECT 1 FROM nodes n LEFT JOIN search_lookup s ON s.node_id=n.id WHERE s.node_id IS NULL LIMIT 1").fetchone():
        raise ValueError("A graph node is absent from the search index")
    fields = supported_field_coverage(graph)
    if expected_course_groups is not None and fields["book_backed_academic_course_groups"] != expected_course_groups:
        raise ValueError(f"Atlas course group count {expected_course_groups} differs from SQL count {fields['book_backed_academic_course_groups']}")
    if require_supported_fields and fields["groups_missing_supported_fields"] + fields["groups_without_facet_metadata"]:
        raise ValueError("Book-backed academic course groups lack supported discovery fields: " + str(fields["groups_missing_supported_fields"] + fields["groups_without_facet_metadata"]))
    if require_supported_fields and fields["identities_missing_supported_fields"] + fields["identities_without_facet_metadata"]:
        raise ValueError("Book-backed academic source identities lack supported discovery fields: " + str(fields["identities_missing_supported_fields"] + fields["identities_without_facet_metadata"]))
    cases = []
    for requirement in DISCOVERY_CASES:
        plan = education_plan(graph, {"specialties": [requirement]}, per_specialty=2)
        fit = plan["requirement_coverage"][0]
        if fit["status"] != "candidate-match":
            raise ValueError(f"Cross-domain discovery has no full word match for {requirement}")
        cases.append({"requirement": requirement, "course_ids": [item["course"]["id"] for item in plan["courses"]],
                      "word_match_state": fit["status"], "gaps": len(plan["gaps"]), "outcomes_verified": False})
    return {"database_integrity": "ok", "institutions": len(institutions), "active_courses": count,
            "preserved_baseline_courses": len(historical), "discovery_checks": cases, "supported_field_coverage": fields,
            "limits": "These are offline discovery smoke checks, not a measure of classification accuracy, complete coverage, or agent competence."}


def main():
    parser = argparse.ArgumentParser(description="Check a complete education map and cross-domain discovery without supplied materials.")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--atlas-manifest", type=Path, help="Require SQL course group and university counts to match a fresh covered atlas manifest")
    parser.add_argument("--require-supported-fields", action="store_true", help="Fail when any book-backed academic source identity or course group has no supported discovery field")
    args = parser.parse_args()
    if not args.db.is_file():
        parser.exit(1, "ERROR: Database does not exist\n")
    graph = Graph(args.db)
    try:
        manifest = json.loads((ROOT / "data/expansion/course-materials-2026-27/manifest.json").read_text(encoding="utf-8"))
        atlas = atlas_expectations(args.atlas_manifest) if args.atlas_manifest else {}
        report = verify_map(graph, manifest["course_identity_entries"], args.require_supported_fields,
                            expected_course_groups=atlas.get("courses"), expected_universities=atlas.get("universities"))
        text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
        print(text, end="")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    finally:
        graph.close()


if __name__ == "__main__":
    main()
