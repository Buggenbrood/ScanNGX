import os,time,secrets,fcntl,requests,hmac
from urllib.parse import urlsplit
from flask import Flask,request,render_template_string,redirect,url_for,abort,Response
from werkzeug.security import check_password_hash
from common import defaults,validate,atomic,read_json,REQUEST,STATUS,SETTINGS,FORMATS
# Nur der lokale Administrator konfiguriert das Ziel der Statusabfrage.
PAPERLESS_URL = os.environ.get("PAPERLESS_URL", "").strip().rstrip("/")
if PAPERLESS_URL:
    target = urlsplit(PAPERLESS_URL)
    if (target.scheme not in ("http", "https") or not target.hostname
            or target.username is not None or target.query or target.fragment):
        raise ValueError("PAPERLESS_URL muss eine HTTP(S)-Basisadresse ohne Zugangsdaten sein.")

app=Flask(__name__); app.config['MAX_CONTENT_LENGTH']=8192
HASH=open('/etc/scanweb/password.hash').read().strip(); CSRF=secrets.token_urlsafe(32)
@app.before_request
def auth():
    a=request.authorization
    if not a or a.type!='basic' or a.username!='admin' or not check_password_hash(HASH,a.password or ''):
        return Response('Anmeldung erforderlich',401,{'WWW-Authenticate':'Basic realm="ScanNGX", charset="UTF-8"'})
    if request.method=='POST' and not hmac.compare_digest(request.form.get('csrf',''),CSRF): abort(403)
@app.after_request
def headers(r):
    r.headers['Cache-Control']='no-store'; r.headers['X-Frame-Options']='DENY'; r.headers['X-Content-Type-Options']='nosniff'; return r

def status():
    try:
        d=read_json(STATUS)
        if time.time()-d['updated']>20: d['state']='offline'
        return d
    except (OSError,ValueError,KeyError): return dict(state='offline',last='Kein aktueller Status',queue=[],request=False)
def settings():
    try: return validate(read_json(SETTINGS),physical=True)
    except (OSError,ValueError,KeyError): return defaults()
@app.get('/')
def index():
    return render_template_string(HTML,d=settings(),formats=FORMATS,csrf=CSRF,paperless_url=PAPERLESS_URL)
@app.get('/status')
def api_status():
    s=status(); s['request']=REQUEST.exists()
    if not PAPERLESS_URL:
        s['paperless'] = 'Nicht konfiguriert'
        return s
    try:
        r=requests.get(PAPERLESS_URL + '/api/',timeout=2,allow_redirects=False)
        s['paperless']= 'Erreichbar (HTTP '+str(r.status_code)+')' if r.status_code<500 else 'Serverfehler'
    except requests.RequestException: s['paperless']='Nicht erreichbar'
    return s
