import json, os, tempfile, stat, math
from pathlib import Path
BASE=Path('/run/scanweb')
REQUEST=BASE/'inbox/request.json'
STATUS=BASE/'status/status.json'
SETTINGS=Path('/var/lib/scanweb/settings.json')
FORMATS={'A4':(210,297),'A5':(148,210),'A6':(105,148),'Letter':(215.9,279.4),'Legal':(215.9,355.6),'custom':None}

def defaults(): return dict(format='A4',width=210,height=297,dpi=300,mode='Color',duplex=1,blank=1,quality=92)

def validate(d,physical=False):
    fmt='A4' if physical else d['format']
    if fmt not in FORMATS: raise ValueError('Unbekanntes Format')
    w,h=FORMATS[fmt] or (float(d['width']),float(d['height']))
    dpi=int(d['dpi']); mode=d['mode']; duplex=int(d['duplex']); blank=int(d['blank']); quality=int(d['quality'])
    if not (math.isfinite(w) and math.isfinite(h) and 50<=w<=215.9 and 50<=h<=393.7): raise ValueError('Abmessungen außerhalb des erlaubten Bereichs')
    if dpi not in (150,200,300,400,600) or mode not in ('Color','Gray','Lineart') or duplex not in (0,1) or blank not in (0,1) or not 70<=quality<=100: raise ValueError('Ungültige Einstellungen')
    return dict(format=fmt,width=w,height=h,dpi=dpi,mode=mode,duplex=duplex,blank=blank,quality=quality)

def atomic(path,data,mode=0o600):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:
            os.fchmod(f.fileno(),mode); json.dump(data,f); f.flush()
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def read_json(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'r') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('Keine reguläre Datei')
        raw=f.read(65537)
        if len(raw)>65536: raise ValueError('Datei zu groß')
        return json.loads(raw)
