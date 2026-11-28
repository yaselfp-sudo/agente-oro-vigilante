"""Motor de vigilancia intradia: sin ordenes reales, sin claves de brokers.
El algoritmo de reglas emite candidatos; ML es diagnóstico experimental independiente.
Todas las entradas/salidas son simuladas y no cotizaciones ejecutables.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Optional
import numpy as np
import pandas as pd


def utc_index(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    t = pd.to_datetime(result.index, utc=True, errors="coerce")
    result.index = pd.DatetimeIndex(t)
    result = result[~result.index.isna()]
    result = result[~result.index.duplicated(keep="last")].sort_index()
    result.columns = [str(c).lower() for c in result.columns]
    return result


def closed_bars(df: pd.DataFrame, bar_minutes: int, now: Optional[datetime] = None) -> pd.DataFrame:
    """Descarta vela en formación; proveedor entrega timestamps de inicio de vela."""
    if now is None:
        now = datetime.now(timezone.utc)
    now_utc = pd.Timestamp(now).tz_convert("UTC") if pd.Timestamp(now).tzinfo else pd.Timestamp(now).tz_localize("UTC")
    df = utc_index(df)
    ends = df.index + pd.Timedelta(minutes=bar_minutes)
    return df.loc[ends <= now_utc - pd.Timedelta(seconds=5)].copy()


def indicators(gold: pd.DataFrame) -> pd.DataFrame:
    g = utc_index(gold)
    required = ["open", "high", "low", "close"]
    if len(g) < 80 or any(c not in g.columns for c in required):
        raise ValueError("No hay suficientes velas OHLC de oro (minimo 80).")
    g = g[required].apply(pd.to_numeric, errors="coerce")
    g = g.dropna().loc[lambda x: (x["close"] > 0) & (x["open"] > 0)]
    if len(g) < 80:
        raise ValueError("No hay suficientes datos numericos validos.")
    g["ema10"] = g["close"].ewm(span=10, adjust=False).mean()
    g["ema30"] = g["close"].ewm(span=30, adjust=False).mean()
    delta = g["close"].diff()
    up = delta.clip(lower=0).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    rs = up / down.replace(0, np.nan)
    g["rsi14"] = (100 - (100 / (1 + rs))).mask((down == 0) & (up > 0), 100).mask((down == 0) & (up == 0), 50)
    tr = pd.concat([g["high"] - g["low"], (g["high"] - g["close"].shift()).abs(), (g["low"] - g["close"].shift()).abs()], axis=1).max(axis=1)
    g["atr14"] = tr.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    g["high20_prev"] = g["high"].rolling(20).max().shift(1)
    g["low20_prev"] = g["low"].rolling(20).min().shift(1)
    g["r1"] = g["close"].pct_change(fill_method=None)
    g["r5"] = g["close"].pct_change(5, fill_method=None)
    g["vol20"] = g["r1"].rolling(20).std()
    return g


def dxy_direction(dxy: pd.DataFrame, gold_close_time: pd.Timestamp, max_age_min=25) -> tuple[Optional[str], dict]:
    if dxy is None or len(dxy) < 4:
        return None, {"estado": "SIN DATOS DXY"}
    d = utc_index(dxy)
    if "close" not in d.columns:
        return None, {"estado": "SIN CIERRES DXY"}
    d = d.loc[d.index + pd.Timedelta(minutes=5) <= gold_close_time]
    if len(d) < 4:
        return None, {"estado": "SIN VELAS DXY CERRADAS"}
    last_end = d.index[-1] + pd.Timedelta(minutes=5)
    age = (gold_close_time - last_end).total_seconds() / 60
    if age > max_age_min:
        return None, {"estado": "DXY ANTIGUO", "antiguedad_min": round(age, 1)}
    last, old = float(d["close"].iloc[-1]), float(d["close"].iloc[-4])
    if last <= 0 or old <= 0:
        return None, {"estado": "DXY INVALIDO"}
    change = (last / old - 1) * 100
    direction = "BAJA" if change <= -0.015 else "SUBE" if change >= 0.015 else "NEUTRO"
    return direction, {"estado": "OK", "precio": round(last, 4), "cambio_15m_pct": round(change, 4), "fecha_utc": last_end.isoformat(), "antiguedad_min": round(age, 1)}


def candidate(g: pd.DataFrame, dxy_dir: Optional[str], require_dxy=True) -> dict:
    last = g.iloc[-1]
    price = float(last["close"])
    rsi = float(last["rsi14"])
    atr = float(last["atr14"])
    gap = (float(last["ema10"]) - float(last["ema30"])) / price
    atr_pct = atr / price * 100
    slope = float(g["ema10"].iloc[-1] - g["ema10"].iloc[-6])
    mode = "LATERAL"
    side = None
    reason = "Sin ruptura confirmada de 20 velas con filtros de tendencia y RSI."
    up = gap > 0.00005 and slope > 0 and 53 <= rsi <= 73 and price > float(last["high20_prev"])
    down = gap < -0.00005 and slope < 0 and 27 <= rsi <= 47 and price < float(last["low20_prev"])
    if up:
        mode = "ALCISTA"
    elif down:
        mode = "BAJISTA"
    elif gap > 0.00005:
        mode = "TENDENCIA ALCISTA SIN ENTRADA"
    elif gap < -0.00005:
        mode = "TENDENCIA BAJISTA SIN ENTRADA"
    if not (0.015 <= atr_pct <= 1.5):
        reason = f"Volatilidad fuera del rango de prueba ({atr_pct:.3f}% ATR)."
    elif up or down:
        if require_dxy and dxy_dir is None:
            reason = "DXY no disponible o antiguo: se bloquea la entrada."
        elif require_dxy and ((up and dxy_dir != "BAJA") or (down and dxy_dir != "SUBE")):
            reason = f"DXY no confirma ({dxy_dir})."
        else:
            side = "COMPRA" if up else "VENTA"
            reason = "Ruptura de 20 velas + EMA + RSI + volatilidad" + (" + confirmacion DXY." if require_dxy else "; sin exigir DXY.")
    return {"direccion": side, "tendencia": mode, "motivo": reason,
            "precio": round(price, 4), "rsi": round(rsi, 2), "atr": round(atr, 4),
            "atr_pct": round(atr_pct, 4), "ema10": round(float(last["ema10"]), 4),
            "ema30": round(float(last["ema30"]), 4)}


def simulate_bar_exit(position: dict, bar: pd.Series, costs_pct: float, slip_pct: float) -> Optional[dict]:
    """Paradas por OHLC. Si SL y TP coinciden en la vela se asume SL primero."""
    side = position["lado"]
    o, h, l, c = (float(bar[k]) for k in ("open", "high", "low", "close"))
    stop, take = float(position["stop"]), float(position["objetivo"])
    if side == "COMPRA":
        if o <= stop:  # gap adverso
            raw, why = o, "gap_stop"
        elif l <= stop:
            raw, why = stop, "stop"
        elif o >= take:
            raw, why = o, "gap_objetivo"
        elif h >= take:
            raw, why = take, "objetivo"
        else:
            return None
        exit_price = raw * (1 - slip_pct/100)
        gross = (exit_price - position["entrada"]) * position["unidades"]
    else:
        if o >= stop:
            raw, why = o, "gap_stop"
        elif h >= stop:
            raw, why = stop, "stop"
        elif o <= take:
            raw, why = o, "gap_objetivo"
        elif l <= take:
            raw, why = take, "objetivo"
        else:
            return None
        exit_price = raw * (1 + slip_pct/100)
        gross = (position["entrada"] - exit_price) * position["unidades"]
    fees = position["entrada"] * position["unidades"] * costs_pct / 100 + exit_price * position["unidades"] * costs_pct / 100
    return {"precio_salida": round(exit_price, 5), "motivo": why, "pnl_neto_usd": round(gross - fees, 4), "comisiones_usd": round(fees, 4)}


def open_paper_trade(side: str, open_price: float, atr: float, balance: float, risk_pct: float, slip_pct: float) -> Optional[dict]:
    if not (math.isfinite(atr) and math.isfinite(open_price)) or atr <= 0 or open_price <= 0 or balance <= 0:
        return None
    price = open_price * (1 + slip_pct/100 if side == "COMPRA" else 1 - slip_pct/100)
    dist = max(atr * 1.5, price * 0.0003)
    qty = min(balance * risk_pct/100 / dist, balance / price)  # sin apalancamiento en demo
    if qty <= 0:
        return None
    return {"lado": side, "entrada": round(price, 5), "stop": round(price - dist if side == "COMPRA" else price + dist, 5),
            "objetivo": round(price + 2.5*atr if side == "COMPRA" else price - 2.5*atr, 5),
            "unidades": round(qty, 8), "capital_referencia_usd": round(balance, 2)}


def ml_diagnostic(gold: pd.DataFrame) -> dict:
    """Clasificador exploratorio genuino; NO forma parte de la orden de entrada.
    Estimacion de subida a 5 velas; separacion temporal para evitar fuga del objetivo.
    """
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.metrics import balanced_accuracy_score
        g = indicators(gold).copy()
        g["ema_gap"] = (g["ema10"] - g["ema30"]) / g["close"]
        g["atr_norm"] = g["atr14"] / g["close"]
        g["rsi_norm"] = g["rsi14"] / 100
        feats = ["r1", "r5", "ema_gap", "atr_norm", "rsi_norm", "vol20"]
        g = g.replace([np.inf, -np.inf], np.nan)
        feats_df = g.dropna(subset=feats).copy()
        n = len(feats_df)
        if n < 400:
            return {"estado": "insuficientes_datos", "minimo": 400, "actual": n}
        label = (feats_df["close"].shift(-5) > feats_df["close"]).astype(float)
        label.iloc[-5:] = np.nan
        feasible = feats_df.iloc[:-5].copy()
        feasible["target"] = label.iloc[:-5].astype(int)
        cut = int(len(feasible) * 0.7)
        train = feasible.iloc[:max(0, cut-5)]
        test = feasible.iloc[cut:]
        if len(train) < 100 or len(test) < 50 or train.target.nunique() < 2 or test.target.nunique() < 2:
            return {"estado": "muestra_no_valida"}
        clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=600, random_state=42))
        clf.fit(train[feats], train["target"])
        pred = clf.predict(test[feats])
        balanced_acc = float(balanced_accuracy_score(test.target, pred))
        p_up = float(clf.predict_proba(feats_df[feats].iloc[-1:])[0, 1])
        return {"estado": "exploratorio", "prob_subida_5m": round(p_up, 3),
                "acierto_equilibrado_fuera_muestra": round(balanced_acc, 3),
                "sesiones_entrenamiento": len(train), "sesiones_prueba": len(test),
                "aviso": "No validado como senal operable; no activa operaciones."}
    except Exception as ex:
        return {"estado": "no_disponible", "motivo": str(ex)[:150]}
