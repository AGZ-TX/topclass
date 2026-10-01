from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

from book_matches import load_readings, load_resolutions, RESOLUTION_FILES
from catalog import load_catalog
from course_map import read_payload
from education_selection import grounded_fields, tokens, match_requirement, passes_filters
from reading_enrichment import FOLDER, child
from universe import build_universe, explicitly_nondegree
from materials_ledger import baseline_material_entries


ROOT = Path(__file__).resolve().parents[1]


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class CatalogDiscovery:
    def __init__(self, courses, materials, snapshot=None):
        self.nodes = {}
        self.edges = defaultdict(list)
        self.postings = defaultdict(set)
        self.snapshot = snapshot or {"format": "topclass-discovery-snapshot-v1", "fingerprint": fingerprint([courses, materials])}
        for record in courses:
            node_id = record.get("discovery_id") or "course:" + record["course_key"]
            payload = dict(record)
            node = {"id": node_id, "kind": "course", "label": str(record.get("title") or record.get("course_title") or node_id),
                    "payload": payload, "fingerprint": fingerprint(payload)}
            self.nodes[node_id] = node
            for word in {word for field, text in grounded_fields(payload) for word in tokens(text)}:
                self.postings[word].add(node_id)
        by_key = {node["payload"]["course_key"]: node["id"] for node in self.nodes.values()}
        for index, material in enumerate(materials):
            course_id = by_key.get(material["course_key"])
            if not course_id:
                continue
            node_id = "materials:" + fingerprint([material["course_key"], index, material])[:24]
            self.nodes[node_id] = {"id": node_id, "kind": "materials-status", "label": material.get("status", "unknown"),
                                   "payload": material, "fingerprint": fingerprint(material)}
            self.edges[course_id].append({"src": course_id, "dst": node_id, "relation": "materials-evidence"})

    @classmethod
    def from_records(cls, courses, materials, snapshot=None):
        return cls(courses, materials, snapshot)

    def get(self, node_id):
        if node_id not in self.nodes:
            raise ValueError("Unknown node: " + node_id)
        return self.nodes[node_id]

    def neighbors(self, node_id):
        return self.edges.get(node_id, [])

    def search(self, query, kinds=("course",), limit=20):
        counts = defaultdict(int)
        for word in set(tokens(query)):
            for node_id in self.postings.get(word, []):
                counts[node_id] += 1
        ids = sorted(counts, key=lambda node_id: (-counts[node_id], node_id))
        return [self.get(node_id) | {"lexical_rank": -counts[node_id]} for node_id in ids
                if self.nodes[node_id]["kind"] in kinds][:limit]

    def is_active(self, node_id):
        return node_id in self.nodes


