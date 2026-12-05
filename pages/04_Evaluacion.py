"""Evaluación matemática de jornadas cerradas."""

from __future__ import annotations

from datetime import date
import json

import streamlit as st
from components.navigation import configure_page, render_page_header
from components.lenguaje import termino, pendiente

from database.connection import database_connection, initialize_database
from database.seed import seed_initial_data
from components.evaluacion.linea_tiempo_comparativa import render_comparison_timeline
from repositories import evaluacion_repository
from services.ejecucion_service import get_day_execution
from services.evaluacion_service import (
    EvaluationValidationError,
    evaluate_closed_jornada,
    get_evaluation_for_day,
    list_closed_jornadas,
)


configure_page("Cierre del día")
initialize_database()
seed_initial_data()


def _clock_from_relative(opening: str, relative_minute: float | None) -> str:
    if relative_minute is None:
        return "—"
    absolute = int(round((int(opening[:2]) * 60 + int(opening[3:])) + relative_minute))
    hour, minute = divmod(absolute, 60)
    return f"{hour:02d}:{minute:02d}"


def _minutes(value: float | int | None, *, decimals: int = 2) -> str:
    if value is None:
        return "No calculable"
    return f"{float(value):,.{decimals}f} min".replace(",", "X").replace(".", ",").replace("X", ".")


def _status_label(value: str) -> str:
    return {
        "atendida": "Atendida",
        "no_asistio": "No asistió",
        "cancelada_tolerancia": "Cancelada por tolerancia",
        "cancelada_previa": "Cancelada previamente",
    }.get(value, value)


render_page_header("Cierre del día")
st.caption("Revisa la espera, las horas extra y el tiempo sin atender.")

closed_days = list_closed_jornadas()
if not closed_days:
    st.info("Todavía no hay jornadas cerradas para evaluar.")
    st.page_link("pages/03_Ejecucion.py", label="Ir a Ejecución del día", icon=":material/schedule:")
    st.stop()

options = [item["fecha"] for item in closed_days]
selected_iso = st.selectbox(
    "Jornada cerrada",
    options,
    format_func=lambda value: date.fromisoformat(value).strftime("%d/%m/%Y"),
)
selected_day = date.fromisoformat(selected_iso)

with database_connection() as connection:
    selected_jornada = connection.execute(
        "SELECT id, snapshot_json FROM jornadas WHERE fecha = ? AND estado = 'cerrada'",
        (selected_iso,),
    ).fetchone()
    latest_weights = evaluacion_repository.latest_global_weights(connection)

if selected_jornada is None:
    st.error("No se encontró la jornada cerrada seleccionada.")
    st.stop()

snapshot = json.loads(selected_jornada["snapshot_json"] or "{}")
snapshot_parameters = snapshot.get("parameters") or {}
snapshot_weights_ready = all(
    snapshot_parameters.get(key) is not None for key in ("w1", "w2", "w3")
)
current_weights_ready = all(latest_weights.get(key) is not None for key in ("w1", "w2", "w3"))
from components.maqueta import mostrar_centro
from services.ejecucion_service import get_day_execution
mostrar_centro(selected_day, "evaluacion", ejecuciones=get_day_execution(selected_day)["appointments"])
evaluation = get_evaluation_for_day(selected_day)

if evaluation is None:
    st.warning(
        "Esta jornada todavía no tiene una evaluación guardada. "
        "La evaluación automática al cierre requiere que w1, w2 y w3 estén incluidos en los ajustes."
    )
    if snapshot_weights_ready:
        if st.button("Calcular evaluación con los pesos de los ajustes guardados", type="primary"):
            try:
                evaluate_closed_jornada(selected_day)
                st.rerun()
            except EvaluationValidationError as exc:
                st.error(str(exc))
    elif current_weights_ready:
        st.info(
            "Esta jornada no tiene los tres pesos. Puedes utilizar los pesos "
            "que están actualmente configurados; se guardarán como fuente explícita de esta evaluación "
            "sin modificar los ajustes original de la jornada."
        )
        if st.button(
            "Calcular con los pesos vigentes",
            type="primary",
        ):
            try:
                evaluate_closed_jornada(
                    selected_day, allow_current_weights=True
                )
                st.rerun()
            except EvaluationValidationError as exc:
                st.error(str(exc))
    else:
        st.error(
            "Faltan uno o más pesos en los ajustes y en la Configuración vigente. "
            "Define w1, w2 y w3 en Configuración; después podrás autorizar su uso para esta jornada."
        )
        st.page_link("pages/01_Configuracion.py", label="Ir a Configuración", icon=":material/tune:")
    st.stop()

result = evaluation["result"]
weights = evaluation["inputs"]["weights"]
inputs = evaluation["inputs"]

st.markdown(
    f"**Jornada:** {selected_day.strftime('%d/%m/%Y')} · "
    f"**Horario:** {inputs['apertura']}–{inputs['cierre']} · "
    f"**Evaluada:** {evaluation['calculada_en']}"
)
st.caption(f"Origen de los pesos: {evaluation['fuente_pesos']}")

