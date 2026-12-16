# =====================================================================
#  Tarraco Parkings · Configuració de la barrera (ESP32)
#  Copia aquest fitxer com a config.py, omple'l i puja'l a la placa.
#  config.py porta contrasenyes: NO el pugeu a GitHub.
# =====================================================================

# --- Wi-Fi (xarxa WPA2 normal, per exemple el punt d'accés del mòbil) --
WIFI_SSID = "NOM-DE-LA-XARXA"
WIFI_PASS = "contrasenya-wifi"

# --- Servidor MQTT (Mosquitto) ---------------------------------------
MQTT_HOST = "192.168.1.50"           # IP de la màquina amb Mosquitto
MQTT_PORT = 8883                     # port amb TLS
MQTT_TLS_NOM = "mqtt.tarraco.local"  # nom que porta el certificat del servidor
MQTT_CA = "ca.der"                   # certificat de la CA (pujat a la placa)
MQTT_USER = "barrera01"
MQTT_PASS = "contrasenya-de-barrera01"

# --- Identificació i topics ------------------------------------------
BARRERA_ID = "barrera01"
TOPIC_ORDRES = (b"tarraco/barrera/entrada/ordre", b"tarraco/barrera/sortida/ordre")
TOPIC_ESTAT = b"tarraco/barrera/estat"

# --- Maquinari (WeMos D1 R32) ----------------------------------------
PIN_SERVO = 13        # senyal del servo (cable taronja) a IO13
PIN_LED = 2           # LED blau de la placa
ANGLE_TANCADA = 0     # graus amb la barrera baixada
ANGLE_OBERTA = 90     # graus amb la barrera aixecada
SEGONS_OBERTA = 5     # temps que es queda oberta abans de baixar

# Hora dels missatges (NTP dona l'hora UTC): +1 a l'hivern, +2 a l'estiu
ZONA_HORARIA = 1
