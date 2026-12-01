# Snapshot público externo de XAU/USD D1 (laboratorio)

- Origen inmediato y fecha de captura: `Touhid-HZ/xauusd-tick-data-2026`, `data/daily/XAUUSD_2026_daily_ohlcv.csv` (consultado 2026-11-28).
- Datos originales declarados por ese repositorio: histórico de Dukascopy Bank SA de precio bid/ask procesado en OHLC diarios **mid**, fecha UTC.
- Autor/licencia del repositorio de origen: licencia MIT del propio proyecto; copia en `LICENSE_UPSTREAM.txt`. No se ha comprobado que esto conceda una licencia de proveedor para redistribución o uso comercial automático: verificar términos de Dukascopy antes de llevar a producción.
- Serie exportada: 278 barras diarias (2026-01-01 a 2026-11-22), cuatro columnas adicionales de metadatos disponibles. Algunas fechas domingo son sesiones parciales.
- El dato del 22 de noviembre estaba anticuado el 28 de noviembre; el monitor **no puede tratarlo como señal reciente**.
- Este archivo es únicamente una muestra histórica atribuida. No hay garantías de calidad, cronología de publicación ni capacidad de ejecución real.
- No mezclar con GC=F, XAU/USD de otros brókers, o CFDs sin reconciliar horario, cotización y condiciones del instrumento.