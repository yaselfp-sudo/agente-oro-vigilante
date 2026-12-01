import unittest

import numpy as np
import pandas as pd

from evaluacion_retrospectiva_v05 import (Config, Costes, align_signals, classify_history,
                                         detection_windows, simulate, turning_events)


def bars(n=8):
    idx = pd.date_range('2026-11-02', periods=n, freq='5min', tz='UTC')
    return pd.DataFrame({'open': 100., 'high': 101., 'low': 99., 'close': 100.}, index=idx)


def signals(df, regime='TENDENCIA_ALCISTA'):
    return pd.DataFrame({'estado': 'OK', 'regimen': regime, 'ruptura': 'ALCISTA', 'atr14': 2.},
                        index=df.index + pd.Timedelta(minutes=5))


class SimulationTest(unittest.TestCase):
    def run_sim(self, df=None, sig=None, **kw):
        df = bars() if df is None else df
        sig = signals(df) if sig is None else sig
        opts = dict(timeframe='M5', start=df.index[0], end=df.index[-1] + pd.Timedelta(minutes=5),
                    strategy='TENDENCIA', side='BID')
        opts.update(kw)
        return simulate(df, sig, **opts)

    def test_strict_execution_after_availability(self):
        r = self.run_sim()
        t = r['trades'][0]
        self.assertEqual(t['entry_time'], '2026-11-02T00:10:00+00:00')
        self.assertLess(pd.Timestamp(t['signal_available_at']), pd.Timestamp(t['entry_time']))

    def test_costs_make_flat_market_negative(self):
        r = self.run_sim()
        self.assertLess(r['net_return_pct'], 0)
        self.assertAlmostEqual(r['final_equity'] + r['costs_usd'], 10000)

    def test_zero_cost_flat_market_zero(self):
        self.assertAlmostEqual(self.run_sim(costs=Costes(0, 0, 0, 0))['net_return_pct'], 0)

    def test_no_operar_never_trades(self):
        r = self.run_sim(strategy='NO_OPERAR')
        self.assertEqual(r['trades'], [])
        self.assertEqual(r['final_equity'], 10000)

    def test_shorts_blocked_even_on_crash(self):
        df = bars()
        df.iloc[4:] *= .5
        r = self.run_sim(df, signals(df, 'TENDENCIA_BAJISTA'))
        self.assertGreater(r['blocked_short_signals'], 0)
        self.assertEqual(r['trades'], [])

    def test_cash_and_risk_cap(self):
        r = self.run_sim(config=Config(risk_fraction=1, stop_atr=.001))
        for t in r['trades']:
            self.assertLessEqual(t['units'] * t['entry_price'] * 1.0001, t['cash_before'] + 1e-8)
        r = self.run_sim()
        t = r['trades'][0]
        modeled_stop_net = t['units'] * (t['entry_price'] * 1.0001 - t['stop'] * .9998 * .9999)
        self.assertLessEqual(modeled_stop_net, 50)

    def test_stop_gap_fills_worse_than_stop(self):
        df = bars()
        df.loc[df.index[3], ['open', 'low', 'close']] = 80
        r = self.run_sim(df)
        first = r['trades'][0]
        self.assertEqual(first['exit_reason'], 'STOP_GAP')
        self.assertLess(first['exit_price'], first['stop'])
        self.assertLess(first['net_pnl'], -50)

    def test_stop_entry_bar_is_not_ignored(self):
        df = bars()
        df.loc[df.index[2], 'low'] = 90
        r = self.run_sim(df)
        self.assertEqual(r['trades'][0]['exit_reason'], 'STOP_INTRABAR')

    def test_invalid_signal_exits(self):
        df = bars()
        sig = signals(df)
        sig.loc[sig.index[2]:, 'estado'] = 'DATOS_DISCONTINUOS'
        r = self.run_sim(df, sig)
        self.assertEqual(r['trades'][0]['exit_reason'], 'NO_OPERAR_O_PLAZO')

    def test_stale_signals_are_not_forward_filled_forever(self):
        df = bars(20)
        r = self.run_sim(df, signals(df).iloc[:1])
        self.assertEqual(len(r['trades']), 1)
        self.assertEqual(r['trades'][0]['exit_time'], df.index[5].isoformat())

    def test_hold_time_limit(self):
        r = self.run_sim(config=Config(max_hold_bars=2))
        self.assertEqual(r['trades'][0]['exit_time'], '2026-11-02T00:20:00+00:00')

    def test_fold_excludes_crossing_bar_and_liquidates(self):
        df = bars()
        end = df.index[5] + pd.Timedelta(minutes=2)
        r = self.run_sim(df, end=end)
        self.assertEqual(r['bars'], 5)
        self.assertEqual(r['trades'][-1]['exit_time'], df.index[5].isoformat())

    def test_new_fold_starts_flat(self):
        df = bars()
        r = self.run_sim(df, start=df.index[5])
        self.assertEqual(r['trades'][0]['cash_before'], 10000)
        self.assertGreaterEqual(pd.Timestamp(r['trades'][0]['entry_time']), df.index[5])

    def test_empty_future_fold_not_zero_return_evidence(self):
        r = self.run_sim(start='2026-11-23T00:00Z', end='2026-12-01T00:00Z')
        self.assertIsNone(r['net_return_pct'])
        self.assertEqual(r['status'], 'SIN_DATOS')

    def test_friction_stress_reduces_buy_hold_return(self):
        base = self.run_sim(strategy='COMPRAR_MANTENER')
        stress = self.run_sim(strategy='COMPRAR_MANTENER', costs=Costes(15, 5, 2, 3))
        self.assertLess(stress['net_return_pct'], base['net_return_pct'])

    def test_no_double_counted_carry(self):
        r = self.run_sim(strategy='COMPRAR_MANTENER', costs=Costes(0, 0, 0, 10))
        expected = r['trades'][0]['units'] * 100 * .001 * 40 / 1440
        self.assertAlmostEqual(r['costs_usd'], expected)
        self.assertTrue(all(e['cash'] >= 0 for e in r['equity']))

    def test_mid_uses_half_spread_each_side(self):
        r = self.run_sim(side='MID', costs=Costes(10, 0, 0, 0))
        self.assertAlmostEqual(r['trades'][0]['entry_price'], 100.05)
        self.assertAlmostEqual(r['trades'][0]['exit_price'], 99.95)

    def test_reject_bad_config(self):
        for constructor in (lambda: Costes(-1), lambda: Costes(float('nan')),
                            lambda: Config(risk_fraction=2), lambda: Config(unit_step=0)):
            with self.assertRaises(ValueError):
                constructor()

    def test_reject_corrupt_ohlc(self):
        df = bars()
        df.iloc[2, 0] = 1000
        with self.assertRaises(ValueError):
            self.run_sim(df)


