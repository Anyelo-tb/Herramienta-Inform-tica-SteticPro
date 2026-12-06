"""Gráfico compacto de bloques programados frente a servicios reales."""

from __future__ import annotations

from typing import Any

import streamlit as st


def _clock_label(opening: str, relative_minute: float) -> str:
    opening_minute = int(opening[:2]) * 60 + int(opening[3:])
    absolute = int(round(opening_minute + relative_minute))
    hour, minute = divmod(absolute, 60)
    return f"{hour:02d}:{minute:02d}"


def render_comparison_timeline(inputs: dict[str, Any], result: dict[str, Any]) -> None:
    """Muestra dos filas por cabina: bloque reservado y servicio efectivamente atendido."""
    metadata = {
        int(item["appointment_id"]): item
        for item in inputs.get("appointment_metadata", [])
    }
    numbers = {key: index for index, key in enumerate(sorted(metadata), 1)}
    opening = str(inputs["apertura"])
    rows: list[dict[str, Any]] = []
    y_order: list[str] = []

    for cabin_id in (1, 2, 3):
        for suffix in ("Programado", "Real"):
            y_order.append(f"Cabina {cabin_id} · {suffix}")

    opening_minute = int(opening[:2]) * 60 + int(opening[3:])
    for pause in inputs.get("pauses", []):
        start_clock, end_clock = pause["inicio_hora"], pause["fin_hora"]
        start = int(start_clock[:2]) * 60 + int(start_clock[3:]) - opening_minute
        end = int(end_clock[:2]) * 60 + int(end_clock[3:]) - opening_minute
        for cabin_id in (1, 2, 3):
            if pause.get("cabina_id") in (None, cabin_id):
                rows.append({
                    "fila": f"Cabina {cabin_id} · Programado", "tipo": "Pausa planificada",
                    "inicio": start, "fin": end, "inicio_hora": start_clock, "fin_hora": end_clock,
                    "cita": pause["etiqueta"], "estado": "No asignable",
                })

    for appointment in inputs.get("appointments", []):
        appointment_id = int(appointment["appointment_id"])
        cabin_id = int(appointment["cabin_id"])
        metadata_item = metadata.get(appointment_id, {})
        title = (
            f"Cita #{numbers[appointment_id]} · {metadata_item.get('client_name') or 'Cliente'} · "
            f"{metadata_item.get('procedure_name') or 'Procedimiento'}"
        )
        start = float(appointment["scheduled_start_minute"])
        reserved = float(metadata_item.get("reserved_minutes") or 0)
        if reserved > 0:
            end = start + reserved
            rows.append(
                {
                    "fila": f"Cabina {cabin_id} · Programado",
                    "tipo": "Bloque reservado",
                    "inicio": start,
                    "fin": end,
                    "inicio_hora": _clock_label(opening, start),
                    "fin_hora": _clock_label(opening, end),
                    "cita": title,
                    "estado": appointment["final_status"],
                }
            )

        if appointment["final_status"] == "atendida":
            actual_start = float(appointment["service_start_minute"])
            actual_finish = float(appointment["service_finish_minute"])
            rows.append(
                {
                    "fila": f"Cabina {cabin_id} · Real",
                    "tipo": "Servicio real",
                    "inicio": actual_start,
                    "fin": actual_finish,
                    "inicio_hora": _clock_label(opening, actual_start),
                    "fin_hora": _clock_label(opening, actual_finish),
                    "cita": title,
                    "estado": appointment["final_status"],
                }
            )

    if not rows:
        st.info("No hay bloques de citas para representar en la línea de tiempo.")
        return

    chart_spec = {
        "width": "container",
        "height": {"step": 42},
        "mark": {"type": "bar", "cornerRadius": 3},
        "encoding": {
            "y": {
                "field": "fila",
                "type": "ordinal",
                "sort": y_order,
                "axis": {"title": None, "labelLimit": 220},
            },
            "x": {
                "field": "inicio",
                "type": "quantitative",
                "scale": {"domain": [0, inputs["horizon_minutes"]]},
                "axis": {"title": "Minutos desde la apertura", "grid": True},
            },
            "x2": {"field": "fin"},
            "color": {"field": "tipo", "type": "nominal", "legend": {"title": "Intervalo"},
                      "scale": {"domain": ["Bloque reservado", "Servicio real", "Pausa planificada"], "range": ["#1a4be0", "#26766b", "#68768d"]}},
            "tooltip": [
                {"field": "cita", "type": "nominal", "title": "Cita"},
                {"field": "tipo", "type": "nominal", "title": "Tipo"},
                {"field": "inicio_hora", "type": "nominal", "title": "Inicio"},
                {"field": "fin_hora", "type": "nominal", "title": "Fin"},
                {"field": "estado", "type": "nominal", "title": "Estado"},
            ],
        },
    }
    st.vega_lite_chart(rows, chart_spec, use_container_width=True)
    st.caption(
        "Cada cabina tiene una fila para el bloque reservado y otra para la atención real. "
        "Las citas no atendidas conservan su bloque programado, sin intervalo real."
        " Las pausas aparecen en la fila programada de las cabinas afectadas."
    )
