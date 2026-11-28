"""Análisis exploratorio oro–DXY, sin trading real ni datos inventados.

El índice horario de velas debe ser el INICIO del intervalo en UTC. La
comparación se hace solo para velas sincronizadas y consecutivas.
"""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Optional
import numpy as np
import pandas as pd

LAGS = (1, 2, 3, 6, 12)
DEFAULT_COST_BPS_SIDE = 4.0
DEFAULT_SLIPPAGE_BPS_SIDE = 2.0


def clean_bars(df: pd.DataFrame, fields: tuple[str, ...], interval_min: int, *, cutoff: Optional[datetime] = None) -> pd.DataFrame:
    if df is None or df.empty:
        raise ValueError("Proveedor devolvio tabla vacia")
    data = df.copy()
    data.columns = [str(x).strip().lower() for x in data.columns]
    missing = set(fields) - set(data.columns)
    if missing:
        raise ValueError(f"Faltan columnas: {sorted(missing)}")
    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError("El indice debe contener fechas/hora")
    if data.index.tz is None:
        raise ValueError("La hora debe incluir zona UTC o desplazamiento; no se permiten timestamps ambiguos")
    idx = pd.DatetimeIndex(data.index).tz_convert("UTC")
    data.index = idx
    data = data[~data.index.duplicated(keep="last")].sort_index()
    for col in fields:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    data = data.dropna(subset=list(fields))
    if "high" in fields:
        data = data.loc[(data["low"] <= data["high"]) & (data["high"] >= data[["open","close"]].max(axis=1)) & (data["low"] <= data[["open","close"]].min(axis=1))]
    data = data.loc[(data[list(fields)] > 0).all(axis=1)]
    if cutoff is not None:
        t = pd.Timestamp(cutoff)
        t = t.tz_convert("UTC") if t.tzinfo else t.tz_localize("UTC")
        data = data.loc[data.index + pd.Timedelta(minutes=interval_min) <= t - pd.Timedelta(seconds=5)]
    return data


def exact_join(gold: pd.DataFrame, dollar: pd.DataFrame, interval_min: int, *, cutoff: Optional[datetime]=None) -> tuple[pd.DataFrame, dict]:
    g = clean_bars(gold, ("open", "high", "low", "close"), interval_min, cutoff=cutoff)
    d = clean_bars(dollar, ("close",), interval_min, cutoff=cutoff)
    j = g[["open", "high", "low", "close"]].rename(columns={k:"gold_"+k for k in ("open", "high", "low", "close")}).join(d[["close"]].rename(columns={"close":"dxy_close"}), how="inner")
    if len(j) < 350:
        raise ValueError(f"Solo {len(j)} velas simultaneas; necesitamos >=350. No se mezclaran horarios ni completaran huecos artificialmente.")
    expected = pd.Timedelta(minutes=interval_min)
    is_contiguous = j.index.to_series().diff().eq(expected)
    for symbol in ("gold", "dxy"):
        j[symbol+"_ret"] = np.log(j[symbol+"_close"] / j[symbol+"_close"].shift(1)).where(is_contiguous)
    # Cada operacion posible requiere aperturas posteriores EXACTAMENTE consecutivas.
    j["prev_ok"] = is_contiguous
    if int(is_contiguous.sum()) < max(250, int(len(j)*0.70)):
        raise ValueError("Las velas comunes tienen demasiados huecos: no se puede medir adelanto fiable.")
    info = {"filas_oro": len(g), "filas_dxy":len(d), "filas_sincronizadas":len(j),
            "fraccion_oro_sincronizada":round(len(j)/len(g),4),
            "inicio_utc":j.index[0].isoformat(), "fin_utc":j.index[-1].isoformat(),
            "velas_consecutivas": int(is_contiguous.sum()), "minutos_vela":interval_min}
    return j, info


def lag_pairs(j: pd.DataFrame, cause: str, effect: str, lag: int, interval_min: int) -> pd.DataFrame:
    """cause(t) vs effect(t+lag) usando SOLO barras continuas."""
    if lag < 1:
        raise ValueError("Lag positivo requerido para evaluar anticipacion")
    expected = pd.Timedelta(minutes=interval_min*lag)
    # Distancia temporal exacta excluye periodos discontinuos, fines de semana, etc.
    idx = j.index.to_series()
    continuous = (idx.shift(-lag) - idx == expected)
    x = j[cause+"_ret"]
    y = j[effect+"_ret"].shift(-lag)
    result = pd.DataFrame({"x":x, "y":y}, index=j.index)
    return result.loc[continuous].dropna()


