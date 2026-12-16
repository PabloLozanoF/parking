"""
=====================================================================
 Tarraco Parkings · Lector de matrícules (càmera del portàtil)

 1. Agafa imatges de la càmera.
 2. Detecta la matrícula i en llegeix el text (biblioteca fast-alpr:
    detector YOLOv9 + OCR, models ONNX que funcionen sense GPU).
 3. Quan la mateixa matrícula es llegeix bé diverses vegades seguides,
    la envia a l'API de Tarraco Parkings (/api/barrera/lectura).
 4. L'API comprova a la base de dades si té una reserva pagada i en
    hora; si és així, envia l'ordre d'obrir a la barrera per MQTT.

 Ús:
   python lector.py                      càmera 0, barrera d'entrada
   python lector.py --sentit sortida     barrera de sortida
   python lector.py --camera 1           una altra càmera
   python lector.py --imatge foto.jpg    prova amb una foto
   python lector.py --manual             escriure la matrícula a mà
 Tecles a la finestra:  E = entrada · S = sortida · Q = sortir
=====================================================================
"""
import argparse
import os
import re
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import cv2
import requests
from dotenv import load_dotenv

AQUI = Path(__file__).resolve().parent
load_dotenv(AQUI / ".env")

API_URL = os.getenv("API_URL", "http://localhost:4000").rstrip("/")
API_KEY = os.getenv("BARRERA_API_KEY", "")
BARRERA_ID = os.getenv("BARRERA_ID", "barrera01")

# Estabilitat de la lectura: la mateixa matrícula en 3 de les 5 últimes
# lectures, amb confiança mínima, abans d'enviar-la.
LECTURES_FINESTRA = 5
LECTURES_IGUALS = 3
CONFIANCA_MIN = 0.80
ESPERA_MATEIXA_S = 15          # no reenviar la mateixa matrícula durant 15 s
CADA_MS = 150                  # una lectura cada 150 ms

RE_ESPANYOLA = re.compile(r"^\d{4}[BCDFGHJKLMNPRSTVWXYZ]{3}$")
RE_GENERICA = re.compile(r"^[A-Z0-9]{4,10}$")

MOTIUS = {
    "ok": "Reserva correcta",
    "exceso": "Sortida amb retard",
    "sin_reserva": "No té cap reserva",
    "sin_pago": "Reserva sense pagar",
    "pronto": "Encara no és l'hora",
    "dentro": "Aquest cotxe ja és a dins",
    "no_dentro": "Aquest cotxe no és a dins",
}

VERD, VERMELL, GROC, BLANC, NEGRE = (60, 180, 60), (40, 40, 210), (0, 200, 255), (255, 255, 255), (20, 20, 20)


def normalitzar(text):
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


def es_valida(m):
    return bool(RE_ESPANYOLA.match(m) or RE_GENERICA.match(m))


def sense_accents(text):
    """OpenCV només dibuixa ASCII: treu accents (é → e, ç → c)."""
    import unicodedata
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def format_bonic(m):
    return f"{m[:4]} {m[4:]}" if RE_ESPANYOLA.match(m) else m


def log(*args):
    print(f"[{datetime.now():%H:%M:%S}]", *args, flush=True)


# --------------------------------------------------------------------
#  Reconeixement (ALPR)
# --------------------------------------------------------------------
def carregar_alpr():
    log("Carregant els models de reconeixement (la primera vegada es descarreguen)...")
    from fast_alpr import ALPR
    alpr = ALPR(detector_model="yolo-v9-t-384-license-plate-end2end",
                ocr_model="cct-s-v2-global-model")
    log("Models carregats")
    return alpr


def llegir(alpr, imatge):
    """Retorna una llista de (matricula, confiança, (x1, y1, x2, y2))."""
    resultats = []
    for r in alpr.predict(imatge):
        if not r.ocr or not r.ocr.text:
            continue
        conf = r.ocr.confidence
        conf = sum(conf) / len(conf) if isinstance(conf, (list, tuple)) and conf else float(conf or 0)
        b = r.detection.bounding_box
        resultats.append((normalitzar(r.ocr.text), conf, (int(b.x1), int(b.y1), int(b.x2), int(b.y2))))
    return resultats