def load_discovery(root=ROOT, *, include_nondegree=False, baseline_only=False, research_brief=None):
    root = Path(root)
    started = time.monotonic()
    expansion = root / "data" / "expansion"
    watched = {} if baseline_only else {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in
               [child(child(expansion, FOLDER), name) for name in RESOLUTION_FILES if child(child(expansion, FOLDER), name).exists()] +
               [expansion / "course-materials-2026-27" / "manifest.json", child(expansion, FOLDER) / "manifest.json"]}
    readings = baseline_material_entries(root) if baseline_only else load_readings(expansion, all_saved=True)
    if not include_nondegree:
        readings = [row for row in readings if not explicitly_nondegree(row)]
    resolutions = {} if baseline_only else load_resolutions(child(expansion, FOLDER), load_readings(expansion))
    projection = build_universe(readings, resolutions, with_books=True)
    groups = {}
    for university in projection["universities"]:
        for course in university["courses"]:
            record = {"course_key": course["id"], "discovery_id": course["id"], "institution": university["name"],
                      "code": course["code"], "title": course["title"], "school": course["school"],
                      "books": course["books"], "classification_status": "unknown",
                      "source_course_keys": sorted({source["course_key"] for source in course["source_records"]}),
                      "source_records": course["source_records"], "description_variants": []}
            for key in record["source_course_keys"]:
                groups[key] = record
    records = {value["course_key"]: value for value in groups.values()}
    backlog = {}
    status_by_key = {row["course_key"]: row for row in readings} if research_brief else {}
    research_requirements = ([item["description"] for item in research_brief.get("capabilities", [])] or
                             research_brief.get("specialties", []) + research_brief.get("deliverables", [])) if research_brief else []
    manifests = [] if baseline_only else [{"dataset": "bibliography:" + name, "sha256": hashlib.sha256(child(child(expansion, FOLDER), name).read_bytes()).hexdigest()}
                 for name in RESOLUTION_FILES if child(child(expansion, FOLDER), name).exists()]
    baseline, _, baseline_manifest = load_catalog()
    manifests.append({"dataset": "v0.4", "sha256": baseline_manifest["compressed_sha256"]})
    for original in baseline["courses"]:
        record = groups.get("topclass-v0.4:" + original["course_id"])
        if record:
            enrich(record, original, "v0.4")
        elif research_brief:
            research_lead(backlog, original | {"course_key": "topclass-v0.4:" + original["course_id"], "institution": original.get("school", "")}, status_by_key, research_requirements, research_brief)
    if not baseline_only:
        index_path = root / "data" / "expansion" / "catalog-datasets-2026-27.json"
        index_bytes = index_path.read_bytes()
        index = json.loads(index_bytes)
        watched[index_path] = hashlib.sha256(index_bytes).hexdigest()
        manifests.append({"dataset": "catalog-index", "sha256": hashlib.sha256(index_bytes).hexdigest()})
        for pair in index["dataset_pairs"]:
            folder = root / "data" / "expansion" / pair["inventory"]
            manifest_bytes = (folder / "manifest.json").read_bytes()
            manifest = json.loads(manifest_bytes)
            watched[folder / "manifest.json"] = hashlib.sha256(manifest_bytes).hexdigest()
            manifests.append({"dataset": pair["inventory"], "sha256": hashlib.sha256(manifest_bytes).hexdigest()})
            for entry in manifest["files"]:
                if entry.get("collection", "courses") != "courses":
                    continue
                source_payload = read_payload(folder, entry, "courses")
                for original in source_payload["courses"]:
                    original = original | {"institution": original.get("institution") or source_payload.get("institution") or entry.get("institution", "")}
                    record = groups.get(original["course_key"])
                    if record:
                        enrich(record, original, pair["inventory"])
                    elif research_brief:
                        research_lead(backlog, original, status_by_key, research_requirements, research_brief)
    if not baseline_only:
        material_manifest = root / "data" / "expansion" / "course-materials-2026-27" / "manifest.json"
        manifests.append({"dataset": "materials", "sha256": watched[material_manifest]})
    statuses = []
    for row in readings:
        record = groups.get(row["course_key"])
        if record:
            statuses.append(row | {"course_key": record["course_key"], "source_course_key": row["course_key"]})
    snapshot = {"format": "topclass-discovery-snapshot-v1", "fingerprint": fingerprint(manifests),
                "sources": manifests, "source_rows": len(readings), "usable_course_groups": len(records),
                "course_book_links": projection["summary"]["course_book_links"],
                "degree_scope": "all-saved-scopes" if include_nondegree else "excludes-explicit-nondegree; unknown retained",
                "build_seconds": round(time.monotonic() - started, 3), "storage": "in-memory postings; no full evidence graph required"}
    for path, observed in watched.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != observed:
            raise ValueError("Catalog evidence changed during discovery; retry against a stable saved snapshot")
    catalog = CatalogDiscovery(list(records.values()), statuses, snapshot)
    catalog.enrichment_backlog = sorted(backlog.values(), key=lambda item: (item["title"], item["course_id"]))
    catalog.snapshot["build_seconds"] = round(time.monotonic() - started, 3)
    return catalog


def enrich(record, original, inventory):
    description = original.get("description")
    if isinstance(description, str) and description.strip():
        variant = {"description": description, "inventory": inventory,
                   "course_key": original.get("course_key") or original.get("course_id"),
                   "source_urls": original.get("source_urls") or [original.get("source_url", "")]}
        if variant not in record["description_variants"]:
            record["description_variants"].append(variant)
    for field in ("prerequisites", "academic_subject", "department", "departments", "subject", "official_subject", "level", "career", "program_roles"):
        if original.get(field) and not record.get(field):
            record[field] = original[field]


def research_lead(backlog, original, status_by_key, requirements, brief):
    status = status_by_key.get(original["course_key"])
    if not status or len(backlog) >= 200 or not passes_filters(original, grounded_fields(original), brief):
        return
    matches = [value for value in requirements if match_requirement(value, grounded_fields(original), str(brief.get("role", "")))]
    if not matches:
        return
    key = original["course_key"]
    backlog[key] = {"course_id": "course:" + key, "title": original.get("title", ""), "requirements": matches,
                    "gap": "No documented named book; retained only for later reading enrichment", "usable": False,
                    "materials_statuses": [status.get("status", "unknown")],
                    "source_leads": original.get("source_urls") or [original.get("source_url", "")],
                    "backlog_state": "later enrichment; no selection or coverage credit"}
