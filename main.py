import logging
import os
import signal
import sys
import time

import jwt
import paho.mqtt.client as mqtt
import requests
import urllib3
from dotenv import load_dotenv
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler

# Zeitstempel des Verbindungsaufbaus
connect_time = None

# .env Datei laden
load_dotenv()

# Konfiguration aus .env
USERNAME = os.getenv("USERNAME")
PASSWORD = os.getenv("PASSWORD")
BASE_URL = os.getenv("BASE_URL")
IGNORE_SSL = os.getenv("IGNORE_SSL", "True").lower() in ("true", "1", "yes")
SERIALNUMBER = os.getenv("SERIALNUMBER")
MQTT_BROKER = os.getenv("MQTT_BROKER")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
MQTT_BASE_TOPIC = os.getenv("MQTT_BASE_TOPIC", "wallbox")
PUBLISH_INTERVAL = int(os.getenv("PUBLISH_INTERVAL", 10))
LOG_RETENTION_DAYS = int(os.getenv("LOG_RETENTION_DAYS", 30))
MAX_CURRENT_AVAILABLE = int(os.getenv("MAX_CURRENT_AVAILABLE", 16))  # max current in A
IGNORE_FIRST_MESSAGES_FOR = int(
    os.getenv("IGNORE_FIRST_MESSAGES_FOR", 2)
)  # Sekunden in den alte MQTT Nachrichten ignoriert werden

# SSL-Warnungen unterdrücken
if IGNORE_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Logging Setup
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)

today = datetime.now().strftime("%Y-%m-%d")
log_filename = os.path.join(LOG_DIR, f"wallbox-{today}.log")

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

log_formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

file_handler = TimedRotatingFileHandler(
    filename=log_filename,
    when="midnight",
    backupCount=LOG_RETENTION_DAYS,
    encoding="utf-8",
)
file_handler.setFormatter(log_formatter)
file_handler.suffix = "%Y-%m-%d"

console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)


# Erforderliche Umgebungsvariablen prüfen
def check_env_variables():
    missing_vars = []
    for var in [
        "USERNAME",
        "PASSWORD",
        "BASE_URL",
        "SERIALNUMBER",
        "MQTT_BROKER",
        "MQTT_PORT",
        "MQTT_USER",
        "MQTT_PASSWORD",
    ]:
        if not os.getenv(var):
            missing_vars.append(var)

    if missing_vars:
        logger.error(
            f"Fehlende Umgebungsvariablen: {', '.join(missing_vars)}. Bitte .env Datei prüfen."
        )
        sys.exit(1)


# Token-Cache
# Zugangs- und Erneuerungstoken.
#
# Die API liefert beim Anmelden BEIDE (siehe openapi.json, V1LoginResponse):
# der accessToken geht an jede Anfrage, der refreshToken holt einen neuen,
# ohne Benutzername und Passwort zu schicken.
#
# Gemessen an einem vollen Tag: 103 Anmeldungen, also alle rund 15 Minuten.
# Mit /v1/jwt/refresh wird daraus eine Anmeldung beim Start und danach
# Erneuerungen -- die Wallbox legt dann nicht ständig neue Sitzungen an.
_token_data = {"token": None, "refresh": None, "expires_at": 0}

# MQTT-Client
mqtt_client = mqtt.Client()


def _token_uebernehmen(data, quelle):
    """Die Antwort der API auswerten und den Token merken.

    Das Ablaufdatum steht im Token selbst. Es wird ohne Signaturprüfung
    gelesen -- wir wollen nur wissen, WANN er abläuft; ob er echt ist,
    entscheidet ohnehin die Wallbox bei der nächsten Anfrage.
    """
    access_token = data.get("accessToken")
    if not access_token:
        raise ValueError(f"{quelle}: Antwort enthält kein accessToken.")

    exp = jwt.decode(access_token, options={"verify_signature": False}).get("exp")
    if not exp:
        raise ValueError(f"{quelle}: Token ohne Ablaufdatum erhalten.")

    _token_data["token"] = access_token
    _token_data["expires_at"] = exp
    # Nicht jede Antwort bringt einen neuen refreshToken mit; dann bleibt
    # der bisherige gültig.
    if data.get("refreshToken"):
        _token_data["refresh"] = data["refreshToken"]

    return access_token


def _anmelden():
    """Vollständige Anmeldung mit Benutzername und Passwort."""
    logger.info("Melde mich an der Wallbox an...")
    response = requests.post(
        f"{BASE_URL}/v1/jwt/login",
        json={"username": USERNAME, "password": PASSWORD},
        verify=not IGNORE_SSL,
    )
    response.raise_for_status()
    token = _token_uebernehmen(response.json(), "Anmeldung")
    logger.info("Angemeldet.")
    return token


