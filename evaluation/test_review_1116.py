import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import pymupdf
from evaluation.probe_pdf_118 import demo,probe
from evaluation.review_captions_1114 import replay
from evaluation.review_1116 import build, hint, locate


class Review(unittest.TestCase):
    def setUp(self):
        self.doc=pymupdf.open()
        self.addCleanup(self.doc.close)
        self.page=self.doc.new_page()
        self.page.insert_text((50,80),"3,727")
        self.t=dict(bbox=[25,40,300,190])

    def test_unique(self):
        self.page.insert_text((50,220),"3,727")
        self.assertEqual(len(locate(self.page,self.t,"3,727")),4)

    def test_repeat(self):
        self.page.insert_text((50,110),"3,727")
        self.assertIsNone(locate(self.page,self.t,"3,727"))

    def test_no_partial(self):
        self.assertIsNone(locate(self.page,self.t,"727"))

    def test_hint(self):
        self.assertEqual(hint("Production summary","unknown"),"production")
        self.assertIsNone(hint("Production summary","sales"))
        self.assertIsNone(hint("Production and sales","unknown"))

    def test_mismatch(self):
        pdf=self.doc.tobytes()
        run=json.dumps(dict(pdf_digest=hashlib.sha256(pdf).hexdigest(),probe_digest="bad"))
        with self.assertRaises(ValueError):
            build(run.encode(),pdf,b"{}")

    def test_full(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"demo.pdf"
            demo(path)
            pdf=path.read_bytes()
            doc=probe(path)
            raw=json.dumps(doc).encode()
            rows,_=replay(doc,pdf)
            run=json.dumps(dict(pdf_digest=doc["digest"],rows=rows,
                                probe_digest=hashlib.sha256(raw).hexdigest())).encode()
            html=build(run,pdf,raw)
            self.assertIn('"box": [',html)
            self.assertNotIn("__PAYLOAD__",html)
