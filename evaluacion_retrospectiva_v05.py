"""Offline, deterministic research. No broker, order API, fitting or live trading.

Labels are retrospective outcomes and NEVER inputs to the simulator.
All existing data are inspected development data, regardless of split name.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ingesta_multitemporal_v05 import NAMES, cargar_csv, clock_utc
from regimen_v05 import INTERVALOS_MIN, clasificar, _validar


@dataclass(frozen=True)
class Costes:
    # Scenario assumptions, NOT measured executable broker quotes.
    spread_bps: float = 5.0
    slippage_bps: float = 2.0
    commission_bps: float = 1.0
    carry_bps_day: float = 1.0

    def __post_init__(self):
        if any(not math.isfinite(v) or v < 0 for v in asdict(self).values()):
            raise ValueError("Costes finitos y no negativos obligatorios")
        if self.spread_bps + self.slippage_bps + self.commission_bps >= 10000:
            raise ValueError("Costes fuera de rango")


@dataclass(frozen=True)
class Config:
    initial_cash: float = 10000.0
    risk_fraction: float = 0.005
    stop_atr: float = 2.0
    max_hold_bars: int = 48
    unit_step: float = 0.001

    def __post_init__(self):
        if any(not math.isfinite(v) or v <= 0 for v in asdict(self).values()):
            raise ValueError("Configuracion positiva y finita obligatoria")
        if self.risk_fraction > 1 or int(self.max_hold_bars) != self.max_hold_bars:
            raise ValueError("Riesgo o plazo invalido")


STRATEGIES = ("NO_OPERAR", "TENDENCIA", "RUPTURA", "COMPRAR_MANTENER")


def classify_history(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Full expanding prefixes: retain EMA state; never truncate warmup arbitrarily."""
    delta = pd.Timedelta(minutes=INTERVALOS_MIN[timeframe])
    rows = [clasificar(df.iloc[:i + 1], INTERVALOS_MIN[timeframe], t + delta)
            for i, t in enumerate(df.index)]
    return pd.DataFrame(rows, index=df.index + delta)


def align_signals(signals: pd.DataFrame, opens: pd.DatetimeIndex, minutes: int) -> pd.DataFrame:
    """Strictly earlier availability; equal-time close/open never assumed executable."""
    if not signals.index.is_monotonic_increasing or signals.index.has_duplicates:
        raise ValueError("Senales desordenadas o duplicadas")
    left = pd.DataFrame({"execution_time": opens})
    right = signals.copy().rename_axis("available_at").reset_index()
    out = pd.merge_asof(left, right, left_on="execution_time", right_on="available_at",
                        direction="backward", allow_exact_matches=False,
                        tolerance=pd.Timedelta(minutes=3 * minutes))
    return out.set_index("execution_time")


def target(signal: dict, strategy: str) -> int:
    if strategy not in STRATEGIES:
        raise ValueError("Estrategia desconocida")
    if strategy == "NO_OPERAR":
        return 0
    if strategy == "COMPRAR_MANTENER":
        return 1
    if signal.get("estado") != "OK":
        return 0
    regime = signal.get("regimen")
    side = 1 if regime == "TENDENCIA_ALCISTA" else -1 if regime == "TENDENCIA_BAJISTA" else 0
    if strategy == "RUPTURA" and signal.get("ruptura") != ("ALCISTA" if side == 1 else "BAJISTA"):
        return 0
    return side


