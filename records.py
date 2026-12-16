"""Offline project evidence index. Run only inside the isolated task container, not against a host home folder."""
from pathlib import Path
import csv, re, json,collections,sys,hashlib,itertools,os,zipfile
import xml.etree.ElementTree as ET
OLD=re.compile(r'(?:cancelled|superseded|other.scope|withdrawn|obsolete)',re.I)
CHANGE=re.compile(r'\b(?:rfi|[a-z]{1,3}-?si)[- _]?\d|amendment|addendum|clarification|correction|site.instruction|change.order|revised',re.I)
PREFIX=re.compile(r'(?<![A-Z0-9])(?:[A-Z]{1,8}(?:-[A-Z]{1,6}){0,2}-\d{1,5}(?:-\d+)?)(?!\d)')
IGNORE={'tests','test','verifier','grader','reference','artifacts','output','node_modules','__pycache__'}
ALLOWED={'.txt','.csv','.json','.md','.docx','.xlsx','.pdf','.dxf','.ifc','.idf','.ply','.png','.xml','.eml','.cc','.hh'}

def catalog(root):
    root=Path(root);items=[]
    for base,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(k for k in dirs if not k.startswith('.') and k.lower() not in IGNORE and not Path(base,k).is_symlink())
        for f in sorted(files):
            p=Path(base,f)
            if f.startswith('.') or p.is_symlink() or not p.is_file() or p.suffix.lower() not in ALLOWED:continue
            name=p.relative_to(root).as_posix();stem=p.stem.upper();rev=re.search(r'(?i)(?:^|[_ -])rev(?:ision)?[-_ ]?([A-Z]|\d+)\b',stem.replace('_',' '))
            items.append(dict(path=name,size=p.stat().st_size,revision=rev[1] if rev else '',change=bool(CHANGE.search(stem.replace('_',' '))),excluded=bool(OLD.search(name)),refs=set(PREFIX.findall(stem))))
            if len(items)>=350:return items
    return items

def docx(p):
    ns='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    with zipfile.ZipFile(p) as z:
        if z.getinfo('word/document.xml').file_size>12000000:raise ValueError('word XML too large')
        root=ET.fromstring(z.read('word/document.xml'))
    def line(e):return ' '.join(''.join(t.text or '' for t in e.iter(ns+'t')).split())
    paragraphs=0;tabs=0
    for e in root.find(ns+'body'):
        if e.tag==ns+'p':
            paragraphs+=1;yield f'p{paragraphs}',line(e)
        if e.tag==ns+'tbl':
            tabs+=1
            for j,r in enumerate(e.findall(ns+'tr'),1):yield f't{tabs}r{j}',' | '.join(line(c) for c in r.findall(ns+'tc'))

def excerpts(p):
    suffix=p.suffix.lower()
    if suffix=='.docx':yield from docx(p)
    elif suffix=='.xlsx':
        import openpyxl
        w=openpyxl.load_workbook(p,read_only=True,data_only=True,keep_links=False)
        try:
            for s in w.worksheets[:16]:
                yield s.title,'[sheet] '+s.title
                for i,r in enumerate(s.iter_rows(values_only=True,max_row=70,max_col=32),1):
                    line=' | '.join('' if v is None else str(v) for v in r).rstrip(' |')
                    if line:yield f'{s.title}!{i}',line
        finally:w.close()
    elif suffix=='.pdf':
        import pymupdf
        with pymupdf.open(p) as d:
            for i in range(min(16,len(d))):
                for row in d[i].get_text('blocks'):yield 'p'+str(i+1),' '.join(row[4].split())
    elif suffix=='.dxf':
        with p.open(encoding='utf8',errors='replace') as fp:
            kind=layer='';index=0
            for code,value in zip(fp,fp):
                code=code.strip();value=value.strip()
                if code=='0':kind=value;index+=1
                elif code=='8':layer=value
                elif code in ('1','3') and kind in ('TEXT','MTEXT','ATTRIB'):yield f'{layer}:{index}',value.replace('\\P',' ')
    elif suffix=='.csv':
        with p.open(encoding='utf-8-sig',errors='replace') as f:
            for i,r in enumerate(itertools.islice(csv.reader(f),10),1):yield str(i),' | '.join(r)[:800]
    elif suffix in ('.md','.txt','.eml','.json','.xml'):
        with p.open(encoding='utf8',errors='replace') as f:
            for i,s in enumerate(itertools.islice(f,400),1):yield str(i),s[:1200].strip()

def index(root):
    root=Path(root);items=catalog(root);sources=[];linked=collections.defaultdict(set)
    for i,row in enumerate(items):
        p=root/row['path'];text=[];n=0;status='metadata only'
        if row['excluded']:status='excluded by filename'
        elif row['size']>2_000_000 and p.suffix.lower() not in ('.csv',):status='large; query separately'
        else:
            try:
                for locator,line in excerpts(p):
                    if not line:continue
                    text.append([locator,line[:1000]]);n+=len(line)
                    for code in PREFIX.findall(line.upper()):linked[code].add(row['path'])
                    if n>=28000:break
                if text:status='indexed excerpts'
                elif p.suffix.lower() in ('.pdf','.png'):status='needs image review'
            except Exception as e:status='reader error '+type(e).__name__
        item={**row,'refs':sorted(row['refs']),'doc':i,'state':status,'rows':text};sources.append(item)
    for row in sources:
        row['incoming']=sorted(set().union(*(linked[k] for k in row['refs']))-{row['path']})
    return sources

def digest(sources,brief,limit=50000):
    # Reserve room for notices and tabular records before allocating by textual overlap.
    terms=set(re.findall('[a-z]{5,}',brief.lower()));rank=[];header=[]
    for s in sources:
        header.append(f"{s['doc']}: {s['path']} [{s['state']}]"+(' CHANGE' if s['change'] else ''))
        if s['excluded'] or s['path'].endswith('task.md'):continue
        bonus=6*s['change']+min(3,len(s['incoming']))+3*bool(re.search('spec|criteria|schedule|submittal|supply|basis|catalogue|equipment|vendor',s['path'],re.I))
        for i,(loc,t) in enumerate(s['rows']):
            priority=bonus+3*bool(re.search(r'\d',t))+3*bool(re.search(r'\b(?:shall|must|maximum|minimum|only|supersede\w*|require\w*|except|revised|applies|govern\w*|amend\w*)\b',t,re.I))+min(6,len(terms&set(re.findall('[a-z]{5,}',t.lower()))))+(3 if i<3 else 0)
            if '|' in t:priority+=2
            rank.append((-priority,i,s['doc'],loc,t))
    headers='\n'.join(header)[:min(14500,limit//3)];budget=limit-len(headers);selected=[];used=collections.Counter()
    for _,i,k,loc,t in sorted(rank):
        part=f'[{k}:{loc}] {t[:650]}'
        if used[k]+len(part)>max(2600,limit//7) or len(part)>budget:continue
        selected.append((k,i,part));used[k]+=len(part);budget-=len(part)+1
    return headers+'\n'+'\n'.join(line for _,_,line in sorted(selected))

if __name__=='__main__':
    root=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=True);items=index(root);(out/'index.json').write_text(json.dumps(items));print(len(items),'indexed records')
