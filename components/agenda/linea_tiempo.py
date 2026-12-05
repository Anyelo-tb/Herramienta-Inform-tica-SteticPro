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
    label = "Cancelada · el espacio quedó libre" if state == "cancelada" else "Agendada"
    with st.container(border=True):
        st.markdown(f"**{event['start_clock']} – {event['end_clock']}**")
        st.write(f"{appointment['cliente_nombre']} · {procedure.get('nombre', 'Procedimiento histórico')}")
        st.caption(
            f"{label} · Cita #{appointment['id']} · Origen: {appointment['origen']}"
        )
        if allow_cancel and state == "confirmada":
            with st.expander("Opciones de la cita"):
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
                    st.markdown("**Detalle técnico**")
                    st.json(decision, expanded=False)
                except (TypeError, json.JSONDecodeError):
                    st.caption("No hay un registro de decisión legible.")


def render_agenda_timeline(
    *,
    requested_day: date,
    agenda: dict[str, Any],
    opciones=(),
    revision=None,
    preview_candidate: Any | None = None,
    preview_procedure: dict[str, Any] | None = None,
) -> None:
    """Dibuja tres calendarios de cabina y el calendario global de láser."""
    from components.maqueta import mostrar_centro
    from components.agenda.rejilla import render_rejilla

    propuesta = None
    if preview_candidate:
        propuesta = dict(cabina=preview_candidate.cabin_id, inicio=preview_candidate.start_minute,
                         fin=preview_candidate.end_minute, usa_maquina=bool((preview_procedure or {}).get("requiere_maquina")))
        propuesta["revision"] = revision
        propuesta["alternativas"] = [dict(indice=i, cabina=x.cabin_id, inicio=x.start_minute, fin=x.end_minute)
                                     for i,x in enumerate(opciones) if x != preview_candidate]
    p, event = mostrar_centro(requested_day, "agenda", agenda=agenda, propuesta=propuesta)
    render_rejilla(p)
    citas = agenda["appointments"]
    if event and event.get("evento") == "cabina":
        citas = [c for c in citas if c["c_n"] == event["cabina_id"]]
    if citas:
        st.subheader("Opciones de las citas")
        for cita in citas:
            numero = int(cita["id"])
            st.html(f'<span id="cita-{numero}"></span>')
            with st.expander(f"Cita #{numero} · {cita['cliente_nombre']}", expanded=(event or {}).get("cita_id")==numero):
                _render_appointment_card(_appointment_event(cita, _procedure_map(agenda["snapshot"]), p["reloj_apertura"]),
                                         allow_cancel=True, requested_day=requested_day)
