"""Konfiguration, komplett ueber Umgebungsvariablen steuerbar."""
import os


def _str(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


def _float(name: str, default: float) -> float:
    try:
        return float(_str(name, str(default)))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(_str(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return _str(name, "1" if default else "0").lower() in ("1", "true", "yes", "ja", "on")


def _list(name: str, default: str = "") -> list[str]:
    return [part.strip() for part in _str(name, default).split(",") if part.strip()]


# --- Ort ---------------------------------------------------------------
LATITUDE = _float("LATITUDE", 51.4556)
LONGITUDE = _float("LONGITUDE", 7.0116)
LOCATION_NAME = _str("LOCATION_NAME", "Essen")
TIMEZONE = _str("TIMEZONE", "Europe/Berlin")

# --- Darstellung -------------------------------------------------------
# Das Layout wird auf einer 1024x768-Flaeche gezeichnet (4:3, wie jedes iPad)
# und beim Rastern um DISPLAY_SCALE vergroessert. 2 = Retina.
CANVAS_WIDTH = _int("CANVAS_WIDTH", 1024)
CANVAS_HEIGHT = _int("CANVAS_HEIGHT", 768)
DISPLAY_SCALE = _float("DISPLAY_SCALE", 2.0)
# auto | dark | light
THEME = _str("THEME", "auto").lower()
FONT_FAMILY = _str("FONT_FAMILY", "Liberation Sans, DejaVu Sans, sans-serif")

# --- Verhalten ---------------------------------------------------------
WEATHER_TTL = _int("WEATHER_TTL", 600)        # Sekunden, bis neu bei Open-Meteo geholt wird
HTTP_TIMEOUT = _int("HTTP_TIMEOUT", 10)       # Sekunden fuer den API-Call
REFRESH_SECONDS = _int("REFRESH_SECONDS", 120)  # Watchdog-Reload im Browser
HOURLY_SLOTS = _int("HOURLY_SLOTS", 8)
DAILY_SLOTS = _int("DAILY_SLOTS", 4)

# --- Nachrichten -------------------------------------------------------
# Die Nachrichtenzeile bleibt leer, solange nichts Relevantes anliegt:
# gezeigt werden nur Eilmeldungen und Treffer aus NEWS_KEYWORDS.
NEWS_ENABLED = _bool("NEWS_ENABLED", True)
NEWS_TTL = _int("NEWS_TTL", 300)      # Sekunden zwischen Tagesschau-Abfragen
NEWS_MAX_AGE = _int("NEWS_MAX_AGE", 180)  # Minuten, danach verschwindet die Meldung
NEWS_KEYWORDS = _list("NEWS_KEYWORDS")

# --- Betrieb -----------------------------------------------------------
PORT = _int("PORT", 8080)
HOST = _str("HOST", "0.0.0.0")
# Optionaler Zugriffsschutz: wenn gesetzt, muss ?k=<token> mitgeschickt werden.
ACCESS_TOKEN = _str("ACCESS_TOKEN", "")

OUTPUT_WIDTH = int(round(CANVAS_WIDTH * DISPLAY_SCALE))
OUTPUT_HEIGHT = int(round(CANVAS_HEIGHT * DISPLAY_SCALE))

THEMES = {
    "dark": {
        "bg": "#0E1116",
        "card": "#171C24",
        "card_stroke": "#232A35",
        "divider": "#232A35",
        "fg": "#F2F5F9",
        "muted": "#8A94A6",
        "blue": "#4FA3F7",
        "sun": "#FFC24B",
        "moon": "#E6ECF5",
        "cloud": "#AEB9C9",
        "snow": "#DCE6F2",
        "bolt": "#FFC24B",
        "warn": "#E5484D",
    },
    "light": {
        "bg": "#F6F7F9",
        "card": "#FFFFFF",
        "card_stroke": "#E2E6EC",
        "divider": "#E2E6EC",
        "fg": "#11161D",
        "muted": "#67707F",
        "blue": "#1C6FD6",
        "sun": "#F2A104",
        "moon": "#6B7686",
        "cloud": "#93A0B2",
        "snow": "#6E93C4",
        "bolt": "#E08A00",
        "warn": "#C62A2F",
    },
}
