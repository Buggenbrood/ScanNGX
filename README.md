# ScanNGX

ScanNGX macht den **Epson WorkForce ES-500W II** über einen Linux-Container
bedienbar. Ein Scan lässt sich über die Taste am USB-Scanner oder die
deutschsprachige Weboberfläche starten. Die fertigen PDFs landen in
`/srv/scans/pending/`, wo ein separater Dienst sie für Paperless-ngx abholen kann.

**Vor der Installation** — Das Skript erweitert einen bereits eingerichteten
Scan-LXC mit systemd und APT. Es ersetzt den bisherigen Scandienst. Die
Einrichtung der USB-Durchreichung, einer Netzwerkfreigabe und des
Paperless-Upload-Timers ist nicht enthalten.

## Voraussetzungen prüfen

Der Container benötigt USB-Zugriff auf den Scanner (Kennung `04b8:0185`).
Der SANE-Treiber muss den automatischen Einzug, die gewählten Scanmodi und
die in [scan-to-pdf](scan-to-pdf) verwendeten ADF-Optionen unterstützen.
Bei mehreren Scannern prüfen, welches Gerät SANE standardmäßig verwendet.

Das Installationsskript prüft vorab, ob alle vier Dateien vorhanden sind.

| Datei | Zweck |
| --- | --- |
| `/usr/local/bin/epson-button.py` | Bisherige Tastensteuerung |
| `/usr/local/bin/scan-to-pdf` | Bisheriges Scanskript |
| `/etc/systemd/system/epson-scan.service` | Bestehender systemd-Dienst |
| `/etc/paperless.conf` | Lokale Konfiguration des vorhandenen Uploads |

Keine leeren Platzhalter anlegen. Die Prüfung kontrolliert nur das Vorhandensein
der Dateien. Prüfe separat, ob der Upload-Dienst PDFs aus dem richtigen Ordner
lesen kann. Das Scanskript verwendet restriktive Dateirechte (`umask 077`).

## Installation im Scan-LXC

Vorher einen Snapshot des Containers oder eine vollständige Sicherung erstellen.
Das Skript und die Dienstdefinitionen vor dem Ausführen mit Root-Rechten prüfen.

```bash
git clone https://github.com/Buggenbrood/ScanNGX.git
cd ScanNGX
sudo ./install.sh
```

Das Skript installiert die Abhängigkeiten über APT, legt das Dienstkonto
`scanweb` an und fragt bei der ersten Einrichtung nach einem Passwort mit
mindestens zwölf Zeichen. Es speichert den Hash in `/etc/scanweb/password.hash`.
Die bisherigen beiden Skripte und die alte Unit sichert es unter
`/root/scanweb-backup-<Zeitstempel>/`. Diese Kopie ersetzt keine vollständige
Sicherung der Installation.

## Weboberfläche öffnen

Die Weboberfläche verwendet HTTP Basic und lauscht nur auf `127.0.0.1:8080`
im Container. Für den Zugriff vom Arbeitsplatz einen SSH-Tunnel öffnen.
`benutzer` und `scan-lxc` durch den eigenen SSH-Benutzer und Hostnamen ersetzen.

```bash
ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 benutzer@scan-lxc
```

Den Tunnel geöffnet lassen und im Browser [ScanNGX](http://127.0.0.1:18080/)
aufrufen. Der Benutzername lautet `admin`. Alternativ kann ein lokaler
HTTPS-Reverse-Proxy den Zugriff im internen Netz bereitstellen. Den
unverschlüsselten Port nicht im Netzwerk oder Internet freigeben.

## Scannen

1. Papier einlegen und auf die Anzeige **Bereit** warten.
2. Papierformat, Auflösung und Farbmodus wählen. Zur Auswahl stehen A4, A5,
   A6, Letter, Legal und eigene Maße sowie 150, 200, 300, 400 oder 600 dpi.
3. Simplex oder Duplex, Leerseitenerkennung und JPEG-Qualität (70–100) festlegen.
4. **Scan starten** erstellt einen einzelnen Auftrag. **Als Standardprofil
   speichern (A4)** legt die Voreinstellungen für die physische Taste fest.
   Diese verwendet immer A4.

Die Leerseitenerkennung entfernt Seiten nur bei 300 dpi. Werden alle Seiten
als leer eingestuft, bleiben alle erhalten. Bei blassen Vorlagen oder kleinen
Randnotizen die Option **Behalten** wählen und die PDF vor dem Entsorgen
der Originale kontrollieren.

## Paperless-ngx

Der Link und die Erreichbarkeitsprüfung sind optional. Dazu auf dem Scan-LXC
die Datei `/etc/scanweb/scanweb.env` mit einer internen Basisadresse ohne
Zugangsdaten anlegen. Der folgende Hostname ist fiktiv.

```ini
PAPERLESS_URL=https://paperless.example.invalid
```

```bash
sudo chown root:root /etc/scanweb/scanweb.env
sudo chmod 600 /etc/scanweb/scanweb.env
sudo systemctl restart scanweb.service
```

Ohne diese Einstellung bleibt das Scannen verfügbar. Die Statusabfrage ruft
`/api/` ohne Token auf. Auch HTTP 401 oder 403 zeigen, dass der Server
antwortet. Ein erfolgreicher Import ist damit nicht bestätigt. ScanNGX
wertet für die Warteschlange optional gleichnamige JSON-Dateien mit dem
Feld `phase` aus. Den tatsächlichen Upload übernimmt der vorhandene Timer.

## Betrieb und Fehlersuche

```bash
scanimage -L
sudo systemctl status epson-scan.service scanweb.service
sudo journalctl -u epson-scan.service -u scanweb.service -n 50
sudo systemctl list-timers
```

Bei **Nicht verbunden** die USB-Durchreichung und das Dienstprotokoll prüfen.
Bei ausstehenden PDFs den Upload-Timer, die Zugriffsrechte und den freien
Speicherplatz kontrollieren. Fehlgeschlagene Scans können vollständige
Dokumente unter `/srv/scans/failed/` hinterlassen. Zugriff einschränken und
diese Dateien nach der Fehlerprüfung gemäß der eigenen Löschfrist entfernen.

| Datei | Aufgabe |
| --- | --- |
| [install.sh](install.sh) | Pakete, Dienstkonto und systemd-Units einrichten |
| [webapp.py](webapp.py) | Anmeldung, Webformular, Status und Warteschlange |
| [common.py](common.py) | Profile prüfen und JSON-Dateien atomar schreiben |
| [worker.py](worker.py) | USB-Taste überwachen und Webaufträge abarbeiten |
| [scan-to-pdf](scan-to-pdf) | SANE aufrufen, PDF erzeugen und zur Abholung bereitstellen |
| [prepare.py](prepare.py) | Leerseiten erkennen und JPEG-Seiten vorbereiten |

Der USB-Dienst läuft als root, die Webanwendung unter `scanweb`. Skripte und
Scanverzeichnisse vor unbefugten Schreibzugriffen schützen. Für Tests nur
fiktive Dokumente verwenden. Echte Scans, Zugangsdaten und interne Konfigurationen
außerhalb des öffentlichen Repositorys aufbewahren. Die [.gitignore](.gitignore)
schützt keine bereits versionierten Dateien.

## Lizenz

[MIT](LICENSE)
