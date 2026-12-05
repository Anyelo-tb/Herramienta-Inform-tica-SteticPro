"""Persistencia de comparaciones deterministas, independiente de corridas antiguas."""
import json


def guardar(connection, jornada_id, resultado, insumos):
    cursor = connection.execute(
        "INSERT INTO comparaciones_politicas (jornada_id, resultado_json, insumos_json) VALUES (?, ?, ?)",
        (jornada_id, json.dumps(resultado, ensure_ascii=False), json.dumps(insumos, ensure_ascii=False)),
    )
    return cursor.lastrowid


def listar(connection, day):
    rows = connection.execute(
        "SELECT p.* FROM comparaciones_politicas p JOIN jornadas j ON j.id=p.jornada_id "
        "WHERE j.fecha=? ORDER BY p.id DESC", (day.isoformat(),)
    ).fetchall()
    return [dict(id=r['id'], creada_en=r['creada_en'], resultado=json.loads(r['resultado_json'])) for r in rows]
