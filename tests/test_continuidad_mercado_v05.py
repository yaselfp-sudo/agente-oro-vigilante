"""Trading calendar quality tests; these fixtures are not market returns."""
import unittest
import numpy as np
import pandas as pd
from regimen_v05 import clasificar


def frame(times):
    p=4000+np.arange(len(times))*1.1
    return pd.DataFrame({'open':p,'high':p+2,'low':p-2,'close':p+0.5},index=times)


class CalendarTest(unittest.TestCase):
    def test_h1_weekend_market_closure_allowed(self):
        a=pd.date_range('2026-10-26T00:00:00Z','2026-10-30T21:00:00Z',freq='1h')
        b=pd.date_range('2026-11-01T22:00:00Z','2026-11-05T00:00:00Z',freq='1h')
        t=a.append(b)
        r=clasificar(frame(t),60,t[-1]+pd.Timedelta(hours=1))
        self.assertNotEqual(r['estado'],'DATOS_DISCONTINUOS')

    def test_h4_weekend_market_closure_allowed(self):
        a=pd.date_range('2026-08-03T00:00:00Z','2026-08-07T20:00:00Z',freq='4h')
        b=pd.date_range('2026-08-09T20:00:00Z','2026-09-10T20:00:00Z',freq='4h')
        t=a.append(b)
        r=clasificar(frame(t),240,t[-1]+pd.Timedelta(hours=4))
        self.assertNotEqual(r['estado'],'DATOS_DISCONTINUOS')

    def test_weekday_missing_hours_still_block(self):
        t=pd.date_range('2026-11-02T00:00:00Z',periods=150,freq='1h')
        t=t.delete(-15)
        r=clasificar(frame(t),60,t[-1]+pd.Timedelta(hours=1))
        self.assertEqual(r['estado'],'DATOS_DISCONTINUOS')

    def test_no_open_bar(self):
        t=pd.date_range('2026-11-02T00:00:00Z',periods=150,freq='1h')
        with self.assertRaises(ValueError):clasificar(frame(t),60,t[-1]+pd.Timedelta(minutes=10))


if __name__=='__main__':unittest.main()