summary_tab, details_tab, timeline_tab = st.tabs(["Resumen", "Detalles", "Cronograma"])
with summary_tab:
    with st.container(border=True, key="section_evaluation_summary"):
        st.subheader("Cómo salió la jornada")
        if result["z1_waiting_minutes"] is not None:
            st.write(f"En promedio, cada cliente atendido esperó {_minutes(result['z1_waiting_minutes'])}.")
        metric_columns = st.columns(4)
        metric_columns[0].metric(termino("Z1"), _minutes(result["z1_waiting_minutes"]))
        metric_columns[1].metric(termino("Z2"), _minutes(result["z2_overtime_minutes"]))
        metric_columns[2].metric(termino("Z3"), _minutes(result["z3_idle_minutes"]))
        metric_columns[3].metric(termino("Z"), _minutes(result["z_total"]))

        st.caption(
            f"Atendidas: {result['attended_count']} · "
            f"No asistieron: {result['no_show_count']} · "
            f"Canceladas por tolerancia: {result['tolerance_cancelled_count']} · "
            f"Canceladas previamente: {result['prior_cancelled_count']}"
        )

        with st.expander("Detalle técnico"):
            st.subheader("Pesos y contribuciones ponderadas")
            contribution_rows = [
                {"Componente": "Z1 · Espera", "Peso": weights["w1"], "Valor": result["z1_waiting_minutes"], "Contribución": result["weighted_z1"]},
                {"Componente": "Z2 · Tiempo extra", "Peso": weights["w2"], "Valor": result["z2_overtime_minutes"], "Contribución": result["weighted_z2"]},
                {"Componente": "Z3 · Inactividad", "Peso": weights["w3"], "Valor": result["z3_idle_minutes"], "Contribución": result["weighted_z3"]},
            ]
            st.dataframe(contribution_rows, use_container_width=True, hide_index=True)
            st.caption("Z1, Z2 y Z3 se muestran en minutos sin normalizar. Z es la suma de sus contribuciones ponderadas.")

    warnings = list(evaluation["warnings"])
    try:
        execution_state = get_day_execution(selected_day)
        warnings.extend(execution_state.get("warnings", []))
    except Exception as exc:  # la evaluación almacenada sigue disponible aunque falle la consulta auxiliar
        warnings.append(f"No se pudieron recuperar advertencias operativas: {exc}")
    if warnings:
        st.subheader("Advertencias")
        for warning in dict.fromkeys(warnings):
            st.warning(warning)

    if st.button("Recalcular evaluación", type="secondary"):
        try:
            evaluate_closed_jornada(
                selected_day,
                weights_override=evaluation["inputs"]["weights"],
                weight_source_override=evaluation["fuente_pesos"],
            )
            st.rerun()
        except EvaluationValidationError as exc:
            st.error(str(exc))

with details_tab:
    with st.container(border=True, key="section_cabin_results"):
        st.subheader("Detalle por cabina")
        cabin_rows = []
        for item in result["cabins"]:
            cabin_rows.append(
                {
                    "Cabina": item["cabin_id"],
                    "Citas atendidas": item["service_count"],
                    "F_c · Fin último servicio": _minutes(item["last_finish_minute"]),
                    "U_c · Trabajo efectivo": _minutes(item["workload_minutes"]),
                    "Tiempo extra": _minutes(item["overtime_minutes"]),
                    "Tiempo inactivo": _minutes(item["idle_minutes"]),
                }
            )
        st.dataframe(cabin_rows, use_container_width=True, hide_index=True)

    with st.container(border=True, key="section_appointment_results"):
        st.subheader("Detalle por cita")
        metadata = {
            int(item["appointment_id"]): item
            for item in inputs.get("appointment_metadata", [])
        }
        numbers = {key: index for index, key in enumerate(sorted(metadata), 1)}
        appointment_rows = []
        for item in result["appointments"]:
            metadata_item = metadata.get(int(item["appointment_id"]), {})
            appointment_rows.append(
                {
                    "Cita": f"#{numbers[int(item['appointment_id'])]}",
                    "Cliente": metadata_item.get("client_name") or "—",
                    "Procedimiento": metadata_item.get("procedure_name") or "—",
                    "Cabina": item["cabin_id"],
                    "Estado": _status_label(item["final_status"]),
                    "Inicio programado": _clock_from_relative(inputs["apertura"], item["scheduled_start_minute"]),
                    "Desfase": _minutes(item["lateness_minutes"]),
                    "Espera": _minutes(item["waiting_minutes"]),
                    "Duración real": _minutes(item["service_duration_minutes"]),
                }
            )
        st.dataframe(appointment_rows, use_container_width=True, hide_index=True)

    with st.expander("Insumos guardados para reproducibilidad"):
        st.json(inputs)
        st.caption(
            "El resultado se calcula con estos insumos y los ajustes de la jornada. "
            "Si se reabre la jornada, la evaluación vigente se elimina y se recalcula al cerrarla nuevamente."
        )

with timeline_tab:
    with st.container(border=True, key="section_planned_actual"):
        st.subheader("Planeado vs. real")
        render_comparison_timeline(inputs, result)
        comparison_rows = []
        for item in result["appointments"]:
            metadata_item = metadata.get(int(item["appointment_id"]), {})
            comparison_rows.append(
                {
                    "Cita": f"#{numbers[int(item['appointment_id'])]}",
                    "Cliente": metadata_item.get("client_name") or "—",
                    "Cabina": item["cabin_id"],
                    "Estado": _status_label(item["final_status"]),
                    "Inicio programado": _clock_from_relative(inputs["apertura"], item["scheduled_start_minute"]),
                    "Llegada real": _clock_from_relative(inputs["apertura"], item["arrival_minute"]),
                    "Inicio real": _clock_from_relative(inputs["apertura"], item["service_start_minute"]),
                    "Fin real": _clock_from_relative(inputs["apertura"], item["service_finish_minute"]),
                }
            )
        st.dataframe(comparison_rows, use_container_width=True, hide_index=True)
