import gzip
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rehidratar_archivo_ticks_v05 import aggregate_from_gz_stream, write_dukascopy_format
from ingesta_multitemporal_v05 import cargar_csv


class TickArchiveTest(unittest.TestCase):
    @staticmethod
    def sample():
        lines=['timestamp,ask,bid,ask_volume,bid_volume']
        for minute in range(22):
            for second in (0,30):
                price=3950+minute*0.1 + second*0.0001
                lines.append(f'2026-11-20 10:{minute:02d}:{second:02d}.000,{price+0.5:.3f},{price:.3f},0.001,0.001')
        return gzip.compress(('\n'.join(lines)+'\n').encode())

    def test_chunk_split_bars_are_merged(self):
        df,q=aggregate_from_gz_stream(self.sample(),chunk_size=7)
        self.assertEqual(q['n_tickets'],44)
        self.assertEqual(q['crossed_quotes'],0)
        self.assertEqual(len(df),5)
        self.assertAlmostEqual(df.iloc[0].open,3950.0)
        self.assertAlmostEqual(df.iloc[0].close,3950.403)

    def test_loader_accepts_tick_derived_csv(self):
        df,_=aggregate_from_gz_stream(self.sample(),chunk_size=9)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'XAUUSD_M5_bid.csv'
            write_dukascopy_format(df,path)
            out=cargar_csv(path,timeframe='M5',as_of='2026-11-20T10:22:00Z')
            self.assertEqual(len(out.candles),4)
            self.assertEqual(out.meta['lado'],'BID')

if __name__=='__main__':unittest.main()