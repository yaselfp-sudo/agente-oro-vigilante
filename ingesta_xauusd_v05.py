"""Ingest third-party spot XAUUSD daily OHLC for DESCRIPTIVE research only.

No broker, no order execution, no trading signal, no optimization on this data.
Dates in the provider's daily file denote UTC calendar-day opening, NOT guaranteed
uniform trading sessions or settled/executable prices.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from regimen_v05 import clasificar, DatosNoValidos

SOURCE_URL = (
    "https://raw.githubusercontent.com/Touhid-HZ/"
    "xauusd-tick-data-2026/main/data/daily/XAUUSD_2026_daily_ohlcv.csv"
)
MAX_BYTES = 4_000_000


def leer_historico_csv(raw: bytes, *, as_of: str | None = None) -> pd.DataFrame:
    """Fail closed: malformed, duplicate, future, or unsorted data are rejected."""
    if len(raw) > MAX_BYTES: raise ValueError("Archivo demasiado grande")
    data = pd.read_csv(io.BytesIO(raw), dtype={"date": "string"})
    req = {"date", "open", "high", "low", "close"}
    if not req.issubset(data.columns): raise ValueError("Columnas esperadas: date,open,high,low,close")
    if data.empty: raise ValueError("Archivo sin observaciones")
    if not data.date.str.fullmatch(r"\d{4}-\d{2}-\d{2}").all():
        raise ValueError("Fecha de sesión debe ser YYYY-MM-DD")
    times = pd.to_datetime(data.date, utc=True, format="%Y-%m-%d", errors="coerce")
    if times.isna().any() or times.duplicated().any() or not times.is_monotonic_increasing:
        raise ValueError("Fechas inválidas, duplicadas o fuera de orden")
    out = data[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
    out.index = pd.DatetimeIndex(times)
    if not np.isfinite(out.to_numpy()).all() or (out<=0).any().any():
        raise ValueError("Precio no numérico, no finito o <= 0")
    if (out.high < out[["open", "low", "close"]].max(axis=1)).any() or (out.low > out[["open", "high", "close"]].min(axis=1)).any():
        raise ValueError("OHLC contradictorio")
    # Session label starts at 00:00 UTC. Conservatively only call the D1 bar
    # 'closed' at the following midnight; source may have Sunday partial days.
    cutoff = pd.Timestamp(as_of) if as_of else pd.Timestamp.now(tz="UTC")
    if cutoff.tzinfo is None: raise ValueError("as_of necesita UTC explícito")
    cutoff = cutoff.tz_convert("UTC")
    out = out.loc[out.index + pd.Timedelta(days=1) <= cutoff]
    if out.empty: raise ValueError("No hay velas diarias ya cerradas al corte")
    return out


def analizar_d1(df: pd.DataFrame, *, source: str, sha256: str, ahora: str | None = None) -> tuple[dict, pd.DataFrame]:
    """Replay historic descriptive states at each close, never tomorrow's bar."""
    now = pd.Timestamp(ahora) if ahora else pd.Timestamp.now(tz="UTC")
    if now.tzinfo is None: raise ValueError("ahora sin timezone")
    now = now.tz_convert("UTC")
    events = []
    for n in range(1, len(df)+1):
        bar_start = df.index[n-1]
        available = bar_start + pd.Timedelta(days=1)
        answer = clasificar(df.iloc[:n],1440,available)
        events.append({
            "fecha_sesion_utc":bar_start.date().isoformat(),
            "cierre":float(df.close.iloc[n-1]),
            "estado":answer["estado"],
            "regimen":answer["regimen"],
            "ruptura":answer["ruptura"],
            "permiso_operar":False,
            "ema20":answer.get("ema20"),
            "ema50":answer.get("ema50"),
            "atr14":answer.get("atr14"),
        })
    states = pd.DataFrame(events)
    latest = states.iloc[-1].to_dict()
    live = clasificar(df,1440,now)
    delta = df.index.to_series().diff().dt.days.dropna()
    report = {
        "version":"v0.5-D1-historico",
        "instrumento":"XAUUSD spot OTC aproximado (mid), no COMEX GC=F ni CFD ejecutable",
        "origen_tercero":source,
        "procedencia_declarada":"Github dataset atribuye datos a Dukascopy; sin autenticar contra fuente original",
        "sha256_original_csv":sha256,
        "momento_analisis_utc":now.isoformat(),
        "fechas":{"primera":df.index.min().date().isoformat(),"ultima":df.index.max().date().isoformat(),"n":len(df)},
        "sesiones_domingo":int(sum(df.index.dayofweek==6)),
        "saltos_mayores_4_dias":int(sum(delta>4)),
        "minimo_velas_para_clasificar":99,
        "distribucion_regimenes_historica":dict(Counter(states.regimen)),
        "distribucion_estados_historica":dict(Counter(states.estado)),
        "ultima_sesion_estudiada":latest,
        "estado_segun_reloj_actual":live["estado"],
        "regimen_segun_reloj_actual":live["regimen"],
        "autorizacion_paper":False,
        "autorizacion_real":False,
        "rentabilidad_medida":False,
        "muestra_previamente_inspeccionada":True,
        "advertencias":[
            "Los precios del proveedor externo no están verificados contra bróker/licencia.",
            "D1 usa días UTC con algunos domingos de sesión parcial: no asumir duración uniforme.",
            "El periodo 2026 ya fue inspeccionado; no es test independiente para estrategias futuras.",
            "Una etiqueta TENDENCIA_BAJISTA o ruptura no equivale a oportunidad rentable.",
            "Solo descriptivo: ningún dato de futuros se utiliza para decidir operaciones.",
        ],
    }
    return report,states


def ejecutar(*, csv: Path | None, fetch_public: bool, output_dir: Path, as_of: str | None = None, now: str | None = None):
    if (csv is None) == (not fetch_public):
        raise ValueError("Usar --csv O --fetch-public (solo uno)")
    if csv:
        raw=csv.read_bytes();source=str(csv.resolve())
    else:
        request=Request(SOURCE_URL,headers={"User-Agent":"Agente-Oro-Vigilante-Research/0.5"})
        with urlopen(request,timeout=25) as response:
            raw=response.read(MAX_BYTES+1)
        source=SOURCE_URL
    cutoff=as_of or now
    df=leer_historico_csv(raw,as_of=cutoff)
    report,states=analizar_d1(df,source=source,sha256=hashlib.sha256(raw).hexdigest(),ahora=now)
    output_dir.mkdir(parents=True,exist_ok=True)
    (output_dir/"reporte_d1_v05.json").write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    states.to_csv(output_dir/"clasificaciones_d1_v05.csv",index=False)
    print(json.dumps({"fechas":report["fechas"],"ultimo":report["ultima_sesion_estudiada"],
                      "estado_reloj":report["estado_segun_reloj_actual"],"regimenes":report["distribucion_regimenes_historica"],
                      "autorizacion_real":False},ensure_ascii=False,indent=2))
    return report


def main():
    ap=argparse.ArgumentParser(description="Ingesta histórica XAUUSD D1 sin operaciones")
    options=ap.add_mutually_exclusive_group(required=True)
    options.add_argument("--csv",type=Path)
    options.add_argument("--fetch-public",action="store_true")
    ap.add_argument("--out",type=Path,default=Path("salidas")/"ingesta_v05")
    ap.add_argument("--as-of",help="Corte UTC conocido (no incluir velas no cerradas)")
    args=ap.parse_args()
    ejecutar(csv=args.csv,fetch_public=args.fetch_public,output_dir=args.out,as_of=args.as_of)

if __name__=="__main__":main()