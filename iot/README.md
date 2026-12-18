# Tarraco Parkings · Sprint 3 (IoT): barrera física

La càmera del portàtil llegeix la matrícula, l'aplicatiu comprova a la base de dades si té una
reserva **pagada i en hora** i, si és així, envia l'ordre d'obrir a la barrera (ESP32 + servomotor)
per **MQTT xifrat amb TLS, amb usuari i contrasenya i ACL**.

```
 Càmera ──▶ lector/lector.py ──HTTP (X-Barrera-Key)──▶ backend /api/barrera/lectura ──▶ Supabase
                                                            │  (reserva pagada i en hora?)
                                                            ▼
                                         Mosquitto :8883 (TLS + usuari + ACL)
                                                            │  tarraco/barrera/entrada/ordre
                                                            ▼
                                             ESP32 (MicroPython) ──▶ servo IO13
                                                            │  tarraco/barrera/estat
                                                            └──────▶ panell d'administració
```

| Carpeta | Què hi ha |
|---|---|
| `servidor-mqtt/` | Configuració de Mosquitto, ACL i scripts d'instal·lació i certificats |
| `esp32/` | Programa de la barrera (MicroPython): `main.py`, `barrera.py`, `config_exemple.py` i `prova_led.py` (fase 1) |
| `lector/` | Lector de matrícules amb càmera (Python) i matrícules de prova per imprimir |
| `../backend/src/routes/barrera.js` | API que rep les lectures i envia l'ordre per MQTT |
| `../supabase/06_barrera_iot.sql` | Canvis a la base de dades |

## Topics i usuaris MQTT

| Topic | Qui escriu | Qui llegeix |
|---|---|---|
| `tarraco/barrera/entrada/ordre` | `aplicatiu` | `barrera01` |
| `tarraco/barrera/sortida/ordre` | `aplicatiu` | `barrera01` |
| `tarraco/barrera/estat` | `barrera01` | `aplicatiu`, `monitor` |

`monitor` només pot llegir (`tarraco/#`). Tot el que no surt a l'ACL està prohibit.

## 0. Firmware MicroPython a l'ESP32 (fase 1)

1. Descarrega el firmware **ESP32_GENERIC** (versió 1.23 o posterior, fitxer `.bin`) de
   https://micropython.org/download/ESP32_GENERIC/ (la WeMos D1 R32 porta un ESP32 normal).
2. Instal·la l'eina per flashejar: `pip install esptool`
3. Connecta la placa per USB i mira el port COM (Administrador de dispositius → Ports).
4. Esborra la memòria i flasheja (si no connecta, mantén premut **BOOT** en començar):
   ```powershell
   esptool --chip esp32 --port COM5 erase_flash
   esptool --chip esp32 --port COM5 --baud 460800 write_flash -z 0x1000 ESP32_GENERIC-xxxx.bin
   ```
5. Prova: a https://viper-ide.org (o Thonny) connecta la placa, obre `esp32/prova_led.py` i executa'l.
   El LED blau parpelleja 10 vegades i surt «el firmware funciona correctament».

## 1. Servidor MQTT (VM Ubuntu Server a VirtualBox)

1. Adaptador de xarxa de la VM en **mode pont** (Bridged), a la mateixa xarxa que l'ESP32.
2. Copia la carpeta `servidor-mqtt` a la VM i executa (amb la IP de la VM):
   ```bash
   cd servidor-mqtt/scripts
   sudo bash instal-lar-mosquitto.sh 192.168.1.50
   ```
   Demana la contrasenya de `aplicatiu`, `barrera01` i `monitor`.
