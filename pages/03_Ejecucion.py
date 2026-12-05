"""Registro de ejecución real y cierre de jornada."""

from __future__ import annotations

from datetime import datetime
from math import ceil
from zoneinfo import ZoneInfo

import streamlit as st
from components.navigation import configure_page, render_page_header
from components.lenguaje import termino, pendiente

from database.connection import initialize_database
from database.seed import seed_initial_data
from services.ejecucion_service import (
    ExecutionValidationError,
    close_jornada,
    get_day_execution,
    mark_no_show,
    mark_tolerance_cancellation,
    record_current_event,
    reopen_jornada,
    save_execution_times,
)
from services.validation import clock_to_minutes


configure_page("Jornada de hoy")
initialize_database()
seed_initial_data()


def _now_clock() -> str:
    return datetime.now(ZoneInfo("America/Bogota")).strftime("%H:%M")


def _status_label(status: str | None, visual: str | None = None) -> str:
    value = visual or status or "pendiente"
    return {
        "pendiente": "Pendiente de registro",
        "registro_parcial": "Registro parcial",
        "atendida": "Atendida",
        "no_asistio": "No asistió",
        "cancelada_tolerancia": "Cancelada por tolerancia",
        "cancelada_previa": "Cancelada previamente desde Agenda",
    }.get(value, str(value))


def _sync_time_widgets(day: object, appointment_id: int) -> None:
    refreshed = get_day_execution(day)
    record = next(
        item for item in refreshed["appointments"] if int(item["cita_id"]) == appointment_id
    )
    for field, db_field in (
        ("arrival", "llegada_real"),
        ("start", "inicio_real"),
        ("finish", "fin_real"),
        ("notes", "notas"),
    ):
        st.session_state[f"execution_{field}_{appointment_id}"] = record.get(db_field) or ""


render_page_header("Jornada de hoy")
st.caption("Registra cuándo llega cada persona y cuándo empieza y termina el servicio.")

local_today = datetime.now(ZoneInfo("America/Bogota")).date()
selected_day = st.date_input(
    "Fecha de la jornada", value=local_today, format="DD/MM/YYYY", key="execution_selected_day"
)

try:
    execution = get_day_execution(selected_day)
except (ExecutionValidationError, ValueError) as exc:
    st.error(f"No se pudo cargar la ejecución: {exc}")
    st.stop()

jornada = execution.get("jornada")
appointments = execution.get("appointments", [])
snapshot = execution["snapshot"]
parameters = snapshot.get("parameters") or {}

if jornada is None:
    st.info("Todavía no existe una jornada para esta fecha. Primero agenda al menos una cita.")
    st.page_link("pages/02_Agenda.py", label="Ir a Agenda", icon=":material/calendar_month:")
    st.stop()

state_label = {
    "abierta": "Abierta",
    "en_ejecucion": "En ejecución",
    "cerrada": "Cerrada",
}.get(jornada["estado"], jornada["estado"])
st.markdown(f"**Jornada {selected_day.strftime('%d/%m/%Y')} · Estado: {state_label}**")

if execution["tau_missing"]:
    st.warning(
        "La espera máxima por retraso está pendiente en los ajustes de esta jornada. "
        "Puedes registrar inasistencias, pero para registrar horas de llegada/inicio/fin o "
        "cancelar por tolerancia define la espera máxima antes de crear la jornada. "
        "Cada jornada conserva los ajustes con los que se abrió."
    )

if jornada["estado"] == "cerrada":
    st.success("La jornada está cerrada. Sus registros están protegidos contra modificaciones.")
    st.page_link("pages/04_Evaluacion.py", label="Consultar evaluación de esta jornada", icon=":material/insights:")
    if st.button(
        "Reabrir jornada",
        type="secondary",
        key=f"reopen_jornada_{jornada['id']}",
    ):
        try:
            reopen_jornada(selected_day, confirmed=True)
            st.session_state["execution_flash"] = "Jornada reabierta. Ya puedes corregir los registros."
            st.rerun()
        except ExecutionValidationError as exc:
            st.error(str(exc))

flash_message = st.session_state.pop("execution_flash", None)
if flash_message:
    st.success(flash_message)
close_warnings_flash = st.session_state.pop("execution_close_warnings", [])
for flash_warning in close_warnings_flash:
    st.warning(flash_warning)

