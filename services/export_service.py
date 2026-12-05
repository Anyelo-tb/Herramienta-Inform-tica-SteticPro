"""Exportación de jornadas a Excel y CSV para revisión y sustentación."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import xlsxwriter

from services.historial_service import get_jornada_bundle


class ExportValidationError(ValueError):
    """No fue posible preparar la exportación solicitada."""


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True) if value is not None else ""


def _export_datasets(bundle: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    jornada = bundle["jornada"]
    evaluation = bundle.get("evaluacion")
    simulations = bundle.get("simulaciones") or []

    cita_rows: list[dict[str, Any]] = []
    execution_rows: list[dict[str, Any]] = []
    for item in bundle.get("citas", []):
        cita_rows.append({
            "ID cita": item["cita_id"],
            "Fecha": jornada["fecha"],
            "Cliente": item.get("cliente_nombre"),
            "Teléfono": item.get("cliente_telefono"),
            "Procedimiento": item.get("procedimiento_nombre"),
            "Categoría": item.get("categoria"),
            "Inicio programado": item.get("inicio_programado_hora"),
            "Cabina": item.get("cabina_nombre"),
            "Duración reservada (min)": item.get("delta_reservado"),
            "Estado de cita": item.get("cita_estado"),
            "Origen": item.get("origen"),
            "Decisión heurística": _json_text(item.get("registro_decision")),
        })
        execution_rows.append({
            "ID cita": item["cita_id"],
            "Fecha": jornada["fecha"],
            "Cliente": item.get("cliente_nombre"),
            "Procedimiento": item.get("procedimiento_nombre"),
            "Llegada real": item.get("llegada_real"),
            "Inicio real": item.get("inicio_real"),
            "Fin real": item.get("fin_real"),
            "Estado final": item.get("estado_final"),
            "Desfase (min)": item.get("desfase_minutos"),
            "Espera (min)": item.get("espera_minutos"),
            "Duración real (min)": item.get("duracion_real_minutos"),
            "Cabina asignada": item.get("cabina_nombre"),
            "Cabina real": item.get("cabina_actual_nombre"),
            "Notas": item.get("notas_ejecucion"),
        })

    evaluation_rows: list[dict[str, Any]] = []
    evaluation_detail_rows: list[dict[str, Any]] = []
    if evaluation:
        evaluation_rows.append({
            "Fecha": jornada["fecha"],
            "Z1 · Espera promedio (min)": evaluation.get("z1"),
            "Z2 · Tiempo extra promedio (min)": evaluation.get("z2"),
            "Z3 · Tiempo inactivo promedio (min)": evaluation.get("z3"),
            "Z · Función objetivo": evaluation.get("z_total"),
            "w1": evaluation.get("w1"),
            "w2": evaluation.get("w2"),
            "w3": evaluation.get("w3"),
            "Fuente de pesos": evaluation.get("fuente_pesos"),
            "Calculada en": evaluation.get("calculada_en"),
            "Advertencias": _json_text(evaluation.get("warnings")),
        })
        result = evaluation.get("result") or {}
        for item in result.get("appointments", []):
            evaluation_detail_rows.append({
                "Tipo de detalle": "Cita",
                "ID": item.get("appointment_id"),
                "Cabina": item.get("cabin_id"),
                "Estado": item.get("final_status"),
                "Desfase (min)": item.get("lateness_minutes"),
                "Espera (min)": item.get("waiting_minutes"),
                "Duración real (min)": item.get("service_duration_minutes"),
                "Tiempo extra (min)": None,
                "Tiempo inactivo (min)": None,
                "Detalle": "",
            })
        for item in result.get("cabins", []):
            evaluation_detail_rows.append({
                "Tipo de detalle": "Cabina",
                "ID": item.get("cabin_id"),
                "Cabina": item.get("cabin_id"),
                "Estado": "",
                "Desfase (min)": None,
                "Espera (min)": None,
                "Duración real (min)": item.get("workload_minutes"),
                "Tiempo extra (min)": item.get("overtime_minutes"),
                "Tiempo inactivo (min)": item.get("idle_minutes"),
                "Detalle": f"Servicios: {item.get('service_count')}; último fin: {item.get('last_finish_minute')} min",
            })

    simulation_rows: list[dict[str, Any]] = []
    scenario_map = (
        ("real", "R · Real"),
        ("planned_reproduced", "P · Planeado reproducido"),
        ("random_order_average", "H · Heurística con orden aleatorio (promedio)"),
    )
    for run in simulations:
        summary = run.get("summary") or {}
        for key, label in scenario_map:
            metrics = summary.get(key)
            if metrics is None:
                continue
            simulation_rows.append({
                "ID corrida": run.get("id"),
                "Fecha de jornada": jornada["fecha"],
                "Creada en": run.get("creada_en"),
                "Seed": run.get("seed"),
                "Réplicas solicitadas": run.get("n_replicas"),
                "Réplicas completas": run.get("replicas_completas"),
                "Réplicas incompletas": run.get("replicas_incompletas"),
                "Escenario": label,
                "Z1 (min)": metrics.get("z1_waiting_minutes"),
                "Z2 (min)": metrics.get("z2_overtime_minutes"),
                "Z3 (min)": metrics.get("z3_idle_minutes"),
                "Z": metrics.get("z_total"),
            })

    summary_rows = [{
        "Fecha": jornada.get("fecha"),
        "Estado": jornada.get("estado"),
        "Creada en": jornada.get("creada_en"),
        "Cerrada en": jornada.get("cerrada_en"),
        "Total de citas": len(bundle.get("citas", [])),
        "Citas atendidas": sum(item.get("estado_final") == "atendida" for item in bundle.get("citas", [])),
        "Citas no asistidas": sum(item.get("estado_final") == "no_asistio" for item in bundle.get("citas", [])),
        "Citas canceladas por tolerancia": sum(item.get("estado_final") == "cancelada_tolerancia" for item in bundle.get("citas", [])),
        "Citas canceladas previamente": sum(item.get("estado_final") == "cancelada_previa" for item in bundle.get("citas", [])),
    }]

    return {
        "Resumen jornada": summary_rows,
        "Citas": cita_rows,
        "Ejecuciones": execution_rows,
        "Evaluación": evaluation_rows,
        "Detalle evaluación": evaluation_detail_rows,
        "Simulaciones": simulation_rows,
    }


def build_export_datasets(jornada_id: int, database_path: str | None = None) -> dict[str, list[dict[str, Any]]]:
    bundle = get_jornada_bundle(jornada_id, database_path)
    if bundle is None:
        raise ExportValidationError("No se encontró la jornada seleccionada.")
    return _export_datasets(bundle)


def _cell_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return _json_text(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _csv_safe_value(value: Any) -> Any:
    """Evita que texto libre se interprete como fórmula al abrir el CSV en Excel."""
    normalized = _cell_value(value)
    if isinstance(normalized, str) and normalized[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        return "'" + normalized
    return normalized


def export_jornada_csv(
    jornada_id: int,
    dataset_name: str,
    database_path: str | None = None,
) -> bytes:
    datasets = build_export_datasets(jornada_id, database_path)
    if dataset_name not in datasets:
        raise ExportValidationError("El conjunto solicitado no está disponible para exportación.")
    rows = datasets[dataset_name]
    buffer = io.StringIO(newline="")
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()), extrasaction="ignore")
        writer.writeheader()
        writer.writerows({key: _csv_safe_value(value) for key, value in row.items()} for row in rows)
    else:
        writer = csv.writer(buffer)
        writer.writerow([dataset_name, "Sin registros para esta jornada"])
    return buffer.getvalue().encode("utf-8-sig")


def export_jornada_xlsx(jornada_id: int, database_path: str | None = None) -> bytes:
    datasets = build_export_datasets(jornada_id, database_path)
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    header_format = workbook.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#245A81", "text_wrap": True, "valign": "top"})
    body_format = workbook.add_format({"valign": "top"})
    for sheet_name, rows in datasets.items():
        worksheet = workbook.add_worksheet(sheet_name[:31])
        if not rows:
            worksheet.write(0, 0, "Sin registros para esta jornada.")
            worksheet.set_column(0, 0, 36)
            continue
        headers = list(rows[0].keys())
        worksheet.write_row(0, 0, headers, header_format)
        for row_index, row in enumerate(rows, start=1):
            for col_index, header in enumerate(headers):
                value = _cell_value(row.get(header))
                if isinstance(value, bool):
                    worksheet.write_boolean(row_index, col_index, value, body_format)
                elif isinstance(value, (int, float)):
                    worksheet.write_number(row_index, col_index, value, body_format)
                else:
                    # write_string evita que nombres/notas que comiencen con '=' se ejecuten como fórmula.
                    worksheet.write_string(row_index, col_index, str(value), body_format)
        worksheet.freeze_panes(1, 0)
        worksheet.autofilter(0, 0, len(rows), len(headers) - 1)
        worksheet.set_row(0, 32, header_format)
        for col_index, header in enumerate(headers):
            max_length = min(max(len(str(header)), *(len(str(_cell_value(row.get(header)))) for row in rows)), 38)
            worksheet.set_column(col_index, col_index, max(12, min(max_length + 2, 40)))
    workbook.close()
    return output.getvalue()
