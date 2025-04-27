# Basis-Image mit Python 3
FROM python:3-alpine

# Arbeitsverzeichnis im Container erstellen
WORKDIR /app

# Logs-Ordner erstellen
RUN mkdir /app/logs

# Nur main.py und requirements.txt ins Arbeitsverzeichnis kopieren
COPY main.py requirements.txt /app/

# Abhängigkeiten installieren
RUN pip install --no-cache-dir -r requirements.txt

# Befehl zum Starten des Skripts
CMD ["python", "main.py"]
