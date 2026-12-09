import unittest, tempfile, json, hashlib
from pathlib import Path
from benchmark_provenance import verify_evidence

class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        item=dict(date='2026-12-02',scope='total_market',contract_count=2,turnover='100.01')
        raw=json.dumps(item).encode()
        (self.root/'sample.json').write_bytes(raw)
        self.source=dict(item,origin='test',url='https://test.example/data',evidence_file='sample.json',sha256=hashlib.sha256(raw).hexdigest())
        self.registry={'test':dict(approved=True,hostname='test.example',permission_reference='synthetic fixture')}
    def test_valid(self):
        self.assertTrue(verify_evidence(self.source,self.registry,self.root))
    def test_unapproved(self):
        with self.assertRaisesRegex(ValueError,'not approved'):
            verify_evidence(self.source,{},self.root)
    def test_host(self):
        with self.assertRaisesRegex(ValueError,'host mismatch'):
            verify_evidence(dict(self.source,url='https://other.example'),self.registry,self.root)
    def test_corruption(self):
        (self.root/'sample.json').write_bytes(b'corrupted')
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            verify_evidence(self.source,self.registry,self.root)
    def test_escape(self):
        with self.assertRaisesRegex(ValueError,'outside archive'):
            verify_evidence(dict(self.source,evidence_file='../outside.json'),self.registry,self.root)
    def test_count(self):
        with self.assertRaisesRegex(ValueError,'contract_count'):
            verify_evidence(dict(self.source,contract_count=3),self.registry,self.root)
    def test_turnover(self):
        with self.assertRaisesRegex(ValueError,'turnover mismatch'):
            verify_evidence(dict(self.source,turnover='100.02'),self.registry,self.root)
