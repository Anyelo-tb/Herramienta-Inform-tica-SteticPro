"""Adaptación de la agenda guardada para las vistas del centro."""
import json


def minutos(hora):
    h, m = hora[:5].split(":")
    return int(h) * 60 + int(m)


def construir_payload_escena(agenda_dia, *, modo, propuesta=None, ejecuciones=None,
                             minuto_actual=None, ocultar_nombres=False):
    snapshot = agenda_dia["snapshot"]
    params = snapshot.get("parameters") or {}
    apertura = params.get("apertura")
    origen = minutos(apertura) if apertura else 0
    cierre = params.get("cierre")
    tratamientos = {p["id"]: p for p in snapshot.get("procedures", [])}
    reales = {r["cita_id"]: r for r in ejecuciones or []}
    citas = []
    for i, cita in enumerate(agenda_dia["appointments"], 1):
        proc = tratamientos.get(cita["procedimiento_id"], {})
        item = dict(id=cita["id"], cabina=cita["c_n"], inicio=cita["s_n"],
                    fin=cita["s_n"] + cita["delta_reservado"], procedimiento=proc.get("nombre", "Tratamiento"),
                    cliente=f"Cliente {i}" if ocultar_nombres else cita["cliente_nombre"],
                    usa_maquina=bool(proc.get("requiere_maquina")), estado=cita["estado"])
        try:
            block = json.loads(cita.get("registro_decision") or "{}")["block"]
            item["partes"] = {k: block[v] for k, v in [
                ("alistamiento","rho_minutes"), ("servicio","mu_minutes"),
                ("margen","k_sigma_minutes"), ("limpieza_maquina","machine_margin_minutes")]}
        except (ValueError, KeyError, TypeError):
            pass
        if row := reales.get(cita["id"]):
            item["real"] = {k: minutos(row[v])-origen if row.get(v) else None for k,v in
                            [("llegada","llegada_real"),("inicio","inicio_real"),("fin","fin_real")]}
            item["real"]["estado"] = row.get("estado_final")
        citas.append(item)
    return dict(modo=modo, fecha=(agenda_dia.get("jornada") or {}).get("fecha"),
                apertura_min=0, cierre_min=minutos(cierre)-origen if apertura and cierre else None,
                reloj_apertura=apertura, cabinas=snapshot.get("cabins", []), citas=citas,
                pausas=[dict(inicio=minutos(b["inicio_hora"])-origen, fin=minutos(b["fin_hora"])-origen,
                            etiqueta=b["etiqueta"], cabina=b.get("cabina_id")) for b in snapshot.get("buffers", [])] if apertura else [],
                propuesta=propuesta, minuto_actual=minuto_actual, ocultar_nombres=ocultar_nombres)


def frase_del_dia(payload):
    citas = [c for c in payload["citas"] if c["estado"] != "cancelada"]
    if not citas:
        return "Hoy no hay citas todavía. Cuando agendes la primera, aparecerá en la maqueta."
    usos = sum(c["usa_maquina"] for c in citas)
    cantidad = "una cita" if len(citas) == 1 else f"{len(citas)} citas"
    laser = f"La máquina láser tiene {usos} uso{'s' if usos != 1 else ''} hoy." if usos else "Hoy no hay citas con la máquina láser."
    return f"Hoy tienes {cantidad}. {laser}"
