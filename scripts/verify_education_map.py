#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from catalog_identity import INSTITUTIONS
from education_graph import Graph, education_plan

ROOT = Path(__file__).resolve().parents[1]
DISCOVERY_CASES = ("robotics", "public health", "education", "history", "law", "chemistry")


def verify_map(graph, expected_courses=None):
    if graph.db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or graph.db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("Database integrity check failed")
    institutions = {row[0] for row in graph.db.execute("SELECT id FROM institutions WHERE in_scope=1")}
    if institutions != set(INSTITUTIONS):
        raise ValueError("The graph does not contain exactly the approved 12 university identities")
    count = graph.db.execute("SELECT count(*) FROM catalog_courses WHERE active=1").fetchone()[0]
    if expected_courses is not None and count != expected_courses:
        raise ValueError(f"Expected {expected_courses} active course identities; found {count}")
    historical = {row[0] for row in graph.db.execute("SELECT course_key FROM catalog_courses WHERE course_key LIKE 'topclass-v0.4:%' AND active=1")}
    if historical != {f"topclass-v0.4:C{number:03}" for number in range(1, 367)}:
        raise ValueError("Historical C001-C366 course identities are not preserved")
    if graph.db.execute("SELECT 1 FROM nodes n LEFT JOIN search_lookup s ON s.node_id=n.id WHERE s.node_id IS NULL LIMIT 1").fetchone():
        raise ValueError("A graph node is absent from the search index")
    cases = []
    for requirement in DISCOVERY_CASES:
        plan = education_plan(graph, {"specialties": [requirement]}, per_specialty=2)
        fit = plan["requirement_coverage"][0]
        if fit["status"] != "candidate-match":
            raise ValueError(f"Cross-domain discovery has no full word match for {requirement}")
        cases.append({"requirement": requirement, "course_ids": [item["course"]["id"] for item in plan["courses"]],
                      "word_match_state": fit["status"], "gaps": len(plan["gaps"]), "outcomes_verified": False})
    return {"database_integrity": "ok", "institutions": len(institutions), "active_courses": count,
            "preserved_baseline_courses": len(historical), "discovery_checks": cases,
            "limits": "These are offline discovery smoke checks, not a measure of classification accuracy, complete coverage, or agent competence."}


def main():
    parser = argparse.ArgumentParser(description="Check a complete education map and cross-domain discovery without supplied materials.")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not args.db.is_file():
        parser.exit(1, "ERROR: Database does not exist\n")
    graph = Graph(args.db)
    try:
        manifest = json.loads((ROOT / "data/expansion/course-materials-2026-27/manifest.json").read_text(encoding="utf-8"))
        report = verify_map(graph, manifest["course_identity_entries"])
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
