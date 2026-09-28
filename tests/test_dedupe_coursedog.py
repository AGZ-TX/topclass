import sys
import json
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from dedupe_coursedog import deduplicate, write_output


def source(key, scope):
    return {
        "key": key, "institution": "UC Berkeley", "catalog_scope": scope,
        "catalog_display_name": scope, "catalog_id": key, "effective_date": "2027-05-24",
        "checked_on": "2026-09-27", "root_url": "https://example.edu/" + key,
    }


def row(catalog_key, scope, record_id="R1", code="CS 1", title="Intro"):
    src = source(catalog_key, scope)
    return {
        "course_record_id": record_id, "code": code, "title": title,
        "catalog_department": "", "departments": [{"name": "Computer Science"}],
        "career": "Undergraduate", "catalog_key": catalog_key,
        "catalog_scope": scope, "catalog_name": scope, "catalog_id": catalog_key,
        "source_url": src["root_url"] + "/courses",
    }


class CourseDeduplicationTests(unittest.TestCase):
    def test_merges_only_identical_records_and_preserves_source_views(self):
        ug = source("berkeley-undergraduate", "Undergraduate catalog")
        grad = source("berkeley-graduate", "Graduate catalog")
        shared_ug = row(ug["key"], ug["catalog_scope"])
        shared_grad = row(grad["key"], grad["catalog_scope"])
        other = row(ug["key"], ug["catalog_scope"], record_id="R2", code="CS 2", title="Systems")
        conflict = row(grad["key"], grad["catalog_scope"], record_id="R1", code="CS 9", title="Different")
        snapshots = [
            {"source": ug, "courses": [shared_ug, dict(shared_ug), other]},
            {"source": grad, "courses": [shared_grad, conflict]},
        ]
        records, summary = deduplicate(snapshots)
        self.assertEqual(len(records), 3)
        self.assertEqual(summary["raw_source_records"], 5)
        self.assertEqual(summary["exact_duplicate_rows_removed_within_views"], 1)
        self.assertEqual(summary["identical_records_merged_across_catalog_views"], 1)
        merged = next(record for record in records if record["title"] == "Intro")
        self.assertEqual({view["catalog_key"] for view in merged["catalog_views"]},
                         {"berkeley-undergraduate", "berkeley-graduate"})
        self.assertEqual(merged["catalog_department"], "Computer Science")
        self.assertEqual(merged["source_duplicate_observations"], [
            {"catalog_key": "berkeley-undergraduate", "extra_rows": 1}
        ])

    def test_manifest_stores_counts_not_a_second_copy_of_course_data(self):
        ug = source("berkeley-undergraduate", "Undergraduate catalog")
        records, summary = deduplicate([{"source": ug, "courses": [row(ug["key"], ug["catalog_scope"])]}])
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "inventory"
            write_output(out, records, summary)
            manifest = json.loads((out / "manifest.json").read_text())
            self.assertNotIn("courses", manifest)
            self.assertEqual(manifest["unique_course_records"], 1)


if __name__ == "__main__":
    unittest.main()
