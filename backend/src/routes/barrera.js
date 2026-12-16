import { Router } from 'express';
import crypto from 'node:crypto';
import { requireAuth, requireAdmin } from '../middleware/auth.js';
import { normalizarMatricula, asyncHandler } from '../utils.js';
import { decidirAcceso } from '../logica-acces.js';
import { enviarOrdreObrir, estatBarrera } from '../mqtt.js';

// Barrera física (ESP32 + cámara). El lector de matrículas envía aquí cada
// matrícula que reconoce; si tiene una reserva pagada y en hora, el backend
// manda la orden de abrir a la barrera por MQTT.
const router = Router();

// --- Solo dispositivos autorizados: cabecera X-Barrera-Key ------------
function requireDispositivo(req, res, next) {
  const esperada = process.env.BARRERA_API_KEY;
  if (!esperada) return res.status(503).json({ error: 'Barrera física no configurada (falta BARRERA_API_KEY)' });
  const recibida = String(req.headers['x-barrera-key'] || '');
  const a = Buffer.from(recibida);
  const b = Buffer.from(esperada);
  // Comparación en tiempo constante (no da pistas sobre la clave)
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) {
    return res.status(401).json({ error: 'Dispositivo no autorizado' });
  }
  next();
}

// --- Límite sencillo: 30 lecturas por minuto -------------------------
let ventana = { inicio: Date.now(), n: 0 };
function limitarPeticiones(_req, res, next) {
  if (Date.now() - ventana.inicio > 60000) ventana = { inicio: Date.now(), n: 0 };
  if (++ventana.n > 30) return res.status(429).json({ error: 'Demasiadas lecturas, espera un momento' });
  next();
}

// POST /api/barrera/lectura  { matricula, sentit: 'entrada'|'salida', barrera, confianca }
router.post('/lectura', requireDispositivo, limitarPeticiones, asyncHandler(async (req, res) => {
  const matricula = normalizarMatricula(req.body?.matricula);
  const tipo = ['salida', 'sortida'].includes(req.body?.sentit) ? 'salida' : 'entrada';
  const dispositivo = String(req.body?.barrera || 'barrera01').slice(0, 40);
  if (!/^[A-Z0-9]{2,10}$/.test(matricula)) return res.status(400).json({ error: 'Matrícula no válida' });

  const acceso = await decidirAcceso({ matricula, tipo, soloPagadas: true, origen: 'camara', dispositivo });

  let mqtt = { enviat: false, motiu: 'Accés denegat: no s\'obre' };
  if (acceso.permitido) {
    mqtt = await enviarOrdreObrir(tipo, { matricula, codi: acceso.reserva?.codigo, acces: acceso.id, barrera: dispositivo });
  }
  console.log(`[Barrera] ${tipo} ${matricula} → ${acceso.permitido ? 'OBRIR' : 'DENEGAT'} (${acceso.motivo})${mqtt.enviat ? ' · ordre MQTT enviada' : ''}`);

  const r = acceso.reserva;
  res.json({
    matricula, sentit: tipo === 'salida' ? 'sortida' : 'entrada', permitido: acceso.permitido, motivo: acceso.motivo,
    minutos_exceso: acceso.minutos_exceso, importe_extra: acceso.importe_extra,
    reserva: r ? { codigo: r.codigo, inicio: r.inicio, fin: r.fin, plaza: r.plaza?.codigo, parking: r.plaza?.parking?.nombre } : null,
    mqtt,
  });
}));

// GET /api/barrera/estat → estado de la barrera física (solo admin)
router.get('/estat', requireAuth, requireAdmin, (_req, res) => res.json(estatBarrera()));

export default router;
