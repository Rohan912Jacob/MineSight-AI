import unittest
from src.operation_links import annotate

A = ["Vale North (50% share)",""]
D = ["Copper (kt)","12"]


def run(grid,refs=None,context=None):
    tables = [dict(page=1,table=1,raw_rows=grid),dict(page=8,table=2,raw_rows=refs or [A])]
    rows = [dict(page=1,table=1,row=len(grid),section_context=context,raw_value="12")]
    return annotate(tables,rows)[0]


class Names(unittest.TestCase):
    def test_heading(self):
        r=run([["Vale North (non-operated)(a)",""],D])
        link=r["operation_link"]
        self.assertEqual(link["references"][0]["page"],8)
        self.assertNotIn("share_percent",link)
        self.assertIsNone(r["section_context"])
        self.assertEqual(r["raw_value"],"12")

    def test_explicit(self):
        self.assertIsNone(run([["Vale North","12"]],context={"share_percent":"50"})["operation_link"])

    def test_inline(self):
        self.assertEqual(run([["Vale North","12"]])["operation_link"]["method"],"row_name")

    def test_conflict(self):
        self.assertIsNone(run([["Vale North","12"]],[A,["Vale North (60% share)"]])["operation_link"])

    def test_reset(self):
        for boundary in (["Vale East",""],["Total","4"],["",""],["Other (44% share)",""]):
            self.assertIsNone(run([["Vale North",""],boundary,D])["operation_link"])

    def test_no_partial(self):
        for name in ("Vale","Vale Northern","Vale North West","Vale North 2","Vale North and Vale East"):
            self.assertIsNone(run([[name,"12"]])["operation_link"])

    def test_no_cross_table(self):
        self.assertIsNone(run([D])["operation_link"])
