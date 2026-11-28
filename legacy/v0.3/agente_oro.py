"""Agente Oro Lab v0.1: investigación sin órdenes reales ni acceso a cuentas.

El precio GC=F son futuros de oro, que NO equivalen a XAUUSD spot.
Se usa el cierre en t para decidir una posición abierta en t+1,
y el retorno simulado entre las aperturas t+1 y t+2, con costes hipotéticos.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BASE = Path(__file__).resolve().parent
OUT = BASE / "salidas"
FEATURES = ["gold_r1", "gold_r5", "gold_r20", "gold_vol20", "gold_range", "dxy_r1", "dxy_r5", "dxy_vol20", "corr20"]
COST_BPS_PER_UNIT_CHANGE = 5.0  # hypothetical cost (spread+commission+slippage)
P_BUY = 0.57
P_SELL = 0.43


def _clean_index(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    idx = pd.DatetimeIndex(pd.to_datetime(df.index, errors="coerce", utc=True))
    df.index = idx.tz_convert(None).normalize()
    df = df[~df.index.isna()]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def load_csv(path: str, required: tuple[str, ...]) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip().str.lower()
    date_key = next((c for c in ("date", "datetime", "time", "timestamp") if c in df.columns), None)
    if not date_key:
        raise ValueError(f"En {path} falta columna Date")
    missing = [x for x in required if x.lower() not in df.columns]
    if missing:
        raise ValueError(f"En {path} faltan columnas {missing}")
    df.index = pd.to_datetime(df[date_key], errors="coerce", utc=True)
    df = df.drop(columns=[date_key])
    for c in required:
        df[c.lower()] = pd.to_numeric(df[c.lower()], errors="coerce")
    return _clean_index(df)


def yahoo_history(ticker: str, years: int = 10) -> pd.DataFrame:
    import yfinance as yf
    df = yf.Ticker(ticker).history(period=f"{years}y", interval="1d", auto_adjust=False, raise_errors=False)
    if df is None or len(df) < 20:
        raise RuntimeError(f"Yahoo no devolvio historial suficiente para {ticker}; no se usaran datos inventados.")
    df = _clean_index(df)
    df.columns = [str(c).lower() for c in df.columns]
    return df


def get_sources(args: argparse.Namespace) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame | None, dict]:
    gold = load_csv(args.gold_csv, ("open", "high", "low", "close")) if args.gold_csv else yahoo_history("GC=F")
    dxy = load_csv(args.dxy_csv, ("close",)) if args.dxy_csv else yahoo_history("DX-Y.NYB")
    yields = None
    if args.us10_csv:
        yields = load_csv(args.us10_csv, ("close",))
    elif not args.gold_csv and not args.dxy_csv:
        try:
            yields = yahoo_history("^TNX")
        except Exception as e:
            print(f"Nota: bonos US10 opcionales no disponibles ({e}). Se continua sin ellos.")
    provenance = {
        "gold": str(args.gold_csv) if args.gold_csv else "Yahoo GC=F, futuros de oro (NO XAUUSD spot)",
        "dxy": str(args.dxy_csv) if args.dxy_csv else "Yahoo DX-Y.NYB",
        "us10": str(args.us10_csv) if args.us10_csv else ("Yahoo ^TNX" if yields is not None else "no incluido"),
    }
    return gold, dxy, yields, provenance


def prepare(gold: pd.DataFrame, dxy: pd.DataFrame, yields: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[str]]:
    # Strict inner join; no forward filling future observations.
    joined = gold[["open", "high", "low", "close"]].rename(columns=lambda c: f"gold_{c}")
    joined = joined.join(dxy[["close"]].rename(columns={"close": "dxy_close"}), how="inner")
    feats = FEATURES.copy()
    if yields is not None:
        joined = joined.join(yields[["close"]].rename(columns={"close": "us10_close"}), how="inner")
        joined["us10_change"] = joined["us10_close"].diff()
        feats.append("us10_change")
    for key in ("gold", "dxy"):
        joined[f"{key}_r1"] = joined[f"{key}_close"].pct_change(fill_method=None)
        joined[f"{key}_r5"] = joined[f"{key}_close"].pct_change(5, fill_method=None)
    joined["gold_r20"] = joined["gold_close"].pct_change(20, fill_method=None)
    joined["gold_vol20"] = joined["gold_r1"].rolling(20, min_periods=20).std()
    joined["dxy_vol20"] = joined["dxy_r1"].rolling(20, min_periods=20).std()
    joined["corr20"] = joined["gold_r1"].rolling(20, min_periods=20).corr(joined["dxy_r1"])
    joined["gold_range"] = (joined["gold_high"] - joined["gold_low"]) / joined["gold_close"]

    # At decision time close(t), next entry is opening price of t+1,
    # and exit is opening price of t+2; avoids same-close fills.
    joined["entry_next_open"] = joined["gold_open"].shift(-1)
    joined["exit_following_open"] = joined["gold_open"].shift(-2)
    joined["future_return"] = joined["exit_following_open"] / joined["entry_next_open"] - 1
    joined["target"] = (joined["future_return"] > 0).astype(int)
    joined = joined.replace([np.inf, -np.inf], np.nan)
    joined = joined.dropna(subset=feats + ["future_return", "entry_next_open", "exit_following_open"])
    joined = joined.loc[(joined["gold_open"] > 0) & (joined["dxy_close"] > 0)].copy()
    if len(joined) < 300:
        raise RuntimeError(f"Solo hay {len(joined)} sesiones utiles; se necesitan al menos 300 para evaluar con seriedad.")
    if len(joined) and (joined.index[-1] - joined.index[0]).days < 400:
        raise RuntimeError("Se necesita mas cobertura temporal para evaluar resultados.")
    return joined, feats


def split_and_predict(df: pd.DataFrame, feats: list[str]):
    n = len(df)
    cutoff = int(n * 0.70)
    gap = 2
    train = df.iloc[:cutoff-gap]
    test = df.iloc[cutoff:].copy()
    if train["target"].nunique() != 2:
        raise RuntimeError("El periodo de entrenamiento no contiene suficientes subidas y bajadas.")
    pipe = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1500, random_state=42))
    pipe.fit(train[feats], train["target"])
    test["prob_up"] = pipe.predict_proba(test[feats])[:, 1]
    test["pos_ia"] = np.select([test["prob_up"] >= P_BUY, test["prob_up"] <= P_SELL], [1, -1], default=0).astype(int)
    test["pos_dxy"] = np.select([test["dxy_r1"] < -0.0015, test["dxy_r1"] > 0.0015], [1, -1], default=0).astype(int)
    test["pos_referencia"] = 1
    return test, pipe, train.index[-1].date().isoformat()


def performance(test: pd.DataFrame, col: str) -> tuple[dict, pd.Series]:
    pos = test[col].astype(float)
    turnover = pos.diff().fillna(pos).abs()  # new position incurs one-way friction
    # Close any remaining position at the end of the test.
    turnover.iloc[-1] += abs(pos.iloc[-1])
    costs = turnover * COST_BPS_PER_UNIT_CHANGE / 10000
    net = pos * test["future_return"] - costs
    equity = (1 + net).cumprod()
    drawdown = equity / equity.cummax() - 1
    active = pos.ne(0)
    result = {
        "dias_prueba": int(len(test)),
        "dias_actividad": int(active.sum()),
        "cambios_posicion_unidades": float(turnover.sum()),
        "rendimiento_neto_pct": round(float((equity.iloc[-1] - 1) * 100), 3),
        "max_caida_pct": round(float(drawdown.min() * 100), 3),
        "acierto_dias_activos_pct": round(float((net[active] > 0).mean() * 100), 2) if active.any() else None,
        "rentabilidad_media_diaria_pct": round(float(net.mean() * 100), 4),
    }
    return result, net


def run(gold: pd.DataFrame, dxy: pd.DataFrame, yields: pd.DataFrame | None, provenance: dict, out: Path = OUT) -> dict:
    df, feats = prepare(gold, dxy, yields)
    test, model, train_end = split_and_predict(df, feats)
    results = {}
    for name, col in (("agente_ia", "pos_ia"), ("inversion_dxy", "pos_dxy"), ("oro_siempre_largo", "pos_referencia")):
        results[name], test[f"ret_{name}"] = performance(test, col)
    test.reset_index(names="fecha_decision").to_csv(out / "operaciones_prueba.csv", index=False)
    report = {
        "version": "v0.1",
        "momento_utc": datetime.now(timezone.utc).isoformat(),
        "muestra": {"sesiones": len(df), "inicio": df.index[0].date().isoformat(), "fin": df.index[-1].date().isoformat(), "fin_entrenamiento": train_end, "inicio_prueba": test.index[0].date().isoformat()},
        "origen_datos": provenance,
        "modelo": "LogisticRegression, entrenado solo en pasado, probabilidades 0.57/0.43; sin retraining en test",
        "ejecucion": "senal al cierre t; operacion simulada desde apertura t+1 hasta apertura t+2; sin apalancamiento",
        "costes": {"bps_por_unidad_cambio_posicion": COST_BPS_PER_UNIT_CHANGE, "comentario": "Supuesto artificial, NO costes reales del broker"},
        "resultados_fuera_de_muestra": results,
        "advertencia": "Solo investigacion. NO XAUUSD spot si se uso GC=F. NO demuestra rentabilidad futura.",
    }
    (out / "resumen.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["AGENTE ORO LAB v0.1 - INFORME DE INVESTIGACION", "NO TRADING REAL, NO GANANCIAS GARANTIZADAS", "", f"DATOS: {provenance['gold']} y {provenance['dxy']}", f"SESIONES UTILIZADAS: {len(df)} ({report['muestra']['inicio']} a {report['muestra']['fin']})", f"ULTIMA SESION ENTRENAMIENTO: {train_end}", f"INICIO PRUEBA (INEDITA PARA MODELO): {report['muestra']['inicio_prueba']}", "", "RESULTADOS EN EL PERIODO DE PRUEBA:"]
    for key, v in results.items():
        lines.extend([f"  {key}:", f"    Rendimiento neto hipotetico: {v['rendimiento_neto_pct']}%", f"    Peor caida de capital:       {v['max_caida_pct']}%", f"    Dias operando:              {v['dias_actividad']}/{v['dias_prueba']}", f"    Acierto dias activos:       {v['acierto_dias_activos_pct']}%"])
    lines.extend(["", "NOTAS:", "- Datos diarios y costes HIPOTETICOS; los resultados NO permiten sacar conclusiones sobre trading real.", "- Simulacion open-to-open sin stops intradiarios, financiacion ni requisitos de margen.", "- Si el modelo no supera persistentemente a la regla simple y referencia, no merece automatizarse.", "- Ver resumen.json y operaciones_prueba.csv para auditar las cifras."])
    (out / "resumen.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Investigacion historica oro/DXY - NO opera dinero real")
    parser.add_argument("--gold-csv", help="CSV con Date,Open,High,Low,Close")
    parser.add_argument("--dxy-csv", help="CSV con Date,Close")
    parser.add_argument("--us10-csv", help="CSV opcional bonos US10 con Date,Close")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        gold, dxy, us10, provenance = get_sources(args)
        report = run(gold, dxy, us10, provenance, OUT)
        print((OUT / "resumen.txt").read_text(encoding="utf-8"))
        print(f"Archivos guardados en {OUT}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("No se han inventado datos ni resultados. Consulta LEEME.txt.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