# --------------------------------------------------------------------
#  API de Tarraco Parkings
# --------------------------------------------------------------------
def consultar_api(matricula, sentit):
    try:
        r = requests.post(f"{API_URL}/api/barrera/lectura",
                          json={"matricula": matricula, "sentit": sentit, "barrera": BARRERA_ID},
                          headers={"X-Barrera-Key": API_KEY}, timeout=8)
        dades = r.json()
        if r.status_code != 200:
            return {"error": dades.get("error", f"Error {r.status_code}")}
        return dades
    except requests.RequestException as e:
        return {"error": f"No es pot connectar amb l'API ({e.__class__.__name__})"}


def explicar(res):
    if "error" in res:
        return False, res["error"]
    text = MOTIUS.get(res.get("motivo"), res.get("motivo", ""))
    if res.get("reserva", {}) and res["reserva"].get("codigo"):
        text += f" - {res['reserva']['codigo']}"
    if res.get("minutos_exceso"):
        text += f" - {res['minutos_exceso']} min de més ({res['importe_extra']:.2f} EUR)"
    return bool(res.get("permitido")), text


def processar(matricula, sentit):
    log(f"Matrícula {format_bonic(matricula)} ({sentit}) → consultant l'API...")
    res = consultar_api(matricula, sentit)
    obre, text = explicar(res)
    mqtt = res.get("mqtt", {}) if isinstance(res, dict) else {}
    if obre:
        log(f"  ✔ ACCÉS PERMÈS: {text}")
        log(f"    Ordre MQTT a {mqtt.get('topic')}: {'enviada' if mqtt.get('enviat') else 'NO enviada (' + str(mqtt.get('motiu')) + ')'}")
    else:
        log(f"  ✘ ACCÉS DENEGAT: {text}")
    return obre, text


