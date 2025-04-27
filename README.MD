# Keba KeContact P30 EVCC Adapter MQTT

Dieses Skript wird dazu genutzt, damit eine Keba KeContact P30 in EVCC über die Rest-Api genutzt werden kann. Es ruft in einem regelmäßigen Abstand die Rest-Api von der Wallbox auf und gibt diese Daten über MQTT an EVCC weiter.

## EVCC-Einstellungen

```yaml
chargers:
    - name: wallbox
      type: custom
      status:
          source: mqtt
          topic: wallbox/status
      power:
          source: mqtt
          topic: wallbox/power
      enabled:
          source: mqtt
          topic: wallbox/enabled
      enable:
          source: mqtt
          topic: wallbox/command/enable
      energy:
          source: mqtt
          topic: wallbox/energy
          scale: 1.0
      currents:
          - source: mqtt
            topic: wallbox/currents/L1
            scale: 1.0
          - source: mqtt
            topic: wallbox/currents/L2
            scale: 1.0
          - source: mqtt
            topic: wallbox/currents/L3
            scale: 1.0
      maxcurrent:
          source: mqtt
          topic: wallbox/command/maxcurrent
```

## Installation und Start

Es wird zur Ausführung des Programmes eine virtuelle Umgebung benötigt. Dies kann erstellt werden mit `python -m venv venv` erstellt werden. Die Umgebung kann mit `source venv/bin/activate` aktiviert werden. Anschließend müssen die Abhängigkeiten mit `pip install -r requirements.txt` installiert werden. Dann kann die Datei `main.py` ausgeführt werden. Die Abhängigkeiten können mit `pip freeze > requirements.txt` gesichert werden.

## Openapi-Spec der KeMove Rest-Api

In der Datei [openapi.json](openapi.json) ist die Dokumentation der Openapi-Dokumentation der KeMove Rest-Api zu finden. Sie ist außerdem aufrufbar unter der URL https://IP-WALLBOX:8443/docs zu finden

## Umgegbungsvariablen

-   `USERNAME`: Standard meistens admin, Nutzername zum Webinterface der Wallbox
-   `PASSWORD`: Passwort zum Webinterface der Wallbox
-   `PUBLISH_INTERVAL`: Standard 10 (Sekunden), in welchem Abstand wird der Status der Wallbox über die Rest-Api abgerufen und über MQTT veröffentlich
-   `MQTT_*`: werden für die Verbindung zum MQTT-Broker genutzt
-   `SERIALNUMBER`: Serialnummer der Wallbox, wird für die Anfragen zur Rest-Api benötigt.
-   `BASE_URL`: Basis-Url für die Restapi, wird meistens https://IP:8443 sein
-   `MAX_CURRENT_AVAILABLE`: Maximaler Ladestrom der Wallbox. Wird für das funktionierende hoch und runterregeln benötigt, damit der Maximalwert gesetzt werden kann.
-   `IGNORE_SSL`: Ignoriere SSL-Fehler beim Aufruf der Rest-Api, weil es meistens selbstsignierte Zertifikate nutzt
-   `IGNORE_FIRST_MESSAGES_FOR`: Ignoriere für eine gewisse Anzahl an Sekunden die ersten Nachrichten vom Broker nach dem Start des Programmes
-   `LOG_RETENTION_DAYS`: Anzahl an Tagen, die die Logs aufbewahrt werden soll, Standard 30 Tage

Ein Beispielkonfiguration für die Datei `.env`ist in der Datei [.env.example](.env.example) zu finden.
