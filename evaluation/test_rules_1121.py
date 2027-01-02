"""Simulate a backend that returns borderless text for a lines query."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from src.table_discovery import discover, supported, join_rules


class RuleTests(unittest.TestCase):
    def inferred(self, count):
        page = Mock(number=0)
        page.get_drawings.return_value = [
            dict(color=(0,0,0), items=[("l",SimpleNamespace(x=0,y=y),
                                          SimpleNamespace(x=400,y=y))])
            for y in (200,230)]
        table = Mock(bbox=(60,50,300,145))
        table.extract.return_value = [["Metal","Annual","Quarter"],["Zinc","321","72"],
                                      ["Tin","210","60"],["Lead","187","43"]][:count+1]
        page.find_tables.return_value.tables = [table]
        page.get_text.return_value = [(x,y,x+20,y+10,w) for y,row in
                                      zip((55,80,105,130),table.extract.return_value)
                                      for x,w in zip((60,160,260),row)]
        return list(discover(page))

    def test_three_rows_use_alignment(self):
        t, = self.inferred(3)
        self.assertEqual(t["method"],"aligned_words")

    def test_two_rows_rejected(self):
        self.assertEqual(self.inferred(2),[])

    def test_single_strip(self):
        self.assertFalse(supported((0,0,100,100),[(0,30,0,100),(0,31,0,100)]))

    def test_vertical_lines(self):
        self.assertTrue(supported((0,0,100,100),[(1,30,0,100),(1,70,0,100)]))

    def test_fragmented_borders(self):
        parts = [(0,y,x,x+19) for y in (10,80) for x in range(0,100,20)]
        self.assertTrue(supported((0,0,100,100),list(join_rules(parts))))
