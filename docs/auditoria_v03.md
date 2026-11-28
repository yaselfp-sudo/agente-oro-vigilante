# Auditoría AGENTE ORO v0.3

Fecha: 18 de noviembre de 2026. Auditoría de los cuatro archivos recuperados de la conversación indicada, del ZIP facilitado en D:/Treading y de los dos históricos encontrados junto al proyecto. Se ha ejecutado el motor del ZIP sobre esos históricos, usando la fecha original como límite de datos. Los hashes SHA-256 de ambos históricos coinciden con el informe. Esto verifica identidad de los archivos, no certifica independientemente que las cotizaciones sean correctas frente al proveedor.

La reproducción devuelve las 759 filas exactamente iguales al CSV original, incluidos precios, comisiones y saldos. Todas las métricas de las tres estrategias coinciden. La única diferencia en la configuración reconstruida es de aproximadamente 7,2e-17 en el umbral, por precisión numérica. La diferencia máxima en la tabla de correlaciones e intervalos es 3,76e-14. Una reconstrucción adicional de la selección de señales, separada de backtest(), también obtiene las mismas 759 fechas y precios. Las seis pruebas existentes de test_leadlag.py pasan.

## Resultado verificado

759 operaciones: 378 compras y 381 ventas; 87 ganadoras y 672 perdedoras netas. Acierto 11,46245 %. Suma de beneficios publicados -621,2405 USD. Saldo final publicado con cuatro decimales 378,7589 USD. Reconstrucción independiente desde precios y costes: 378,7588819 USD. Diferencias compatibles con redondeos. Caída máxima de saldos cerrados: 62,13949 %. Beneficio medio: -0,8184987 USD. Factor de beneficio neto: 0,0634912.

Las etiquetas senal_utc preceden en cinco minutos a la entrada y las posiciones duran diez minutos. ATENCIÓN: el código guarda como senal_utc el inicio de la vela, aunque usa su cierre, conocido cinco minutos después. Por tanto, no hay cinco minutos reales de espera: la simulación supone ejecución en la apertura siguiente, en el mismo límite temporal en que se conoce el cierre. No hay filas duplicadas ni posiciones solapadas. Todas las compras corresponden a variación DXY negativa y todas las ventas a variación positiva. El filtro usa el valor absoluto del retorno logarítmico y su percentil 65 de entrenamiento; el CSV muestra el retorno simple convertido a porcentaje. La selección completa se ha reproducido con ese criterio exacto.

## Fórmulas reconstruidas

Para cada fila: B = saldo anterior; E = precio de entrada con deslizamiento; X = precio de salida con deslizamiento; s = +1 compra o -1 venta.

- Cantidad implícita q = B/E.
- Comisión C = q(E+X) × 0,0004.
- Beneficio neto P = s × q × (X-E) - C.
- Saldo siguiente = B + P.

El error máximo absoluto frente al beneficio publicado es 0,00005011 USD y frente a la comisión publicada es 0,00004978 USD. La continuidad entre saldo posterior y siguiente saldo anterior es exacta en el CSV. La diferencia máxima de B + P frente al saldo publicado es 0,0001 USD.

El código confirma el modelo de deslizamiento multiplicativo de 2 puntos básicos por lado. Precios originales aproximados desde el CSV redondeado: E0 = E/(1+s×0,0002); X0 = X/(1-s×0,0002). Retorno sin costes r0 = s(X0/E0-1). Se ha cotejado cada precio ejecutado contra la apertura original y el ajuste correspondiente, con tolerancia de 0,0000051 por redondeo a cinco decimales. Los escenarios sin costes también se han confirmado ejecutando el motor con las cotizaciones originales.

La cantidad implícita utiliza un nominal igual al saldo y unidades fraccionarias. No reproduce tamaños de contrato, lotes mínimos ni margen. El contrato GC estándar representa 100 onzas troy: https://www.cmegroup.com/markets/metals/precious/gold-futures.contractSpecs.html . La simulación no permite concluir que estas órdenes sean ejecutables como contratos GC o como CFD XAU/USD.

## Costes y escenarios

Los costes declarados son 4 puntos básicos de comisión por lado y 2 de deslizamiento por lado: aproximadamente 12 puntos básicos, o 0,12 %, por operación completa. El deslizamiento ya se incorpora a los precios; no debe restarse de nuevo.

