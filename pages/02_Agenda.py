"""Pantalla de Agenda: recomendación, alternativas, confirmación y cancelación."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import streamlit as st
from components.ui import configure_page, render_page_header
from components.lenguaje import termino, pendiente

from components.agenda.linea_tiempo import render_agenda_timeline
from database.connection import initialize_database
from database.seed import seed_initial_data
from services.agenda_service import (
    AgendaValidationError,
    confirm_appointment,
    get_day_agenda,
    get_procedure_readiness,
    minute_offset_to_clock,
    plan_appointment,
    suggest_next_available,
)


configure_page("Agenda")
initialize_database()
seed_initial_data()


def _clock_range(slot, opening: str) -> str:
    start = minute_offset_to_clock(slot.start_minute, opening)
    end = minute_offset_to_clock(slot.end_minute, opening)
    return f"{start} – {end} · Cabina {slot.cabin_id}"


def _format_candidate(slot, opening: str) -> str:
    return (
        f"{_clock_range(slot, opening)} · sobrante del hueco: "
        f"{slot.gap_slack_minutes} min"
    )


def _show_block_breakdown(block) -> None:
    st.write(f"{block.rho_minutes:g} min de alistamiento + {block.mu_minutes:g} de servicio + "
             f"{block.k_sigma_minutes:g} de margen + {block.machine_margin_minutes:g} de limpieza. "
             f"Tiempo reservado: {block.reserved_minutes} min.")
    with st.expander("Detalle técnico"):
        st.write(f"Δ = {block.raw_minutes:g} min antes de ajustar al intervalo entre inicios.")


render_page_header("Agenda")
st.caption("Elige el tratamiento y te sugerimos el mejor momento.")
today_in_bogota = datetime.now(ZoneInfo("America/Bogota")).date()
selected_day = st.date_input(
    "Fecha de la agenda",
    value=today_in_bogota,
    format="DD/MM/YYYY",
    key="agenda_selected_day",
)

try:
    day_agenda = get_day_agenda(selected_day)
except (AgendaValidationError, ValueError) as exc:
    st.error(f"No se pudo cargar la agenda: {exc}")
    st.stop()

snapshot = day_agenda["snapshot"]
parameters = snapshot.get("parameters") or {}
procedures = [item for item in snapshot.get("procedures", []) if bool(item.get("activo", 0))]
procedure_by_id = {int(item["id"]): item for item in procedures}

if day_agenda["uses_snapshot"]:
    st.info(
        "Esta jornada utiliza los ajustes guardados al confirmar su primera cita. "
        "Los cambios posteriores en Configuración no modifican esta agenda."
    )
if day_agenda.get("jornada"):
    state_label = {
        "abierta": "Abierta",
        "en_ejecucion": "En ejecución",
        "cerrada": "Cerrada",
    }.get(day_agenda["jornada"]["estado"], day_agenda["jornada"]["estado"])
    st.caption(f"Jornada {selected_day.strftime('%d/%m/%Y')} · Estado: {state_label}")

preview_candidate = None
preview_procedure = None

pending = st.session_state.get("agenda_pending_search")
if pending and pending.get("day") != selected_day.isoformat():
    st.session_state.pop("agenda_pending_search", None)
    st.session_state.pop("agenda_suggestions", None)
    pending = None

formulario, vista = st.columns([2, 3], gap="large")
with formulario.expander("Agendar una cita", expanded=True):
    if not procedures:
        st.warning("No hay procedimientos activos en la configuración de esta jornada.")
        st.page_link("pages/01_Configuracion.py", label="Ir a Configuración", icon=":material/tune:")
    else:
        procedure_id = st.selectbox(
            "Procedimiento",
            options=[int(item["id"]) for item in procedures],
            format_func=lambda item_id: (
                f"{procedure_by_id[item_id]['nombre']} · "
                f"{procedure_by_id[item_id]['categoria']}"
            ),
            key="agenda_procedure_id",
        )
        ready, blockers = get_procedure_readiness(selected_day, procedure_id)
        if not ready:
            st.error("No se puede agendar hasta completar la configuración necesaria.")
            for blocker in blockers:
                st.markdown(f"- {pendiente(blocker)}")
            st.page_link("pages/01_Configuracion.py", label="Completar configuración", icon=":material/tune:")

        first, second = st.columns(2)
        with first:
            customer_name = st.text_input("Nombre del cliente *", key="agenda_customer_name")
            preferred_start = st.text_input(
                "Desde (opcional, HH:mm)", placeholder="Ej. 09:00", key="agenda_preferred_start"
            )
        with second:
            customer_phone = st.text_input(
                "Teléfono (opcional)", key="agenda_customer_phone"
            )
            preferred_end = st.text_input(
                "Hasta (opcional, HH:mm)", placeholder="Ej. 12:00", key="agenda_preferred_end"
            )
        alternatives_to_show = st.number_input(
            "Número de alternativas adicionales",
            min_value=0,
            max_value=20,
            value=3,
            step=1,
            help="Se muestran después del bloque recomendado. Solo se ofrecen bloques factibles.",
            key="agenda_alternatives_count",
        )
        search_clicked = st.button(
            "Buscar horarios disponibles",
            type="primary",
            disabled=not ready,
            use_container_width=True,
        )
        if search_clicked:
            if not customer_name.strip():
                st.error("Escribe el nombre del cliente antes de buscar horarios.")
            else:
                try:
                    plan = plan_appointment(
                        selected_day,
                        procedure_id,
                        preferred_start=preferred_start or None,
                        preferred_end=preferred_end or None,
                    )
                    revision = int(st.session_state.get("agenda_search_revision", 0)) + 1
                    st.session_state["agenda_search_revision"] = revision
                    st.session_state["agenda_pending_search"] = {
                        "revision": revision,
                        "day": selected_day.isoformat(),
                        "customer_name": customer_name.strip(),
                        "customer_phone": customer_phone.strip(),
                        "procedure_id": procedure_id,
                        "preferred_start": preferred_start or None,
                        "preferred_end": preferred_end or None,
                        "alternatives_to_show": int(alternatives_to_show),
                        "result": plan["result"],
                        "opening": plan["opening"],
                    }
                    st.session_state.pop("agenda_suggestions", None)
                    st.rerun()
                except (AgendaValidationError, ValueError) as exc:
                    st.error(str(exc))

pending = st.session_state.get("agenda_pending_search")
if pending and pending.get("day") == selected_day.isoformat():
    result = pending["result"]
    opening = pending["opening"]
    st.divider()
    st.subheader("Tu propuesta")
    if result.recommendation is None:
        st.warning("Sin disponibilidad para la fecha y ventana solicitadas.")
        st.caption(
            f"Se evaluaron {result.feasible_slots_count} combinaciones de cabina y horario. "
            "No se ha creado ninguna cita."
        )
        days_text = st.text_input(
            "Días hacia adelante para buscar disponibilidad",
            placeholder="Escribe un número de días",
            key="agenda_days_to_search",
        )
        if st.button("Buscar próximos días disponibles", key="agenda_next_days_button"):
            try:
                if not days_text.strip():
                    raise AgendaValidationError("Indica cuántos días futuros deseas consultar.")
                if not days_text.strip().isdigit():
                    raise AgendaValidationError("Los días de búsqueda deben ser un entero positivo.")
                days_to_search = int(days_text)
                suggestions = suggest_next_available(
                    selected_day,
                    int(pending["procedure_id"]),
                    days_to_search,
                    preferred_start=pending["preferred_start"],
                    preferred_end=pending["preferred_end"],
                )
                st.session_state["agenda_suggestions"] = suggestions
            except (ValueError, AgendaValidationError) as exc:
                st.error(str(exc))
        suggestions = st.session_state.get("agenda_suggestions", [])
        if suggestions:
            st.markdown("**Fechas con disponibilidad encontrada**")
            for suggestion in suggestions:
                candidate = suggestion["result"].recommendation
                st.write(
                    f"{suggestion['fecha'].strftime('%d/%m/%Y')} · "
                    f"{_format_candidate(candidate, suggestion['opening'])}"
                )
        elif "agenda_suggestions" in st.session_state:
            st.info("No se encontraron fechas disponibles en el horizonte consultado.")
    else:
        recommendation = result.recommendation
        st.success("Horario sugerido")
        st.markdown(
            f"### {_clock_range(recommendation, opening)}"
        )
        with st.expander("Por qué se sugirió este horario"):
            st.write(
                f"Regla aplicada: **{result.decision_rule or 'Best-Fit / Least-Loaded'}**. "
                f"Sobrante del hueco: **{recommendation.gap_slack_minutes} minutos**. "
                f"Carga reservada de la cabina: **{recommendation.cabin_load_minutes} minutos**."
            )
        _show_block_breakdown(result.block)
        st.caption(
            f"Revisamos {result.feasible_slots_count} combinaciones factibles. "
            "Las alternativas tienen horas de inicio distintas."
        )

        shown_options = list(
            result.options[: 1 + pending["alternatives_to_show"]]
        )
        if len(shown_options) > 1:
            st.markdown("**Otras franjas factibles (no recomendadas)**")
            alternative_columns = st.columns(min(3, len(shown_options) - 1))
            for alternative_index, alternative in enumerate(shown_options[1:], start=1):
                with alternative_columns[(alternative_index - 1) % len(alternative_columns)]:
                    st.markdown(
                        f"**Alternativa {alternative_index}**\n\n"
                        f"{_format_candidate(alternative, opening)}"
                    )

        revision = pending.get("revision", 0)
        event = st.session_state.get(f"agenda-{selected_day}") or {}
        if (event.get("evento") == "alternativa" and event.get("revision") == revision
                and 0 <= event["indice"] < len(shown_options)
                and event != st.session_state.get("ultima_alternativa")):
            st.session_state[f"agenda_selected_candidate_index_{revision}"] = event["indice"]
            st.session_state["ultima_alternativa"] = event
        selected_index = st.selectbox(
            "Bloque que deseas confirmar",
            options=list(range(len(shown_options))),
            format_func=lambda index: (
                ("RECOMENDADO · " if index == 0 else f"ALTERNATIVA {index} · ")
                + _format_candidate(shown_options[index], opening)
            ),
            key=f"agenda_selected_candidate_index_{pending.get('revision', 0)}",
        )
        chosen = shown_options[selected_index]
        preview_candidate = chosen
        preview_procedure = procedure_by_id.get(int(pending["procedure_id"]))
        st.info(
            f"Vista previa: **{_clock_range(chosen, opening)}**. "
            "La confirmación volverá a validar que el bloque siga disponible."
        )
        confirm_clicked = st.button(
            "Confirmar cita",
            type="primary",
            use_container_width=True,
            key="agenda_confirm_appointment",
        )
        if confirm_clicked:
            try:
                appointment_id = confirm_appointment(
                    selected_day,
                    customer_name=pending["customer_name"],
                    customer_phone=pending["customer_phone"],
                    procedure_id=int(pending["procedure_id"]),
                    selected_start_minute=chosen.start_minute,
                    selected_cabin_id=chosen.cabin_id,
                    preferred_start=pending["preferred_start"],
                    preferred_end=pending["preferred_end"],
                )
                st.session_state.pop("agenda_pending_search", None)
                st.session_state.pop("agenda_suggestions", None)
                st.session_state["agenda_flash_message"] = (
                    f"Cita #{appointment_id} confirmada correctamente."
                )
                st.rerun()
            except (AgendaValidationError, ValueError) as exc:
                st.error(str(exc))

flash_message = st.session_state.pop("agenda_flash_message", None)
if flash_message:
    st.success(flash_message)

st.divider()
st.subheader(f"Agenda del día · {selected_day.strftime('%d/%m/%Y')}")
if not day_agenda.get("appointments"):
    st.info("Todavía no hay citas registradas para esta fecha.")
else:
    confirmed_count = sum(item["estado"] == "confirmada" for item in day_agenda["appointments"])
    cancelled_count = sum(item["estado"] == "cancelada" for item in day_agenda["appointments"])
    metrics = st.columns(2)
    metrics[0].metric("Citas confirmadas", confirmed_count)
    metrics[1].metric("Citas canceladas", cancelled_count)
with vista:
    render_agenda_timeline(
        requested_day=selected_day,
        agenda=day_agenda,
        opciones=shown_options if preview_candidate else (),
        revision=revision if preview_candidate else None,
        preview_candidate=preview_candidate,
        preview_procedure=preview_procedure,
    )
