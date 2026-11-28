# AGENTE ORO VIGILANTE — v0.4 (investigación, solo simulación)

**Estado:** prototipo experimental para estudiar oro (GC=F/XAUUSD) y DXY; no ejecuta operaciones con dinero real, no hay rentabilidad demostrada y no debe usarse como sistema de inversión.

## Qué contiene

- `leadlag_v04.py`, `estudio_v04.py`: estudio de posibles adelantos y simulación v0.4.
- `monitor_oro.py`, `monitor_core.py`, `panel.html`: monitor local heredado (no integra automáticamente los filtros de la v0.4).
- `tests/`: pruebas de lógica y simulación.
- `legacy/v0.3/`: código fuente de la versión anterior.
- `docs/`: auditoría y reportes de experimentos ya examinados; **no incluyen la serie histórica original**.

## Inicio rápido (Windows 11)

1. Descargar el repositorio (Code → Download ZIP) y extraerlo.
2. Ver `LEEME_PRIMERO_V04.txt` y `requirements.txt` antes de instalar dependencias.
3. Ejecutar `PREPARAR_DEPENDENCIAS_WINDOWS.bat`.
4. Ejecutar `PROBAR_V04_WINDOWS.bat` para las pruebas y `INICIAR_ESTUDIO_V04_WINDOWS.bat` para intentar obtener datos del proveedor público.
5. `USAR_HISTORICOS_V03_V04_WINDOWS.bat` reutiliza CSV propios locales si se proporcionan de forma separada.

## Hallazgos y límites

- En la v0.3 se simularon 759 operaciones con resultado neto de -62,12 % bajo costes supuestos; véase `docs/auditoria_v03.md`.
- La v0.4 no autorizó operar con el período de prueba examinado: **NO_OPERAR**.
- La correlación inversa simultánea DXY–oro no prueba adelanto predictivo.
- Los datos de precios originales no se incluyen; informes y auditoría no equivalen a verificar cotizaciones frente al proveedor.
- Hay que conectar una fuente de cotizaciones autorizada para uso automatizado y validar con datos nuevos fuera de muestra.

## Petición a Polsia

Antes de cambiar código, inspecciona y ejecuta las pruebas. Presenta una revisión de señales, costes, supuesto de ejecución, calidad temporal de los datos, gestión del riesgo y separación entrenamiento/validación/prueba. Conserva el código funcional, no muestres resultados sintéticos como reales, no habilites operaciones de dinero real y devuelve fuente reproducible más reporte de pruebas.

**Seguridad:** no subir credenciales de bróker, archivos `.env`, contraseñas ni historiales personales al repositorio.
