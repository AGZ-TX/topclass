import hashlib
import json
import sqlite3
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from education_graph import Graph, import_curriculum
from education_store import curriculum_fingerprint, json_array_fingerprint


class EducationStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.g = Graph(self.folder / "graph.db")

    def tearDown(self):
        self.g.close()
        self.temp.cleanup()

    def course(self, key="a", institution="MIT"):
        return {"course_key": key, "institution": institution, "title": "Control systems"}

    def test_incremental_import_fingerprint_matches_saved_json_hash(self):
        fixtures = [([], []), ([self.course()], []), ([], [{"course_key": "a", "status": "found"}]),
                    ([self.course() | {"description": "Études 中文", "nested": {"z": [True, None, 1.5], "a": "quote\"\\"}}],
                     [{"course_key": "a", "status": "found", "materials": [{"title": "日本語"}]}])]
        for courses, materials in fixtures:
            with self.subTest(courses=courses, materials=materials):
                saved = json.dumps({"courses": courses, "materials": materials}, ensure_ascii=False,
                                   sort_keys=True, separators=(",", ":"))
                self.assertEqual(curriculum_fingerprint(courses, materials), hashlib.sha256(saved.encode()).hexdigest())
        rows = [("course:a", '{"title":"Études"}'), ("course:b", '{"nested":[1,2]}')]
        saved = json.dumps(rows, sort_keys=True)
        self.assertEqual(json_array_fingerprint(iter(rows)), hashlib.sha256(saved.encode()).hexdigest())

    def test_import_fingerprint_memory_is_bounded_by_one_record(self):
        courses = [self.course(str(index)) | {"description": "x" * 8192} for index in range(4000)]
        materials = [{"course_key": str(index), "status": "not-researched"} for index in range(4000)]
        tracemalloc.start()
        try:
            result = curriculum_fingerprint(courses, materials)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(len(result), 64)
        self.assertLess(peak, 200000)

    def test_aliases_and_child_school_share_university_identity(self):
        import_curriculum(self.g, [self.course(), self.course("b", "Massachusetts Institute of Technology"),
                                  self.course("c", "Cornell"), self.course("d", "Weill Cornell Medicine")], [], "test")
        self.assertEqual(self.g.stats()["nodes"]["institution"], 2)
        rows = self.g.db.execute("SELECT institution_id, school_id FROM catalog_courses ORDER BY course_key").fetchall()
        self.assertEqual(rows[0][0], rows[1][0])
        self.assertEqual(rows[2][0], rows[3][0])
        self.assertIsNotNone(rows[3][1])
        self.assertEqual(self.g.get("course:b")["payload"]["institution"], "Massachusetts Institute of Technology")

    def test_scoped_refresh_removes_stale_evidence_and_preserves_private_links(self):
        material = {"course_key": "a", "status": "found", "materials": [{"title": "Control", "resource_type": "book"}]}
        import_curriculum(self.g, [self.course()], [material], "test")
        assignment = self.g.db.execute("SELECT id FROM nodes WHERE kind='assignment'").fetchone()[0]
        with self.g.db:
            self.g.node("source:private", "source", "Private", {"review_state": "reviewed"})
            self.g.edge("source:private", "documents", "course:a", "reviewed", {"reviewer": "person"})
            self.g.put_vector("source:private", "test-space", [1, 0])
            self.g.put_vector("course:a", "course-space", [1, 0])
        import_curriculum(self.g, [self.course("b")], [], "test")
        self.assertFalse(self.g.db.execute("SELECT 1 FROM nodes WHERE id=?", (assignment,)).fetchone())
        self.assertEqual(self.g.get("source:private")["payload"]["review_state"], "reviewed")
        self.assertTrue(self.g.get("course:a"))
        self.assertEqual(len(self.g.neighbors("source:private")), 1)
        self.assertEqual(self.g.stats()["vector_spaces"], {"test-space": 1, "course-space": 1})
        self.assertFalse(self.g.db.execute("SELECT 1 FROM catalog_courses WHERE course_key='a' AND active=1").fetchone())
        self.assertNotIn("course:a", [item["id"] for item in self.g.search("Control")])
        self.assertFalse(self.g.semantic([1, 0], "course-space"))

    def test_failed_refresh_rolls_back(self):
        import_curriculum(self.g, [self.course()], [], "test")
        before = self.g.stats()
        with self.assertRaises(ValueError):
            import_curriculum(self.g, [self.course("b")], [{"course_key": "b", "status": "invented"}], "test")
        self.assertEqual(self.g.stats(), before)
        self.assertTrue(self.g.get("course:a"))

    def test_import_history_idempotent_and_database_constraints(self):
        import_curriculum(self.g, [self.course()], [], "test")
        before = self.g.stats()
        import_curriculum(self.g, [self.course()], [], "test")
        self.assertEqual(self.g.stats(), before)
        self.assertEqual(self.g.db.execute("SELECT count(*) FROM catalog_imports").fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.g.db.execute("UPDATE catalog_courses SET payload='broken'")

    def test_backup_reopens_and_never_overwrites(self):
        import_curriculum(self.g, [self.course()], [], "test")
        destination = self.folder / "backup.db"
        result = self.g.backup(destination)
        self.assertEqual(result["integrity"], "ok")
        copy = Graph(destination)
        try:
            self.assertEqual(copy.stats(), self.g.stats())
            self.assertFalse(copy.db.execute("PRAGMA foreign_key_check").fetchall())
        finally:
            copy.close()
        with self.assertRaises(FileExistsError):
            self.g.backup(destination)

    def test_review_is_reused_only_for_matching_source_and_classification(self):
        from classify_courses import classify_course, TAXONOMY_PATH
        from classification_review import apply_review
        taxonomy = json.loads(TAXONOMY_PATH.read_text())
        course = self.course() | {"description": "Feedback control systems", "source_urls": ["https://example.edu/course"]}
        candidate = course | classify_course(course, taxonomy)
        area = candidate["academic_areas"][0]["id"]
        review = {"course_key": "a", "source_fingerprint": candidate["source_fingerprint"],
                  "classification_fingerprint": candidate["classification_fingerprint"],
                  "reviewer": "person", "rationale": "Checked saved source", "evidence": [
                      {"source_url": "https://example.edu/course", "quote": "Feedback control systems"}],
                  "academic_area_ids": [area], "expertise_tag_ids": [], "primary_academic_area": area}
        reviewed = apply_review(candidate, review, taxonomy)
        import_curriculum(self.g, [reviewed], [], "test")
        import_curriculum(self.g, [candidate], [], "test")
        saved = self.g.get("course:a")["payload"]
        self.assertEqual(saved["classification_status"], "reviewed")
        self.assertEqual(saved["review_fingerprint"], reviewed["review_fingerprint"])
        changed = course | {"description": "Medieval history"}
        changed |= classify_course(changed, taxonomy)
        import_curriculum(self.g, [changed], [], "test")
        stale = self.g.get("course:a")["payload"]
        self.assertEqual(stale["classification_status"], "needs-review")
        self.assertEqual(stale["classification_review_state"], "stale")
        self.assertEqual(self.g.db.execute("SELECT status FROM catalog_reviews").fetchone()[0], "stale")

    def test_course_search_uses_subject_content_not_provenance(self):
        course = self.course() | {"source_urls": ["https://example.edu/medicine"], "notes": "medical course source"}
        import_curriculum(self.g, [course], [], "test")
        self.assertFalse(self.g.search("medicine medical"))
        self.assertTrue(self.g.search("control"))
        import_curriculum(self.g, [self.course("b") | {"title": "Introduction", "academic_subject": "Robotics"}], [], "subjects")
        self.assertEqual(self.g.search("robotics")[0]["id"], "course:b")

    def test_update_work_is_bounded_and_node_kind_is_stable(self):
        with self.g.db:
            for index in range(1500):
                self.g.node(f"course:test:{index}", "course", f"Course {index}", {"title": "Old title"})
        steps = [0]
        def budget():
            steps[0] += 1000
            return steps[0] > 1000000
        self.g.db.set_progress_handler(budget, 1000)
        try:
            with self.g.db:
                for index in range(1500):
                    self.g.node(f"course:test:{index}", "course", f"New title {index}", {"title": "Old title"})
        finally:
            self.g.db.set_progress_handler(None, 0)
        with self.assertRaisesRegex(ValueError, "kind"):
            self.g.node("course:test:0", "source", "Wrong", {})

    def test_legacy_migration_preserves_private_nodes_and_vectors(self):
        path = self.folder / "legacy.db"
        connection = sqlite3.connect(path)
        connection.executescript("CREATE TABLE nodes(id TEXT PRIMARY KEY,kind TEXT,label TEXT,payload TEXT,fingerprint TEXT);"
                                 "CREATE TABLE edges(id TEXT PRIMARY KEY,src TEXT,relation TEXT,dst TEXT,status TEXT,evidence TEXT);"
                                 "CREATE VIRTUAL TABLE search USING fts5(id UNINDEXED,text);"
                                 "CREATE TABLE vectors(node_id TEXT,space TEXT,fingerprint TEXT,vector TEXT,PRIMARY KEY(node_id,space));"
                                 "CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);")
        for key, institution in [("a", "MIT"), ("b", "Massachusetts Institute of Technology")]:
            payload = json.dumps(self.course(key, institution))
            connection.execute("INSERT INTO nodes VALUES(?,?,?,?,?)", ("course:" + key, "course", "Control systems", payload, key))
            connection.execute("INSERT INTO search VALUES(?,?)", ("course:" + key, "Control systems"))
        connection.execute("INSERT INTO nodes VALUES(?,?,?,?,?)", ("knowledge:private", "knowledge", "Private", '{"review_state":"reviewed"}', "p"))
        connection.execute("INSERT INTO vectors VALUES(?,?,?,?)", ("knowledge:private", "space", "p", "[1,0]"))
        connection.commit()
        connection.close()
        migrated = Graph(path)
        try:
            self.assertEqual(migrated.db.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(migrated.stats()["nodes"]["institution"], 1)
            self.assertEqual(migrated.stats()["vector_spaces"], {"space": 1})
            self.assertEqual(migrated.get("knowledge:private")["payload"]["review_state"], "reviewed")
            with migrated.db:
                migrated.node("knowledge:private", "knowledge", "Private", {"review_state": "reviewed"})
            self.assertEqual(migrated.stats()["vector_spaces"], {"space": 1})
            self.assertEqual(migrated.db.execute("SELECT count(*) FROM catalog_courses").fetchone()[0], 2)
        finally:
            migrated.close()

    def test_failed_legacy_migration_leaves_schema_and_data_unchanged(self):
        path = self.folder / "invalid-legacy.db"
        connection = sqlite3.connect(path)
        connection.executescript("CREATE TABLE nodes(id TEXT PRIMARY KEY,kind TEXT,label TEXT,payload TEXT,fingerprint TEXT);"
                                 "CREATE TABLE edges(id TEXT PRIMARY KEY,src TEXT,relation TEXT,dst TEXT,status TEXT,evidence TEXT);")
        payload = json.dumps(self.course() | {"classification_status": "invalid"})
        connection.execute("INSERT INTO nodes VALUES(?,?,?,?,?)", ("course:a", "course", "Control", payload, "a"))
        connection.commit()
        before = connection.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name").fetchall()
        connection.close()
        with self.assertRaises(sqlite3.IntegrityError):
            Graph(path)
        connection = sqlite3.connect(path)
        try:
            self.assertEqual(connection.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name").fetchall(), before)
            self.assertEqual(connection.execute("SELECT payload FROM nodes").fetchone()[0], payload)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
        finally:
            connection.close()

    def test_catalog_refresh_preserves_custom_scope_and_baseline_ids(self):
        from education_graph import build, refresh
        build(self.g, baseline_only=True)
        import_curriculum(self.g, [self.course("custom")], [], "custom")
        before = self.g.stats()
        refresh(self.g, baseline_only=True)
        self.assertEqual(self.g.stats(), before)
        self.assertEqual(self.g.get("course:topclass-v0.4:C001")["payload"]["course_id"], "C001")

    def test_sql_rejects_cross_university_school_and_invalid_classification(self):
        import_curriculum(self.g, [self.course("a", "Weill Cornell Medicine"), self.course("b", "MIT")], [], "test")
        with self.assertRaises(sqlite3.IntegrityError):
            self.g.db.execute("UPDATE catalog_courses SET classification_status='invented' WHERE course_key='a'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.g.db.execute("UPDATE catalog_courses SET school_id='cornell:weill-medicine' WHERE course_key='b'")

    def test_scoped_material_facts_and_course_payload_survive_other_scope_retirement(self):
        first = self.course() | {"description": "Original control description"}
        book = {"course_key": "a", "status": "found", "materials": [{"title": "Book A", "resource_type": "book"}]}
        import_curriculum(self.g, [first], [book], "scope-a")
        import_curriculum(self.g, [self.course() | {"description": "Later unrelated description"}],
                          [{"course_key": "a", "status": "source-access-limited", "materials": []}], "scope-b")
        self.assertEqual(self.g.stats()["nodes"]["materials-status"], 2)
        import_curriculum(self.g, [], [], "scope-b")
        self.assertEqual(self.g.stats()["nodes"]["materials-status"], 1)
        self.assertEqual(self.g.get("course:a")["payload"]["description"], "Original control description")
        statuses = [self.g.get(edge["dst"])["payload"] for edge in self.g.neighbors("course:a")
                    if edge["relation"] == "materials-evidence"]
        self.assertEqual(statuses[0]["status"], "found")
        self.assertEqual(statuses[0]["materials"][0]["title"], "Book A")


if __name__ == "__main__":
    unittest.main()
