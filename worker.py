import json, os, time, subprocess, stat
from pathlib import Path
import usb.core, usb.util
from common import validate, defaults, atomic, read_json, REQUEST, SETTINGS, STATUS

QUEUE=Path('/srv/scans/pending')
EVENT=bytes.fromhex('01 01 00 00 00 00 00 00')
last=''; state='offline'; last_publish=0

def publish(force=False):
    global last_publish
    if not force and time.monotonic()-last_publish<2: return
    last_publish=time.monotonic()
    items=[]
    for p in sorted(QUEUE.glob('*.pdf')):
        try:
            side=p.with_suffix('.json')
            info=json.loads(side.read_text()) if side.exists() else {}
            items.append(dict(name=p.name,size=p.stat().st_size,phase=info.get('phase','pending')))
        except (OSError,ValueError): continue
    atomic(STATUS,dict(state=state,last=last,updated=time.time(),queue=items,request=REQUEST.exists()),0o640)
    os.chown(STATUS,0,__import__('grp').getgrnam('scanweb').gr_gid)

def take_request():
    # rename to root-only directory before reading; never follow symlinks
    dest=STATUS.parent/'claimed.json'
    try: REQUEST.rename(dest)
    except FileNotFoundError: return None
    try:
        data=read_json(dest)
        if time.time()-float(data['created'])>60: raise ValueError('Webauftrag abgelaufen')
        return validate(data['profile'])
    finally: dest.unlink(missing_ok=True)

def physical():
    try: return validate(read_json(SETTINGS),physical=True)
    except (OSError,ValueError,KeyError): return defaults()

def wait():
    global state,last
    dev=usb.core.find(idVendor=0x04b8,idProduct=0x0185)
    if dev is None: raise RuntimeError('Scanner nicht gefunden')
    try:
        cfg=dev.get_active_configuration()
        for intf in cfg:
            ep=usb.util.find_descriptor(intf,bEndpointAddress=0x83)
            if ep is not None: break
        else: raise RuntimeError('Interrupt-Endpunkt fehlt')
        usb.util.claim_interface(dev,intf.bInterfaceNumber)
        state='ready'; publish(True)
        while True:
            publish()
            try:
                request=take_request()
                if request is not None: return request
            except (ValueError,KeyError,OSError) as exc:
                last='Webauftrag abgelehnt: '+str(exc); publish(True)
            try:
                data=bytes(dev.read(0x83,ep.wMaxPacketSize,timeout=500))
                if data==EVENT: return physical()
            except usb.core.USBTimeoutError: pass
    finally: usb.util.dispose_resources(dev)

def main():
    global state,last
    publish(True)
    while True:
        try:
            profile=wait(); state='scanning'; last='Scan läuft'; publish(True)
            env=os.environ.copy(); env.update({('SCAN_'+k.upper()):str(v) for k,v in profile.items()})
            proc=subprocess.Popen(['/bin/bash','/usr/local/bin/scan-to-pdf'],env=env)
            while proc.poll() is None:
                publish(); time.sleep(0.5)
            last='Scan abgeschlossen' if proc.returncode==0 else f'Scan fehlgeschlagen (Code {proc.returncode})'
            state='connecting'; publish(True); time.sleep(1)
        except Exception as exc:
            state='offline'; last=str(exc); publish(True); print(last,flush=True); raise SystemExit(1)

if __name__=='__main__': main()
