"""Host-only development proxy. The harness never imports this file.
One declared model, one fixed upstream, no prompt logging, no alternate routing.
"""
import http.client,json,os,secrets,sys,time,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

class Budget:
    def __init__(self):
        self.lock=threading.Lock();self.next=0;self.calls=0;self.used=0
    def invoke(self,data):
        with self.lock:
            if self.calls>=50 or self.used>=150000:return 403,{'error':{'message':'Local pilot quota reached'}}
            time.sleep(max(0,self.next-time.monotonic()))
            self.calls+=1
            conn=http.client.HTTPSConnection('api.groq.com',timeout=145)
            try:
                conn.request('POST','/openai/v1/chat/completions',json.dumps(data).encode(),{'Authorization':'Bearer '+os.environ['GROQ_API_KEY'],'Content-Type':'application/json','User-Agent':'EvidenceForge-dev/1.0'})
                response=conn.getresponse();status=response.status;raw=response.read()
                if status!=200:
                    if status==429:self.next=time.monotonic()+min(75,max(10,float(response.getheader('retry-after','30') or '30')))
                    print('upstream status',status,flush=True)
                    return status,{'error':{'message':'Upstream rejected request','code':status}}
                body=json.loads(raw);tokens=body.get('usage',{}).get('total_tokens',0)
                self.used+=tokens
                self.next=time.monotonic()+tokens*60/7200
                print('calls',self.calls,'reported tokens',self.used,flush=True)
                return status,body
            except (OSError,ValueError,http.client.HTTPException):
                return 502,{'error':{'message':'Model transport unavailable'}}
            finally:conn.close()

budget=Budget()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,body):
        raw=json.dumps(body).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        if self.path!='/v1/chat/completions':return self.reply(404,{})
        if not secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+os.environ['MODEL_PROXY_KEY']):return self.reply(401,{})
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 1<=size<=500000:raise ValueError
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict) or data.get('model')!='gpt-oss-120b' or data.get('stream'):raise ValueError
            if set(data)-{'messages','model','reasoning_effort','max_tokens','max_completion_tokens','stream'}:raise ValueError
            data['model']='openai/gpt-oss-120b'
        except (ValueError,TypeError):return self.reply(400,{})
        self.reply(*budget.invoke(data))

if __name__=='__main__':
    assert os.environ['GROQ_API_KEY'] and len(os.environ['MODEL_PROXY_KEY'])>=32
    host=sys.argv[1];port=int(sys.argv[2]);server=ThreadingHTTPServer((host,port),Handler)
    print('Proxy ready',flush=True);server.serve_forever()
