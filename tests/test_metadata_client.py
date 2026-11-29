from pathlib import Path
import importlib.util,json,unittest
p=Path(__file__).resolve().parents[1]/'cloud/pubmed_metadata.py'
s=importlib.util.spec_from_file_location('metadata',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Response:
 status_code=200;url='https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed'
 def __init__(self,d):self.data=json.dumps(d).encode();self.closed=False
 def iter_content(self,n):yield self.data
 def close(self):self.closed=True
class Tests(unittest.TestCase):
 def test_search_and_source_contract(self):
  r=Response({'esearchresult':{'count':'1','idlist':['123']}})
  p={'endpoint':'esearch','params':{'db':'pubmed','retmode':'json','retmax':30,'term':'fixture','sort':'pub date'},'save_raw':False}
  def get(url,**kwargs):self.assertEqual(kwargs['timeout'],(10,30));self.assertIs(kwargs['stream'],True);return r
  result=m.execute(p,get);self.assertEqual(result['summary']['idlist'],['123']);self.assertIs(result['sources'][0]['supports_claim'],False);self.assertTrue(r.closed)
 def test_summary_and_no_unrequested_id(self):
  p={'endpoint':'esummary','params':{'db':'pubmed','retmode':'json','id':'123,124'},'save_raw':False}
  r=Response({'result':{'123':{'title':'Technical fixture'},'124':{'title':'Technical fixture two'}}})
  self.assertEqual(len(m.execute(p,lambda *a,**kw:r)['summary']),2)
  with self.assertRaises(ValueError):m.execute(p,lambda *a,**kw:Response({'result':{'123':{'title':'One'},'124':{'title':'Two'},'125':{'title':'Unrequested'}}}))
  with self.assertRaises(ValueError):m.execute(p,lambda *a,**kw:Response({'result':{'123':{'title':'Incomplete'}}}))
 def test_invalid_requests_never_access_network(self):
  bad=[{}, {'endpoint':'efetch'}, {'endpoint':'esearch','params':{'db':'gene','retmode':'json'}},
   {'endpoint':'esearch','params':{'db':'pubmed','retmode':'json','retmax':31,'term':'x'},'save_raw':False},
   {'endpoint':'esummary','params':{'db':'pubmed','retmode':'json','id':'123,123'},'save_raw':False},
   {'endpoint':'esummary','params':{'db':'pubmed','retmode':'json','id':'123','api_key':'not-real'},'save_raw':False}]
  for p in bad:
   with self.subTest(p=p),self.assertRaises(ValueError):m.execute(p,lambda *a,**kw:self.fail('network called'))
 def test_oversize_response_rejected_closed(self):
  r=Response({'esearchresult':{}});r.data=b'x'*(m.MAX_RESPONSE_BYTES+1)
  p={'endpoint':'esearch','params':{'db':'pubmed','retmode':'json','retmax':30,'term':'fixture'},'save_raw':False}
  with self.assertRaises(ValueError):m.execute(p,lambda *a,**kw:r)
  self.assertTrue(r.closed)
if __name__=='__main__':unittest.main(verbosity=2)
