import unittest

from scripts.dartmouth_geisel_curriculum import build_curriculum


class DartmouthGeiselCurriculumTests(unittest.TestCase):
    def test_public_md_matrix_preserves_unique_courses_and_repeated_occurrences(self):
        payload, ledger, manifest = build_curriculum("2026-09-27")
        self.assertEqual(len(payload["courses"]), 31)
        self.assertEqual(manifest["course_occurrences"], 39)
        self.assertEqual(len({row["course_key"] for row in ledger["courses"]}), 31)
        mded116 = next(row for row in payload["courses"] if row["code"] == "MDED 116")
        self.assertEqual([row["phase_or_term"] for row in mded116["curriculum_occurrences"]],
                         ["M1 Fall", "M1 Spring"])
        self.assertEqual(mded116["curriculum_totals"]["Current MD Curriculum"], "143")

    def test_unavailable_detail_means_source_limited_not_no_materials(self):
        _, ledger, _ = build_curriculum("2026-09-27")
        row = next(row for row in ledger["courses"] if row["course_code"] == "MDFD 111")
        self.assertEqual(row["status"], "source-access-limited")
        self.assertEqual(row["materials"], [])
        self.assertIn("no materials were inferred", row["status_note"])
        self.assertIn("page(s) 1", row["evidence_location"])


if __name__ == "__main__":
    unittest.main()
