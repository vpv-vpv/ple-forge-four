import sys,unittest,io,zipfile,json,shlex
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import harness,operators,pack,tools_ecc
from operators import compile_plan

def step(name,op,**args):return {'id':name,'op':op,'args':args,'source':'synthetic bench'}
class Virtual:
    mcp_servers=[]; workdir='/app';instruction='Compute a design';final_message=''
    def __init__(self):self.files={}
    async def read_file(self,p):return self.files[p]
    async def write_file(self,p,x):self.files[p]=x
    async def exec(self,cmd):
        src,dst=shlex.split(cmd)[-2:]; self.files[dst]=self.files.pop(src);return {'exit_code':0}

class Test(unittest.IsolatedAsyncioTestCase):
    def test_units(self):
        first=step('heat','heat',mass=[2,'kg/s'],cp=[4,'kJ/kg/K'],delta=[18,'dF']);second=step('net','remaining_power',base=[1,'MW'],added='@heat.power')
        r=compile_plan([second,first]);self.assertEqual(r['order'],['heat','net']);self.assertAlmostEqual(r['outputs']['net']['remaining'][0],920.)
        first['args']['delta']=[10,'ft']
        with self.assertRaises(ValueError):compile_plan([first])
    def test_fenced(self):
        raw='Explanation\n```json\n'+json.dumps([step('p','remaining_power',base=[1,'kW'],added=[100,'W'])])+'\n```'
        self.assertEqual(compile_plan(operators.parse_plan(raw))['outputs']['p']['remaining'][0],.9)
        with self.assertRaises(ValueError):operators.parse_plan(raw+raw)
    def test_cycle(self):
        with self.assertRaises(ValueError):compile_plan([step('a','remaining_power',added=[1,'W'],base='@a.remaining')])
    def test_pv(self):self.assertAlmostEqual(operators.pv(100,.03,.03,1.,26.)['present'],2500)
    def test_geometry(self):
        self.assertEqual(operators.solids(0,0,2,2,5,6,1,1)['clearance'],5);self.assertEqual(operators.solids(0,0,3,3,1,1,1,1)['overlap'],1)
    def test_unsafe(self):
        for files in [{'../hack.csv':b'3'},{'foo.ifc':b'not IFC'},{'bad.pdf':b'%PDF'}]:
            with self.assertRaises(ValueError):pack.bundle(files)
    def test_membrane(self):
        d=dict(cells=[[0,0,'a',100,100,40]],h=1,bars=[['a',[0,0],[1,0],100]],springs=[[[0,0],0,20],[[0,0],1,20],[[1,0],1,20]],lines={'base':[[0,0],[1,0],[0,1]]},cases=[{'loads':{'base':1}}]);r=tools_ecc.fem(d);self.assertLess(r['balance'],1e-8)
    async def test_csv_guard(self):
        class S(Virtual):
            async def write_file(self,p,t):self.files[p]=t.encode()
        a=harness.Actions(S());first='TEXT /app/readings.csv\na,2\nb,3'
        await a.execute(first);before=a.s.files['/app/readings.csv']
        for text in [first+'\n\nDONE Delivered, file',first+'\ninvalid']:
            _,note=await a.execute(text);self.assertIn('failed',note);self.assertEqual(a.s.files['/app/readings.csv'],before)

    async def test_pipeline(self):
        a=harness.Actions(Virtual());calls=[]
        async def ask(msg):
            calls.append(1)
            if len(calls)==1:return 'PLAN\nFind net power from 100 and 5 kW. Source: synthetic.'
            if len(calls)==2:return json.dumps([step('power','remaining_power',base=[100,'kW'],added=[5,'kW'])])
            self.assertIn('95.0',msg[-1]['content']);return 'DONE\n95 kW'
        result=await harness.phase(a,ask,'deepen',3,'test','');self.assertEqual(result,'95 kW')
    async def test_output(self):
        s=Virtual();s.files['/tmp/test']=b'id,value\n1,3';a=harness.Actions(s)
        self.assertIn('Structured',(await a.execute('TEXT /app/site.ifc\nhello'))[1]);self.assertFalse(a.shipped)
        q='PACK /app/package.zip\n{"schedule.csv":"/tmp/test"}'
        self.assertIn('Verified',(await a.execute(q))[1]);old=s.files['/app/package.zip'];s.files['/tmp/test']=b''
        self.assertIn('rejected',(await a.execute(q))[1]);self.assertEqual(old,s.files['/app/package.zip'])

if __name__=='__main__':unittest.main(verbosity=2)
