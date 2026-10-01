import copy
import hashlib
import json
import lzma
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reading_enrichment import build, verify
from materials_ledger import material_entry, read_source_rows
from catalog_identity import resolve_institution

SAVED_ROOT = Path(__file__).resolve().parents[2] / "data" / "expansion"
SAVED_FOLDER = SAVED_ROOT / "reading-enrichment-2026-10-01"


class ReadingEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        inventory = self.root / "mit-catalog"
        inventory.mkdir()
        raw = lzma.compress(json.dumps({"institution": "MIT", "courses": [
            {"course_key": "mit:1", "code": "6.001", "title": "Computer Science"}]}).encode())
        (inventory / "courses.json.xz").write_bytes(raw)
        (inventory / "manifest.json").write_text(json.dumps({"files": [{"file": "courses.json.xz",
            "records": 1, "compressed_sha256": hashlib.sha256(raw).hexdigest()}]}))
        (self.root / "catalog-datasets-2026-27.json").write_text(json.dumps({"dataset_pairs": [
            {"inventory": "mit-catalog", "classification_index": "unused"}]}))
        self.folder = self.root / "reading-enrichment-2026-10-01"
        self.folder.mkdir()
        self.evidence = {"format": "topclass-reading-evidence-v1", "checked_on": "2026-10-01", "evidence": [{
            "evidence_id": "mit-1", "institution": "MIT", "source_url": "https://ocw.mit.edu/course/syllabus",
            "source_course_code": "6.001", "source_course_title": "Computer Science", "source_year": "2008",
            "source_kind": "syllabus", "source_course_identity_excerpt": "6.001 Computer Science",
            "evidence_excerpt": "Required reading for the course.", "evidence_location": "Textbooks",
            "matches": [{"inventory": "mit-catalog", "course_key": "mit:1", "code": "6.001", "title": "Computer Science"}],
            "materials": [{"title": "Algorithms", "authors": "Example Author", "edition": "3rd",
                "isbn": "9780262033848", "citation": "Example Author. Algorithms. 3rd edition. ISBN 9780262033848.",
                "assignment_role": "required", "role_evidence": "Required reading"}], "gaps": []}]}
        self.write_evidence()

    def tearDown(self):
        self.temp.cleanup()

    def write_evidence(self):
        (self.folder / "evidence-a.json").write_text(json.dumps(self.evidence))

    def test_build_is_reproducible_and_discovered_by_consolidated_ledger(self):
        first = build(self.root, self.folder)
        self.assertEqual(first["materials_rows"], 1)
        before = (self.folder / "reading-materials.json.xz").read_bytes()
        ledgers = read_source_rows(self.root)
        entry = material_entry({"course_key": "mit:1", "institution": "MIT", "code": "6.001", "title": "Computer Science"}, ledgers["mit:1"])
        self.assertEqual(entry["status"], "found")
        self.assertEqual(entry["materials"][0]["source_year"], "2008")
        self.assertFalse(entry["materials"][0]["current_adoption_verified"])
        self.assertEqual(verify(self.root, self.folder)["materials_rows"], 1)
        with self.assertRaises(FileExistsError):
            build(self.root, self.folder)
        self.assertEqual(build(self.root, self.folder, replace=True), first)
        self.assertEqual((self.folder / "reading-materials.json.xz").read_bytes(), before)

    def test_invalid_target_or_source_fails_without_derived_output(self):
        mutations = [("source_url", "https://mit.edu.evil.example/course"), ("source_url", "http://ocw.mit.edu/course"),
                     ("source_year", "current"), ("evidence_excerpt", "word " * 26)]
        for field, value in mutations:
            original = copy.deepcopy(self.evidence)
            self.evidence["evidence"][0][field] = value
            self.write_evidence()
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                build(self.root, self.folder)
            self.assertFalse((self.folder / "manifest.json").exists())
            self.evidence = original
        for field, value in [("course_key", "unknown"), ("inventory", "../mit-catalog"), ("code", "6.002"), ("title", "Another title")]:
            original = copy.deepcopy(self.evidence)
            self.evidence["evidence"][0]["matches"][0][field] = value
            self.write_evidence()
            with self.subTest(field=field), self.assertRaises(ValueError):
                build(self.root, self.folder)
            self.evidence = original

    def test_unknown_fields_and_explicit_title_variant_remain_visible(self):
        evidence = self.evidence["evidence"][0]
        evidence["source_year"] = "undated"
        evidence["source_course_title"] = "Earlier Computer Science"
        evidence["source_course_identity_excerpt"] = "6.001 Earlier Computer Science"
        evidence["matches"][0] |= {"match_basis": "official-code-with-title-variant", "identity_rationale": "Official code matches; source has an earlier title."}
        evidence["materials"][0] |= {"authors": None, "edition": None, "isbn": None}
        self.write_evidence()
        build(self.root, self.folder)
        material = read_source_rows(self.root)["mit:1"][0]["materials"][0]
        self.assertIsNone(material["edition"])
        self.assertEqual(material["source_course_title"], "Earlier Computer Science")
        self.assertEqual(material["catalog_title"], "Computer Science")
        self.assertIn("undated", material["evidence_scope"])

    def test_unsupported_bibliography_or_assignment_role_is_rejected(self):
        for field, value in [("authors", "Invented Author"), ("edition", "5th"), ("isbn", "9780000000000"),
                             ("role_evidence", "Recommended reading"), ("assignment_role", "guaranteed")]:
            original = copy.deepcopy(self.evidence)
            self.evidence["evidence"][0]["materials"][0][field] = value
            self.write_evidence()
            with self.subTest(field=field), self.assertRaises(ValueError):
                build(self.root, self.folder)
            self.evidence = original

    def test_code_mapping_requires_official_evidence_of_both_codes(self):
        record = self.evidence["evidence"][0]
        record["source_course_code"] = "6.0001"
        record["source_course_identity_excerpt"] = "6.0001 Computer Science"
        match = record["matches"][0]
        match |= {"match_basis": "official-renumbering", "identity_rationale": "Official renumbering table."}
        self.write_evidence()
        with self.assertRaisesRegex(ValueError, "identity_sources"):
            build(self.root, self.folder)
        match["identity_sources"] = [{"source_url": "https://catalog.mit.edu/changes", "evidence_excerpt": "6.0001 is now 6.001"}]
        self.write_evidence()
        build(self.root, self.folder)
        material = read_source_rows(self.root)["mit:1"][0]["materials"][0]
        self.assertEqual(material["source_course_code"], "6.0001")
        self.assertEqual(material["catalog_code"], "6.001")
        self.assertEqual(material["identity_sources"], match["identity_sources"])
        match["identity_sources"][0]["source_url"] = "https://example.com/mapping"
        self.write_evidence()
        with self.assertRaises(ValueError):
            build(self.root, self.folder, replace=True)

    def test_failed_derived_install_rolls_back_and_preserves_raw(self):
        build(self.root, self.folder)
        before = {name: (self.folder / name).read_bytes() for name in ("evidence-a.json", "manifest.json", "reading-materials.json.xz")}
        import os
        replace = os.replace
        def fail_manifest(source, destination):
            if Path(source).name == "manifest.json" and Path(destination).parent == self.folder:
                raise OSError("Synthetic manifest install failure")
            return replace(source, destination)
        with patch("reading_enrichment.os.replace", side_effect=fail_manifest), self.assertRaises(OSError):
            build(self.root, self.folder, replace=True)
        self.assertEqual({name: (self.folder / name).read_bytes() for name in before}, before)

    def test_replace_rejects_all_nonregular_outputs_before_any_move(self):
        build(self.root, self.folder)
        (self.folder / "reading-materials.json.xz").unlink()
        protected = self.folder / "reading-materials.json.xz"
        protected.mkdir()
        (protected / "personal.txt").write_text("Unique authored content")
        before = {name: (self.folder / name).read_bytes() for name in ("evidence-a.json", "manifest.json")}
        with patch("reading_enrichment.os.replace") as replace, self.assertRaisesRegex(ValueError, "regular"):
            build(self.root, self.folder, replace=True)
        replace.assert_not_called()
        self.assertEqual((protected / "personal.txt").read_text(), "Unique authored content")
        self.assertEqual({name: (self.folder / name).read_bytes() for name in before}, before)

    def test_publisher_citation_cannot_supply_an_assigned_edition_or_unrelated_metadata(self):
        material = self.evidence["evidence"][0]["materials"][0]
        for citation in ("Other book. 5th edition.", "Algorithms. 5th edition."):
            material["edition"] = "5th"
            material["bibliographic_sources"] = [{"source_url": "https://mitpress.mit.edu/book", "citation": citation}]
            self.write_evidence()
            with self.subTest(citation=citation), self.assertRaises(ValueError):
                build(self.root, self.folder)

    def test_quarantined_evidence_is_validated_preserved_and_never_course_linked(self):
        quarantine = copy.deepcopy(self.evidence["evidence"][0])
        quarantine |= {"evidence_id": "unresolved-yale", "institution": "Yale", "source_url": "https://oyc.yale.edu/course",
                       "matches": [], "gaps": ["Official renumbering source is unavailable."]}
        self.evidence["quarantined_evidence"] = [quarantine]
        self.write_evidence()
        manifest = build(self.root, self.folder)
        self.assertEqual(manifest["quarantined_evidence_records"], 1)
        self.assertEqual(manifest["materials_rows"], 1)
        payload = json.loads(lzma.decompress((self.folder / "reading-materials.json.xz").read_bytes()))
        self.assertEqual(payload["quarantined_evidence"][0]["matches"], [])
        self.assertEqual(payload["quarantined_evidence"][0]["checked_on"], "2026-10-01")
        self.assertEqual(set(read_source_rows(self.root)), {"mit:1"})
        quarantine["gaps"] = []
        self.write_evidence()
        with self.assertRaises(ValueError):
            build(self.root, self.folder, replace=True)

    def test_brown_identity_uses_only_exact_official_syllabus_endpoint(self):
        inventory = self.root / "mit-catalog"
        rows = {"institution": "Brown", "courses": [{"course_key": "brown:2790", "code": "ENGN 2790", "title": "Quantum Optics"}]}
        raw = lzma.compress(json.dumps(rows).encode())
        (inventory / "courses.json.xz").write_bytes(raw)
        (inventory / "manifest.json").write_text(json.dumps({"files": [{"file": "courses.json.xz", "records": 1,
            "compressed_sha256": hashlib.sha256(raw).hexdigest()}]}))
        record = self.evidence["evidence"][0]
        record |= {"institution": "Brown", "source_url": "https://coursetools.brown.edu/syllabus/ENGN:2790:2024-Spring:S01",
                   "source_course_code": "ENGN 2790", "source_course_title": "Quantum Optics",
                   "source_course_identity_excerpt": "ENGN/PHYS 1790/2790 – Quantum Optics",
                   "matches": [{"inventory": "mit-catalog", "course_key": "brown:2790", "code": "ENGN 2790", "title": "Quantum Optics"}]}
        self.write_evidence()
        build(self.root, self.folder)
        material = read_source_rows(self.root)["brown:2790"][0]["materials"][0]
        self.assertEqual(material["source_identity_basis"], "official-brown-syllabus-endpoint-and-header-title")
        for url in ("https://coursetools.brown.edu/syllabus/ENGN:1790:2024-Spring:S01",
                    "https://brown.edu/course/ENGN:2790:2024-Spring:S01"):
            record["source_url"] = url
            self.write_evidence()
            with self.subTest(url=url), self.assertRaises(ValueError):
                build(self.root, self.folder, replace=True)

    def test_unknown_source_title_is_allowed_only_in_explicit_quarantine(self):
        record = self.evidence["evidence"][0]
        record["source_course_title"] = None
        self.write_evidence()
        with self.assertRaises(ValueError):
            build(self.root, self.folder)
        quarantine = dict(record) | {"matches": [], "gaps": ["Historical syllabus does not state a course title."]}
        self.evidence["evidence"] = []
        self.evidence["quarantined_evidence"] = [quarantine]
        self.write_evidence()
        manifest = build(self.root, self.folder)
        self.assertEqual(manifest["materials_rows"], 0)
        self.assertEqual(manifest["quarantined_evidence_records"], 1)
        payload = json.loads(lzma.decompress((self.folder / "reading-materials.json.xz").read_bytes()))
        self.assertIsNone(payload["quarantined_evidence"][0]["source_course_title"])

    def test_verify_detects_raw_and_derived_tampering_and_replace_preserves_raw(self):
        build(self.root, self.folder)
        original = (self.folder / "evidence-a.json").read_bytes()
        with (self.folder / "evidence-a.json").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "hash|SHA"):
            verify(self.root, self.folder)
        self.write_evidence()
        self.assertEqual((self.folder / "evidence-a.json").read_bytes(), original)
        (self.folder / "unknown.txt").write_text("Preserve")
        build(self.root, self.folder, replace=True)
        self.assertEqual((self.folder / "unknown.txt").read_text(), "Preserve")
        self.assertEqual((self.folder / "evidence-a.json").read_bytes(), original)
        with (self.folder / "reading-materials.json.xz").open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "hash|SHA"):
            verify(self.root, self.folder)

    @unittest.skipUnless((SAVED_FOLDER / "manifest.json").is_file(), "Saved reading supplement is not built yet")
    def test_saved_supplement_reproduces_and_covers_same_twelve_institutions(self):
        from reading_enrichment import DOMAINS
        manifest = verify(SAVED_ROOT, SAVED_FOLDER)
        payload = json.loads(lzma.decompress((SAVED_FOLDER / "reading-materials.json.xz").read_bytes()))
        institutions = {resolve_institution(row["institution"])["institution_id"]
                        for row in payload["materials"] + payload["quarantined_evidence"]}
        self.assertEqual(institutions, set(DOMAINS))
        self.assertEqual(len(payload["materials"]), manifest["materials_rows"])
        for row in payload["materials"]:
            self.assertFalse(row["current_adoption_verified"])
            for material in row["materials"]:
                self.assertEqual(material["source_year"], row["source_year"])
                self.assertTrue(material["source_course_identity_excerpt"])
                self.assertTrue(material["citation"])
                self.assertFalse(material["knowledge_processed"])
                self.assertFalse(material["current_adoption_verified"])
        from education_graph import Graph, import_curriculum
        grouped = {}
        for row in payload["materials"]:
            entry = grouped.setdefault(row["course_key"], dict(row) | {"materials": []})
            entry["materials"].extend(row["materials"])
        graph = Graph(self.root / "supplement-test.db")
        try:
            import_curriculum(graph, [], list(grouped.values()), "reading-supplement-test")
            assignments = graph.db.execute("SELECT payload FROM nodes WHERE kind='assignment'").fetchall()
            self.assertEqual(len(assignments), sum(len(row["materials"]) for row in payload["materials"]))
            for assignment in assignments:
                material = json.loads(assignment[0])
                self.assertTrue(material["source_year"])
                self.assertFalse(material["current_adoption_verified"])
                self.assertFalse(material["knowledge_processed"])
            linked_ids = {material["evidence_id"] for row in payload["materials"] for material in row["materials"]}
            quarantined_ids = {record["evidence_id"] for record in payload["quarantined_evidence"]}
            self.assertTrue(linked_ids.isdisjoint(quarantined_ids))
        finally:
            graph.close()


if __name__ == "__main__":
    unittest.main()