def _erneuern():
    """Einen neuen Zugangstoken holen, ohne Passwort.

    Die Wallbox legt dabei keine neue Sitzung an -- das ist der ganze Sinn
    des Erneuerungstokens.
    """
    logger.info("Erneuere den Token...")
    response = requests.post(
        f"{BASE_URL}/v1/jwt/refresh",
        headers={"Authorization": f"Bearer {_token_data['refresh']}"},
        verify=not IGNORE_SSL,
    )
    response.raise_for_status()
    token = _token_uebernehmen(response.json(), "Erneuerung")
    logger.info("Token erneuert.")
    return token


def get_token():
    """Einen gültigen Zugangstoken liefern.

    Drei Stufen, von billig nach teuer:
      1. der vorhandene, solange er noch mindestens 30 Sekunden gilt
      2. Erneuerung über den refreshToken -- ohne Passwort, ohne neue Sitzung
      3. vollständige Anmeldung

    Vorher gab es nur 1 und 3: An einem vollen Tag waren das 103
    Anmeldungen. Jede legt in der Wallbox eine Sitzung an, und ausgeloggt
    wurde nie -- sie verfielen einfach.
    """
    global _token_data

    if _token_data["token"] and (_token_data["expires_at"] - time.time() > 30):
        logger.debug("Verwende vorhandenen Token.")
        return _token_data["token"]

    if _token_data["refresh"]:
        try:
            return _erneuern()
        except (requests.RequestException, jwt.DecodeError, ValueError) as e:
            # Abgelaufen oder von der Wallbox verworfen -- dann eben von vorn.
            logger.warning(f"Erneuerung fehlgeschlagen ({e}), melde mich neu an.")
            _token_data["refresh"] = None

    try:
        return _anmelden()
    except requests.RequestException as e:
        logger.error(f"Fehler beim Abrufen des Tokens: {e}")
        raise
    except (jwt.DecodeError, ValueError) as e:
        logger.error(f"Fehler beim Verarbeiten des Tokens: {e}")
        raise


def abmelden():
    """Die Sitzung beenden, wenn der Dienst heruntergefahren wird.

    Ohne das bleibt sie in der Wallbox stehen, bis sie von selbst verfällt.
    Ein Fehlschlag ist kein Grund, den Abbau aufzuhalten.
    """
    if not _token_data["token"]:
        return
    try:
        requests.post(
            f"{BASE_URL}/v1/jwt/logout",
            headers={"Authorization": f"Bearer {_token_data['token']}"},
            verify=not IGNORE_SSL,
            timeout=5,
        )
        logger.info("Von der Wallbox abgemeldet.")
    except requests.RequestException as e:
        logger.warning(f"Abmelden fehlgeschlagen: {e}")


def map_wallbox_to_evcc(data):
    state_mapping = {
        "CHARGING": "C",
        "IDLE": "A",
        "READY_FOR_CHARGING": "B",
        "RECOVER_FROM_ERROR": "F",
        "SERVICE_MODE": "F",
        "SUSPENDED": "B",
        "TOKEN_PROGRAMMING_MODE": "F",
        "UNRECOVERABLE_ERROR": "F",
        "UNAVAILABLE": "F",
        "OFFLINE": "F",
        "DEGRADED": "F",
    }

    state = data.get("state", "IDLE")
    status = state_mapping.get(state, "F")

    # enabled = data.get("errorCode") is None and status in ["A", "B"]
    enabled = status == "C"

    result = {
        "enabled": "true" if enabled else "false",
        "status": status,
        # von mWh zu kWh
        "energy": data.get("meter", {}).get("meterValue", 0) / 1000 / 1000,
        "phases": data.get("meter", {}).get("phasesSupported", 1),
        "power": data.get("meter", {}).get("totalActivePower", 0) / 1000,
    }

    for line in data.get("meter", {}).get("lines", []):
        phase = line.get("socketPhase", "L1")  # fallback falls nicht da
        result[f"currents/{phase}"] = line.get("current", 0) / 1000  # mA zu A

    return result


def get_wallbox_info():
    try:
        token = get_token()
        url = f"{BASE_URL}/v2/wallboxes/{SERIALNUMBER}"
        headers = {"Authorization": f"Bearer {token}"}

        logger.info(
            f"Rufe V2 Wallbox-Informationen für Seriennummer {SERIALNUMBER} ab..."
        )
        response = requests.get(url, headers=headers, verify=not IGNORE_SSL)
        response.raise_for_status()

        logger.info("Wallbox-Informationen erfolgreich abgerufen.")
        wallbox_data = response.json()
        evcc_data = map_wallbox_to_evcc(wallbox_data)
        return evcc_data

    except requests.RequestException as e:
        logger.error(f"Fehler beim Abrufen der Wallbox-Informationen: {e}")
        raise


