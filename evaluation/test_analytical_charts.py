"""Offline regression tests for MineSight analytical charts."""

import unittest

from decimal import Decimal

from src.analytical_charts import (
    build_analytical_chart,
    prepare_chart_records,
    compatible_records,
    COMPANY_COLOURS,
    POSITIVE_COLOUR,
    NEGATIVE_COLOUR,
)


def observation(
    company="BHP",
    operation="Group",
    value="2016.7",
    metric="production",
    product="Copper",
    unit="kt",
    period="FY25",
    basis="reported",
    ending="30 Jun 2025"
):
    """Create a synthetic analytical observation."""

    return {
        "company": company,
        "operation": operation,
        "product": product,
        "metric": metric,
        "period": period,
        "ending": ending,
        "basis": basis,
        "value": (
            Decimal(value)
            if value is not None
            else None
        ),
        "unit": unit,
        "display_unit": unit,
        "page": 1,
        "filename": "test_report.pdf"
    }


def analytical_result(
    records,
    metric="production",
    calculation="ranking"
):
    """Create a synthetic analytical response."""

    return {
        "engine": "analytical_calculation",
        "calculation": calculation,
        "commodity": "Copper",
        "metric": metric,
        "records": records
    }


class AnalyticalChartTests(unittest.TestCase):

    def test_company_comparison(self):

        records = [
            observation(),
            observation(
                company="Rio Tinto",
                value="883",
                period="2025",
                basis="consolidated",
                ending="31 Dec 2025"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(records)
        )

        self.assertIsNotNone(fig)

        self.assertEqual(
            fig.data[0].type,
            "bar"
        )

        self.assertEqual(
            list(fig.data[0].x),
            [2016.7, 883.0]
        )

    def test_company_colours(self):

        records = [
            observation(),
            observation(
                company="Rio Tinto",
                value="883"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(records)
        )

        self.assertEqual(
            list(fig.data[0].marker.color),
            [
                COMPANY_COLOURS["BHP"],
                COMPANY_COLOURS["Rio Tinto"]
            ]
        )

    def test_operation_ranking(self):

        records = [
            observation(
                operation="Escondida",
                value="1304.9"
            ),
            observation(
                operation="Pampa Norte",
                value="267.6"
            ),
            observation(
                operation="Antamina",
                value="118.9"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(records)
        )

        self.assertEqual(
            list(fig.data[0].y),
            [
                "Escondida",
                "Pampa Norte",
                "Antamina"
            ]
        )

    def test_growth_colours(self):

        records = [
            observation(
                operation="Antamina",
                value="-17",
                metric="growth",
                unit="%"
            ),
            observation(
                operation="Escondida",
                value="16",
                metric="growth",
                unit="%"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(
                records,
                metric="growth"
            )
        )

        self.assertEqual(
            list(fig.data[0].marker.color),
            [
                NEGATIVE_COLOUR,
                POSITIVE_COLOUR
            ]
        )

    def test_contribution_chart(self):

        records = [
            observation(
                operation="Escondida",
                value="1304.9"
            ),
            observation()
        ]

        fig = build_analytical_chart(
            analytical_result(
                records,
                calculation="contribution"
            )
        )

        self.assertIsNotNone(fig)

        self.assertEqual(
            fig.data[0].type,
            "pie"
        )

        self.assertAlmostEqual(
            sum(fig.data[0].values),
            2016.7
        )

        self.assertIn(
            "64.70%",
            fig.layout.annotations[0].text
        )

    def test_difference_chart(self):

        records = [
            observation(
                operation="Pampa Norte",
                value="267.6"
            ),
            observation(
                operation="Antamina",
                value="118.9"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(
                records,
                calculation="difference"
            )
        )

        self.assertEqual(
            fig.data[0].type,
            "bar"
        )

        self.assertAlmostEqual(
            fig.data[0].x[0] - fig.data[0].x[1],
            148.7
        )

    def test_missing_values_excluded(self):

        records = [
            observation(),
            observation(
                company="Rio Tinto",
                value="883"
            ),
            observation(
                company="Fortescue",
                value=None
            )
        ]

        fig = build_analytical_chart(
            analytical_result(records)
        )

        self.assertEqual(
            len(fig.data[0].x),
            2
        )

        self.assertNotIn(
            "Fortescue",
            list(fig.data[0].y)
        )

    def test_single_observation(self):

        fig = build_analytical_chart(
            analytical_result([observation()])
        )

        self.assertIsNone(fig)

    def test_empty_observations(self):

        fig = build_analytical_chart(
            analytical_result([])
        )

        self.assertIsNone(fig)

    def test_incompatible_units(self):

        records = prepare_chart_records([
            observation(),
            observation(
                company="Rio Tinto",
                value="0.883",
                unit="Mt"
            )
        ])

        self.assertFalse(
            compatible_records(records)
        )

    def test_incompatible_commodities(self):

        records = prepare_chart_records([
            observation(),
            observation(
                product="Iron ore",
                value="263"
            )
        ])

        self.assertFalse(
            compatible_records(records)
        )

    def test_incompatible_metrics(self):

        records = prepare_chart_records([
            observation(),
            observation(
                metric="shipments",
                value="100"
            )
        ])

        self.assertFalse(
            compatible_records(records)
        )

    def test_invalid_contribution(self):

        records = [
            observation(
                operation="Escondida",
                value="3000"
            ),
            observation()
        ]

        fig = build_analytical_chart(
            analytical_result(
                records,
                calculation="contribution"
            )
        )

        self.assertIsNone(fig)

    def test_zero_denominator(self):

        records = [
            observation(
                operation="Escondida",
                value="100"
            ),
            observation(value="0")
        ]

        fig = build_analytical_chart(
            analytical_result(
                records,
                calculation="contribution"
            )
        )

        self.assertIsNone(fig)

    def test_duplicate_labels(self):

        records = [
            observation(),
            observation()
        ]

        fig = build_analytical_chart(
            analytical_result(records)
        )

        self.assertIsNone(fig)

    def test_non_finite_value(self):

        records = [
            observation(),
            observation(
                company="Rio Tinto",
                value="NaN"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(records)
        )

        self.assertIsNone(fig)

    def test_unsupported_metric(self):

        records = [
            observation(metric="profitability"),
            observation(
                company="Rio Tinto",
                metric="profitability"
            )
        ]

        fig = build_analytical_chart(
            analytical_result(
                records,
                metric="profitability"
            )
        )

        self.assertIsNone(fig)


if __name__ == "__main__":
    unittest.main()