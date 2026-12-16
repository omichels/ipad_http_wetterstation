"""HTTP-Server fuer die iPad-Wetterstation.

Absichtlich nur unverschluesselt: das Ziel ist ein altes iPad, dessen
Root-Zertifikate abgelaufen sind. Entsprechend werden hier keinerlei
Geheimnisse verarbeitet - angezeigt werden ausschliesslich oeffentliche
Wetterdaten.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from zoneinfo import ZoneInfo

from flask import Flask, Response, abort, render_template, request

from . import config, news, render, weather

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("wetterstation")

app = Flask(__name__)

_render_lock = threading.Lock()
_cache: dict[str, tuple[str, bytes]] = {}


def _check_token() -> None:
    if config.ACCESS_TOKEN and request.args.get("k", "") != config.ACCESS_TOKEN:
        abort(404)


def _theme_override() -> str | None:
    value = request.args.get("theme", "").lower()
    return value if value in ("dark", "light", "auto") else None


def build_view() -> dict:
    """Wetter plus - falls es etwas zu berichten gibt - eine Schlagzeile."""
    view = weather.service.snapshot()
    view["news"] = news.service.headline()
    return view


def _png(theme_override: str | None) -> bytes:
    """Rendert hoechstens einmal pro Minute und Theme neu."""
    now = dt.datetime.now(ZoneInfo(config.TIMEZONE))
    key = f"{now:%Y%m%d%H%M}|{theme_override or 'default'}"
    with _render_lock:
        cached = _cache.get("png")
        if cached and cached[0] == key:
            return cached[1]
        view = build_view()
        theme = render.resolve_theme(view, theme_override)
        data = render.build_png(view, theme)
        _cache["png"] = (key, data)
        return data


@app.route("/")
def index() -> Response:
    _check_token()
    png_url = "/display.png"
    separator = "?"
    if config.ACCESS_TOKEN:
        png_url += f"?k={config.ACCESS_TOKEN}"
        separator = "&"
    body = render_template(
        "index.html",
        png_url=png_url,
        sep=separator,
        refresh_seconds=max(30, config.REFRESH_SECONDS),
    )
    response = Response(body, mimetype="text/html")  # Flask haengt charset selbst an
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/display.png")
def display_png() -> Response:
    _check_token()
    response = Response(_png(_theme_override()), mimetype="image/png")
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.route("/display.svg")
def display_svg() -> Response:
    """Zum Feintunen des Layouts - rendert dieselbe Szene als SVG."""
    _check_token()
    view = build_view()
    theme = render.resolve_theme(view, _theme_override())
    response = Response(render.build_svg(view, theme), mimetype="image/svg+xml")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/healthz")
def healthz() -> Response:
    return Response("ok\n", mimetype="text/plain")


def main() -> None:
    from waitress import serve

    log.info(
        "Wetterstation startet auf %s:%s - %s (%.4f, %.4f), Ausgabe %dx%d, Theme %s",
        config.HOST, config.PORT, config.LOCATION_NAME, config.LATITUDE,
        config.LONGITUDE, config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT, config.THEME,
    )
    if config.NEWS_ENABLED:
        log.info(
            "Schlagzeilen: Eilmeldungen%s, hoechstens %d Minuten alt",
            f" und Stichwoerter {', '.join(config.NEWS_KEYWORDS)}" if config.NEWS_KEYWORDS else "",
            config.NEWS_MAX_AGE,
        )
    else:
        log.info("Schlagzeilen: abgeschaltet")
    serve(app, host=config.HOST, port=config.PORT, threads=4, ident="wetterstation")


if __name__ == "__main__":
    main()
