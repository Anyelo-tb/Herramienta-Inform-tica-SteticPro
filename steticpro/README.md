# SteticPro

Aplicación interna para programar citas y evaluar agendas de Punto Láser Center S.A.S.

## Estado actual

**Fase 3 — Agenda integrada.** La aplicación integra Configuración, el motor de planeación puro y la pantalla Agenda. Agenda muestra la recomendación Best-Fit/Least-Loaded, alternativas factibles, vista previa, línea de tiempo de las tres cabinas y la máquina láser, confirmación y cancelación.

Las jornadas congelan un snapshot JSON de parámetros, procedimientos, buffers y cabinas al confirmar la primera cita. Las confirmaciones revalidan la disponibilidad dentro de una transacción SQLite. Los módulos de ejecución real, evaluación y simulación corresponden a fases posteriores.

## Requisitos

- Python 3.11 a 3.15.
- Git, si se desea trabajar con el repositorio remoto.

## Instalación local

Desde la carpeta del proyecto:

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Ejecutar la aplicación

```bash
streamlit run app.py
```

Streamlit mostrará la dirección local en la terminal y abrirá la aplicación en el navegador. La navegación lateral incluye la página **Configuración**.

## Ejecutar pruebas

```bash
python -m pytest
```

La suite incluye pruebas de configuración/base de datos y pruebas puras del motor en `engine/tests/`. Las fixtures numéricas del motor están marcadas como **solo de prueba**; no son parámetros aprobados del negocio. Las pruebas de base de datos usan una base temporal y no modifican la base de datos local de la aplicación.

## Base de datos

La primera ejecución crea `data/steticpro.sqlite3`. La carpeta `data/` está excluida de Git para evitar publicar bases de datos o información operativa.

Para utilizar otra ruta local, define `STETICPRO_DB_PATH` antes de iniciar la aplicación.

El esquema actual es la versión 3. Las migraciones agregan `bloques_buffer` (Fase 1) y las tablas `clientes`, `jornadas` y `citas` (Fase 3); se aplican automáticamente sobre bases de fases anteriores.

Tablas:

- `parametros`: apertura, cierre, `k`, `δ`, `τ`, grilla y pesos. Los campos comienzan en `NULL`.
- `procedimientos`: catálogo inicial de la sección 5.2. Se precargan únicamente nombre, categoría, `μ` y el indicador de uso de máquina; `σ` y `ρ` permanecen en `NULL`.
- `cabinas`: cabinas 1, 2 y 3; el nombre de la colaboradora queda vacío.
- `bloques_buffer`: bloques de tiempo configurados por el usuario para el horario general. No se precargan buffers.
- `clientes`: nombre obligatorio y teléfono opcional.
- `jornadas`: fecha, estado y snapshot de configuración del día.
- `citas`: cliente, procedimiento, inicio relativo a la apertura, cabina, duración reservada, estado, origen y registro de decisión.

Los procedimientos se pueden editar, crear y desactivar. La desactivación conserva el registro; no se elimina físicamente del catálogo. En los procedimientos nuevos, el uso de la máquina debe definirse explícitamente.

## Reglas del módulo de configuración

- Los horarios se introducen en formato estricto `HH:mm` de 24 horas.
- El horario general admite apertura y cierre el mismo día; no se ha añadido soporte para jornadas que crucen medianoche.
- Los bloques buffer deben tener duración positiva, estar dentro del horario cuando ambos extremos están definidos y no cruzarse entre sí.
- Un cambio de apertura o cierre se rechaza si deja un buffer existente fuera del horario.
- Los parámetros numéricos vacíos se guardan como `NULL`; no se sustituyen por valores supuestos.
- Los valores numéricos aceptan punto o coma como separador decimal.
- `ρ` se configura por procedimiento. La vista previa de `Δ` aparece solo cuando están definidos todos sus componentes. Cuando `g` está definido, la pantalla muestra también el bloque ajustado hacia arriba al siguiente múltiplo de la grilla; la planeación efectiva se realiza desde el motor de la Fase 2.
- Los buffers tienen una configuración general común a todos los días; no se implementaron calendarios por día de la semana.
- Para agendar se requieren apertura, cierre, `k`, grilla `g`, `δ` cuando hay procedimientos activos con máquina, y `μ`, `σ`, `ρ` del procedimiento seleccionado.
- Para evaluar se requieren `τ` y los pesos `w1`, `w2`, `w3`.

## Decisiones de arquitectura

- Streamlit constituye la interfaz; no se incorpora una API separada en esta versión.
- SQLite se utiliza mediante la biblioteca estándar `sqlite3`.
- La lógica de persistencia está separada en `repositories/`; las validaciones y reglas de configuración viven en `services/`.
- `engine/` permanece separado de Streamlit y SQLite; recibe datos y parámetros y devuelve resultados deterministas.
- Los archivos de base de datos quedan fuera del repositorio Git.
- La referencia horaria de la aplicación es `America/Bogota`.

## Alcance y seguridad de datos

Esta versión está pensada para ejecución local en el computador de la sede. No subas a GitHub la base de datos real ni información identificable de clientes. El repositorio debería mantenerse privado si contiene documentación interna del negocio.

El despliegue en un servicio alojado no se configura en esta fase: antes de usar información operativa en la nube habrá que definir persistencia y acceso. GitHub es el repositorio del código, no el lugar donde se ejecuta la aplicación.


## Reglas del módulo Agenda (Fase 3)

- La fecha de la jornada se selecciona desde la interfaz; las horas de preferencia y de agenda se muestran en `HH:mm`.
- Una cita corresponde a un solo procedimiento. El cliente se registra con nombre obligatorio y teléfono opcional.
- La Agenda no permite buscar disponibilidad cuando faltan parámetros globales o del procedimiento seleccionado.
- Se muestra una recomendación y hasta el número de alternativas elegido por la colaboradora. El control de alternativas propone 3 como valor de interfaz indicado en la especificación; no es un parámetro matemático.
- Los días futuros solo se consultan cuando la colaboradora introduce explícitamente cuántos días desea revisar; no se fija un horizonte oculto.
- La confirmación vuelve a ejecutar la heurística dentro de una transacción SQLite para rechazar una franja que haya quedado ocupada desde la búsqueda.
- La primera cita confirmada de una fecha crea la jornada y congela un snapshot JSON de parámetros, procedimientos, buffers y cabinas. Las citas siguientes de esa jornada utilizan el mismo snapshot.
- Cancelar una cita conserva el registro histórico y libera su bloque para nuevas recomendaciones. No se permite cancelar desde Agenda una jornada que ya no esté abierta.
- Los registros de citas son datos operativos. La base SQLite local no debe subirse a GitHub.
