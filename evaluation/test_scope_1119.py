import copy
import unittest
from src.semantic_screen import semantic
from src.table_captions import add_captions
from unittest.mock import patch


def sample(title="RIDGE (37.5% SHARE, NON-OPERATED)", label="Payable zinc production (kt)"):
    return dict(metric="production", label=label, raw_value="121.3", unit="kt",
                reporting_type="actual", header="FY31", qualifiers=["payable"],
                section_context=None, operation_link=dict(method="pdf_caption",
                local_text=title, operation_candidate="Ridge",
                references=[dict(heading="Ridge (37.5% share)")]))


class Scope(unittest.TestCase):
    def setUp(self):
        self.row = sample()
        self.title = self.row["operation_link"]["local_text"]

    def test_non_operated(self):
        original = copy.deepcopy(self.row)
        self.assertEqual(semantic(self.row,self.title), ("production","actual",[]))
        self.assertEqual(self.row,original)

    def test_actual_link_pipeline(self):
        title = "HILL (100% SHARE)"
        tables = [dict(page=1, table=1, headers=[["Company share","FY31"]],
                       raw_rows=[["Company share","FY31"],["Payable lead sales (kt)","45"]]),
                  dict(page=2, table=2, raw_rows=[["Hill (100% share)",""]])]
        row = dict(sample(), page=1, table=1, row=2, operation_link=None,
                   metric="sales", label="Payable lead sales (kt)", raw_value="45")
        with patch("src.table_captions.above",return_value=title):
            add_captions([None,None],tables,[row])
        self.assertEqual(semantic(row,title),("sales","actual",[]))

    def test_equivalent(self):
        row = sample(label="Payable copper equivalent production (kt)4")
        row["qualifiers"].append("equivalent")
        self.assertFalse(semantic(row,self.title)[2])
        self.assertIn("equivalent",row["qualifiers"])

    def test_wrong_name_or_share(self):
        for heading in ["Valley (37.5% share)", "Ridge (38% share)", "Ridge"]:
            self.row["operation_link"]["references"] = [dict(heading=heading)]
            self.assertIn("volume context conflict",semantic(self.row,self.title)[2])

    def test_ambiguous(self):
        for title in ["Hill (120% share)", "Ridge (37.5% share) and Valley",
                      "Ridge (37.5% share) costs","Ridge (0% share)"]:
            self.assertTrue(semantic(sample(title),title)[2])
        self.row["operation_link"]["references"].append(dict(heading="Ridge (20% share)"))
        self.assertTrue(semantic(self.row,self.title)[2])

    def test_missing_link(self):
        self.row["operation_link"] = None
        self.assertTrue(semantic(self.row,self.title)[2])

    def test_local_conflicts(self):
        for change in [dict(raw_value="45%"),dict(header="Ownership"),dict(unit="%"),
                       dict(label="Zinc production share (kt)"),dict(label="Zinc sales (kt)"),
                       dict(label="Zinc (kt)"),dict(label="Zinc production costs (kt)")]:
            with self.subTest(change=change):
                self.assertTrue(semantic(dict(self.row,**change),self.title)[2])
