import io
import unittest
import numpy as np
import pandas as pd
from ingesta_xauusd_v05 import leer_historico_csv,analizar_d1
from regimen_v05 import clasificar

class IngestaTest(unittest.TestCase):
    def setUp(self):
        dates=pd.date_range('2026-01-01',periods=120,freq='D')
        prices=4000-np.arange(120)*2.5
        self.table=pd.DataFrame({'date':dates.strftime('%Y-%m-%d'),'open':prices+1,'high':prices+4,
                                 'low':prices-4,'close':prices})
    def payload(self): return self.table.to_csv(index=False).encode()
    def test_valid_daily(self):
        df=leer_historico_csv(self.payload(),as_of='2026-05-01T00:00:00Z')
        self.assertEqual(len(df),120)
    def test_blocks_incomplete_day(self):
        df=leer_historico_csv(self.payload(),as_of='2026-04-30T00:00:00Z')
        self.assertEqual(len(df),119)
    def test_rejects_corrupt(self):
        t=self.table.copy();t.loc[10,'high']=1
        with self.assertRaises(ValueError):leer_historico_csv(t.to_csv(index=False).encode(),as_of='2026-05-01T00:00:00Z')
    def test_rejects_duplicate(self):
        t=pd.concat([self.table,self.table.iloc[-1:]],ignore_index=True)
        with self.assertRaises(ValueError):leer_historico_csv(t.to_csv(index=False).encode(),as_of='2026-05-01T00:00:00Z')
    def test_asof_timezone_required(self):
        with self.assertRaises(ValueError):leer_historico_csv(self.payload(),as_of='2026-05-01')
    def test_report_never_trades(self):
        df=leer_historico_csv(self.payload(),as_of='2026-05-01T00:00:00Z')
        r,events=analizar_d1(df,source='fixture',sha256='f'*64,ahora='2026-05-01T00:00:00Z')
        self.assertEqual(len(events),120)
        self.assertFalse(r['autorizacion_real'])
        self.assertFalse(r['autorizacion_paper'])
        self.assertEqual(events['permiso_operar'].sum(),0)
    def test_calendar_gaps_allowed_within_4_days(self):
        df=leer_historico_csv(self.payload(),as_of='2026-05-01T00:00:00Z')
        # Remove a recurring weekend day from the recent 60-day window
        df=df.drop(df.index[-17])
        r=clasificar(df,1440,df.index[-1]+pd.Timedelta(days=1))
        self.assertNotEqual(r['estado'],'DATOS_DISCONTINUOS')
    def test_big_gap_blocks(self):
        df=leer_historico_csv(self.payload(),as_of='2026-05-01T00:00:00Z')
        df=df.drop(df.index[-17:-12])
        r=clasificar(df,1440,df.index[-1]+pd.Timedelta(days=1))
        self.assertEqual(r['estado'],'DATOS_DISCONTINUOS')

if __name__=='__main__':unittest.main()