records_tab, closing_tab = st.tabs(["Registros", "Cierre"])
with records_tab:
    st.subheader("Registro por cita")
    only_pending = st.toggle(
        "Mostrar solo citas pendientes",
        value=st.query_params.get("pendientes") == "1",
        key="execution_only_pending",
    )
    visible_appointments = appointments
    if only_pending:
        visible_appointments = [item for item in appointments if item["estado_visual"] in {"pendiente", "registro_parcial"}]
        if appointments and not visible_appointments:
            st.info("Todas las citas de esta jornada tienen un estado final registrado.")
    if not appointments:
        st.info("No hay citas registradas en esta jornada.")
    else:
        current_clock = _now_clock()
        now_minutes = clock_to_minutes(current_clock)
        tau = float(parameters["tau"]) if parameters.get("tau") is not None else None
        opening = parameters.get("apertura")
        opening_minutes = clock_to_minutes(opening) if opening else None
        procedures = {int(item["id"]): item for item in snapshot.get("procedures", [])}

        for item in visible_appointments:
            appointment_id = int(item["cita_id"])
            st.html(f'<span id="cita-{appointment_id}"></span>')
            procedure = procedures.get(int(item["procedimiento_id"]), {})
            planned_start = (opening_minutes + int(item["s_n"])) if opening_minutes is not None else None
            late_deadline = planned_start + tau if planned_start is not None and tau is not None else None
            has_arrival = bool(item.get("llegada_real"))
            visual_status = item["estado_visual"]
            with st.expander(
                f"Cita #{item['numero_dia']} · {item['cliente_nombre']} · "
                f"{procedure.get('nombre', 'Procedimiento')} · {_status_label(item.get('estado_final'), visual_status)}",
                expanded=visual_status in {"pendiente", "registro_parcial"},
            ):
                scheduled_clock = "—"
                if opening is not None:
                    total = clock_to_minutes(opening) + int(item["s_n"])
                    scheduled_clock = f"{total // 60:02d}:{total % 60:02d}"
                st.write(
                    f"**Inicio programado:** {scheduled_clock} · "
                    f"**Cabina asignada:** {int(item['c_n'])} · "
                    f"**Bloque reservado:** {int(item['delta_reservado'])} min"
                )
                st.caption(
                    f"Estado: {_status_label(item.get('estado_final'), visual_status)} · "
                    f"Origen de la cita: {item['origen']}"
                )
                if item["cita_estado"] == "cancelada":
                    st.info("Esta cita fue cancelada previamente desde Agenda. No ocupa recursos.")
                    continue
                if jornada["estado"] == "cerrada":
                    st.caption("Reabre la jornada para editar este registro.")
                    continue

                # Eventos rápidos guardan la hora local actual, sin exigir anotarla manualmente.
                event_columns = st.columns(3)
                event_specs = (
                    ("arrival", "Llegó", True),
                    ("start", "Empezó", has_arrival and not execution["tau_missing"]),
                    ("finish", "Terminó", bool(item.get("inicio_real")) and not execution["tau_missing"]),
                )
                for column, (event, label, enabled) in zip(event_columns, event_specs):
                    with column:
                        if st.button(
                            label,
                            key=f"execution_now_{event}_{appointment_id}",
                            disabled=(not enabled or execution["tau_missing"]),
                            use_container_width=True,
                        ):
                            try:
                                result = record_current_event(appointment_id, event, _now_clock())
                                _sync_time_widgets(selected_day, appointment_id)
                                st.session_state["execution_flash"] = result["mensaje"]
                                st.rerun()
                            except ExecutionValidationError as exc:
                                st.error(str(exc))

                if (
                    late_deadline is not None
                    and not has_arrival
                    and visual_status in {"pendiente", "registro_parcial"}
                    and now_minutes > late_deadline
                ):
                    deadline_display_minute = ceil(late_deadline)
                    deadline_clock = (
                        f"{deadline_display_minute // 60:02d}:"
                        f"{deadline_display_minute % 60:02d}"
                    )
                    st.warning(
                        f"La hora actual ({current_clock}) supera el límite de tolerancia "
                        f"(aproximadamente {deadline_clock}). Confirma si no hubo llegada registrada."
                    )
                    if st.button(
                        "Cancelar por tolerancia vencida",
                        key=f"cancel_tolerance_{appointment_id}",
                        disabled=execution["tau_missing"],
                    ):
                        try:
                            mark_tolerance_cancellation(
                                appointment_id, current_time=current_clock
                            )
                            st.session_state["execution_flash"] = (
                                "La cita quedó cancelada por tolerancia y liberó sus recursos."
                            )
                            st.rerun()
                        except ExecutionValidationError as exc:
                            st.error(str(exc))

                if visual_status in {"pendiente", "registro_parcial"}:
                    if st.button(
                        "Marcar como no asistió",
                        key=f"no_show_{appointment_id}",
                        disabled=has_arrival,
                    ):
                        try:
                            mark_no_show(appointment_id)
                            _sync_time_widgets(selected_day, appointment_id)
                            st.session_state["execution_flash"] = "Inasistencia registrada."
                            st.rerun()
                        except ExecutionValidationError as exc:
                            st.error(str(exc))

                st.markdown("**Registrar o corregir horas manualmente**")
                with st.form(key=f"execution_edit_form_{appointment_id}"):
                    time_columns = st.columns(3)
                    arrival_value = time_columns[0].text_input(
                        "Llegada real (HH:mm)",
                        value=item.get("llegada_real") or "",
                        placeholder="HH:mm",
                        key=f"execution_arrival_{appointment_id}",
                        disabled=execution["tau_missing"],
                    )
                    start_value = time_columns[1].text_input(
                        "Inicio real (HH:mm)",
                        value=item.get("inicio_real") or "",
                        placeholder="HH:mm",
                        key=f"execution_start_{appointment_id}",
                        disabled=execution["tau_missing"],
                    )
                    finish_value = time_columns[2].text_input(
                        "Fin real (HH:mm)",
                        value=item.get("fin_real") or "",
                        placeholder="HH:mm",
                        key=f"execution_finish_{appointment_id}",
                        disabled=execution["tau_missing"],
                    )
                    notes_value = st.text_area(
                        "Notas (opcional)",
                        value=item.get("notas") or "",
                        key=f"execution_notes_{appointment_id}",
                    )
                    save_clicked = st.form_submit_button(
                        "Guardar horas y correcciones",
                        disabled=execution["tau_missing"],
                        use_container_width=True,
                    )
                if save_clicked:
                    try:
                        result = save_execution_times(
                            appointment_id,
                            arrival=arrival_value or None,
                            start=start_value or None,
                            finish=finish_value or None,
                            notes=notes_value or None,
                        )
                        st.session_state["execution_flash"] = result["mensaje"]
                        st.rerun()
                    except ExecutionValidationError as exc:
                        st.error(str(exc))

