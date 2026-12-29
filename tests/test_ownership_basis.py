"""Regression tests for ownership basis recognition."""

import unittest

from src.intent_validator import extract_basis


class OwnershipBasisTests(unittest.TestCase):

    def test_full_basis(self):

        self.assertEqual(
            extract_basis(
                "BHP WAIO production on a 100% basis"
            ),
            "100%"
        )

    def test_full_basis_words(self):

        self.assertEqual(
            extract_basis(
                "Samarco production on a 100 percent basis"
            ),
            "100%"
        )

    def test_reported_excluding_full_basis(self):

        self.assertEqual(
            extract_basis(
                "What was BHP's reported WAIO iron ore "
                "production in FY25, excluding the 100% basis?"
            ),
            "reported"
        )

    def test_reported_instead_of_full_basis(self):

        self.assertEqual(
            extract_basis(
                "Show WAIO reported production "
                "instead of the 100% basis"
            ),
            "reported"
        )

    def test_attributable(self):

        self.assertEqual(
            extract_basis(
                "BHP attributable iron ore production"
            ),
            "attributable"
        )

    def test_fortescue_share(self):

        self.assertEqual(
            extract_basis(
                "What was FMG's share of Q4 FY25 shipments?"
            ),
            "attributable"
        )

    def test_rio_own_share(self):

        self.assertEqual(
            extract_basis(
                "What was Rio Tinto's own share "
                "of Pilbara production?"
            ),
            "attributable"
        )

    def test_consolidated(self):

        self.assertEqual(
            extract_basis(
                "Rio Tinto consolidated copper production"
            ),
            "consolidated"
        )

    def test_attributable_excluding_full(self):

        self.assertEqual(
            extract_basis(
                "Show attributable production "
                "rather than the 100% basis"
            ),
            "attributable"
        )

    def test_full_excluding_attributable(self):

        self.assertEqual(
            extract_basis(
                "Show 100% production "
                "instead of attributable production"
            ),
            "100%"
        )

    def test_unspecified(self):

        self.assertIsNone(
            extract_basis(
                "What was BHP's copper production in FY25?"
            )
        )

    def test_exclusion_without_alternative(self):

        self.assertIsNone(
            extract_basis(
                "Show WAIO production excluding the 100% basis"
            )
        )

    def test_unicode_apostrophe(self):

        self.assertEqual(
            extract_basis(
                "What was Fortescue’s share of shipments?"
            ),
            "attributable"
        )


if __name__ == "__main__":
    unittest.main()