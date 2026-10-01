#!/usr/bin/env python3
"""Evidence graph and explainable education plans. No provider calls on import."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path

from course_map import load_course_map, read_payload
from materials_ledger import (baseline_material_entries, resource_identity,
                              material_title, material_assignment_role)
from catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def identity(kind, value):
    return kind + ":" + hashlib.sha256(encode(value).encode()).hexdigest()


def words(text):
    return set(re.findall(r"[\w]+", text.casefold())) - {
        "a", "an", "the", "and", "or", "to", "of", "for", "with", "agent", "expert", "in"}


class Graph:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS nodes (
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL,
          payload TEXT NOT NULL, fingerprint TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS node_kind ON nodes(kind);
        CREATE TABLE IF NOT EXISTS edges (
          id TEXT PRIMARY KEY, src TEXT REFERENCES nodes(id) ON DELETE CASCADE,
          relation TEXT NOT NULL, dst TEXT REFERENCES nodes(id) ON DELETE CASCADE,
          status TEXT NOT NULL, evidence TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS edge_src ON edges(src,relation);
        CREATE INDEX IF NOT EXISTS edge_dst ON edges(dst,relation);
        CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED, text);
        CREATE TABLE IF NOT EXISTS vectors (
          node_id TEXT REFERENCES nodes(id) ON DELETE CASCADE,
          space TEXT NOT NULL, fingerprint TEXT NOT NULL, vector TEXT NOT NULL,
          PRIMARY KEY(node_id,space));
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);
        ''')

    def close(self):
        self.db.close()

    def node(self, node_id, kind, label, payload):
        packed = encode(payload)
        fingerprint = hashlib.sha256(packed.encode()).hexdigest()
        old = self.db.execute("SELECT fingerprint FROM nodes WHERE id=?", (node_id,)).fetchone()
        if old and old[0] == fingerprint:
            return node_id
        self.db.execute("DELETE FROM vectors WHERE node_id=?", (node_id,))
        self.db.execute("INSERT INTO nodes VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                        "kind=excluded.kind,label=excluded.label,payload=excluded.payload,"
                        "fingerprint=excluded.fingerprint", (node_id, kind, label, packed, fingerprint))
        self.db.execute("DELETE FROM search WHERE id=?", (node_id,))
        self.db.execute("INSERT INTO search VALUES (?,?)", (node_id, label + " " + packed))
        return node_id

    def edge(self, src, relation, dst, status, evidence):
        if status not in {"source-stated", "candidate", "inferred", "reviewed"}:
            raise ValueError("Invalid edge evidence status")
        eid = identity("edge", [src, relation, dst, status, evidence])
        self.db.execute("INSERT OR IGNORE INTO edges VALUES (?,?,?,?,?,?)",
                        (eid, src, relation, dst, status, encode(evidence)))
        return eid

    def get(self, node_id):
        row = self.db.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
        if not row:
            raise ValueError("Unknown node: " + node_id)
        return dict(row) | {"payload": json.loads(row["payload"])}

    def neighbors(self, node_id):
        return [dict(r) | {"evidence": json.loads(r["evidence"])} for r in self.db.execute(
            "SELECT * FROM edges WHERE src=? OR dst=? ORDER BY relation,id", (node_id, node_id))]

    def stats(self):
        return {"nodes": dict(self.db.execute("SELECT kind,count(*) FROM nodes GROUP BY kind")),
                "edges": dict(self.db.execute("SELECT relation,count(*) FROM edges GROUP BY relation")),
                "vector_spaces": dict(self.db.execute("SELECT space,count(*) FROM vectors GROUP BY space")),
                "imports": dict(self.db.execute("SELECT key,value FROM meta"))}

    def search(self, query, kinds=("course",), limit=20):
        terms = sorted(words(query))
        if not terms:
            return []
        expression = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
        placeholders = ",".join("?" for _ in kinds)
        rows = self.db.execute(
            "SELECT n.id,bm25(search) AS rank FROM search JOIN nodes n ON n.id=search.id "
            f"WHERE search MATCH ? AND n.kind IN ({placeholders}) ORDER BY rank,n.id LIMIT ?",
            [expression, *kinds, limit]).fetchall()
        return [self.get(r["id"]) | {"lexical_rank": r["rank"]} for r in rows]

    def put_vector(self, node_id, space, vector):
        if not isinstance(vector, list) or not vector or any(
                isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x)
                for x in vector):
            raise ValueError("Invalid embedding vector")
        norm = math.sqrt(sum(x*x for x in vector))
        if norm == 0:
            raise ValueError("Zero embedding vector")
        node = self.get(node_id)
        existing = self.db.execute("SELECT vector FROM vectors WHERE space=? LIMIT 1", (space,)).fetchone()
        if existing and len(json.loads(existing[0])) != len(vector):
            raise ValueError("Embedding dimensions differ inside a space")
        self.db.execute("INSERT OR REPLACE INTO vectors VALUES (?,?,?,?)",
                        (node_id, space, node["fingerprint"], encode([x/norm for x in vector])))

    def semantic(self, vector, space, kinds=("course",), limit=20):
        if not vector or any(not math.isfinite(x) for x in vector):
            raise ValueError("Invalid query embedding")
        norm = math.sqrt(sum(x*x for x in vector))
        if not norm:
            raise ValueError("Zero query embedding")
        query = [x/norm for x in vector]
        # Bounded memory exact scan for v1. Replace with ANN behind this contract later.
        import heapq
        best = []
        placeholders = ",".join("?" for _ in kinds)
        for row in self.db.execute(
            "SELECT v.node_id,v.vector FROM vectors v JOIN nodes n ON n.id=v.node_id "
            f"WHERE space=? AND n.kind IN ({placeholders}) AND v.fingerprint=n.fingerprint",
            [space, *kinds]):
            data = json.loads(row["vector"])
            if len(data) != len(query):
                raise ValueError("Query embedding space/dimension mismatch")
            score = sum(a*b for a,b in zip(query,data))
            item = (score, row["node_id"])
            if len(best) < limit:
                heapq.heappush(best,item)
            elif item > best[0]:
                heapq.heapreplace(best,item)
        return [self.get(nid) | {"semantic_score": score} for score,nid in sorted(best,reverse=True)]


def import_curriculum(graph, courses, materials, scope):
    """Lossless source payloads; candidate bibliography groups never merge evidence rows."""
    with graph.db:
        for course in courses:
            key = course["course_key"]
            cid = "course:" + key
            # The lossless ledger is stored separately; avoid indexing a second copy per course.
            payload={k:v for k,v in course.items() if k!="course_materials"}
            graph.node(cid, "course", str(course.get("title") or course.get("course_title") or key), payload)
            institution = str(course.get("institution") or course.get("university") or "unresolved")
            sid = identity("institution", institution)
            graph.node(sid, "institution", institution, {"name": institution})
            graph.edge(cid,"listed-by",sid,"source-stated",{
                "source_urls": course.get("source_urls",[]), "source_records": course.get("source_records",[])})
            for field, kind, relation in (("academic_areas","area","area-candidate"),
                                           ("expertise_tags","specialty","specialty-candidate")):
                for tag in course.get(field,[]):
                    tid = kind + ":" + tag["id"]
                    graph.node(tid,kind,tag.get("label",tag["id"]),{"id":tag["id"],"label":tag.get("label")})
                    graph.edge(cid,relation,tid,"candidate",{
                        "classification_evidence":course.get("classification_evidence",{}),
                        "match":tag,"status":course.get("classification_status")})
        for entry in materials:
            cid = "course:" + entry["course_key"]
            if not graph.db.execute("SELECT 1 FROM nodes WHERE id=?",(cid,)).fetchone():
                # Baseline references and imported ledgers can include independently keyed identities.
                graph.node(cid,"course",entry.get("title") or entry.get("code") or entry["course_key"],{
                    "course_key":entry["course_key"],"institution":entry.get("institution"),
                    "code":entry.get("code"),"title":entry.get("title"),"identity_only":True})
            lid = identity("materials-status",entry["course_key"])
            graph.node(lid,"materials-status",entry["status"],entry)
            graph.edge(cid,"materials-evidence",lid,"source-stated",{"scope":scope})
            for i,material in enumerate(entry.get("materials",[])):
                if not isinstance(material,dict):
                    continue
                mid = identity("assignment",[entry["course_key"],i,material])
                graph.node(mid,"assignment",material_title(material) or "Unidentified material",material)
                graph.edge(cid,"assigns-or-mentions",mid,"source-stated",{
                    "assignment_role":material_assignment_role(material),
                    "source_url":material.get("source_url"),"scope":scope})
                candidate = resource_identity(material)
                if candidate:
                    rid = identity("resource-candidate",candidate["key"])
                    # Do not choose one conflicting title/edition as the authoritative shared resource.
                    graph.node(rid,"resource-candidate",candidate["key"],{
                        "candidate_key":candidate["key"],"identity_basis":candidate["identity_basis"],
                        "certainty":candidate["certainty"],"bibliography_verified":False})
                    graph.edge(mid,"identity-candidate",rid,"candidate",candidate)
        graph.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)",
                         ("curriculum:"+scope,encode({"courses":len(courses),"materials_rows":len(materials)})))


def build(graph, root=ROOT, baseline_only=False):
    # Build once into a fresh store: avoids stale removed source rows after a snapshot change.
    if graph.db.execute("SELECT 1 FROM nodes LIMIT 1").fetchone():
        raise ValueError("Build curriculum in a fresh database; do not overlay changed snapshots")
    data,_,manifest = load_catalog()
    baseline = []
    entries = baseline_material_entries(root)
    by_id = {r["baseline_course_id"]:r for r in entries}
    for original in data["courses"]:
        e = by_id[original["course_id"]]
        baseline.append(original | {"course_key":e["course_key"],"institution":e["institution"],
                                    "code":e["code"],"title":e["title"]})
    with graph.db:
        if not baseline_only:
            expansion = root / "data" / "expansion"
            index = json.loads((expansion/"catalog-datasets-2026-27.json").read_text())
            for pair in index["dataset_pairs"]:
                for name in (pair["inventory"],pair["classification_index"]):
                    folder = expansion/name
                    m = json.loads((folder/"manifest.json").read_text())
                    for file in m["files"]:
                        if file.get("collection","courses") == "courses" or name == pair["classification_index"]:
                            if not (folder/file["file"]).is_file():
                                raise ValueError("Missing dataset: " + str(folder/file["file"]))
            folder = expansion/"course-materials-2026-27"
            m = json.loads((folder/"manifest.json").read_text())
            ledger = read_payload(folder,m["files"][0],"entries")["entries"]
            rows = load_course_map(expansion)
            expected = {r["course_key"] for r in rows} | {r["course_key"] for r in baseline}
            keys = [r["course_key"] for r in ledger]
            if len(set(keys)) != len(keys) or set(keys) != expected:
                raise ValueError("Materials ledger does not exactly cover course identities")
            import_curriculum(graph,rows,ledger,"2026-27-expansion")
        import_curriculum(graph,baseline,entries,"v0.4")
        graph.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)",
                         ("baseline_hash",manifest["compressed_sha256"]))
    return graph.stats()


def education_plan(graph, brief, per_specialty=3, semantic_candidates=None):
    specialties = brief.get("specialties")
    if not isinstance(specialties,list) or not specialties or any(not isinstance(s,str) or not s.strip() for s in specialties):
        raise ValueError("Provide a nonempty list of specialty strings")
    institutions = brief.get("institutions",[])
    excluded = words(" ".join(brief.get("exclude",[])))
    selected = {}
    gaps = []
    for specialty in specialties:
        candidates = graph.search(specialty,limit=100)
        for n in (semantic_candidates or {}).get(specialty,[]):
            if n["id"] not in {c["id"] for c in candidates}:
                candidates.append(n)
            else:
                next(c for c in candidates if c["id"]==n["id"]).update(
                    {"semantic_score":n["semantic_score"]})
        ranked = []
        for n in candidates:
            p = n["payload"]
            institution = str(p.get("institution") or p.get("university") or "")
            if institutions and not any(s.casefold() in institution.casefold() for s in institutions):
                continue
            text = " ".join(str(p.get(k) or "") for k in ("title","code","description"))
            if excluded & words(text):
                continue
            matched = sorted(words(specialty) & words(text + " " + encode(p.get("expertise_tags",[]))))
            if not matched and n.get("semantic_score",-1) < 0.5:
                continue
            statuses = [graph.get(e["dst"])["payload"] for e in graph.neighbors(n["id"])
                        if e["src"]==n["id"] and e["relation"]=="materials-evidence"]
            # Relevance first; availability is a tie breaker, never a university-quality claim.
            score = (len(matched)/max(1,len(words(specialty))), n.get("semantic_score",0),
                     any(s.get("materials") for s in statuses))
            ranked.append((score,n,statuses,matched))
        ranked.sort(key=lambda r:(r[0],r[1]["id"]),reverse=True)
        if not ranked:
            gaps.append({"specialty":specialty,"gap":"No evidenced candidate found in this snapshot/filter"})
        for score,n,statuses,matched in ranked[:per_specialty]:
            item = selected.setdefault(n["id"],{"course":n,"selection_role":"Topclass candidate",
                "matches":[],"materials_evidence":statuses,
                "prerequisites":n["payload"].get("prerequisites","Not mapped"),
                "program_core_or_elective":"Use only original program-specific evidence, if present"})
            item["matches"].append({"specialty":specialty,"matched_terms":matched,
                "semantic_similarity":n.get("semantic_score"),"ranking_basis":"task relevance, then materials availability"})
    acquisitions = {}
    unresolved = []
    for item in selected.values():
        for status in item["materials_evidence"]:
            if status.get("gaps") or status["status"] not in {"found","has-saved-reference-records"}:
                gaps.append({"course_id":item["course"]["id"],"status":status["status"],"gaps":status.get("gaps",[])})
            for material in status.get("materials",[]):
                candidate = resource_identity(material) if isinstance(material,dict) else None
                if not candidate:
                    unresolved.append({"course_id":item["course"]["id"],"evidence":material})
                    continue
                entry = acquisitions.setdefault(candidate["key"],{
                    "identity_candidate":candidate,"acquisition_status":"not supplied",
                    "processing_status":"not processed","verify_before_deduplicating":True,"assignments":[]})
                entry["assignments"].append({"course_id":item["course"]["id"],"evidence":material})
        if not item["materials_evidence"]:
            gaps.append({"course_id":item["course"]["id"],"gap":"Materials evidence unavailable"})
    return {"brief":brief,"status":"candidate educational plan; review task fit and bibliography",
        "selection_limits":"Specialties, institution filters and excluded terms drive v1 selection. "
          "Deliverables and free-form constraints are retained for review, not automatically verified.",
        "not_claimed":["best university/course","complete reading lists","professional competence"],
        "courses":list(selected.values()),"materials_to_supply":list(acquisitions.values()),
        "unidentified_materials":unresolved,"gaps":gaps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,required=True)
    sub = parser.add_subparsers(dest="command",required=True)
    p = sub.add_parser("build"); p.add_argument("--baseline-only",action="store_true")
    sub.add_parser("stats")
    p = sub.add_parser("search"); p.add_argument("query")
    p = sub.add_parser("neighbors"); p.add_argument("id")
    p = sub.add_parser("plan"); p.add_argument("--brief",type=Path,required=True)
    p.add_argument("--per-specialty",type=int,default=3); p.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True,exist_ok=True)
    g = Graph(args.db)
    try:
        if args.command=="build": result=build(g,baseline_only=args.baseline_only)
        elif args.command=="stats": result=g.stats()
        elif args.command=="search": result=g.search(args.query)
        elif args.command=="neighbors": result=g.neighbors(args.id)
        else:
            if not 1 <= args.per_specialty <= 20: raise ValueError("per-specialty must be 1..20")
            result=education_plan(g,json.loads(args.brief.read_text()),args.per_specialty)
            args.out.parent.mkdir(parents=True,exist_ok=True)
            args.out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
            result={"saved":str(args.out),"courses":len(result["courses"]),"gaps":len(result["gaps"])}
        print(json.dumps(result,indent=2,ensure_ascii=False))
    finally:
        g.close()


if __name__=="__main__":
    main()
