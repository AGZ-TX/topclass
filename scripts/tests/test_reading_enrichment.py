import copy
import hashlib
import json
import lzma
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reading_enrichment import build, verify, read_evidence, code_supported
from materials_ledger import material_entry, read_source_rows
from catalog_identity import resolve_institution

SAVED_ROOT = Path(__file__).resolve().parents[2] / "data" / "expansion"
SAVED_FOLDER = SAVED_ROOT / "reading-enrichment-2026-10-01"


class ReadingEnrichmentTests(unittest.TestCase):
    def test_course_label_period_requires_whitespace_without_matching_decimal_or_suffix(self):
        self.assertTrue(code_supported("HIST 164", "HIST 164. Course Title"))
        self.assertTrue(code_supported("6.001", "6.001. Computer Science"))
        for header in ("HIST 164.1 Course Title", "HIST 164A Course Title", "HIST 1640 Course Title", "HIST 164.Course Title"):
            self.assertFalse(code_supported("HIST 164", header))
        self.assertFalse(code_supported("6.00", "6.001 Computer Science"))

    def test_role_validator_can_be_imported_as_package_without_path_injection(self):
        subprocess.run([sys.executable, "-c", "from scripts.reading_enrichment import positive_role_evidence; assert not positive_role_evidence('required', 'required textbook', ['This is not a required textbook'])"],
                       cwd=Path(__file__).resolve().parents[2], check=True, capture_output=True, text=True)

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

    def test_all_direct_evidence_files_are_registered_in_sorted_order(self):
        for suffix in ("e", "c", "d"):
            payload = copy.deepcopy(self.evidence)
            payload["evidence"][0]["evidence_id"] = "mit-" + suffix
            (self.folder / ("evidence-" + suffix + ".json")).write_text(json.dumps(payload))
        (self.folder / "isbn-evidence-a.json").write_text("not reading evidence")
        records, quarantined, files, checked = read_evidence(self.folder)
        self.assertEqual([entry["file"] for entry in files], ["evidence-a.json", "evidence-c.json", "evidence-d.json", "evidence-e.json"])
        self.assertEqual(len(records), 4)
        self.assertEqual(quarantined, [])
        self.assertEqual(checked, "2026-10-01")
        manifest = build(self.root, self.folder)
        self.assertEqual(manifest["materials_rows"], 4)
        payload = json.loads(lzma.decompress((self.folder / "reading-materials.json.xz").read_bytes()))
        for row in payload["materials"]:
            self.assertIs(row["reading_source_inspected"], True)
            self.assertEqual(row["reading_source_scope"], "official-named-reading-evidence")
            self.assertIs(row["reading_list_complete"], False)

    def test_duplicate_ids_in_later_file_and_evidence_symlinks_rejected(self):
        later = self.folder / "evidence-c.json"
        later.write_text(json.dumps(self.evidence))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_evidence(self.folder)
        later.unlink()
        later.symlink_to(self.folder / "evidence-a.json")
        with self.assertRaisesRegex(ValueError, "regular|link"):
            read_evidence(self.folder)
        later.unlink()
        later.mkdir()
        with self.assertRaisesRegex(ValueError, "regular|link"):
            read_evidence(self.folder)

    def test_indexed_only_evidence_is_not_live_source_inspection(self):
        record = self.evidence['evidence'][0]
        record['source_kind'] = 'official-indexed-course-reading-metadata'
        record['source_verification_status'] = 'indexed-only; live page not verified'
        self.write_evidence()
        build(self.root, self.folder)
        payload = json.loads(lzma.decompress((self.folder / 'reading-materials.json.xz').read_bytes()))
        row = payload['materials'][0]
        self.assertIs(row['reading_source_inspected'], False)
        self.assertEqual(row['reading_source_scope'], 'official-indexed-reading-evidence')
        self.assertEqual(row['materials'][0]['source_verification_status'], record['source_verification_status'])
        self.assertIn('indexed-only', row['materials'][0]['evidence_scope'])

    def test_indexed_only_evidence_requires_unverified_live_status(self):
        self.evidence['evidence'][0]['source_kind'] = 'official-indexed-course-reading-metadata'
        self.write_evidence()
        with self.assertRaisesRegex(ValueError, 'Indexed-only'):
            build(self.root, self.folder)
        self.assertFalse((self.folder / 'reading-materials.json.xz').exists())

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

    def test_additional_chapter_citations_keep_extent_and_source_lineage(self):
        material = self.evidence["evidence"][0]["materials"][0]
        material.update(additional_citations=["Example Author. Algorithms. Chapter 4."],
                        reading_extent="Assigned chapter reference; whole-book assignment is not established")
        self.write_evidence()
        build(self.root, self.folder)
        saved = read_source_rows(self.root)["mit:1"][0]["materials"][0]
        self.assertEqual(saved["additional_citations"], material["additional_citations"])
        self.assertEqual(saved["reading_extent"], material["reading_extent"])
        material["additional_citations"] = ["Another book, chapter 4"]
        self.write_evidence()
        with self.assertRaises(ValueError):
            build(self.root, self.folder, replace=True)

    def test_unsupported_bibliography_or_assignment_role_is_rejected(self):
        for field, value in [("authors", "Invented Author"), ("edition", "5th"), ("isbn", "9780000000000"),
                             ("role_evidence", "Recommended reading"), ("assignment_role", "guaranteed")]:
            original = copy.deepcopy(self.evidence)
            self.evidence["evidence"][0]["materials"][0][field] = value
            self.write_evidence()
            with self.subTest(field=field), self.assertRaises(ValueError):
                build(self.root, self.folder)
            self.evidence = original

    def test_recommendation_noun_is_supported_without_becoming_required(self):
        record = self.evidence["evidence"][0]
        record["evidence_excerpt"] = "The following books are recommendations, but not required:"
        material = record["materials"][0]
        material |= {"assignment_role": "recommended", "role_evidence": "recommendations"}
        self.write_evidence()
        build(self.root, self.folder)
        saved = read_source_rows(self.root)["mit:1"][0]["materials"][0]
        self.assertEqual(saved["assignment_role"], "recommended")
        self.assertEqual(saved["role_evidence"], "recommendations")

    def test_negated_role_keywords_cannot_support_assignment_roles(self):
        original = copy.deepcopy(self.evidence)
        cases = [("required", "required", "This book is not required."),
                 ("required", "required", "No textbook is required."),
                 ("required", "required", "No books are required."),
                 ("required", "required", "This book is not at all required."),
                 ("required", "required", "No required textbooks are used."),
                 ("required", "required", "None of the following books are required."),
                 ("required", "required", "This book isn't required."),
                 ("required", "required", "These books aren’t required."),
                 ("recommended", "recommended", "This book wasn't recommended."),
                 ("optional", "optional", "This book is not optional."),
                 ("recommended", "recommended", "This book is not recommended."),
                 ("recommended", "recommendations", "There are no recommendations."),
                 ("required", "not required", "This book is not required.")]
        for role, wording, excerpt in cases:
            self.evidence = copy.deepcopy(original)
            self.evidence["evidence"][0]["evidence_excerpt"] = excerpt
            self.evidence["evidence"][0]["materials"][0] |= {"assignment_role": role, "role_evidence": wording}
            self.write_evidence()
            with self.subTest(role=role, excerpt=excerpt), self.assertRaisesRegex(ValueError, "role"):
                build(self.root, self.folder, replace=True)

    def test_role_support_uses_positive_occurrence_not_an_unrelated_negated_sentence(self):
        record = self.evidence["evidence"][0]
        record["evidence_excerpt"] = "Earlier books are not required. This book is required."
        record["materials"][0] |= {"assignment_role": "required", "role_evidence": "This book is required"}
        self.write_evidence()
        build(self.root, self.folder)
        self.assertEqual(read_source_rows(self.root)["mit:1"][0]["materials"][0]["assignment_role"], "required")

    def test_role_support_preserves_a_positive_contrasting_clause(self):
        record = self.evidence["evidence"][0]
        record["evidence_excerpt"] = "Earlier books are not required, but this book is required."
        record["materials"][0] |= {"assignment_role": "required", "role_evidence": "this book is required"}
        self.write_evidence()
        build(self.root, self.folder)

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

    def test_vendor_course_reserves_require_bound_official_library_authorization(self):
        from reading_enrichment import checked_record
        record = copy.deepcopy(self.evidence["evidence"][0])
        record.update(institution="Carnegie Mellon University", source_url="https://cmu.primo.exlibrisgroup.com/discovery/fulldisplay?docid=alma1",
                      source_kind="official-library-course-reserve-metadata")
        with self.assertRaises(ValueError):
            checked_record(record)
        authorization = {"source_url": "https://www.library.cmu.edu/services/course-reserves",
                         "evidence_excerpt": "https://cmu.primo.exlibrisgroup.com/discovery/search?tab=CourseReserves"}
        record["official_source_authorization"] = authorization
        self.assertEqual(checked_record(record)["institution_id"], "carnegie-mellon")
        for fields in ({"institution": "MIT"}, {"source_kind": "syllabus"},
                       {"source_url": "https://cmu.primo.exlibrisgroup.com.evil.example/discovery/search"},
                       {"source_url": "https://cmu.primo.exlibrisgroup.com/unknown"},
                       {"official_source_authorization": dict(authorization, source_url="https://evil.example/proof")},
                       {"official_source_authorization": dict(authorization, evidence_excerpt="a vendor somewhere")}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                checked_record(record | fields)

    def test_yale_term_suffix_requires_exact_catalog_identity_and_official_convention(self):
        inventory = self.root / "mit-catalog"
        raw = lzma.compress(json.dumps({"institution": "Yale", "courses": [
            {"course_key": "yale:4370a", "code": "CPSC 4370a", "title": "Database Systems"}]}).encode())
        (inventory / "courses.json.xz").write_bytes(raw)
        (inventory / "manifest.json").write_text(json.dumps({"files": [{"file": "courses.json.xz", "records": 1,
            "compressed_sha256": hashlib.sha256(raw).hexdigest()}]}))
        record = self.evidence["evidence"][0]
        match = {"inventory": "mit-catalog", "course_key": "yale:4370a", "code": "CPSC 4370a", "title": "Database Systems",
                 "match_basis": "official-yale-term-suffix", "identity_rationale": "The catalog suffix marks a term, not a different course.",
                 "identity_sources": [
                     {"source_url": "https://catalog.yale.edu/ycps/courses/cpsc/", "evidence_excerpt": "CPSC 4370a, Database Systems"},
                     {"source_url": "https://catalog.yale.edu/gsas/degree-granting-departments-programs/",
                      "evidence_excerpt": "Fall-term courses are indicated by the letter “a,” spring-term courses by the letter “b”; summer courses"}]}
        record |= {"institution": "Yale", "source_url": "https://zoo.cs.yale.edu/classes/cs437/fall/index.html",
                   "source_course_code": "CPSC 4370", "source_course_title": "Database Systems",
                   "source_course_identity_excerpt": "CPSC 4370/5370: Database Systems (Fall 2026)", "matches": [match]}
        self.write_evidence()
        build(self.root, self.folder)
        material = read_source_rows(self.root)["yale:4370a"][0]["materials"][0]
        self.assertEqual(material["course_match_basis"], "official-yale-term-suffix")
        self.assertEqual(material["source_course_code"], "CPSC 4370")
        original = copy.deepcopy(self.evidence)
        for mutation in ("missing-convention", "wrong-convention-url", "missing-title", "renumbering", "no-explicit-basis"):
            self.evidence = copy.deepcopy(original)
            record = self.evidence["evidence"][0]
            match = record["matches"][0]
            if mutation == "missing-convention":
                match["identity_sources"].pop()
            elif mutation == "wrong-convention-url":
                match["identity_sources"][1]["source_url"] = "https://yale.edu/unrelated"
            elif mutation == "missing-title":
                match["identity_sources"][0]["evidence_excerpt"] = "CPSC 4370a"
            elif mutation == "renumbering":
                record["source_course_code"] = "CPSC 437"
                record["source_course_identity_excerpt"] = "CPSC 437 Database Systems"
            else:
                match["match_basis"] = "exact-code-and-title"
            self.write_evidence()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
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
