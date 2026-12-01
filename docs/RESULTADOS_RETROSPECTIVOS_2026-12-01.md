# Resultado verificado — investigación v0.5, 1 diciembre 2026

**NO_OPERAR. No se ha demostrado una estrategia rentable ni validación fuera de
muestra.** La evaluación reproducible está implementada, probada y ejecutada;
la validación con datos recientes verificables sigue bloqueada.

## Evidencia de ejecución

- [Código evaluado, commit 0734c455](https://github.com/yaselfp-sudo/agente-oro-vigilante/commit/0734c455aa8c0c55b3b4f684426e71649f68ebae).
- [Pipeline retrospectivo correcto](https://github.com/yaselfp-sudo/agente-oro-vigilante/actions/runs/46586514783):
  **59/59 pruebas v0.5**, 33 anteriores y 26 nuevas. No es el recuento de toda
  la suite de versiones antiguas del repositorio.
- [Pipeline multitemporal correcto](https://github.com/yaselfp-sudo/agente-oro-vigilante/actions/runs/46586514656).
- [Pipeline D1 correcto](https://github.com/yaselfp-sudo/agente-oro-vigilante/actions/runs/46586514580).
- Artefacto `xauusd-v05-retrospective-inspected-not-oos`, ID `15458060246`,
  disponible en la ejecución retrospectiva; caduca el 31 diciembre 2026.
- Los **97 JSON** descargados de Actions son idénticos al compararlos como
  objetos con los locales. Los cuatro CSV de señales son idénticos al normalizar
  los saltos de línea. Python 3.11/Linux y 3.14/Windows coinciden.
- SHA256 del `report.json` de Actions:
  `a5627bfd311b581d2306ab7673bbdb9835c3692d3df6b07d31827ca5f9587d74`.
- SHA256 del evaluador:
  `a658349531c0d3d20e65f880fe88fe443397d778e731d0a62dca9f330dc2321c`.
- SHA256 del ZIP original según GitHub:
  `4819750ad7f8c4787d9876c000225963dea3d6703600f21b777feb46e79dacf3`.

Los datos reconstruidos y los de Actions coinciden byte por byte con los cuatro
hashes del informe del 28 noviembre. Cobertura: M5 10.200, H1 850, H4 230, D1
278 barras. Procedencia atribuida a Dukascopy por un tercero, no autenticada
independientemente. Véase [protocolo y límites](PROTOCOLO_RETROSPECTIVO_V05.md).

## Cuándo describió la caída principal de noviembre

El comienzo se define retrospectivamente como el extremo de cierre anterior
a un descenso del 2 %. Cada marco tiene su propio extremo. Estas horas son
de disponibilidad al cierre, en UTC; no son las horas de una operación simulada.
La ejecución exigiría además una apertura posterior a la señal.

| Marco | Extremo de cierre retrospectivo | Primera clasificación bajista | Retraso |
|---|---|---|---:|
| M5 | 9 nov. 20:25 | 10 nov. 02:40 | 6 h 15 min |
| H1 | 9 nov. 21:00 | 10 nov. 18:00 | 21 h |
| H4 | 10 nov. 00:00 | 12 nov. 16:00 | 64 h |
| D1 | 10 nov. 00:00 | 14 nov. 00:00 | 96 h |

La observación final de H1/H4/D1 queda censurada al terminar el archivo; no se
afirma haber observado el final de esos movimientos. M5 también tiene otros
giros más cortos. En todo noviembre se identificaron 7/4/4/2 giros respectivos,
con 0/1/2/1 sin detección dentro del intervalo de observación. En ninguno de
estos giros había una clasificación coincidente ya presente en el extremo.

El extremo se reconoce como giro solo después. Detectar antes de la confirmación
del 2 % no prueba anticipación causal del pico. No son eventos equivalentes entre
marcos ni estimaciones de precisión predictiva. También se conserva una segunda
medición con anclas fijas de 12 barras para no depender de una única definición.

## Rentabilidad neta del proxy largo: noviembre inspeccionado

Ventana: 1 noviembre a 23 noviembre UTC, sin arrastrar posiciones de octubre.
Cada simulación parte de 10.000 USD. Se muestran todos los marcos y ambas reglas.
Base y estrés son **supuestos de costes**, no condiciones ejecutables verificadas.

| Marco | Regla | Operaciones cerradas | Neto base | Neto estrés |
|---|---|---:|---:|---:|
| M5 | Tendencia | 50 | −4,1823 % | −7,3399 % |
| M5 | Ruptura | 48 | −4,5940 % | −7,1464 % |
| H1 | Tendencia | 5 | +0,1035 % | −0,2248 % |
| H1 | Ruptura | 4 | −0,3131 % | −0,4239 % |
| H4 | Tendencia | 3 | −0,4090 % | −0,4469 % |
| H4 | Ruptura | 0 | 0 % | 0 % |
| D1 | Tendencia | 0 | 0 % | 0 % |
| D1 | Ruptura | 0 | 0 % | 0 % |

Las cantidades de operaciones coinciden entre escenarios, pero su tamaño puede
cambiar por la reserva de costes. La tendencia H1 gana apenas 10,35 USD en base
y pierde 22,48 USD en estrés: no justifica seleccionar esa estrategia como
ganadora. M5 tendencia acumula 518,49 USD de costes base y un drawdown de cierre
del 5,4079 %; M5 ruptura, 479,50 USD y 4,5940 %, respectivamente.

`NO_OPERAR` conserva 0 % en todos los marcos. Comprar y mantener pierde
7,6574 % en M5/H1, 7,6586 % en H4 y 7,8361 % en D1 bajo costes base.
Las diferencias reflejan temporalidad, cotización BID/MID y tenencia; no una
comparación entre instrumentos ejecutables idénticos. Cero operaciones no
constituye evidencia de rentabilidad o de acierto del clasificador.

## Octubre inspeccionado, conservado para evitar selección del período

| Marco | Regla | Operaciones | Neto base | Neto estrés |
|---|---|---:|---:|---:|
| M5 | Tendencia | 88 | −9,6043 % | −14,1587 % |
| M5 | Ruptura | 86 | −8,2259 % | −12,5134 % |
| H1 | Tendencia | 4 | −0,6638 % | −0,7518 % |
| H1 | Ruptura | 3 | −0,4209 % | −0,4461 % |
| H4 | Tendencia / ruptura | 0 | 0 % | 0 % |
| D1 | Tendencia / ruptura | 0 | 0 % | 0 % |

El calentamiento del H4 ocupa gran parte de octubre. No se suman los porcentajes
de las ventanas para fingir una cartera continua: son experimentos con reinicio.

## Bloqueos y alcance pendiente

La ventana 23 noviembre–1 diciembre tiene **cero barras** en las cuatro
temporalidades. Su rentabilidad es `null`, no 0 %, y su estado es `SIN_DATOS`.
La actualización upstream del 30 noviembre retrocede la cobertura al 11 noviembre
y los cuatro intentos al feed primario recibieron HTTP 429. Se conserva la
[auditoría de fuentes](evaluaciones/auditoria_fuentes_2026-12-01.json).

No se ejecutaron cortos: se registraron y bloquearon las señales bajistas por
ausencia de instrumento admisible. Un resultado de largos durante una caída no
evalúa la rentabilidad potencial de cortos. No se ha verificado un instrumento
largo comprable con estos precios, pasos de volumen y costes tampoco.

Para levantar el bloqueo hacen falta datos primarios recientes con trazabilidad,
especificación y costes del instrumento sin apalancamiento, y una nueva ventana
no inspeccionada con protocolo congelado antes de observar resultados. Hasta
entonces, la política sigue siendo **NO_OPERAR**. No se solicita permiso para
operar, contratar servicios ni fusionar `main`.
