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
warn() { printf '\033[33m%s\033[0m\n' "$*" >&2; }

# Digest, den der Tag GERADE IN DER REGISTRY hat. Bewusst nicht aus dem
# lokalen Cache: "$ENGINE image inspect" liefert auch dann noch einen
# RepoDigest, wenn der Push danebengegangen ist - und genau dieser Fall soll
# hier auffallen.
registry_digest() {
    local image=$1 digest=""
    if command -v skopeo >/dev/null 2>&1; then
        digest=$(skopeo inspect --format '{{.Digest}}' "docker://$image" 2>/dev/null || true)
    fi
    [[ -n "$digest" ]] || digest=$(hub_digest "$image")
    printf '%s' "$digest"
}

# Fallback ohne Zusatzwerkzeug - deckt Docker Hub ab, also den Standardfall
# dieses Projekts. Fuer andere Registries skopeo installieren.
hub_digest() {
    local image=$1 repo tag token
    case "$image" in
        docker.io/*)  repo=${image#docker.io/} ;;
        *.*/*)        printf ''; return ;;   # fremde Registry
        *)            repo=$image ;;
    esac
    tag=${repo##*:}
    repo=${repo%:*}
    [[ "$repo" == */* ]] || repo="library/$repo"

    token=$(curl -fsS --max-time 20 \
        "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$repo:pull" \
        2>/dev/null | sed -n 's/.*"token":"\([^"]*\)".*/\1/p' || true)
    [[ -n "$token" ]] || { printf ''; return; }

    curl -fsSI --max-time 20 -H "Authorization: Bearer $token" \
        -H "Accept: application/vnd.oci.image.index.v1+json" \
        -H "Accept: application/vnd.oci.image.manifest.v1+json" \
        -H "Accept: application/vnd.docker.distribution.manifest.list.v2+json" \
        -H "Accept: application/vnd.docker.distribution.manifest.v2+json" \
        "https://registry-1.docker.io/v2/$repo/manifests/$tag" 2>/dev/null \
        | tr -d '\r' | sed -n 's/^[Dd]ocker-[Cc]ontent-[Dd]igest: *//p' || true
}

# Worauf die Web App zeigen soll. Ein Digest ist unveraenderlich - damit
# zieht App Service zwingend genau dieses Image und nicht das, was es sich
# unter dem Tag gemerkt hat.
image_ref() {
    local digest
    digest=$(registry_digest "$IMAGE")
    if [[ -n "$digest" ]]; then
        printf '%s@%s' "${IMAGE%:*}" "$digest"
    else
        warn "Digest nicht aufloesbar - fahre mit dem Tag $IMAGE fort."
        printf '%s' "$IMAGE"
    fi
}

usage() {
    cat <<USAGE
Aufruf: $(basename "$0") [schritt ...]

  image     Image lokal fuer amd64 bauen, pushen und den Push gegenpruefen
  infra     Resource Group, App Service Plan und Web App anlegen
            (die Web App zeigt auf den Digest, nicht auf den Tag)
  config    App Settings, HTTPS-Zwang und Always On setzen
  verify    Digest abgleichen, dann ueber reines HTTP pruefen, ob die
            Anzeige ausgeliefert wird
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

    # Ohne diese Gegenprobe faellt ein misslungener Push nicht auf: der Tag
    # bleibt gueltig, App Service startet weiter die Vorversion, und verify
    # meldet trotzdem Erfolg.
    say "Push gegenpruefen"
    local pushed remote
    pushed=$("$ENGINE" image inspect "$IMAGE" --format '{{.Digest}}' 2>/dev/null || true)
    remote=$(registry_digest "$IMAGE")
    echo "gebaut    : ${pushed:-unbekannt}"
    echo "Registry  : ${remote:-nicht aufloesbar}"
    if [[ -z "$remote" ]]; then
        warn "Digest nicht aufloesbar - Push ungeprueft."
    elif [[ "$pushed" != "$remote" ]]; then
        echo "Der Push ist nicht angekommen: in der Registry liegt ein anderes Image." >&2
        echo "Anmeldung pruefen ($ENGINE login) und erneut pushen." >&2
        return 1
    else
        echo "stimmt ueberein"
    fi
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

    # Per Digest statt per Tag: ein Neustart auf unveraendertem Tag laesst
    # App Service beim bereits gezogenen Image - die neue Version kaeme nie an.
    local ref
    ref=$(image_ref)

    say "Web App $APP"
    echo "Image: $ref"
    if az webapp show -g "$RG" -n "$APP" -o none 2>/dev/null; then
        echo "existiert bereits - setze nur das Image"
        az webapp config set -g "$RG" -n "$APP" \
            --linux-fx-version "DOCKER|$ref" -o none
    else
        az webapp create -g "$RG" -p "$PLAN" -n "$APP" \
            --container-image-name "$ref" -o none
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

    # Zuerst die Identitaet: healthz beweist nur, dass IRGENDEIN Container
    # antwortet - nicht, dass es der frisch gebaute ist.
    say "Laeuft das erwartete Image?"
    local configured remote
    configured=$(az webapp config show -g "$RG" -n "$APP" --query linuxFxVersion -o tsv)
    configured=${configured#DOCKER|}
    remote=$(registry_digest "$IMAGE")
    echo "konfiguriert: $configured"
    echo "Registry    : ${remote:-nicht aufloesbar}"
    if [[ -z "$remote" ]]; then
        warn "Digest nicht aufloesbar - Abgleich uebersprungen."
    elif [[ "$configured" == *"@$remote" ]]; then
        echo "stimmt ueberein"
    else
        echo "Die Web App zeigt nicht auf den aktuellen Registry-Stand." >&2
        echo "Meist fehlt der Push, oder sie haengt noch am beweglichen Tag." >&2
        echo "Abhilfe: $(basename "$0") image infra config verify" >&2
        return 1
    fi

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