def simulate(bars: pd.DataFrame, signals: pd.DataFrame, *, timeframe: str,
             start: object, end: object, strategy: str, side: str,
             costs: Costes = Costes(), config: Config = Config()) -> dict:
    """Cash-funded long proxy only. A negative target is recorded and blocked.

    A short on XAUUSD is not made executable by limiting notional to equity.
    There is deliberately no allow_short switch, margin or borrowing facility.
    Both trend hypotheses exit when their target disappears; stops win intrabar.
    Buy/hold is an unlevered comparator, with no stop and a single entry per fold.
    """
    start, end = clock_utc(start), clock_utc(end)
    if start >= end or side not in ("BID", "MID") or strategy not in STRATEGIES:
        raise ValueError("Intervalo, lado o estrategia invalido")
    delta = pd.Timedelta(minutes=INTERVALOS_MIN[timeframe])
    _validar(bars, INTERVALOS_MIN[timeframe], bars.index[-1] + delta)
    # Include no bar that closes beyond the fold boundary. Warmup can precede start.
    sample = bars.loc[(bars.index >= start) & (bars.index + delta <= end)]
    aligned = align_signals(signals, sample.index, INTERVALOS_MIN[timeframe])
    cash, position = config.initial_cash, None
    trades, equity, blocked_shorts = [], [], 0
    total_cost, entered, last_time = 0.0, False, None
    fee = costs.commission_bps / 10000
    spread = costs.spread_bps / 10000
    slip = costs.slippage_bps / 10000

    def buy(price):
        return price * (1 + (spread if side == "BID" else spread / 2) + slip)

    def sell(price):
        return price * (1 - (0 if side == "BID" else spread / 2) - slip)

    def close(price, when, reason):
        nonlocal cash, position, total_cost
        execution = sell(price)
        commission = position["units"] * execution * fee
        exit_cost = position["units"] * (price - execution) + commission
        total_cost += exit_cost
        cash += position["units"] * execution - commission
        trades.append({**position, "exit_time": when.isoformat(), "exit_price": execution,
                       "exit_reason": reason, "net_pnl": cash - position["cash_before"],
                       "exit_cost": exit_cost})
        position = None

    for i, (t, bar) in enumerate(sample.iterrows()):
        sig = aligned.loc[t].to_dict()
        requested = target(sig, strategy)
        if requested < 0:
            blocked_shorts += 1
        desired = max(0, requested)
        if position is not None:
            days = (t - last_time).total_seconds() / 86400
            charge = position["units"] * position["entry_price"] * costs.carry_bps_day / 10000 * days
            cash -= charge
            total_cost += charge
            position["carry_cost"] += charge
            if bar.open <= position["stop"]:
                close(float(bar.open), t, "STOP_GAP")
            elif desired == 0 or i - position["entry_bar"] >= config.max_hold_bars and strategy != "COMPRAR_MANTENER":
                close(float(bar.open), t, "NO_OPERAR_O_PLAZO")
        # Never reverse/reenter in the same bar after an exit.
        exited_here = bool(trades and trades[-1]["exit_time"] == t.isoformat())
        if position is None and desired and not exited_here and cash > 0:
            atr = sig.get("atr14", float("nan"))
            baseline = strategy == "COMPRAR_MANTENER"
            if (baseline and not entered) or (not baseline and np.isfinite(atr) and atr > 0):
                entry = buy(float(bar.open))
                distance = config.stop_atr * atr if not baseline else 0
                stop = float(bar.open) - distance if not baseline else 0.0
                if stop > 0 or baseline:
                    # Budget includes both commissions and modeled entry/stop friction.
                    # Cash reserve for carrying through the entire remaining fold,
                    # including weekend gaps. Costs may never create a cash loan.
                    carry_reserve = entry * costs.carry_bps_day / 10000 * (end - t).total_seconds() / 86400
                    loss_per_unit = entry * (1 + fee) - sell(stop) * (1 - fee) + carry_reserve if not baseline else float("inf")
                    budget_units = cash / (entry * (1 + fee) + carry_reserve)
                    risk_units = cash * config.risk_fraction / loss_per_unit if not baseline else budget_units
                    units = math.floor(min(budget_units, risk_units) / config.unit_step) * config.unit_step
                    if units > 0:
                        before = cash
                        entry_cost = units * (entry - bar.open + entry * fee)
                        cash -= units * entry * (1 + fee)
                        total_cost += entry_cost
                        position = {"entry_time": t.isoformat(), "signal_available_at":
                                    sig["available_at"].isoformat() if pd.notna(sig.get("available_at")) else None,
                                    "entry_price": entry, "units": units, "stop": stop,
                                    "entry_bar": i, "cash_before": before, "entry_cost": entry_cost,
                                    "carry_cost": 0.0}
                        entered = True
        if position is not None:
            # Charge bar duration, including the entry and final liquidation bar.
            charge = position["units"] * position["entry_price"] * costs.carry_bps_day / 10000 * delta.total_seconds() / 86400
            cash -= charge
            total_cost += charge
            position["carry_cost"] += charge
            if bar.low <= position["stop"]:
                close(float(position["stop"]), t + delta, "STOP_INTRABAR")
            elif i == len(sample) - 1:
                close(float(bar.close), t + delta, "FIN_VENTANA")
        value = cash + (position["units"] * sell(float(bar.close)) * (1 - fee) if position else 0)
        equity.append({"time": (t + delta).isoformat(), "equity": value, "cash": cash})
        last_time = t + delta
    values = np.array([config.initial_cash] + [e["equity"] for e in equity])
    drawdown = values / np.maximum.accumulate(values) - 1
    return {"strategy": strategy, "start": start.isoformat(), "end_exclusive": end.isoformat(),
            "status": "EVALUADO_DESCRIPTIVO" if len(sample) else "SIN_DATOS",
            "bars": len(sample), "initial_cash": config.initial_cash, "final_equity": cash,
            "net_return_pct": 100 * (cash / config.initial_cash - 1) if len(sample) else None,
            "max_drawdown_pct_close": 100 * float(drawdown.min()) if len(sample) else None,
            "costs_usd": total_cost, "blocked_short_signals": blocked_shorts,
            "instrument": "XAUUSD_PROXY_NO_EJECUTABLE", "short_policy": "BLOQUEADO_SIN_INSTRUMENTO",
            "operational_policy": "NO_OPERAR", "real_orders": 0, "validated_profitability": False,
            "cost_assumptions": asdict(costs), "config": asdict(config),
            "trades": trades, "equity": equity}


