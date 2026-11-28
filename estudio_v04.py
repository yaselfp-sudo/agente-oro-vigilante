"""Estudio v0.4 del oro y DXY. No requiere bróker ni puede enviar órdenes."""
from __future__ import annotations
import argparse, hashlib, html, json, shutil, sys, traceback, webbrowser
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from leadlag_v04 import Config,run

HOME=Path(__file__).resolve().parent
SAVED=HOME/'datos_historicos'
DEST=HOME/'salidas'/'estudios_v04'


def parse_csv(path):
    p=Path(path)
    d=pd.read_csv(p)
    field=next((f for f in d.columns if str(f).lower().strip() in ('date','datetime','timestamp','time')),None)
    if field is None:raise ValueError(f'El CSV {p.name} necesita Date/Time/Timestamp en UTC')
    raw=d[field].astype(str)
    if not bool(raw.str.contains(r'(?:Z|[+-]\d{2}:?\d{2})\s*$',case=False,regex=True,na=False).all()):
        raise ValueError(f'El CSV {p.name} tiene fechas sin zona horaria. Usa UTC explícito (+00:00 o Z).')
    dt=pd.to_datetime(raw,utc=True,errors='coerce')
    if dt.isna().any():raise ValueError('Timestamps inválidos')
    d=d.drop(columns=field);d.index=pd.DatetimeIndex(dt)
    return d


def download(symbol,interval,period):
    import yfinance
    print(f'Descargando {symbol} {interval} {period} ...',flush=True)
    df=yfinance.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False,prepost=False,raise_errors=False)
    if df is None or df.empty:raise RuntimeError(f'Yahoo no devolvió datos de {symbol}')
    return df


def controlled(n=4200,beta=.85,seed=14,minutes=5):
    """Serie falsa de verificación; el DXY determina el retorno del oro DOS velas después."""
    rnd=np.random.default_rng(seed)
    dr=rnd.normal(0,.00055,n)
    gr=rnd.normal(0,.00018,n)
    # entrada es open t+2 y salida open t+3: ese tramo representa el retorno de vela t+2
    gr[2:]+=-beta*dr[:-2]
    dc=103*np.exp(np.cumsum(dr));gc=2500*np.exp(np.cumsum(gr))
    dop=np.r_[dc[0],dc[:-1]];gop=np.r_[gc[0],gc[:-1]]
    idx=pd.date_range('2026-01-01',periods=n,freq=f'{minutes}min',tz='UTC')
    g=pd.DataFrame({'Open':gop,'High':np.maximum(gop,gc)*1.00003,'Low':np.minimum(gop,gc)*.99997,'Close':gc},index=idx)
    d=pd.DataFrame({'Open':dop,'Close':dc},index=idx)
    return g,d


def encode(o):
    if isinstance(o,(np.floating,np.integer)):return o.item()
    if isinstance(o,pd.Timestamp):return o.isoformat()
    raise TypeError(f'Inesperado: {type(o)}')


def simple_num(v,decimals=4):
    return '—' if v is None or pd.isna(v) else f'{v:.{decimals}f}'


