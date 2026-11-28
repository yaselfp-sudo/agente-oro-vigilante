# AGENTE ORO VIGILANTE v0.5 — Carga de XAUUSD D1 (28 nov. 2026)

**Solo investigación. Sin órdenes, paper trading ni rentabilidad demostrada.**

## Datos utilizados

- Archivo: `data/thirdparty/XAUUSD_2026_daily_ohlcv.csv`.
- Fuente de publicación: https://github.com/Touhid-HZ/xauusd-tick-data-2026/blob/main/data/daily/XAUUSD_2026_daily_ohlcv.csv
- Fuente original alegada por el repositorio: Dukascopy Bank SA; **sin comprobación directa contra Dukascopy**, contrato real o bróker.
- Producto: cotizaciones **XAU/USD spot OTC, precio medio derivado de bid y ask según su publicador**. No confundir con futuro GC=F, ni con cotizaciones efectivamente ejecutables.
- Fechas: 2026-01-01 a 2026-11-22 UTC. Total **278** sesiones/días de cotización.
- Controles básicos de los 278 registros: 0 anomalías de precio/orden temporal en las columnas OHLC; gap calendario máximo 3 días; 47 barras dominicales (habitualmente sesión parcial).
- Repetición histórica: el tramo de noviembre ya se estudió anteriormente; **no es conjunto de validación nuevo**.
- Última fecha del archivo **22 nov. 2026**, anterior al 28 nov.: no hay señal actual válida. La política operativa sigue en `NO_OPERAR`.

## Clasificación descriptiva de toda la muestra

Se recalcularon indicadores **EMA20, EMA50, ATR14** y ruptura de extremos de las 20 velas **anteriores**, siempre con los cierres conocidos en cada fecha. Se respetan los umbrales de `regimen_v05.py` y se tratan los fines de semana D1 como pausas, sin inventar velas.

| Etiqueta | Días / barras |
|---|---:|
| Sin clasificar (calentamiento, menos de 99 barras) | 98 |
| Tendencia bajista | 80 |
| Tendencia alcista | 13 |
| Lateral | 3 |
| Indefinido | 84 |
| **Total** | **278** |

Estas etiquetas **no** indican una ganancia/pérdida ni un número de operaciones.

## Noviembre: puntos relevantes

| Fecha UTC | Cierre USD | Régimen | Ruptura |
|---|---:|---|---|
| 2026-11-09 | 4.138,981 | INDEFINIDO | NINGUNA |
| 2026-11-13 | 3.883,880 | TENDENCIA_BAJISTA | NINGUNA |
| 2026-11-18 | 3.740,339 | TENDENCIA_BAJISTA | BAJISTA |
| 2026-11-19 | 3.607,467 | TENDENCIA_BAJISTA | BAJISTA |
| 2026-11-20 | 3.538,350 | TENDENCIA_BAJISTA | BAJISTA |
| 2026-11-22 | 3.584,503 | TENDENCIA_BAJISTA | NINGUNA |

A la última sesión del conjunto (22 de noviembre): EMA20 ~3.857,735, EMA50 ~4.008,955, ATR14 ~84,892 USD. El precio se situó por debajo de ambas medias. **No** se concluye de ello que una posición corta sea viable ni rentable.

## Limitaciones y política de seguridad

1. Los datos provienen de un tercero y no se han verificado de forma independiente; el contraste con otras fuentes puede mostrar diferencias materiales.
2. Los precios diarios UTC no reflejan necesariamente la hora exacta del cierre de la sesión, y las barras de domingo son parciales.
3. La fuente no incluye la última semana completa de noviembre; los resultados son **retrospectivos y desactualizados**.
4. No se han elegido entradas, salidas, stops, spread real, préstamo/apalancamiento, financiación ni lotaje. **Sin backtest de rentabilidad**.
5. No evaluar un sistema usando la caída conocida de noviembre como si se tratase de una predicción sin conocimiento futuro.
6. Para ejecutar y regenerar las cifras en un entorno con Python/pandas/numpy:

```bash
python -m unittest discover -s tests -p 'test_*v05.py' -v
python ingesta_xauusd_v05.py --csv data/thirdparty/XAUUSD_2026_daily_ohlcv.csv --out salidas/ingesta_v05
```

La ingesta genera `reporte_d1_v05.json` y `clasificaciones_d1_v05.csv` **localmente**, con el hash SHA-256 y el estado de antigüedad. No publica automáticamente órdenes o posiciones.