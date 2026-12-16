#!/usr/bin/env bash
# =====================================================================
#  Tarraco Parkings · Instal·lació i configuració del servidor MQTT
#  Per a Ubuntu Server / Debian.  Ús:  sudo ./instal-lar-mosquitto.sh 192.168.1.50
#  (la IP és la d'aquesta màquina a la xarxa on hi ha l'ESP32)
# =====================================================================
set -euo pipefail
IP_SERVIDOR="${1:-}"
if [[ -z "$IP_SERVIDOR" ]]; then echo "Indica la IP d'aquest servidor. Ex: sudo $0 192.168.1.50"; exit 1; fi
AQUI="$(cd "$(dirname "$0")" && pwd)"

echo "== 1. Instal·lant Mosquitto =="
apt-get update
apt-get install -y mosquitto mosquitto-clients openssl

echo "== 2. Certificats TLS =="
bash "$AQUI/crear-certificats.sh" "$IP_SERVIDOR" /etc/mosquitto/certs

echo "== 3. Configuració i ACL =="
install -m 644 "$AQUI/../mosquitto/tarraco.conf" /etc/mosquitto/conf.d/tarraco.conf
install -m 600 -o mosquitto -g mosquitto "$AQUI/../mosquitto/acl" /etc/mosquitto/acl

echo "== 4. Usuaris (et demanarà la contrasenya de cadascun) =="
[ -f /etc/mosquitto/passwd ] || install -m 600 -o mosquitto -g mosquitto /dev/null /etc/mosquitto/passwd
for USUARI in aplicatiu barrera01 monitor; do
  echo "-- Contrasenya per a l'usuari '$USUARI':"
  mosquitto_passwd /etc/mosquitto/passwd "$USUARI"
done
chown mosquitto:mosquitto /etc/mosquitto/passwd && chmod 600 /etc/mosquitto/passwd

echo "== 5. Tallafoc: només el port 8883 =="
if command -v ufw >/dev/null; then
  ufw allow 8883/tcp comment 'MQTT amb TLS'
  ufw deny 1883/tcp comment 'MQTT sense xifrar'
fi

echo "== 6. Reiniciant Mosquitto =="
systemctl enable mosquitto
systemctl restart mosquitto
sleep 1
systemctl --no-pager status mosquitto | head -5
ss -ltnp | grep -E ':(1883|8883)\b' || true

echo
echo "Fet. Copia /etc/mosquitto/certs/ca.der a l'ESP32 i ca.crt al backend."
