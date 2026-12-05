"""Resumen de recepción a partir de los registros reales de una jornada."""


def build_reception_summary(execution):
    counts = {"pendientes": 0, "atendidas": 0, "canceladas": 0, "inasistencias": 0}
    categories = {
        "atendida": "atendidas",
        "cancelada_previa": "canceladas",
        "cancelada_tolerancia": "canceladas",
        "no_asistio": "inasistencias",
    }
    waiting = []
    for appointment in execution["appointments"]:
        category = categories.get(appointment.get("estado_final"), "pendientes")
        counts[category] += 1
        if category == "pendientes" and not appointment.get("inicio_real"):
            waiting.append(appointment)
    next_appointment = min(
        waiting,
        key=lambda item: (item["s_n"], item["c_n"], item["cita_id"]),
        default=None,
    )
    total = sum(counts.values())
    resolved = total - counts["pendientes"]
    return {
        "counts": counts,
        "total": total,
        "resolved": resolved,
        "progress": resolved / total if total else 0,
        "next": next_appointment,
    }