@app.post('/action')
def action():
    try:
        d=validate(dict(request.form),physical=request.form.get('action')=='save')
        if request.form.get('action')=='save': atomic(SETTINGS,d); return redirect(url_for('index'))
        if request.form.get('action')!='scan': abort(400)
        with open(REQUEST.parent/'lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if status()['state']!='ready' or REQUEST.exists(): return 'Scanner nicht bereit oder Auftrag ausstehend. Bitte zurückgehen.',409
            atomic(REQUEST,dict(created=time.time(),profile=d))
        return redirect(url_for('index'))
    except (ValueError,KeyError,OverflowError): return 'Ungültige Einstellungen. Bitte zurückgehen.',400
HTML='''<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ScanNGX</title><style>
*{box-sizing:border-box}body{font:16px system-ui,sans-serif;background:#f3f5f8;color:#182334;margin:0}main{max-width:900px;margin:auto;padding:24px}header{margin-bottom:20px}h1{margin:0;font-size:30px}h2{font-size:19px;margin-top:0}small,.muted{color:#526071}section{background:white;border:1px solid #dfe4eb;border-radius:14px;padding:20px;margin-bottom:16px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}label{display:block;font-size:14px;font-weight:600}select,input{font:inherit;width:100%;padding:10px;border:1px solid #b9c3cf;border-radius:7px;background:white;margin-top:5px}button{font:inherit;font-weight:600;padding:12px 18px;border:0;border-radius:8px;background:#1d4ed8;color:white;cursor:pointer;margin:8px 8px 0 0}button.secondary{background:#e8eef6;color:#173353}button:disabled{opacity:.45;cursor:not-allowed}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:9px;border-bottom:1px solid #eee;overflow-wrap:anywhere}#queue{overflow:auto}.status{font-weight:700;color:#1d4ed8}a{color:#1d4ed8} @media(prefers-color-scheme:dark){body{background:#111827;color:#e5e7eb}section{background:#1f2937;border-color:#374151}small,.muted{color:#b4bfce}select,input{background:#111827;color:#e5e7eb;border-color:#526071}td,th{border-color:#374151}.status,a{color:#93c5fd}}
</style><main><header><h1>ScanNGX</h1><small>Epson ES-500W II · Paperless-ngx</small></header><section><div class="grid"><div><small>Scanner</small><p class="status" id="scanner">Wird geladen</p></div><div><small>Paperless-Netzwerk</small><p class="status" id="paperless">Wird geladen</p></div><div><small>Letzte Meldung</small><p id="last">–</p></div></div></section><section><h2>Neuer Scan / Standardprofil</h2><form method="post" action="/action"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid"><label>Papierformat<select name="format" id="format">{% for f,dim in formats.items() %}<option value="{{f}}">{{f if f!='custom' else 'Benutzerdefiniert'}}{% if dim %} · {{dim[0]}} × {{dim[1]}} mm{% endif %}</option>{% endfor %}</select></label><label>Breite (mm)<input type="number" name="width" min="50" max="215.9" step="0.1" value="210"></label><label>Höhe (mm)<input type="number" name="height" min="50" max="393.7" step="0.1" value="297"></label><label>Auflösung<select name="dpi">{% for n in [150,200,300,400,600] %}<option {% if n==d.dpi %}selected{% endif %}>{{n}}</option>{% endfor %}</select></label><label>Farbmodus<select name="mode">{% for v,t in [('Color','Farbe'),('Gray','Graustufen'),('Lineart','Schwarz-Weiß')] %}<option value="{{v}}" {% if v==d.mode %}selected{% endif %}>{{t}}</option>{% endfor %}</select></label><label>Seiten<select name="duplex"><option value="1" {% if d.duplex %}selected{% endif %}>Duplex</option><option value="0" {% if not d.duplex %}selected{% endif %}>Simplex</option></select></label><label>Leerseiten (nur 300 dpi)<select name="blank"><option value="1" {% if d.blank %}selected{% endif %}>Entfernen</option><option value="0" {% if not d.blank %}selected{% endif %}>Behalten</option></select></label><label>JPEG-Qualität<input type="number" name="quality" min="70" max="100" value="{{d.quality}}"></label></div><p class="muted">Breite/Höhe gelten nur für Benutzerdefiniert. Physische Taste nutzt stets A4 und das gespeicherte Standardprofil. Format und Einstellungen gelten ansonsten nur für diesen Web-Scan. Zu kleine Abmessungen können Inhalte abschneiden.</p><button id="scan" name="action" value="scan" disabled>Scan starten</button><button class="secondary" name="action" value="save">Als Standardprofil speichern (A4)</button></form></section><section><h2>Paperless-Warteschlange <span id="count"></span></h2><div id="queue"><table><thead><tr><th>Datei</th><th>Größe</th><th>Status</th></tr></thead><tbody id="rows"></tbody></table></div><p class="muted">Automatischer Upload über bestehenden Timer. Keine Löschfunktion in dieser Oberfläche.</p>{% if paperless_url %}<a href="{{ paperless_url }}" target="_blank" rel="noopener noreferrer">Paperless öffnen</a>{% endif %}</section></main><script>
const labels={ready:'Bereit',offline:'Nicht verbunden / Dienst nicht erreichbar',scanning:'Scan läuft',connecting:'Verbinde'};const phases={pending:'Wartet auf Upload',uploading:'Upload läuft oder Status unklar',submitted:'An Paperless übergeben'};let running=false;async function refresh(){if(running)return;running=true;try{const r=await fetch('/status',{cache:'no-store'});if(!r.ok)throw Error();const d=await r.json();document.querySelector('#scanner').textContent=d.request?'Webauftrag wartet':(labels[d.state]||d.state);document.querySelector('#paperless').textContent=d.paperless;document.querySelector('#last').textContent=d.last||'–';document.querySelector('#scan').disabled=d.state!=='ready'||d.request;document.querySelector('#count').textContent='('+d.queue.length+')';const rows=document.querySelector('#rows');rows.replaceChildren();for(const f of d.queue){const tr=document.createElement('tr');for(const v of [f.name,(f.size/1048576).toFixed(2)+' MB',phases[f.phase]||f.phase]){const td=document.createElement('td');td.textContent=v;tr.append(td)}rows.append(tr)}if(!d.queue.length){const tr=document.createElement('tr');const td=document.createElement('td');td.colSpan=3;td.textContent='Keine ausstehenden PDFs';tr.append(td);rows.append(tr)}}catch(e){document.querySelector('#scanner').textContent='Status nicht verfügbar';document.querySelector('#scan').disabled=true}finally{running=false}}refresh();setInterval(refresh,3000);
</script></html>'''
