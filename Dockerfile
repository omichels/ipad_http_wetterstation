FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    XDG_CACHE_HOME=/tmp

# libcairo2 = Rasterizer fuer CairoSVG, fontconfig + Schriften fuer die Textausgabe
RUN apt-get update && apt-get install -y --no-install-recommends \
        libcairo2 \
        fontconfig \
        fonts-liberation2 \
        fonts-dejavu-core \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Eigene TTF/OTF-Dateien in fonts/ ablegen und FONT_FAMILY setzen, um die
# Schrift auszutauschen (z. B. Inter).
COPY fonts/ /usr/local/share/fonts/wetterstation/
RUN fc-cache -f

COPY app/ ./app/

RUN useradd --system --uid 10001 --create-home wetter
USER wetter

EXPOSE 8080

HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-8080}/healthz" || exit 1

CMD ["python", "-m", "app.main"]