def detection_windows(bars: pd.DataFrame, signals: pd.DataFrame, *, minutes: int,
                      start: object, end: object, horizon: int = 12, threshold: float = 0.02) -> dict:
    """Ex-post nonoverlapping 12-bar windows; first +/-2% CLOSE crossing.

    'Onset' is a fixed window anchor, not an asserted economic turning point.
    Misses remain misses; tail windows and fold-crossing labels are censored.
    Signals can preexist the anchor; their zero delay is reported separately.
    """
    if horizon < 1 or int(horizon) != horizon or not 0 < threshold < 1:
        raise ValueError("Horizonte o umbral invalido")
    delta = pd.Timedelta(minutes=minutes)
    df = bars.loc[(bars.index >= clock_utc(start)) & (bars.index + delta <= clock_utc(end))]
    events, non_events, censored = [], 0, 0
    for i in range(0, len(df), horizon):
        window = df.iloc[i:i + horizon + 1]
        if len(window) < horizon + 1:
            censored += 1
            continue
        returns = window.close / window.close.iloc[0] - 1
        hits = np.flatnonzero(returns.abs().to_numpy() >= threshold)
        if not len(hits):
            non_events += 1
            continue
        hit = int(hits[0])
        direction = "TENDENCIA_ALCISTA" if returns.iloc[hit] > 0 else "TENDENCIA_BAJISTA"
        onset, confirmation, finish = window.index[0] + delta, window.index[hit] + delta, window.index[-1] + delta
        eligible = signals.loc[(signals.index >= onset) & (signals.index <= finish)]
        found = eligible.loc[(eligible.estado == "OK") & (eligible.regimen == direction)]
        detected = found.index[0] if len(found) else None
        events.append({"onset_anchor": onset.isoformat(), "threshold_confirmed_at": confirmation.isoformat(),
                       "window_end": finish.isoformat(), "direction": direction,
                       "detected_at": detected.isoformat() if detected is not None else None,
                       "already_present_at_anchor": bool(detected == onset),
                       "latency_minutes": (detected - onset).total_seconds() / 60 if detected is not None else None,
                       "detected_by_confirmation": bool(detected is not None and detected <= confirmation)})
    return {"definition": "ANCLA_FIJA_12_BARRAS_CRUCE_CIERRE_2PCT_EX_POST",
            "horizon_bars": horizon, "threshold": threshold, "events": events,
            "non_event_windows": non_events, "censored_tail_windows": censored,
            "missed": sum(e["detected_at"] is None for e in events),
            "already_present": sum(e["already_present_at_anchor"] for e in events),
            "detected_by_confirmation": sum(e["detected_by_confirmation"] for e in events)}


