---
name: SteticPro
description: Gestión visual de Punto Láser
colors:
  primary: "#1a4be0"
  primary-hover: "#153bb3"
  ink: "#111111"
  muted: "#555b66"
  page: "#f6f8fc"
  surface: "#ffffff"
  surface-warm: "#edf2ff"
  border: "#d7dce5"
  nav: "#1e2d45"
  nav-text: "#f5f7fc"
  selected: "#dfe8ff"
  focus: "#1a4be0"
  button-secondary: "#33496b"
  button-secondary-hover: "#243752"
typography:
  display:
    fontFamily: "Urbanist, system-ui, sans-serif"
    fontSize: "3.4rem"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.035em"
  body:
    fontFamily: "Nunito, system-ui, sans-serif"
rounded:
  control: "8px"
  form: "12px"
spacing:
  mobile: "1rem"
  desktop: "3rem"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    height: "44px"
  button-secondary:
    backgroundColor: "{colors.button-secondary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    height: "44px"
---
# Interfaz de SteticPro

## Overview

La interfaz sirve al personal de recepción que agenda, registra servicios y revisa jornadas. Su carácter gráfico se apoya en azul intenso, letras geométricas y la distribución real de tres cabinas. Inicio reúne fecha, reservas por cabina, vista del centro y citas de la jornada. La identidad es expresiva, con controles estables y legibles para el trabajo diario.

## Colors

Azul para acciones, selección y cabecera de recepción. Blanco y gris claro organizan las superficies. El tono melocotón acompaña estados vacíos y recursos de máquina. Los valores reutilizables se definen en static/tokens.css, se inyectan en la página y se importan en el iframe. El texto secundario oscuro se usa sobre superficies claras, incluido el desplegable de preferencias.

## Typography

Urbanist identifica los títulos, la marca y los números de cabina. Nunito acompaña controles y datos. El título de recepción utiliza 5.5rem en escritorio y 3.5rem en móvil. Los títulos de módulo utilizan 3.4rem y 2.5rem respectivamente. El contenido tiene un ancho máximo de 1560px y márgenes de 2.5rem en escritorio y 1rem en móvil.

Las fuentes locales usan font-display swap. Los datos horarios utilizan cifras tabulares.

## Layout

Las pantallas largas utilizan dos o tres pestañas principales. Los nombres expresan tareas o contenido, y los selectores de fecha comunes se ubican antes de las pestañas. Los estados de procedimientos se consultan mediante un filtro dentro de Tratamientos para evitar niveles de pestañas anidados. Inicio conserva sus accesos directos.

Cierre del día utiliza una página vertical con paneles sucesivos para el resumen, los detalles y el cronograma, de acuerdo con la preferencia del usuario para este módulo.

El menú agrupa atención diaria, resultados y administración. La marca se compone en dos líneas. Las preferencias de visualización viven en un desplegable. Inicio abre con la fecha y el título sobre azul, seguido por la vista interactiva del centro a todo el ancho y después el resumen real de reservas de cada cabina. Las cantidades expresan citas confirmadas y minutos reservados. La próxima cita, el progreso y los recordatorios aparecen después de la vista del centro. Las citas se listan debajo del cronograma de Agenda del día, con el formato compacto de hora, cliente, tratamiento, número diario y cabina, junto al botón de cancelación. Agenda delimita el formulario con una superficie azul clara y ofrece los ajustes guardados en un desplegable. Jornada de hoy conserva el registro por cita.

Los cronogramas y tablas presentan datos reales guardados. Las transiciones de controles son breves y se desactivan con la preferencia de movimiento reducido.

El cronograma ofrece una rejilla temporal con cabeceras fijas, líneas horarias finas y bloques de color sólido con texto blanco. Los bloques separan la hora y el tratamiento. Las citas usan azul #2855c5, la máquina láser terracota #a84916 y las pausas gris azulado #52627a; la leyenda reproduce estos colores. La rejilla tiene desplazamiento vertical interno hasta 680px de altura. Los bloques pequeños mantienen su duración proporcional y muestran su contenido completo al recibir foco de teclado.

En móvil el cronograma permite desplazarse horizontalmente entre las cabinas y la máquina láser, conservando la columna horaria visible. La altura del visor se limita a 560px. Los enlaces de los bloques conservan el acceso a los detalles de las citas.

## Elevation & Depth

Las secciones se agrupan en paneles blancos con bordes discretos sobre un fondo gris azulado. Los botones usan rellenos sólidos y una sombra suave de 2px para distinguir la superficie de acción. Los paneles mantienen una presentación plana.

## Shapes

Los formularios utilizan esquinas suaves de 12px, los paneles de sección 14px y los controles 8px. Los botones tienen una altura mínima de 44px.

## Components

Los botones principales usan azul intenso y los secundarios azul oscuro, ambos con texto blanco y peso fuerte. Los enlaces a páginas dentro del contenido reciben el mismo tratamiento de acción secundaria. Los controles de navegación lateral conservan sus estados propios. Las acciones responden a hover, pulsación y foco visible.

Los paneles agrupan tareas completas, incluyendo ajustes, resumen de evaluación, detalles por cabina y cita, resultados simulados, cronograma, validación y respaldos. Los formularios y desplegables internos usan un fondo tenue para distinguir la edición de la lectura.

El menú utiliza enlaces nativos con aria-current para la página activa. La maqueta conserva los botones de cabina durante la reproducción para mantener el foco. El botón de reproducción cambia su nombre accesible y estado al pausar. En Recepción, la maqueta inicia en 3D tanto en escritorio como en móvil. En las demás vistas, el plano simple se muestra primero en móvil o con movimiento reducido. Three.js se carga cuando se activa el modo 3D. Un fallo de carga mantiene el plano disponible. El arrastre horizontal de la escena admite desplazamiento vertical de la página y limpia su estado al cancelar, perder captura o perder foco de ventana.

## Do's and Don'ts

Usar los colores compartidos al ampliar el cronograma o la maqueta. Mantener los nombres accesibles sincronizados con las acciones. Conservar una alternativa legible para citas breves y nombres largos. Verificar teclado y móvil al cambiar la escena.

### Alternativas de Agenda

El horario sugerido usa un panel azul claro con el origen explícito en la heurística constructiva, hora de mayor tamaño, cabina y duración. Las alternativas usan tarjetas blancas en filas de hasta tres columnas que se apilan en móvil. Cada tarjeta tiene un botón nativo de selección; el borde y el texto del botón indican la opción elegida. La confirmación es una acción posterior única. El conteo de combinaciones factibles y el control de cantidad preceden a los horarios. El control cambia solo la selección visual de alternativas y mantiene intacto el resultado del motor.
