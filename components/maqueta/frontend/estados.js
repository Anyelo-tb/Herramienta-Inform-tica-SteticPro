export function estados(p, t) {
  let maquina = null;
  const rooms = p.cabinas.map((c) => {
    const pausa = p.pausas.find((x) => (x.cabina == null || x.cabina === c.id) && x.inicio <= t && t < x.fin);
    const citas = p.citas.filter(
      (x) => x.cabina === c.id && x.estado !== "cancelada",
    );
    const cita = citas.find(
      (x) =>
        (x.inicio <= t && t < x.fin) ||
        (x.real?.inicio != null &&
          x.real.inicio <= t &&
          t < (x.real.fin ?? x.fin)),
    );
    const propuesta =
      p.propuesta?.cabina === c.id &&
      p.propuesta.inicio <= t &&
      t < p.propuesta.fin;
    const siguiente = citas
      .filter((x) => x.inicio > t)
      .sort((a, b) => a.inicio - b.inicio)[0];
    let estado = pausa ? "Pausa" : propuesta ? "Propuesta" : "Libre";
    if (cita && !pausa) {
      const r = cita.real,
        a = cita.partes;
      estado = "Tiempo reservado";
      if (r?.estado === "cancelada_tolerancia" || r?.estado === "no_asistio")
        estado = "Sin atención";
      else if (r && r.inicio == null)
        estado =
          r.llegada == null || t < r.llegada
            ? "Esperando llegada"
            : "En espera";
      else if (r?.inicio != null)
        estado =
          t < (r.llegada ?? r.inicio)
            ? "Esperando llegada"
            : t < r.inicio
              ? "En espera"
              : r.fin != null && t >= r.fin
                ? "Atención terminada"
                : "En servicio";
      else if (a) {
        const dt = t - cita.inicio;
        estado =
          dt < a.alistamiento
            ? "Alistamiento"
            : dt < a.alistamiento + a.servicio
              ? "En servicio"
              : dt < a.alistamiento + a.servicio + a.margen
                ? "Margen"
                : dt <
                    a.alistamiento + a.servicio + a.margen + a.limpieza_maquina
                  ? "Limpieza"
                  : "Tiempo reservado";
      }
    }
    return {
      cabina: c,
      estado,
      cita,
      siguiente,
      propuesta,
      progreso: cita
        ? Math.min(1, Math.max(0, (t - cita.inicio) / (cita.fin - cita.inicio)))
        : 0,
    };
  });
  const usos = p.citas
    .filter((x) => x.usa_maquina && x.estado !== "cancelada")
    .map((x) => ({
      cabina: x.cabina,
      inicio: x.real ? x.real.inicio : x.inicio,
    }))
    .filter((x) => x.inicio != null && x.inicio <= t)
    .sort((a, b) => a.inicio - b.inicio);
  if (usos.length) maquina = usos[usos.length - 1].cabina;
  return { rooms, maquina };
}
