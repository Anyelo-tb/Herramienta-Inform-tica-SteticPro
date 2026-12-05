from services.escena_service import construir_payload_escena, frase_del_dia
from components.agenda.rejilla import posicion


def test_lectura_de_agenda_historica():
    snapshot = dict(parameters=dict(apertura="09:00", cierre="12:00"),
                    buffers=[dict(inicio_hora="10:00", fin_hora="10:15", etiqueta="Descanso")],
                    procedures=[dict(id=3, nombre="Tratamiento", requiere_maquina=True)])
    cita = dict(id=2, procedimiento_id=3, c_n=1, s_n=20, delta_reservado=10,
                cliente_nombre="Nombre de prueba", estado="confirmada")
    agenda = dict(snapshot=snapshot, appointments=[cita])
    p = construir_payload_escena(agenda, modo="agenda", ocultar_nombres=True)
    assert p["cierre_min"] == 180
    assert p["pausas"][0]["inicio"] == 60
    assert "Nombre de prueba" not in str(p)
    assert p["citas"][0]["usa_maquina"] and "partes" not in p["citas"][0]
    assert "una cita" in frase_del_dia(p)
    cita["estado"] = "cancelada"
    assert "no hay citas" in frase_del_dia(construir_payload_escena(agenda, modo="inicio"))


def test_posicion_proporcional():
    assert posicion(30, 45, 60) == (50, 25)
