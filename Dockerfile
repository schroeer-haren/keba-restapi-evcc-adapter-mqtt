# Der Adapter zwischen KEBA-Wallbox und evcc.

# Debian-slim statt Alpine.
#
# Alpine benutzt musl; fuer cffi (ueber paho-mqtt/cryptography) gibt es dort
# kein fertiges Wheel, es wird uebersetzt -- und ein Compiler ist im Image
# nicht drin. Der Bau scheiterte mit "Failed building wheel for cffi".
# Debian bringt fertige Wheels mit, das Image ist dafuer rund 40 MB groesser.
#
# Feste Version statt "python:3": Ein wanderndes Basis-Image heisst, dass
# derselbe Quellstand morgen etwas anderes ergeben kann. Seit November 2026
# auch der Patch und der Digest -- Dependabot hebt beides an.
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Sicherheitsupdates der Distribution sofort, nicht erst wenn Docker das
# Basis-Image neu baut (am 19.11.2026: zlib CVE-2026-85091 lag als Fix bei
# Debian vor, im Image noch nicht).
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Ohne Zwischenspeicher und ohne .pyc-Dateien -- beides braucht im Image
# niemand und macht es nur groesser.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# uv statt pip, wie in den übrigen Python-Projekten der Org: Das Lock
# (uv.lock) legt jede Abhängigkeit samt Hash fest, auch die transitiven.
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /bin/uv

# Erst die Abhaengigkeiten: Solange pyproject.toml und uv.lock sich nicht
# aendern, bleibt diese Schicht im Zwischenspeicher, auch wenn am Skript
# gearbeitet wurde.
ENV UV_COMPILE_BYTECODE=0 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock /app/
RUN uv sync --frozen --no-dev --no-cache
ENV PATH="/app/.venv/bin:$PATH"

COPY main.py /app/

# PYTHONUNBUFFERED oben sorgt dafuer, dass die Ausgabe sofort im Protokoll
# steht und nicht erst, wenn der Puffer voll ist. Bei einem Dienst, den man
# nur ueber sein Protokoll beobachten kann, ist das der Unterschied zwischen
# "laeuft" und "keine Ahnung".
CMD ["python", "main.py"]
