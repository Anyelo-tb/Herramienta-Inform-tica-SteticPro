"""Comparación determinista de políticas de asignación."""
from datetime import date
import pandas as pd
import streamlit as st
from components.navigation import POLICY_COMPARISON_TITLE, configure_page, render_page_header
from components.agenda.rejilla import render_rejilla
from database.connection import initialize_database
from database.seed import seed_initial_data
from services.evaluacion_service import list_closed_jornadas
from services.comparacion_politicas_service import comparar_jornada, listar_comparaciones
from services.export_politicas_service import resumen, asignaciones, METRICS, csv_resultado, excel_resultado

configure_page(POLICY_COMPARISON_TITLE)
initialize_database()
seed_initial_data()
render_page_header(POLICY_COMPARISON_TITLE)
st.caption('Compara cinco políticas con las mismas citas, ventanas horarias y datos reales de atención.')
days=[d['fecha'] for d in list_closed_jornadas() if d.get('evaluacion_id') is not None]
if not days:
    st.info('Necesitas una jornada cerrada y evaluada para comparar políticas.')
    st.stop()
day=date.fromisoformat(st.selectbox('Jornada cerrada y evaluada',days))
with st.expander('Cómo se realiza la comparación'):
    st.write('Las citas se procesan en orden de confirmación por ID ascendente. Se conservan sus tiempos reservados, ventanas aceptadas, pausas y reglas de la jornada. Las cancelaciones previas se excluyen. Las inasistencias y cancelaciones por tolerancia conservan su estado. Se reutilizan el desfase de llegada, la duración real y los pesos originales. Un puntaje menor es mejor.')
if st.button('Comparar políticas',type='primary'):
    try:
        with st.spinner('Reconstruyendo las cinco agendas…'):
            comparar_jornada(day)
        st.success('Comparación guardada.')
    except ValueError as exc:
        st.error(str(exc))
runs=listar_comparaciones(day)
if not runs:
    st.info('Aún no hay comparaciones guardadas para esta jornada.')
    st.stop()
run=st.selectbox('Comparación guardada',runs,format_func=lambda r:f"#{r['id']} · {r['creada_en']}")
result=run['resultado']
st.caption(f"Citas comparadas: {result['total']} · Cancelaciones previas excluidas: {result['excluded']}")
results_tab, agendas_tab = st.tabs(["Resultados", "Agendas"])
with results_tab:
    with st.container(border=True, key="section_real_reference"):
        st.subheader('Ejecución real · referencia')
        st.dataframe([{k:result['real'][v] for k,v in METRICS.items()}],hide_index=True)

    with st.container(border=True, key="section_policy_results"):
        st.subheader('Resultados simulados')
        rows=resumen(result)
        st.dataframe(rows,hide_index=True,use_container_width=True)
        st.caption('Z1, Z2 y Z3 están en minutos. Z utiliza los pesos de la evaluación original. Valores vacíos: no calculables o agendas incompletas.')
        complete=pd.DataFrame([r for r in rows if r['Estado']=='Completa'])
        if not complete.empty:
            complete=complete.set_index('Política')
            st.bar_chart(complete[['Z']],color='#8F6A2A')
            st.bar_chart(complete[['Z1','Z2','Z3']],stack=False,color=['#8F6A2A','#5E8C6A','#5B7C8D'])

with agendas_tab:
    with st.container(border=True, key="section_generated_schedule"):
        selected=st.selectbox('Agenda generada por política',result['results'],format_func=lambda r:r['policy'])
        if selected['missing']:
            st.warning('Agenda incompleta. Citas sin ubicar: '+', '.join((str(result['appointment_numbers'][str(i)]) for i in selected['missing'])))
        payload=dict(cierre_min=result['horizon'],reloj_apertura=result['opening'],
            cabinas=[dict(id=i,nombre=f'Cabina {i}') for i in (1,2,3)],
            pausas=[dict(inicio=b['interval']['start_minute'],fin=b['interval']['end_minute'],etiqueta=b['label'],cabina=b.get('cabin_id')) for b in result['buffers']],
            citas=[dict(cabina=p['cabin_id'],inicio=p['start_minute'],fin=p['start_minute']+p['reserved_minutes'],
                        estado='agendada',usa_maquina=p['requires_machine'],procedimiento=f"Cita #{result['appointment_numbers'][str(p['appointment_id'])]}") for p in selected['placements']])
        render_rejilla(payload)
        st.dataframe([r for r in asignaciones(result) if r['Política']==selected['policy']],hide_index=True)
        st.caption('Inicio y fin de la tabla se expresan en minutos desde la apertura.')
        a,b=st.columns(2)
        a.download_button('Descargar Excel',excel_resultado(result),file_name=f'politicas_{day}.xlsx')
        b.download_button('Descargar CSV',csv_resultado(result),file_name=f'politicas_{day}.csv',mime='text/csv')
