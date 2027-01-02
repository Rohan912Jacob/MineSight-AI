import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
import pymupdf
from evaluation.audit_ingestion_111 import audit, snapshot, signature, report_path


class Ingestion(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((60,60), "Example ore 123 kt")
            raw = pdf.tobytes()
        key = hashlib.sha256(raw).hexdigest()
        self.name = key+".pdf"
        doc = dict(document_id=key,filename=self.name,company="Example",page_count=1)
        self.path = report_path(doc,self.root)
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(raw)
        self.docs = {self.name:doc}
        self.rows = [dict(filename=self.name,content_type="text",text="Example ore",page_number=1)]
        self.facts = [(self.name,"Example",1)]

    def check(self):
        return audit(self.rows,self.docs,self.facts,self.root)[0]

    def test_complete(self):
        self.assertEqual(self.check()["flags"],[])

    def test_registered_only(self):
        self.rows.clear()
        self.facts.clear()
        self.assertEqual(self.check()["flags"],["not indexed","no SQLite facts"])

    def test_text_only(self):
        self.facts.clear()
        self.assertEqual(self.check()["searchable"],1)
        self.assertEqual(self.check()["flags"],["no SQLite facts"])

    def test_modified_pdf(self):
        self.path.write_bytes(b"changed")
        self.assertIn("PDF digest mismatch",self.check()["flags"])

    def test_unknown(self):
        self.docs.clear()
        self.assertIn("unregistered reference",self.check()["flags"])

    def test_wrong_source(self):
        self.facts = [(self.name,"Other",2)]
        self.rows[0]["page_number"] = 2
        self.assertEqual(len(self.check()["flags"]),3)

    def test_snapshot(self):
        path = self.root/"facts.db"
        self.assertEqual(snapshot(path,self.rows),("absent",[]))
        self.assertFalse(path.exists())
        db = sqlite3.connect(path)
        try:
            db.executescript("CREATE TABLE facts(filename,company,page); CREATE TABLE snapshot(digest);")
            db.execute("INSERT INTO snapshot VALUES (?)",(signature(self.rows),))
            db.executemany("INSERT INTO facts VALUES (?,?,?)",self.facts)
            db.commit()
        finally:
            db.close()
        before = path.read_bytes()
        self.assertEqual(snapshot(path,self.rows),("current",self.facts))
        self.assertEqual(snapshot(path,[])[0],"stale")
        self.assertEqual(path.read_bytes(),before)
