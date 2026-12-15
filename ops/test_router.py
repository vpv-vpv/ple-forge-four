import unittest,sys,shlex,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import harness,router
class Mock:
    workdir='/app';mcp_servers=[];instruction='Deliver /app/report.csv containing net,number to three decimals. Source P: 25 kW plus added load 3 kW. Calculate available reserve.'
    def __init__(self):self.files={};self.actions=[]
    def time_left(self):return 1800
    async def exec(self,cmd):
        self.actions.append(cmd);assert cmd.startswith('mv -f -- ');a,b=shlex.split(cmd)[-2:];self.files[b]=self.files.pop(a);return {'exit_code':0}
    async def read_file(self,p):return self.files[p]
    async def write_file(self,p,b):self.files[p]=b
    async def log(self,m):pass
class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_stop(self):
        s=Mock();it=iter([json.dumps(dict(tool='table',output='/app/report.csv',keys=['net'],digits=3)),json.dumps([dict(id='net',source='Source P',op='remaining_power',args=dict(base=[25,'kW'],added=[3,'kW']))])]);
        async def ask(_):return next(it)
        result=await harness.drive(s,ask);self.assertIn('Verified',result);self.assertEqual(s.files,{'/app/report.csv':b'net,22.000\n'});self.assertEqual(len(s.actions),1)
    async def test_no_publish_if_corrupt(self):
        class Broken(Mock):
            async def read_file(self,p):return b''
        s=Broken();s.files['/app/report.csv']=b'intact';
        with self.assertRaises(ValueError):await router.commit(s,'/app/report.csv',b'a,9')
        self.assertEqual(s.files['/app/report.csv'],b'intact');self.assertFalse(s.actions)
    async def test_audit_locked(self):
        s=Mock();a=harness.Actions(s)
        for t in ('RUN\nls','SHIP /tmp/x /app/y','TEXT /app/x\n123','CALL site write\n{}'):
            self.assertIn('Read-only',(await a.execute(t,True))[1]);self.assertFalse(s.actions)
    def test_paths(self):
        for p in ['../x','/other/secret','tests/key','foo/.env','../../etc/passwd']:
            with self.assertRaises(ValueError):router.resolve(Mock(),p)