# --------------------------------------------------------------------
#  Pantalla
# --------------------------------------------------------------------
def dibuixar(frame, deteccions, sentit, darrer):
    h, w = frame.shape[:2]
    for m, conf, (x1, y1, x2, y2) in deteccions:
        cv2.rectangle(frame, (x1, y1), (x2, y2), GROC, 3)
        etiqueta = f"{format_bonic(m)}  {conf:.0%}"
        (tw, th), _ = cv2.getTextSize(etiqueta, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
        cv2.rectangle(frame, (x1, max(0, y1 - th - 14)), (x1 + tw + 12, y1), GROC, -1)
        cv2.putText(frame, etiqueta, (x1 + 6, y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.8, NEGRE, 2)
    # Capçalera
    cv2.rectangle(frame, (0, 0), (w, 44), (90, 40, 0), -1)
    cv2.putText(frame, f"Tarraco Parkings  |  Barrera {BARRERA_ID}  |  {sentit.upper()}", (14, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, BLANC, 2)
    cv2.putText(frame, "E/S: canviar  Q: sortir", (w - 300, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, BLANC, 1)
    # Resultat de l'última matrícula
    if darrer and time.time() - darrer["t"] < 8:
        color = VERD if darrer["obre"] else VERMELL
        cv2.rectangle(frame, (0, h - 92), (w, h), color, -1)
        titol = f"{format_bonic(darrer['matricula'])}  ->  {'BARRERA OBERTA' if darrer['obre'] else 'ACCES DENEGAT'}"
        cv2.putText(frame, titol, (16, h - 52), cv2.FONT_HERSHEY_SIMPLEX, 1.1, BLANC, 3)
        cv2.putText(frame, sense_accents(darrer["text"]), (16, h - 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, BLANC, 2)
    else:
        cv2.rectangle(frame, (0, h - 50), (w, h), (60, 60, 60), -1)
        cv2.putText(frame, "Esperant un vehicle...", (16, h - 17), cv2.FONT_HERSHEY_SIMPLEX, 0.8, BLANC, 2)
    return frame


def desar_captura(frame, matricula, obre):
    carpeta = AQUI / "captures"
    carpeta.mkdir(exist_ok=True)
    nom = carpeta / f"{datetime.now():%Y%m%d_%H%M%S}_{matricula}_{'obre' if obre else 'denegat'}.jpg"
    cv2.imwrite(str(nom), frame)
    return nom


# --------------------------------------------------------------------
#  Modes
# --------------------------------------------------------------------
def mode_imatge(ruta, sentit, finestra):
    alpr = carregar_alpr()
    frame = cv2.imread(ruta)
    if frame is None:
        sys.exit(f"No es pot obrir la imatge {ruta}")
    det = [d for d in llegir(alpr, frame) if es_valida(d[0])]
    if not det:
        log("No s'ha trobat cap matrícula a la imatge")
        return
    m, conf, _ = max(det, key=lambda d: d[1])
    log(f"Llegida {format_bonic(m)} (confiança {conf:.0%})")
    obre, text = processar(m, sentit)
    sortida = dibuixar(frame.copy(), det, sentit, {"matricula": m, "obre": obre, "text": text, "t": time.time()})
    log("Captura desada a", desar_captura(sortida, m, obre))
    if finestra:
        cv2.imshow("Tarraco Parkings - lector", sortida)
        cv2.waitKey(0)


def mode_manual(sentit):
    log("Mode manual: escriu la matrícula i prem Enter (buit per sortir)")
    while True:
        m = normalitzar(input("Matrícula> "))
        if not m:
            break
        if not es_valida(m):
            print("  Format no vàlid")
            continue
        processar(m, sentit)


def mode_camera(index, sentit, finestra=True):
    alpr = carregar_alpr()
    font = int(index) if str(index).isdigit() else index
    cam = cv2.VideoCapture(font, cv2.CAP_DSHOW) if os.name == "nt" and isinstance(font, int) else cv2.VideoCapture(font)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not cam.isOpened():
        sys.exit("No s'ha pogut obrir la càmera. Prova amb --camera 1")
    log(f"Càmera {index} oberta · barrera {BARRERA_ID} · {sentit} · API {API_URL}")

    historial = deque(maxlen=LECTURES_FINESTRA)
    enviades = {}                 # matrícula → hora de l'últim enviament
    darrer = None
    deteccions = []
    ultima = 0.0
    while True:
        ok, frame = cam.read()
        if not ok:
            if isinstance(font, str):          # era un vídeo de prova i s'ha acabat
                break
            log("No arriba imatge de la càmera")
            time.sleep(0.5)
            continue
        if isinstance(font, str) or (time.time() - ultima) * 1000 >= CADA_MS:
            ultima = time.time()
            deteccions = [d for d in llegir(alpr, frame) if es_valida(d[0])]
            bona = max((d for d in deteccions if d[1] >= CONFIANCA_MIN), key=lambda d: d[1], default=None)
            historial.append(bona[0] if bona else None)
            if bona:
                m = bona[0]
                estable = sum(1 for x in historial if x == m) >= LECTURES_IGUALS
                if estable and time.time() - enviades.get(m, 0) > ESPERA_MATEIXA_S:
                    enviades[m] = time.time()
                    obre, text = processar(m, sentit)
                    darrer = {"matricula": m, "obre": obre, "text": text, "t": time.time()}
                    desar_captura(dibuixar(frame.copy(), deteccions, sentit, darrer), m, obre)
        if not finestra:
            continue
        cv2.imshow("Tarraco Parkings - lector de matricules", dibuixar(frame, deteccions, sentit, darrer))
        tecla = cv2.waitKey(1) & 0xFF
        if tecla in (ord("q"), 27):
            break
        if tecla == ord("e"):
            sentit = "entrada"; log("Ara és la barrera d'ENTRADA")
        if tecla == ord("s"):
            sentit = "sortida"; log("Ara és la barrera de SORTIDA")
    cam.release()
    if finestra:
        cv2.destroyAllWindows()


def main():
    p = argparse.ArgumentParser(description="Lector de matrícules de Tarraco Parkings")
    p.add_argument("--camera", default=os.getenv("CAMERA", "0"), help="número de càmera o URL (per defecte 0)")
    p.add_argument("--sentit", choices=["entrada", "sortida"], default=os.getenv("SENTIT", "entrada"))
    p.add_argument("--imatge", help="llegir una foto en lloc de la càmera")
    p.add_argument("--manual", action="store_true", help="escriure la matrícula a mà")
    p.add_argument("--sense-finestra", action="store_true", help="no obrir finestres (proves)")
    a = p.parse_args()
    if not API_KEY:
        sys.exit("Falta BARRERA_API_KEY al fitxer .env del lector")
    if a.manual:
        mode_manual(a.sentit)
    elif a.imatge:
        mode_imatge(a.imatge, a.sentit, not a.sense_finestra)
    else:
        mode_camera(a.camera, a.sentit, not a.sense_finestra)


if __name__ == "__main__":
    main()