def pearson(x, y) -> Optional[float]:
    if len(x) < 3:
        return None
    if np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return None
    return float(np.corrcoef(x,y)[0,1])


def moving_block_ci(x, y, reps=300, block_size=24, seed=42):
    """IC exploratorio por bootstrap de bloques, no prueba causal."""
    n = len(x)
    corr = pearson(x,y)
    if corr is None or n < max(100, block_size*4):
        return (None, None)
    rng = np.random.default_rng(seed)
    size = min(block_size, max(3, n//8))
    values=[]
    for _ in range(reps):
        starts = rng.integers(0, n-size+1, size=int(np.ceil(n/size)))
        take=np.concatenate([np.arange(s,s+size) for s in starts])[:n]
        c=pearson(x[take],y[take])
        if c is not None:
            values.append(c)
    if len(values) < 200:
        return (None,None)
    return (float(np.percentile(values,2.5)), float(np.percentile(values,97.5)))


def lag_analysis(j:pd.DataFrame, interval_min:int, lags=LAGS, min_pairs=80, train_fraction=.7):
    cutoff=int(len(j)*train_fraction)
    if cutoff < 250 or len(j)-cutoff < 100:
        raise ValueError("Muestra insuficiente para separar entrenamiento y evaluacion final")
    train_boundary=j.index[cutoff]
    rows=[]
    # Train pairs exclude outcomes after boundary; test only causes from the future part.
    for lag in lags:
        for direction,cause,effect in (("DXY->ORO","dxy","gold"),("ORO->DXY","gold","dxy")):
            pairs=lag_pairs(j,cause,effect,lag,interval_min)
            train=pairs.loc[pairs.index < j.index[max(0,cutoff-lag)]]
            test=pairs.loc[pairs.index >= train_boundary]
            if len(train)<min_pairs or len(test)<min_pairs:
                a=b=None; lo=hi=None
            else:
                a=pearson(train["x"].to_numpy(),train["y"].to_numpy())
                b=pearson(test["x"].to_numpy(),test["y"].to_numpy())
                lo,hi=moving_block_ci(test["x"].to_numpy(),test["y"].to_numpy(),seed=100+lag+(1 if direction=="DXY->ORO" else 10))
            rows.append({"direccion":direction,"retraso_velas":lag,"retraso_minutos":lag*interval_min,
                         "pares_entrenamiento":len(train),"pares_prueba":len(test),
                         "corr_entrenamiento":a,"corr_prueba":b,"ic95_inf":lo,"ic95_sup":hi,
                         "consistencia_mitad1":pearson(test["x"].to_numpy()[:len(test)//2],test["y"].to_numpy()[:len(test)//2]) if len(test)>=min_pairs else None,
                         "consistencia_mitad2":pearson(test["x"].to_numpy()[len(test)//2:],test["y"].to_numpy()[len(test)//2:]) if len(test)>=min_pairs else None})
    summary=pd.DataFrame(rows)
    selections={}
    for direction in ("DXY->ORO", "ORO->DXY"):
        options=summary.loc[(summary.direccion==direction) & summary.corr_entrenamiento.notna() & (summary.corr_entrenamiento<0)]
        selected=options.sort_values("corr_entrenamiento").iloc[0] if not options.empty else None
        selections[direction] = int(selected.retraso_velas) if selected is not None else None
    return summary, selections, cutoff


def backtest(j:pd.DataFrame, interval_min:int, selected_lag:Optional[int], train_boundary:int, *,
             cost_bps_side=DEFAULT_COST_BPS_SIDE, slip_bps_side=DEFAULT_SLIPPAGE_BPS_SIDE,
             capital=1000.0, threshold_quantile=0.65) -> dict:
    """Entrada en open(t+1), salida en open(t+lag+1). NO orden real.
    Una sola posición por vez; señales solo al cierre t, filtros solo train.
    """
    if selected_lag is None:
        return {"estado":"SIN_CORRELACION_INVERSA_EN_ENTRENAMIENTO", "operaciones":[], "metricas":None, "comparacion":None}
    lag=selected_lag
    train=j.iloc[:max(0,train_boundary-lag)]
    valid_abs=train["dxy_ret"].dropna().abs()
    if len(valid_abs)<100:
        return {"estado":"SIN_DATOS_PARA_UMBRAL", "operaciones":[], "metricas":None, "comparacion":None}
    threshold=float(valid_abs.quantile(threshold_quantile))
    slip=slip_bps_side/10000.0
    fee=cost_bps_side/10000.0

    def simulate(strategy):
        bankroll=float(capital)
        history=[]; balance_curve=[bankroll]
        i=train_boundary
        while i+lag+1 < len(j):
            # require all bars from signal to exit with the same timeframe
            if j.index[i+lag+1]-j.index[i] != pd.Timedelta(minutes=(lag+1)*interval_min):
                i+=1;continue
            rd=float(j["dxy_ret"].iloc[i])
            rg=float(j["gold_ret"].iloc[i])
            if not np.isfinite(rd) or not np.isfinite(rg):
                i+=1;continue
            if abs(rd) < threshold:
                i+=1;continue
            if strategy=="dxy_inverso":
                side = -np.sign(rd)
            elif strategy=="momentum_oro":
                side=np.sign(rg)
            elif strategy=="oro_siempre_largo":
                side=1
            else:raise ValueError("Estrategia no soportada")
            if side == 0:
                i+=1;continue
            entry=float(j["gold_open"].iloc[i+1]); exit_=float(j["gold_open"].iloc[i+lag+1])
            if entry<=0 or exit_<=0:
                i+=1;continue
            # Slip lado favorable al proveedor, desfavorable a nuestro precio.
            entry_fill = entry*(1+slip*side)
            exit_fill = exit_*(1-slip*side)
            # Sin margen, exposición nominal <= saldo; futuros fraccionarios SOLO teóricos.
            qty=bankroll/entry_fill
            gross=qty*side*(exit_fill-entry_fill)
            fees=qty*(entry_fill+exit_fill)*fee
            net=gross-fees
            before=bankroll;bankroll=max(0.0,bankroll+net)
            history.append({"senal_utc":j.index[i].isoformat(),"entrada_utc":j.index[i+1].isoformat(),
                            "salida_utc":j.index[i+lag+1].isoformat(),
                            "lado":"COMPRA" if side>0 else "VENTA",
                            "precio_entrada_con_deslizamiento":round(entry_fill,5),
                            "precio_salida_con_deslizamiento":round(exit_fill,5),
                            "saldo_antes_usd":round(before,4),"beneficio_neto_usd":round(net,4),
                            "saldo_despues_usd":round(bankroll,4),"costes_comision_usd":round(fees,4),
                            "dxy_variacion_senal_pct":round((np.exp(rd)-1)*100,5)})
            balance_curve.append(bankroll)
            i += lag+1  # Evita solapamientos de operaciones.
            if bankroll <=0:break
        profits=np.array([t["beneficio_neto_usd"] for t in history],dtype=float)
        eq=np.array(balance_curve)
        peaks=np.maximum.accumulate(eq)
        dd=float(np.min(eq/peaks-1))*100 if len(eq)>1 else 0.0
        metrics={"operaciones":len(history),"operaciones_ganadoras":int((profits>0).sum()),
                 "tasa_acierto_pct":round(float(100*(profits>0).mean()),2) if len(profits) else None,
                 "capital_inicial_usd":capital,"capital_final_usd":round(bankroll,2),
                 "resultado_neto_pct":round(float(100*(bankroll/capital-1)),3),
                 "max_caida_pct":round(dd,3),
                 "beneficio_medio_usd":round(float(profits.mean()),4) if len(profits) else None}
        return history, metrics

    trades, metrics=simulate("dxy_inverso")
    _, gold_mom=simulate("momentum_oro")
    _, long=simulate("oro_siempre_largo")
    return {"estado":"SIMULADO", "umbral_dxy_abs_retorno":threshold,
            "reglas":f"Variacion DXY en el cierre t por encima de percentil {threshold_quantile*100:.0f} del entrenamiento; compra si baja, venta si sube; entrada open(t+1), salida open(t+{lag+1})",
            "coste_bps_por_lado":cost_bps_side,"deslizamiento_bps_por_lado":slip_bps_side,
            "horizonte_velas":lag,"metricas":metrics,
            "comparacion":{"momentum_oro":gold_mom,"oro_largo_en_mismas_ventanas":long,
                           "sin_operar_pct":0.0},"operaciones":trades}


def analyze(gold:pd.DataFrame, dxy:pd.DataFrame, interval_min=5, *, cutoff:Optional[datetime]=None,
            symbol_gold="GC=F",symbol_dxy="DX-Y.NYB", source="Yahoo Finance", min_test=100) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    j,info=exact_join(gold,dxy,interval_min,cutoff=cutoff)
    summary,selections,cut=lag_analysis(j,interval_min,min_pairs=min_test)
    if not bool(summary.corr_prueba.notna().any()):
        raise ValueError("No hay pares de barras continuas suficientes fuera de muestra para medir ningun retraso.")
    dxy_first=summary[(summary.direccion=="DXY->ORO") & (summary.retraso_velas==selections["DXY->ORO"])] if selections["DXY->ORO"] is not None else pd.DataFrame()
    oro_first=summary[(summary.direccion=="ORO->DXY") & (summary.retraso_velas==selections["ORO->DXY"])] if selections["ORO->DXY"] is not None else pd.DataFrame()

    def stable(select):
        if select.empty:return False
        row=select.iloc[0]
        return bool(pd.notna(row.ic95_sup) and row.ic95_sup<0 and
                    pd.notna(row.consistencia_mitad1) and row.consistencia_mitad1<0 and
                    pd.notna(row.consistencia_mitad2) and row.consistencia_mitad2<0 and row.pares_prueba>=250)
    dxok=stable(dxy_first)
    gok=stable(oro_first)
    if dxok and not gok:verdict="DXY_MUESTRA_ANTICIPACION_ESTADISTICA_EXPLORATORIA"
    elif gok and not dxok:verdict="ORO_MUESTRA_ANTICIPACION_ESTADISTICA_EXPLORATORIA"
    elif gok and dxok:verdict="AMBAS_DIRECCIONES_ASOCIADAS_SIN_LIDER_CLARO"
    else:verdict="NINGUN_ADELANTO_FIABLE_DEMOSTRADO"
    test=backtest(j,interval_min,selections["DXY->ORO"],cut)
    if (test["metricas"] is None or test["metricas"]["operaciones"]<30 or
        test["metricas"]["resultado_neto_pct"]<=0 or
        test["metricas"]["resultado_neto_pct"] <= test["comparacion"]["momentum_oro"]["resultado_neto_pct"] or
        test["metricas"]["resultado_neto_pct"] <= test["comparacion"]["oro_largo_en_mismas_ventanas"]["resultado_neto_pct"]):
        capital_verdict="NO_SE_HA_DEMOSTRADO_VENTAJA_NETA_FRENTE_A_REFERENCIAS"
    else:
        capital_verdict="VENTAJA_NETA_POSITIVA_EXPLORATORIA_NO_VALIDADA"
    result={"version":"0.3","tipo":"INVESTIGACION_NO_TRADING_REAL",
            "fecha_generacion_utc":datetime.now(timezone.utc).isoformat(),"proveedor":source,
            "instrumentos":{"oro":symbol_gold,"dolar":symbol_dxy},"calidad":info,
            "division":{"entrenamiento_inicio":j.index[0].isoformat(),"entrenamiento_fin_antes_de":j.index[cut].isoformat(),
                        "prueba_inicio":j.index[cut].isoformat(),"prueba_fin":j.index[-1].isoformat(),
                        "porcentaje_entrenamiento":70,"porcentaje_prueba":30},
            "seleccion_lags_entrenamiento":selections,"veredicto_correlacion":verdict,
            "veredicto_rentabilidad":capital_verdict,
            "backtest":{k:v for k,v in test.items() if k!="operaciones"},
            "aviso":"Asociacion predictiva != causalidad. GC=F es futuro, DX=F es futuro de indice, no necesariamente DXY spot; datos Yahoo limitados. Backtest no representa operaciones CFD/futuros reales. Costes supuestos, sin fondeo, margen ni tasas overnight. Resultados no garantizados."}
    return result,summary,pd.DataFrame(test["operaciones"])
