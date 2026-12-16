-- =====================================================================
--  Tarraco Parkings · Dades per a la demostració de la barrera física
--  Executeu-lo just abans de la demo o de gravar el vídeo: crea les
--  reserves de les matrícules de prova a partir de l'hora actual.
--  Es pot executar tantes vegades com calgui.
--
--    1234 BCD → reserva pagada, d'ara fa 10 min fins d'aquí 3 h  → OBRE
--    5678 FGH → reserva pagada per d'aquí 4 h                   → encara no
--    2468 RST → reserva en hora però SENSE pagar                → no obre
--    9012 JKL → sense cap reserva                               → no obre
-- =====================================================================
do $$
declare
  ini  timestamptz := date_trunc('minute', now()) - interval '10 minutes';
  demo record;
  usuari uuid;
  plaza record;
  base numeric;
begin
  -- 1. Anul·la les reserves actives que tinguessin aquestes matrícules
  update public.reservas set estado = 'cancelada'
   where matricula in ('1234BCD', '5678FGH', '2468RST', '9012JKL') and estado = 'confirmada';

  for demo in
    select * from (values
      ('1234BCD', 0,  180, true),     -- matrícula, minuts des d'ara-10, durada (min), pagada
      ('5678FGH', 250, 120, true),
      ('2468RST', 0,  120, false)
    ) as v(matricula, desplacament, durada, pagada)
  loop
    -- 2. Un client qualsevol (no l'administrador)
    select id into usuari from public.perfiles where rol <> 'admin' order by nombre offset (random() * 5)::int limit 1;
    if usuari is null then select id into usuari from public.perfiles limit 1; end if;

    -- 3. Una plaça normal lliure en aquell horari
    select pl.id, pl.precio_hora into plaza
      from public.plazas pl
     where pl.activa and pl.tipo = 'normal'
       and not exists (select 1 from public.reservas r
                        where r.plaza_id = pl.id and r.estado = 'confirmada'
                          and tstzrange(r.inicio, r.fin, '[)') &&
                              tstzrange(ini + make_interval(mins => demo.desplacament),
                                        ini + make_interval(mins => demo.desplacament + demo.durada), '[)'))
     order by pl.codigo limit 1;

    base := round(ceil(demo.durada / 15.0) * 0.25 * plaza.precio_hora, 2);

    insert into public.reservas (usuario_id, plaza_id, matricula, inicio, fin,
                                 precio_base, gastos_gestion, precio_total, estado, metodo_pago, pago_ref)
    values (usuari, plaza.id, demo.matricula,
            ini + make_interval(mins => demo.desplacament),
            ini + make_interval(mins => demo.desplacament + demo.durada),
            base, round(base * 0.10, 2), round(base * 1.10, 2), 'confirmada',
            case when demo.pagada then 'tarjeta' end,
            case when demo.pagada then 'PAY-' || upper(substr(md5(random()::text), 1, 10)) end);
  end loop;
end $$;

-- Resultat
select r.codigo, r.matricula, pl.codigo as plaza, p.nombre as client,
       to_char(r.inicio at time zone 'Europe/Madrid', 'DD/MM HH24:MI') as entrada,
       to_char(r.fin    at time zone 'Europe/Madrid', 'DD/MM HH24:MI') as sortida,
       r.precio_total, coalesce(r.pago_ref, 'SENSE PAGAR') as pagament
  from public.reservas r
  join public.plazas pl on pl.id = r.plaza_id
  join public.perfiles p on p.id = r.usuario_id
 where r.matricula in ('1234BCD', '5678FGH', '2468RST', '9012JKL') and r.estado = 'confirmada'
 order by r.inicio;
