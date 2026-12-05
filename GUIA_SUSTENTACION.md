# Mostrar el centro

## Comparación de políticas

Las cinco políticas procesan las mismas solicitudes en orden de confirmación por ID, sin permutaciones. Best-Fit desempata por carga reservada, inicio y cabina. First-Fit prioriza cabina y luego inicio. Earliest-Fit prioriza inicio y cabina. Least-Loaded prioriza carga reservada, cabina y luego inicio. Worst-Fit prioriza el mayor sobrante, inicio y cabina.

Cada reconstrucción conserva las ventanas y duraciones reservadas históricas. El simulador reutiliza los desfases de llegada y duraciones reales, libera la máquina al terminar el servicio más δ y calcula los resultados con la función objetivo existente. Una agenda incompleta conserva las asignaciones anteriores y carece de métricas comparables. La referencia real procede de la evaluación guardada.

Utiliza una base con datos ficticios. Activa **Notación técnica** para acompañar los nombres de los indicadores con sus símbolos. **Ocultar nombres en la maqueta** sustituye los nombres de clientes dentro de la escena. Las pantallas operativas y las exportaciones siguen mostrando los datos registrados.

Compara la propuesta de Agenda con la columna de la máquina láser en la rejilla. Recorre dos usos sucesivos en cabinas distintas para mostrar el desplazamiento. En **Cierre del día**, compara la repetición con el detalle de las horas registradas. En **Comparación de políticas de asignación**, compara los puntajes y las agendas que generó cada política.

## Contraste del tema

| Texto | Fondo | Contraste |
|---|---|---:|
| #302617 | #FFFFFF | 14.84:1 |
| #302617 | #F6F2EC | 13.31:1 |
| #FFFFFF | #8F6A2A | 4.93:1 |
| #302617 | #E9C87C | 9.20:1 |
