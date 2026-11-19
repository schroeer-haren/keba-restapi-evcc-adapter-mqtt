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
FROM python:3.15.2-slim@sha256:65a65fc7b30b06cb6df4930fd4650697cb23f4c2698ab81fc87e4b031bc36928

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
