"""Consultas de historial y extracción de una jornada para exportaciones."""

from __future__ import annotations

import json
import sqlite3
from typing import Any


def list_jornadas(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    """Lista jornadas con indicadores de operación, evaluación y simulaciones."""
    rows = connection.execute(
        """
        SELECT
            j.id, j.fecha, j.estado, j.creada_en, j.cerrada_en,
            (SELECT COUNT(*) FROM citas c WHERE c.jornada_id = j.id) AS total_citas,
            (SELECT COUNT(*) FROM ejecuciones e JOIN citas c ON c.id = e.cita_id
                WHERE c.jornada_id = j.id AND e.estado_final = 'atendida') AS atendidas,
            (SELECT COUNT(*) FROM ejecuciones e JOIN citas c ON c.id = e.cita_id
                WHERE c.jornada_id = j.id AND e.estado_final = 'no_asistio') AS inasistencias,
            (SELECT COUNT(*) FROM ejecuciones e JOIN citas c ON c.id = e.cita_id
                WHERE c.jornada_id = j.id AND e.estado_final = 'cancelada_tolerancia')
                AS canceladas_tolerancia,
            v.z1, v.z2, v.z3, v.z_total, v.calculada_en AS evaluada_en,
            (SELECT COUNT(*) FROM corridas_simulacion s WHERE s.jornada_id = j.id)
                AS corridas_simulacion
        FROM jornadas AS j
        LEFT JOIN evaluaciones_jornada AS v ON v.jornada_id = j.id
        ORDER BY j.fecha DESC, j.id DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def get_jornada_bundle(
    connection: sqlite3.Connection, jornada_id: int
) -> dict[str, Any] | None:
    """Recupera datos históricos de una jornada respetando sus nombres congelados."""
    jornada_row = connection.execute(
        "SELECT * FROM jornadas WHERE id = ?", (jornada_id,)
    ).fetchone()
    if jornada_row is None:
        return None
    jornada = dict(jornada_row)
    try:
        snapshot = json.loads(jornada.get("snapshot_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        snapshot = {}
    if not isinstance(snapshot, dict):
        snapshot = {}
    jornada["snapshot"] = snapshot

    appointment_rows = connection.execute(
        """
        SELECT
            c.id AS cita_id, c.jornada_id, c.cliente_id, c.procedimiento_id,
            c.s_n, c.c_n, c.delta_reservado, c.estado AS cita_estado,
            c.origen, c.registro_decision, c.creada_en AS cita_creada_en,
            c.cancelada_en, cl.nombre AS cliente_nombre, cl.telefono AS cliente_telefono,
            e.llegada_real, e.inicio_real, e.fin_real, e.cabina_real,
            e.estado_final, e.notas AS notas_ejecucion, e.registrado_en,
            e.actualizado_en, cb.nombre AS cabina_actual_nombre
        FROM citas AS c
        JOIN clientes AS cl ON cl.id = c.cliente_id
        LEFT JOIN ejecuciones AS e ON e.cita_id = c.id
        LEFT JOIN cabinas AS cb ON cb.id = e.cabina_real
        WHERE c.jornada_id = ?
        ORDER BY c.s_n, c.c_n, c.id
        """,
        (jornada_id,),
    ).fetchall()

    procedures = {
        int(item["id"]): item for item in (snapshot.get("procedures") or [])
        if isinstance(item, dict) and item.get("id") is not None
    }
    cabins = {
        int(item["id"]): item for item in (snapshot.get("cabins") or [])
        if isinstance(item, dict) and item.get("id") is not None
    }
    parameters = snapshot.get("parameters") or {}
    opening = parameters.get("apertura")

    def minute_to_clock(offset: int | None) -> str | None:
        if offset is None or not opening:
            return None
        try:
            hour, minute = (int(part) for part in str(opening).split(":"))
            absolute = hour * 60 + minute + int(offset)
        except (TypeError, ValueError):
            return None
        if absolute < 0 or absolute >= 24 * 60:
            return None
        return f"{absolute // 60:02d}:{absolute % 60:02d}"

    appointments: list[dict[str, Any]] = []
    for raw_row in appointment_rows:
        item = dict(raw_row)
        procedure = procedures.get(int(item["procedimiento_id"]), {})
        cabin = cabins.get(int(item["c_n"]), {})
        item["procedimiento_nombre"] = procedure.get("nombre", f"Procedimiento #{item['procedimiento_id']}")
        item["categoria"] = procedure.get("categoria")
        item["requiere_maquina"] = procedure.get("requiere_maquina")
        item["cabina_nombre"] = cabin.get("nombre", f"Cabina {item['c_n']}")
        item["colaboradora"] = cabin.get("colaboradora")
        item["inicio_programado_hora"] = minute_to_clock(item.get("s_n"))
        item["duracion_real_minutos"] = None
        item["desfase_minutos"] = None
        item["espera_minutos"] = None
        if item.get("inicio_real") and item.get("fin_real"):
            try:
                start_hour, start_minute = (int(part) for part in item["inicio_real"].split(":"))
                finish_hour, finish_minute = (int(part) for part in item["fin_real"].split(":"))
                item["duracion_real_minutos"] = (finish_hour * 60 + finish_minute) - (
                    start_hour * 60 + start_minute
                )
            except (TypeError, ValueError):
                pass
        if item.get("llegada_real") and opening:
            try:
                arrival_hour, arrival_minute = (int(part) for part in item["llegada_real"].split(":"))
                opening_hour, opening_minute = (int(part) for part in opening.split(":"))
                arrival_offset = arrival_hour * 60 + arrival_minute - (
                    opening_hour * 60 + opening_minute
                )
                item["desfase_minutos"] = arrival_offset - int(item["s_n"])
                if item.get("inicio_real"):
                    start_hour, start_minute = (int(part) for part in item["inicio_real"].split(":"))
                    start_offset = start_hour * 60 + start_minute - (
                        opening_hour * 60 + opening_minute
                    )
                    item["espera_minutos"] = max(
                        0, start_offset - max(arrival_offset, int(item["s_n"]))
                    )
            except (TypeError, ValueError):
                pass
        appointments.append(item)

    evaluation_row = connection.execute(
        "SELECT * FROM evaluaciones_jornada WHERE jornada_id = ?", (jornada_id,)
    ).fetchone()
    evaluation: dict[str, Any] | None = None
    if evaluation_row is not None:
        evaluation = dict(evaluation_row)
        for column, key in (
            ("insumos_json", "inputs"),
            ("resultado_json", "result"),
            ("advertencias_json", "warnings"),
        ):
            try:
                evaluation[key] = json.loads(evaluation.pop(column))
            except (TypeError, json.JSONDecodeError):
                evaluation[key] = [] if key == "warnings" else {}

    simulation_rows = connection.execute(
        """
        SELECT * FROM corridas_simulacion
        WHERE jornada_id = ?
        ORDER BY creada_en DESC, id DESC
        """,
        (jornada_id,),
    ).fetchall()
    simulations: list[dict[str, Any]] = []
    for raw in simulation_rows:
        item = dict(raw)
        for column, key in (("resumen_json", "summary"), ("insumos_json", "inputs")):
            try:
                item[key] = json.loads(item.pop(column))
            except (TypeError, json.JSONDecodeError):
                item[key] = {}
        simulations.append(item)

    return {
        "jornada": jornada,
        "citas": appointments,
        "evaluacion": evaluation,
        "simulaciones": simulations,
    }
