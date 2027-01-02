import unittest
from src.table_semantics import interpret_table, header


def read(label="Zinc (kt)", period="FY28", value="54", title="Production"):
    return interpret_table(dict(method="ruled",page=2,bbox=[0,0,100,80],
                                rows=[[title,period],[label,value]]))


class Semantics(unittest.TestCase):
    def test_trace(self):
        r = read()["proposals"][0]
        self.assertEqual((r["row"],r["column"],r["commodity"],r["raw_value"]),(2,2,"zinc","54"))

    def test_quarter(self):
        self.assertEqual(header("Q3 FY28"),"Q3 FY28")
        self.assertEqual(read(period="Q4\n2028")["proposals"][0]["period"],"Q4 2028")

    def test_range(self):
        r = read(period="2029 guidance1",value="45 – 63")["proposals"][0]
        self.assertTrue(r["guidance"])
        self.assertEqual(r["raw_value"],"45 – 63")

    def test_scales(self):
        for scale,unit in [("Wet million tonnes","M wmt"),("‘000 tonnes","kt"),
                           ("million tonnes","Mt"),("tonnes","t"),("M wmt","M wmt")]:
            r = read("Copper",title="Production ("+scale+")")
            self.assertEqual(r["proposals"][0]["unit"],unit)

    def test_partial(self):
        r = read("Ore processed",title="Operations (M wmt)")
        self.assertEqual(r["partial"][0]["unit"],"M wmt")
        self.assertFalse(r["proposals"])

    def test_spacer(self):
        r = interpret_table(dict(method="ruled",page=1,bbox=[],rows=[
            ["Mining (kt)","FY30",""],["Tin","","9"],["Gold","","7"]]))
        self.assertEqual(len(r["proposals"]),2)

    def test_merged(self):
        self.assertFalse(read("Copper (kt) 12 15 16")["proposals"])
        self.assertFalse(read(value="15 27")["proposals"])

    def test_no_guess(self):
        for p in ["vs FY25","Q4 2025 vs Q4 2024","2025 2026 guidance","H1 2027",""]:
            self.assertFalse(read(period=p)["proposals"])
        self.assertFalse(read("Tin")["proposals"])
        self.assertFalse(read("Zinc (kt)",value="7%")["proposals"])

    def test_aligned(self):
        r=interpret_table(dict(page=1,bbox=[],method="aligned_words",rows=[]))
        self.assertFalse(r["proposals"])
