-- Fase 4: tiempos y estados de ejecución real, con auditoría de cierre/reapertura.
ALTER TABLE jornadas ADD COLUMN cerrada_en TEXT NULL;
ALTER TABLE jornadas ADD COLUMN reabierta_en TEXT NULL;
ALTER TABLE jornadas ADD COLUMN reaperturas INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS ejecuciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cita_id INTEGER NOT NULL UNIQUE,
    llegada_real TEXT NULL,
    inicio_real TEXT NULL,
    fin_real TEXT NULL,
    cabina_real INTEGER NULL,
    estado_final TEXT NULL CHECK (
        estado_final IS NULL OR estado_final IN (
            'atendida', 'no_asistio', 'cancelada_tolerancia', 'cancelada_previa'
        )
    ),
    notas TEXT NULL,
    registrado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (cita_id) REFERENCES citas(id) ON DELETE RESTRICT,
    FOREIGN KEY (cabina_real) REFERENCES cabinas(id) ON DELETE RESTRICT,
    CHECK (
        estado_final != 'atendida' OR (
            llegada_real IS NOT NULL AND inicio_real IS NOT NULL
            AND fin_real IS NOT NULL AND cabina_real IS NOT NULL
        )
    ),
    CHECK (
        estado_final = 'atendida' OR (inicio_real IS NULL AND fin_real IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_ejecuciones_estado
    ON ejecuciones (estado_final);