with closing_tab:
    if appointments:
        with st.container(border=True, key="section_day_validation"):
            st.subheader("Validación de la jornada")
            warnings = execution.get("warnings", [])
            if warnings:
                for warning in warnings:
                    st.warning(warning)
                st.caption("Los solapamientos describen lo ocurrido: se registran como advertencias y no impiden el cierre.")
            else:
                st.success("No se detectan solapamientos en los servicios reales registrados.")

            if jornada["estado"] != "cerrada":
                unfinished = [
                    item for item in appointments
                    if item["cita_estado"] == "confirmada"
                    and item.get("estado_final") not in {
                        "atendida", "no_asistio", "cancelada_tolerancia", "cancelada_previa"
                    }
                ]
                if unfinished:
                    st.info(
                        f"Quedan {len(unfinished)} cita(s) sin estado final. Todas deben resolverse "
                        "antes de cerrar la jornada."
                    )
                if st.button(
                    "Cerrar jornada",
                    type="primary",
                    disabled=bool(unfinished),
                    key=f"close_jornada_{jornada['id']}",
                ):
                    try:
                        closing_warnings = close_jornada(selected_day)
                        st.session_state["execution_flash"] = (
                            "Jornada cerrada correctamente. Los registros quedaron congelados. "
                            "La evaluación matemática de Z quedó disponible en Evaluación."
                        )
                        st.session_state["execution_close_warnings"] = closing_warnings
                        st.rerun()
                    except ExecutionValidationError as exc:
                        st.error(str(exc))
