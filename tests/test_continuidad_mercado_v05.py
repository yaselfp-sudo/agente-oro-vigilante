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

class MaintenancePauseTest(unittest.TestCase):
    def test_m5_october_daily_pause_allowed(self):
        d = pd.date_range('2026-10-26T14:00:00Z','2026-10-26T20:55:00Z',freq='5min')
        d2=pd.date_range('2026-10-26T22:00:00Z',periods=130,freq='5min')
        t=d.append(d2)
        # Cut with a trailing 99-bar window containing exactly one 65m pause.
        x=clasificar(frame(t),5,t[-1]+pd.Timedelta(minutes=5))
        self.assertNotEqual(x['estado'],'DATOS_DISCONTINUOS')

    def test_h1_november_daily_pause_allowed(self):
        a=pd.date_range('2026-11-02T00:00:00Z','2026-11-02T21:00:00Z',freq='1h')
        b=pd.date_range('2026-11-02T23:00:00Z',periods=125,freq='1h')
        t=a.append(b)
        x=clasificar(frame(t),60,t[-1]+pd.Timedelta(hours=1))
        self.assertNotEqual(x['estado'],'DATOS_DISCONTINUOS')

    def test_during_day_two_hour_hole_blocks(self):
        t=pd.date_range('2026-11-02T00:00:00Z',periods=120,freq='1h')
        t=t.delete(-20)
        x=clasificar(frame(t),60,t[-1]+pd.Timedelta(hours=1))
        self.assertEqual(x['estado'],'DATOS_DISCONTINUOS')