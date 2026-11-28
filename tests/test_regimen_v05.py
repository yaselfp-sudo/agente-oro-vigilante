"""Pruebas sintéticas: NO son rendimiento de mercado real."""
import unittest
import numpy as np
import pandas as pd
from regimen_v05 import clasificar, clasificar_multitemporal, DatosNoValidos


def ficticias(direction=1, n=230):
    rng = np.random.default_rng(35)
    idx = pd.date_range("2026-11-01", periods=n, freq="5min", tz="UTC")
    if direction == 0:
        close = 2500 + np.sin(np.arange(n) / 2.3) * 1.5
    else:
        close = 2500 + direction * np.arange(n) * 2 + rng.normal(0, 0.16, n)
    opens = close - direction * 0.4 if direction else close - 0.1
    high = np.maximum(opens, close) + 0.6
    low = np.minimum(opens, close) - 0.6
    return pd.DataFrame({"Open": opens, "High": high, "Low": low, "Close": close}, index=idx)


class PruebasRegimen(unittest.TestCase):
    def test_tendencia_alcista_con_ruptura(self):
        d = ficticias(1)
        r = clasificar(d, 5, d.index[-1] + pd.Timedelta(minutes=5))
        self.assertEqual(r["regimen"], "TENDENCIA_ALCISTA")
        self.assertEqual(r["ruptura"], "ALCISTA")
        self.assertFalse(r["permiso_operar"])

    def test_tendencia_bajista_con_ruptura(self):
        d = ficticias(-1)
        r = clasificar(d, 5, d.index[-1] + pd.Timedelta(minutes=5))
        self.assertEqual(r["regimen"], "TENDENCIA_BAJISTA")
        self.assertEqual(r["ruptura"], "BAJISTA")

    def test_range_no_hace_operaciones(self):
        d = ficticias(0)
        r = clasificar(d, 5, d.index[-1] + pd.Timedelta(minutes=5))
        self.assertFalse(r["permiso_operar"])
        self.assertNotIn(r["ruptura"], ["ALCISTA", "BAJISTA"])

    def test_no_acepta_vela_abierta(self):
        d = ficticias(1)
        with self.assertRaises(DatosNoValidos):
            clasificar(d, 5, d.index[-1] + pd.Timedelta(minutes=3))

    def test_no_acepta_utc_ambiguo_duplicados_ohcl_corruptos(self):
        d = ficticias(1)
        with self.assertRaises(DatosNoValidos):
            clasificar(d, 5, "2026-11-03T00:00:00")
        duplicate = pd.concat([d, d.iloc[-1:]])
        with self.assertRaises(DatosNoValidos):
            clasificar(duplicate, 5, d.index[-1] + pd.Timedelta(minutes=5))
        bad = d.copy()
        bad.iloc[-1, bad.columns.get_loc("High")] = -1
        with self.assertRaises(DatosNoValidos):
            clasificar(bad, 5, d.index[-1] + pd.Timedelta(minutes=5))

    def test_antiguedad_y_huecos(self):
        d = ficticias(1)
        old = clasificar(d, 5, d.index[-1] + pd.Timedelta(minutes=60))
        self.assertEqual(old["estado"], "DATOS_ANTIGUOS")
        hole = d.drop(index=d.index[-15])
        r = clasificar(hole, 5, d.index[-1] + pd.Timedelta(minutes=5))
        self.assertEqual(r["estado"], "DATOS_DISCONTINUOS")

    def test_no_fuga_de_futuro(self):
        d = ficticias(1)
        cutoff = d.index[180] + pd.Timedelta(minutes=5)
        first = clasificar(d.iloc[:181], 5, cutoff)
        altered = d.copy()
        altered.iloc[181:, altered.columns.get_loc("Close")] *= 10
        altered.iloc[181:, altered.columns.get_loc("High")] *= 10
        # Los datos posteriores al corte no deben formar parte de entrada.
        second = clasificar(altered.iloc[:181], 5, cutoff)
        self.assertEqual(first, second)
        with self.assertRaises(DatosNoValidos):
            clasificar(altered, 5, cutoff)

    def test_multiple_marcos_ausentes_no_se_inventan(self):
        d = ficticias(1)
        r = clasificar_multitemporal({"M5": d}, d.index[-1] + pd.Timedelta(minutes=5))
        self.assertEqual(r["marcos"]["D1"]["estado"], "SIN_DATOS")
        self.assertFalse(r["autorizacion_paper"])


if __name__ == "__main__":
    unittest.main()