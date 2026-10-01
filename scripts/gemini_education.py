#!/usr/bin/env python3
"""Opt-in Gemini Embedding 2 adapter with resumable indexing and local request caps."""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import math
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from education_graph import Graph, encode, education_plan

MODEL = "gemini-embedding-2"
FORMAT_VERSION = "topclass-gemini-retrieval-v1"


class GeminiEmbeddings:
    def __init__(self, graph, dimensions=768, max_requests=10, daily_cap=100, transport=None):
        if dimensions not in {768,1536,3072} or max_requests < 1 or daily_cap < 1:
            raise ValueError("Invalid dimensions or explicit request budgets")
        self.graph, self.dimensions = graph,dimensions
        self.max_requests,self.daily_cap = max_requests,daily_cap
        self.transport = transport or self._request
        self.attempts = 0
        self.space = f"google:{MODEL}:{dimensions}:{FORMAT_VERSION}"
        graph.db.execute("CREATE TABLE IF NOT EXISTS provider_usage (day TEXT PRIMARY KEY, attempts INTEGER NOT NULL)")
        graph.db.commit()

    def _reserve(self):
        day = dt.datetime.now(dt.timezone.utc).date().isoformat()
        if self.attempts>=self.max_requests:
            raise ValueError("Local per-run request cap reached; indexing is resumable")
        with self.graph.db:
            self.graph.db.execute("INSERT OR IGNORE INTO provider_usage VALUES (?,0)",(day,))
            updated = self.graph.db.execute("UPDATE provider_usage SET attempts=attempts+1 WHERE day=? AND attempts<?",
                                             (day,self.daily_cap))
            if updated.rowcount!=1:
                raise ValueError("Local UTC-day request cap reached; this is not the provider's quota/reset")
        self.attempts+=1

    def _request(self, payload):
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise ValueError("Set GEMINI_API_KEY in the environment; never store it in source or logs")
        request = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:embedContent",
            data=encode(payload).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key},method="POST")
        try:
            with urllib.request.urlopen(request,timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            # Never print provider body, request headers, document text, or credentials.
            retry = exc.headers.get("Retry-After","")
            safe_retry = retry if re.fullmatch(r"[0-9]{1,8}",retry) else "not provided"
            raise ValueError(f"Gemini HTTP {exc.code}; Retry-After seconds: {safe_retry}; resume later") from None
        except (urllib.error.URLError,TimeoutError):
            raise ValueError("Gemini transport failed; request may have been billed; resume explicitly") from None

    def embed(self, parts):
        if not parts:
            raise ValueError("Empty embedding content")
        self._reserve()
        response = self.transport({"model":"models/"+MODEL,"content":{"parts":parts},
                                   "outputDimensionality":self.dimensions})
        vector = response.get("embedding",{}).get("values")
        if (not isinstance(vector,list) or len(vector)!=self.dimensions or any(
                isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in vector)):
            raise ValueError("Provider returned an invalid embedding")
        if not sum(v*v for v in vector):
            raise ValueError("Provider returned a zero embedding")
        return vector

    def query(self, text):
        if len(text.encode())>6000:
            raise ValueError("Query exceeds conservative v1 input budget")
        return self.embed([{"text":"task: search result | query: "+text}])

    def usage(self):
        day=dt.datetime.now(dt.timezone.utc).date().isoformat()
        row=self.graph.db.execute("SELECT attempts FROM provider_usage WHERE day=?",(day,)).fetchone()
        used=row[0] if row else 0
        return {"local_day_UTC":day,"attempts_in_run":self.attempts,"local_day_attempts":used,
                "local_day_remaining":max(0,self.daily_cap-used),"provider_remaining":"unknown",
                "provider_reset":"unknown; local budget resets at UTC midnight"}


def bounded_text(text, size=4000):
    return text.encode()[:size].decode("utf-8",errors="ignore")


def representation(node):
    """Exact content is retained in graph; vectors use a versioned bounded representation."""
    p=node["payload"]
    if node["kind"]=="region":
        image=p.get("image_path")
        if image:
            raw=Path(image).read_bytes()
            if len(raw)>8_000_000:
                raise ValueError("Rendered page exceeds inline image budget")
            # One page/image per vector preserves anchors and stays below the six-image limit.
            return [{"text":bounded_text(p.get("text",""))},
                    {"inlineData":{"mimeType":"image/png","data":base64.b64encode(raw).decode()}}]
        text=p.get("text","")
    elif node["kind"]=="course":
        text=" ".join(str(p.get(k) or "") for k in ("institution","code","description"))
        text+=" "+encode(p.get("expertise_tags",[]))
    elif node["kind"]=="knowledge":
        text=encode({k:p.get(k) for k in ("content","kind","topics","conditions","exceptions","warnings","uncertainty")})
    elif node["kind"]=="assignment":
        text=encode({k:p.get(k) for k in ("authors","author","edition","isbn","assignment_role")})
    else:
        text=encode(p)
    return [{"text":bounded_text(f"title: {node['label']} | text: {text}")}]


def index(graph, provider, kinds=("course","assignment","region","knowledge")):
    placeholders=",".join("?" for _ in kinds)
    ids=[r[0] for r in graph.db.execute(f"SELECT id FROM nodes WHERE kind IN ({placeholders}) ORDER BY id",kinds)]
    indexed=skipped=0
    for node_id in ids:
        node=graph.get(node_id)
        if node["kind"]=="knowledge" and node["payload"].get("review_state")!="reviewed":
            skipped+=1; continue
        current=graph.db.execute("SELECT fingerprint FROM vectors WHERE node_id=? AND space=?",
                                 (node_id,provider.space)).fetchone()
        if current and current[0]==node["fingerprint"]:
            skipped+=1; continue
        if provider.attempts>=provider.max_requests:
            break
        vector=provider.embed(representation(node))
        with graph.db:
            graph.put_vector(node_id,provider.space,vector)
        indexed+=1
    return {"indexed":indexed,"skipped":skipped,"eligible_nodes":len(ids),
            "space":provider.space,"usage":provider.usage()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,required=True)
    parser.add_argument("--dimensions",type=int,default=768)
    parser.add_argument("--max-requests",type=int,default=10)
    parser.add_argument("--daily-cap",type=int,default=100)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("index");p.add_argument("--kinds",nargs="+",default=["course","assignment","region","knowledge"])
    p=sub.add_parser("search");p.add_argument("query");p.add_argument("--kinds",nargs="+",default=["knowledge","region"])
    p=sub.add_parser("plan");p.add_argument("--brief",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    sub.add_parser("usage")
    args=parser.parse_args();g=Graph(args.db)
    try:
        provider=GeminiEmbeddings(g,args.dimensions,args.max_requests,args.daily_cap)
        if args.command=="usage":result=provider.usage()
        else:
            if not os.environ.get("GEMINI_API_KEY"):
                raise ValueError("GEMINI_API_KEY is required for live operations")
            if args.command=="index":result=index(g,provider,tuple(args.kinds))
            elif args.command=="search":result=g.semantic(provider.query(args.query),provider.space,tuple(args.kinds))
            else:
                brief=json.loads(args.brief.read_text())
                if not isinstance(brief.get("specialties"),list) or not brief["specialties"]:
                    raise ValueError("Provide specialty strings")
                if len(brief["specialties"])>provider.max_requests:
                    raise ValueError("Increase max-requests to cover the requested specialty queries")
                candidates={s:g.semantic(provider.query(s),provider.space,("course",),100) for s in brief["specialties"]}
                result=education_plan(g,brief,semantic_candidates=candidates)
                result["embedding_space"]=provider.space
                args.out.parent.mkdir(parents=True,exist_ok=True)
                args.out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
                result={"saved":str(args.out),"usage":provider.usage()}
        print(json.dumps(result,indent=2,ensure_ascii=False))
    finally:g.close()


if __name__=="__main__":main()