3. Comprova que només escolta pel 8883: `sudo ss -ltnp | grep mosquitto`
4. Copia `/etc/mosquitto/certs/ca.der` (per a l'ESP32) i `/etc/mosquitto/certs/ca.crt` (per al backend)
   a `servidor-mqtt/certs/` del projecte.

## 2. ESP32 (WeMos D1 R32 amb MicroPython)

1. Connexions del servo: **taronja → IO13**, **vermell → 5V**, **marró → GND**.
2. Copia `esp32/config_exemple.py` com a `config.py` i omple la Wi-Fi (millor el punt d'accés del mòbil),
   la IP del servidor i la contrasenya de `barrera01`.
3. A https://viper-ide.org connecta la placa i puja **`ca.der`, `config.py`, `barrera.py` i `main.py`**.
4. Prem el botó de reset: al terminal ha de sortir `MQTT: connectada com a barrera01`.

## 3. Backend

1. A Supabase → SQL Editor executa `supabase/06_barrera_iot.sql`.
2. A `backend/.env` afegeix (vegeu `.env.example`): `BARRERA_API_KEY` (clau llarga i aleatòria),
   `MQTT_URL=mqtts://IP-DE-LA-VM:8883`, `MQTT_PASS` (la de `aplicatiu`) i `MQTT_CA_FILE`.
   Per generar la clau: `node -e "console.log(require('crypto').randomBytes(24).toString('hex'))"`
3. `npm install` a `backend` (s'afegeix la biblioteca `mqtt`) i `npm run backend`.
   Ha de sortir `[MQTT] Conectado a mqtts://...`.

## 4. Lector de matrícules (portàtil amb Windows)

```powershell
cd iot\lector
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # posa-hi la mateixa BARRERA_API_KEY que al backend
python lector.py            # càmera del portàtil, barrera d'entrada
```

A la finestra: **E** = entrada, **S** = sortida, **Q** = sortir. Cada decisió es desa a `lector/captures/`.
Proves sense càmera: `python lector.py --imatge foto.jpg` o `python lector.py --manual`.

## 5. Demostració

Imprimiu `lector/matricules_prova.pdf` i, **just abans de la demo o del vídeo**, executeu
`supabase/07_dades_demo_barrera.sql` al SQL Editor de Supabase: crea les reserves de prova a partir de l'hora actual.

| Matrícula | Situació | Resultat |
|---|---|---|
| 1234 BCD | Reserva pagada i en hora | Obre (i a la sortida també) |
| 5678 FGH | Reserva per a més tard | Denegat: encara no és l'hora |
| 9012 JKL | Sense reserva | Denegat |
| 2468 RST | Reserva sense pagar | Denegat |

## Servidor MQTT al portàtil (Windows, sense màquina virtual)

La placa i el portàtil es connecten a la mateixa wifi (`dlink`) i Mosquitto corre al mateix portàtil.

1. Instal·leu Mosquitto per a Windows: <https://mosquitto.org/download/> (opcions per defecte).
2. Els certificats (`certs/ca.crt`, `server.crt`, `server.key`, `ca.der`), les contrasenyes xifrades (`certs/passwd`)
   i `iot/esp32/config.py` ja estan generats a la carpeta local (no es pugen a GitHub).
   Les contrasenyes en clar són a `iot/servidor-mqtt/certs/CONTRASENYES-MQTT.txt`.
3. Amb el portàtil connectat a `dlink`, obriu PowerShell **com a administrador** a la carpeta del projecte:
   ```powershell
   powershell -ExecutionPolicy Bypass -File iot\servidor-mqtt\windows\iniciar-broker.ps1
   ```
   L'script copia la configuració a `C:\ProgramData\TarracoMQTT`, obre el port 8883 al tallafocs,
   escriu la IP del portàtil a `MQTT_HOST` de `iot/esp32/config.py` i arrenca Mosquitto.
4. Poseu la contrasenya de la wifi a `WIFI_PASS` de `config.py` i pugeu amb ViperIDE
   `ca.der`, `config.py`, `barrera.py` i `main.py` a la placa.
5. El backend es connecta a `mqtts://127.0.0.1:8883` (ja configurat a `backend/.env`).
