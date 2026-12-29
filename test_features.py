import unittest
import features as f

class Features(unittest.TestCase):
    def test_release(self):
        self.assertTrue(f.newer({'tag_name':'v3.10.0'},'3.2.0'))
        self.assertFalse(f.newer({'tag_name':'v3.2.0'},'3.2.0'))
        for item in ({'tag_name':'v4.0.0','prerelease':True},{'tag_name':'https://example.org'},{'draft':True}):
            with self.assertRaises(ValueError):f.newer(item,'3.2.0')
    def test_series(self):
        t={}
        for bad in (None,0,-1,float('nan')):f.record(t,'a',0,'有货',bad)
        f.record(t,'a',0,'待核实',100)
        self.assertFalse(t)
        for i in range(600):f.record(t,'a',i*3600,'有货',i+1)
        f.record(t,'b',1,'有货',2)
        self.assertEqual(len(t['prices']['a']),500)
        self.assertEqual(t['prices']['a'][-1][1],600)
        self.assertEqual(t['prices']['b'],[[1,2]])
        f.record(t,'b',2,'有货',2)
        self.assertEqual(len(t['prices']['b']),1)
