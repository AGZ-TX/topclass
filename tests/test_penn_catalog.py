import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from penn_catalog import extract_metadata, normalize_block


class PennCatalogTests(unittest.TestCase):
    def test_normalizes_code_title_description_terms_and_credit(self):
        row = normalize_block(
            "\nACCT\u00a01010  Accounting and Financial Reporting\n"
            "An introduction to financial accounting.\nFall or Spring1 Course Unit\n",
            {"label": "Accounting (ACCT)", "url": "https://catalog.upenn.edu/courses/acct/"},
            "2026-09-27",
        )
        self.assertEqual(row["code"], "ACCT 1010")
        self.assertEqual(row["title"], "Accounting and Financial Reporting")
        self.assertEqual(row["catalog_department"], "Accounting")
        self.assertEqual(row["catalog_term_labels"], ["Fall or Spring"])
        self.assertEqual(row["credits"]["catalog_course_units"], "1")

    def test_extracts_cross_listing_and_prerequisite_text(self):
        metadata = extract_metadata(
            "Description text. SpringAlso Offered As: BEPP 2110"
            "Mutually Exclusive: ACCT 7410Prerequisite: ACCT 10101 Course Unit"
        )
        self.assertIn("Spring", metadata["catalog_term_labels"])
        self.assertEqual(metadata["also_offered_as"], ["BEPP 2110"])
        self.assertIn("ACCT 1010", metadata["prerequisites"])

    def test_does_not_invent_a_term_when_catalog_does_not_state_one(self):
        metadata = extract_metadata("A general course description.1 Course Unit")
        self.assertEqual(metadata["catalog_term_labels"], [])
        self.assertEqual(metadata["offering_status"], "not-stated-in-catalog")


if __name__ == "__main__":
    unittest.main()
