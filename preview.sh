#!/usr/bin/env bash
# Rendert beide Themes nach ./out - zum Feintunen des Layouts ohne laufenden Server.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out
docker compose run --rm --no-deps -T \
  --user "$(id -u):$(id -g)" \
  --volume "$PWD/out:/out" \
  --entrypoint python \
  wetterstation - <<'PY'
from app import render, weather

view = weather.service.snapshot()
for theme in ("light", "dark"):
    path = f"/out/display-{theme}.png"
    with open(path, "wb") as handle:
        handle.write(render.build_png(view, theme))
    print(path)
PY
