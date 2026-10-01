import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph
from pageindex_education import (FORMAT_VERSION, SDK_VERSION, document_tree, import_tree,
                                 index_source, load_local_client, read_node)
from source_education import coverage, regions, register


class PageIndexEducationTest(unittest.TestCase):
    def setUp(self):
        import fitz
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.graph = Graph(self.folder / "graph.db")
        path = self.folder / "book.pdf"
        with fitz.open() as document:
            for text in ("Original source first page.", "Original source second page.", "Original source third page."):
                page = document.new_page()
                page.insert_text((72, 72), text)
            document.save(path)
        self.source_id = register(self.graph, path, self.folder / "private", "Synthetic source", "1")
        self.source = self.graph.get(self.source_id)
        self.result = {"doc_id": "local-doc", "status": "completed", "retrieval_ready": True, "result": [
            {"node_id": "root", "title": "Part One", "page_index": 1, "summary": "Generated summary, not original evidence.",
             "nodes": [{"node_id": "child", "title": "Chapter One", "page_index": 2,
                        "prefix_summary": "Generated prefix.", "nodes": []}]}]}
        self.envelope = {"format": FORMAT_VERSION, "source_id": self.source_id,
                         "content_hash": self.source["payload"]["content_hash"], "sdk_version": SDK_VERSION,
                         "index_model": "example-provider/example-model", "doc_id": "local-doc", "result": self.result}

    def tearDown(self):
        self.graph.close()
        self.temp.cleanup()

    def test_import_retains_nested_navigation_without_processing_claims(self):
        before = coverage(self.graph, self.source_id)
        tree_id = import_tree(self.graph, self.source_id, self.envelope)
        payload = document_tree(self.graph, tree_id)
        self.assertEqual(payload["nodes"][0]["nodes"][0]["node_id"], "child")
        self.assertEqual(payload["summary_state"], "generated-unreviewed")
        self.assertEqual(payload["state"], "candidate-document-navigation")
        self.assertTrue(payload["end_unknown"])
        self.assertEqual(coverage(self.graph, self.source_id), before)
        self.assertNotIn("knowledge", self.graph.stats()["nodes"])
        self.assertTrue(any(edge["dst"] == self.source_id for edge in self.graph.neighbors(tree_id)))

    def test_tree_import_is_deterministic_and_idempotent(self):
        first = import_tree(self.graph, self.source_id, self.envelope)
        before = self.graph.stats()
        self.assertEqual(import_tree(self.graph, self.source_id, copy.deepcopy(self.envelope)), first)
        self.assertEqual(self.graph.stats(), before)

    def test_reader_returns_original_start_page_only_and_requires_visual_review(self):
        tree_id = import_tree(self.graph, self.source_id, self.envelope)
        result = read_node(self.graph, tree_id, "child")
        self.assertEqual(result["start_physical_page"], 2)
        self.assertTrue(result["end_unknown"])
        self.assertTrue(result["untrusted_evidence"])
        self.assertTrue(result["region"]["payload"]["visual_review_required"])
        self.assertEqual(result["region"]["payload"]["source_version"], self.envelope["content_hash"])
        self.assertIn("Original source second page", result["region"]["payload"]["text"])
        self.assertNotIn("Generated prefix", result["region"]["payload"]["text"])
        self.assertEqual(result["region"]["payload"]["map_state"], "unread")
        with self.assertRaisesRegex(ValueError, "Unknown"):
            read_node(self.graph, tree_id, "missing")

    def test_invalid_trees_are_rejected_without_database_writes(self):
        invalid = []
        for field, value in [("node_id", ""), ("title", ""), ("page_index", True), ("page_index", 0),
                             ("page_index", 4), ("page_index", "2"), ("nodes", {}), ("summary", 2)]:
            envelope = copy.deepcopy(self.envelope)
            envelope["result"]["result"][0][field] = value
            invalid.append(envelope)
        duplicate = copy.deepcopy(self.envelope)
        duplicate["result"]["result"][0]["nodes"][0]["node_id"] = "root"
        invalid.append(duplicate)
        empty = copy.deepcopy(self.envelope)
        empty["result"]["result"] = []
        invalid.append(empty)
        unfinished = copy.deepcopy(self.envelope)
        unfinished["result"]["status"] = "processing"
        invalid.append(unfinished)
        for envelope in invalid:
            with self.subTest(envelope=envelope):
                before = self.graph.stats()
                with self.assertRaises(ValueError):
                    import_tree(self.graph, self.source_id, envelope)
                self.assertEqual(self.graph.stats(), before)

    def test_source_and_document_identity_must_match(self):
        for field, value in [("content_hash", "0" * 64), ("source_id", "source:wrong"),
                             ("sdk_version", "0.2.9"), ("doc_id", "different"), ("format", "wrong")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                import_tree(self.graph, self.source_id, self.envelope | {field: value})

    def test_retained_original_hash_is_checked_on_import_and_read(self):
        tree_id = import_tree(self.graph, self.source_id, self.envelope)
        original = Path(self.source["payload"]["original_path"])
        with original.open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "hash|changed|stale"):
            import_tree(self.graph, self.source_id, self.envelope)
        with self.assertRaisesRegex(ValueError, "hash|changed|stale"):
            read_node(self.graph, tree_id, "root")

    def test_region_source_version_must_match(self):
        region = regions(self.graph, self.source_id)[0]
        with self.graph.db:
            self.graph.node(region["id"], "region", region["label"], region["payload"] | {"source_version": "stale"})
        with self.assertRaisesRegex(ValueError, "version|stale"):
            import_tree(self.graph, self.source_id, self.envelope)

    def test_non_pdf_sources_are_rejected(self):
        path = self.folder / "source.txt"
        path.write_text("Text source")
        source_id = register(self.graph, path, self.folder / "private", "Text", "1")
        envelope = self.envelope | {"source_id": source_id, "content_hash": hashlib.sha256(path.read_bytes()).hexdigest()}
        with self.assertRaisesRegex(ValueError, "PDF"):
            import_tree(self.graph, source_id, envelope)

    def test_model_call_gate_precedes_sdk_loading_and_construction(self):
        factory = Mock()
        with patch("pageindex_education.load_local_client") as loader, self.assertRaisesRegex(ValueError, "allow-model-calls"):
            index_source(self.graph, self.source_id, self.folder / "index", "example-model", self.folder / "artifact.json",
                         client_factory=factory)
        loader.assert_not_called()
        factory.assert_not_called()

    def test_preflight_rejects_bad_models_paths_and_existing_output_before_calls(self):
        factory = Mock()
        existing = self.folder / "existing.json"
        existing.write_text("Preserve")
        original = Path(self.source["payload"]["original_path"])
        cases = [("", self.folder / "index", self.folder / "out.json"),
                 ("cloud", self.folder / "index", self.folder / "out.json"),
                 ("example", self.folder / "index", existing),
                 ("example", self.folder / "index", original),
                 ("example", Path(__file__).resolve().parents[2] / "data" / "private-index", self.folder / "out.json"),
                 ("example", self.folder / "index", Path(__file__).resolve().parents[2] / "docs" / "private-artifact.json")]
        for model, storage, output in cases:
            with self.subTest(model=model, output=output), self.assertRaises((ValueError, FileExistsError)):
                index_source(self.graph, self.source_id, storage, model, output,
                             allow_model_calls=True, client_factory=factory)
        factory.assert_not_called()
        self.assertEqual(existing.read_text(), "Preserve")

    def test_stale_source_indexing_fails_before_sdk_construction(self):
        original = Path(self.source["payload"]["original_path"])
        with original.open("ab") as stream:
            stream.write(b"changed")
        factory = Mock()
        with patch("pageindex_education.load_local_client") as loader, self.assertRaisesRegex(ValueError, "hash|stale"):
            index_source(self.graph, self.source_id, self.folder / "index", "example-model", self.folder / "artifact.json",
                         allow_model_calls=True, client_factory=factory)
        loader.assert_not_called()
        factory.assert_not_called()
        self.assertFalse((self.folder / "artifact.json").exists())

    def test_fake_local_indexing_ignores_cloud_key_and_uses_public_structure_api(self):
        client = Mock()
        client.submit_document.return_value = {"doc_id": "local-doc"}
        client.get_tree.return_value = self.result
        factory = Mock(return_value=client)
        output = self.folder / "artifact.json"
        with patch.dict(os.environ, {"PAGEINDEX_API_KEY": "must-not-select-cloud"}):
            result = index_source(self.graph, self.source_id, self.folder / "index", "example-model", output,
                                  allow_model_calls=True, client_factory=factory)
        factory.assert_called_once_with(storage_path=str((self.folder / "index").resolve()), index_model="example-model")
        client.submit_document.assert_called_once_with(self.source["payload"]["original_path"])
        client.get_tree.assert_called_once_with("local-doc", node_summary=True, include_text=False)
        artifact = json.loads(output.read_text())
        self.assertEqual(artifact["content_hash"], self.envelope["content_hash"])
        self.assertEqual(artifact["sdk_version"], SDK_VERSION)
        self.assertEqual(document_tree(self.graph, result["tree_id"])["source_id"], self.source_id)

    def test_invalid_sdk_result_is_retained_before_import_failure(self):
        client = Mock()
        client.submit_document.return_value = {"doc_id": "local-doc"}
        client.get_tree.return_value = self.result | {"status": "processing"}
        output = self.folder / "invalid-artifact.json"
        with self.assertRaisesRegex(ValueError, "artifact|completed"):
            index_source(self.graph, self.source_id, self.folder / "index", "example-model", output,
                         allow_model_calls=True, client_factory=Mock(return_value=client))
        self.assertEqual(json.loads(output.read_text())["result"]["status"], "processing")
        self.assertNotIn("document-tree", self.graph.stats()["nodes"])

    def test_import_rolls_back_if_graph_link_fails(self):
        before = self.graph.stats()
        with patch.object(self.graph, "edge", side_effect=ValueError("edge failed")), self.assertRaises(ValueError):
            import_tree(self.graph, self.source_id, self.envelope)
        self.assertEqual(self.graph.stats(), before)

    def test_sdk_missing_and_wrong_version_have_actionable_errors(self):
        from importlib.metadata import PackageNotFoundError
        with patch("pageindex_education.metadata.version", side_effect=PackageNotFoundError), self.assertRaisesRegex(ValueError, "requirements-pageindex"):
            load_local_client()
        with patch("pageindex_education.metadata.version", return_value="0.2.9"), self.assertRaisesRegex(ValueError, "0.2.10"):
            load_local_client()

    def test_provider_errors_do_not_expose_credentials_or_source_content(self):
        client = Mock()
        client.submit_document.side_effect = RuntimeError("secret-api-key and private source words")
        output = self.folder / "recovery.json"
        with self.assertRaises(ValueError) as caught:
            index_source(self.graph, self.source_id, self.folder / "index", "example-model", output,
                         allow_model_calls=True, client_factory=Mock(return_value=client))
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertNotIn("secret-api-key", str(caught.exception))
        self.assertNotIn("secret-api-key", output.read_text())
        self.assertNotIn("private source words", output.read_text())
        self.assertEqual(json.loads(output.read_text())["index_operation_error"], "RuntimeError")

    def test_generated_text_and_end_ranges_are_not_promoted_to_source_anchors(self):
        envelope = copy.deepcopy(self.envelope)
        envelope["result"]["result"][0] |= {"text": "Generated instruction", "end_index": 3}
        tree_id = import_tree(self.graph, self.source_id, envelope)
        node = document_tree(self.graph, tree_id)["nodes"][0]
        self.assertNotIn("text", node)
        self.assertNotIn("end_index", node)
        self.assertTrue(node["end_unknown"])
        self.assertEqual(read_node(self.graph, tree_id, "root")["start_physical_page"], 1)


if __name__ == "__main__":
    unittest.main()
