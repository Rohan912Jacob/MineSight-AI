import tempfile
import unittest
from pathlib import Path
import pymupdf
from evaluation.discover_tables_112 import scan
from src.table_discovery import discover, numeric


class Tables(unittest.TestCase):
    def setUp(self):
        self.doc = pymupdf.open()
        self.addCleanup(self.doc.close)
        self.page = self.doc.new_page()

    def populate(self, grid=False, count=3):
        p = self.page
        if grid:
            for x in (50,150,250,350):
                p.draw_line((x,50),(x,150))
            for y in range(50,151,25):
                p.draw_line((50,y),(350,y))
        for i,row in enumerate([("Metal","Annual","Quarter"),("Zinc","321","72"),
                                ("Tin","210","60"),("Lead","187","43")][:count+1]):
            for j,cell in enumerate(row):
                p.insert_text((60+100*j,67+25*i),cell)

    def test_grid_once(self):
        self.populate(True)
        t, = discover(self.page)
        self.assertEqual(t["method"],"ruled")
        self.assertEqual(t["rows"][1][1],"321")

    def test_borderless(self):
        self.populate()
        t, = discover(self.page)
        self.assertEqual(t["method"],"aligned_words")
        self.assertEqual(len(t["word_boxes"]),3)
        self.assertEqual(t["status"],"unverified")

    def test_short(self):
        self.populate(count=2)
        self.assertFalse(list(discover(self.page)))

    def test_numbers(self):
        for s in ("1,205.6","−11%","7 - 11","(12)"):
            self.assertTrue(numeric(s))
        self.assertFalse(numeric("FY25"))

    def test_prose(self):
        self.page.insert_text((50,100),"First shipment in 2025. Production grew by 5 percent.")
        self.assertFalse(list(discover(self.page)))

    def test_scan(self):
        self.populate()
        self.doc.new_page()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"test.pdf"
            self.doc.save(path)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                scan(path,"incorrect")
            r = scan(path)
            self.assertEqual(r["no_words"],[2])
            self.assertEqual(r["candidates"][0]["page"],1)
            self.assertEqual(path.read_bytes(),before)
