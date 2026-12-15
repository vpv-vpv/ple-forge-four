"""Runs inside the task container via stdin. Never import candidate code."""
import ast, csv, json, os, pathlib, shutil, sys, tempfile, zipfile
import xml.etree.ElementTree as ET


def check(p, ext):
    if not p.is_file() or not p.stat().st_size:
        raise ValueError('empty or missing candidate')
    parts = {'.docx':'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}
    if ext in parts or ext == '.zip':
        with zipfile.ZipFile(p) as z:
            items = [i for i in z.infolist() if i.file_size and not i.is_dir()]
            if not items or z.testzip():
                raise ValueError('empty or corrupt archive')
            if ext in parts:
                ET.fromstring(z.read('[Content_Types].xml'))
                root = ET.fromstring(z.read(parts[ext]))
                if ext == '.docx':
                    text = ' '.join(n.text or '' for n in root.iter() if n.tag.endswith('}t')).strip()
                    if not text and not any(i.filename.startswith('word/media/') for i in items):
                        raise ValueError('blank document')
                    if text.lower().strip(' .') in ('placeholder','todo','tbd','draft'):
                        raise ValueError('placeholder')
            return f'{len(items)} nonempty archive members'
    if ext == '.pdf':
        with p.open('rb') as f:
            if not f.read(8).startswith(b'%PDF-'):
                raise ValueError('not PDF')
            f.seek(max(0,p.stat().st_size-2048))
            if b'%%EOF' not in f.read():
                raise ValueError('incomplete PDF')
    if ext == '.json': json.loads(p.read_bytes())
    if ext == '.py': ast.parse(p.read_bytes())
    if ext in ('.csv','.txt','.md','.py') and not p.read_bytes().strip():
        raise ValueError('blank text')
    return 'basic checks only'


def publish(src, dst):
    src, dst = map(pathlib.Path, (src, dst))
    if not dst.is_absolute() or dst.is_symlink() or src.resolve()==dst.resolve():
        raise ValueError('use a separate candidate and an absolute non-symlink target')
    dst.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:
        tmp = pathlib.Path(f.name)
    try:
        shutil.copyfile(src,tmp)
        note = check(tmp,dst.suffix.lower())
        tmp.chmod(0o644 | (src.stat().st_mode & 0o111))
        size = tmp.stat().st_size
        os.replace(tmp,dst)
        return f'Published {size} bytes; {note}. Reopen and check content.'
    finally:
        tmp.unlink(missing_ok=True)

if __name__ == '__main__':
    print(publish(*sys.argv[1:]))
