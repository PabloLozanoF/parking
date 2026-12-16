# =====================================================================
#  Tarraco Parkings · Fase 1: comprovació del firmware MicroPython
#  Fa parpellejar el LED blau de la placa (IO2) per comprovar que
#  MicroPython s'ha instal·lat bé. No cal Wi-Fi ni config.py.
#  Executa'l des de Viper IDE o Thonny (botó Run).
# =====================================================================
import time
import sys
from machine import Pin

led = Pin(2, Pin.OUT)

print("MicroPython", sys.version, "a", sys.platform)
for i in range(10):
    led.value(1)
    print("LED encès  (", i + 1, "/ 10)")
    time.sleep(0.5)
    led.value(0)
    print("LED apagat")
    time.sleep(0.5)
print("Prova acabada: el firmware funciona correctament")