def turning_events(bars: pd.DataFrame, signals: pd.DataFrame, *, minutes: int,
                   start: object, end: object, threshold: float = .02) -> dict:
    """Ex-post directional changes from running CLOSE extremes, reset per fold.

    A 2% retracement confirms a prior peak/trough. Its timestamp is an outcome
    anchor known only later. It is never available to a strategy at the pivot.
    """
    if not 0 < threshold < 1:
        raise ValueError("Umbral invalido")
    delta = pd.Timedelta(minutes=minutes)
    df = bars.loc[(bars.index >= clock_utc(start)) & (bars.index + delta <= clock_utc(end))]
    events = []
    if df.empty:
        return {"events": [], "status": "SIN_DATOS"}
    peak = trough = float(df.close.iloc[0])
    peak_time = trough_time = df.index[0] + delta
    direction = 0
    for t, price in df.close.items():
        t += delta
        if direction >= 0:
            if price > peak:
                peak, peak_time = float(price), t
            if price <= peak * (1 - threshold):
                events.append({"onset": peak_time, "confirmation": t, "direction": "TENDENCIA_BAJISTA"})
                direction = -1
                trough, trough_time = float(price), t
                continue
        if direction <= 0:
            if price < trough:
                trough, trough_time = float(price), t
            if price >= trough * (1 + threshold):
                events.append({"onset": trough_time, "confirmation": t, "direction": "TENDENCIA_ALCISTA"})
                direction = 1
                peak, peak_time = float(price), t
    output = []
    for i, event in enumerate(events):
        finish = events[i + 1]['onset'] if i + 1 < len(events) else df.index[-1] + delta
        eligible = signals.loc[(signals.index >= event['onset']) & (signals.index <= finish)]
        found = eligible.loc[(eligible.estado == 'OK') & (eligible.regimen == event['direction'])]
        detected = found.index[0] if len(found) else None
        output.append({"onset_extreme_close": event['onset'].isoformat(),
                       "confirmed_at": event['confirmation'].isoformat(), "direction": event['direction'],
                       "observation_end": finish.isoformat(), "right_censored": i == len(events) - 1,
                       "detected_at": detected.isoformat() if detected is not None else None,
                       "already_present_at_onset": bool(detected == event['onset']),
                       "latency_minutes": (detected - event['onset']).total_seconds() / 60 if detected is not None else None,
                       "confirmation_delay_minutes": (event['confirmation'] - event['onset']).total_seconds() / 60,
                       "detected_by_confirmation": bool(detected is not None and detected <= event['confirmation'])})
    return {"definition": "GIRO_EX_POST_2PCT_DESDE_EXTREMO_DE_CIERRE", "threshold": threshold,
            "warning": "El extremo no era identificable como giro en tiempo real; no mide anticipacion causal.",
            "events": output}


FOLDS = (("desarrollo_inspeccionado", "2026-10-01T00:00:00Z", "2026-11-01T00:00:00Z"),
         ("noviembre_inspeccionado", "2026-11-01T00:00:00Z", "2026-11-23T00:00:00Z"),
         ("posterior_no_validado", "2026-11-23T00:00:00Z", "2026-12-01T00:00:00Z"))


def run(input_dir: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    report = {"version": "v0.5-retrospectiva-1", "operational_policy": "NO_OPERAR",
              "real_orders": 0, "out_of_sample": False, "validated_profitability": False,
              "recent_verified_data_status": "BLOQUEADO_SIN_FUENTE_VERIFICADA",
              "as_of": "2026-12-01T00:00:00Z", "frames": {},
              "limitations": ["Datos atribuidos no autenticados; cobertura upstream retrocede al 11 noviembre.",
                              "Costes base y estres son supuestos, no tarifas ejecutables verificadas.",
                              "BID intradia y MID diario; no comparar como identicos instrumentos.",
                              "Latencia frente a anclas fijas, no frente al verdadero inicio de tendencia.",
                              "Drawdown al cierre; stops pueden perder mas que el presupuesto por gaps.",
                              "Todos los resultados historicos son exploratorios, sin seleccion de ganador."]}
    for tf, minutes in INTERVALOS_MIN.items():
        path = input_dir / NAMES[tf]
        if not path.exists():
            report["frames"][tf] = {"status": "SIN_DATOS"}
            continue
        loaded = cargar_csv(path, timeframe=tf, as_of=report["as_of"])
        signals = classify_history(loaded.candles, tf)
        signals.to_csv(out / f"signals_{tf}.csv", index_label="available_at")
        result = {"source": loaded.meta, "folds": {}}
        for label, start, end in FOLDS:
            simulations = []
            for scenario, costs in (("base", Costes()), ("estres", Costes(15, 5, 2, 3))):
                for strategy in STRATEGIES:
                    sim = simulate(loaded.candles, signals, timeframe=tf, start=start, end=end,
                                   strategy=strategy, side=loaded.meta["lado"], costs=costs)
                    detail = f"{tf}_{label}_{scenario}_{strategy}.json"
                    (out / detail).write_text(json.dumps(sim, indent=2, allow_nan=False), encoding="utf-8")
                    simulations.append({k: v for k, v in sim.items() if k not in ("trades", "equity")}
                                       | {"scenario": scenario, "trade_count": len(sim["trades"]), "detail": detail})
            result["folds"][label] = {"out_of_sample": False, "simulations": simulations,
                "detection": detection_windows(loaded.candles, signals, minutes=minutes, start=start, end=end),
                "turning_events": turning_events(loaded.candles, signals, minutes=minutes, start=start, end=end)}
        report["frames"][tf] = result
    report["code_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.input_dir, args.out)
    print(json.dumps({"policy": result["operational_policy"], "frames": list(result["frames"]),
                      "recent_data": result["recent_verified_data_status"]}))
