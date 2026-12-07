# v0.7 — protocolo congelado antes de evaluar (2026-12-07)

Estado: NO_OPERAR. Investigación exclusivamente simulada; sin dinero real, apalancamiento ni martingala. Sin cambiar main ni contratar servicios.

## Alcance y limitaciones
GitHub contiene v0.5, no el código ni el libro de operaciones v0.6. Se recuperó la descripción de la ruptura: máximo del día anterior, inicio UTC, orden válida 9 h, stop mínimo conocido antes de entrada, salida 7 h tras entrada. No se recuperó la definición exacta de VWAP, tamaño de posición ni todos los detalles de ejecución v0.6. Las reglas siguientes son una reconstrucción explícita congelada, no una réplica exacta.

Primera prueba cronológica: 2026-10-05 a 2026-10-30 inclusive; 2026-10-02 solo calentamiento. Fechas posteriores al final de las pruebas M1 previas (25 sep) y al final de la serie H1 examinada (1 oct). Octubre se eligió antes de observar resultados de estrategia. No ajustar parámetros después de ver octubre; reservar noviembre/diciembre para confirmación posterior. No declarar rentabilidad sostenible con esta muestra pequeña.

Fuente M1 provisional: https://github.com/parshant65-lang/Gold-XAUUSD-1m-2020-2025-Historical-Data (archivos diarios 2026/10, UTC según esquema y timestamp epoch). El script de ingestión declara bunqi/OANDA_XAUUSD_Gold para fechas recientes. No se verificó independientemente la cadena original ni la naturaleza exacta del precio de cada barra. Guardar SHA de blob por día, no redistribuir cotizaciones. Contrastar luego con fuente de ticks Dukascopy: https://github.com/Touhid-HZ/xauusd-tick-data-2026 (bid/ask, volumen indicativo; no volumen negociado).

## Reglas fijas
- S01-00: 00:00 UTC; S01-02: 02:00 UTC (control para el horario); S03-02: 02:00 UTC + VWAP proxy.
- Días laborables UTC, anterior día laborable completo disponible (viernes para lunes); máximo anterior H. Solo si apertura a la hora fija < H.
- Una compra como máximo por día; ventana [inicio,inicio+9h). Primer minuto que cruza H; ejecución a max(H, apertura). Stop = mínimo de los minutos completos del día ANTERIORES al minuto de entrada; sin datos previos, no entrar. S03 filtra el primer cruce: cierre del minuto anterior > VWAP acumulado de minutos cerrados desde inicio del día UTC; VWAP = suma((H+L+C)/3 * volumen)/suma(volumen). Si filtro falla, no entrar ese día. No usar la vela de entrada para calcular filtro o stop.
- Si entrada y stop se tocan en la misma vela: contabilizar stop conservador, marcar ambigüedad. Stop intradía se ejecuta a min(stop, apertura) ante gap. Salida temporal a apertura de minuto entrada+7h. No tomar beneficios anticipados. No imputar cotizaciones faltantes.
- Exigir >=1000 minutos anterior día laborable y presencia de hora inicial; cobertura continua minuto a minuto desde inicio de ventana hasta último minuto posible de salida; días no evaluables se registran, no se confunden con ausencia de señal. El filtro de calidad puede introducir selección; cualquier día excluido debe auditarse.
- Coste total fijo USD/oz 0.50, 1 y 2 (incluye proxy de spread/comisión/deslizamiento, no spread medido). Capital simulado 10,000 USD, tamaño fraccional min(capital*0.005/(entrada-stop+coste),capital/(entrada+coste)). Riesgo objetivo, no garantía contra gaps. Sin cortos ni exposición nocional > capital. Marcar drawdown intradía conservador con mínimo de velas y costes. Comparar por separado, sin cartera combinada.
- Métricas: operaciones, aciertos, PF, retorno, drawdown intradía, ambigüedades, días excluidos, costes. PF indefinido si no hay pérdidas. No aprobar si N<300, PF<1.50, DD>5%, coste doble no positivo o sin evidencia estadística y ejecución realista.
- No IA ni ejecución real hasta validar. Ninguna variante elegida retrospectivamente será considerada confirmada.

El motor M1 es una aproximación. El siguiente paso obligatorio es reproducir v0.6 exacta cuando se recupere su código, confirmar con bid/ask tick y más datos cronológicos independientes. NO_OPERAR permanece activo.
