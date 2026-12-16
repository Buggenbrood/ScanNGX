#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Als root im Scan-LXC ausführen'; exit 1; }
cd "$(dirname "$0")"
for f in /usr/local/bin/epson-button.py /usr/local/bin/scan-to-pdf /etc/systemd/system/epson-scan.service /etc/paperless.conf; do [[ -f $f ]] || { echo "Fehlt: $f"; exit 1; }; done
apt update
apt install -y python3-flask python3-waitress python3-usb python3-pil python3-numpy python3-scipy python3-requests img2pdf sane-utils
id scanweb >/dev/null 2>&1 || useradd --system --user-group --home-dir /var/lib/scanweb --shell /usr/sbin/nologin scanweb
install -d -m 755 /opt/scanweb
install -d -m 750 -o root -g scanweb /etc/scanweb
install -d -m 700 -o scanweb -g scanweb /var/lib/scanweb
# root worker may read web settings; web user cannot read root status directory except group read.
if [[ ! -s /etc/scanweb/password.hash ]]; then
 python3 - <<'PY'
from getpass import getpass
from werkzeug.security import generate_password_hash
import os
p=getpass('ScanNGX Passwort (mindestens 12 Zeichen): ')
if len(p)<12 or p!=getpass('Passwort wiederholen: '): raise SystemExit('Passwort zu kurz oder unterschiedlich')
fd=os.open('/etc/scanweb/password.hash',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o640)
with os.fdopen(fd,'w') as f: f.write(generate_password_hash(p))
PY
fi
chown root:scanweb /etc/scanweb/password.hash
chmod 0640 /etc/scanweb/password.hash
backup=/root/scanweb-backup-$(date +%Y%m%d-%H%M%S)
mkdir -m 700 "$backup"
cp -a /usr/local/bin/scan-to-pdf /usr/local/bin/epson-button.py /etc/systemd/system/epson-scan.service "$backup/"
echo "Backup: $backup"
systemctl stop epson-scan.service
systemctl stop scanweb.service 2>/dev/null || true
install -m 644 common.py worker.py prepare.py webapp.py /opt/scanweb/
install -m 755 scan-to-pdf /usr/local/bin/scan-to-pdf
cat >/etc/tmpfiles.d/scanweb.conf <<'EOF'
d /run/scanweb 0755 root root -
d /run/scanweb/inbox 0700 scanweb scanweb -
d /run/scanweb/status 2750 root scanweb -
EOF
systemd-tmpfiles --create /etc/tmpfiles.d/scanweb.conf
cat >/etc/systemd/system/epson-scan.service <<'EOF'
[Unit]
Description=Epson ES-500W II Scan Service
After=systemd-tmpfiles-setup.service
StartLimitIntervalSec=0
[Service]
Type=simple
User=root
ExecStart=/usr/bin/python3 -u /opt/scanweb/worker.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
cat >/etc/systemd/system/scanweb.service <<'EOF'
[Unit]
Description=ScanNGX Web Interface
After=network.target systemd-tmpfiles-setup.service
[Service]
User=scanweb
Group=scanweb
WorkingDirectory=/opt/scanweb
EnvironmentFile=-/etc/scanweb/scanweb.env
# HTTP Basic nur über Loopback. Fernzugriff per SSH-Tunnel oder lokalem HTTPS-Proxy.
ExecStart=/usr/bin/python3 -m waitress --listen=127.0.0.1:8080 webapp:app
Restart=on-failure
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/run/scanweb/inbox /var/lib/scanweb
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now epson-scan.service scanweb.service
systemctl is-active epson-scan.service scanweb.service
echo 'ScanNGX: http://127.0.0.1:8080  Benutzer: admin'
