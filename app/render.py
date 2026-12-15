"""Baut aus den Wetterdaten ein SVG und rastert es zu PNG."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import cairosvg
from jinja2 import Environment, PackageLoader, select_autoescape

from . import config, icons

_env = Environment(
    loader=PackageLoader("app", "templates"),
    autoescape=select_autoescape(default=True, default_for_string=True),
)


def resolve_theme(view: dict, override: str | None = None) -> str:
    """auto -> hell am Tag, dunkel nach Sonnenuntergang."""
    choice = (override or config.THEME or "auto").lower()
    if choice in ("dark", "light"):
        return choice
    if view.get("available"):
        return "light" if view.get("is_day") else "dark"
    hour = dt.datetime.now(ZoneInfo(config.TIMEZONE)).hour
    return "light" if 7 <= hour < 19 else "dark"


def _layout() -> dict:
    w, h = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
    fx = lambda v: round(v * w / 1024)   # noqa: E731 - kurze Hilfsfunktionen
    fy = lambda v: round(v * h / 768)    # noqa: E731
    fs = lambda v: round(v * min(w / 1024, h / 768))  # noqa: E731

    margin = fx(48)
    content = w - 2 * margin

    chip_gap = fx(16)
    chip_w = (content - 3 * chip_gap) // 4

    hour_gap = fx(8)
    hour_w = (content - (config.HOURLY_SLOTS - 1) * hour_gap) // config.HOURLY_SLOTS

    day_gap = fx(12)
    day_w = (content - (config.DAILY_SLOTS - 1) * day_gap) // config.DAILY_SLOTS

    return {
        "w": w, "h": h, "m": margin, "content": content,
        # Kopfzeile
        "clock_y": fy(192), "clock_size": fs(168),
        "date_y": fy(244), "date_size": fs(32),
        "temp_y": fy(178), "temp_size": fs(122),
        "cond_y": fy(226), "cond_size": fs(30),
        "app_y": fy(262), "app_size": fs(25),
        "cur_icon_x": fx(520), "cur_icon_y": fy(52), "cur_icon_size": fs(132),
        "divider_y": fy(300),
        # Kennzahlen
        "chip_y": fy(316), "chip_h": fy(90), "chip_w": chip_w, "chip_gap": chip_gap,
        "chip_label_y": fy(350), "chip_label_size": fs(17),
        "chip_value_y": fy(388), "chip_value_size": fs(32),
        # Abschnittsueberschriften
        "section_size": fs(20),
        # Stunden
        "hour_label_y": fy(436), "hour_y": fy(452), "hour_h": fy(152),
        "hour_w": hour_w, "hour_gap": hour_gap,
        "hour_time_y": fy(484), "hour_time_size": fs(23),
        "hour_icon_y": fy(494), "hour_icon_size": fs(54),
        "hour_temp_y": fy(572), "hour_temp_size": fs(29),
        "hour_precip_y": fy(596), "hour_precip_size": fs(18),
        # Tage
        "day_label_y": fy(634), "day_y": fy(650), "day_h": fy(88),
        "day_w": day_w, "day_gap": day_gap,
        "day_name_y": fy(684), "day_name_size": fs(26),
        "day_date_y": fy(712), "day_date_size": fs(18),
        "day_icon_x": fx(100), "day_icon_y": fy(672), "day_icon_size": fs(44),
        "day_high_y": fy(690), "day_high_size": fs(27),
        "day_low_y": fy(720), "day_low_size": fs(22),
        # Fusszeile
        "footer_y": fy(757), "footer_size": fs(17),
    }


def _chips(view: dict, colors: dict) -> list[dict]:
    current = view.get("current")
    sun = view.get("sun") or {}
    probability = view.get("precip_probability", "–")

    if current:
        wind = f"{current['wind']} km/h"
        if current["wind_dir"]:
            wind += f" {current['wind_dir']}"
        humidity = f"{current['humidity']} %"
    else:
        wind = humidity = "–"

    try:
        rain_color = colors["blue"] if int(probability) >= 30 else colors["fg"]
    except (TypeError, ValueError):
        rain_color = colors["fg"]

    return [
        {"label": "WIND", "value": wind, "color": colors["fg"]},
        {"label": "LUFTFEUCHTE", "value": humidity, "color": colors["fg"]},
        {"label": "REGEN (1 STD)", "value": f"{probability} %" if current else "–",
         "color": rain_color},
        {"label": (sun.get("label") or "SONNE").upper(), "value": sun.get("time", "–"),
         "color": colors["fg"]},
    ]


def build_svg(view: dict, theme: str) -> str:
    colors = config.THEMES[theme]
    layout = _layout()

    chips = _chips(view, colors)
    for index, chip in enumerate(chips):
        chip["x"] = layout["m"] + index * (layout["chip_w"] + layout["chip_gap"])

    hourly = []
    for index, slot in enumerate(view.get("hourly", [])[: config.HOURLY_SLOTS]):
        x = layout["m"] + index * (layout["hour_w"] + layout["hour_gap"])
        cx = x + layout["hour_w"] // 2
        try:
            precip_color = colors["blue"] if int(slot["precipitation"]) >= 30 else colors["muted"]
        except (TypeError, ValueError):
            precip_color = colors["muted"]
        hourly.append({
            **slot,
            "x": x,
            "cx": cx,
            "precip_color": precip_color,
            "icon": icons.group(
                slot["icon"], slot["is_day"],
                cx - layout["hour_icon_size"] / 2, layout["hour_icon_y"],
                layout["hour_icon_size"], colors, colors["card"],
            ),
        })

    daily = []
    for index, day in enumerate(view.get("daily", [])[: config.DAILY_SLOTS]):
        x = layout["m"] + index * (layout["day_w"] + layout["day_gap"])
        daily.append({
            **day,
            "x": x,
            "icon": icons.group(
                day["icon"], True,
                x + layout["day_icon_x"], layout["day_icon_y"],
                layout["day_icon_size"], colors, colors["card"],
            ),
        })

    current_icon = ""
    if view.get("current"):
        current_icon = icons.group(
            view["current"]["icon"], view["current"]["is_day"],
            layout["cur_icon_x"], layout["cur_icon_y"],
            layout["cur_icon_size"], colors, colors["bg"],
        )

    if view.get("available"):
        footer = f"{view['location']} · Stand {view['updated']} Uhr · Daten: Open-Meteo"
    else:
        footer = f"{view['location']} · noch keine Wetterdaten · Daten: Open-Meteo"

    template = _env.get_template("display.svg.j2")
    return template.render(
        footer=footer,
        view=view, l=layout, c=colors, chips=chips, hourly=hourly, daily=daily,
        icons={"current": current_icon}, font=config.FONT_FAMILY,
    )


def build_png(view: dict, theme: str) -> bytes:
    svg = build_svg(view, theme)
    return cairosvg.svg2png(
        bytestring=svg.encode("utf-8"),
        output_width=config.OUTPUT_WIDTH,
        output_height=config.OUTPUT_HEIGHT,
    )
