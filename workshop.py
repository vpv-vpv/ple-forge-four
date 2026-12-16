"""Shared report-writing functions, imported by project scripts exclusively in the isolated task environment."""
import json,math,csv,re,os,textwrap,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=HERE/'deliver'
OUT.mkdir(exist_ok=True)
INDEX=json.loads((HERE/'index.json').read_text()) if (HERE/'index.json').exists() else []

def doc(i):return Path(INDEX[i]['path'])
def lines(i):return INDEX[i]['rows']
def text(i):return '\n'.join(k+' '+v for k,v in lines(i))
def lookup(term,limit=15):
    return [(s['doc'],k,t) for s in INDEX if not s['excluded'] for k,t in s['rows'] if re.search(term,t,re.I)][:limit]

def sheet(i,tab=0):
    import openpyxl
    w=openpyxl.load_workbook(doc(i),read_only=True,data_only=True);s=w.worksheets[tab] if isinstance(tab,int) else w[tab];rows=list(s.values);w.close();return rows

def writecsv(name,headers,rows):
    with (OUT/name).open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(headers)
        for r in rows:
            vals=[r.get(h,'')for h in headers] if isinstance(r,dict) else list(r)
            if len(vals)!=len(headers):raise ValueError('row/header mismatch '+name+': '+str(len(vals))+' vs '+str(len(headers)))
            w.writerow(vals)

def book(name,sheets):
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill
    w=Workbook();w.remove(w.active)
    for title,data in sheets.items():
        s=w.create_sheet(title);s.freeze_panes='B2';s.sheet_view.showGridLines=False
        if isinstance(data,dict):data=[['Parameter','Value'],*data.items()]
        for i,row in enumerate(data):
            if isinstance(row,dict):
                if i==0:s.append(list(row))
                row=list(row.values())
            if any(isinstance(v,float) and not math.isfinite(v) for v in row):raise ValueError('nonfinite '+title)
            s.append(list(row))
        for c in s[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='174564')
        for c in s[1]:s.column_dimensions[c.column_letter].width=max(18,min(42,len(str(c.value))+4))
    w.save(OUT/name)

def report(name,title,sections):
    from reportlab.pdfgen.canvas import Canvas
    c=Canvas(str(OUT/name),pagesize=(612,792));c.setTitle(title);c.setAuthor('Engineering study')
    def start():
        c.setFont('Helvetica-Bold',13);c.drawString(42,753,title[:68]);c.setFont('Helvetica',9);c.drawString(42,28,f'Preliminary study | independent review required | {c.getPageNumber()}');return 721
    y=start()
    for header,body in sections.items():
        if y<118:c.showPage();y=start()
        c.setFont('Helvetica-Bold',11);c.drawString(42,y,str(header)[:78]);y-=17
        for paragraph in str(body).splitlines():
            for v in textwrap.wrap(paragraph,94):
                if y<52:c.showPage();y=start()
                c.setFont('Courier',9);c.drawString(42,y,v);y-=12
        y-=10
    c.save()

def plan(name,labels,segments,polys=(),feet=True):
    import ezdxf
    d=ezdxf.new('R2010');d.units=2 if feet else 4;m=d.modelspace()
    def layer(k):
        if k not in d.layers:d.layers.add(k,color=len(d.layers)%6+1)
        return {'layer':k}
    for k,x,y,h,t in labels:m.add_text(str(t),dxfattribs={**layer(k),'height':h}).set_placement((x,y))
    for k,a,b in segments:m.add_line(a,b,dxfattribs=layer(k))
    for k,p in polys:m.add_lwpolyline(p,close=True,dxfattribs=layer(k))
    d.saveas(OUT/name)

def economics(initial,replacement,life,begin,end,rate,annual):
    """annual is sequence of (base dollars, real annual escalation); no periodic terminal replacement."""
    if life<=0 or not 0<=begin<end<=200 or not rate>-1:raise ValueError('invalid LCC time basis')
    pv=sum(base*sum(((1+g)/(1+rate))**j for j in range(begin+1,end+1)) for base,g in annual)
    renewed=sum(replacement/(1+rate)**j for j in range(begin+life,end,life));left=(-(end-begin)%life)/life
    salvage=left*replacement/(1+rate)**end
    return dict(total=initial+pv+renewed-salvage,operations=pv,replacement=renewed,salvage=salvage)

def flow_check(flow_gpm,id_in,length_ft,minor_k,rough_ft,nu_ft2_s):
    """Single incompressible water segment. Darcy-Weisbach and iterative Colebrook; no static lift."""
    if min(flow_gpm,id_in,nu_ft2_s)<=0 or min(length_ft,minor_k,rough_ft)<0:raise ValueError('check flow and units')
    d=id_in/12;speed=4*flow_gpm*231/1728/60/(math.pi*d*d);reynolds=d*speed/nu_ft2_s;f=.025
    if reynolds<2300:f=64/reynolds
    else:
        for _ in range(15):f=1/(-2*math.log10(rough_ft/(3.7*d)+2.51/(reynolds*math.sqrt(f))))**2
    return dict(fps=speed,reynolds=reynolds,darcy=f,head_ft=(f*length_ft/d+minor_k)*speed**2/(2*32.174),gallons=math.pi*d*d/4*length_ft*1728/231,transition=2300<=reynolds<4000)
