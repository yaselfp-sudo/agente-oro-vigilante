# AGENTE ORO VIGILANTE v0.5: ingesta histórica M5/H1/H4/D1

**Objetivo:** disponer de un pipeline reproducible para XAUUSD OTC, exclusivamente en modo investigación, sin operaciones de mercado. **No hay estrategia validada ni beneficio demostrable.**

## Fuente y ejecución

- Fuente primaria: feed histórico público atribuido a Dukascopy, descargado por `dukascopy-node@1.51.1`, modo `bid`, CSV Unix epoch milisegundos UTC. No es `GC=F`, DXY, precio medio ni el precio de ejecución del bróker.
- Documentación: https://www.dukascopy-node.app/instrument/xauusd ; CLI https://www.dukascopy-node.app/config/cli ; formato https://www.dukascopy-node.app/output-formats
- M5: 2026-11-01 a 2026-11-27 (fecha final EXCLUSIVA 2026-11-28).
- H1: desde 2026-10-01. H4: desde 2026-08-01. D1: desde 2026-01-01. Todos terminan antes de 2026-11-28 UTC.
- Se ejecuta con GitHub Actions `.github/workflows/xauusd-v05-multitimeframe.yml`. El artifact temporal `xauusd-v05-bid-mtf-snapshot` conserva la descarga y análisis (30 días); no se publican archivos con claves.
- Código: `ingesta_multitemporal_v05.py` y `regimen_v05.py`. El analizador **no tiene acceso a cuentas** y nunca llama a un bróker.

## Calidad y trazabilidad

1. Validar OHLC positivos, finitos, high/low, tiempo de apertura exacto en rejilla UTC, secuencia ascendente, duplicados y velas cerradas al `as_of`.
2. No rellenar faltantes. Para intradía aceptar solo pausas esperadas viernes/sábado a domingo/lunes inferiores a 76 horas; huecos faltantes durante días laborables **bloquean** la etiqueta.
3. Evaluar comparabilidad M5 frente a H1/H4 mediante agregados M5 **completos**; registrar discrepancias de OHLC sin ajustar datos. M5/H1/H4 se descargan del mismo feed, no prueba de corroboración independiente.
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