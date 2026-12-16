# =====================================================================
#  Tarraco Parkings · Control del servomotor de la barrera
#  El servo es mou a poc a poc (no de cop) i sense bloquejar el
#  programa, perquè la placa pugui seguir atenent MQTT mentre es mou.
# =====================================================================
import time
from machine import Pin, PWM

# Pols del servo a 50 Hz: 0,5 ms = 0 graus  ·  2,5 ms = 180 graus
# duty_u16 va de 0 a 65535 per a un període de 20 ms
DUTY_0 = 1638     # 0,5 ms
DUTY_180 = 8192   # 2,5 ms
PAS_GRAUS = 3     # graus per pas
PAS_MS = 15       # temps entre passos (90 graus ≈ 0,45 s)

TANCADA, OBRINT, OBERTA, TANCANT = "tancada", "obrint", "oberta", "tancant"


class Barrera:
    def __init__(self, pin_servo, pin_led, angle_tancada=0, angle_oberta=90, segons_oberta=5):
        self.servo = PWM(Pin(pin_servo), freq=50)
        self.led = Pin(pin_led, Pin.OUT)
        self.a_tancada = angle_tancada
        self.a_oberta = angle_oberta
        self.ms_oberta = int(segons_oberta * 1000)
        self.angle = angle_tancada
        self.objectiu = angle_tancada
        self.estat = TANCADA
        self.t_pas = time.ticks_ms()
        self.t_oberta = 0
        self.al_canviar = None          # funció que es crida quan canvia l'estat
        self._posar_angle(angle_tancada)
        self.led.value(0)

    def _posar_angle(self, angle):
        angle = max(0, min(180, angle))
        self.servo.duty_u16(int(DUTY_0 + angle * (DUTY_180 - DUTY_0) / 180))

    def _canvi(self, estat):
        self.estat = estat
        if self.al_canviar:
            self.al_canviar(estat)

    def obrir(self):
        """Aixeca la barrera. Si ja està oberta, torna a comptar els segons."""
        self.led.value(1)
        self.t_oberta = time.ticks_ms()
        if self.estat in (TANCADA, TANCANT):
            self.objectiu = self.a_oberta
            self._canvi(OBRINT)

    def actualitzar(self):
        """Cal cridar-la sovint des del bucle principal."""
        ara = time.ticks_ms()
        # Moviment gradual cap a l'angle objectiu
        if self.angle != self.objectiu and time.ticks_diff(ara, self.t_pas) >= PAS_MS:
            self.t_pas = ara
            if self.angle < self.objectiu:
                self.angle = min(self.angle + PAS_GRAUS, self.objectiu)
            else:
                self.angle = max(self.angle - PAS_GRAUS, self.objectiu)
            self._posar_angle(self.angle)
            if self.angle == self.objectiu:
                if self.estat == OBRINT:
                    self.t_oberta = ara
                    self._canvi(OBERTA)
                elif self.estat == TANCANT:
                    self.led.value(0)
                    self._canvi(TANCADA)
        # Temps oberta esgotat: baixar
        if self.estat == OBERTA and time.ticks_diff(ara, self.t_oberta) >= self.ms_oberta:
            self.objectiu = self.a_tancada
            self._canvi(TANCANT)
