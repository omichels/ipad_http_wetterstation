# iPad-Wetterstation

Wetter- und Uhrzeitanzeige für ein altes iPad Mini, dessen TLS-Zertifikate
abgelaufen sind. Ein Docker-Container auf einer Cloud-Instanz rendert das
komplette Display serverseitig zu einem PNG; das iPad lädt nur noch dieses
Bild per **HTTP** nach. Kein TLS, kein modernes JavaScript, kein App Store.

![Beispiel](docs/beispiel.png)

## Wie es funktioniert

```
Open-Meteo (HTTPS)  ──►  Container  ──►  SVG  ──►  CairoSVG  ──►  PNG 2048×1536
                                                                        │
                                               iPad Mini  ◄── HTTP ─────┘
                                            (14 KB HTML + 1 Bild/Minute)
```

* **Wetterdaten**: [Open-Meteo](https://open-meteo.com/) – kostenlos, kein API-Key.
  Werden alle `WEATHER_TTL` Sekunden (Standard: 10 min) geholt.
* **Bild**: wird einmal pro Minute neu gezeichnet, damit die Uhr stimmt, und
  bis zum Minutenwechsel aus dem Speicher ausgeliefert.
* **iPad**: bekommt eine winzige ES5-Seite (kein `let`, kein Arrow-Function –
  Safari 9 kennt das nicht). Sie lädt das PNG in ein `new Image()` und tauscht
  es erst nach `onload` aus, dadurch flackert nichts. Der Reload ist auf den
  Minutenwechsel synchronisiert; ein Watchdog-Intervall fängt hängende Timer
  nach Standby oder Netzwerkverlust ab.
* **Theme**: `auto` schaltet nach Sonnenauf-/untergang zwischen hell und dunkel
  (`is_day` aus der API).
* **Ausfallsicher**: Ist Open-Meteo nicht erreichbar, bleibt der letzte gute
  Stand stehen und wird als `veraltet` markiert. Gab es noch nie Daten, zeigt
  das Display weiterhin Uhrzeit und Datum plus einen Hinweis – es bleibt nie leer.

## Schnellstart

```bash
cp .env.example .env     # Ort, Theme usw. anpassen
docker compose up -d --build
curl -I http://localhost:8080/display.png
```

Im Browser `http://localhost:8080/` öffnen – das ist exakt die Seite, die das
iPad sieht.

### Podman statt Docker

Funktioniert unverändert (`podman build`, `podman run`, `podman compose`). Zwei
Eigenheiten: Podman ignoriert die `HEALTHCHECK`-Anweisung im OCI-Format – mit
`--format docker` beim Build bleibt sie erhalten. Und auf einem Apple-Silicon-Mac
entsteht standardmäßig ein arm64-Image; für eine x86_64-Instanz entweder
`--platform linux/amd64` setzen oder, einfacher und schneller, direkt auf der
Instanz bauen.

## Auf der Cloud-Instanz

```bash
git clone <dieses-repo> wetterstation && cd wetterstation
cp .env.example .env && $EDITOR .env
docker compose up -d --build
```

Für eine Adresse ohne Portangabe (`http://<ip>/`) in `docker-compose.yml`
das Port-Mapping auf `"80:8080"` ändern.

**Firewall**: Port 80/8080 möglichst nur für die eigene öffentliche IP
freigeben (Security Group / `ufw allow from <ip>`). Zusätzlich kann
`ACCESS_TOKEN` gesetzt werden – dann ist alles nur unter `?k=<token>`
erreichbar. Das ist Verschleierung, keine Verschlüsselung (siehe unten).

**Traffic**: ein PNG ist rund 160 KB, bei einem Abruf pro Minute also
ca. 230 MB/Tag bzw. 7 GB/Monat ausgehend. Bei Anbietern mit Egress-Abrechnung
lohnt es sich, `DISPLAY_SCALE=1` zu setzen (ca. 50 KB) oder den Minutentakt
in `app/templates/index.html` auf z. B. 5 Minuten zu strecken.

## Deployment auf Azure App Service

`deploy/azure-deploy.sh` legt alles an und ist idempotent – ein erneuter Lauf
erkennt vorhandene Ressourcen und konfiguriert nur noch nach.

```bash
az login
./deploy/azure-deploy.sh all      # Image bauen + pushen, dann deployen
./deploy/azure-deploy.sh deploy   # nur die Azure-Seite (Standard)
./deploy/azure-deploy.sh verify   # nur pruefen
```

Abweichende Werte per Umgebungsvariable, z. B.
`APP=wetter-koeln LOCATION_NAME=Köln LATITUDE=50.9375 LONGITUDE=6.9603 ./deploy/azure-deploy.sh`.

Abräumen: `./deploy/azure-destroy.sh` (fragt nach und verlangt den RG-Namen
zur Bestätigung).

### Drei Fallstricke, die das Skript abdeckt

* **`--https-only false`** ist der Kern der Übung. App Service erzwingt sonst
  HTTPS, und genau daran scheitert das iPad mit seinen abgelaufenen
  Wurzelzertifikaten – die Anzeige bliebe schwarz.
* **`WEBSITES_PORT=8080`** muss gesetzt sein. Ohne das leitet App Service auf
  Port 80, wo nichts lauscht.
* **Der Image-Tag muss exakt dem entsprechen, worauf die Web App zeigt.** Ein
  Tag-Versehen quittiert App Service mit 503 und `manifest unknown` im Log –
  nicht mit einer verständlichen Fehlermeldung. Und das Image muss
  `linux/amd64` sein; auf Apple Silicon also zwingend mit `--platform` bauen.

### Kosten und Zugriff

Der B1-Linux-Plan kostet rund 13 €/Monat und läuft durch. `azure-destroy.sh`
ist der Weg, das wieder loszuwerden.

Die Web App ist öffentlich und unverschlüsselt erreichbar. Wer die URL kennt,
sieht die Anzeige; wer im Netzpfad sitzt, kann das Bild manipulieren. Für eine
Wetteranzeige ohne Geheimnisse vertretbar – sauberer sind Access Restrictions
auf die eigene IP:

```bash
az webapp config access-restriction add -g rg-ipad-wetterstation   -n ipad-wetterstation-essen --rule-name zuhause --action Allow   --ip-address <deine-ip>/32 --priority 100
```

## iPad einrichten

1. **Einstellungen → Allgemein → Automatische Sperre → Nie**, Ladekabel dran lassen.
2. Safari öffnen, `http://<ip-der-instanz>/` aufrufen (bewusst **http**, nicht https).
3. Teilen-Symbol → **Zum Home-Bildschirm**. Über dieses Icon gestartet läuft die
   Seite ohne Safari-Leisten im Vollbild.
4. Optional **Einstellungen → Bedienungshilfen → Geführter Zugriff**, damit ein
   Fingertipp nicht aus der Anzeige herausführt.

Ein roter Punkt oben rechts erscheint, wenn drei Ladeversuche hintereinander
fehlschlagen – dann ist die Instanz oder das WLAN weg, nicht die Anzeige kaputt.

## Konfiguration

Alles über `.env`:

| Variable | Standard | Bedeutung |
|---|---|---|
| `LOCATION_NAME` | `Essen` | Beschriftung in der Fußzeile |
| `LATITUDE` / `LONGITUDE` | `51.4556` / `7.0116` | Koordinaten für Open-Meteo |
| `TIMEZONE` | `Europe/Berlin` | Zeitzone für Uhr und Vorhersage |
| `CANVAS_WIDTH` / `CANVAS_HEIGHT` | `1024` / `768` | Layoutfläche in Punkten (4:3) |
| `DISPLAY_SCALE` | `2` | Rasterfaktor; 2 = Retina → 2048×1536 px |
| `THEME` | `auto` | `auto` \| `dark` \| `light` |
| `FONT_FAMILY` | `Liberation Sans, …` | Schriftstapel für das SVG |
| `WEATHER_TTL` | `600` | Sekunden zwischen Open-Meteo-Abfragen |
| `REFRESH_SECONDS` | `120` | Watchdog-Reload im Browser (min. 30) |
| `HOURLY_SLOTS` | `8` | Kacheln in „Nächste Stunden" |
| `DAILY_SLOTS` | `4` | Kacheln in „Nächste Tage" |
| `PORT` | `8080` | Port im Container |
| `ACCESS_TOKEN` | leer | wenn gesetzt: `?k=<token>` ist Pflicht |

Für ein iPad Mini 1 (non-Retina): `DISPLAY_SCALE=1`.

## Endpunkte

| Pfad | Zweck |
|---|---|
| `/` | Anzeigeseite fürs iPad |
| `/display.png` | Das gerenderte Bild; `?theme=dark\|light\|auto` übersteuert das Theme |
| `/display.svg` | Dieselbe Szene als SVG – praktisch zum Feintunen des Layouts |
| `/healthz` | Liveness für Docker/Monitoring |

## Sicherheit

Die Verbindung iPad ↔ Instanz ist **unverschlüsselt und nicht authentifiziert**.
Das ist der Zweck der Übung, aber die Konsequenzen sollte man kennen:

* Jeder im selben Netz sieht den Inhalt und kann das Bild manipulieren
  (gefälschte Uhrzeit, gefälschtes Wetter). Mehr Schaden ist nicht möglich –
  der Container verarbeitet ausschließlich öffentliche Wetterdaten, es gibt
  keine Anmeldung, keine Cookies, keine Eingabefelder.
* `ACCESS_TOKEN` steht im Klartext in jeder Anfrage. Es hält Scanner fern,
  ersetzt aber keine Firewall-Regel.
* Der Container läuft als unprivilegierter Benutzer, mit `read_only`-Dateisystem,
  ohne Capabilities und ohne `no-new-privileges`.

Niemals Geheimnisse in diese Anzeige packen.

## Layout anpassen

Die Geometrie steckt komplett in `_layout()` in `app/render.py` – Koordinaten
beziehen sich auf die 1024×768-Fläche und werden proportional mitskaliert.
Das Markup liegt in `app/templates/display.svg.j2`, die Wetter-Icons in
`app/icons.py` (reine SVG-Primitive in einem 100×100-Raster; gleichfarbige,
überlappende Kreise verschmelzen zu einer Silhouette).

Zum Ausprobieren ohne Server:

```bash
./preview.sh          # schreibt out/display-light.png und out/display-dark.png
```

Eigene Schrift: TTF/OTF nach `fonts/` legen, `FONT_FAMILY` auf den
Familiennamen setzen, Image neu bauen.

## Aufbau

```
deploy/
  azure-deploy.sh         Azure-Deployment, idempotent
  azure-destroy.sh        Resource Group wieder abraeumen
app/
  main.py                 Flask-Routen, Minuten-Cache, Token-Prüfung
  config.py               alle Umgebungsvariablen und die beiden Farbpaletten
  weather.py              Open-Meteo-Client, WMO-Codes, deutsche Texte
  render.py               Layout-Geometrie, SVG-Aufbau, Rasterung
  icons.py                Wetter-Icons als SVG-Primitive
  templates/
    display.svg.j2        das Display
    index.html            die ES5-Seite fürs iPad
```
