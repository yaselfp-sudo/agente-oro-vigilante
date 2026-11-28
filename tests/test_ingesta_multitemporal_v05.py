"""Unit tests use synthetic candles only; do not assert predictive performance."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from ingesta_multitemporal_v05 import cargar_csv, comparar_marcos, ejecutar, clock_utc


def candles(interval='5min', n=128, start='2026-11-01T00:00:00Z'):
    idx = pd.date_range(start, periods=n, freq=interval, tz='UTC')
    p = 4000 + np.arange(n)*0.1
    df = pd.DataFrame({'open':p, 'high':p+0.3, 'low':p-0.2, 'close':p+0.02},index=idx)
    return df


def save(df, path):
    t = df.copy()
    t.insert(0, 'timestamp', t.index.asi8 // 1000000)
    t.to_csv(path, index=False)


class IngestaMultitemporalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_closed_candles(self):
        df=candles(n=123)
        save(df,self.root/'XAUUSD_M5_bid.csv')
        result=cargar_csv(self.root/'XAUUSD_M5_bid.csv',timeframe='M5',as_of=df.index[-1])
        self.assertEqual(len(result.candles),122)
        self.assertEqual(result.meta['barras_incompletas_descartadas'],1)

    def test_reject_naive_time(self):
        with self.assertRaises(ValueError):clock_utc('2026-11-04 12:00:00')

    def test_utc_grid_violation(self):
        df=candles();df.index=df.index+pd.Timedelta(minutes=2)
        save(df,self.root/'wrong.csv')
        with self.assertRaisesRegex(ValueError,'rejilla'):
            cargar_csv(self.root/'wrong.csv',timeframe='M5',as_of='2026-11-04T00:00:00Z')

    def test_duplicates_and_unsorted_blocked(self):
        df=candles()
        dup=pd.concat([df,df.iloc[-1:]])
        save(dup,self.root/'dup.csv')
        with self.assertRaisesRegex(ValueError,'duplicados'):
            cargar_csv(self.root/'dup.csv',timeframe='M5',as_of='2026-11-05T00:00:00Z')

    def test_invalid_ohlc_blocked(self):
        df=candles();df.iloc[-1,df.columns.get_loc('high')]=-1
        save(df,self.root/'bad.csv')
        with self.assertRaises(ValueError):cargar_csv(self.root/'bad.csv',timeframe='M5',as_of='2026-11-05T00:00:00Z')

    def test_cross_frame_consistency(self):
        m5=candles(n=120,start='2026-11-02T00:00:00Z')
        h1=m5.resample('1h').agg({'open':'first','high':'max','low':'min','close':'last'})
        compare=comparar_marcos({'M5':m5,'H1':h1})
        self.assertEqual(compare['resultado']['H1']['comparadas'],10)
        self.assertEqual(compare['resultado']['H1']['barras_diferentes'],0)

    def test_cross_frame_discrepancy_detected(self):
        m5=candles(n=120,start='2026-11-02T00:00:00Z')
        h1=m5.resample('1h').agg({'open':'first','high':'max','low':'min','close':'last'})
        h1.loc[h1.index[0],'close']+=10
        compare=comparar_marcos({'M5':m5,'H1':h1})
        self.assertEqual(compare['resultado']['H1']['estado'],'DISCREPANCIAS')

    def test_report_missing_frames_no_orders(self):
        m5=candles(n=128, start='2026-11-26T00:00:00Z')
        save(m5,self.root/'XAUUSD_M5_bid.csv')
        output=self.root/'output'
        report=ejecutar(self.root,output,as_of='2026-11-27T00:00:00Z')
        self.assertIn('H1',report['marcos_sin_datos'])
        self.assertFalse(report['autorizacion_real'])
        self.assertFalse(report['autorizacion_paper'])
        self.assertTrue((output/'informe_mtf_v05.json').is_file())


if __name__ == '__main__':unittest.main()