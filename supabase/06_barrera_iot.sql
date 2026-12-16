-- =====================================================================
--  Tarraco Parkings · Sprint 3 (IoT): barrera física con cámara
--  Ejecutar después de 05_pago.sql: Supabase → SQL Editor → Run
--  Se puede ejecutar más de una vez sin romper nada.
-- =====================================================================

-- De dónde viene cada lectura de la barrera:
--   'web'    → simulador de la página web
--   'camara' → lector de matrículas con cámara + barrera física (ESP32)
alter table public.accesos
  add column if not exists origen text not null default 'web',
  add column if not exists dispositivo text;

alter table public.accesos drop constraint if exists accesos_origen_ok;
alter table public.accesos add constraint accesos_origen_ok
  check (origen in ('web', 'camara'));

-- Búsqueda rápida de reservas por matrícula (la cámara busca entre todas)
create index if not exists reservas_matricula_idx
  on public.reservas (matricula, estado, inicio);
