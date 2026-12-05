---
name: SteticPro
description: Gestión visual de Punto Láser
colors:
  primary: "#753e4e"
  primary-hover: "#5c2e3b"
  ink: "#38272e"
  muted: "#76616a"
  page: "#fcf7f3"
  surface: "#ffffff"
  surface-warm: "#f5e8df"
  border: "#e4d6cf"
  nav: "#402b34"
  nav-text: "#fff1e8"
  selected: "#f2d9ca"
  focus: "#aa8242"
typography:
  display:
    fontFamily: "Jost, system-ui, sans-serif"
    fontSize: "2.5rem"
    fontWeight: 650
    lineHeight: 1.12
    letterSpacing: "-0.025em"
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
---
# Interfaz de SteticPro

## Overview

La interfaz sirve al personal de recepción que agenda, registra servicios y revisa jornadas. El rediseño favorece una superficie amplia y visual, con la vista del centro como elemento principal de Inicio, de acuerdo con la preferencia del usuario.

## Colors

Vino para acciones y navegación, fondos piel y superficies blancas. Los valores reutilizables se definen en static/tokens.css, se inyectan en la página y se importan en el iframe. El texto secundario oscuro se usa sobre superficies claras, incluido el desplegable de preferencias.

## Typography

Jost identifica los títulos y la marca. Nunito acompaña controles y datos. Los títulos principales usan 2.5rem en escritorio y 2rem en móvil. El contenido tiene un ancho máximo de 1480px y márgenes de 3rem en escritorio y 1rem en móvil.

Las fuentes locales usan font-display swap. Los datos horarios utilizan cifras tabulares.

## Layout

El menú agrupa atención diaria, resultados y administración. Las preferencias de visualización viven en un desplegable. Inicio reúne la vista interactiva del centro y una lista de citas confirmadas a su derecha. Cada fila muestra hora, cliente, tratamiento, número diario y cabina. En móvil ambos componentes se apilan. Agenda conserva el formulario de programación como componente principal y Jornada de hoy conserva el registro por cita.

Los cronogramas y tablas presentan datos reales guardados. Las transiciones de controles son breves y se desactivan con la preferencia de movimiento reducido.

El cronograma ofrece una rejilla temporal en escritorio y una lista por recurso, abierta inicialmente, con las horas completas y enlaces a las citas. Por debajo de 600px se muestra la lista. Los bloques pequeños mantienen su duración proporcional y se consultan mediante la lista.

## Elevation & Depth

Las superficies se distinguen por color y bordes discretos. Los componentes compartidos utilizan superficies planas.

## Shapes

Los formularios utilizan esquinas suaves de 12px y los controles 8px. Los botones tienen una altura mínima de 44px.

## Components

El menú utiliza enlaces nativos con aria-current para la página activa. La maqueta conserva los botones de cabina durante la reproducción para mantener el foco. El botón de reproducción cambia su nombre accesible y estado al pausar. En móvil y con movimiento reducido, el plano simple se muestra primero. Three.js se descarga al solicitar 3D. Un fallo de carga mantiene el plano disponible. El arrastre horizontal de la escena admite desplazamiento vertical de la página y limpia su estado al cancelar, perder captura o perder foco de ventana.

## Do's and Don'ts

Usar los colores compartidos al ampliar el cronograma o la maqueta. Mantener los nombres accesibles sincronizados con las acciones. Conservar una alternativa legible para citas breves y nombres largos. Verificar teclado y móvil al cambiar la escena.
