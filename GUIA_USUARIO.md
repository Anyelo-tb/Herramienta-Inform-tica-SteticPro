# Recorrer la jornada

## Ubicación de las tareas

Agenda tiene **Agendar** y **Agenda del día**. Jornada de hoy tiene **Registros** y **Cierre**. Cierre del día presenta la evaluación, los detalles y el cronograma en una página de desplazamiento vertical.

Comparación de políticas presenta **Resultados** y **Agendas**, con las descargas junto a la agenda seleccionada. Historial separa **Jornadas** y **Respaldos**. Ajustes del centro agrupa **General**, **Tratamientos** y **Recursos**. Dentro de Tratamientos, selecciona Activos o Inactivos en el filtro de estado.

## Recepción de hoy

La vista del centro aparece primero, ocupa todo el ancho disponible y se abre en 3D. La lista **Citas de hoy / Citas del día** está en **Agenda → Agenda del día**, debajo del cronograma, con su botón **Cancelar cita**. Puedes cambiar a **Vista simple** desde sus controles. Si el navegador no puede cargar el modo 3D, se conserva el plano simple.

**Recordatorios a clientes** muestra a quién contactar cuando faltan dos horas o menos para su cita. Incluye cliente, teléfono, hora de la cita, hora prevista del aviso y cabina. **Próximos avisos de hoy** permite anticipar los contactos posteriores. Se excluyen las citas canceladas o finalizadas, los horarios transcurridos y los clientes que ya llegaron. La sección se actualiza cada minuto mientras Recepción está abierta, usando la hora de Bogotá. El contacto lo realiza el personal; la aplicación no envía mensajes ni registra que un aviso haya sido enviado.

En Inicio, **Próxima cita** presenta la primera cita por horario que aún requiere inicio de atención. Incluye cliente, tratamiento, hora programada y cabina. Las citas con hora transcurrida siguen visibles mientras estén pendientes. **Registrar esta cita** abre el registro de la jornada.

**Progreso de la jornada** cuenta pendientes, atendidas, canceladas e inasistencias. La barra representa las citas con un estado final registrado, incluidas cancelaciones e inasistencias. **Ver registros pendientes** abre Jornada de hoy con el filtro de pendientes activado. Desactiva **Mostrar solo citas pendientes** para consultar todos los registros.

## Acciones directas

Agenda destaca el horario sugerido como resultado de la heurística constructiva. Las alternativas se presentan en tarjetas con hora, cabina y duración. **Alternativas a mostrar** permite elegir de 0 a 12 (inicialmente 3), sin repetir la búsqueda. Pulsa **Elegir esta alternativa** y después **Confirmar cita** para reservarla. En una misma cabina, las opciones mostradas se separan al menos 30 minutos para facilitar la elección. Los campos **Desde** y **Hasta** del formulario principal delimitan la ventana en la que debe caber la cita completa. La selección visual no modifica la recomendación ni el orden calculado por la heurística. El cronograma marca las medias horas y cada bloque conserva sus horas exactas.

El bloque reservado se calcula como **alistamiento + duración habitual + limpieza y preparación de la máquina depiladora láser después de cada uso**, este último tiempo únicamente cuando el procedimiento usa láser. El total se redondea hacia arriba al minuto entero. Ya no se solicita variación del procedimiento ni factor de seguridad. Las citas existentes conservan sus horarios y minutos reservados, incluidos los usados al comparar políticas. Las sugerencias de duración se basan en la media de los servicios reales atendidos.

En **Ajustes del centro → Recursos → Pausas del centro**, agrega una pausa con el nombre **Almuerzo**, elige la cabina en **Aplicar a** y define inicio y fin. Puedes registrar horarios diferentes para cada cabina. **Todo el centro** bloquea las tres cabinas. Las pausas de cabinas distintas pueden coincidir; las de una misma cabina no pueden cruzarse. El cronograma muestra cada pausa en su cabina, sin bloquear la máquina láser de las demás.

Estas pausas se repiten diariamente y se guardan con las reglas de cada jornada al agendarla. Editarlas afecta a jornadas nuevas; las agendas ya construidas conservan su configuración original. Las pausas antiguas continúan aplicándose a todo el centro hasta que las edites.

Si modificaste las pausas después de agendar, **Agenda → Agenda del día** muestra **Aplicar pausas actuales a esta jornada**. La acción actualiza únicamente las pausas de una jornada abierta, comprobando el horario y las citas ya confirmadas. Si hay cruces, informa el problema y conserva la agenda anterior. Las jornadas cerradas mantienen sus pausas históricas. En **Cierre del día → Planeado vs. real**, las pausas se representan en las filas programadas de las cabinas correspondientes; no se registran como servicios reales.

Para agendar una cita, completa el nombre y el teléfono del cliente. Ambos campos son obligatorios.

Pulsa el botón de la acción para cancelar por tolerancia, registrar una inasistencia, cerrar o reabrir una jornada, y calcular con los pesos vigentes. Los botones se habilitan cuando los datos permiten realizar la acción.

En Historial, selecciona el archivo y pulsa **Restaurar y reemplazar base de datos**. La restauración conserva una copia automática de la base anterior. Las opciones **Activo** y **Requiere máquina láser** se editan mediante interruptores en Ajustes del centro.

## Comparar políticas de asignación

Abre **Comparación de políticas de asignación**, elige una jornada cerrada y evaluada y pulsa **Comparar políticas**. Consulta la referencia real, la tabla de las cinco políticas y los gráficos. Elige una política para ver su agenda y las citas que no pudo ubicar. Descarga Excel o CSV para conservar el resumen y las asignaciones. Las comparaciones guardadas se pueden consultar de nuevo.

Si se informa que falta una ventana original, recupera ese dato del registro original de la solicitud. Los tiempos pendientes no se completan automáticamente. Las cancelaciones previas se cuentan aparte.

1. Abre **Ajustes del centro** y define el horario y los tiempos de los tratamientos.
2. En **Agenda**, elige fecha y tratamiento. Compara la propuesta con la rejilla. Confirma la cita cuando hayas elegido el horario.
3. Arrastra la barra de la maqueta para recorrer el día. Usa las flechas para avanzar o retroceder cinco minutos y Re Pág o Av Pág para saltar una hora. **Ahora** sigue el reloj de Bogotá.
4. Selecciona la etiqueta de una cabina para consultar sus citas. En **Jornada de hoy**, registra llegada, inicio y fin. En **Jornadas anteriores**, selecciona la fecha y activa la repetición.
