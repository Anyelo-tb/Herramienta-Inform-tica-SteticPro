from services.recepcion_service import build_reception_summary
from services.recepcion_service import build_client_reminders
from datetime import date, datetime
from zoneinfo import ZoneInfo


def test_reminders_respect_two_hour_boundary_and_exclude_ineligible_appointments():
    def appointment(identifier, start, **changes):
        return {"cita_id": identifier, "s_n": start, "c_n": 1, "cita_estado": "confirmada", **changes}
    execution = {
        "fecha": date(2026, 12, 6),
        "snapshot": {"parameters": {"apertura": "08:00"}},
        "appointments": [
            appointment(1, 240),  # 12:00, exactamente dos horas
            appointment(2, 241),  # 12:01, todavía no corresponde avisar
            appointment(3, 150),  # 10:30, aviso pendiente desde 08:30
            appointment(4, 120),  # 10:00, ya comenzó su horario
            appointment(5, 100),  # Horario transcurrido
            appointment(6, 180, cita_estado="cancelada"),
            appointment(7, 180, estado_final="no_asistio"),
            appointment(8, 180, estado_final="atendida"),
            appointment(9, 180, llegada_real="09:50"),
            appointment(10, 180, estado_final="cancelada_tolerancia"),
        ],
    }
    # 15:00 UTC equivale a 10:00 en Bogotá.
    now = datetime(2026, 12, 6, 15, tzinfo=ZoneInfo("UTC"))
    result = build_client_reminders(execution, now)
    assert [item["appointment"]["cita_id"] for item in result["due"]] == [3, 1]
    assert [item["appointment"]["cita_id"] for item in result["upcoming"]] == [2]
    assert result["due"][0]["remind_at"].strftime("%H:%M") == "08:30"


def test_reminders_with_no_opening_are_empty():
    assert build_client_reminders({"snapshot": {"parameters": {}}}, datetime.now(ZoneInfo("America/Bogota"))) == {"due": [], "upcoming": []}


def test_summary_counts_final_states_and_skips_started_or_cancelled_appointments():
    records = [
        {"cita_id": 1, "s_n": 0, "c_n": 1, "estado_final": "atendida"},
        {"cita_id": 2, "s_n": 10, "c_n": 1, "estado_final": "cancelada_previa"},
        {"cita_id": 3, "s_n": 20, "c_n": 1, "estado_final": "cancelada_tolerancia"},
        {"cita_id": 4, "s_n": 30, "c_n": 1, "estado_final": "no_asistio"},
        {"cita_id": 5, "s_n": 40, "c_n": 1, "estado_final": None, "inicio_real": "08:40"},
        {"cita_id": 7, "s_n": 60, "c_n": 2, "estado_final": None},
        {"cita_id": 6, "s_n": 60, "c_n": 1, "estado_final": None, "llegada_real": "08:55"},
    ]
    summary = build_reception_summary({"appointments": records})
    assert summary["counts"] == {"pendientes": 3, "atendidas": 1, "canceladas": 2, "inasistencias": 1}
    assert summary["total"] == 7
    assert summary["resolved"] == 4
    assert summary["progress"] == 4 / 7
    assert summary["next"]["cita_id"] == 6
    assert records[4]["estado_final"] is None


def test_empty_and_completed_days_have_no_next_appointment():
    summary = build_reception_summary({"appointments": []})
    assert summary["total"] == 0
    assert summary["progress"] == 0
    assert summary["next"] is None
    completed = build_reception_summary({"appointments": [{"estado_final": "atendida"}]})
    assert completed["progress"] == 1
    assert completed["next"] is None
