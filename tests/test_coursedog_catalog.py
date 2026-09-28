import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from coursedog_catalog import CatalogFetchError, fetch_catalog, normalize_course, search_page


ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "data/expansion/coursedog-sources-2026-27.json").read_text())
BERKELEY = CONFIG["sources"][0]
META = {
    "school_id": "ucberkeley_peoplesoft",
    "catalog_id": "catalog-test",
    "catalog_display_name": "Catalog Test",
    "effective_date": "2027-05-24",
    "course_search_configuration_id": "search-test",
}


class CourseDogCatalogTests(unittest.TestCase):
    def test_search_request_uses_observed_read_only_endpoint_shape(self):
        with patch("coursedog_catalog.request_json", return_value={}) as request:
            search_page(BERKELEY, META, CONFIG["api_base"], skip=500, limit=500)
        args, kwargs = request.call_args
        parts = urlsplit(args[0])
        query = parse_qs(parts.query)
        self.assertEqual(parts.path, "/api/v1/cm/ucberkeley_peoplesoft/courses/search/%24filters")
        self.assertEqual(query["catalogId"], ["catalog-test"])
        self.assertEqual(query["skip"], ["500"])
        self.assertEqual(query["limit"], ["500"])
        body = kwargs["body"]
        self.assertEqual(body["filters"][0]["filters"], BERKELEY["filters"])
        self.assertEqual(kwargs["method"], "POST")

    def test_normalizes_course_with_official_subject_and_source(self):
        row = {
            "id": "123-2026", "code": "CS 10", "longName": "Intro to Computing",
            "description": "A course description.", "subjectCode": "COMPSCI",
            "department": "", "departments": [{"sisId": "COMPSCI", "name": "Computer Science"}],
            "career": "Undergraduate", "status": "Active", "courseGroupId": "group-1",
        }
        course = normalize_course(row, BERKELEY, META, "2026-09-27")
        self.assertEqual(course["course_record_id"], "123-2026")
        self.assertEqual(course["title"], "Intro to Computing")
        self.assertEqual(course["catalog_department"], "Computer Science")
        self.assertEqual(course["departments"], [{"sisId": "COMPSCI", "name": "Computer Science"}])
        self.assertEqual(course["source_url"], BERKELEY["root_url"] + "/courses")
        self.assertEqual(course["term_offerings"], [])
        self.assertFalse(course["knowledge_processed"])

    def test_paginates_from_server_list_length_and_preserves_every_record(self):
        pages = [
            {"skip": 0, "limit": 2, "listLength": 3,
             "data": [{"id": "a", "code": "A"}, {"id": "b", "code": "B"}]},
            {"skip": 2, "limit": 2, "listLength": 3, "data": [{"id": "c", "code": "C"}]},
        ]
        with patch("coursedog_catalog.load_catalog_metadata", return_value=META), \
             patch("coursedog_catalog.search_page", side_effect=pages) as search:
            result = fetch_catalog(BERKELEY, CONFIG["api_base"], limit=2, delay=0,
                                   checked_on="2026-09-27")
        self.assertEqual([row["course_record_id"] for row in result["courses"]], ["a", "b", "c"])
        self.assertEqual([call.kwargs["skip"] for call in search.call_args_list], [0, 2])

    def test_rejects_catalog_changes_mid_pagination(self):
        pages = [
            {"skip": 0, "limit": 2, "listLength": 3,
             "data": [{"id": "a"}, {"id": "b"}]},
            {"skip": 2, "limit": 2, "listLength": 4, "data": [{"id": "c"}, {"id": "d"}]},
        ]
        with patch("coursedog_catalog.load_catalog_metadata", return_value=META), \
             patch("coursedog_catalog.search_page", side_effect=pages):
            with self.assertRaisesRegex(CatalogFetchError, "changed during pagination"):
                fetch_catalog(BERKELEY, CONFIG["api_base"], limit=2, delay=0,
                              checked_on="2026-09-27")


if __name__ == "__main__":
    unittest.main()
