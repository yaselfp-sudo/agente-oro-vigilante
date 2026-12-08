# v0.7.1 — resultados tick, 8 diciembre 2026

**NO_OPERAR — no aprobado.** Motor de simulación bid/ask offline; diez grupos de pruebas sintéticas superados. No se ejecutó el resto de la suite del repositorio ni se utilizaron servicios pagados, broker o dinero real.

## Datos auditados
Fuente espejo declarada Dukascopy: https://github.com/Touhid-HZ/xauusd-tick-data-2026. Manifest blob 4c71f375ce41d334871f211e457249a89818c56c. Diez archivos únicos w40–w49, 21.176.664 filas de ticks, 168.752.564 bytes comprimidos. Se verificó CRC32, ISIZE, tamaño de archivo y recuento frente al manifest; identificadores Git blob en checkpoints. El acceso directo falló pero se resolvió descargando vía conector y descomprimiendo con tools/gzip_connector_v071.js. SHA-256 no calculado en este recorrido por conector; CLI local sí calcula SHA-256. No se contrastó aún contra el feed original del banco. Cero cotizaciones cruzadas o empates de timestamp detectados en los archivos auditados. No equivale a certificar toda la calidad de origen.

Octubre (comparación M1 ya examinada): 5–30 octubre, 20 laborables y 5.896.610 ticks del período. Reserva temporal: 2 noviembre–4 diciembre, 25 laborables y 14.579.286 ticks. Total 45 días / 20.475.896 ticks de evaluación, archivos adicionales incluyen calentamiento y domingos. Los mismos archivos w44 y w41 se procesaron más de una vez; sus ticks no se suman dos veces. El capital comienza en 10.000 USD en cada período/variante/escenario y es continuo dentro del período. El filtro VWAP es proxy HLC3 ponderado por recuento de ticks, no volumen negociado.

| Período | Variante | N | Spread observado, sin extra | Extra 0,50 USD/oz | Extra 1 USD/oz | Extra 2 USD/oz | DD base | PF base |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Octubre | S01-00 | 3 | -0,5734% | -0,5939% | -0,6142% | -0,6539% | 0,9247% | 0,0364 |
| Octubre | S01-02 | 1 | +0,0218% | +0,0134% | +0,0053% | -0,0102% | 0,2864% | N/D |
| Octubre | S03-02 | 1 | +0,0218% | +0,0134% | +0,0053% | -0,0102% | 0,2864% | N/D |
| Reserva | S01-00 | 7 | +3,1159% | +3,0525% | +2,9903% | +2,8689% | 1,3282% | 5,8756 |
| Reserva | S01-02 | 5 | +2,1507% | +2,1020% | +2,0543% | +1,9620% | 0,5555% | 8,6607 |
| Reserva | S03-02 | 5 | +2,1507% | +2,1020% | +2,0543% | +1,9620% | 0,5555% | 8,6607 |

Aciertos reserva 4/7 y 3/5. Las tres estrategias siguen positivas con 2 USD/oz adicionales a spread en reserva, pero no en octubre. N extremadamente pequeño; sin inferencia estadística concluyente. S03 acepta exactamente las mismas entradas que S01-02 en ambos períodos; no demostró valor incremental. No ajustar las reglas con base en estos resultados. Ninguna ambigüedad temporal de entrada/salida en las operaciones observadas. El stop del 12 octubre ejecutó pérdida del 0,50105% del capital pese a objetivo del 0,5%; spread entrada 2,24 USD/oz y salida 0,81 USD/oz; riesgo objetivo no garantía. Spread diario reportado ponderado por ticks de octubre 0,53255 USD/oz; 17 de 20 días con media >0,50; reserva 0,49593 USD/oz. No confundir spread diario medio con spread de ejecución.

## Reproducción
Código validacion_ticks_v071.js, protocolo docs/PROTOCOLO_V071_TICKS.md, auditoría spread docs/evaluaciones/auditoria_spread_v071.json, checkpoints docs/evaluaciones/v071_octubre_checkpoint_w40.json a w44 y v071_reserva_checkpoint_w44.json a w49. Cada checkpoint conserva estado y operaciones; w44 octubre y w49 reserva son finales. Se puede reproducir con Node local y archivos gzip cronológicos, sin dependencias.

## Puerta de decisión
No aprobada (objetivo 300 operaciones fuera de muestra, solo 7 y 5; no hay prueba de estabilidad, exactitud de v0.6 ni ejecución real). Código v0.6 exacto sigue sin recuperarse; reglas reconstruidas. La instantaneidad de fills, liquidez fraccional, costes adicionales hipotéticos y spread del proveedor no demuestran ejecución comercial sin apalancamiento. Para siguiente etapa, ampliar 2023–2025 y resto 2026 con protocolo congelado y etiquetas de fechas ya examinadas; separar auténtica muestra futura, auditar fuente y coste real de instrumento; evaluar bloques por régimen e intervalos de confianza. No IA hasta base suficiente y reproducible. Mantener NO_OPERAR.
