# =====================================================================
#  Tarraco Parkings · Barrera IoT (ESP32 + MicroPython)
#
#  1. Es connecta a la Wi-Fi i posa l'hora en marxa (NTP).
#  2. Es connecta al servidor MQTT per TLS (port 8883), comprovant el
#     certificat del servidor, i amb usuari i contrasenya.
#  3. Escolta les ordres de tarraco/barrera/entrada/ordre i
#     tarraco/barrera/sortida/ordre. Quan rep "obrir", aixeca la barrera.
#  4. Informa del seu estat a tarraco/barrera/estat.
#  Si cau la Wi-Fi o el servidor, es torna a connectar sola.
# =====================================================================
import time
import json
import ssl
import network
from umqtt.simple import MQTTClient
import config
from barrera import Barrera

barrera = Barrera(config.PIN_SERVO, config.PIN_LED,
                  config.ANGLE_TANCADA, config.ANGLE_OBERTA, config.SEGONS_OBERTA)
client = None
ultim_sentit = ""
ultima_matricula = ""


def log(*args):
    t = time.localtime(time.time() + 3600 * getattr(config, "ZONA_HORARIA", 0))
    print("[%02d:%02d:%02d]" % (t[3], t[4], t[5]), *args)


# --------------------------------------------------------------------
#  Wi-Fi i hora
# --------------------------------------------------------------------
def connectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        return wlan
    log("Wi-Fi: connectant a", config.WIFI_SSID, "...")
    wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
    inici = time.ticks_ms()
    while not wlan.isconnected():
        barrera.led.value(not barrera.led.value())      # parpelleja mentre connecta
        time.sleep_ms(250)
        if time.ticks_diff(time.ticks_ms(), inici) > 20000:
            raise OSError("No s'ha pogut connectar a la Wi-Fi")
    barrera.led.value(0)
    log("Wi-Fi: connectada, IP", wlan.ifconfig()[0])
    return wlan


def posar_hora():
    # L'ESP32 no té rellotge amb pila: sense NTP creu que és l'any 2000
    try:
        import ntptime
        ntptime.settime()
        log("Hora sincronitzada per NTP (UTC)")
    except Exception as e:
        log("NTP no disponible (", e, "): es continua igualment")


# --------------------------------------------------------------------
#  MQTT amb TLS
# --------------------------------------------------------------------
class ContextTLS:
    """Embolcall del context TLS: comprova sempre el nom del certificat
    (mqtt.tarraco.local), encara que ens connectem per IP."""

    def __init__(self):
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.ctx.verify_mode = ssl.CERT_REQUIRED
        with open(config.MQTT_CA, "rb") as f:
            self.ctx.load_verify_locations(cadata=f.read())

    def wrap_socket(self, sock, server_hostname=None):
        return self.ctx.wrap_socket(sock, server_hostname=config.MQTT_TLS_NOM)


def publicar_estat(estat, **extra):
    if client is None:
        return
    dades = {"barrera": config.BARRERA_ID, "estat": estat}
    dades.update(extra)
    try:
        client.publish(config.TOPIC_ESTAT, json.dumps(dades), retain=True)
    except OSError as e:
        log("No s'ha pogut publicar l'estat:", e)


def en_canviar_barrera(estat):
    log("Barrera:", estat.upper())
    publicar_estat(estat, sentit=ultim_sentit, matricula=ultima_matricula)


def en_rebre_missatge(topic, msg):
    global ultim_sentit, ultima_matricula
    topic = topic.decode()
    text = msg.decode().strip()
    sentit = "entrada" if "/entrada/" in topic else "sortida"
    # Accepta JSON {"accio":"obrir","matricula":"1234BCD"} o text "obrir"/"ABRIR"
    accio, matricula = text.lower(), ""
    try:
        dades = json.loads(text)
        accio = str(dades.get("accio", "")).lower()
        matricula = dades.get("matricula", "")
    except ValueError:
        pass
    log("Ordre rebuda a", topic, "->", text)
    if accio in ("obrir", "abrir"):
        ultim_sentit, ultima_matricula = sentit, matricula
        log(">> OBRINT barrera de", sentit, ("per a " + matricula) if matricula else "")
        barrera.obrir()
    else:
        log("Ordre no reconeguda, s'ignora")


def connectar_mqtt():
    global client
    c = MQTTClient(config.BARRERA_ID, config.MQTT_HOST, port=config.MQTT_PORT,
                   user=config.MQTT_USER, password=config.MQTT_PASS,
                   keepalive=60, ssl=ContextTLS())
    # Si la barrera es desconnecta sense avisar, el servidor publica "desconnectada"
    c.set_last_will(config.TOPIC_ESTAT,
                    json.dumps({"barrera": config.BARRERA_ID, "estat": "desconnectada"}),
                    retain=True)
    c.set_callback(en_rebre_missatge)
    log("MQTT: connectant a", config.MQTT_HOST, "port", config.MQTT_PORT, "(TLS) ...")
    c.connect()
    for t in config.TOPIC_ORDRES:
        c.subscribe(t, qos=1)
    client = c
    log("MQTT: connectada com a", config.MQTT_USER, "i escoltant", [t.decode() for t in config.TOPIC_ORDRES])
    publicar_estat("connectada")


# --------------------------------------------------------------------
#  Bucle principal
# --------------------------------------------------------------------
def main():
    global client
    barrera.al_canviar = en_canviar_barrera
    log("Tarraco Parkings · barrera", config.BARRERA_ID, "en marxa (barrera baixada)")
    hora_posada = False
    while True:
        try:
            connectar_wifi()
            if not hora_posada:
                posar_hora()
                hora_posada = True
            connectar_mqtt()
            ultim_ping = time.ticks_ms()
            while True:
                client.check_msg()                  # mira si ha arribat una ordre
                barrera.actualitzar()               # mou el servo si cal
                if time.ticks_diff(time.ticks_ms(), ultim_ping) > 30000:
                    client.ping()                   # manté viva la connexió
                    ultim_ping = time.ticks_ms()
                time.sleep_ms(10)
        except Exception as e:
            log("Error de connexió:", repr(e), "· es torna a provar en 5 s")
            try:
                if client:
                    client.sock.close()
            except Exception:
                pass
            client = None
            # Mentre espera, deixa acabar el moviment de la barrera
            fi = time.ticks_add(time.ticks_ms(), 5000)
            while time.ticks_diff(fi, time.ticks_ms()) > 0:
                barrera.actualitzar()
                time.sleep_ms(10)


main()
