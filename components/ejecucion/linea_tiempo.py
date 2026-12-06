"""Línea de tiempo de ejecución por cabina y máquina compartida."""

from __future__ import annotations

from typing import Any

import streamlit as st

from services.agenda_service import minute_offset_to_clock


_STATUS_LABELS = {
    "pendiente": "PENDIENTE",
    "registro_parcial": "REGISTRO PARCIAL",
    "atendida": "ATENDIDA",
    "no_asistio": "NO ASISTIÓ",
    "cancelada_tolerancia": "CANCELADA POR TOLERANCIA",
    "cancelada_previa": "CANCELADA PREVIAMENTE",
}


def render_execution_timeline(execution: dict[str, Any]) -> None:
    snapshot = execution["snapshot"]
    parameters = snapshot.get("parameters") or {}
    opening = parameters.get("apertura")
    if not opening:
        st.info("Define la hora de apertura en Configuración para visualizar la jornada.")
        return

    procedures = {
        int(item["id"]): item for item in snapshot.get("procedures", [])
    }
    cabins = {int(item["id"]): item for item in snapshot.get("cabins", [])}
    appointments = execution.get("appointments", [])
    buffers = snapshot.get("buffers", [])

    columns = st.columns(4, gap="small")
    for cabin_id, column in zip((1, 2, 3), columns[:3]):
        cabin = cabins.get(cabin_id, {"nombre": f"Cabina {cabin_id}"})
        with column:
            st.markdown(f"#### {cabin.get('nombre', f'Cabina {cabin_id}')}")
            if cabin.get("colaboradora"):
                st.caption(str(cabin["colaboradora"]))
            events: list[tuple[int, int, dict[str, Any]]] = []
            for buffer in buffers:
                if buffer.get("cabina_id") not in (None, cabin_id):
                    continue
                try:
                    start = _clock_offset(buffer["inicio_hora"], opening)
                    end = _clock_offset(buffer["fin_hora"], opening)
                except (KeyError, TypeError, ValueError):
                    continue
                events.append((start, 0, {"kind": "buffer", "buffer": buffer, "end": end}))
            for item in appointments:
                if int(item["c_n"]) == cabin_id:
                    events.append((int(item["s_n"]), 1, {"kind": "appointment", "item": item}))
            events.sort(key=lambda value: (value[0], value[1]))
            if not events:
                st.caption("Sin bloques registrados.")
            for start, _priority, event in events:
                with st.container(border=True):
                    if event["kind"] == "buffer":
                        buffer = event["buffer"]
                        st.markdown(f"**{buffer['inicio_hora']} – {buffer['fin_hora']}**")
                        st.write(f"▧ {buffer['etiqueta']}")
                        st.caption("PAUSA")
                        continue
                    item = event["item"]
                    procedure = procedures.get(int(item["procedimiento_id"]), {})
                    planned_start = minute_offset_to_clock(int(item["s_n"]), opening)
                    planned_end = minute_offset_to_clock(
                        int(item["s_n"]) + int(item["delta_reservado"]), opening
                    )
                    st.markdown(f"**{planned_start} – {planned_end}**")
                    st.write(f"{item['cliente_nombre']} · {procedure.get('nombre', 'Procedimiento')}")
                    st.caption(
                        f"Cita #{item['numero_dia']} · {_STATUS_LABELS.get(item['estado_visual'], item['estado_visual'])}"
                    )
                    if item.get("inicio_real") or item.get("fin_real"):
                        st.write(
                            f"Real: {item.get('inicio_real') or '—'} – {item.get('fin_real') or '—'}"
                        )
                    if item.get("llegada_real"):
                        st.caption(f"Llegada: {item['llegada_real']}")

    with columns[3]:
        st.markdown("#### Máquina láser")
        st.caption("Recurso compartido")
        machine_items = [
            item for item in appointments
            if bool(procedures.get(int(item["procedimiento_id"]), {}).get("requiere_maquina", 0))
        ]
        machine_items.sort(key=lambda item: (int(item["s_n"]), int(item["cita_id"])))
        if not machine_items:
            st.caption("Sin usos programados.")
        for item in machine_items:
            procedure = procedures.get(int(item["procedimiento_id"]), {})
            start = minute_offset_to_clock(int(item["s_n"]), opening)
            end = minute_offset_to_clock(
                int(item["s_n"]) + int(item["delta_reservado"]), opening
            )
            with st.container(border=True):
                st.markdown(f"**{start} – {end}**")
                st.write(f"Cita #{item['numero_dia']} · {item['cliente_nombre']}")
                st.caption(_STATUS_LABELS.get(item["estado_visual"], item["estado_visual"]))
                if item.get("inicio_real") or item.get("fin_real"):
                    st.write(
                        f"Uso real: {item.get('inicio_real') or '—'} – {item.get('fin_real') or '—'}"
                    )


def _clock_offset(value: str, opening: str) -> int:
    start = int(value[:2]) * 60 + int(value[3:])
    base = int(opening[:2]) * 60 + int(opening[3:])
    return start - base
