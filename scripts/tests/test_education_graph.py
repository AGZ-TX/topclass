import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from education_graph import Graph, build, import_curriculum, education_plan
from source_education import register, regions, export_jobs, apply_result, records, review, package, coverage, link_knowledge, forget_source
from gemini_education import GeminiEmbeddings, index, representation


class EducationTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.folder=Path(self.temp.name)
        self.g=Graph(self.folder/"graph.db")

    def tearDown(self):
        self.g.close();self.temp.cleanup()

    def test_sql_area_edges_use_supported_facets_not_raw_primary(self):
        course = {"course_key": "test:multi", "title": "Robot planning", "institution": "Example College",
                  "classification_status": "reviewed", "academic_areas": [{"id": "law", "label": "Law"}],
                  "discovery_academic_areas": [{"id": "engineering", "label": "Engineering", "human_reviewed": False}]}
        import_curriculum(self.g, [course], [], "facet-test")
        rows = self.g.db.execute("SELECT dst,status FROM edges WHERE relation='area-candidate'").fetchall()
        self.assertEqual([(row[0], row[1]) for row in rows], [("area:engineering", "candidate")])
        from education_store import search_text
        self.assertNotIn('"Law"', search_text("course", course["title"], course))
        self.assertIn('"Engineering"', search_text("course", course["title"], course))

    def test_sql_empty_facets_do_not_fall_back_to_unsupported_primary(self):
        course = {"course_key": "test:empty", "title": "Special topics", "institution": "Example College",
                  "academic_areas": [{"id": "law", "label": "Law"}], "discovery_academic_areas": []}
        import_curriculum(self.g, [course], [], "facet-test")
        self.assertEqual(self.g.db.execute("SELECT COUNT(*) FROM edges WHERE relation='area-candidate'").fetchone()[0], 0)
        from education_store import search_text
        self.assertNotIn('"Law"', search_text("course", course["title"], course))

    def curriculum(self):
        courses=[{"course_key":"school:robotics","institution":"Example College","title":"Robotics control",
            "code":"ROB 101","description":"Robot control and embedded systems",
            "source_urls":["https://example.edu/robotics"],
            "expertise_tags":[{"id":"robotics-controls","label":"Robotics & controls"}],
            "classification_status":"candidate"}]
        material={"resource_type":"book","title":"Robot Control","authors":"Example Author",
            "edition":"1","assignment_role":"optional","source_url":"https://example.edu/reading"}
        ledger=[{"course_key":"school:robotics","status":"found","materials":[material],"gaps":["Only one term list"]}]
        import_curriculum(self.g,courses,ledger,"synthetic-test")

    def source(self):
        p=self.folder/"source.md"
        p.write_text("# Synthetic test source\nCalibration requires a known reference.\nDo not infer accuracy without validation.\n")
        return register(self.g,p,self.folder/"private","Synthetic calibration","test-v1")

    def result(self,sid,phase="map"):
        out=self.folder/(phase+".jsonl")
        export_jobs(self.g,sid,phase,out)
        job=json.loads(out.read_text().splitlines()[0]);r=job["response_contract"]
        r["inspection"]="inspected";r["notes"]="Synthetic fixture inspected"
        r["records"]=[{"title":"Calibration reference","kind":"principle",
            "content":"Calibration requires a known reference.","topics":["calibration"],
            "conditions":[],"exceptions":[],"warnings":["Validate accuracy separately"],
            "anchors":[{"region_id":r["region_id"],"quote":"Calibration requires a known reference."}]}]
        return r

    def test_baseline_graph_retains_every_course(self):
        stats=build(self.g,baseline_only=True)
        self.assertEqual(stats["nodes"]["course"],366)
        self.assertEqual(stats["nodes"]["materials-status"],366)
        self.assertGreater(stats["nodes"]["assignment"],190)
        self.assertEqual(self.g.get("course:topclass-v0.4:C001")["payload"]["course_id"],"C001")

    def test_baseline_graph_preserves_supported_discovery_evidence(self):
        from materials_ledger import baseline_material_entries
        from unittest.mock import patch
        entries = baseline_material_entries()
        entry = next(row for row in entries if row["baseline_course_id"] == "C001")
        facet = {"id": "computing-data-information", "label": "Computing, data & information",
                 "basis": "synthetic-source-context-candidate", "human_reviewed": False,
                 "anchor_candidates": [{"kind": "course", "quote": "Synthetic source context"}]}
        entry["discovery_academic_areas"] = [facet]
        entry["model_classification"] = {"human_reviewed": False, "resolved_model": "synthetic-test"}
        with patch("education_graph.baseline_material_entries", return_value=entries):
            build(self.g, baseline_only=True)
        saved = self.g.get("course:topclass-v0.4:C001")["payload"]
        self.assertEqual(saved["discovery_academic_areas"], [facet])
        self.assertEqual(saved["model_classification"], entry["model_classification"])
        self.assertEqual(saved["course_id"], "C001")
        edges = self.g.db.execute("SELECT dst,status FROM edges WHERE src=? AND relation='area-candidate'",
                                 ("course:topclass-v0.4:C001",)).fetchall()
        self.assertEqual([(row[0], row[1]) for row in edges], [("area:computing-data-information", "candidate")])

    def test_real_brown_inventory_and_material_links(self):
        import lzma
        from course_map import load_course_map
        from education_graph import ROOT
        root=ROOT/"data"/"expansion"
        rows=load_course_map(root,[("brown-cab-2026-27","classified-brown-2026-27")],include_materials=False)
        materials=json.loads(lzma.decompress((root/"brown-cab-2026-27"/"brown-materials.json.xz").read_bytes()))["materials"]
        import_curriculum(self.g,rows,materials,"Brown-test-subset")
        self.assertEqual(self.g.stats()["nodes"]["course"],len(rows))
        self.assertGreater(self.g.stats()["nodes"]["assignment"],1000)
        all_keys={r["course_key"] for r in rows}
        self.assertTrue({e["course_key"] for e in materials}<=all_keys)
        self.assertTrue(education_plan(self.g,{"specialties":["computer science"]})["courses"])

    def test_build_refuses_overlay(self):
        self.curriculum()
        with self.assertRaisesRegex(ValueError,"fresh"):build(self.g,baseline_only=True)

    def test_candidate_plan_preserves_optional_and_gap(self):
        self.curriculum();p=education_plan(self.g,{"specialties":["robotics control"]})
        self.assertEqual(len(p["courses"]),1)
        self.assertEqual(p["materials_to_supply"][0]["assignments"][0]["evidence"]["assignment_role"],"optional")
        self.assertTrue(p["gaps"])
        self.assertIn("best university/course",p["not_claimed"])

    def test_filters_and_missing_specialties(self):
        self.curriculum()
        p=education_plan(self.g,{"specialties":["robotics"],"institutions":["Other"]})
        self.assertFalse(p["courses"]);self.assertTrue(p["gaps"])
        with self.assertRaises(ValueError):education_plan(self.g,{"specialties":[]})

    def test_no_textbook_not_promoted_to_resource(self):
        import_curriculum(self.g,[],[{"course_key":"a","status":"explicit-no-textbook-stated",
            "materials":[{"resource_type":"no textbook statement","title":"No textbook is required"}]}],"test")
        self.assertNotIn("resource-candidate",self.g.stats()["nodes"])

    def test_compound_list_kept_as_unidentified_evidence(self):
        import_curriculum(self.g,[],[{"course_key":"a","status":"ambiguous",
            "materials":[{"title":"Book A; Book B","resource_type":"unparsed materials block","recurrence_eligible":False}]}],"test")
        self.assertEqual(self.g.stats()["nodes"]["assignment"],1)
        self.assertNotIn("resource-candidate",self.g.stats()["nodes"])

    def test_conflicting_bibliography_remains_on_assignments(self):
        entries=[]
        for i,title in enumerate(["Book A","Conflicting Book B"]):
            entries.append({"course_key":str(i),"status":"found","materials":[{
                "title":title,"isbn":"9780131103627","isbn_validation":"checksum valid","resource_type":"book"}]})
        import_curriculum(self.g,[],entries,"test")
        self.assertEqual(self.g.stats()["nodes"]["assignment"],2)
        self.assertEqual(self.g.stats()["nodes"]["resource-candidate"],1)

    def test_import_idempotent(self):
        self.curriculum();before=self.g.stats();self.curriculum();self.assertEqual(before,self.g.stats())

    def test_source_registration_resumes(self):
        sid=self.source();self.assertEqual(sid,self.source());self.assertEqual(len(regions(self.g,sid)),1)

    def test_offset_chunks_cover_every_character(self):
        p=self.folder/"long.txt";p.write_text("a"*13001)
        sid=register(self.g,p,self.folder/"private","Long","1")
        rows=regions(self.g,sid)
        self.assertEqual("".join(r["payload"]["text"] for r in rows),"a"*13001)
        self.assertEqual(rows[1]["payload"]["offset_start"],6000)
        self.assertEqual(len(rows[1]["payload"]["context_before"]),600)

    def test_fabricated_anchor_rejected_without_writes(self):
        sid=self.source();r=self.result(sid);r["records"][0]["anchors"][0]["quote"]="Invented fact"
        with self.assertRaisesRegex(ValueError,"quote"):apply_result(self.g,r)
        self.assertFalse(records(self.g,sid))

    def test_stale_result_rejected(self):
        sid=self.source();r=self.result(sid);apply_result(self.g,r)
        with self.assertRaisesRegex(ValueError,"stale"):apply_result(self.g,r)

    def test_refinement_needs_mapping(self):
        sid=self.source()
        with self.assertRaisesRegex(ValueError,"Map every"):export_jobs(self.g,sid,"refine",self.folder/"r.jsonl")

    def test_map_refine_review_package(self):
        sid=self.source();apply_result(self.g,self.result(sid));apply_result(self.g,self.result(sid,"refine"))
        recs=records(self.g,sid)
        current=next(r for r in recs if r["payload"]["phase"]=="refine")
        self.assertTrue(any(r["payload"]["review_state"]=="superseded" for r in recs))
        with self.assertRaisesRegex(ValueError,"reviewed"):package(self.g,[sid],self.folder/"p.json")
        review(self.g,[current["id"]],"fixture-reviewer")
        result=package(self.g,[sid],self.folder/"p.json")
        self.assertEqual(result["reviewed_records"],1)
        self.assertFalse(coverage(self.g,sid)["understanding_complete"])
        self.assertIn("original_path",json.loads((self.folder/"p.json").read_text())["sources"][0]["payload"])

    def test_no_candidate_requires_reason(self):
        sid=self.source();r=self.result(sid);r["records"]=[];r["notes"]=""
        with self.assertRaisesRegex(ValueError,"reason"):apply_result(self.g,r)

    def test_blocked_region_preserves_gap(self):
        sid=self.source();r=self.result(sid);r["records"]=[];r["inspection"]="blocked";r["notes"]="Unreadable fixture"
        apply_result(self.g,r);self.assertTrue(coverage(self.g,sid)["gaps"])

    def test_first_pass_cannot_be_approved(self):
        sid=self.source();apply_result(self.g,self.result(sid))
        with self.assertRaisesRegex(ValueError,"refined"):review(self.g,[records(self.g,sid)[0]["id"]],"reviewer")

    def test_pdf_requires_visual_inspection(self):
        import fitz
        p=self.folder/"test.pdf"
        with fitz.open() as d:
            page=d.new_page();page.insert_text((72,72),"Calibration requires a known reference.")
            d.save(p)
        sid=register(self.g,p,self.folder/"private","Synthetic PDF","1")
        r=self.result(sid)
        with self.assertRaisesRegex(ValueError,"image"):apply_result(self.g,r)
        r["visual_inspected"]=True;apply_result(self.g,r)
        self.assertEqual(len(representation(regions(self.g,sid)[0])),2)

    def test_changed_source_separate_version(self):
        sid=self.source();p=self.folder/"source.md";p.write_text("Changed source")
        new=register(self.g,p,self.folder/"private","Synthetic calibration","test-v1")
        self.assertNotEqual(sid,new);self.assertEqual(self.g.stats()["nodes"]["source"],2)

    def test_forget_source_removes_knowledge_search_and_vectors(self):
        sid=self.source();apply_result(self.g,self.result(sid))
        with self.g.db:self.g.put_vector(regions(self.g,sid)[0]["id"],"space",[1,0])
        forget_source(self.g,sid)
        self.assertFalse(self.g.search("calibration",("knowledge","region")))
        self.assertFalse(self.g.stats()["vector_spaces"])

    def test_semantic_links_need_reviewed_endpoints(self):
        sid=self.source();apply_result(self.g,self.result(sid));kid=records(self.g,sid)[0]["id"]
        with self.assertRaisesRegex(ValueError,"reviewed"):link_knowledge(self.g,kid,"explains",kid,"reviewer","evidence")

    def test_vector_model_spaces_isolated_and_invalidated(self):
        self.curriculum();cid="course:school:robotics"
        with self.g.db:self.g.put_vector(cid,"model-A",[1,0])
        self.assertEqual(len(self.g.semantic([1,0],"model-A")),1)
        self.assertFalse(self.g.semantic([1,0],"model-B"))
        with self.g.db:self.g.node(cid,"course","Changed",{"title":"Changed"})
        self.assertFalse(self.g.semantic([1,0],"model-A"))

    def test_new_nodes_fit_bounded_database_work(self):
        steps = [0]

        def enforce_budget():
            steps[0] += 1000
            return steps[0] > 1000000

        with self.g.db:
            self.g.db.set_progress_handler(enforce_budget, 1000)
            try:
                for index in range(1500):
                    self.g.node(f"course:test:{index}", "course", f"Course {index}", {"index": index})
            finally:
                self.g.db.set_progress_handler(None, 0)
        self.assertEqual(self.g.stats()["nodes"]["course"], 1500)

    def test_updated_nodes_replace_search_content(self):
        with self.g.db:
            self.g.node("course:test", "course", "Calibration", {"topic": "calibration"})
        self.assertEqual(len(self.g.search("calibration", ("course",))), 1)
        with self.g.db:
            self.g.node("course:test", "course", "Robotics", {"topic": "robotics"})
        self.assertFalse(self.g.search("calibration", ("course",)))
        self.assertEqual(len(self.g.search("robotics", ("course",))), 1)

    def test_vector_shape_and_nonfinite_rejected(self):
        self.curriculum();cid="course:school:robotics"
        with self.assertRaises(ValueError):self.g.put_vector(cid,"space",[float("nan")])
        with self.assertRaises(ValueError):self.g.put_vector(cid,"space",[0,0])
        with self.g.db:self.g.put_vector(cid,"space",[1,0])
        with self.assertRaises(ValueError):self.g.semantic([1,0,0],"space")

    def test_embedding_index_resume_and_budget(self):
        self.curriculum();calls=[]
        def transport(payload):
            calls.append(payload);return {"embedding":{"values":[1]+[0]*767}}
        provider=GeminiEmbeddings(self.g,max_requests=1,daily_cap=3,transport=transport)
        first=index(self.g,provider,("course",));self.assertEqual(first["indexed"],1)
        second=index(self.g,provider,("course",));self.assertEqual(second["indexed"],0)
        self.assertEqual(len(calls),1)
        self.assertNotIn("taskType",calls[0])
        with self.assertRaisesRegex(ValueError,"per-run"):provider.query("robotics")
        self.assertEqual(provider.usage()["provider_remaining"],"unknown")

    def test_failed_embedding_counts_attempt_without_vector(self):
        self.curriculum()
        def transport(payload):raise ValueError("simulated 429")
        p=GeminiEmbeddings(self.g,max_requests=2,daily_cap=1,transport=transport)
        with self.assertRaises(ValueError):index(self.g,p,("course",))
        self.assertFalse(self.g.stats()["vector_spaces"])
        with self.assertRaisesRegex(ValueError,"UTC-day"):p.query("robotics")

    def test_embedding_2_aggregates_only_one_node_per_request(self):
        self.curriculum();requests=[]
        p=GeminiEmbeddings(self.g,max_requests=10,transport=lambda data:
            requests.append(data) or {"embedding":{"values":[1]+[0]*767}})
        result=index(self.g,p,("course","assignment"))
        self.assertEqual(len(requests),result["indexed"])
        self.assertTrue(all(len(r["content"]["parts"])==1 for r in requests))


if __name__=="__main__":unittest.main()
