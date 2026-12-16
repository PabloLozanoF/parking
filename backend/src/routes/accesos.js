import { Router } from 'express';
import { supabase } from '../supabase.js';
import { requireAuth } from '../middleware/auth.js';
import { normalizarMatricula, asyncHandler } from '../utils.js';
import { decidirAcceso } from '../logica-acces.js';

// Simulador de la barrera de la web: lee una matrícula y decide si abre.
// Solo mira las reservas del usuario que ha iniciado sesión (no deja
// comprobar matrículas de otras personas) y guarda cada intento en "accesos".
// La barrera física con cámara usa la misma lógica en routes/barrera.js.
const router = Router();
router.use(requireAuth);

// GET /api/accesos → últimos accesos del usuario
router.get('/', asyncHandler(async (req, res) => {
  const { data, error } = await supabase.from('accesos')
    .select('id, matricula, tipo, permitido, motivo, minutos_exceso, importe_extra, creado_en, reserva:reservas(codigo)')
    .eq('usuario_id', req.user.id)
    .order('creado_en', { ascending: false })
    .limit(20);
  if (error) throw error;
  res.json(data);
}));

// POST /api/accesos  { matricula, tipo: 'entrada' | 'salida' }
router.post('/', asyncHandler(async (req, res) => {
  const matricula = normalizarMatricula(req.body?.matricula);
  const tipo = req.body?.tipo === 'salida' ? 'salida' : 'entrada';
  if (!/^[A-Z0-9]{2,10}$/.test(matricula)) return res.status(400).json({ error: 'Matrícula no válida' });
  res.json(await decidirAcceso({ matricula, tipo, usuarioId: req.user.id }));
}));

export default router;