Descomposición sobre los saldos históricos de cada operación:

| Componente | USD |
|---|---:|
| Movimiento de precios sin costes, a los saldos originales | -45,9359 |
| Efecto estimado del deslizamiento, incluida la diferencia de cantidad implícita | -191,7659 |
| Comisiones publicadas | -383,5385 |
| Total aproximado | -621,2403 |

La diferencia de 0,0002 USD frente a la suma publicada es redondeo. Los costes explican aproximadamente el 92,61 % de la pérdida contable con esta atribución. No es una estimación de causalidad ni una atribución única bajo capitalización alternativa.

Escenarios reconstruidos manteniendo las mismas señales, lados y ventanas y recalculando el saldo compuesto desde 1.000 USD:

| Escenario | Saldo final USD | Retorno |
|---|---:|---:|
| Comisión y deslizamiento declarados | 378,7589 | -62,1241 % |
| Sin comisión, con deslizamiento | 695,4918 | -30,4508 % |
| Sin comisión ni deslizamiento | 942,2671 | -5,7733 % |
| Siempre compra en las mismas ventanas, con costes | 386,6373 | -61,3363 % |
| Siempre compra en las mismas ventanas, sin costes | 961,6663 | -3,8334 % |

No es correcto sumar 575,30 USD de costes al saldo final para obtener una simulación sin costes: al cambiar el saldo cambia la cantidad de la siguiente operación.

Sin costes se reconstruyen 365 operaciones favorables, 380 desfavorables y 14 planas, usando tolerancia de retorno 1e-8 para absorber redondeo de precios. Acierto bruto sobre las 759: 48,0896 %. El retorno bruto medio es -0,7753 puntos básicos por operación. El neto medio es -12,7749 puntos básicos. Una ilustración con precio siempre plano y coste fijo de 0,12 % por operación deja 401,98 USD después de 759 operaciones; no es una reproducción exacta del motor.

La referencia de momentum se reproduce: 753 operaciones y saldo 418,06 USD. La referencia siempre larga también se reproduce: 759 operaciones y saldo 386,64 USD. La comparación momentum no mantiene exactamente las mismas ventanas: comparte 745 con DXY, tiene ocho propias y omite catorce de DXY. El motivo es que omite señales con retorno del oro cero y eso puede desplazar la selección posterior. Para una comparación emparejada, fijar ventanas comunes y registrar una posición nula cuando no exista señal.

## Correlaciones y problemas pendientes

El CSV incluye diez combinaciones de dirección/retraso. Todos los intervalos publicados contienen cero. DXY hacia oro a diez minutos pasa de -0,0257610 en entrenamiento a -0,00256064 en prueba; las dos mitades de prueba cambian de signo. Los números redondeados del TXT coinciden con el CSV. Estos datos no demuestran una ventaja predictiva estable.

Se reprodujeron los intervalos publicados: bootstrap móvil de bloques de 24 observaciones, 300 repeticiones y semilla fija. Son intervalos exploratorios, no una prueba causal. Los bloques se forman después de eliminar pares inválidos, de modo que pueden unir observaciones separadas por huecos de calendario; conviene remuestrear segmentos continuos o sesiones y evaluar sensibilidad. No se observó uso de los datos de prueba para elegir retraso o umbral: el motor excluye de entrenamiento los objetivos que cruzarían su frontera.

La sincronización usa coincidencia exacta en UTC, sin rellenar huecos. Reproduce 12.576 velas comunes y 12.459 transiciones consecutivas de cinco minutos; descarta del cruce 808 filas de oro y 472 de DXY. Todas las horas comunes están en la rejilla de cinco minutos. Los huecos se excluyen de los retornos y ventanas negociadas.

Como diagnóstico adicional, la correlación contemporánea entre retornos de oro y DXY es -0,5002223 en entrenamiento y -0,3098413 en prueba. Esto muestra asociación inversa simultánea en la muestra y no una ventaja anticipatoria. No se calculó un intervalo específico para esta métrica adicional.

La elección de dos velas en ambas direcciones está explicada: lag_analysis() filtra primero correlaciones negativas de entrenamiento y selecciona la más negativa. No busca la mayor magnitud de cualquier signo. La elección oro hacia DXY es correcta bajo esa regla, pero limita el estudio a relaciones inversas; el informe debe explicitarlo.

