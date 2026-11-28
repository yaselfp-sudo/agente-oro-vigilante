import unittest
import numpy as np
import pandas as pd
from estudio_adelanto import synthetic
from leadlag_core import analyze, clean_bars, exact_join, lag_pairs, backtest


class TestLeadLag(unittest.TestCase):
    def test_control_sintetico_detecta_dxy_primero(self):
        g,d=synthetic(n=2400,beta=.8,seed=4)
        result,table,ops=analyze(g,d,5,source="SOLO SINTETICO")
        self.assertEqual(result['seleccion_lags_entrenamiento']['DXY->ORO'],1)
        v=table.loc[(table.direccion=='DXY->ORO')&(table.retraso_velas==1)].iloc[0]
        self.assertLess(v.corr_prueba,-.65)
        self.assertEqual(result['veredicto_correlacion'],'DXY_MUESTRA_ANTICIPACION_ESTADISTICA_EXPLORATORIA')
        self.assertGreater(len(ops),0)

    def test_serie_independiente_no_da_ganancias_demostradas(self):
        g,d=synthetic(n=2300,beta=0,seed=20)
        result,table,ops=analyze(g,d,5,source="SOLO SINTETICO")
        self.assertEqual(result['veredicto_correlacion'],'NINGUN_ADELANTO_FIABLE_DEMOSTRADO')

    def test_no_acepta_tiempos_ambiguos(self):
        idx=pd.date_range('2026-01-01',periods=5,freq='5min')
        d=pd.DataFrame({'close':np.arange(5)+100},index=idx)
        with self.assertRaises(ValueError):clean_bars(d,('close',),5)

    def test_hueco_no_se_utiliza_como_una_serie_continua(self):
        g,d=synthetic(n=600,seed=11)
        d=d.drop(d.index[300:320])
        j,meta=exact_join(g,d,5)
        ps=lag_pairs(j,'dxy','gold',1,5)
        self.assertNotIn(j.index[299],ps.index)
        self.assertNotIn(j.index[300],ps.index) # retorno actual tras el hueco debe ser NaN

    def test_futuro_no_influye_en_seleccion_de_training(self):
        g,d=synthetic(n=2400,beta=.8,seed=29)
        r1,_,_=analyze(g,d,5)
        k=1900
        altered=d.copy()
        rng=np.random.default_rng(77)
        altered.iloc[k:,altered.columns.get_loc('Close')] *= np.exp(np.cumsum(rng.normal(0,.001,2400-k)))
        r2,_,_=analyze(g,altered,5)
        self.assertEqual(r1['seleccion_lags_entrenamiento']['DXY->ORO'], r2['seleccion_lags_entrenamiento']['DXY->ORO'])

    def test_backtest_mantiene_costes_y_sin_solapamiento(self):
        g,d=synthetic(n=2500,beta=.85,seed=12)
        j,_=exact_join(g,d,5)
        result=backtest(j,5,1,int(len(j)*.7))
        ops=result['operaciones']
        self.assertGreater(len(ops),30)
        self.assertEqual(result['coste_bps_por_lado'],4)
        for a,b in zip(ops,ops[1:]):
            self.assertLessEqual(a['salida_utc'],b['senal_utc'])
        self.assertTrue(all(t['costes_comision_usd']>0 for t in ops))


if __name__=='__main__':unittest.main()
