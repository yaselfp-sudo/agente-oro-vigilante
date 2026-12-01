# Evaluación retrospectiva v0.5 — protocolo congelado el 1 diciembre 2026

Estado operativo: **NO_OPERAR**. Solo cálculos offline. No órdenes reales ni
conexión con un bróker. No hay rentabilidad validada ni un instrumento ejecutable
verificado. No se modifica `main`.

## Datos y bloqueo de validación

La captura del repositorio público atribuida a Dukascopy ya fue inspeccionada.
Se fija la reconstrucción al commit
`019f74d942545196adab8e481338fde7c4df67c4` de
[Touhid-HZ/xauusd-tick-data-2026](https://github.com/Touhid-HZ/xauusd-tick-data-2026/tree/019f74d942545196adab8e481338fde7c4df67c4).
Las cuatro huellas SHA256 de los CSV reconstruidos coinciden con el informe del
28 noviembre tras normalizar CRLF a LF. La escritura ahora fija LF para que las
huellas sean idénticas entre Windows y Linux. Esto verifica reproducibilidad,
no autenticidad de las cotizaciones.

La versión posterior `937ec616fd64d0efc8e03ac98262929ac3f487c5`, publicada el
30 noviembre, declara en DATA_STATUS.json último tick **11 noviembre 23:59:59.374
UTC**, frente a **22 noviembre 23:59:59.140 UTC** en la captura anterior. No se
conoce la causa de la reducción de cobertura. No se sustituye silenciosamente
el histórico ni se afirma que la actualización contiene datos nuevos.

El 1 diciembre se intentaron muestras del servidor HTTPS de Dukascopy para
18, 23, 27 y 30 noviembre a las 12 UTC: todas devolvieron HTTP 429. En las rutas
BI5 noviembre es `10` porque el mes empieza en cero. Los errores se conservan
en `docs/evaluaciones/auditoria_fuentes_2026-12-01.json`.
La [documentación oficial de exportación](https://wiki.dukascopy.com/en/development/data-export/)
describe acceso S3 con credenciales AWS y pago por el solicitante. No se ha
activado ese acceso ni contratado datos. No hay una muestra primaria reciente
obtenida y verificada. Esto bloquea la validación económica, no las pruebas del
evaluador.

## Separación temporal

Tres ventanas UTC, con extremo final excluido para las aperturas:

| Ventana | Inicio | Fin | Uso |
|---|---|---|---|
| Desarrollo inspeccionado | 1 octubre | 1 noviembre | Descriptivo |
| Noviembre inspeccionado | 1 noviembre | 23 noviembre | Descriptivo, episodio conocido |
| Posterior no validado | 23 noviembre | 1 diciembre | Sin datos en esta captura |

No se entrena ni optimiza nada. Las reglas anteriores del clasificador se
mantienen; ninguna ventana se anuncia como fuera de muestra. Datos anteriores
pueden calentar indicadores, pero cada simulación empieza con 10.000 USD y sin
posiciones. Las velas y etiquetas que atraviesan la frontera se excluyen y las
posiciones se liquidan al último cierre admisible. No se divide aleatoriamente.

Para un test futuro será necesario congelar código, costes, instrumento y
protocolo antes de inspeccionar resultados; conservar fecha de primera
inspección y procedencia por archivo; y reservar una ventana cronológica nueva.
Una fecha posterior al 22 noviembre no basta para etiquetar datos como OOS.

Cada clasificación se calcula sobre el prefijo completo de velas cerradas,
preservando el estado de las EMA. Su disponibilidad es apertura más duración.
La ejecución requiere disponibilidad **estrictamente anterior** a la apertura:
se sacrifica una barra de latencia frente a asumir ejecución en el mismo instante
del cierre. No se interpolan señales durante más de tres intervalos. Los cuatro
marcos se evalúan individualmente; no se presenta una estrategia de consenso
multitemporal que todavía no se ha definido.

## Detección y definición del inicio

Dos mediciones predefinidas, sin seleccionar después la más favorable:

1. Giros retrospectivos del 2 % desde máximos/mínimos de **cierre** acumulados.
   Un retroceso del 2 % confirma un pico previo; un rebote del 2 % confirma un
   valle. Se mide el primer régimen de la dirección correspondiente desde ese
   extremo hasta el siguiente extremo contrario. Se informa retraso en minutos
   de reloj, momento de confirmación, señal ya presente en el extremo, ausencia
   de detección y censura de la última observación. El extremo se identifica
   después: no es una señal disponible en tiempo real ni prueba de anticipación.
2. Ventanas fijas no solapadas de 12 barras futuras desde un cierre ancla.
   El primer cruce de cierre de ±2 % define dirección; se cuentan no eventos,
   fallos, señales ya presentes y colas censuradas. El ancla no pretende ser
   el comienzo económico de una tendencia. Los horizontes de M5 y D1 son muy
   diferentes: sus recuentos no se comparan como muestras equivalentes.

Estas etiquetas no se pasan al simulador. Los resultados no estiman precisión
predictiva general, significancia estadística ni probabilidad de ganar. Los
eventos pueden ser dependientes y la muestra es breve. No se calculan intervalos
de confianza que den falsa seguridad sobre datos de procedencia incierta.

## Hipótesis de simulación y referencias

- `TENDENCIA`: objetivo largo con régimen alcista OK, salida cuando deja de serlo.
- `RUPTURA`: objetivo largo solo con régimen alcista OK y ruptura alcista;
  salida cuando desaparece esa condición. Es una regla estricta, no un trailing stop.
- Ambas: stop fijo a dos ATR por debajo de la apertura de referencia, riesgo
  presupuestado máximo 0,5 % del efectivo, salida tras 48 barras como máximo,
  redondeo hacia abajo a pasos de 0,001 onzas **hipotéticas**.
- `COMPRAR_MANTENER`: una compra financiada con efectivo por ventana, sin stop
  ni límite de 48 barras, liquidada al cierre de ventana; referencia, no estrategia
  con el mismo presupuesto de riesgo.
- `NO_OPERAR`: efectivo, rentabilidad y costes cero; no se supone interés del efectivo.

Las señales bajistas se cuentan, pero **los cortos se bloquean**. XAU/USD no
define por sí mismo un producto comprable o vendible en corto. No se inventan
préstamo de oro, disponibilidad de préstamo, márgenes, futuros o ETF inversos.
Limitar nominal a patrimonio no basta para hacer un corto admisible. No hay
interruptor para habilitarlos sin una implementación nueva y pruebas específicas.
El proxy largo tampoco es una afirmación de ejecución real.

Compras BID añaden spread completo y slippage; ventas BID restan slippage.
MID reparte medio spread por lado. Comisión por cada compra/venta y coste diario
de tenencia proporcional al tiempo, incluidos huecos de fin de semana. Se reserva
efectivo para la tenencia hasta el final de ventana; no se permite financiar
costes mediante deuda. El presupuesto de riesgo incorpora fricciones y reserva.

| Escenario | Spread completo | Slippage por lado | Comisión por lado | Tenencia diaria |
|---|---:|---:|---:|---:|
| Base | 5 pb | 2 pb | 1 pb | 1 pb |
| Estrés | 15 pb | 5 pb | 2 pb | 3 pb |

Son supuestos explícitos para sensibilidad, **no costes realistas certificados
de un instrumento concreto**. Hace falta spread bid/ask contemporáneo,
comisiones, tamaños mínimos, financiación/custodia y restricciones del producto
para afirmar rentabilidad neta ejecutable. No se deduce rentabilidad de los
costes de este proxy.

Un stop atravesado por la apertura se ejecuta en esa apertura adversa menos
fricciones, no en el nivel ideal del stop. Dentro de la barra el stop se comprueba
también el día de entrada. No hay take-profit ni ambigüedad stop/objetivo.
No se reentra en la misma barra de salida. Los gaps pueden superar el riesgo
presupuestado. Los OHLC no permiten comprobar secuencia de ticks, profundidad,
rellenos parciales ni slippage real. Drawdown medido al cierre, no intrabar.

## Reproducir

Python 3.11 en Actions; Python 3.14 en la comprobación local. Dependencias:
`numpy==2.3.5 pandas==2.3.3`. Pandas 3 no pertenece al entorno soportado por el
proyecto y cambia la resolución temporal usada por pruebas previas.

```text
python -m pip install numpy==2.3.5 pandas==2.3.3
python -m unittest discover -s tests -p 'test_*v05.py' -v
python rehidratar_archivo_ticks_v05.py --cache cache_ticks --out datos_mtf
python evaluacion_retrospectiva_v05.py --input-dir datos_mtf --out salidas/retrospectiva_v05
```

El pipeline guarda CSV de entrada, manifest de ticks, clasificaciones con hora
de disponibilidad, libros completos de operaciones/efectivo por escenario,
eventos retrospectivos e informe JSON. Todas las salidas conservan NO_OPERAR,
`validated_profitability=false` y `out_of_sample=false`.
