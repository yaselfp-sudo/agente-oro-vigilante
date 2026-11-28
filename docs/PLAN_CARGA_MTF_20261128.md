# AGENTE ORO VIGILANTE v0.5: ingesta histórica M5/H1/H4/D1

**Objetivo:** disponer de un pipeline reproducible para XAUUSD OTC, exclusivamente en modo investigación, sin operaciones de mercado. **No hay estrategia validada ni beneficio demostrable.**

## Fuente y ejecución

- Fuente primaria: archivo público `Touhid-HZ/xauusd-tick-data-2026` que atribuye sus ticks a Dukascopy, sin verificación directa contra el banco. Al intentar `dukascopy-node@1.51.1` desde GitHub Actions el feed devolvió **HTTP 403** (28 noviembre). En su lugar descargamos las semanas 40–47 (.csv.gz) de GitHub, validamos cantidad y tamaño contra `DATA_STATUS.json`, y reconstruimos M5 BID. H1/H4 se agregan de M5 (no constituyen corroboración independiente). D1 usa el CSV MID ya publicado, no se convierte artificialmente a BID.
- Documentación: https://www.dukascopy-node.app/instrument/xauusd ; CLI https://www.dukascopy-node.app/config/cli ; formato https://www.dukascopy-node.app/output-formats
- M5: tick archive disponible de 2026-10-01 hasta 2026-11-22, **no 27 de noviembre**. La fuente aún no publicó las últimas sesiones.
- H1 y H4 se agregan usando las mismas barras M5 del archivo público desde 2026-10-01. D1 MID desde 2026-01-01 a 2026-11-22, fuente distinta en el sentido de cotización (MID vs BID).
- Se ejecuta con GitHub Actions `.github/workflows/xauusd-v05-multitimeframe.yml`. El artifact temporal `xauusd-v05-historic-mtf-tick-archive` conserva la descarga y análisis (30 días); no se publican archivos con claves.
- Código: `rehidratar_archivo_ticks_v05.py`, `ingesta_multitemporal_v05.py` y `regimen_v05.py`. El analizador **no tiene acceso a cuentas** y nunca llama a un bróker.

## Calidad y trazabilidad

1. Validar OHLC positivos, finitos, high/low, tiempo de apertura exacto en rejilla UTC, secuencia ascendente, duplicados y velas cerradas al `as_of`.
2. No rellenar faltantes. Para intradía aceptar pausas semanales viernes/sábado a domingo/lunes inferiores a 76 horas **y** las pausas de mantenimiento diarias observadas: en octubre 2026 de 21:00 a 22:00 UTC y en noviembre de 22:00 a 23:00 UTC. Solo se autorizan los saltos exactos de horas de apertura correspondientes; cualquier otro hueco laborable **bloquea** la etiqueta.
3. Comprobar la aritmética de H1/H4 agregadas desde M5 **completos**; estos checks no son verificación de fuente independiente. D1 MID no es una cotización BID. El archivo no cubre 23–27 noviembre.
4. Generar informe JSON con SHA-256 por descarga y clasificaciones `NO_OPERAR`; generar CSV normalizados para auditoría.
5. Reproducir los cortes históricos del 9, 13, 18, 20 y 27 de noviembre sin utilizar velas posteriores.
6. Si faltan archivos, muestras o cotizaciones actualizadas, declarar error o `DATOS_ANTIGUOS`, nunca inventar una señal.

**Importante:** una descarga del feed público, aunque temporalmente coherente, no certifica calidad independiente del origen ni precio ejecutable bid/ask. No se han fijado condiciones de entrada, salida, comisiones, riesgo, capacidad de venta en corto o rentabilidad. El desplome de noviembre ya fue inspeccionado, así que no constituye una prueba fuera de muestra.

## Reproducción local, con los CSV originales disponibles

```bash
python -m unittest discover -s tests -p 'test_*v05.py' -v
python ingesta_multitemporal_v05.py --input-dir datos_mtf --out salidas/multitemporal_v05
```

No se activa ningún calendario automático de descargas; una ejecución de Actions conserva la muestra en artefactos temporales y admite nueva ejecución manual.