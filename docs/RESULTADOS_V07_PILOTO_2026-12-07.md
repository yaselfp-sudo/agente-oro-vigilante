# v0.7 — resultado piloto, 7 diciembre 2026

**NO_OPERAR — no aprobado.** 20 días de prueba del 5 al 30 de octubre de 2026; 21 archivos diarios únicos incluyendo calentamiento, 28.315 barras M1, cero archivos con errores de formato detectados. Protocolo congelado en 0629b2fd602310c7bfe4123891c20ae46ac64207; motor utilizado 4a02493d37be2b28f50848c50916629f01c7a966. Nueve grupos de escenarios sintéticos ejecutados con éxito; no se ejecutó el resto de la suite del repositorio.

| Variante | Operaciones | Retorno coste 0,50 USD/oz | Retorno coste 1 USD/oz | Retorno coste 2 USD/oz | DD intradía base | PF base |
|---|---:|---:|---:|---:|---:|---:|
| S01-00 | 3 | -0,566% | -0,598% | -0,638% | 0,947% | 0,034 |
| S01-02 | 1 | +0,0198% | +0,0115% | -0,0043% | 0,282% | N/D |
| S03-02 | 1 | +0,0198% | +0,0115% | -0,0043% | 0,282% | N/D |

S01-00: 16 días sin ruptura, un cruce en minuto inicial sin mínimo previo, dos stops y una salida temporal. S01-02 y S03-02: 17 días sin ruptura, dos días ya por encima del umbral, una salida temporal. S03 no rechazó ninguna entrada del control S01-02: por tanto no mostró valor incremental en este período. PF N/D porque no hubo pérdidas en esa única operación al coste base; no implica robustez. El coste cuádruple vuelve negativa esa operación. Cero entradas/stop ambiguas detectadas en estas tres operaciones S01-00 y una operación del control compartida con S03.

Resultados detallados y hashes fuente: docs/evaluaciones/validacion_v07_octubre_2026.json y cuatro bloques semanales. La composición escala capital, ganancias y pérdidas y combina DD intrabloque con picos anteriores y mínimos posteriores; el CLI puede ejecutar todo octubre sin dividirlo.

## Reproducción
Node.js, sin dependencias externas. Descargar los archivos diarios originales (2–30 octubre, laborables) de parshant65-lang/Gold-XAUUSD-1m-2020-2025-Historical-Data, ruta XAUUSD/1m/2026/10, comprobar hashes de blob y guardarlos en un directorio local.
```
node validacion_independiente_v07.js --selftest
node validacion_independiente_v07.js ruta/datos > resultado.json
```

## Limitaciones y siguiente puerta
No se recuperó la implementación exacta v0.6: estas estrategias son reconstrucciones con decisiones explícitas, no una réplica exacta. La fuente M1 es provisional; no se validó contra ticks originales. La ausencia de errores de formato no prueba completitud ni exactitud. Costes fijos aproximados; no spread bid/ask observado ni deslizamiento real. Exposición limitada a capital teórico fraccional, no demuestra disponibilidad de instrumento sin apalancamiento. Sin intervalos de confianza útiles por N insuficiente. No se contrató servicio, no se cursó orden, no se utilizó dinero real. No se ejecutó CI de pago.

Mantener reglas sin retoques. Recuperar código exacto de v0.6 y sus datos; cotejar la fuente de octubre con cotizaciones tick de Dukascopy, luego validar noviembre/diciembre y más años sin optimizar el horario. No iniciar ML hasta que exista una base reproducible y un conjunto suficiente de operaciones fuera de muestra (objetivo 300). No activar operativa.
