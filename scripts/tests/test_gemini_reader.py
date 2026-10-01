import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from education_graph import Graph
from gemini_reader import GeminiReader, read_source, process_source
from source_education import apply_result, export_jobs, records, register, regions


class FakeRuntime:
    def __init__(self, path, answer):
        self.path = path
        self.answer = answer
        self.calls = []

    def request(self, provider, model, operation, payload, **options):
        self.calls.append((provider, model, operation, payload, options))
        answer = self.answer(payload) if callable(self.answer) else self.answer
        return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(answer)}]}}]}


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.graph = Graph(self.folder / "graph.db")

    def tearDown(self):
        self.graph.close()
        self.temp.cleanup()

    def source(self, text="Calibration requires a known reference."):
        path = self.folder / "source.txt"
        path.write_text(text, encoding="utf-8")
        return register(self.graph, path, self.folder / "sources", "Synthetic source", "test-v1")

    def answer(self, payload):
        prompt = payload["contents"][0]["parts"][0]["text"]
        job = json.loads(prompt.split("READING_JOB_JSON\n", 1)[1])
        result = dict(job["response_contract"])
        result.update(inspection="inspected", notes="Inspected original fixture", visual_inspected=bool(job["region"]["payload"].get("visual_review_required")))
        result["records"] = [{"title": "Reference constraint", "kind": "reference-dependent-boundary",
            "content": "Calibration requires a known reference.", "conditions": ["Known reference"],
            "exceptions": [], "warnings": [], "topics": ["calibration"], "uncertainty": "",
            "anchors": [{"region_id": result["region_id"], "quote": "Calibration requires a known reference.", "bbox": None}]}]
        return result

    def test_structured_response_request_and_local_validation(self):
        runtime = FakeRuntime(self.folder / "runtime.db", {"label": "original"})
        reader = GeminiReader(runtime, "models/user-selected-reader")
        schema = {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"], "additionalProperties": False}
        self.assertEqual(reader.generate_structured("Read evidence", schema), {"label": "original"})
        call = runtime.calls[0]
        self.assertEqual(call[:3], ("google", "user-selected-reader", "generateContent"))
        self.assertEqual(call[3]["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(call[3]["generationConfig"]["responseJsonSchema"], schema)
        runtime.answer = {"label": 42}
        with self.assertRaisesRegex(ValueError, "schema"):
            reader.generate_structured("Read evidence", schema)

    def test_model_and_schema_configuration_rejected_before_calls(self):
        runtime = FakeRuntime(self.folder / "runtime.db", {})
        for model in ("", "a/b/c", "https://untrusted.example/model", "gemini-embedding-2"):
            with self.assertRaises(ValueError):
                GeminiReader(runtime, model)
        with self.assertRaises(ValueError):
            GeminiReader(runtime, "reader").generate_structured("Read", {"type": "object", "properties": {"x": {"$ref": "external"}}})
        self.assertFalse(runtime.calls)

    def test_long_multibyte_input_kept_complete_or_rejected(self):
        runtime = FakeRuntime(self.folder / "runtime.db", {})
        prompt = "設計" * 5000 + "END_OF_SOURCE"
        reader = GeminiReader(runtime, "reader", max_input_bytes=100000)
        reader.generate(prompt, {"type": "object"})
        self.assertEqual(runtime.calls[0][3]["contents"][0]["parts"][0]["text"], prompt)
        reader = GeminiReader(runtime, "reader", max_input_bytes=100)
        with self.assertRaisesRegex(ValueError, "limit"):
            reader.generate(prompt, {"type": "object"})
        self.assertEqual(len(runtime.calls), 1)

    def test_truncated_or_blocked_responses_not_imported(self):
        runtime = FakeRuntime(self.folder / "runtime.db", {})
        reader = GeminiReader(runtime, "reader")
        for raw in ({"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "{}"}]}}]},
                    {"promptFeedback": {"blockReason": "SAFETY"}}):
            runtime.request = lambda *args, **kwargs: raw
            with self.assertRaises(ValueError):
                reader.generate("Read", {"type": "object"})

    def test_worker_map_refine_resume_never_auto_reviews(self):
        sid = self.source()
        runtime = FakeRuntime(self.folder / "runtime.db", self.answer)
        reader = GeminiReader(runtime, "reader")
        mapped = read_source(self.graph, sid, reader, "map")
        self.assertEqual(mapped["processed_regions"], 1)
        read_source(self.graph, sid, reader, "map")
        self.assertEqual(len(runtime.calls), 1)
        refined = read_source(self.graph, sid, reader, "refine")
        self.assertEqual(refined["processed_regions"], 1)
        current = [r for r in records(self.graph, sid) if r["payload"]["review_state"] == "candidate"]
        self.assertEqual(len(current), 1)
        self.assertEqual(current[0]["payload"]["kind"], "reference-dependent-boundary")
        self.assertEqual(current[0]["payload"]["reader_model"], "reader")
        self.assertFalse(any(r["payload"]["review_state"] == "reviewed" for r in records(self.graph, sid)))

    def test_worker_sends_page_image_and_guards_image_capability(self):
        import fitz
        path = self.folder / "source.pdf"
        with fitz.open() as document:
            page = document.new_page(width=200, height=300)
            page.insert_text((10, 30), "Calibration requires a known reference.", fontsize=7)
            document.save(path)
        sid = register(self.graph, path, self.folder / "sources", "Visual source", "test")
        runtime = FakeRuntime(self.folder / "runtime.db", self.answer)
        blocked = read_source(self.graph, sid, GeminiReader(runtime, "text-only", supports_images=False), "map")
        self.assertEqual(blocked["failed_regions"], 1)
        self.assertFalse(runtime.calls)
        done = read_source(self.graph, sid, GeminiReader(runtime, "visual-reader"), "map")
        self.assertEqual(done["processed_regions"], 1)
        image = runtime.calls[0][3]["contents"][0]["parts"][1]["inlineData"]
        self.assertEqual(image["mimeType"], "image/png")
        self.assertTrue(base64.b64decode(image["data"]).startswith(b"\x89PNG"))

    def test_worker_invalid_anchor_is_failed_without_publication(self):
        sid = self.source()
        def invented(payload):
            result = self.answer(payload)
            result["records"][0]["anchors"][0]["quote"] = "An invented passage."
            return result
        runtime = FakeRuntime(self.folder / "runtime.db", invented)
        result = read_source(self.graph, sid, GeminiReader(runtime, "reader"), "map")
        self.assertEqual(result["failed_regions"], 1)
        self.assertFalse(records(self.graph, sid))
        self.assertEqual(regions(self.graph, sid)[0]["payload"]["map_state"], "unread")

    def test_visual_box_outside_real_page_rejected_even_with_quote(self):
        import fitz
        path = self.folder / "box.pdf"
        with fitz.open() as document:
            page = document.new_page(width=200, height=300)
            page.insert_text((10, 30), "Calibration requires a known reference.", fontsize=7)
            document.save(path)
        sid = register(self.graph, path, self.folder / "sources", "Visual", "1")
        jobs = self.folder / "jobs.jsonl"
        export_jobs(self.graph, sid, "map", jobs)
        result = json.loads(jobs.read_text())["response_contract"]
        result.update(inspection="inspected", visual_inspected=True, notes="Read")
        result["records"] = [{"title": "Figure", "kind": "diagram", "content": "A figure.",
            "anchors": [{"region_id": result["region_id"], "quote": "Calibration requires a known reference.", "bbox": [0, 0, 201, 299]}]}]
        with self.assertRaisesRegex(ValueError, "bounds"):
            apply_result(self.graph, result)
        self.assertFalse(records(self.graph, sid))

    def test_source_change_rejected_before_provider_call(self):
        sid = self.source()
        original = Path(self.graph.get(sid)["payload"]["original_path"])
        original.write_text("Changed retained source")
        runtime = FakeRuntime(self.folder / "runtime.db", self.answer)
        with self.assertRaisesRegex(ValueError, "hash"):
            read_source(self.graph, sid, GeminiReader(runtime, "reader"), "map")
        self.assertFalse(runtime.calls)

    def test_one_command_pipeline_routes_jev_without_auto_approval(self):
        from jev_education import JevEducation
        from gemini_education import GeminiEmbeddings
        from provider_runtime import ProviderRuntime

        sid = self.source()
        other = self.folder / "other.txt"
        other.write_text("Other unrelated book")
        other_sid = register(self.graph, other, self.folder / "sources", "Other source", "test")
        reading_runtime = FakeRuntime(self.folder / "runtime.db", self.answer)
        calls = []
        def transport(provider, model, operation, payload):
            calls.append(payload)
            self.assertEqual(payload["state"]["original_text"], "Calibration requires a known reference.")
            return {"model": "jev-1.13.0", "answers": {"support": {"type": "choice", "choice": "supported", "confidence": .9,
                "probabilities": {"supported": .9, "unsupported": .03, "conflict": .03, "unknown": .04}}},
                "usage": {"input_tokens": 100, "output_tokens": 0}}
        profile = {"provider": "typesafe", "project_id": "synthetic", "account_mode": "paid", "enabled": True,
            "rpm": 100, "tpm": 100000, "rpd": 100}
        jev = JevEducation(ProviderRuntime(self.folder / "runtime.db", profile, transport=transport))
        embedder = GeminiEmbeddings(self.graph, transport=lambda payload: {"embedding": {"values": [1.] * 768}})
        result = process_source(self.graph, sid, GeminiReader(reading_runtime, "reader"), embedder=embedder, jev=jev)
        self.assertEqual(result["map"]["processed_regions"], 1)
        self.assertEqual(result["refine"]["processed_regions"], 1)
        self.assertEqual(result["support_routing"]["processed_records"], 1)
        self.assertEqual(result["embedding"]["complete_nodes"], 1)
        self.assertFalse(self.graph.db.execute("SELECT 1 FROM vectors WHERE node_id=?", (regions(self.graph, other_sid)[0]["id"],)).fetchone())
        self.assertEqual(len(calls), 1)
        result = process_source(self.graph, sid, GeminiReader(reading_runtime, "reader"), jev=jev)
        self.assertEqual(result["support_routing"]["skipped_records"], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(regions(self.graph, other_sid)[0]["payload"]["map_state"], "unread")
        current = next(record for record in records(self.graph, sid) if record["payload"]["phase"] == "refine")
        self.assertEqual(current["payload"]["review_state"], "candidate")
        self.assertEqual(current["payload"]["support_routing"]["answers"]["support"]["choice"], "supported")


if __name__ == "__main__":
    unittest.main()
