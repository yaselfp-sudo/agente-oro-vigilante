"""Build UTC XAUUSD OHLC research candles from PUBLIC weekly tick gzip snapshots.

Origin: Touhid-HZ/xauusd-tick-data-2026, which attributes ticks to Dukascopy.
The feed origin is NOT independently certified. CLI downloads a pinned snapshot.
No broker integrations, positions, signals or future-price imputation.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

SOURCE_COMMIT = "019f74d942545196adab8e481338fde7c4df67c4"
ORIGIN = f"https://raw.githubusercontent.com/Touhid-HZ/xauusd-tick-data-2026/{SOURCE_COMMIT}"
WEEKS = list(range(40, 48))  # Oct 1 to Nov 22, 2026; DO NOT claim Nov 27 coverage.


def get_bytes(path: str, limit: int) -> bytes:
    req = Request(f"{ORIGIN}/{path}", headers={"User-Agent": "Agente-Oro-Vigilante-Research/0.5"})
    with urlopen(req, timeout=100) as r:
        payload = r.read(limit+1)
    if not payload or len(payload) > limit:
        raise ValueError(f"Invalid response size for {path}")
    return payload


def partial_bars(group: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """OHLC on BID using UTC time-buckets, preserving row order within chunks."""
    g = group.copy()
    g.index = pd.DatetimeIndex(pd.to_datetime(g.pop('timestamp'), utc=True, format='%Y-%m-%d %H:%M:%S.%f'))
    g = g['bid'].resample(f'{minutes}min', origin='epoch', label='left', closed='left').ohlc()
    return g.dropna(how='any')


def merge_bars(acc: dict[pd.Timestamp, list[float]], bars: pd.DataFrame) -> None:
    """Stream chunks, correctly preserving the first open and last close in each bucket."""
    for ts, row in bars.iterrows():
        o,h,l,c = map(float, row[['open','high','low','close']])
        if ts in acc:
            old = acc[ts]
            old[1] = max(old[1], h)
            old[2] = min(old[2], l)
            old[3] = c
        else:
            acc[ts] = [o,h,l,c]


def finalize(acc: dict[pd.Timestamp, list[float]]) -> pd.DataFrame:
    if not acc:
        return pd.DataFrame(columns=['open','high','low','close'],index=pd.DatetimeIndex([],tz='UTC'))
    items=sorted(acc.items())
    return pd.DataFrame([x[1] for x in items], columns=['open','high','low','close'],
                        index=pd.DatetimeIndex([x[0] for x in items], tz='UTC'))


def aggregate_from_gz_stream(binary: bytes, *, chunk_size: int=250_000) -> tuple[pd.DataFrame,dict]:
    """Stream gzip CSV, validate monotonic UTC millisecond tick times and both quote sides."""
    agg: dict[pd.Timestamp, list[float]]={}
    rows=0; crossed=0; previous=None; first=None; last=None
    with gzip.GzipFile(fileobj=io.BytesIO(binary), mode='rb') as handle:
        for chunk in pd.read_csv(handle, chunksize=chunk_size, dtype={'timestamp':'string'}):
            if not {'timestamp','bid','ask'}.issubset(chunk.columns):
                raise ValueError('Expected timestamp, bid and ask columns')
            if not chunk.timestamp.str.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}').all():
                raise ValueError('Timestamp format invalid')
            idx=pd.DatetimeIndex(pd.to_datetime(chunk['timestamp'],utc=True,format='%Y-%m-%d %H:%M:%S.%f'))
            if (idx.tz is None or not idx.is_monotonic_increasing or (previous is not None and idx[0]<previous)):
                raise ValueError('Tick timestamps out of order')
            previous=idx[-1];first = idx[0] if first is None else first; last=idx[-1]
            bid=pd.to_numeric(chunk['bid'], errors='coerce')
            ask=pd.to_numeric(chunk['ask'], errors='coerce')
            if not np.isfinite(bid).all() or not np.isfinite(ask).all() or (bid<=0).any() or (ask<=0).any():
                raise ValueError('Non-finite or invalid tick price')
            crossed += int((ask<bid).sum())
            rows+=len(chunk)
            block=chunk[['timestamp','bid']].copy()
            block['bid']=bid
            merge_bars(agg,partial_bars(block,5))
    return finalize(agg),{'n_tickets':rows,'crossed_quotes':crossed,'first_tick':str(first),'last_tick':str(last)}


def write_dukascopy_format(df: pd.DataFrame, path: Path) -> None:
    tmp=df.copy()
    if tmp.empty: raise ValueError('No OHLC data')
    tmp.insert(0,'timestamp',(tmp.index.asi8//1_000_000).astype('int64'))
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp.to_csv(path,index=False,float_format='%.6f',lineterminator='\n')


def build(source: Path, out: Path) -> dict:
    manifest = json.loads((source/'DATA_STATUS.json').read_text(encoding='utf-8'))
    inv={x['file']:x for x in manifest['files']}
    accumulator:dict[pd.Timestamp, list[float]]={}
    reports=[]
    for num in WEEKS:
        name=f'XAUUSD_2026_w{num:02d}.csv.gz'
        file=source/name
        expected=inv[name]
        if file.stat().st_size != expected['compressed_bytes']:
            raise ValueError('File byte size differs from public manifest: '+name)
        import hashlib
        digest=hashlib.sha256(file.read_bytes()).hexdigest()
        data,quality=aggregate_from_gz_stream(file.read_bytes())
        if quality['n_tickets']!=expected['rows']:
            raise ValueError('Tick count mismatch '+name)
        merge_bars(accumulator,data)
        reports.append({'file':name,'sha256':digest,**quality})
    m5=finalize(accumulator)
    h1=m5.resample('1h',origin='epoch').agg({'open':'first','high':'max','low':'min','close':'last'}).dropna()
    h4=m5.resample('4h',origin='epoch').agg({'open':'first','high':'max','low':'min','close':'last'}).dropna()
    for name,df in [('M5',m5),('H1',h1),('H4',h4)]:
        write_dukascopy_format(df,out/f'XAUUSD_{name}_bid.csv')
    # Daily snapshot is MID, not BID, unlike intraday: label explicitly.
    df=pd.read_csv(source/'XAUUSD_2026_daily_ohlcv.csv')
    required={'date','open','high','low','close'}
    if not required.issubset(df.columns):raise ValueError('D1 mid snapshot invalid')
    times=pd.DatetimeIndex(pd.to_datetime(df['date'],utc=True,format='%Y-%m-%d'))
    d1=df[['open','high','low','close']].copy()
    d1.index=times
    write_dukascopy_format(d1,out/'XAUUSD_D1_mid.csv')
    metadata={'origin':ORIGIN,'status_generated':manifest['generated_at_utc'],
              'coverage':manifest['coverage'],'weeks':reports,
              'intraday':{n:{'n':len(df),'from':str(df.index[0]),'to':str(df.index[-1])} for n,df in [('M5',m5),('H1',h1),('H4',h4)]},
              'D1':{'bars':len(d1),'side':'MID','provider_verified':False},
              'sides':'M5/H1/H4 BID; D1 MID; historical, NOT verified against bank or broker',
              'note':'H1/H4 derived from M5: comparisons are arithmetic not independent corroboration'}
    (out/'origen_archivo_ticks.json').write_text(json.dumps(metadata,indent=2,ensure_ascii=False),encoding='utf-8')
    return metadata


def main():
    p=argparse.ArgumentParser(description='Reconstruct multiframe historical OHLC from public tick archive')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--cache',default=Path('cache_ticks'),type=Path)
    args=p.parse_args()
    args.cache.mkdir(parents=True,exist_ok=True)
    meta=get_bytes('DATA_STATUS.json',200_000)
    args.cache.joinpath('DATA_STATUS.json').write_bytes(meta)
    status=json.loads(meta)
    if status['coverage']['to_exclusive']<'2026-11-23':
        raise SystemExit('Archive ends earlier than known 2026-11-22 coverage')
    inv={v['file']:v for v in status['files']}
    for num in WEEKS:
        key=f'XAUUSD_2026_w{num:02d}.csv.gz'
        dest=args.cache/key
        if not dest.is_file() or dest.stat().st_size!=inv[key]['compressed_bytes']:
            dest.write_bytes(get_bytes('data/tick/'+key,inv[key]['compressed_bytes']+100))
    args.cache.joinpath('XAUUSD_2026_daily_ohlcv.csv').write_bytes(get_bytes('data/daily/XAUUSD_2026_daily_ohlcv.csv',2_000_000))
    report=build(args.cache,args.out)
    print(json.dumps({'source_end':report['coverage']['last_tick_utc'], 'bars':report['intraday'], 'D1_bars':report['D1']['bars'],
                      'provider_independent_verification':False},indent=2))

if __name__=='__main__':main()
