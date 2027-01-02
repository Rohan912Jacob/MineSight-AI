import json
import unittest
from unittest.mock import Mock
from src.table_context import review
from evaluation.context_114 import analyse


class Context(unittest.TestCase):
    def setUp(self):
        self.t = dict(page=2,bbox=[],partial=[dict(row=3,label="North shipments",
                      raw_value="90",unit="kt",commodity=None)])
        self.options = [dict(page=2,text="North zinc shipments",commodity="zinc")]

    def run_choice(self, *pairs):
        response = dict(answer=json.dumps(dict(choices=list(pairs))))
        return review(self.t,self.options,Mock(return_value=response))

    def test_preserve(self):
        r = self.run_choice(dict(row=3,id=1))
        self.assertEqual(r["cells"][0]["suggestion"],self.options[0])
        self.assertEqual(r["cells"][0]["raw_value"],"90")
        self.assertIsNone(r["cells"][0]["commodity"])
        self.assertNotIn("suggestion",self.t["partial"][0])

    def test_wrong_id(self):
        with self.assertRaises(ValueError):
            self.run_choice(dict(row=3,id=5))

    def test_wrong_row(self):
        with self.assertRaises(ValueError):
            self.run_choice(dict(row=9,id=1))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            self.run_choice(dict(row=3,id=0),dict(row=3,id=1))

    def test_invented_field(self):
        with self.assertRaises(ValueError):
            self.run_choice(dict(row=3,id=1,value="999"))

    def test_abstain(self):
        self.assertNotIn("suggestion",self.run_choice(dict(row=3,id=0))["cells"][0])

    def test_company_only(self):
        self.t["partial"][0]["label"]="North share"
        self.assertEqual(review(self.t,self.options,Mock(),"North")["calls"],0)

    def test_weak(self):
        self.t["partial"][0]["label"]="Boric oxide equivalent"
        self.options[0]["text"]="Zinc equivalent"
        self.assertEqual(review(self.t,self.options,Mock())["calls"],0)

    def test_digest(self):
        with self.assertRaises(ValueError):
            analyse(dict(digest="wrong"),b"changed",None)

    def test_multiple(self):
        self.options[0]["text"]="North zinc and gold shipments"
        self.assertEqual(review(self.t,self.options,Mock())["calls"],0)
