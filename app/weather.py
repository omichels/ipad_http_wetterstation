"""Open-Meteo-Client: holt die Daten und bringt sie in eine render-fertige Form.

Open-Meteo braucht keinen API-Key. Die Antwort wird WEATHER_TTL Sekunden lang
zwischengespeichert; faellt die API aus, wird der letzte gute Stand
weiterverwendet und als "stale" markiert, damit das Display nie leer bleibt.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from zoneinfo import ZoneInfo

import requests

from . import config

log = logging.getLogger(__name__)

API_URL = "https://api.open-meteo.com/v1/forecast"

# WMO-Wettercodes -> (deutscher Text, Icon-Schluessel)
WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Klar", "clear"),
    1: ("Überwiegend klar", "mostly_clear"),
    2: ("Teilweise bewölkt", "partly_cloudy"),
    3: ("Bedeckt", "overcast"),
    45: ("Nebel", "fog"),
    48: ("Reifnebel", "fog"),
    51: ("Leichter Nieselregen", "drizzle"),
    53: ("Nieselregen", "drizzle"),
    55: ("Starker Nieselregen", "drizzle"),
    56: ("Gefrierender Niesel", "sleet"),
    57: ("Gefrierender Niesel", "sleet"),
    61: ("Leichter Regen", "rain"),
    63: ("Regen", "rain"),
    65: ("Starker Regen", "rain"),
    66: ("Gefrierender Regen", "sleet"),
    67: ("Gefrierender Regen", "sleet"),
    71: ("Leichter Schneefall", "snow"),
    73: ("Schneefall", "snow"),
    75: ("Starker Schneefall", "snow"),
    77: ("Schneegriesel", "snow"),
    80: ("Leichte Schauer", "showers"),
    81: ("Regenschauer", "showers"),
    82: ("Starke Schauer", "showers"),
    85: ("Schneeschauer", "snow"),
    86: ("Starke Schneeschauer", "snow"),
    95: ("Gewitter", "thunder"),
    96: ("Gewitter mit Hagel", "thunder"),
    99: ("Schweres Gewitter", "thunder"),
}

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WEEKDAYS_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November", "Dezember"]
COMPASS = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"]


def describe(code) -> tuple[str, str]:
    try:
        return WMO_CODES[int(code)]
    except (TypeError, ValueError, KeyError):
        return ("Unbekannt", "overcast")


def compass(degrees) -> str:
    if degrees is None:
        return ""
    return COMPASS[int((float(degrees) + 22.5) % 360 // 45)]


def _parse(value: str | None) -> dt.datetime | None:
    """Open-Meteo liefert bei timezone=<tz> naive lokale Zeitstempel."""
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value)
    except ValueError:
        return None


def _round(value, fallback: str = "–") -> str:
    if value is None:
        return fallback
    return str(int(round(float(value))))


class WeatherService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._payload: dict | None = None
        self._fetched_at: dt.datetime | None = None
        self._tz = ZoneInfo(config.TIMEZONE)

    # -- Netzwerk -------------------------------------------------------
    def _fetch(self) -> dict:
        params = {
            "latitude": config.LATITUDE,
            "longitude": config.LONGITUDE,
            "timezone": config.TIMEZONE,
            "forecast_days": 7,
            "wind_speed_unit": "kmh",
            "current": ",".join([
                "temperature_2m", "apparent_temperature", "relative_humidity_2m",
                "precipitation", "weather_code", "wind_speed_10m",
                "wind_direction_10m", "is_day",
            ]),
            "hourly": ",".join([
                "temperature_2m", "precipitation_probability", "weather_code",
            ]),
            "daily": ",".join([
                "weather_code", "temperature_2m_max", "temperature_2m_min",
                "precipitation_probability_max", "sunrise", "sunset",
            ]),
        }
        response = requests.get(API_URL, params=params, timeout=config.HTTP_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def _refresh_if_needed(self, now: dt.datetime) -> None:
        with self._lock:
            fresh_enough = (
                self._payload is not None
                and self._fetched_at is not None
                and (now - self._fetched_at).total_seconds() < config.WEATHER_TTL
            )
            if fresh_enough:
                return
            try:
                self._payload = self._fetch()
                self._fetched_at = now
                log.info("Wetterdaten aktualisiert")
            except Exception as exc:  # noqa: BLE001 - Display darf nie hart ausfallen
                log.warning("Open-Meteo nicht erreichbar: %s", exc)

    # -- Aufbereitung ---------------------------------------------------
    def snapshot(self) -> dict:
        now = dt.datetime.now(self._tz)
        self._refresh_if_needed(now)

        naive_now = now.replace(tzinfo=None)
        view: dict = {
            "clock": now.strftime("%H:%M"),
            "weekday": WEEKDAYS[now.weekday()],
            "date": f"{now.day}. {MONTHS[now.month - 1]} {now.year}",
            "location": config.LOCATION_NAME,
            "is_day": True,
            "available": False,
            "stale": True,
            "age_minutes": None,
            "updated": "–",
            "current": None,
            "hourly": [],
            "daily": [],
            "sun": None,
        }

        payload = self._payload
        if payload is None:
            return view

        age = (now - self._fetched_at).total_seconds() if self._fetched_at else None
        view["available"] = True
        view["stale"] = age is not None and age > config.WEATHER_TTL * 2
        view["age_minutes"] = int(age // 60) if age is not None else None
        view["updated"] = self._fetched_at.strftime("%H:%M") if self._fetched_at else "–"

        daily = payload.get("daily", {}) or {}
        sunrises = [_parse(v) for v in daily.get("sunrise", [])]
        sunsets = [_parse(v) for v in daily.get("sunset", [])]

        current = payload.get("current", {}) or {}
        label, icon = describe(current.get("weather_code"))
        is_day = bool(current.get("is_day", 1))
        view["is_day"] = is_day
        view["current"] = {
            "temperature": _round(current.get("temperature_2m")),
            "apparent": _round(current.get("apparent_temperature")),
            "humidity": _round(current.get("relative_humidity_2m")),
            "wind": _round(current.get("wind_speed_10m")),
            "wind_dir": compass(current.get("wind_direction_10m")),
            "label": label,
            "icon": icon,
            "is_day": is_day,
        }

        # Naechste Sonnenauf-/untergangs-Kachel
        view["sun"] = self._next_sun_event(naive_now, sunrises, sunsets, is_day)

        view["hourly"] = self._hourly(payload, naive_now, sunrises, sunsets)
        view["daily"] = self._daily(daily, naive_now)

        # Regenwahrscheinlichkeit "jetzt" = die der naechsten Stunde
        view["precip_probability"] = view["hourly"][0]["precipitation"] if view["hourly"] else "–"
        return view

    def _next_sun_event(self, now, sunrises, sunsets, is_day) -> dict:
        candidates: list[tuple[dt.datetime, str]] = []
        for value in sunrises:
            if value:
                candidates.append((value, "Sonnenaufgang"))
        for value in sunsets:
            if value:
                candidates.append((value, "Sonnenuntergang"))
        candidates.sort()
        for moment, kind in candidates:
            if moment > now:
                return {"label": kind, "time": moment.strftime("%H:%M")}
        return {"label": "Sonnenuntergang" if is_day else "Sonnenaufgang", "time": "–"}

    def _is_daylight(self, moment, sunrises, sunsets) -> bool:
        for rise, set_ in zip(sunrises, sunsets):
            if rise is None or set_ is None:
                continue
            if rise.date() == moment.date():
                return rise <= moment < set_
        return 7 <= moment.hour < 19

    def _hourly(self, payload, now, sunrises, sunsets) -> list[dict]:
        hourly = payload.get("hourly", {}) or {}
        times = [_parse(v) for v in hourly.get("time", [])]
        temps = hourly.get("temperature_2m", [])
        probs = hourly.get("precipitation_probability", [])
        codes = hourly.get("weather_code", [])

        start = 0
        for index, moment in enumerate(times):
            if moment and moment > now:
                start = index
                break

        result = []
        for index in range(start, min(start + config.HOURLY_SLOTS, len(times))):
            moment = times[index]
            if moment is None:
                continue
            label, icon = describe(codes[index] if index < len(codes) else None)
            probability = probs[index] if index < len(probs) else None
            result.append({
                "hour": moment.strftime("%H"),
                "temperature": _round(temps[index] if index < len(temps) else None),
                "precipitation": _round(probability, "0"),
                "icon": icon,
                "label": label,
                "is_day": self._is_daylight(moment, sunrises, sunsets),
            })
        return result

    def _daily(self, daily, now) -> list[dict]:
        times = [_parse(v) for v in daily.get("time", [])]
        codes = daily.get("weather_code", [])
        highs = daily.get("temperature_2m_max", [])
        lows = daily.get("temperature_2m_min", [])

        result = []
        for index, moment in enumerate(times):
            if moment is None or moment.date() <= now.date():
                continue
            if len(result) >= config.DAILY_SLOTS:
                break
            label, icon = describe(codes[index] if index < len(codes) else None)
            result.append({
                "weekday": WEEKDAYS_SHORT[moment.weekday()],
                "date": f"{moment.day}.{moment.month}.",
                "high": _round(highs[index] if index < len(highs) else None),
                "low": _round(lows[index] if index < len(lows) else None),
                "icon": icon,
                "label": label,
                "is_day": True,
            })
        return result


service = WeatherService()
