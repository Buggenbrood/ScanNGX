import os,sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps,ImageFilter
from scipy import ndimage
pages=sorted(Path(sys.argv[1]).glob('seite-*.png'))
if not pages: raise SystemExit('Keine Scan-Seiten gefunden')
dpi=int(os.getenv('SCAN_DPI','300')); quality=int(os.getenv('SCAN_QUALITY','92')); remove=os.getenv('SCAN_BLANK','1')=='1'
# Preserve proven 300-dpi thresholds; disable deletion at other resolutions until calibrated.
remove=remove and dpi==300
kept=[]
def save(p):
    with Image.open(p) as im:
        im.convert('RGB' if os.getenv('SCAN_MODE','Color')=='Color' else 'L').save(p.with_suffix('.jpg'),quality=quality,subsampling=0,optimize=True,dpi=(dpi,dpi))
for p in pages:
    with Image.open(p) as im:
        gray=ImageOps.grayscale(im); w,h=gray.size; x,y=int(w*.03),int(h*.03)
        a=np.asarray(gray.crop((x,y,w-x,h-y)).filter(ImageFilter.MedianFilter(3)))<180
        ratio=float(np.mean(a)); labels,_=ndimage.label(a); sizes=np.bincount(labels.ravel())[1:]; largest=int(sizes.max()) if len(sizes) else 0
        blank=ratio<.0003 and largest<15
    print(f'{p.name}: {ratio*100:.5f}% | Bereich {largest} | Leer: {blank}',flush=True)
    if remove and blank: continue
    save(p); kept.append(p)
if not kept:
    for p in pages: save(p)
