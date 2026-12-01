# AGENTE ORO VIGILANTE v0.5 — Primera fase de clasificación de régimen

**Estado:** investigación, no operativo. Rama `feature/v0.5-market-regime-research`. La rama principal v0.4 se conserva sin cambios.

## Alcance terminado en esta fase

- Clasifica un marco temporal individual con velas OHLC cerradas en UTC: `TENDENCIA_ALCISTA`, `TENDENCIA_BAJISTA`, `LATERAL`, `INDEFINIDO` o `INCERTIDUMBRE` por volatilidad anormal.
- Marca `ALCISTA` o `BAJISTA` como ruptura de máximo/mínimo de las **20 velas anteriores**; ninguna ruptura equivale a una orden.
- Señales descriptivas: EMA20, EMA50, ATR14, pendiente normalizada por ATR, volatilidad relativa a la mediana histórica previa. Los umbrales son **hipótesis no optimizadas ni validadas**.
- Puede recibir marcos M5, H1, H4 y D1 ya preparados por un proveedor, pero **no inventa** ni reconstruye barras faltantes. Si falta un marco devuelve `SIN_DATOS`.
- Rechaza fechas sin zona, duplicados, desorden, velas sin cerrar, precios inválidos, cotizaciones anticuadas y huecos recientes. No utiliza DXY como gatillo.
- Devuelve siempre `permiso_operar: false`; no implementa ejecución, conexión a broker, capital o ventas en corto.

## Uso desde la raíz del repositorio

```python
from regimen_v05 import clasificar, clasificar_multitemporal
# df: pandas DataFrame con columnas Open/High/Low/Close, índice UTC
# cada índice es la HORA DE INICIO de una vela de 5 minutos
# as_of_utc: instante del que conocemos los datos, con timezone UTC
resultado = clasificar(df, intervalo_minutos=5, as_of=as_of_utc)
print(resultado['regimen'], resultado['ruptura'], resultado['permiso_operar'])
```

Pruebas: `python -m unittest discover -s tests -v`.

## Trabajo pendiente antes de cualquier simulación predictiva

1. Obtener cotizaciones XAU/USD verificadas con sello horario, licencia y reglas de calidad; si se usan datos de futuros, no presentarlos como precios spot ejecutables.
2. Preparar marcos de tiempo completos y sincronizados sin mirar el futuro; decidir cómo representar sesiones parciales, cierres semanales y horarios del instrumento.
3. Fijar reglas de entrada, salida, stop, dimensionamiento y costes realistas **antes** de observar el siguiente período de prueba.
4. Definir evaluación walk-forward, conjuntos de prueba no inspeccionados y comparadores ingenuos; nunca presentar las pruebas sintéticas como rendimiento en oro real.
5. Documentar las limitaciones de productos disponibles: una venta en corto puede exigir derivados o préstamo y generar riesgos y gastos distintos de comprar oro al contado.
6. Unificar con el monitor v0.4 solo después de validar las reglas. No desplegar ni habilitar dinero real sin autorización específica del usuario.

**Nota:** los históricos de septiembre–noviembre de 2026 ya fueron inspeccionados al desarrollar v0.3/v0.4; no pueden considerarse un nuevo test independiente al evaluar las ideas v0.5.