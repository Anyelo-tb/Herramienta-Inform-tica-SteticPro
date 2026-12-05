from services.recepcion_service import build_reception_summary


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
