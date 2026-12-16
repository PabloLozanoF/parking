#!/usr/bin/env bash
# =====================================================================
#  Tarraco Parkings · Certificats TLS per al servidor MQTT (Mosquitto)
#
#  Crea una autoritat de certificació (CA) pròpia i el certificat del
#  servidor signat per ella. L'ESP32 i l'aplicatiu confien en la CA i
#  així comproven que parlen amb el nostre servidor i no amb un altre.
#
#  Ús:   sudo ./crear-certificats.sh 192.168.1.50
#        (la IP és la de la màquina on corre Mosquitto)
# =====================================================================
set -euo pipefail

IP_SERVIDOR="${1:-}"
NOM_SERVIDOR="mqtt.tarraco.local"        # nom que comproven els clients
DESTI="${2:-/etc/mosquitto/certs}"

if [[ -z "$IP_SERVIDOR" ]]; then
  echo "Ús: $0 <IP del servidor MQTT> [carpeta de destí]"; exit 1
fi

mkdir -p "$DESTI"
cd "$DESTI"
TMP=$(mktemp -d)

# --- 1. Autoritat de certificació (CA) -------------------------------
openssl genrsa -out ca.key 2048
cat > "$TMP/ca.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
x509_extensions = v3_ca
[dn]
C = ES
ST = Tarragona
O = Tarraco Parkings
CN = Tarraco Parkings CA
[v3_ca]
basicConstraints = critical, CA:TRUE
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
EOF
openssl req -x509 -new -key ca.key -sha256 -days 3650 -config "$TMP/ca.cnf" -out ca.crt

# --- 2. Certificat del servidor --------------------------------------
openssl genrsa -out server.key 2048
cat > "$TMP/server.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
[dn]
C = ES
ST = Tarragona
O = Tarraco Parkings
CN = $NOM_SERVIDOR
[ext]
basicConstraints = CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = DNS:$NOM_SERVIDOR, DNS:localhost, IP:$IP_SERVIDOR, IP:127.0.0.1
EOF
openssl req -new -key server.key -config "$TMP/server.cnf" -out "$TMP/server.csr"

# L'ESP32 no té rellotge: en arrencar creu que és l'any 2000 fins que
# sincronitza per NTP. Perquè el certificat sigui vàlid igualment, la
# data d'inici es posa al 2000 (es fa amb "openssl ca", que ho permet).
mkdir -p "$TMP/ca/newcerts"; touch "$TMP/ca/index.txt"; echo 1000 > "$TMP/ca/serial"
cat > "$TMP/signar.cnf" <<EOF
[ca]
default_ca = ca_tarraco
[ca_tarraco]
dir = $TMP/ca
database = \$dir/index.txt
new_certs_dir = \$dir/newcerts
serial = \$dir/serial
default_md = sha256
policy = cap
copy_extensions = none
[cap]
countryName = optional
stateOrProvinceName = optional
organizationName = optional
commonName = supplied
EOF
openssl ca -batch -config "$TMP/signar.cnf" -cert ca.crt -keyfile ca.key \
  -in "$TMP/server.csr" -out server.crt -notext \
  -startdate 20000101000000Z -enddate 20361231235959Z \
  -extfile "$TMP/server.cnf" -extensions ext

# --- 3. Còpia en format DER per a l'ESP32 (MicroPython) --------------
openssl x509 -in ca.crt -outform der -out ca.der

# --- 4. Permisos: només Mosquitto pot llegir la clau privada ---------
chmod 600 ca.key server.key
if id mosquitto >/dev/null 2>&1; then chown mosquitto: server.key server.crt ca.crt; fi
rm -rf "$TMP"

echo
echo "Certificats creats a $DESTI:"
ls -l "$DESTI"
echo
openssl x509 -in server.crt -noout -subject -issuer -dates -ext subjectAltName
