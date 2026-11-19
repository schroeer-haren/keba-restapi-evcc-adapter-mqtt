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
FROM python:3.12.16-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b

# Sicherheitsupdates der Distribution sofort, nicht erst wenn Docker das
# Basis-Image neu baut (am 19.11.2026: zlib CVE-2026-85091 lag als Fix bei
# Debian vor, im Image noch nicht).
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Ohne Zwischenspeicher und ohne .pyc-Dateien -- beides braucht im Image
# niemand und macht es nur groesser.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Erst die Abhaengigkeiten: Solange requirements.txt sich nicht aendert,
# bleibt diese Schicht im Zwischenspeicher, auch wenn am Skript gearbeitet
# wurde.
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py /app/

# PYTHONUNBUFFERED oben sorgt dafuer, dass die Ausgabe sofort im Protokoll
# steht und nicht erst, wenn der Puffer voll ist. Bei einem Dienst, den man
# nur ueber sein Protokoll beobachten kann, ist das der Unterschied zwischen
# "laeuft" und "keine Ahnung".
CMD ["python", "main.py"]
