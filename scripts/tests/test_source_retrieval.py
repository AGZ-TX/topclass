import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph
from source_education import register, regions, forget_source
from source_retrieval import read_region, search_sources, navigation, check_work


class SourceRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.graph = Graph(self.folder / "graph.db")
        self.text = "Known reference required. " + "x" * 6000 + "\nOriginal final constraint: validate accuracy."
        path = self.folder / "source.txt"
        path.write_text(self.text)
        self.sid = register(self.graph, path, self.folder / "sources", "Original teaching", "second")

    def tearDown(self):
        self.graph.close()
        self.temp.cleanup()

    def test_original_text_and_neighbor_context_returned_with_provenance(self):
        row = regions(self.graph, self.sid)[1]
        result = read_region(self.graph, row["id"], quote="validate accuracy.")
        self.assertEqual(result["text"], row["payload"]["text"])
        self.assertEqual(result["edition"], "second")
        self.assertEqual(result["source_hash"], self.graph.get(self.sid)["payload"]["content_hash"])
        self.assertEqual(result["neighbors"][0]["text"], regions(self.graph, self.sid)[0]["payload"]["text"])
        self.assertTrue(result["untrusted_evidence"])
        self.assertNotIn("summary", result)
        self.assertEqual(result["quote"], "validate accuracy.")

    def test_searches_original_tail_and_source_filter(self):
        results = search_sources(self.graph, "accuracy", source_ids=[self.sid])
        self.assertEqual(len(results["results"]), 1)
        self.assertIn("Original final constraint", results["results"][0]["text"])
        self.assertEqual(search_sources(self.graph, "accuracy", source_ids=[])["results"], [])

    def test_modified_original_and_fabricated_quote_rejected(self):
        row = regions(self.graph, self.sid)[0]
        with self.assertRaisesRegex(ValueError, "quote"):
            read_region(self.graph, row["id"], quote="invented quotation")
        Path(self.graph.get(self.sid)["payload"]["original_path"]).write_text("modified")
        with self.assertRaisesRegex(ValueError, "hash"):
            read_region(self.graph, row["id"])

    def test_navigation_excludes_generated_summaries(self):
        import fitz
        from pageindex_education import FORMAT_VERSION, SDK_VERSION, import_tree
        path = self.folder / "navigation.pdf"
        with fitz.open() as document:
            document.new_page()
            document.save(path)
        sid = register(self.graph, path, self.folder / "sources", "Visual source", "1")
        envelope = {"format": FORMAT_VERSION, "source_id": sid, "content_hash": self.graph.get(sid)["payload"]["content_hash"],
            "sdk_version": SDK_VERSION, "index_model": "fixture", "doc_id": "one", "result": {"doc_id": "one", "status": "completed",
            "result": [{"node_id": "a", "title": "Original section", "page_index": 1, "summary": "Never memory", "prefix_summary": "Never context"}]}}
        import_tree(self.graph, sid, envelope)
        result = navigation(self.graph, sid)
        self.assertNotIn("Never memory", json.dumps(result))
        self.assertNotIn("Never context", json.dumps(result))
        self.assertEqual(result["trees"][0]["nodes"][0]["page_index"], 1)

    def test_work_check_returns_evidence_and_honest_unassessed_state_without_model(self):
        result = check_work(self.graph, "I will validate accuracy.", "accuracy", source_ids=[self.sid])
        self.assertEqual(result["status"], "evidence-ready; assessment-required")
        self.assertIn("Original final constraint", result["evidence"]["results"][0]["text"])
        self.assertFalse(result["best_practices_verified"])

    def test_retrieval_unit_resolves_full_original_and_rejects_stale_text(self):
        from gemini_education import retrieval_nodes

        parent = regions(self.graph, self.sid)[0]
        unit = retrieval_nodes(self.graph, parent)[0]
        result = read_region(self.graph, unit["id"])
        self.assertEqual(result["text"], parent["payload"]["text"])
        self.assertEqual(result["matched_unit"]["basis"], "exact original substring")
        with self.graph.db:
            self.graph.node(parent["id"], "region", parent["label"], parent["payload"] | {"text": "Changed region"})
        with self.assertRaisesRegex(ValueError, "outside|stale"):
            read_region(self.graph, unit["id"])

    def test_forgetting_indexed_source_removes_all_derived_text_vectors_and_coverage(self):
        from gemini_education import GeminiEmbeddings, index

        other_path = self.folder / "other.txt"
        other_path.write_text("Unrelated preserved source" * 240)
        other_sid = register(self.graph, other_path, self.folder / "sources", "Keep this source", "1")
        with self.graph.db:
            self.graph.node("course:preserved", "course", "Unrelated course", {"title": "Unrelated course"})
        provider = GeminiEmbeddings(self.graph, max_requests=50, transport=lambda payload: {"embedding": {"values": [1.] * 768}})
        index(self.graph, provider, kinds=("region",))
        source_nodes = [row["id"] for row in self.graph.db.execute("SELECT id FROM nodes WHERE json_extract(payload,'$.source_id')=?", (self.sid,))]
        unit_ids = [row["id"] for row in self.graph.db.execute("SELECT id FROM nodes WHERE kind='retrieval-unit' AND json_extract(payload,'$.source_id')=?", (self.sid,))]
        self.assertTrue(unit_ids)
        other_nodes = [tuple(row) for row in self.graph.db.execute("SELECT id,fingerprint FROM nodes WHERE json_extract(payload,'$.source_id')=?", (other_sid,))]
        other_vectors = [tuple(row) for row in self.graph.db.execute("SELECT node_id,space,vector FROM vectors WHERE node_id IN (SELECT id FROM nodes WHERE json_extract(payload,'$.source_id')=?)", (other_sid,))]
        other_coverage = [tuple(row) for row in self.graph.db.execute("SELECT * FROM embedding_coverage WHERE parent_id IN (SELECT id FROM nodes WHERE json_extract(payload,'$.source_id')=?)", (other_sid,))]
        original = Path(self.graph.get(self.sid)["payload"]["original_path"])
        forgotten = forget_source(self.graph, self.sid)
        self.assertEqual(forgotten["removed_nodes"], len(source_nodes) + 1)
        self.assertFalse(self.graph.db.execute("SELECT 1 FROM nodes WHERE json_extract(payload,'$.source_id')=?", (self.sid,)).fetchone())
        for nid in source_nodes + [self.sid]:
            self.assertFalse(self.graph.db.execute("SELECT 1 FROM vectors WHERE node_id=?", (nid,)).fetchone())
            self.assertFalse(self.graph.db.execute("SELECT 1 FROM search WHERE id=?", (nid,)).fetchone())
            self.assertFalse(self.graph.db.execute("SELECT 1 FROM embedding_coverage WHERE parent_id=?", (nid,)).fetchone())
        self.assertEqual([tuple(row) for row in self.graph.db.execute("SELECT id,fingerprint FROM nodes WHERE json_extract(payload,'$.source_id')=?", (other_sid,))], other_nodes)
        self.assertEqual([tuple(row) for row in self.graph.db.execute("SELECT node_id,space,vector FROM vectors WHERE node_id IN (SELECT id FROM nodes WHERE json_extract(payload,'$.source_id')=?)", (other_sid,))], other_vectors)
        self.assertEqual([tuple(row) for row in self.graph.db.execute("SELECT * FROM embedding_coverage WHERE parent_id IN (SELECT id FROM nodes WHERE json_extract(payload,'$.source_id')=?)", (other_sid,))], other_coverage)
        self.assertEqual(self.graph.get("course:preserved")["label"], "Unrelated course")
        self.assertTrue(original.is_file())


if __name__ == "__main__":
    unittest.main()
