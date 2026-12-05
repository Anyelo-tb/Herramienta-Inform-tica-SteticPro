# SteticPro

Aplicación interna para programar citas y evaluar agendas de Punto Láser Center S.A.S.

## Estado actual

**Fase 2 — Motor de planeación.** La aplicación conserva el módulo de configuración de la Fase 1 y `engine/` ya incluye el cálculo del bloque reservado, los calendarios de cabinas y máquina, Best-Fit, Least-Loaded, alternativas factibles y búsqueda de fechas posteriores. El motor es código puro e inmutable, separado de Streamlit y SQLite.

La interfaz de Agenda, la persistencia de citas y los módulos de ejecución, evaluación y simulación corresponden a fases posteriores.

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

El esquema actual es la versión 2. La migración agrega la tabla `bloques_buffer` y se aplica automáticamente sobre una base Fase 0 existente.

Tablas:

- `parametros`: apertura, cierre, `k`, `δ`, `τ`, grilla y pesos. Los campos comienzan en `NULL`.
- `procedimientos`: catálogo inicial de la sección 5.2. Se precargan únicamente nombre, categoría, `μ` y el indicador de uso de máquina; `σ` y `ρ` permanecen en `NULL`.
- `cabinas`: cabinas 1, 2 y 3; el nombre de la colaboradora queda vacío.
- `bloques_buffer`: bloques de tiempo configurados por el usuario para el horario general. No se precargan buffers.

Los procedimientos se pueden editar, crear y desactivar. La desactivación conserva el registro; no se elimina físicamente del catálogo. En los procedimientos nuevos, el uso de la máquina debe definirse explícitamente.

## Reglas del módulo de configuración

- Los horarios se introducen en formato estricto `HH:mm` de 24 horas.
- El horario general admite apertura y cierre el mismo día; no se ha añadido soporte para jornadas que crucen medianoche.
- Los bloques buffer deben tener duración positiva, estar dentro del horario cuando ambos extremos están definidos y no cruzarse entre sí.
- Un cambio de apertura o cierre se rechaza si deja un buffer existente fuera del horario.
- Los parámetros numéricos vacíos se guardan como `NULL`; no se sustituyen por valores supuestos.
- Los valores numéricos aceptan punto o coma como separador decimal.
- `ρ` se configura por procedimiento. La vista previa de `Δ` aparece solo cuando están definidos todos sus componentes. Cuando `g` está definido, la pantalla muestra también el bloque ajustado hacia arriba al siguiente múltiplo de la grilla; la planeación efectiva se implementará en la Fase 2.
- Los buffers tienen una configuración general común a todos los días; no se implementaron calendarios por día de la semana.
- Para agendar se requieren apertura, cierre, `k`, grilla `g`, `δ` cuando hay procedimientos activos con máquina, y `μ`, `σ`, `ρ` del procedimiento seleccionado.
- Para evaluar se requieren `τ` y los pesos `w1`, `w2`, `w3`.

## Decisiones de arquitectura

- Streamlit constituye la interfaz; no se incorpora una API separada en esta versión.
- SQLite se utiliza mediante la biblioteca estándar `sqlite3`.
- La lógica de persistencia está separada en `repositories/`; las validaciones y reglas de configuración viven en `services/`.
- `engine/` permanece separado de Streamlit y de SQLite. Todavía no contiene cálculos matemáticos de las fases posteriores.
- Los archivos de base de datos quedan fuera del repositorio Git.
- La referencia horaria de la aplicación es `America/Bogota`.

## Alcance y seguridad de datos

Esta versión está pensada para ejecución local en el computador de la sede. No subas a GitHub la base de datos real ni información identificable de clientes. El repositorio debería mantenerse privado si contiene documentación interna del negocio.

El despliegue en un servicio alojado no se configura en esta fase: antes de usar información operativa en la nube habrá que definir persistencia y acceso. GitHub es el repositorio del código, no el lugar donde se ejecuta la aplicación.
