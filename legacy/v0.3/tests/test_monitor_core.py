import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monitor_core import closed_bars, indicators, candidate, dxy_direction, open_paper_trade, simulate_bar_exit, ml_diagnostic

class TestVigilante(unittest.TestCase):
    def test_only_closed_candles(self):
        start = pd.Timestamp('2026-11-18T14:00:00Z')
        x=pd.DataFrame({'open':[1,2,3],'high':[1,2,3],'low':[1,2,3],'close':[1,2,3]},index=pd.date_range(start,periods=3,freq='min'))
        out=closed_bars(x,1,datetime(2026,11,18,14,2,30,tzinfo=timezone.utc))
        self.assertEqual(len(out),2)
        self.assertEqual(out.iloc[-1]['close'],2)

    def test_entry_risk_and_exposure(self):
        p=open_paper_trade('COMPRA',3000,5,1000,0.5,0.02)
        self.assertGreater(p['stop'],0)
        self.assertLess(p['stop'],p['entrada'])
        self.assertGreater(p['objetivo'],p['entrada'])
        self.assertLessEqual(p['unidades']*p['entrada'],1000.01)
        self.assertLessEqual((p['entrada']-p['stop'])*p['unidades'],5.01)

    def test_stop_first_if_stop_and_target_touched(self):
        p={'lado':'COMPRA','entrada':3000.0,'stop':2990.0,'objetivo':3020.0,'unidades':0.25}
        bar=pd.Series({'open':3000,'high':3050,'low':2980,'close':3010})
        exit=simulate_bar_exit(p,bar,0.04,0.02)
        self.assertEqual(exit['motivo'],'stop')
        self.assertLess(exit['pnl_neto_usd'],0)

    def test_dxy_no_future_observation(self):
        idx=pd.date_range('2026-11-18T10:00:00Z',periods=8,freq='5min')
        d=pd.DataFrame({'close':[100,100,100,100,100,99.9,99.8,20]},index=idx)
        direction,info=dxy_direction(d,pd.Timestamp('2026-11-18T10:35:00Z'))
        self.assertEqual(direction,'BAJA')
        self.assertNotEqual(info['precio'],20)

    def test_candidate_never_buys_missing_dxy(self):
        idx=pd.date_range('2026-11-18T08:00:00Z', periods=120, freq='min')
        close=np.linspace(2950,3010,120)
        df=pd.DataFrame({'open':close-.3,'high':close+.4,'low':close-.5,'close':close}, index=idx)
        g=indicators(df)
        result=candidate(g,None,True)
        self.assertNotEqual(result['direccion'],'COMPRA')

    def test_ml_diagnostic_offline(self):
        idx=pd.date_range('2026-11-16T09:00:00Z',periods=900,freq='min')
        rng=np.random.default_rng(51)
        p=3000+np.cumsum(rng.normal(0,.6,len(idx)))
        g=pd.DataFrame({'open':p, 'high':p+0.5,'low':p-0.5,'close':p},index=idx)
        result=ml_diagnostic(g)
        self.assertEqual(result.get('estado'),'exploratorio')
        self.assertGreaterEqual(result['prob_subida_5m'],0)
        self.assertLessEqual(result['prob_subida_5m'],1)

if __name__=='__main__':unittest.main()
