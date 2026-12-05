"""Historial, exportaciones y administración de respaldos de SteticPro."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from components.navigation import configure_page, render_page_header
from components.lenguaje import termino, pendiente

from database.connection import initialize_database
from database.seed import seed_initial_data
from services.backup_service import BackupValidationError, create_database_backup, restore_database_backup
from services.export_service import ExportValidationError, export_jornada_csv, export_jornada_xlsx
from services.historial_service import get_jornada_bundle, list_history

configure_page("Jornadas anteriores")
initialize_database()
seed_initial_data()

render_page_header("Jornadas anteriores")
st.caption("Consulta jornadas anteriores, descarga sus resultados o crea un respaldo.")

journeys_tab, backups_tab = st.tabs(["Jornadas", "Respaldos"])
with journeys_tab:
    history = list_history()
    if not history:
        st.info("Todavía no hay jornadas registradas.")
    else:
        view_rows = []
        for item in history:
            view_rows.append({
                "Fecha": date.fromisoformat(item["fecha"]).strftime("%d/%m/%Y"),
                "Estado": item["estado"],
                "Citas": item["total_citas"],
                "Atendidas": item["atendidas"],
                "Inasistencias": item["inasistencias"],
                "Canceladas por tolerancia": item["canceladas_tolerancia"],
                termino("Z1"): item["z1"],
                termino("Z2"): item["z2"],
                termino("Z3"): item["z3"],
                termino("Z"): item["z_total"],
                "Corridas de simulación": item["corridas_simulacion"],
            })
        st.dataframe(view_rows, use_container_width=True, hide_index=True)

        evaluated_rows = [item for item in history if item.get("z_total") is not None]
        if evaluated_rows:
            st.subheader("Cómo han cambiado los resultados")
            chart_data = pd.DataFrame([
                {
                    "Fecha": date.fromisoformat(item["fecha"]),
                    termino("Z1"): item["z1"],
                    termino("Z2"): item["z2"],
                    termino("Z3"): item["z3"],
                    termino("Z"): item["z_total"],
                }
                for item in reversed(evaluated_rows)
            ]).set_index("Fecha")
            st.line_chart(chart_data, height=320, color=["#8F6A2A", "#5E8C6A", "#5B7C8D", "#A8452F"])
        else:
            st.info("La evolución aparecerá cuando existan jornadas cerradas y evaluadas con puntaje.")

        st.divider()
        with st.container(border=True, key="section_history_detail"):
            st.subheader("Detalle y exportación de una jornada")
            selected_id = st.selectbox(
                "Selecciona una jornada",
                options=[item["id"] for item in history],
                format_func=lambda value: next(
                    f"{date.fromisoformat(item['fecha']).strftime('%d/%m/%Y')} · {item['estado']} · {item['total_citas']} citas"
                    for item in history if item["id"] == value
                ),
            )
            bundle = get_jornada_bundle(int(selected_id))
            if bundle:
                jornada = bundle["jornada"]
                if st.toggle("Repetir jornada en la maqueta"):
                    from components.maqueta import mostrar_centro
                    from services.ejecucion_service import get_day_execution
                    dia = date.fromisoformat(jornada["fecha"])
                    mostrar_centro(dia, "evaluacion", ejecuciones=get_day_execution(dia)["appointments"])
                evaluation = bundle.get("evaluacion")
                simulations = bundle.get("simulaciones") or []
                st.markdown(
                    f"**Jornada:** {date.fromisoformat(jornada['fecha']).strftime('%d/%m/%Y')} · "
                    f"**Estado:** {jornada['estado']} · **Citas:** {len(bundle['citas'])} · "
                    f"**Corridas:** {len(simulations)}"
                )
                if evaluation:
                    result = evaluation.get("result") or {}
                    cols = st.columns(4)
                    cols[0].metric(termino("Z1"), "—" if evaluation["z1"] is None else f"{evaluation['z1']:.2f} min")
                    cols[1].metric(termino("Z2"), f"{evaluation['z2']:.2f} min")
                    cols[2].metric(termino("Z3"), f"{evaluation['z3']:.2f} min")
                    cols[3].metric("Z", "—" if evaluation["z_total"] is None else f"{evaluation['z_total']:.2f}")
                    st.caption(
                        f"Pesos: w1={evaluation['w1']}, w2={evaluation['w2']}, "
                        f"w3={evaluation['w3']} · Fuente: {evaluation['fuente_pesos']}"
                    )
                if simulations:
                    latest = simulations[0]
                    latest_summary = latest.get("summary") or {}
                    st.markdown("**Última corrida de simulación**")
                    sim_cols = st.columns(3)
                    for column, key, label in zip(
                        sim_cols,
                        ("real", "planned_reproduced", "random_order_average"),
                        ("R · Real", "P · Planeado", "H · Promedio"),
                    ):
                        metrics = latest_summary.get(key) or {}
                        value = metrics.get("z_total")
                        column.metric(label, "—" if value is None else f"{value:.2f}")
                    st.caption(
                        f"Seed {latest.get('seed')} · {latest.get('replicas_completas')} réplicas completas · "
                        f"{latest.get('replicas_incompletas')} incompletas."
                    )
                st.dataframe(
                    [
                        {
                            "Cliente": item["cliente_nombre"],
                            "Procedimiento": item["procedimiento_nombre"],
                            "Programada": item["inicio_programado_hora"],
                            "Cabina": item["cabina_nombre"],
                            "Estado": item["estado_final"] or item["cita_estado"],
                            "Llegada": item["llegada_real"],
                            "Inicio": item["inicio_real"],
                            "Fin": item["fin_real"],
                        }
                        for item in bundle["citas"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

                st.markdown("**Exportar esta jornada**")
                try:
                    xlsx_bytes = export_jornada_xlsx(int(selected_id))
                    stamp = date.fromisoformat(jornada["fecha"]).strftime("%Y%m%d")
                    st.download_button(
                        "Descargar Excel (.xlsx)",
                        data=xlsx_bytes,
                        file_name=f"steticpro_jornada_{stamp}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="primary",
                        key=f"export_xlsx_{selected_id}",
                    )
                    csv_columns = st.columns(4)
                    csv_specs = (
                        ("Citas", "Citas", "citas"),
                        ("Ejecuciones", "Ejecuciones", "ejecuciones"),
                        ("Evaluación", "Evaluación", "evaluacion"),
                        ("Simulaciones", "Simulaciones", "simulaciones"),
                    )
                    for column, (label, dataset, suffix) in zip(csv_columns, csv_specs):
                        with column:
                            st.download_button(
                                f"CSV · {label}",
                                data=export_jornada_csv(int(selected_id), dataset),
                                file_name=f"steticpro_{suffix}_{stamp}.csv",
                                mime="text/csv",
                                key=f"export_csv_{suffix}_{selected_id}",
                            )
                except ExportValidationError as exc:
                    st.error(str(exc))

with backups_tab:
    with st.container(border=True, key="section_backup"):
        st.subheader("Respaldo y restauración")
        st.markdown(
            "Descarga una copia consistente de la base SQLite. Al restaurar un archivo, "
            "SteticPro lo valida y conserva automáticamente un respaldo de la base actual "
            "antes de reemplazarla."
        )
        st.warning(
            "Los archivos exportados y los respaldos pueden contener nombres y teléfonos de clientes. "
            "Guárdalos en ubicaciones protegidas y no los subas al repositorio de GitHub."
        )
        col_backup, col_restore = st.columns(2)
        with col_backup:
            try:
                backup_bytes = create_database_backup()
                backup_name = datetime.now(ZoneInfo("America/Bogota")).strftime("steticpro_respaldo_%Y%m%d_%H%M%S.sqlite3")
                st.download_button(
                    "Descargar respaldo SQLite",
                    data=backup_bytes,
                    file_name=backup_name,
                    mime="application/vnd.sqlite3",
                    type="primary",
                )
            except BackupValidationError as exc:
                st.error(str(exc))

        with col_restore:
            uploaded = st.file_uploader(
                "Selecciona un respaldo SteticPro (.sqlite3, .sqlite o .db)",
                type=["sqlite3", "sqlite", "db"],
                key="restore_database_upload",
            )
            restore_key = "sin_archivo"
            if uploaded is not None:
                import hashlib
                restore_key = hashlib.sha256(uploaded.getvalue()).hexdigest()[:12]
            st.caption("Restaurar reemplaza la base actual por el respaldo seleccionado y guarda una copia de la base anterior.")
            if st.button(
                "Restaurar y reemplazar base de datos",
                disabled=uploaded is None,
                key=f"restore_database_button_{restore_key}",
            ):
                try:
                    metadata = restore_database_backup(uploaded.getvalue())
                    st.success(
                        "Base restaurada correctamente. "
                        f"Esquema de origen: {metadata['version_origen']}; "
                        f"esquema restaurado: {metadata['version_restaurada']}."
                    )
                    if metadata["respaldo_previo"]:
                        st.info("Se conservó una copia automática de la base anterior en data/backups.")
                    st.rerun()
                except BackupValidationError as exc:
                    st.error(str(exc))
