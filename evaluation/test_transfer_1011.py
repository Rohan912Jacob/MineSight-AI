"""Validate the synthetic fixtures and scoring without model access."""
import unittest
from evaluation.transfer_1011 import BANK, R, CAT, score
from src.catalogue_math import calculate
from src.catalogue_executor import execute_request


def sample(i):
    case = BANK[i]
    _, label, pages, unit, value = case
    targets = []
    for p in pages or [{20:5,21:1,22:15,23:11}[i]]:
        t = {k:R[p][k] for k in ("company","operation","period","basis","product","metric")}
        if i == 21:
            t["basis"] = None
        if i in (20,22,23):
            t["period"] = {20:None,22:"2044",23:"Q1 2031"}[i]
        targets.append(dict(t,requested_unit=unit if unit in ("t","kt","Mt") else None))
    request = dict(targets=targets, unresolved=[])
    if value is not None:
        request["operator"] = label
        result = calculate(request,CAT)
    else:
        request["action"] = label if pages else "lookup"
        result = execute_request(request,CAT)
    return case, request, result


class Screen(unittest.TestCase):
    def test_bank(self):
        self.assertEqual(len(set(c[0] for c in BANK)),24)
        for i in range(len(BANK)):
            with self.subTest(case=i+1):
                self.assertTrue(all(score(*sample(i)).values()))

    def test_action_separate(self):
        c,q,r = sample(8)
        q["action"] = "lookup"
        checks = score(c,q,r)
        self.assertTrue(checks["outcome"])
        self.assertFalse(checks["raw_label"])

    def test_swapped_values(self):
        c,q,r = sample(8)
        a,b = r["records"]
        a["value"],b["value"] = b["value"],a["value"]
        self.assertFalse(score(c,q,r)["outcome"])

    def test_source(self):
        c,q,r = sample(1)
        r["records"][0]["sources"][0]["page"] = 1
        self.assertFalse(score(c,q,r)["outcome"])

    def test_guess(self):
        self.assertFalse(score(BANK[21],*sample(1)[1:])["outcome"])

    def test_wrong_sign(self):
        c,q,r = sample(18)
        r["value"] = "10"
        self.assertFalse(score(c,q,r)["outcome"])

    def test_missing_operand(self):
        c,q,r = sample(8)
        r["records"].pop()
        self.assertFalse(score(c,q,r)["outcome"])
