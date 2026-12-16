#!/usr/bin/env bash
#
# Deployment der Wetterstation als Azure App Service for Containers.
#
# Idempotent: vorhandene Ressourcen werden erkannt und nur noch konfiguriert.
# Alle Werte lassen sich per Umgebungsvariable uebersteuern, z. B.
#   APP=meine-wetterstation LOCATION=germanywestcentral ./deploy/azure-deploy.sh
#
set -euo pipefail

# --- Azure ---------------------------------------------------------------
RG=${RG:-rg-ipad-wetterstation}
LOCATION=${LOCATION:-westeurope}
PLAN=${PLAN:-asp-ipad-wetterstation}
APP=${APP:-ipad-wetterstation-essen}
SKU=${SKU:-B1}

# --- Image ---------------------------------------------------------------
# Muss linux/amd64 sein - App Service Linux laeuft auf x86_64. Auf einem
# Apple-Silicon-Mac deshalb zwingend mit --platform bauen.
IMAGE=${IMAGE:-docker.io/olivermichelsbechtle/ipad-wetterstation:amd64}
ENGINE=${ENGINE:-podman}

# --- Anzeige -------------------------------------------------------------
LOCATION_NAME=${LOCATION_NAME:-Essen}
LATITUDE=${LATITUDE:-51.4556}
LONGITUDE=${LONGITUDE:-7.0116}
TIMEZONE=${TIMEZONE:-Europe/Berlin}
THEME=${THEME:-auto}

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONWARNINGS=ignore   # daempft Syntaxwarnungen der Azure CLI

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

usage() {
    cat <<USAGE
Aufruf: $(basename "$0") [schritt ...]

  image     Image lokal fuer amd64 bauen und in die Registry pushen
  infra     Resource Group, App Service Plan und Web App anlegen
  config    App Settings, HTTPS-Zwang und Always On setzen
  verify    Ueber reines HTTP pruefen, ob die Anzeige ausgeliefert wird
  deploy    infra + config + verify (Standard)
  all       image + deploy

Wichtige Variablen: RG LOCATION PLAN APP SKU IMAGE ENGINE
                    LOCATION_NAME LATITUDE LONGITUDE TIMEZONE THEME
USAGE
}

# -------------------------------------------------------------------------
step_image() {
    say "Image bauen (linux/amd64) und pushen: $IMAGE"
    # --platform ist auf Apple Silicon zwingend, sonst entsteht ein
    # arm64-Image, das App Service nicht starten kann.
    "$ENGINE" build --platform linux/amd64 -t "$IMAGE" "$REPO_ROOT"
    # Der Tag muss exakt dem entsprechen, worauf die Web App zeigt - sonst
    # quittiert App Service den Start mit 503 und "manifest unknown".
    "$ENGINE" push "$IMAGE"
}

step_infra() {
    say "Resource Group $RG ($LOCATION)"
    if [[ "$(az group exists -n "$RG")" == "true" ]]; then
        echo "existiert bereits"
    else
        az group create -n "$RG" -l "$LOCATION" -o none
    fi

    say "App Service Plan $PLAN ($SKU, Linux)"
    if az appservice plan show -g "$RG" -n "$PLAN" -o none 2>/dev/null; then
        echo "existiert bereits"
    else
        az appservice plan create -g "$RG" -n "$PLAN" \
            --is-linux --sku "$SKU" --location "$LOCATION" -o none
    fi

    say "Web App $APP"
    if az webapp show -g "$RG" -n "$APP" -o none 2>/dev/null; then
        echo "existiert bereits - setze nur das Image"
        az webapp config set -g "$RG" -n "$APP" \
            --linux-fx-version "DOCKER|$IMAGE" -o none
    else
        az webapp create -g "$RG" -p "$PLAN" -n "$APP" \
            --container-image-name "$IMAGE" -o none
    fi
}

step_config() {
    # WEBSITES_PORT ist Pflicht: App Service leitet sonst auf Port 80, der
    # Container lauscht aber auf 8080.
    say "App Settings"
    az webapp config appsettings set -g "$RG" -n "$APP" --settings \
        WEBSITES_PORT=8080 \
        LOCATION_NAME="$LOCATION_NAME" \
        LATITUDE="$LATITUDE" \
        LONGITUDE="$LONGITUDE" \
        TIMEZONE="$TIMEZONE" \
        THEME="$THEME" \
        -o none

    # Kern des Projekts: das iPad hat abgelaufene Wurzelzertifikate und
    # kommt ueber TLS nicht herein. Ohne diese Zeile leitet App Service
    # jeden HTTP-Aufruf auf HTTPS um und das Display bleibt schwarz.
    say "HTTPS-Zwang abschalten"
    az webapp update -g "$RG" -n "$APP" --https-only false -o none

    # Haelt den Container geladen, auch wenn das iPad mal laenger pausiert.
    say "Always On"
    az webapp config set -g "$RG" -n "$APP" --always-on true -o none

    az webapp restart -g "$RG" -n "$APP" -o none
    echo "Neustart ausgeloest"
}

step_verify() {
    local url="http://$(az webapp show -g "$RG" -n "$APP" --query defaultHostName -o tsv)"

    say "Warte auf den Container unter $url"
    # Der erste Pull eines ~190-MB-Images dauert gut eine Minute.
    curl -fsS --retry 40 --retry-delay 8 --retry-all-errors --max-time 400 \
        -o /dev/null "$url/healthz"
    echo "healthz: ok"

    say "Keine Umleitung auf HTTPS?"
    local code
    code=$(curl -s --max-time 30 -o /dev/null -w '%{http_code}' "$url/")
    if [[ "$code" == "200" ]]; then
        echo "HTTP $code - reines HTTP wird bedient"
    else
        echo "HTTP $code - erwartet war 200; https-only pruefen" >&2
        return 1
    fi

    say "Bild abrufen"
    curl -s --max-time 120 -o /dev/null \
        -w 'display.png: HTTP %{http_code}, %{size_download} Bytes, %{time_total}s\n' \
        "$url/display.png"

    printf '\nURL fuer das iPad: %s/\n' "$url"
}

# -------------------------------------------------------------------------
[[ $# -eq 0 ]] && set -- deploy

for step in "$@"; do
    case "$step" in
        image)  step_image ;;
        infra)  step_infra ;;
        config) step_config ;;
        verify) step_verify ;;
        deploy) step_infra; step_config; step_verify ;;
        all)    step_image; step_infra; step_config; step_verify ;;
        -h|--help|help) usage; exit 0 ;;
        *) echo "Unbekannter Schritt: $step" >&2; usage >&2; exit 1 ;;
    esac
done
