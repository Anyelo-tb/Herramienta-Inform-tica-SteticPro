"""Exportación de resultados y asignaciones."""
import csv
import io
import xlsxwriter

METRICS = {'Z1':'z1_waiting_minutes','Z2':'z2_overtime_minutes','Z3':'z3_idle_minutes','Z':'z_total'}


def resumen(result):
    return [dict(Política=r['policy'], Asignadas=len(r['placements']), Total=result['total'],
        Estado='Agenda incompleta' if r['missing'] else 'Completa',
        **{k:(r['metrics'] or {}).get(v) for k,v in METRICS.items()}) for r in result['results']]


def asignaciones(result):
    return [dict(Política=r['policy'], Cita=result['appointment_numbers'][str(p['appointment_id'])], Cabina=p['cabin_id'],
        Procedimiento=result['procedures'].get(str(p['procedure_id']),str(p['procedure_id'])),
        Inicio=p['start_minute'], Fin=p['start_minute']+p['reserved_minutes'], Máquina=p['requires_machine'])
        for r in result['results'] for p in r['placements']]


def tablas(result):
    return {'Resumen':resumen(result), 'Asignaciones':asignaciones(result),
        'Referencia real':[{k:result['real'][v] for k,v in METRICS.items()}],
        'No asignadas':[dict(Política=r['policy'],Cita=result['appointment_numbers'][str(i)]) for r in result['results'] for i in r['missing']],
        'Metodología':[dict(Fecha=result['date'],Excluidas=result['excluded'],Orden='ID ascendente',**result['weights'])]}


def csv_resultado(result):
    output=io.StringIO()
    for rows in tablas(result).values():
        if rows:
            writer=csv.DictWriter(output,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            output.write('\n')
    return output.getvalue().encode('utf-8-sig')


def excel_resultado(result):
    output=io.BytesIO()
    with xlsxwriter.Workbook(output,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False}) as book:
        for name,rows in tablas(result).items():
            sheet=book.add_worksheet(name)
            if rows:
                sheet.write_row(0,0,list(rows[0]))
                for index,row in enumerate(rows,1):
                    sheet.write_row(index,0,list(row.values()))
                sheet.set_column(0,len(rows[0])-1,24)
    return output.getvalue()