DISCREPANCIA CONFIRMADA: lag_pairs() mide causa(t) frente al retorno de UNA vela effect(t+lag), calculado de cierre a cierre. backtest() negocia TODO el tramo open(t+1) hasta open(t+lag+1). Para lag=2, la selección se basa en una vela futura de cinco minutos mientras la posición permanece abierta diez minutos. Los objetivos no son equivalentes. Al medir directamente el retorno negociable de apertura a apertura para el horizonte elegido, la correlación DXY es -0,0072178 en entrenamiento y -0,0050641 en prueba, también pequeña. Es un diagnóstico descriptivo adicional, no una nueva validación estadística independiente.

La etiqueta senal_utc es incorrecta como hora de disponibilidad: refleja el inicio de la vela. La entrada presupone acceso al cierre DXY y ejecución inmediata en la apertura simultánea del oro, sin modelar latencia ni demora del proveedor. No se ha demostrado una filtración de información futura en la selección, pero el supuesto de ejecución debe hacerse explícito y probarse con retrasos.

El informe reconoce GC=F como oro, pero su aviso menciona DX=F aunque el instrumento utilizado es DX-Y.NYB. Debe generarse el aviso con los símbolos efectivos.

El código confirma que este backtest no aplica stop-loss ni take-profit: sale por horizonte fijo, utiliza todo el saldo como nominal y permite unidades teóricas fraccionarias. No reproduce los controles del monitor por el mero hecho de incluirlo en el mismo ZIP. El drawdown publicado sólo mide saldos de operaciones cerradas, no pérdidas intraposición.

analyze() ejecuta el backtest aunque el veredicto estadístico sea negativo. Eso es válido como experimento, pero no existe una condición operativa que convierta la falta de evidencia en no operar. Una futura condición de activación debe basarse exclusivamente en información disponible antes del tramo que se evalúa; usar el veredicto del mismo test para operar dentro de él introduciría selección retrospectiva.

## Cambios concretos propuestos

1. Exportar precios originales y ejecutados, cantidad, nominal, multiplicador, comisión de entrada y salida, deslizamiento separado, saldo, retorno bruto y neto, hora de cierre de señal, hora de envío y ejecución, motivo de salida y configuración exacta.
2. Separar el modelo abstracto actual de un simulador de instrumento ejecutable. Definir instrumento, tamaño mínimo, paso de cantidad, margen, spread y comisiones documentadas. Mantener los costes actuales como escenario de estrés, sin rebajarlos para forzar rentabilidad.
3. Añadir pruebas de precio plano con costes cero, precio plano con costes conocidos, ganancias/pérdidas simétricas de compra/venta, continuidad de saldo y ausencia de costes duplicados. Añadir pruebas de fronteras de entrenamiento, huecos, horarios y acceso exclusivo a datos conocidos al decidir.
4. Alinear el horizonte estadístico con el retorno negociable exacto. Documentar selección de signo y retraso. Registrar cambios de signo entre entrenamiento y prueba y corregir el aviso del símbolo.
5. Separar la investigación que simula hipótesis sin evidencia de una política que permite operar. Añadir estado explícito de no operar y reglas de activación fijadas antes de la evaluación.
6. Añadir correlación contemporánea como diagnóstico, validación temporal progresiva, tratamiento explícito de discontinuidades y pruebas de sensibilidad de costes. Guardar operaciones completas de todas las referencias.
7. Considerar el periodo de prueba actual ya inspeccionado al desarrollar la siguiente versión. Evaluar la versión modificada en datos posteriores reservados, sin presentar mejoras sobre este mismo periodo como validación independiente.

## Material inspeccionado y alcance

- AGENTE_ORO_VIGILANTE_v0_3_ESTUDIO_ADELANTO.zip.
- oro_GC_F_5m_20261118_194215.csv.
- dolar_DX-Y_NYB_5m_20261118_194215.csv.

Se localizaron y verificaron los tres archivos anteriores. No hace falta volver a subirlos. Los cuatro adjuntos iniciales se conservan en fuentes/. operaciones_auditadas.csv contiene una fila por operación; fila se refiere al número de línea del CSV original, contando la cabecera. recalculo_auditoria.json conserva la reconstrucción inicial desde los CSV redondeados; verificacion_codigo_y_datos.json contiene la confirmación posterior con código y precios originales. El proyecto original no se ha modificado ni se ha emitido ninguna orden.
