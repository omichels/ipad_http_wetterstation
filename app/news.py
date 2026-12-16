"""Tagesschau-Client: liefert hoechstens eine Schlagzeile - und meistens keine.

Das Display ist eine Wetterstation, keine Nachrichtenwand. Eine Meldung wird
nur dann gezeigt, wenn die Tagesschau sie als Eilmeldung fuehrt oder wenn sie
auf eines der selbst gesetzten Stichwoerter (NEWS_KEYWORDS) passt. Beides ist
zusaetzlich auf NEWS_MAX_AGE Minuten befristet, damit nichts tagelang
stehenbleibt.

Wie beim Wetter gilt: faellt die API aus, bleibt die Zeile einfach leer. Das
Wetter steht deswegen nie still.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from zoneinfo import ZoneInfo

import requests

from . import config

log = logging.getLogger(__name__)

# /api2u/homepage ist rund halb so gross wie /api2u/news und enthaelt alles,
# was hier gebraucht wird. Ohne Schraegstrich am Ende - sonst gibt es 308.
API_URL = "https://www.tagesschau.de/api2u/homepage"

# Das breakingNews-Flag wird nach kurzer Zeit zurueckgesetzt, der Tag
# "Eilmeldung" bleibt dagegen am Artikel haengen. Beides zaehlt, sonst waere
# die Zeile praktisch immer leer.
BREAKING_TAG = "eilmeldung"


def _parse(value: str | None) -> dt.datetime | None:
    """Tagesschau liefert ISO-Zeitstempel mit Zonenangabe, z. B. +01:00."""
    try:
        return dt.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _tags(article: dict) -> list[str]:
    return [(entry.get("tag") or "").lower() for entry in article.get("tags") or []]


def _is_breaking(article: dict) -> bool:
    return article.get("breakingNews") is True or BREAKING_TAG in _tags(article)


def _keyword_hit(article: dict, keywords: list[str]) -> str | None:
    """Erstes passendes Stichwort - gesucht wird in Titel, Dachzeile, Ressort, Tags."""
    haystack = " ".join([
        article.get("title") or "",
        article.get("topline") or "",
        article.get("ressort") or "",
        " ".join(_tags(article)),
    ]).lower()
    for word in keywords:
        if word.lower() in haystack:
            return word
    return None


class NewsService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._articles: list[dict] = []
        self._fetched_at: dt.datetime | None = None
        self._tz = ZoneInfo(config.TIMEZONE)

    # -- Netzwerk -------------------------------------------------------
    def _fetch(self) -> list[dict]:
        response = requests.get(API_URL, timeout=config.HTTP_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
        return [item for item in payload.get("news", []) if isinstance(item, dict)]

    def _refresh_if_needed(self, now: dt.datetime) -> None:
        with self._lock:
            fresh_enough = (
                self._fetched_at is not None
                and (now - self._fetched_at).total_seconds() < config.NEWS_TTL
            )
            if fresh_enough:
                return
            try:
                self._articles = self._fetch()
                self._fetched_at = now
                log.info("Schlagzeilen aktualisiert (%d Meldungen)", len(self._articles))
            except Exception as exc:  # noqa: BLE001 - Display darf nie hart ausfallen
                log.warning("Tagesschau nicht erreichbar: %s", exc)

    # -- Auswahl --------------------------------------------------------
    def headline(self) -> dict | None:
        """Die eine Meldung, die das Band verdient - oder None."""
        if not config.NEWS_ENABLED:
            return None

        now = dt.datetime.now(self._tz)
        self._refresh_if_needed(now)

        cutoff = now - dt.timedelta(minutes=config.NEWS_MAX_AGE)
        breaking: list[tuple[dt.datetime, dict]] = []
        tagged: list[tuple[dt.datetime, dict]] = []

        for article in self._articles:
            moment = _parse(article.get("date"))
            if moment is None or moment < cutoff:
                continue
            title = (article.get("title") or "").strip()
            if not title:
                continue
            if _is_breaking(article):
                breaking.append((moment, self._item(article, moment, "breaking", None)))
                continue
            word = _keyword_hit(article, config.NEWS_KEYWORDS)
            if word:
                tagged.append((moment, self._item(article, moment, "keyword", word)))

        # Eilmeldungen schlagen Stichworttreffer, danach zaehlt die Aktualitaet.
        for bucket in (breaking, tagged):
            if bucket:
                bucket.sort(key=lambda pair: pair[0], reverse=True)
                return bucket[0][1]
        return None

    def _item(self, article: dict, moment: dt.datetime, kind: str, word: str | None) -> dict:
        if kind == "breaking":
            label = "EILMELDUNG"
        else:
            label = ((article.get("topline") or word or "").strip() or "MELDUNG").upper()
        return {
            "kind": kind,
            "label": label,
            "title": (article.get("title") or "").strip(),
            "time": moment.astimezone(self._tz).strftime("%H:%M"),
        }


service = NewsService()
