"""Wetter-Icons als SVG-Primitive.

Jedes Icon wird in einem 100x100-Raster gezeichnet und vom Aufrufer per
transform an die richtige Stelle skaliert. Alle Teilformen eines Icons haben
dieselbe Fuellfarbe, dadurch verschmelzen ueberlappende Kreise/Rechtecke zu
einer sauberen Silhouette - ganz ohne Pfad-Mathematik.
"""
from __future__ import annotations

import math


def _cloud(fill: str, dx: float = 0.0, dy: float = 0.0, scale: float = 1.0) -> str:
    body = (
        '<circle cx="38" cy="52" r="17"/>'
        '<circle cx="57" cy="44" r="22"/>'
        '<circle cx="74" cy="56" r="15"/>'
        '<rect x="36" y="54" width="42" height="17" rx="8.5"/>'
    )
    return (
        f'<g fill="{fill}" transform="translate({dx},{dy}) scale({scale})">{body}</g>'
    )


def _sun(fill: str, cx: float = 50, cy: float = 50, r: float = 21, rays: bool = True) -> str:
    parts = [f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>']
    if rays:
        inner, outer = r + 8, r + 19
        for step in range(8):
            angle = math.radians(step * 45)
            x1, y1 = cx + inner * math.cos(angle), cy + inner * math.sin(angle)
            x2, y2 = cx + outer * math.cos(angle), cy + outer * math.sin(angle)
            parts.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{fill}" stroke-width="6" stroke-linecap="round"/>'
            )
    return "".join(parts)


def _moon(fill: str, behind: str, cx: float = 50, cy: float = 50, r: float = 26) -> str:
    # Sichel: voller Kreis, darueber ein Kreis in der Hintergrundfarbe.
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>'
        f'<circle cx="{cx + r * 0.52:.1f}" cy="{cy - r * 0.42:.1f}" r="{r * 0.88:.1f}" fill="{behind}"/>'
    )


def _drops(fill: str, slots=(34, 52, 70), length: float = 15, width: float = 6) -> str:
    out = []
    for x in slots:
        out.append(
            f'<line x1="{x}" y1="78" x2="{x - 5}" y2="{78 + length}" stroke="{fill}" '
            f'stroke-width="{width}" stroke-linecap="round"/>'
        )
    return "".join(out)


def _flakes(fill: str, slots=(34, 52, 70), r: float = 8) -> str:
    out = []
    for x in slots:
        cy = 87
        for step in range(3):
            angle = math.radians(step * 60)
            dx, dy = r * math.cos(angle), r * math.sin(angle)
            out.append(
                f'<line x1="{x - dx:.1f}" y1="{cy - dy:.1f}" x2="{x + dx:.1f}" y2="{cy + dy:.1f}" '
                f'stroke="{fill}" stroke-width="4" stroke-linecap="round"/>'
            )
    return "".join(out)


def _bolt(fill: str) -> str:
    return (
        f'<polygon points="55,69 39,90 49,90 43,102 63,78 53,78" fill="{fill}"/>'
    )


def _fog_lines(fill: str) -> str:
    out = []
    for index, (x1, x2, y) in enumerate(((20, 80, 80), (28, 88, 91))):
        out.append(
            f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{fill}" '
            f'stroke-width="7" stroke-linecap="round"/>'
        )
    return "".join(out)


def _celestial(is_day: bool, colors: dict, behind: str, small: bool) -> str:
    """Sonne bzw. Mond - klein und nach oben links versetzt fuer Mischwetter."""
    if small:
        if is_day:
            return _sun(colors["sun"], cx=36, cy=34, r=15)
        return _moon(colors["moon"], behind, cx=36, cy=32, r=18)
    if is_day:
        return _sun(colors["sun"])
    return _moon(colors["moon"], behind)


def render(key: str, is_day: bool, colors: dict, behind: str) -> str:
    cloud = colors["cloud"]
    water = colors["blue"]
    snow = colors["snow"]

    if key == "clear":
        return _celestial(is_day, colors, behind, small=False)

    if key == "mostly_clear":
        return _celestial(is_day, colors, behind, small=True) + _cloud(cloud, dx=18, dy=16, scale=0.74)

    if key == "partly_cloudy":
        return _celestial(is_day, colors, behind, small=True) + _cloud(cloud, dx=6, dy=10, scale=0.9)

    if key == "overcast":
        return _cloud(colors["muted"], dx=-8, dy=-8, scale=0.78) + _cloud(cloud)

    if key == "fog":
        return _cloud(cloud, dy=-6, scale=0.92) + _fog_lines(colors["muted"])

    if key == "drizzle":
        return _cloud(cloud) + _drops(water, length=9, width=5)

    if key == "rain":
        return _cloud(cloud) + _drops(water)

    if key == "showers":
        return _celestial(is_day, colors, behind, small=True) + _cloud(cloud, dx=6, dy=6, scale=0.9) + _drops(water, slots=(40, 58, 76), length=12)

    if key == "sleet":
        return _cloud(cloud) + _drops(water, slots=(34, 70)) + _flakes(snow, slots=(52,), r=7)

    if key == "snow":
        return _cloud(cloud) + _flakes(snow)

    if key == "thunder":
        return _cloud(cloud) + _bolt(colors["bolt"])

    return _cloud(cloud)


def group(key: str, is_day: bool, x: float, y: float, size: float, colors: dict, behind: str) -> str:
    scale = size / 100.0
    return (
        f'<g transform="translate({x},{y}) scale({scale:.4f})">'
        f"{render(key, is_day, colors, behind)}"
        "</g>"
    )