def save(out,report,table,valops,testops,rawfiles):
    out.mkdir(parents=True,exist_ok=True)
    report['fecha_utc']=datetime.now(timezone.utc).isoformat()
    report['integridad_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in rawfiles}
    (out/'informe.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False,default=encode),encoding='utf-8')
    table.to_csv(out/'adelantos_ambas_direcciones.csv',index=False,encoding='utf-8-sig')
    valops.to_csv(out/'operaciones_VALIDACION_solo_diagnostico.csv',index=False,encoding='utf-8-sig')
    testops.to_csv(out/'operaciones_PRUEBA_paper.csv',index=False,encoding='utf-8-sig')
    p=report['politica'];h=report['hipotesis'];val=p['validacion'];test=p['prueba_independiente_de_esta_configuracion']
    lines=['AGENTE ORO VIGILANTE v0.4 — ESTUDIO CORREGIDO ORO/DXY',
           'NO ENVÍA ÓRDENES. NO HAY TRADING REAL NI RENTABILIDAD DEMOSTRADA.','',
           'ESTADO OPERATIVO: '+p['estado'],
           'ORIGEN: '+report['fuente'],
           'ORO: '+report['simbolos']['oro']+' | DXY: '+report['simbolos']['dxy'],
           'PERIODO: '+report['calidad']['inicio_utc']+' a '+report['calidad']['fin_utc'],
           'VELAS SINCRONIZADAS: '+str(report['calidad']['velas_coincidentes']),
           'INICIO TEST: '+report['division']['test_desde'],
           'DATOS PREVIAMENTE INSPECCIONADOS: '+str(report['muestra_previamente_inspeccionada']),'',
           report['nota_independencia'],'',
           'CAMBIO TÉCNICO: '+h['medida'],
           'ENTRADA RETRASADA: '+str(h['demora_operativa_minutos'])+' min después de conocerse el cierre (más tiempo hasta la apertura siguiente).',
           'HORIZONTES SELECCIONADOS SOLO CON ENTRENAMIENTO: '+str(h['seleccion_solo_entrenamiento']),
           'CORRELACIÓN SIMULTÁNEA (NO PREDICTIVA): '+str(h['correlacion_simultanea']),'',
           'CORRELACIÓN DE RETORNOS FUTUROS EJECUTABLES:']
    for _,row in table.iterrows():
        lines.append(f"{row.direccion:8} {int(row.horizonte_minutos):>2}min | TRAIN {simple_num(row.train_r)} | VALID {simple_num(row.valid_r)} IC {simple_num(row.valid_ic95_inf)}..{simple_num(row.valid_ic95_sup)} | TEST {simple_num(row.test_r)}")
    lines+=['','CONTROLES PARA ACTIVAR PAPER:']
    if p['motivos_bloqueo']:
        lines+=['BLOQUEADO:']+['  - '+r for r in p['motivos_bloqueo']]
    else:lines+=['VALIDACION PASADA, PAPER EN TEST HABILITADO (NO ÓRDENES REALES)']
    def append_block(name,data):
        lines.append('');lines.append(name)
        if not data:
            lines.append('Sin simulación: no se superaron puertas previas');return
        lines.append('Ventanas de señales iguales entre referencias: '+str(data['ventanas_identicas']))
        for strat,m in data['referencias'].items():
            lines.append(f"  {strat:15} operaciones={m['operaciones']} neto={simple_num(m['rentabilidad_pct'],3)}% capital={simple_num(m['capital_final_usd'],2)} USD drawdown={simple_num(m['drawdown_cerradas_pct'],3)}%")
    append_block('VALIDACION (PARA ELEGIR SI SE OPERA)',val)
    append_block('TEST (SOLO SI VALIDACIÓN PERMITIÓ PAPER)',test)
    lines+=['','RIESGO: sin martingala; una posición; nominal máximo 25% del saldo; stop/take con OHLC; stop prioritario si ambos niveles se tocan; bloqueo diario y por caída máxima.','',
            'AVISO: el backtest usa unidades fraccionarias teóricas y NO simula un contrato de futuros/CFD ejecutable.','',
            'ARCHIVOS: informe.txt, reporte.html, informe.json, adelantos_ambas_direcciones.csv, operaciones_VALIDACION_solo_diagnostico.csv, operaciones_PRUEBA_paper.csv']
    text='\n'.join(lines)+'\n';(out/'informe.txt').write_text(text,encoding='utf-8')
    css='''<style>:root{color-scheme:dark;font-family:Segoe UI,system-ui,sans-serif}body{max-width:1200px;margin:auto;padding:25px;background:#0e1722;color:#eaf1f8;line-height:1.5}h1{font-size:25px}h2{font-size:18px;margin-top:26px}article{background:#202f40;border:1px solid #3d5267;border-radius:13px;padding:15px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:13px}.muted{color:#c1ccdb;font-size:12px}.big{font-size:22px;font-weight:700;overflow-wrap:anywhere}.warn{padding:16px;border-left:4px solid #eab565;background:#30291d;border-radius:5px}.bad{color:#ffb4a8}.good{color:#95e5c0}table{border-collapse:collapse;width:100%;font-size:13px;min-width:760px}th,td{padding:10px;text-align:left;border-bottom:1px solid #3c4e5f}.scroll{overflow:auto}pre{white-space:pre-wrap}</style>'''
    def esc(o):return html.escape(str(o))
    def card(label,val):return '<article><div class="muted">'+esc(label)+'</div><div class="big">'+esc(val)+'</div></article>'
    body=['<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Agente Oro v0.4 — Auditoría temporal</title>',css,'<main><h1>AGENTE ORO VIGILANTE v0.4</h1>',
          '<p class="warn">Solo investigación. NO ENVÍA ÓRDENES. El período ya revisado en v0.3 NO es una prueba independiente nueva aunque el algoritmo haya cambiado.</p>',
          '<div class="grid">',card('Política de señales',p['estado']),card('Velas compartidas',report['calidad']['velas_coincidentes']),
          card('Demora antes de entrada',str(h['demora_operativa_minutos'])+' min'),card('DXY → oro (horizonte elegido)',str(h['seleccion_solo_entrenamiento']['DXY->ORO'])+' velas'),'</div>',
          '<h2>Condiciones para no operar</h2>','<article>'+('<ul>'+''.join('<li>'+esc(x)+'</li>' for x in p['motivos_bloqueo'])+'</ul>' if p['motivos_bloqueo'] else '<p class="good">Puertas cumplidas en validación; únicamente paper trading.</p>')+'</article>',
          '<h2>Correlaciones predictivas: ambas direcciones</h2><p class="muted">Las correlaciones no prueban causalidad. La ventana futura medida es la misma que el intervalo negociable, suponiendo el retraso de entrada; la política se elige sin usar el TEST.</p>',
          '<div class="scroll"><table><thead><tr><th>Dirección</th><th>Min</th><th>Train r</th><th>Val r</th><th>IC val 95%</th><th>Test r</th><th>Muestras val</th></tr></thead><tbody>']
    for _,r in table.iterrows():
        cells=[r.direccion,int(r.horizonte_minutos),simple_num(r.train_r),simple_num(r.valid_r),simple_num(r.valid_ic95_inf)+'..'+simple_num(r.valid_ic95_sup),simple_num(r.test_r),r.valid_n]
        body.append('<tr>'+''.join('<td>'+esc(c)+'</td>' for c in cells)+'</tr>')
    body.append('</tbody></table></div><h2>Simulación de validación / prueba</h2><div class="grid">')
    for title,data in [('Validación, DXY inverso',val),('Test, política fijada',test)]:
        if data:
            m=data['referencias']['dxy_inverso']
            body.append(card(title,str(round(m['rentabilidad_pct'],3))+'% · '+str(m['operaciones'])+' operaciones'))
        else:body.append(card(title,'SIN OPERACIONES (BLOQUEADO)'))
    body+=['</div><h2>Notas de integridad y realismo</h2><article><p>'+esc(report['nota_independencia'])+'</p><p>Precio de entrada con deslizamiento y comisiones por ambos lados. Stop-loss antes que objetivo si una misma vela activa ambos. Riesgo sin apalancamiento nominal ni martingala; las fracciones no equivalen a contratos de futuros reales.</p><p>Fuente '+esc(report['fuente'])+'</p></article></main></html>']
    html_text='\n'.join(body)
    (out/'reporte.html').write_text(html_text,encoding='utf-8')
    shortcuts=HOME/'salidas';shortcuts.mkdir(parents=True,exist_ok=True)
    (shortcuts/'UBICACION_ULTIMA_PRUEBA_v04.txt').write_text(str(out.resolve())+'\n',encoding='utf-8')
    shutil.copyfile(out/'informe.txt',shortcuts/'ULTIMO_INFORME_v04.txt')
    shutil.copyfile(out/'reporte.html',shortcuts/'ULTIMO_REPORTE_v04.html')


def find_previous_csv_pair():
    """Busca los CSV originales v0.3 sin modificarlos ni confundir distintas descargas."""
    dirs=[SAVED,HOME.parent/'AGENTE_ORO_VIGILANTE_v0_3'/'datos_historicos',
          HOME.parent/'AGENTE_ORO_VIGILANTE_v0_3_ESTUDIO_ADELANTO'/'datos_historicos',
          HOME.parent/'datos_historicos']
    dirs += list(HOME.parent.glob('*/datos_historicos'))
    found=[]
    for folder in dict.fromkeys(dirs):
        if not folder.is_dir():continue
        for a in folder.glob('oro_GC_F_5m_*.csv'):
            suffix=a.stem.replace('oro_GC_F_5m_','')
            for b in folder.glob('dolar_*_5m_'+suffix+'.csv'):
                found.append((a,b))
    if not found:
        raise FileNotFoundError('No se encontró un par de CSV 5m del mismo instante. Copia los dos CSV originales desde v0.3/datos_historicos/ a v0.4/datos_historicos/ o usa la descarga normal.')
    return max(found,key=lambda pair:pair[0].stat().st_mtime)


def args_parser(argv=None):
    ap=argparse.ArgumentParser(description='Estudio v0.4 oro y DXY sin ejecución real')
    ap.add_argument('--oro-csv');ap.add_argument('--dxy-csv')
    ap.add_argument('--intervalo',choices=['5m','15m','60m'],default='5m')
    ap.add_argument('--prueba-sintetica',action='store_true')
    ap.add_argument('--sintetico-independiente',action='store_true')
    ap.add_argument('--sin-navegador',action='store_true');ap.add_argument('--salida')
    ap.add_argument('--retardo-velas',type=int,default=1)
    ap.add_argument('--usar-historicos-v03',action='store_true',help='Busca par de CSV de v0.3, sólo lectura')
    return ap.parse_args(argv)


def main(argv=None):
    args=args_parser(argv)
    if bool(args.oro_csv)!=bool(args.dxy_csv):raise ValueError('Debes dar ambos CSV, no solo uno')
    if args.prueba_sintetica and args.oro_csv:raise ValueError('CSV y sintético son modos excluyentes')
    if args.usar_historicos_v03 and (args.oro_csv or args.prueba_sintetica or args.sintetico_independiente):raise ValueError('Elige una sola modalidad de entrada')
    minutes=int(args.intervalo.rstrip('m'));cfg=Config(minutes=minutes,delay_bars=args.retardo_velas)
    cutoff=datetime.now(timezone.utc)
    inputs=[];synthetic=args.prueba_sintetica or args.sintetico_independiente
    if synthetic:
        beta=0 if args.sintetico_independiente else .85
        g,d=controlled(beta=beta,minutes=minutes)
        source=f'DATOS FICTICIOS PARA PRUEBAS, beta={beta} — NO PRECIOS REALES'
        symbols=('FICTICIO_ORO','FICTICIO_DXY')
    elif args.oro_csv or args.usar_historicos_v03:
        if args.usar_historicos_v03:
            oro_csv,dxy_csv=find_previous_csv_pair()
            print('Utilizando originales (SOLO LECTURA):',oro_csv,'y',dxy_csv)
        else:oro_csv,dxy_csv=Path(args.oro_csv),Path(args.dxy_csv)
        g,d=parse_csv(oro_csv),parse_csv(dxy_csv)
        inputs=[Path(oro_csv),Path(dxy_csv)]
        source='CSV proporcionados por el usuario, no contrastados con bróker/proveedor'
        symbols=('CSV_ORO','CSV_DXY')
    else:
        period='720d' if minutes==60 else '59d'
        g=download('GC=F',args.intervalo,period)
        errors=[]
        for ticker in ('DX-Y.NYB','DX=F'):
            try:
                d=download(ticker,args.intervalo,period)
                # Validación antes de elegir proveedor; no escoger según resultados de trading.
                from leadlag_v04 import prepare
                prepare(g,d,cfg,cutoff=cutoff)
                break
            except Exception as exc:
                errors.append(f'{ticker}: {exc}')
        else:raise RuntimeError('No hay dos series compatibles. '+ ' | '.join(errors))
        symbols=('GC=F',ticker)
        source=f'Yahoo Finance {symbols[0]} y {symbols[1]} · intervalo {args.intervalo} · {period}'
        SAVED.mkdir(exist_ok=True)
        now=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
        a=SAVED/f'oro_{args.intervalo}_{now}.csv';b=SAVED/f'dxy_{ticker.replace("=","_").replace(".","_")}_{args.intervalo}_{now}.csv'
        g.to_csv(a,index_label='Date');d.to_csv(b,index_label='Date');inputs=[a,b]
    old_start=pd.Timestamp('2026-09-11T04:00:00Z')
    old_end=pd.Timestamp('2026-11-18T19:30:00Z')
    observed_start=max(g.index.min(),d.index.min()).tz_convert('UTC')
    observed_end=min(g.index.max(),d.index.max()).tz_convert('UTC')
    overlap=bool(not synthetic and observed_start<=old_end and observed_end>=old_start)
    result,table,valops,testops=run(g,d,cfg,cutoff=cutoff,source=source,symbols=symbols,already_seen=overlap)
    out=Path(args.salida).resolve() if args.salida else DEST/(datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+('_SINTETICO' if synthetic else ''))
    save(out,result,table,valops,testops,inputs)
    print('\nESTADO:',result['politica']['estado'])
    for item in result['politica']['motivos_bloqueo']:print('BLOQUEO:',item)
    print('INFORME:',out/'informe.txt')
    print('COPIA FACIL:',HOME/'salidas'/'ULTIMO_INFORME_v04.txt')
    print('REPORTE:',out/'reporte.html')
    if not args.sin_navegador:webbrowser.open((out/'reporte.html').resolve().as_uri())
    return result

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('ERROR: No se fabricaron resultados: '+str(e),file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
