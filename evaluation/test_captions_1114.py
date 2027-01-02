import unittest
import pymupdf
from evaluation.review_captions_1114 import replay
from src.operation_links import exact,names,links
from src.table_captions import add_captions,match_heading

T=dict(page=2,table=2,raw_rows=[["North River (45% share)",""]])
REF=names([T])


class Captions(unittest.TestCase):
    def test_units(self):
        for u in ("kt","Mt","oz"):
            self.assertEqual(exact("North River ("+u+")",REF),"north river")

    def test_footnote(self):
        t=dict(raw_rows=[["North River20",""],["Metal","3"]])
        self.assertEqual(links(t,REF)[2]["operation_candidate"],"North River")

    def test_numbers(self):
        for s in ("North River 2","North River2026","North River West"):
            self.assertIsNone(exact(s,REF))

    def test_conflict(self):
        self.assertIsNone(match_heading("NORTH RIVER (50% SHARE)",REF))

    def test_digest(self):
        with self.assertRaises(ValueError):
            replay(dict(digest="wrong"),b"changed")

    def sample(self,heading):
        t=dict(page=1,table=1,bbox=[45,100,430,200],headers=[["Group share","FY34"]],
               raw_rows=[["Group share","FY34"],["Tin","20"],["Other site",""],["Lead","50"]])
        rows=[dict(page=1,table=1,row=n,section_context=None,operation_link=None) for n in (2,4)]
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((50,85),heading)
            add_captions(pdf,[t,T],rows)
        return [r["operation_link"] for r in rows]

    def test_boundary(self):
        a,b=self.sample("NORTH RIVER (45% SHARE)")
        self.assertEqual(a["operation_candidate"],"North River")
        self.assertNotIn("share_percent",a)
        self.assertIsNone(b)

    def test_prose(self):
        self.assertEqual(self.sample("North River had higher sales."),[None,None])
