"""Integration checks for ownership selection."""

import unittest

from src.intent_validator import extract_basis
from src.production_queries import plan
from src.query_executor import (
    matches_basis,
    filter_records
)


class BasisIntegrationTests(unittest.TestCase):

    def test_waio_exclusion(self):

        question = (
            "What was BHP's reported WAIO iron ore "
            "production in FY25, excluding the 100% basis?"
        )

        result = plan(question, "BHP")

        self.assertIsNotNone(result)

        requests, unit = result

        self.assertEqual(len(requests), 1)

        self.assertEqual(
            requests[0],
            (
                "Iron ore",
                "WAIO",
                "reported",
                "production",
                "FY25"
            )
        )

    def test_waio_full_basis(self):

        result = plan(
            "BHP WAIO iron ore production "
            "on a 100% basis FY25",
            "BHP"
        )

        self.assertIsNotNone(result)

        requests, unit = result

        self.assertEqual(
            requests[0][2],
            "100%"
        )

    def test_samarco_reported(self):

        result = plan(
            "BHP Samarco reported iron ore "
            "production FY25 excluding 100% basis",
            "BHP"
        )

        self.assertIsNotNone(result)

        requests, unit = result

        self.assertEqual(
            requests[0][2],
            "reported"
        )

    def test_both_bases_preserved(self):

        result = plan(
            "BHP steelmaking coal production "
            "both reported and 100% basis FY25",
            "BHP"
        )

        self.assertIsNotNone(result)

        requests, unit = result

        self.assertEqual(
            {row[2] for row in requests},
            {"reported", "100%"}
        )

    def test_exclusion_without_alternative(self):

        result = plan(
            "BHP WAIO iron ore production "
            "FY25 excluding 100% basis",
            "BHP"
        )

        self.assertIsNone(result)

    def test_fortescue_attributable(self):

        self.assertTrue(
            matches_basis(
                {"basis": "Fortescue share"},
                "attributable"
            )
        )

    def test_rio_attributable(self):

        self.assertTrue(
            matches_basis(
                {"basis": "Rio share"},
                "attributable"
            )
        )

    def test_consolidated(self):

        self.assertTrue(
            matches_basis(
                {"basis": "consolidated"},
                "consolidated"
            )
        )

    def test_reject_wrong_basis(self):

        self.assertFalse(
            matches_basis(
                {"basis": "100%"},
                "reported"
            )
        )

    def test_case_90_record_selection(self):

        question = (
            "What was BHP's reported WAIO iron ore "
            "production in FY25, excluding the 100% basis?"
        )

        records = [
            {
                "company": "BHP",
                "operation": "WAIO",
                "product": "Iron ore",
                "basis": "reported",
                "value": 256.6
            },
            {
                "company": "BHP",
                "operation": "WAIO",
                "product": "Iron ore",
                "basis": "100%",
                "value": 290
            }
        ]

        query_plan = {
            "companies": ["BHP"],
            "commodities": ["Iron ore"],
            "operations": ["WAIO"],
            "basis": extract_basis(question)
        }

        selected = filter_records(
            records,
            query_plan
        )

        self.assertEqual(len(selected), 1)

        self.assertEqual(
            selected[0]["value"],
            256.6
        )


if __name__ == "__main__":
    unittest.main()