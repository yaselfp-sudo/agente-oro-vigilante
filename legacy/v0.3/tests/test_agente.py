"""Pruebas de la mecánica únicamente. DATOS SINTETICOS, NO DATOS DE MERCADO."""
import tempfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from agente_oro import prepare, split_and_predict, performance, run


def make_dummy(seed=42, days=900):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=days)
    gold = np.exp(np.cumsum(rng.normal(0.0002, 0.009, days))) * 1500
    dxy = np.exp(np.cumsum(rng.normal(0, 0.004, days))) * 100
    g = pd.DataFrame({"open": gold, "high": gold*1.003, "low":gold*.997, "close":gold*1.001}, index=dates)
    d = pd.DataFrame({"close": dxy}, index=dates)
    return g, d


def test_no_future_peeking():
    g,d = make_dummy()
    df, feats = prepare(g,d)
    test, model, end = split_and_predict(df,feats)
    assert test.index.min().date().isoformat() > end
    assert test['prob_up'].between(0,1).all()
    assert set(test['pos_ia'].unique()).issubset({-1,0,1})
    # Future return is explicitly open[t+2]/open[t+1] -1, NOT close[t+1]/close[t].
    t = df.index[0]
    k = g.index.get_loc(t)
    expected = g.iloc[k+2]['open']/g.iloc[k+1]['open']-1
    assert np.isclose(df.loc[t,'future_return'],expected)
    with tempfile.TemporaryDirectory() as tmp:
        report=run(g,d,None,{"gold":"synthetic","dxy":"synthetic","us10":"not used"},Path(tmp))
        assert (Path(tmp)/'resumen.json').exists()
        assert len(report['resultados_fuera_de_muestra']) == 3


if __name__ == '__main__':
    test_no_future_peeking()
    print('PRUEBAS DE MECANICA CORRECTAS: DATOS SINTETICOS, NO RENTABILIDAD REAL')
