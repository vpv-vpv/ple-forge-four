"""Check declared output bytes before packaging. No external commands or solution lookups."""
import io,zipfile,hashlib,json,math,csv,re
from pathlib import PurePosixPath
import xml.etree.ElementTree as ET

def verify(data,name):
    if not data or len(data)>90*1024*1024: raise ValueError('size: '+name)
    ext=PurePosixPath(name).suffix.lower()
    if ext in ('.docx','.xlsx','.pptx'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(x.file_size for x in z.infolist())>128*1024*1024 or z.testzip():raise ValueError('bad OOXML package')
            root=ET.fromstring(z.read({'.docx':'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}[ext]))
            if ext=='.xlsx' and not any(t.tag.endswith('}sheet') for t in root.iter()):raise ValueError('missing worksheets')
    elif ext=='.pdf' and (not data.startswith(b'%PDF') or b'%%EOF' not in data[-2048:]):raise ValueError('bad PDF')
    elif ext=='.dxf' and (b'ENTITIES' not in data or not data.rstrip().endswith(b'EOF')):raise ValueError('bad ASCII DXF')
    elif ext=='.ifc':
        upper=data.upper()
        if not all(t in upper for t in [b'ISO-10303-21;',b'END-ISO-10303-21;',b'IFCPROJECT(',b'.LENGTHUNIT.',b'IFCSHAPEREPRESENTATION(']):raise ValueError('IFC missing units, project or shape')
    elif ext=='.csv':
        text=data.decode('utf-8-sig')
        if re.search(r'(?m)^(?:DONE|RUN|TEXT|SHIP|CALL|BIM|PACK|CALC|PLAN|FEM|TOOLS)(?:\s|$)',text):raise ValueError('CSV contains a trailing protocol action')
        rows=csv.reader(io.StringIO(text,newline=''),strict=True);width=None
        try:
            for row in rows:
                if not row:continue
                if width is None:width=len(row)
                if len(row)!=width:raise ValueError('ragged CSV rows')
        except csv.Error as exc:raise ValueError('invalid CSV') from exc
        if width is None:raise ValueError('empty CSV')
    elif ext=='.json':json.loads(data)
    elif ext in ('.csv','.md','.txt') and not data.strip():raise ValueError('empty text')
    return hashlib.sha256(data).hexdigest()

def bundle(files):
    if not isinstance(files,dict) or not 0<len(files)<=100 or sum(map(len,files.values()))>90*1024*1024:raise ValueError('invalid file set')
    if len({n.lower() for n in files})!=len(files):raise ValueError('duplicate file names')
    out=io.BytesIO();receipts={}
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            if not re.fullmatch(r'[\w -][\w. -]{0,200}',name) or name.endswith(('.',' ')):raise ValueError('use simple basenames')
            receipts[name]=verify(data,name);z.writestr(name,data)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or set(z.namelist())!=set(files):raise ValueError('ZIP roundtrip failed')
    return out.getvalue(),receipts
