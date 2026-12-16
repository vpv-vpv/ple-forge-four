"""Optional typed tool protocol. Only calculations run on the harness. Data and output paths are in the evaluator's task container."""
import asyncio, json, posixpath, shlex, hashlib, secrets, zipfile
from xml.etree.ElementTree import ParseError
import operators, pack, taskbridge, thermal

HELP='''CALC followed by a newline and a JSON list evaluates typed thermal, hydraulic, economic, rectangle, wind and pier calculations. Use TOOLS for schemas. Every number needs [value,unit] and every step needs a source. ENERGY /path/to/readings.json checks and sums {"hours":number,"bins":[{"hours":number,"kw":{"component":number}}]} and calculates coincident peak. FEM /path/to/input.json runs a sparse Q4 membrane, see TOOLS first. PACK /absolute/file.zip followed by newline and a JSON mapping of required output basenames to prepared task paths checks and publishes a package. Do not copy inputs as outputs. Use RUN for task-side document extraction and writing component files. Never use TEXT for binary, IFC or CAD. Never use unverified measurements or claim a successful delivery without checking the tool result.'''
SCHEMA='''FEM: a JSON file with cells:[[grid_i,grid_j,zone,EAx,EAy,Ghat],...], h:square side ft, bars:[[name,[x,y],[x,y],EA],...], springs:[[[x,y],direction 0 or 1,k_kip_in],...], lines:{name:[[x1,y1],[x2,y2],[nx,ny]]}, cases:[{loads:{line_name:signed_kip_per_ft},moment:kip_ft}]. Grid lower left node (i*h,j*h); axial stiffnesses in kip/ft for cells, kip for bars. Linear axial bars along axes, 2x2 Gauss, Cartesian boundary lines, nearest nodal springs, tributary rotation about centroid. Use only for this idealization. Returns peak summaries and equilibrium check, not certification.'''

def checkpath(p):
    if not isinstance(p,str) or not p or '\x00' in p or any(x.lower() in ('..','.git','tests','grader','artifacts','.env') for x in p.split('/')):raise ValueError('invalid task path')
    return p

def fem(obj):
    import membrane
    if not isinstance(obj,dict) or set(obj)!={'h','cells','lines','springs','bars','cases'}:raise ValueError('bad FEM object; consult TOOLS')
    if not 1e-6<float(obj['h'])<1e6 or len(obj['cells'])>10000 or len(obj['bars'])>500 or len(obj['springs'])>5000 or len(obj['lines'])>500:raise ValueError('mesh limit')
    for a,b in [*[(a,b) for k,a,b,ea in obj['bars']],*[(a,b) for a,b,norm in obj['lines'].values()]]:
        if max(abs(x-y) for x,y in zip(a,b))/obj['h']>10000:raise ValueError('segment limit')
    return membrane.summary(obj)

async def execute(actions,op,arg,body,audit):
    s=actions.s
    try:
        if op=='TOOLS':return operators.syntax()+'\n'+SCHEMA
        if op=='CALC':
            plan=operators.parse_plan(arg+'\n'+body);result=operators.compile_plan(plan)
            return json.dumps({'order':result['order'],'outputs':result['outputs']},allow_nan=False)
        if op=='ENERGY':
            raw=await s.read_file(checkpath(arg.strip()))
            return json.dumps(thermal.coincident(json.loads(raw)),allow_nan=False)
        if op=='FEM':
            data=await s.read_file(checkpath(arg.strip()))
            if len(data)>3_000_000:raise ValueError('input exceeds 3 MB')
            return json.dumps(await asyncio.to_thread(fem,json.loads(data)),allow_nan=False)
        if op=='PACK' and not audit:
            dst=checkpath(arg.strip());paths=json.loads(body)
            if not dst.startswith('/') or not dst.lower().endswith('.zip') or not isinstance(paths,dict) or not 0<len(paths)<=100:raise ValueError('bad archive request')
            files={};remaining=48*1024*1024
            for key,value in paths.items():
                raw=await s.read_file(checkpath(value));remaining-=len(raw)
                if remaining<0:raise ValueError('package too large')
                files[key]=raw
            payload,receipts=pack.bundle(files);stage=dst+'.'+secrets.token_hex(8)+'.tmp'
            await s.write_file(stage,payload)
            if await s.read_file(stage)!=payload:raise ValueError('staged package failed readback')
            moved=await s.exec('mv -f -- '+shlex.join([stage,dst]))
            if moved['exit_code'] or await s.read_file(dst)!=payload:raise ValueError('package not confirmed')
            if dst not in actions.shipped:actions.shipped.append(dst)
            return f'Verified ZIP: {len(receipts)} files, {len(payload)} bytes, sha256={hashlib.sha256(payload).hexdigest()}. Check member list against brief: '+', '.join(receipts)
        return 'Not available in this phase.'
    except (ValueError,KeyError,TypeError,RuntimeError,AttributeError,IndexError,ArithmeticError,zipfile.BadZipFile,ParseError,taskbridge.TaskError,RecursionError) as exc:
        return 'Calculation or delivery rejected: '+type(exc).__name__+' '+str(exc)[:280]
