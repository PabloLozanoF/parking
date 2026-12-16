import { supabase } from './supabase.js';
import { importeExceso } from './utils.js';

// Lógica común de la barrera: la usan el simulador de la web (/api/accesos)
// y la barrera física con cámara (/api/barrera/lectura).
export const MARGEN_ENTRADA_MIN = 15; // se puede entrar 15 min antes de la hora reservada

const CAMPOS_ACCESO = 'id, matricula, tipo, permitido, motivo, minutos_exceso, importe_extra, creado_en';

async function registrar(fila) {
  const { data, error } = await supabase.from('accesos').insert(fila).select(CAMPOS_ACCESO).single();
  if (error) throw error;
  return data;
}

// Último acceso permitido de una reserva (para saber si el coche está dentro)
async function ultimoAcceso(reservaId) {
  const { data, error } = await supabase.from('accesos').select('tipo')
    .eq('reserva_id', reservaId).eq('permitido', true)
    .order('creado_en', { ascending: false }).limit(1);
  if (error) throw error;
  return data[0]?.tipo || null;
}

/**
 * Decide si la barrera se abre para una matrícula y guarda el intento en "accesos".
 *  - usuarioId: solo mira las reservas de ese usuario (simulador web). Si es null,
 *    mira las de cualquier cliente (barrera física).
 *  - soloPagadas: exige que la reserva tenga pago registrado (pago_ref);
 *    si no lo tiene, no abre (motivo 'sin_pago').
 *  - origen / dispositivo: de dónde viene la lectura (solo para la barrera física).
 */
export async function decidirAcceso({ matricula, tipo, usuarioId = null, soloPagadas = false, origen = null, dispositivo = null }) {
  const ahora = new Date();
  const extra = origen ? { origen, dispositivo } : {};
  const base = (reserva) => ({
    usuario_id: usuarioId ?? reserva?.usuario_id ?? null, matricula, tipo, ...extra,
  });

  // Reservas confirmadas con esa matrícula que aún no han terminado
  // (o que terminaron hace poco, para poder salir con retraso)
  let consulta = supabase.from('reservas')
    .select('id, codigo, usuario_id, inicio, fin, pago_ref, plaza:plazas(codigo, precio_hora, parking:parkings(nombre))')
    .eq('matricula', matricula).eq('estado', 'confirmada')
    .gt('fin', new Date(ahora - 24 * 3600 * 1000).toISOString())
    .order('inicio');
  if (usuarioId) consulta = consulta.eq('usuario_id', usuarioId);
  const { data: reservas, error } = await consulta;
  if (error) throw error;

  if (tipo === 'entrada') {
    const margen = MARGEN_ENTRADA_MIN * 60 * 1000;
    const valida = reservas.find((r) => new Date(r.inicio) - margen <= ahora && ahora < new Date(r.fin));
    if (!valida) {
      const futura = reservas.find((r) => new Date(r.inicio) - margen > ahora);
      const acceso = await registrar({ ...base(futura), permitido: false, motivo: futura ? 'pronto' : 'sin_reserva' });
      return { ...acceso, reserva: futura ? { codigo: futura.codigo, inicio: futura.inicio, fin: futura.fin } : null };
    }
    if (soloPagadas && !valida.pago_ref) {
      const acceso = await registrar({ ...base(valida), reserva_id: valida.id, permitido: false, motivo: 'sin_pago' });
      return { ...acceso, reserva: valida };
    }
    if (await ultimoAcceso(valida.id) === 'entrada') {
      const acceso = await registrar({ ...base(valida), reserva_id: valida.id, permitido: false, motivo: 'dentro' });
      return { ...acceso, reserva: valida };
    }
    const acceso = await registrar({ ...base(valida), reserva_id: valida.id, permitido: true, motivo: 'ok' });
    return { ...acceso, reserva: valida };
  }

  // Salida: la reserva cuyo coche está dentro
  let dentro = null;
  for (const r of reservas) if (await ultimoAcceso(r.id) === 'entrada') { dentro = r; break; }
  if (!dentro) {
    const acceso = await registrar({ ...base(null), permitido: false, motivo: 'no_dentro' });
    return { ...acceso, reserva: null };
  }

  const minutos = Math.max(0, Math.ceil((ahora - new Date(dentro.fin)) / 60000));
  const importe = minutos ? importeExceso(dentro.plaza.precio_hora, minutos) : 0;
  const acceso = await registrar({
    ...base(dentro), reserva_id: dentro.id, permitido: true,
    motivo: minutos ? 'exceso' : 'ok', minutos_exceso: minutos, importe_extra: importe,
  });
  // Al salir, la reserva queda como completada
  const { error: errUpd } = await supabase.from('reservas').update({ estado: 'completada' }).eq('id', dentro.id);
  if (errUpd) throw errUpd;
  return { ...acceso, reserva: dentro };
}
