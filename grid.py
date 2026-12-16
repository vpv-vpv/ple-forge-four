from PIL import Image,ImageOps
import numpy as np,subprocess,io,sys
from scipy.ndimage import label,find_objects

def clusters(b):return [int((x.start+x.stop-1)/2+.5) for x, in find_objects(label(b)[0])]
import os,tesserocr,functools
@functools.lru_cache(4)
def api(psm):
    return tesserocr.PyTessBaseAPI(path=os.environ.get('TESSDATA_PREFIX','/opt/harness/tessdata'),lang='eng',psm=psm)
def ocr(im,scale=4,psm=6,allowed=None):
    m=im.resize((im.width*scale,im.height*scale),Image.Resampling.LANCZOS);m=ImageOps.expand(m,15,255)
    reader=api(psm);reader.SetVariable('tessedit_char_whitelist',allowed or '');reader.SetImage(m)
    text=reader.GetUTF8Text().strip();reader.Clear();return text
def parts(im):
 a=np.array(im)<165;ys=clusters(a.mean(1)>.60); groups=[]
 for y1,y2 in zip(ys,ys[1:]):
  if not 14<y2-y1<44:continue
  xs=clusters(a[y1+2:y2-2].mean(0)>.92);xs=[x for x in xs if a[y1-1:y1+2,x].any() and a[y2-1:y2+2,x].any()]
  xs=[x for x in xs if x>im.width*.1 and x<im.width*.855]
  if len(xs)<4:continue
  if not groups or groups[-1][0]!=xs or groups[-1][1][-1]!=y1:groups.append((xs,[y1]))
  groups[-1][1].append(y2)
 return groups
