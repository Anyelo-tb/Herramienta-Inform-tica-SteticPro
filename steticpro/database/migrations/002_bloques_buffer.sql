-- Fase 1: bloques buffer editables para un horario general.
-- Se almacenan como HH:mm de reloj; el motor los convertirá a minutos desde apertura.
CREATE TABLE IF NOT EXISTS bloques_buffer (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    etiqueta TEXT NOT NULL CHECK (length(trim(etiqueta)) > 0),
    inicio_hora TEXT NOT NULL,
    fin_hora TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_bloques_buffer_horario
    ON bloques_buffer (inicio_hora, fin_hora);
