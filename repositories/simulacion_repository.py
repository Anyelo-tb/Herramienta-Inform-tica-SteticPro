"""Persistencia resumida de corridas de simulación por jornada."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any


def create_simulation_run(
    connection: sqlite3.Connection,
    *,
    jornada_id: int,
    seed: int,
    requested_replicas: int,
    completed_replicas: int,
    incomplete_replicas: int,
    summary: dict[str, Any],
    inputs: dict[str, Any],
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO corridas_simulacion (
            jornada_id, seed, n_replicas, replicas_completas,
            replicas_incompletas, resumen_json, insumos_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            jornada_id,
            str(seed),
            requested_replicas,
            completed_replicas,
            incomplete_replicas,
            json.dumps(summary, ensure_ascii=False, sort_keys=True),
            json.dumps(inputs, ensure_ascii=False, sort_keys=True),
        ),
    )
    return int(cursor.lastrowid)


def _decode_row(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    item["seed"] = int(item["seed"])
    item["summary"] = json.loads(item.pop("resumen_json"))
    item["inputs"] = json.loads(item.pop("insumos_json"))
    return item


def list_runs_for_day(connection: sqlite3.Connection, day: date) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT s.*
        FROM corridas_simulacion AS s
        JOIN jornadas AS j ON j.id = s.jornada_id
        WHERE j.fecha = ?
        ORDER BY s.creada_en DESC, s.id DESC
        """,
        (day.isoformat(),),
    ).fetchall()
    return [_decode_row(row) for row in rows]


def get_run(connection: sqlite3.Connection, simulation_id: int) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM corridas_simulacion WHERE id = ?", (simulation_id,)
    ).fetchone()
    return _decode_row(row) if row is not None else None
