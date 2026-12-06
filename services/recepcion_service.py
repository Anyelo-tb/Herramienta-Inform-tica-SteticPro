"""Resumen de recepción a partir de los registros reales de una jornada."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


def build_client_reminders(execution, now):
    """Clasifica avisos manuales de hoy, con dos horas de anticipación."""
    due, upcoming = [], []
    opening = execution["snapshot"].get("parameters", {}).get("apertura")
    if not opening:
        return {"due": due, "upcoming": upcoming}
    zone = ZoneInfo("America/Bogota")
    now = now.astimezone(zone)
    day_start = datetime.combine(execution["fecha"], time.fromisoformat(opening), tzinfo=zone)
    for appointment in execution["appointments"]:
        if (
            appointment.get("cita_estado") != "confirmada"
            or appointment.get("estado_final") is not None
            or any(appointment.get(field) for field in ("llegada_real", "inicio_real", "fin_real"))
        ):
            continue
        scheduled_at = day_start + timedelta(minutes=appointment["s_n"])
        if scheduled_at <= now:
            continue
        reminder = {
            "appointment": appointment,
            "scheduled_at": scheduled_at,
            "remind_at": scheduled_at - timedelta(hours=2),
        }
        (due if reminder["remind_at"] <= now else upcoming).append(reminder)
    for items in (due, upcoming):
        items.sort(key=lambda item: (item["scheduled_at"], item["appointment"]["c_n"], item["appointment"]["cita_id"]))
    return {"due": due, "upcoming": upcoming}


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
