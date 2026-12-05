"""Vista de la agenda por cabina y recurso compartido."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import streamlit as st

from services.agenda_service import cancel_appointment, minute_offset_to_clock


def _procedure_map(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(item["id"]): item for item in snapshot.get("procedures", [])}


def _cabin_map(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(item["id"]): item for item in snapshot.get("cabins", [])}


def _appointment_event(
    appointment: dict[str, Any],
    procedures: dict[int, dict[str, Any]],
    opening: str,
) -> dict[str, Any]:
    procedure = procedures.get(int(appointment["procedimiento_id"]), {})
    start = int(appointment["s_n"])
    end = start + int(appointment["delta_reservado"])
    return {
        "kind": "appointment",
        "start": start,
        "end": end,
        "appointment": appointment,
        "procedure": procedure,
        "start_clock": minute_offset_to_clock(start, opening),
        "end_clock": minute_offset_to_clock(end, opening),
    }


def _render_appointment_card(
    event: dict[str, Any], *, allow_cancel: bool, requested_day: date
) -> None:
    appointment = event["appointment"]
    procedure = event["procedure"]
    state = appointment["estado"]
    label = "CANCELADA · no ocupa recursos" if state == "cancelada" else "CONFIRMADA"
    with st.container(border=True):
        st.markdown(f"**{event['start_clock']} – {event['end_clock']}**")
        st.write(f"{appointment['cliente_nombre']} · {procedure.get('nombre', 'Procedimiento histórico')}")
        st.caption(
            f"{label} · Cita #{appointment['id']} · Origen: {appointment['origen']}"
        )
        if allow_cancel and state == "confirmada":
            with st.expander("Acciones y trazabilidad"):
                st.warning("La cancelación libera el horario y no se puede deshacer desde Agenda.")
                if st.button(
                    "Confirmar cancelación",
                    key=f"cancel_appointment_{appointment['id']}",
                    type="secondary",
                ):
                    try:
                        cancel_appointment(int(appointment["id"]))
                        st.session_state["agenda_flash_message"] = (
                            f"La cita #{appointment['id']} fue cancelada y su bloque quedó disponible."
                        )
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                try:
                    decision = json.loads(appointment["registro_decision"])
                    st.markdown("**Registro de decisión**")
                    st.json(decision, expanded=False)
                except (TypeError, json.JSONDecodeError):
                    st.caption("No hay un registro de decisión legible.")


def _render_buffer_card(buffer: dict[str, Any]) -> None:
    with st.container(border=True):
        st.markdown(
            f"**{buffer['inicio_hora']} – {buffer['fin_hora']}**"
        )
        st.write(f"▧ {buffer['etiqueta']}")
        st.caption("BLOQUE BUFFER · No asignable")


def _render_preview_card(candidate: Any, opening: str) -> None:
    start = minute_offset_to_clock(candidate.start_minute, opening)
    end = minute_offset_to_clock(candidate.end_minute, opening)
    with st.container(border=True):
        st.success("VISTA PREVIA · Aún no confirmada")
        st.markdown(f"**{start} – {end}**")
        st.write(f"Cabina {candidate.cabin_id}")


def render_agenda_timeline(
    *,
    requested_day: date,
    agenda: dict[str, Any],
    preview_candidate: Any | None = None,
    preview_procedure: dict[str, Any] | None = None,
) -> None:
    """Dibuja tres calendarios de cabina y el calendario global de láser."""
    snapshot = agenda["snapshot"]
    parameters = snapshot.get("parameters") or {}
    opening = parameters.get("apertura")
    if not opening:
        st.info("Define la hora de apertura en Configuración para visualizar la línea de tiempo.")
        return

    procedures = _procedure_map(snapshot)
    cabins = _cabin_map(snapshot)
    buffers = snapshot.get("buffers", [])
    appointments = agenda.get("appointments", [])
    buffers_by_cabin: dict[int, list[dict[str, Any]]] = {
        cabin_id: list(buffers) for cabin_id in (1, 2, 3)
    }

    cabin_columns = st.columns(4, gap="small")
    for cabin_id, column in zip((1, 2, 3), cabin_columns[:3]):
        cabin = cabins.get(cabin_id, {"nombre": f"Cabina {cabin_id}", "colaboradora": None})
        with column:
            st.markdown(f"#### {cabin.get('nombre', f'Cabina {cabin_id}')}")
            if cabin.get("colaboradora"):
                st.caption(str(cabin["colaboradora"]))
            events: list[tuple[int, int, dict[str, Any]]] = []
            for buffer in buffers_by_cabin[cabin_id]:
                try:
                    start = (
                        int(buffer["inicio_hora"].split(":")[0]) * 60
                        + int(buffer["inicio_hora"].split(":")[1])
                        - int(opening.split(":")[0]) * 60
                        - int(opening.split(":")[1])
                    )
                    end = (
                        int(buffer["fin_hora"].split(":")[0]) * 60
                        + int(buffer["fin_hora"].split(":")[1])
                        - int(opening.split(":")[0]) * 60
                        - int(opening.split(":")[1])
                    )
                    events.append((start, 0, {"kind": "buffer", **buffer}))
                except (KeyError, TypeError, ValueError):
                    continue
            for appointment in appointments:
                if int(appointment["c_n"]) == cabin_id:
                    event = _appointment_event(appointment, procedures, opening)
                    events.append((event["start"], 1, event))
            if preview_candidate is not None and preview_candidate.cabin_id == cabin_id:
                preview_event = {
                    "kind": "preview",
                    "start": preview_candidate.start_minute,
                    "end": preview_candidate.end_minute,
                    "candidate": preview_candidate,
                }
                events.append((preview_event["start"], 2, preview_event))
            events.sort(key=lambda item: (item[0], item[1]))
            if not events:
                st.caption("Sin bloques programados.")
            for _start, _priority, event in events:
                if event["kind"] == "buffer":
                    _render_buffer_card(event)
                elif event["kind"] == "preview":
                    _render_preview_card(event["candidate"], opening)
                else:
                    _render_appointment_card(
                        event, allow_cancel=True, requested_day=requested_day
                    )

    with cabin_columns[3]:
        st.markdown("#### Máquina láser")
        st.caption("Recurso compartido")
        machine_events: list[dict[str, Any]] = []
        for appointment in appointments:
            procedure = procedures.get(int(appointment["procedimiento_id"]), {})
            if bool(procedure.get("requiere_maquina", 0)):
                machine_events.append(_appointment_event(appointment, procedures, opening))
        machine_events.sort(key=lambda item: item["start"])
        preview_uses_machine = bool((preview_procedure or {}).get("requiere_maquina", 0))
        if preview_candidate is not None and preview_uses_machine:
            machine_events.append({
                "kind": "preview",
                "start": preview_candidate.start_minute,
                "end": preview_candidate.end_minute,
                "candidate": preview_candidate,
            })
            machine_events.sort(key=lambda item: item["start"])
        if not machine_events:
            st.caption("Sin usos programados.")
        for event in machine_events:
            if event.get("kind") == "preview":
                _render_preview_card(event["candidate"], opening)
                continue
            appointment = event["appointment"]
            state = appointment["estado"]
            label = "CANCELADA · máquina liberada" if state == "cancelada" else "USO DE MÁQUINA"
            with st.container(border=True):
                st.markdown(f"**{event['start_clock']} – {event['end_clock']}**")
                st.write(f"Cita #{appointment['id']} · {appointment['cliente_nombre']}")
                st.caption(label)
