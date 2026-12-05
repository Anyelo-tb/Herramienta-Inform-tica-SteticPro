from datetime import date
import pytest

from components.agenda.linea_tiempo import render_agenda_timeline


@pytest.mark.parametrize("duration,end,links", [(45, "09:45", 2), (5, "09:05", 0)])
def test_timeline_displays_saved_appointments_buffers_and_machine(monkeypatch, duration, end, links):
    from components.agenda import linea_tiempo, rejilla

    html = []
    monkeypatch.setattr(rejilla.st, "html", html.append)
    monkeypatch.setattr(linea_tiempo, "_render_appointment_card", lambda *a, **kw: None)
    agenda = {
        "snapshot": {
            "parameters": {"apertura": "08:00", "cierre": "17:00"},
            "cabins": [{"id": i, "nombre": f"Cabina {i}"} for i in range(1, 4)],
            "procedures": [{"id": 1, "nombre": "Tratamiento láser", "requiere_maquina": True}],
            "buffers": [{"inicio_hora": "12:00", "fin_hora": "13:00", "etiqueta": "Almuerzo"}],
        },
        "appointments": [
            {"id": 1, "numero_dia": 1, "procedimiento_id": 1, "c_n": 2, "s_n": 60,
             "delta_reservado": duration, "cliente_nombre": "Cliente",
             "estado": "confirmada"},
            {"id": 2, "numero_dia": 2, "procedimiento_id": 1, "c_n": 1, "s_n": 120,
             "delta_reservado": 30, "cliente_nombre": "Cancelada",
             "estado": "cancelada"},
        ],
    }
    render_agenda_timeline(requested_day=date(2026, 12, 5), agenda=agenda)
    grid = html[0]
    assert grid.count('href="#cita-1"') == links
    assert 'href="#cita-2"' not in grid
    assert f"09:00–{end} · Tratamiento láser" in grid
    assert grid.count('class="bloque pausa"') == 3
    assert "12:00–13:00 · Almuerzo" in grid
    assert "Horarios por recurso" not in grid
    assert 'aria-label="09:00–' in grid