class TemporalTest(unittest.TestCase):
    def test_turning_point_is_ex_post_and_detection_latency_explicit(self):
        df = bars(8)
        df['close'] = [100, 101, 100, 98, 96, 95, 98, 99]
        sig = signals(df)
        sig.loc[sig.index[3]:sig.index[5], 'regimen'] = 'TENDENCIA_BAJISTA'
        result = turning_events(df, sig, minutes=5, start=df.index[0], end=df.index[-1] + pd.Timedelta(minutes=5))
        down, up = result['events']
        self.assertEqual(down['latency_minutes'], 10)
        self.assertEqual(down['onset_extreme_close'], (df.index[1] + pd.Timedelta(minutes=5)).isoformat())
        self.assertEqual(up['direction'], 'TENDENCIA_ALCISTA')
        self.assertTrue(up['right_censored'])

    def test_future_changes_do_not_change_past_classification(self):
        df = bars(120)
        df += np.arange(len(df))[:, None] * .1
        first = classify_history(df.iloc[:110], 'M5')
        df.iloc[110:] *= 10
        full = classify_history(df, 'M5')
        pd.testing.assert_frame_equal(first, full.iloc[:110])

    def test_higher_timeframe_never_available_before_close(self):
        df = bars(20)
        sig = signals(df).iloc[:1]
        sig.index = pd.DatetimeIndex(['2026-11-02T01:00Z'])
        joined = align_signals(sig, df.index, 60)
        self.assertTrue(joined.loc[:'2026-11-02T01:00Z', 'regimen'].isna().all())
        self.assertEqual(joined.iloc[13].regimen, 'TENDENCIA_ALCISTA')

    def test_future_signal_does_not_change_prefix_ledger(self):
        df = bars()
        sig = signals(df)
        a = SimulationTest().run_sim(df, sig, end=df.index[5])
        sig.iloc[5:, sig.columns.get_loc('regimen')] = 'TENDENCIA_BAJISTA'
        df.iloc[5:] *= 100
        b = SimulationTest().run_sim(df, sig, end=df.index[5])
        self.assertEqual(a, b)

    def test_labels_miss_and_censor_without_leaking_into_signals(self):
        df = bars(18)
        df.iloc[6:] *= .95
        sig = signals(df)
        r = detection_windows(df, sig, minutes=5, start=df.index[0], end=df.index[-1] + pd.Timedelta(minutes=5))
        self.assertEqual(len(r['events']), 1)
        self.assertEqual(r['missed'], 1)
        self.assertEqual(r['censored_tail_windows'], 1)
        self.assertIsNone(r['events'][0]['latency_minutes'])

    def test_already_bearish_is_separate_from_new_detection(self):
        df = bars(13)
        df.iloc[6:] *= .95
        r = detection_windows(df, signals(df, 'TENDENCIA_BAJISTA'), minutes=5,
                              start=df.index[0], end=df.index[-1] + pd.Timedelta(minutes=5))
        self.assertEqual(r['already_present'], 1)
        self.assertEqual(r['events'][0]['latency_minutes'], 0)

    def test_label_must_not_cross_fold_boundary(self):
        df = bars(18)
        df.iloc[6:] *= .95
        r = detection_windows(df, signals(df), minutes=5, start=df.index[0], end=df.index[6])
        self.assertEqual(r['events'], [])


if __name__ == '__main__':
    unittest.main()