# current in A
def set_maxcurrent(current):
    try:
        token = get_token()
        url = f"{BASE_URL}/v2/configs/lmgmt/"
        headers = {"Authorization": f"Bearer {token}"}

        data = {
            "configs": [{"key": "max_available_current", "value": int(current * 1000)}]
        }

        logger.info(f"Setze maximalen Ladestrom auf {int(current * 1000)}mA...")
        response = requests.put(url, headers=headers, json=data, verify=not IGNORE_SSL)
        response.raise_for_status()

        logger.info("Maximaler Ladestrom erfolgreich gesetzt.")
        return response.json()

    except requests.RequestException as e:
        logger.error(f"Fehler beim Setzen des maximalen Ladestroms: {e}")
        raise


def start_charging():
    try:
        token = get_token()
        url = f"{BASE_URL}/v2/wallboxes/{SERIALNUMBER}/startCharging"
        headers = {"Authorization": f"Bearer {token}"}

        logger.info(f"Starte Ladevorgang für Seriennummer {SERIALNUMBER}...")
        response = requests.post(url, headers=headers, verify=not IGNORE_SSL)
        response.raise_for_status()

        logger.info("Ladevorgang gestartet.")
        return map_wallbox_to_evcc(response.json())

    except requests.RequestException as e:
        logger.error(f"Fehler beim Starten des Ladevorgangs: {e}")
        return None


def stop_charging():
    try:
        token = get_token()
        url = f"{BASE_URL}/v2/wallboxes/{SERIALNUMBER}/stopCharging"
        headers = {"Authorization": f"Bearer {token}"}

        logger.info(f"Beende Ladevorgang für Seriennummer {SERIALNUMBER}...")
        response = requests.post(url, headers=headers, verify=not IGNORE_SSL)
        response.raise_for_status()

        logger.info("Ladevorgang beendet.")
        return map_wallbox_to_evcc(response.json())

    except requests.RequestException as e:
        logger.error(f"Fehler beim Beenden des Ladevorgangs: {e}")
        return None


# MQTT Event Handler
def on_connect(client, userdata, flags, rc):
    global connect_time
    logger.info(f"Verbunden mit MQTT Broker (Code {rc})")
    connect_time = time.time()
    client.subscribe(f"{MQTT_BASE_TOPIC}/command/#", qos=1)


def on_message(client, userdata, msg):
    logger.info(f"MQTT Nachricht: {msg.topic} {msg.payload}")
    try:
        # Zeitprüfung
        if connect_time and (time.time() - connect_time) < IGNORE_FIRST_MESSAGES_FOR:
            logger.info(
                f"Ignoriere frühe Nachricht (innerhalb {IGNORE_FIRST_MESSAGES_FOR}s): {msg.topic}"
            )
            return

        if msg.retain:
            logger.info(f"Ignorierte retained Nachricht auf Topic {msg.topic}")
            return

        if msg.topic.endswith("/enable"):
            enabled = msg.payload.decode().lower() == "true"
            if enabled:
                status = start_charging()
                if status != None:
                    publish_status(status)
                set_maxcurrent(MAX_CURRENT_AVAILABLE)
            else:
                status = stop_charging()
                if status != None:
                    publish_status(status)
                set_maxcurrent(0)

        elif msg.topic.endswith("/maxcurrent"):
            maxcurrent = int(msg.payload.decode())
            set_maxcurrent(maxcurrent)
        else:
            logger.warning(f"Unbekanntes Kommando: {msg.topic}")
    except Exception as e:
        logger.error(f"MQTT Verarbeitungsfehler: {e}")


# # Start MQTT
mqtt_client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
mqtt_client.loop_start()


def publish_status(status):
    for key, value in status.items():
        topic = f"{MQTT_BASE_TOPIC}/{key}"
        mqtt_client.publish(topic, value, retain=False)
        logger.info(f"{topic} publiziert: {value}")


# Main Loop
if __name__ == "__main__":
    check_env_variables()

    # Beim Beenden abmelden -- auch, wenn der Container gestoppt wird.
    #
    # Ohne das bleibt in der Wallbox eine Sitzung stehen, bis sie von selbst
    # verfaellt. Kubernetes und Docker schicken beim Stoppen SIGTERM; ohne
    # Behandlung stirbt der Prozess an Ort und Stelle.
    def _beenden(signum, frame):
        logger.info("Beende mich (Signal %s).", signum)
        abmelden()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _beenden)
    signal.signal(signal.SIGINT, _beenden)

    try:
        while True:
            try:
                info = get_wallbox_info()
                publish_status(info)
            except Exception as e:
                logger.error(f"Fehler im Hauptloop: {e}")

            time.sleep(PUBLISH_INTERVAL)
    finally:
        abmelden()
