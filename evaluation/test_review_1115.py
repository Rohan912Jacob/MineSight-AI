import hashlib
import json
import unittest
import pymupdf
from evaluation.review_1115 import build


class Review(unittest.TestCase):
    def setUp(self):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((30,60),"Test operation")
            self.pdf=pdf.tobytes()
        self.row=dict(page=1,table=1,row=2,column=2,label="</script><test>",
                      section_context=None,operation_link=None)
        self.doc=dict(pdf_digest=hashlib.sha256(self.pdf).hexdigest(),rows=[self.row])

    def render(self):
        return build(json.dumps(self.doc).encode(),self.pdf)

    def test_embed(self):
        html=self.render()
        self.assertNotIn("</script><test>",html)
        self.assertIn("iVBOR",html)

    def test_pdf_mismatch(self):
        self.pdf=b"changed"
        with self.assertRaises(ValueError):
            self.render()

    def test_duplicate(self):
        self.doc["rows"].append(self.row)
        with self.assertRaises(ValueError):
            self.render()

    def test_bad_page(self):
        self.row["page"]=9
        with self.assertRaises(ValueError):
            self.render()

    def test_empty(self):
        self.doc["rows"]=[]
        with self.assertRaises(ValueError):
            self.render()
