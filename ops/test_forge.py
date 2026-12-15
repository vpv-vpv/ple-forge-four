"""Only scripted actions here; never run a real model against a local shell."""
import asyncio, io, json, sys, tempfile, unittest, zipfile, subprocess
from pathlib import Path
from websockets.asyncio.server import serve as listen
from websockets.asyncio.client import connect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import harness as serve, taskbridge, publish

class Test(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.d=Path(tmp.name)

    def test_rejected_revisions(self):
        src=self.d/'candidate'
        for suffix, bad in [('json',b'{'),('py',b'def :'),('txt',b' '),('pdf',b'%PDF-1'),('zip',b'PK'),('md',b'')]:
            with self.subTest(suffix=suffix):
                dst=self.d/('final.'+suffix); dst.write_bytes(b'incumbent'); src.write_bytes(bad)
                with self.assertRaises((ValueError,SyntaxError,zipfile.BadZipFile)):publish.publish(src,dst)
                self.assertEqual(dst.read_bytes(),b'incumbent')

    def test_word(self):
        src=self.d/'memo'; dst=self.d/'final.docx'
        for text in ['Peak cooling demand is 21 kW.','placeholder','']:
            with zipfile.ZipFile(src,'w') as z:
                z.writestr('[Content_Types].xml','<Types/>'); z.writestr('word/document.xml',f'<w:document xmlns:w="urn:example"><w:t>{text}</w:t></w:document>')
            if text.startswith('Peak'):
                publish.publish(src,dst); before=dst.read_bytes()
            else:
                with self.assertRaises(ValueError):publish.publish(src,dst)
                self.assertEqual(before,dst.read_bytes())

    async def test_wire_repair(self):
        dst=self.d/'final report.json'; ship=f'SHIP draft "{dst}"'
        stream=iter(['RUN\necho \'{"kW":20}\' > draft',ship,'DONE\nfirst internal handoff',
                     'RUN\necho broken > draft',ship,'DONE\n20 kW',
                     'RUN\npython3 -c "print(3*7)"','DONE\nMismatch: 3 times 7 is 21',
                     'RUN\necho \'{"kW":21}\' > draft',ship,'DONE\n21 kW'])
        observations=[]
        async def mock(msg):
            if msg[0]['content'].startswith('You are a routing'):return '{"tool":"agent"}'
            observations.append((msg[0]['content'],msg[1]['content'],msg[-1]['content']))
            return next(stream)
        async def handle(ws): await taskbridge._session(ws,lambda s:serve.drive(s,mock))
        async with listen(handle,'127.0.0.1',0) as server:
            async with connect('ws://127.0.0.1:'+str(server.sockets[0].getsockname()[1])) as ws:
                await ws.send(json.dumps(dict(type='task',instruction='Report 3 x 7 kW',workdir=str(self.d),limits={'agent_timeout_sec':21600})))
                async for raw in ws:
                    m=json.loads(raw)
                    if m['type']=='exec':
                        p=subprocess.run(['bash','-c',m['command']],capture_output=True,text=True,cwd=self.d,timeout=5)
                        if p.returncode: self.assertEqual(json.loads(dst.read_text())['kW'],20)
                        await ws.send(json.dumps(dict(type='result',id=m['id'],exit_code=p.returncode,output=p.stdout+p.stderr)))
                    elif m['type']=='done': break
        self.assertEqual(m['final_message'],'21 kW'); self.assertEqual(json.loads(dst.read_text())['kW'],21)
        self.assertIn('JSONDecodeError',observations[5][2]); self.assertNotIn('internal handoff',observations[6][1]); self.assertIn('Mismatch',observations[8][1])

    async def test_bim(self):
        class S:
            workdir='/app'; mcp_servers=[]; files={}
            async def read_file(self,p):return self.files[p]
            async def write_file(self,p,t):self.files[p]=t.encode()
            async def exec(self,cmd):
                import shlex
                src,dst=shlex.split(cmd.split(' && cp -- ')[1]);self.files[dst]=self.files[src]
                return {'exit_code':0,'output':''}
        a=serve.Actions(S())
        data={'blocks':[['Office','office',1,8,10,11,7,9,2]],'fields':['Unit','ID','Role','Phase','Area'],'site_prop':['Info','Data'],'data':{}}
        _,note=await a.execute('BIM /app/example.ifc '+json.dumps(data))
        self.assertIn('verified',note);self.assertEqual(a.shipped,['/app/example.ifc'])
        before=a.s.files['/app/example.ifc'];self.assertEqual(before.count(b'IFCBUILDINGSTOREY('),2)
        data['blocks'][0][5]=0
        _,note=await a.execute('BIM /app/example.ifc\n'+json.dumps(data));self.assertIn('failed',note)
        self.assertEqual(a.s.files['/app/example.ifc'],before)
        _,note=await a.execute('SHIP /app/example.ifc /app/example.ifc');self.assertIn('equals',note)

    async def test_short(self):
        class S:
            workdir='/app'; instruction='Save a note'; mcp_servers=[]; final_message=''
            def time_left(self):return 300
            async def log(self,x):pass
            async def write_file(self,p,b):self.payload=b.encode()
            async def read_file(self,p):return self.payload
        seq=iter(['TEXT /app/note.txt\nchecking','DONE\nfinished'])
        async def ask(msg):return next(seq)
        s=S();self.assertEqual(await serve.drive(s,ask),'finished');self.assertEqual(s.payload,b'checking\n')

    async def test_read_loop_bound(self):
        class S:
            workdir='/'; instruction='test'; mcp_servers=[]; final_message=''
            def time_left(self):return 21600
            async def log(self,x):pass
            async def exec(self,cmd):calls.append(cmd);return {'exit_code':0,'output':'a'*50000}
        calls=[]; asks=[]
        async def repeat(msg):asks.append(1);return 'RUN\nls'
        self.assertEqual(await serve.drive(S(),repeat),'No verified delivery.')
        self.assertEqual(len(asks),17);self.assertEqual(len(calls),3)

if __name__=='__main__':unittest.main(verbosity=2)
