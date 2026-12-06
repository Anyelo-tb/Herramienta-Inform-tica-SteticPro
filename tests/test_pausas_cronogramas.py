from components.agenda.rejilla import _resource_events
from components.evaluacion.linea_tiempo_comparativa import render_comparison_timeline


def test_agenda_breaks_are_visible_only_on_affected_cabins():
    global_pause = {"inicio": 60, "fin": 90, "etiqueta": "Pausa"}
    lunch = {"inicio": 90, "fin": 120, "etiqueta": "Almuerzo", "cabina": 2}
    payload = {"citas": [], "pausas": [global_pause, lunch]}
    assert len(_resource_events(payload, 1)) == 1
    assert len(_resource_events(payload, 2)) == 2
    assert len(_resource_events(payload, 3)) == 1
    assert not _resource_events(payload, None)


def test_evaluation_renders_planned_breaks_without_inventing_actual_execution(monkeypatch):
    from components.evaluacion import linea_tiempo_comparativa as chart
    captured = []
    monkeypatch.setattr(chart.st, "vega_lite_chart", lambda rows, *args, **kwargs: captured.extend(rows))
    monkeypatch.setattr(chart.st, "caption", lambda *args: None)
    render_comparison_timeline({"apertura": "08:00", "horizon_minutes": 540, "pauses": [
        {"inicio_hora": "12:00", "fin_hora": "13:00", "etiqueta": "Pausa"},
        {"inicio_hora": "14:00", "fin_hora": "15:00", "etiqueta": "Almuerzo", "cabina_id": 2},
    ]}, {})
    assert len(captured) == 4
    assert all(row["fila"].endswith("Programado") for row in captured)
    assert [row["fila"] for row in captured if row["cita"] == "Almuerzo"] == ["Cabina 2 · Programado"]
    assert captured[0]["inicio"] == 240
