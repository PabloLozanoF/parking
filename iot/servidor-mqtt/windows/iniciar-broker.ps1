# =====================================================================
#  Tarraco Parkings · Arrenca el servidor MQTT (Mosquitto) al portàtil
#  Ús (PowerShell com a ADMINISTRADOR, des de la carpeta del projecte):
#     powershell -ExecutionPolicy Bypass -File iot\servidor-mqtt\windows\iniciar-broker.ps1
#  Requisit: Mosquitto per a Windows instal·lat (https://mosquitto.org/download/)
# =====================================================================
$ErrorActionPreference = "Stop"
$aqui    = Split-Path -Parent $MyInvocation.MyCommand.Path
$mqtt    = Split-Path -Parent $aqui
$arrel   = Split-Path -Parent (Split-Path -Parent $mqtt)
$desti   = "C:\ProgramData\TarracoMQTT"
$exe     = "C:\Program Files\mosquitto\mosquitto.exe"

if (-not (Test-Path $exe)) { Write-Host "Falta Mosquitto: instal-la'l des de https://mosquitto.org/download/" -ForegroundColor Red; exit 1 }

# 1. Fitxers al seu lloc (ruta sense espais)
New-Item -ItemType Directory -Force -Path $desti | Out-Null
Copy-Item "$aqui\tarraco-windows.conf"      "$desti\tarraco.conf" -Force
Copy-Item "$mqtt\mosquitto\acl"             "$desti\acl"          -Force
foreach ($f in "passwd","ca.crt","server.crt","server.key") { Copy-Item "$mqtt\certs\$f" "$desti\$f" -Force }

# 2. Tallafocs: obrir el 8883 només per a xarxes privades
if (-not (Get-NetFirewallRule -DisplayName "Tarraco MQTT 8883" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName "Tarraco MQTT 8883" -Direction Inbound -Protocol TCP -LocalPort 8883 -Action Allow -Profile Private,Domain | Out-Null
}

# 3. IP del portàtil a la wifi i config.py de la placa
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -match "Wi-?Fi|WLAN|Inal" -and $_.IPAddress -notlike "169.*" } | Select-Object -First 1).IPAddress
if ($ip) {
  $cfg = "$arrel\iot\esp32\config.py"
  if (Test-Path $cfg) {
    (Get-Content $cfg -Encoding UTF8) -replace '^MQTT_HOST = .*', "MQTT_HOST = `"$ip`"        # IP del portàtil (posada per iniciar-broker.ps1)" | Set-Content $cfg -Encoding UTF8
  }
  Write-Host "IP del portàtil: $ip  (ja posada a iot\esp32\config.py)" -ForegroundColor Green
} else { Write-Host "No trobo la IP de la wifi: mira-la amb ipconfig i posa-la a MQTT_HOST de config.py" -ForegroundColor Yellow }

# 4. Arrencar (Ctrl+C per aturar)
Write-Host "Servidor MQTT escoltant a 8883 amb TLS..." -ForegroundColor Cyan
& $exe -c "$desti\tarraco.conf" -v
