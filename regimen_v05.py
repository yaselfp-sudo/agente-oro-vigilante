"""AGENTE ORO VIGILANTE v0.5: clasificador descriptivo de regímenes.

SOLO INVESTIGACIÓN. No descarga cotizaciones, no da órdenes ni ejecuta compras/ventas.
Trabaja exclusivamente con velas cerradas y datos UTC conocidos a `as_of`.
Los umbrales son hipótesis iniciales, NO parámetros validados fuera de muestra.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np
import pandas as pd

INTERVALOS_MIN = {"M5": 5, "H1": 60, "H4": 240, "D1": 1440}


@dataclass(frozen=True)
class Reglas:
    ema_rapida: int = 20
    ema_lenta: int = 50
    atr_periodo: int = 14
    canal_periodo: int = 20
    pendiente_velas: int = 5
    historico_volatilidad: int = 80
    alta_volatilidad_ratio: float = 1.8
    tendencia_gap_atr: float = 0.5
    tendencia_pendiente_atr: float = 0.35
    rango_gap_atr: float = 0.30
    rango_pendiente_atr: float = 0.20
    max_antiguedad_velas: int = 3


class DatosNoValidos(ValueError):
    pass


def _timestamp_utc(value: object) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        raise DatosNoValidos("Se exige una fecha UTC con zona horaria, no una fecha ingenua")
    return ts.tz_convert("UTC")


def _validar(velas: pd.DataFrame, minutos: int, as_of: pd.Timestamp) -> pd.DataFrame:
    if minutos <= 0:
        raise DatosNoValidos("El intervalo debe ser positivo")
    if not isinstance(velas.index, pd.DatetimeIndex) or velas.index.tz is None:
        raise DatosNoValidos("Índice DatetimeIndex obligatorio, con zona horaria UTC")
    df = velas.copy()
    df.index = df.index.tz_convert("UTC")
    if df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise DatosNoValidos("Velas duplicadas o desordenadas")
    required = {"open", "high", "low", "close"}
    df.columns = [str(c).lower() for c in df.columns]
    if not required.issubset(df.columns):
        raise DatosNoValidos("Faltan columnas OHLC")
    df = df[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
    if df.empty or not np.isfinite(df.to_numpy()).all():
        raise DatosNoValidos("Precios ausentes o no finitos")
    if (df <= 0).any().any() or (df.high < df[["open", "close", "low"]].max(axis=1)).any() or (df.low > df[["open", "close", "high"]].min(axis=1)).any():
        raise DatosNoValidos("OHLC fuera de rango")
    dur = pd.Timedelta(minutes=minutos)
    # El proveedor marca el inicio de la vela, por lo que su cierre ocurre en t + duración.
    if (df.index[-1] + dur) > as_of:
        raise DatosNoValidos("Hay una vela no cerrada o futura en el conjunto")
    return df


def clasificar(velas: pd.DataFrame, intervalo_minutos: int, as_of: object, reglas: Reglas = Reglas()) -> dict:
    """Devuelve solo una descripción y evidencia de mercado, nunca una orden.

    `as_of` es la hora UTC de disponibilidad; las etiquetas de las velas
    representan el inicio. Evita mirar al futuro y no recalibra parámetros.
    """
    as_of_utc = _timestamp_utc(as_of)
    df = _validar(velas, intervalo_minutos, as_of_utc)
    ultima_cerrada = df.index[-1] + pd.Timedelta(minutes=intervalo_minutos)
    antiguedad_min = (as_of_utc - ultima_cerrada).total_seconds() / 60
    base = {"regimen": "SIN_CLASIFICAR", "ruptura": "NINGUNA", "permiso_operar": False,
            "tipo": "DIAGNOSTICO_NO_PREDICTIVO", "as_of_utc": as_of_utc.isoformat(),
            "ultima_vela_cerrada_utc": ultima_cerrada.isoformat(),
            "antiguedad_min": round(antiguedad_min, 3), "n_velas": len(df)}
    if antiguedad_min > reglas.max_antiguedad_velas * intervalo_minutos:
        return {**base, "estado": "DATOS_ANTIGUOS", "motivo": "Última vela demasiado antigua"}
    n_min = max(reglas.ema_lenta + 10, reglas.historico_volatilidad + reglas.atr_periodo + 5)
    if len(df) < n_min:
        return {**base, "estado": "DATOS_INSUFICIENTES", "minimo_velas": n_min, "motivo": "Histórico insuficiente"}
    # No se rellena ningún hueco ni se mezclan sesiones discontinuas.
    # Solo se analiza el último tramo consecutivo: un tramo cortado invalida la señal.
    # Examinar la ventana completa de indicadores: no solo las últimas 60 velas.
    recientes = df.index[-min(len(df), n_min):]
    gaps = recientes.to_series().diff().iloc[1:]
    if intervalo_minutos == 1440:
        # D1 UTC no exige presencia de cada día por pausas semanales.
        continuidad = (gaps >= pd.Timedelta(days=1)) & (gaps <= pd.Timedelta(days=4))
    else:
        duracion = pd.Timedelta(minutes=intervalo_minutos)
        pausas_semana = []
        for anterior, posterior in zip(recientes[:-1], recientes[1:]):
            pausa = posterior - anterior
            # Solo cierres semanales y mantenimiento diario documentado.
            # En octubre 2026: 21:00-22:00 UTC; noviembre: 22:00-23:00 UTC.
            semanal = (
                anterior.weekday() in (4, 5) and posterior.weekday() in (6, 0)
                and duracion < pausa <= pd.Timedelta(hours=76)
            )
            mantenimiento = (
                anterior.date() == posterior.date()
                and anterior.weekday() in (0, 1, 2, 3)
                and (
                    (intervalo_minutos == 5 and anterior.minute == 55
                     and posterior.minute == 0 and
                     (anterior.hour, posterior.hour) in ((20, 22), (21, 23)))
                    or (intervalo_minutos == 60 and anterior.minute == 0
                        and posterior.minute == 0 and
                        (anterior.hour, posterior.hour) in ((20, 22), (21, 23)))
                )
            )
            pausas_semana.append(semanal or mantenimiento)
        continuidad = (gaps == duracion) | pd.Series(
            pausas_semana, index=gaps.index, dtype=bool
        )
    if not bool(continuidad.all()):
        return {**base, "estado": "DATOS_DISCONTINUOS", "motivo": "Huecos en la ventana reciente"}
    close = df.close
    ema_fast = close.ewm(span=reglas.ema_rapida, adjust=False).mean()
    ema_slow = close.ewm(span=reglas.ema_lenta, adjust=False).mean()
    tr = pd.concat([df.high - df.low, (df.high - close.shift()).abs(),
                    (df.low - close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / reglas.atr_periodo, adjust=False,
                 min_periods=reglas.atr_periodo).mean()
    last_atr = float(atr.iloc[-1])
    if not np.isfinite(last_atr) or last_atr <= 0:
        return {**base, "estado": "VOLATILIDAD_NO_ESTIMABLE", "motivo": "ATR nulo"}
    gap_atr = float((ema_fast.iloc[-1] - ema_slow.iloc[-1]) / last_atr)
    slope_atr = float((ema_fast.iloc[-1] - ema_fast.iloc[-1 - reglas.pendiente_velas]) / last_atr)
    hi_prev = float(df.high.shift(1).rolling(reglas.canal_periodo).max().iloc[-1])
    lo_prev = float(df.low.shift(1).rolling(reglas.canal_periodo).min().iloc[-1])
    # Mediana de ATR de velas previas: NO contiene la vela actual.
    median_atr_prev = float(atr.shift(1).tail(reglas.historico_volatilidad).median())
    vol_ratio = last_atr / median_atr_prev if median_atr_prev > 0 else float("inf")
    if vol_ratio > reglas.alta_volatilidad_ratio:
        regimen, estado = "INCERTIDUMBRE", "VOLATILIDAD_ANORMAL"
    elif gap_atr >= reglas.tendencia_gap_atr and slope_atr >= reglas.tendencia_pendiente_atr:
        regimen, estado = "TENDENCIA_ALCISTA", "OK"
    elif gap_atr <= -reglas.tendencia_gap_atr and slope_atr <= -reglas.tendencia_pendiente_atr:
        regimen, estado = "TENDENCIA_BAJISTA", "OK"
    elif abs(gap_atr) <= reglas.rango_gap_atr and abs(slope_atr) <= reglas.rango_pendiente_atr:
        regimen, estado = "LATERAL", "OK"
    else:
        regimen, estado = "INDEFINIDO", "OK"
    ruptura = "NINGUNA"
    # Confirmación al CIERRE actual sobre extremos de velas ANTERIORES.
    if estado == "OK" and regimen == "TENDENCIA_ALCISTA" and float(close.iloc[-1]) > hi_prev:
        ruptura = "ALCISTA"
    if estado == "OK" and regimen == "TENDENCIA_BAJISTA" and float(close.iloc[-1]) < lo_prev:
        ruptura = "BAJISTA"
    return {**base, "estado": estado, "regimen": regimen, "ruptura": ruptura,
            "precio_cierre": round(float(close.iloc[-1]), 6),
            "ema20": round(float(ema_fast.iloc[-1]), 6), "ema50": round(float(ema_slow.iloc[-1]), 6),
            "atr14": round(last_atr, 6), "atr_sobre_precio_pct": round(100 * last_atr / float(close.iloc[-1]), 4),
            "gap_ema_atr": round(gap_atr, 4), "pendiente_ema_atr": round(slope_atr, 4),
            "volatilidad_ratio": round(vol_ratio, 4),
            "canal_alto_previo": round(hi_prev, 6), "canal_bajo_previo": round(lo_prev, 6),
            "motivo": "Clasificación heurística descriptiva sin rentabilidad validada"}


def clasificar_multitemporal(frames: Mapping[str, pd.DataFrame], as_of: object,
                              reglas: Reglas = Reglas()) -> dict:
    """Recibe velas ya agregadas por el proveedor, sin inventar barras faltantes.

    Proporcionar un dict con claves M5/H1/H4/D1. Las claves ausentes se reportan;
    ningún régimen aislado equivale a una señal autorizada.
    """
    result = {}
    for nombre, minutos in INTERVALOS_MIN.items():
        if nombre not in frames:
            result[nombre] = {"estado": "SIN_DATOS", "regimen": "SIN_CLASIFICAR",
                               "permiso_operar": False}
            continue
        result[nombre] = clasificar(frames[nombre], minutos, as_of, reglas)
    return {"version": "v0.5-laboratorio", "operaciones_reales": False,
            "autorizacion_paper": False, "marcos": result,
            "aviso": "Los regímenes son descriptivos; no hay reglas de entrada rentables validadas"}