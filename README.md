# ScanNGX

ScanNGX lets you operate an **Epson WorkForce ES-500W II** from a Linux container.
Start a scan with the button on the USB scanner or through the German-language
web interface. ScanNGX saves PDFs in `/srv/scans/pending/`, where a separate
service can pick them up for Paperless-ngx.

**Before you install** — The installer replaces the scanning service in an
existing LXC container that uses systemd and APT. You need to configure USB
passthrough, network shares, and the Paperless upload timer separately.

## Check the prerequisites

The container needs USB access to the scanner (USB ID `04b8:0185`). The SANE
driver must support the automatic document feeder (ADF), your selected scan
modes, and the ADF options used in [scan-to-pdf](scan-to-pdf). If you have
multiple scanners, check which one SANE uses by default.

The installer checks that all four files exist before proceeding.

| File | Purpose |
| --- | --- |
| `/usr/local/bin/epson-button.py` | Existing scanner button handler |
| `/usr/local/bin/scan-to-pdf` | Existing scan script |
| `/etc/systemd/system/epson-scan.service` | Existing systemd service |
| `/etc/paperless.conf` | Local configuration for the existing upload service |

Do not create empty placeholder files. The installer only checks whether the
files exist. Verify separately that the upload service can read PDFs from the
correct directory. The scan script uses restrictive permissions (`umask 077`).

## Install ScanNGX in the LXC container

Take a container snapshot or make a full backup first. Review the installer
and service definitions before running the installer as root.

```bash
git clone https://github.com/Buggenbrood/ScanNGX.git
cd ScanNGX
sudo ./install.sh
```

The installer uses APT to install dependencies and creates the `scanweb`
service account. On first setup, it prompts you for a password of at least
12 characters and stores the hash in `/etc/scanweb/password.hash`.
It backs up the two existing scripts and the old systemd unit in
`/root/scanweb-backup-<timestamp>/`. Keep a separate full backup of your installation.

## Open the web interface

The web interface uses HTTP Basic authentication and listens only on
`127.0.0.1:8080` inside the container. To connect from your workstation,
open an SSH tunnel. Replace `benutzer` with your SSH username and `scan-lxc`
with the container's hostname.

```bash
ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 benutzer@scan-lxc
```

Keep the tunnel open and visit [ScanNGX](http://127.0.0.1:18080/) in your
browser. Sign in as `admin`. You can also use a local HTTPS reverse proxy
to provide access on your internal network. Do not expose the unencrypted
port to your network or the internet.

## Scan a document

1. Load the paper and wait for **Bereit** (Ready).
2. Choose the paper size, resolution, and color mode. Supported sizes include
   A4, A5, A6, Letter, Legal, and custom dimensions. Available resolutions
   are 150, 200, 300, 400, and 600 dpi.
3. Choose single-sided (simplex) or double-sided (duplex) scanning, set the
   blank page detection option, and select the JPEG quality (70–100).
4. Select **Scan starten** (Start scan) to submit a single job. To save the
   settings for the physical scanner button, select **Als Standardprofil speichern (A4)**
   (Save as default profile). The button always uses A4.

Blank page detection removes pages only at **300 dpi**. If it classifies every
page as blank, ScanNGX keeps all pages. For faint originals or small notes in
the margins, select **Behalten** (Keep). Check the PDF before discarding the originals.

## Paperless-ngx

The Paperless link and connectivity check are optional. To enable them, create
`/etc/scanweb/scanweb.env` in the scan container and enter your internal
Paperless base URL without credentials. Replace the example hostname below.

```ini
PAPERLESS_URL=https://paperless.example.invalid
```

```bash
sudo chown root:root /etc/scanweb/scanweb.env
sudo chmod 600 /etc/scanweb/scanweb.env
sudo systemctl restart scanweb.service
```

Scanning works without this setting. The connectivity check requests `/api/`
without a token. HTTP 401 and 403 also indicate that the server is responding.
This check cannot confirm whether an import succeeded.

For queue status, ScanNGX can read the `phase` field from JSON files with the
same base name as the PDFs. The existing timer handles uploads.

## Operations and troubleshooting

```bash
scanimage -L
sudo systemctl status epson-scan.service scanweb.service
sudo journalctl -u epson-scan.service -u scanweb.service -n 50
sudo systemctl list-timers
```

If the interface shows **Nicht verbunden** (Disconnected), check USB passthrough
and the service logs. If PDFs remain in the queue, check the upload timer,
file permissions, and available disk space.

Failed scans may leave complete documents in `/srv/scans/failed/`. Restrict
access to this directory. After troubleshooting, delete these files according
to your retention policy.

| File | Purpose |
| --- | --- |
| [install.sh](install.sh) | Installs packages and sets up the service account and systemd units |
| [webapp.py](webapp.py) | Handles authentication, the scan form, status, and the queue |
| [common.py](common.py) | Validates profiles and writes JSON files atomically |
| [worker.py](worker.py) | Monitors the scanner button and processes jobs from the web interface |
| [scan-to-pdf](scan-to-pdf) | Runs SANE, creates PDFs, and makes them available for pickup |
| [prepare.py](prepare.py) | Detects blank pages and prepares JPEG images for each page |

The USB service runs as root. The web application runs as `scanweb`. Protect
scripts and scan directories against unauthorized writes. Use only dummy
documents for testing. Keep real scans, credentials, and internal configuration
files out of the public repository. [.gitignore](.gitignore) has no effect on
files that Git already tracks.

## License

[MIT](LICENSE)
