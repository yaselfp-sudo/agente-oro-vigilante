"""XAUUSD OTC historical M5/H1/H4/D1 ingestion and descriptive diagnostics only.

Source: dukascopy-node CSV, BID OHLC with UTC Unix milliseconds candle start.
Strict time and quote validation; never places orders, paper trades or forecasts.
No network requests inside this module; a reproducible CI script obtains the data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from regimen_v05 import INTERVALOS_MIN, clasificar, clasificar_multitemporal

SOURCE = "Touhid-HZ/xauusd-tick-data-2026 (public GitHub tick archive; claims Dukascopy origin, not independently verified)"
NAMES = {name: f"XAUUSD_{name}_bid.csv" for name in ("M5", "H1", "H4")}
NAMES["D1"] = "XAUUSD_D1_mid.csv"
MAX_SIZE = 22_000_000


def clock_utc(value: object | None = None) -> pd.Timestamp:
    ts = pd.Timestamp(value) if value is not None else pd.Timestamp.now(tz="UTC")
    if ts.tzinfo is None:
        raise ValueError("La hora de corte requiere una zona horaria explícita")
    return ts.tz_convert("UTC")


@dataclass
class Cargado:
    candles: pd.DataFrame
    meta: dict


def cargar_csv(path: Path, *, timeframe: str, as_of: object) -> Cargado:
    """Load only *closed* candles and never fill missing trading periods."""
    if timeframe not in INTERVALOS_MIN:
        raise ValueError("Temporalidad desconocida")
    minutes = INTERVALOS_MIN[timeframe]
    as_of_ts = clock_utc(as_of)
    if path.stat().st_size > MAX_SIZE:
        raise ValueError("Archivo excede tamaño máximo")
    raw = path.read_bytes()
    frame = pd.read_csv(path, dtype={"timestamp": "string"})
    if frame.empty or not {"timestamp", "open", "high", "low", "close"}.issubset(frame.columns):
        raise ValueError("Formato CSV de dukascopy-node incorrecto")
    stamp = frame["timestamp"].str.strip()
    if not stamp.str.fullmatch(r"\d{13}").all():
        raise ValueError("timestamp debe ser Unix milisegundos UTC (13 dígitos)")
    stamp_ms = stamp.astype("int64")
    if not stamp_ms.is_monotonic_increasing or stamp_ms.duplicated().any():
        raise ValueError("Timestamps duplicados o desordenados")
    if not bool(((stamp_ms // 60000) % minutes == 0).all()):
        raise ValueError("Timestamps fuera de rejilla UTC del intervalo")
    index = pd.DatetimeIndex(pd.to_datetime(stamp_ms, unit="ms", utc=True))
    cols = ["open", "high", "low", "close"]
    ohlc = frame[cols].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(ohlc.to_numpy()).all() or bool((ohlc <= 0).any().any()):
        raise ValueError("OHLC con precios inválidos")
    if bool((ohlc.high < ohlc[["open", "close", "low"]].max(axis=1)).any()) or bool(
        (ohlc.low > ohlc[["open", "close", "high"]].min(axis=1)).any()
    ):
        raise ValueError("OHLC inconsistente")
    ohlc.index = index
    closed = index + pd.Timedelta(minutes=minutes) <= as_of_ts
    filtered = ohlc.loc[closed]
    if filtered.empty:
        raise ValueError("Todas las velas son futuras o incompletas")
    gaps = filtered.index.to_series().diff().dropna()
    expected = pd.Timedelta(minutes=minutes)
    actual_gaps = gaps.loc[gaps != expected]
    big = actual_gaps[actual_gaps > expected]
    too_long = big[big > pd.Timedelta(days=4)]
    return Cargado(filtered, {
        "marco": timeframe,
        "nombre": path.name,
        "sha256_csv": hashlib.sha256(raw).hexdigest(),
        "lado": "MID" if timeframe == "D1" else "BID", "moneda": "USD por onza troy", "intervalo_minutos": minutes,
        "barras_descargadas": len(frame), "barras_cerradas": len(filtered),
        "barras_incompletas_descartadas": int((~closed).sum()),
        "inicio_utc": str(filtered.index[0]), "ultima_apertura_utc": str(filtered.index[-1]),
        "ultimo_cierre_calculado_utc": str(filtered.index[-1] + expected),
        "gaps_no_contiguos": len(actual_gaps), "gaps_mayores_4_dias": len(too_long),
        "datos_inventados": False,
    })


def comparar_marcos(frames: dict[str, pd.DataFrame], *, tolerance: float = 0.05) -> dict:
    """Check independently sourced H1/H4 candles against complete M5 bins.

    Differences are warnings, never filled or silently overwritten.
    """
    if "M5" not in frames:
        return {"estado": "SIN_M5", "resultado": {}}
    m5 = frames["M5"]
    out = {}
    for name in ("H1", "H4"):
        if name not in frames:
            out[name] = {"estado": "SIN_DATOS"}
            continue
        mincnt = INTERVALOS_MIN[name] // 5
        rule = "1h" if name == "H1" else "4h"
        groups = m5.resample(rule, origin="epoch", label="left", closed="left")
        agg = groups.agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        cnt = groups["close"].count()
        agg = agg.loc[cnt == mincnt]
        joined = agg.join(frames[name], how="inner", lsuffix="_m5", rsuffix="_feed")
        if joined.empty:
            out[name] = {"estado": "SIN_SOLAPAMIENTO_COMPLETO", "comparadas": 0}
            continue
        differences = np.column_stack([
            (joined[f"{x}_m5"]-joined[f"{x}_feed"]).abs().to_numpy() for x in ("open", "high", "low", "close")
        ])
        maxdiff = differences.max(axis=1)
        out[name] = {"estado": "OK" if int((maxdiff > tolerance).sum()) == 0 else "DISCREPANCIAS",
                     "comparadas": len(joined), "barras_diferentes": int((maxdiff > tolerance).sum()),
                     "max_diferencia_usd": round(float(maxdiff.max()), 6), "tolerancia_usd": tolerance}
    return {"estado": "EVALUADO", "resultado": out}


def ejecutar(input_dir: Path, output_dir: Path, *, as_of: object | None = None) -> dict:
    """Produce a provenance manifest and historical diagnostics, never orders."""
    now = clock_utc(as_of)
    loaded: dict[str, Cargado] = {}
    missing: list[str] = []
    for name in INTERVALOS_MIN:
        path = input_dir / NAMES[name]
        if not path.is_file():
            missing.append(name)
        else:
            loaded[name] = cargar_csv(path, timeframe=name, as_of=now)
    frames = {n: x.candles for n, x in loaded.items()}
    live = clasificar_multitemporal(frames, now)
    # Explicitly diagnostic samples, using only bars closed by the historical cut.
    sample_dates = ("2026-11-09", "2026-11-13", "2026-11-18", "2026-11-20", "2026-11-27")
    snapshots = []
    for date in sample_dates:
        cutoff = min(clock_utc(date + "T23:59:59Z"), now)
        if cutoff < clock_utc(date + "T00:00:00Z"):
            continue
        sample_frames = {}
        for name, data in frames.items():
            dur = pd.Timedelta(minutes=INTERVALOS_MIN[name])
            eligible = data.index + dur <= cutoff
            if bool(eligible.any()):
                sample_frames[name] = data.loc[eligible]
        if not sample_frames:
            continue
        results = clasificar_multitemporal(sample_frames, cutoff)
        snapshots.append({"fecha_utc": date, "corte_utc": cutoff.isoformat(),
                          "marcos": {name: {k: val for k, val in r.items() if k in
                                      ("estado", "regimen", "ruptura", "precio_cierre", "ultima_vela_cerrada_utc")}
                                    for name, r in results["marcos"].items()}})
    comparisons = comparar_marcos(frames)
    comparisons["independencia"] = False
    comparisons["nota"] = "H1/H4 agregados del mismo M5, chequeo aritmético y no fuente independiente"
    last_by_frame = {n: d.meta["ultimo_cierre_calculado_utc"] for n, d in loaded.items()}
    report = {
        "version": "v0.5-multitemporal-investigacion",
        "as_of_utc": now.isoformat(), "fuente": SOURCE,
        "tipo": "XAUUSD OTC histórico: M5/H1/H4 BID derivado de ticks; D1 MID archivo público; no GC=F ni ejecución real",
        "autorizacion_real": False, "autorizacion_paper": False,
        "operaciones_ejecutadas": 0, "rentabilidad_validada": False,
        "marcos_sin_datos": missing, "archivos": {n: x.meta for n, x in loaded.items()},
        "ultima_vela_por_marco": last_by_frame,
        "clasificacion_al_corte": live,
        "coherencia_intertemporal": comparisons,
        "muestras_historicas": snapshots,
        "advertencias": [
            "Los datos se atribuyen a Dukascopy mediante repositorio público, no contrastados con el banco ni bróker.",
            "D1 MID no es el mismo lado de cotización que M5/H1/H4 BID.",
            "Bid OHLC no son precios de ejecución short/long: falta ask, spread, comisiones y financiación.",
            "El mercado cierra el fin de semana: la antigüedad a sábado no es una señal actual.",
            "No se han escogido ni validado reglas de entrada/salida o un backtest de rentabilidad.",
            "El episodio de noviembre ya fue inspeccionado; no es un test fuera de muestra.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "informe_mtf_v05.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    for name, x in loaded.items():
        x.candles.to_csv(output_dir / f"{name}_OHLC_{x.meta['lado']}_cerradas.csv", index_label="inicio_utc")
    print(json.dumps({"corte": report["as_of_utc"], "marcos": {n: {"barras": x.meta["barras_cerradas"],
                   "ultima": x.meta["ultimo_cierre_calculado_utc"],
                   "regimen": live["marcos"][n]["regimen"], "estado": live["marcos"][n]["estado"]} for n, x in loaded.items()},
                   "coherencia": comparisons, "operaciones": 0}, ensure_ascii=False, indent=2))
    return report


def main() -> None:
    p = argparse.ArgumentParser(description="XAUUSD histórico multitemporal sin trading")
    p.add_argument("--input-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--as-of", help="Corte UTC explícito; si se omite, reloj actual UTC")
    args = p.parse_args()
    report = ejecutar(args.input_dir, args.out, as_of=args.as_of)
    if report["marcos_sin_datos"]:
        raise SystemExit("Faltan archivos de marcos: " + ", ".join(report["marcos_sin_datos"]))


if __name__ == "__main__":
    main()