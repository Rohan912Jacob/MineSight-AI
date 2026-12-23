import unittest
import json
from .evaluate_minesight import matches,score,HERE,SMOKE

class Checks(unittest.TestCase):
    def test_values(self):
        self.assertTrue(matches("2016.7 kt","**2,016.7 kilotonnes**"))
        self.assertTrue(matches("263 Mt","263.0 million tonnes"))
        self.assertFalse(matches("263 Mt","1263.0 Mt"))
        self.assertFalse(matches("263 Mt","263 kt"))
        self.assertFalse(matches("2016.7 kt","2,017 kt"))
        self.assertFalse(matches("11%","-11%"))

    def test_range(self):
        self.assertTrue(matches("1800..2000 kt","1,800 – 2,000 kt"))
        self.assertFalse(matches("1800..2000 kt","1,800 kt"))

    def test_coverage(self):
        c={'values':[],'pages':{'BHP':[1],'Rio Tinto':[1]},'category':'comparison'}
        result=dict(answer='Claim [4]',sources=[dict(company='BHP',page_number=1)])
        s=score(c,result)
        self.assertTrue(s['page_hit_at_5'])
        for name in ['company_scope','all_companies_page_hit_at_5','citation_ids_in_range']:
            self.assertFalse(s[name])
        self.assertEqual(score(c,dict(answer='direct')),{})

    def test_structure(self):
        c=json.loads((HERE/'minesight_cases.json').read_text(encoding='utf-8'))
        self.assertEqual(sum(bool(x['setup']) for x in c),5)
        self.assertEqual(sum(x['id'] in SMOKE for x in c),8)
        self.assertEqual(sum(x['split']=='variant' for x in c),30)
