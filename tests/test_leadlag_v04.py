import unittest
import numpy as np
import pandas as pd
from estudio_v04 import controlled
from leadlag_v04 import Config, prepare, boundaries, pairs, run, candidate_windows, execution

class TestV04(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g,cls.d=controlled(n=4500,beta=.85,seed=18)
        cls.cfg=Config(bootstrap_reps=50)
        cls.j,cls.quality=prepare(cls.g,cls.d,cls.cfg)
        cls.parts,_=boundaries(cls.j,cls.cfg)

    def test_escenario_ficticio_muy_fuerte_permita_llegar_a_paper(self):
        # Control positivo artificial. No constituye evidencia real de mercado.
        g,d=controlled(n=12000,beta=2.0,seed=14)
        r,table,validation,testing=run(g,d,Config(bootstrap_reps=60),source='CONTROL POSITIVO FICTICIO',already_seen=False)
        self.assertTrue(r['politica']['autoriza_operar_en_papel'])
        self.assertGreater(len(testing),0)
        self.assertEqual(r['hipotesis']['seleccion_solo_entrenamiento']['DXY->ORO'],1)

    def test_historico_utc_y_duplicados(self):
        g=self.g.copy();g.index=g.index.tz_localize(None)
        with self.assertRaises(ValueError):prepare(g,self.d,self.cfg)
        g=pd.concat([self.g,self.g.iloc[:1]])
        with self.assertRaises(ValueError):prepare(g,self.d,self.cfg)

    def test_seleccion_mide_retorno_que_se_puede_negociar(self):
        p=pairs(self.j,self.parts['train'],'dxy','gold',1,self.cfg)
        r=p.iloc[200]
        i=self.j.index.get_loc(r['utc'])
        entry=i+1+self.cfg.delay_bars;exit_=entry+1
        expected=np.log(self.j.gold_open.iloc[exit_]/self.j.gold_open.iloc[entry])
        self.assertAlmostEqual(float(r.y),float(expected),places=12)
        self.assertAlmostEqual(float(r.x),float(self.j.dxy_ret.iloc[i]),places=12)
        self.assertEqual((self.j.index[entry]-self.j.index[i]).total_seconds(),600)

    def test_no_cruza_gaps(self):
        d=self.d.drop(self.d.index[1000:1010]);j,_=prepare(self.g,d,self.cfg)
        pp=pairs(j,(0,len(j)),'dxy','gold',6,self.cfg)
        for dt in pp.utc:
            i=j.index.get_loc(dt)
            self.assertEqual(int(j.segment.iloc[i]),int(j.segment.iloc[i+1+self.cfg.delay_bars+6]))
        self.assertNotIn(pd.Timestamp(self.d.index[998]),set(pp.utc))

    def test_detecta_relacion_sintetica_y_bloquea_si_no_es_rentable(self):
        r,tab,val,test=run(self.g,self.d,self.cfg,source='SINTETICO',already_seen=False)
        self.assertEqual(r['hipotesis']['seleccion_solo_entrenamiento']['DXY->ORO'],1)
        self.assertLess(tab.iloc[0].train_r,-.80)
        self.assertLess(tab.iloc[0].valid_r,-.80)
        self.assertEqual(r['politica']['estado'],'NO_OPERAR')
        self.assertEqual(len(test),0)

    def test_aleatoriedad_no_demuestra_adelanto(self):
        g,d=controlled(n=2400,beta=0,seed=22)
        r,table,validation,testing=run(g,d,Config(bootstrap_reps=40),source='FICTICIO',already_seen=False)
        self.assertEqual(r['politica']['estado'],'NO_OPERAR')
        self.assertTrue(r['politica']['motivos_bloqueo'])
        self.assertEqual(len(testing),0)

    def test_futuro_no_cambia_seleccion_ni_umbral(self):
        first,_,_,_=run(self.g,self.d,self.cfg,source='FICTICIO',already_seen=False)
        altered=self.d.copy();rng=np.random.default_rng(32)
        k=3700
        altered.loc[altered.index[k:],'Close'] *= np.exp(np.cumsum(rng.normal(0,.002,len(altered)-k)))
        altered.loc[altered.index[k:],'Open'] *= np.exp(np.cumsum(rng.normal(0,.002,len(altered)-k)))
        # DXY solo open/close, no high/low; no condiciones OHLC violadas.
        second,_,_,_=run(self.g,altered,self.cfg,source='FICTICIO',already_seen=False)
        self.assertEqual(first['hipotesis']['seleccion_solo_entrenamiento'],second['hipotesis']['seleccion_solo_entrenamiento'])
        self.assertEqual(first['politica']['estado'],second['politica']['estado'])
        self.assertAlmostEqual(first['politica']['umbral_retorno_abs_dxy_solo_train'],second['politica']['umbral_retorno_abs_dxy_solo_train'])

    def test_precio_plano_no_puede_ganar_con_costes(self):
        g,d=controlled(n=1000,seed=14)
        for col in ('Open','High','Low','Close'):g[col]=2500.0
        j,_=prepare(g,d,self.cfg)
        windows=candidate_windows(j,(0,len(j)),self.cfg,1,threshold=0)
        metrics,trades=execution(j,windows[:50],'solo_largo',self.cfg,1,'TEST')
        self.assertTrue(trades)
        self.assertTrue(all(t['ganancia_neta_usd']<0 for t in trades))
        no_fee=Config(fee_bps_side=0,slippage_bps_side=0,bootstrap_reps=40)
        flat,_=execution(j,windows[:50],'solo_largo',no_fee,1,'TEST')
        self.assertAlmostEqual(flat['capital_final_usd'],1000.0,places=8)

    def test_referencias_ventanas_e_identidad_contable(self):
        windows=candidate_windows(self.j,self.parts['valid'],self.cfg,1,threshold=.0002)
        counts=[]
        for strategy in ('dxy_inverso','momentum_oro','solo_largo'):
            metrics,trades=execution(self.j,windows,strategy,self.cfg,1,'TEST')
            counts.append(metrics['operaciones'])
            for trade in trades:
                self.assertAlmostEqual(trade['saldo_previo_usd']+trade['ganancia_neta_usd'],trade['saldo_final_usd'],places=7)
                self.assertLessEqual(trade['nominal_pct_capital'],25.0000001)
                self.assertGreaterEqual(trade['comisiones_usd'],0)
                self.assertIn(trade['salida_por'],('HORIZONTE','STOP','OBJETIVO','STOP_PRIORITARIO_AMBOS'))
                self.assertLess(trade['senal_disponible_utc'],trade['entrada_utc'])
        self.assertEqual(counts[0],counts[2])

    def test_stop_y_objetivo_misma_vela_gana_stop(self):
        g,d=controlled(n=520,seed=3)
        g.iloc[100,g.columns.get_loc('High')]=3000
        g.iloc[100,g.columns.get_loc('Low')]=2000
        # Cambiar el close para que OHLC siga validando correctamente
        j,_=prepare(g,d,self.cfg)
        # Construir ventana con entrada precisamente en vela 100.
        i=100-(1+self.cfg.delay_bars)
        sign=-np.sign(float(j.dxy_ret.iloc[i]))
        if sign==0:self.skipTest('Señal nula')
        metrics,trades=execution(j,[(i,100,101)],'dxy_inverso',self.cfg,1,'TEST')
        self.assertEqual(len(trades),1)
        self.assertEqual(trades[0]['salida_por'],'STOP_PRIORITARIO_AMBOS')

if __name__=='__main__':unittest.main()
