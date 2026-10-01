import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from cornell_roster import import_rosters, normalize_course


class CornellRosterTests(unittest.TestCase):
    def test_normalizes_roster_course_and_keeps_term_offering_separate(self):
        course = {
            "crseId": 123, "crseOfferNbr": 1, "subject": "CS", "catalogNbr": "1110",
            "titleShort": "Intro Computing", "titleLong": "Introduction to Computing",
            "description": "Learn computing.", "acadCareer": "UG", "acadGroup": "CI",
            "lastTermsOffered": "2026FA, 2026SP", "enrollGroups": [{}, {}],
        }
        subject = {"value": "CS", "descrformal": "Computer Science"}
        row = normalize_course(course, subject, "FA26", "Fall 2026",
                               "2026-09-27T00:00:00-0400", "2026-09-27")
        self.assertEqual(row["course_key"], "cornell:CS:1110")
        self.assertEqual(row["title"], "Introduction to Computing")
        self.assertEqual(row["career"], "Undergraduate")
        self.assertEqual(row["term_offering"]["enrollment_group_count"], 2)
        self.assertEqual(row["term_offering"]["roster_last_updated"], "2026-09-27T00:00:00-0400")
        self.assertEqual(row["source_url"], "https://classes.cornell.edu/browse/roster/FA26/subject/CS")

    def test_fetches_each_subject_once_and_emits_term_course_inventory(self):
        responses = {
            "config/rosters": {"status": "success", "data": {"rosters": [
                {"slug": "FA26", "descr": "Fall 2026"}
            ]}},
            "config/subjects?roster=FA26": {"status": "success", "data": {"subjects": [
                {"value": "CS", "descrformal": "Computer Science"}
            ]}},
            "search/classes?roster=FA26&subject=CS": {"status": "success", "data": {"classes": [
                {"crseId": 123, "subject": "CS", "catalogNbr": "1110", "titleLong": "Intro",
                 "description": "Desc", "acadCareer": "UG", "enrollGroups": [{}]}
            ]}},
        }

        def fake_get(self, path, params=None):
            key = path + (("?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))) if params else "")
            return responses[key]

        with tempfile.TemporaryDirectory() as temp, patch("cornell_roster.CornellApi.get", fake_get):
            payload, manifest = import_rosters(["FA26"], cache_dir=Path(temp), delay=0,
                                               checked_on="2026-09-27")
        self.assertEqual(len(payload["courses"]), 1)
        self.assertEqual(payload["courses"][0]["term_offerings"][0]["roster"], "FA26")
        self.assertEqual(manifest["roster_course_rows"], 1)
        self.assertEqual(manifest["rosters"][0]["subject_count"], 1)


if __name__ == "__main__":
    unittest.main()
