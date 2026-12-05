"""Persistencia de evaluaciones reproducibles de jornadas cerradas."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any


def upsert_evaluation(
    connection: sqlite3.Connection,
    *,
    jornada_id: int,
    payload: dict[str, Any],
) -> None:
    """Guarda el resultado y los insumos exactos usados en el cálculo."""
    result = payload["result"]
    weights = payload["weights"]
    connection.execute(
        """
        INSERT INTO evaluaciones_jornada (
            jornada_id, z1, z2, z3, z_total, w1, w2, w3,
            fuente_pesos, insumos_json, resultado_json, advertencias_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(jornada_id) DO UPDATE SET
            z1 = excluded.z1,
            z2 = excluded.z2,
            z3 = excluded.z3,
            z_total = excluded.z_total,
            w1 = excluded.w1,
            w2 = excluded.w2,
            w3 = excluded.w3,
            fuente_pesos = excluded.fuente_pesos,
            insumos_json = excluded.insumos_json,
            resultado_json = excluded.resultado_json,
            advertencias_json = excluded.advertencias_json,
            calculada_en = CURRENT_TIMESTAMP
        """,
        (
            jornada_id,
            result["z1_waiting_minutes"],
            result["z2_overtime_minutes"],
            result["z3_idle_minutes"],
            result["z_total"],
            weights["w1"],
            weights["w2"],
            weights["w3"],
            payload["weight_source"],
            json.dumps(payload["inputs"], ensure_ascii=False, sort_keys=True),
            json.dumps(result, ensure_ascii=False, sort_keys=True),
            json.dumps(payload["warnings"], ensure_ascii=False),
        ),
    )


def get_evaluation_by_jornada_id(
    connection: sqlite3.Connection, jornada_id: int
) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM evaluaciones_jornada WHERE jornada_id = ?", (jornada_id,)
    ).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["inputs"] = json.loads(item.pop("insumos_json"))
    item["result"] = json.loads(item.pop("resultado_json"))
    item["warnings"] = json.loads(item.pop("advertencias_json"))
    return item


def get_closed_jornadas(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT
            j.id, j.fecha, j.estado, j.cerrada_en,
            e.id AS evaluacion_id, e.z1, e.z2, e.z3, e.z_total,
            e.calculada_en
        FROM jornadas AS j
        LEFT JOIN evaluaciones_jornada AS e ON e.jornada_id = j.id
        WHERE j.estado = 'cerrada'
        ORDER BY j.fecha DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def delete_evaluation(connection: sqlite3.Connection, jornada_id: int) -> None:
    """Invalida el resultado vigente cuando una jornada se reabre."""
    connection.execute(
        "DELETE FROM evaluaciones_jornada WHERE jornada_id = ?", (jornada_id,)
    )


def latest_global_weights(connection: sqlite3.Connection) -> dict[str, float | None]:
    row = connection.execute(
        "SELECT w1, w2, w3 FROM parametros ORDER BY version DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return {"w1": None, "w2": None, "w3": None}
    return {key: row[key] for key in ("w1", "w2", "w3")}
