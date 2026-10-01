import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph
from source_education import coverage, forget_source, register


@unittest.skipUnless(importlib.util.find_spec("pageindex"), "Optional PageIndex SDK not installed")
class PageIndexSDKTests(unittest.TestCase):
    def test_real_local_sdk_parse_tree_and_original_page_without_network(self):
        import fitz
        from pageindex import PageIndexLocalClient
        from pageindex.local_api import LocalAPI
        from pageindex_education import document_tree, index_source, read_node

        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            pdf = folder / "synthetic.pdf"
            with fitz.open() as document:
                for number in range(2):
                    page = document.new_page()
                    page.insert_text((72, 72), f"Original fixture page {number + 1}")
                document.save(pdf)
            graph = Graph(folder / "education.db")
            try:
                source_id = register(graph, pdf, folder / "sources", "Synthetic fixture", "test")
                before = coverage(graph, source_id)
                indexed = ([{"node_id": "0001", "title": "Fixture section",
                             "start_index": 1, "end_index": 2,
                             "summary": "Generated fixture summary"}], "Fixture description")
                with patch.dict("os.environ", {"PAGEINDEX_API_KEY": "must-not-select-cloud"}), \
                     patch("socket.socket.connect", side_effect=AssertionError("Network disabled")), \
                     patch.object(LocalAPI, "_index_flash", return_value=indexed) as model_step:
                    result = index_source(graph, source_id, folder / "sdk", "fixture-model",
                                          output_path=folder / "artifact.json", allow_model_calls=True,
                                          client_factory=PageIndexLocalClient)
                model_step.assert_called_once()
                tree = document_tree(graph, result["tree_id"])
                self.assertIn("0001", str(tree))
                page = read_node(graph, result["tree_id"], "0001")
                self.assertIn("Original fixture page 1", str(page))
                self.assertNotIn("Original fixture page 2", str(page))
                self.assertTrue(page["end_unknown"])
                self.assertEqual(coverage(graph, source_id), before)
                with graph.db:
                    graph.put_vector(result["tree_id"], "fixture-space", [1, 0])
                forgotten = forget_source(graph, source_id)
                self.assertEqual(forgotten["removed_nodes"], 4)
                self.assertFalse(graph.search("fixture", ("document-tree",)))
                self.assertFalse(graph.stats()["vector_spaces"])
                self.assertTrue((folder / "artifact.json").exists())
                self.assertTrue((folder / "sdk" / "docs").exists())
            finally:
                graph.close()


if __name__ == "__main__":
    unittest.main()
