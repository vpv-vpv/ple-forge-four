"""Download a pinned English OCR model at installation only; no runtime downloads."""
import hashlib,sys,pathlib,urllib.request
if __name__=='__main__':
    dst=pathlib.Path(sys.argv[1]);dst.mkdir(parents=True,exist_ok=True)
    with urllib.request.urlopen('https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata',timeout=120) as r:data=r.read(6000000)
    if hashlib.sha256(data).hexdigest()!='7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2':raise ValueError('OCR checksum mismatch')
    (dst/'eng.traineddata').write_bytes(data)
