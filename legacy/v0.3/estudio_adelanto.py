"""Investigación histórica de adelanto oro/DXY; NUNCA envía órdenes.

Uso: python estudio_adelanto.py [--intervalo 5m|15m|60m]
     python estudio_adelanto.py --oro-csv datos/gold.csv --dxy-csv datos/dxy.csv
     python estudio_adelanto.py --prueba-sintetica  (NO SON PRECIOS REALES)
"""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import re
import sys
import traceback
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from leadlag_core import analyze, exact_join

BASE=Path(__file__).resolve().parent
RESULTS=BASE/"salidas"/"estudios_adelanto"
RAW=BASE/"datos_historicos"


def csv_source(path):
    p=Path(path).expanduser()
    df=pd.read_csv(p)
    date_col=next((c for c in df.columns if str(c).strip().lower() in ("date","datetime","time","timestamp")),None)
    if not date_col:raise ValueError(f"En {p} falta columna Date o Timestamp")
    raw=df[date_col].astype(str)
    ok=raw.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})\s*$",regex=True,case=False,na=False)
    if not bool(ok.all()):
        raise ValueError(f"En {p}: las horas deben llevar Z o +00:00 (UTC explícito). Ejemplo: 2026-11-18T14:35:00Z")
    dt=pd.to_datetime(raw,utc=True,errors="coerce")
    if bool(dt.isna().any()):raise ValueError(f"Fechas inválidas en {p}")
    df.index=pd.DatetimeIndex(dt)
    df=df.drop(columns=[date_col])
    return df


def yahoo(ticker,interval,period):
    import yfinance as yf
    print(f"Descargando {ticker} · {interval} · {period}...",flush=True)
    d=yf.Ticker(ticker).history(period=period,interval=interval,auto_adjust=False,prepost=False,raise_errors=False)
    if d is None or d.empty:raise RuntimeError(f"El proveedor no entregó datos para {ticker}")
    if d.index.tz is None:raise RuntimeError(f"El proveedor no entregó timestamps con zona horaria para {ticker}")
    return d


def write_atomic(path,body):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".tmp")
    temp.write_text(body,encoding="utf-8")
    temp.replace(path)


def fnum(x,d=4):
    if x is None or pd.isna(x):return "—"
    return f"{x:.{d}f}"


def write_report(result,table,ops,folder,raw_hash):
    folder.mkdir(parents=True,exist_ok=True)
    meta=dict(result,integridad_csv_sha256=raw_hash)
    write_atomic(folder/"informe.json",json.dumps(meta,ensure_ascii=False,indent=2,allow_nan=False))
    table.to_csv(folder/"correlaciones_por_retraso.csv",index=False,encoding="utf-8-sig")
    ops.to_csv(folder/"operaciones_simuladas.csv",index=False,encoding="utf-8-sig")
    metrics=result["backtest"]["metricas"]
    lines=["AGENTE ORO — ESTUDIO HISTÓRICO DE ADELANTO v0.3",
           "INVESTIGACIÓN EXPERIMENTAL. NO ÓRDENES REALES. NO GARANTÍA DE INGRESOS.","",
           "FUENTE: "+result["proveedor"],"ORO: "+result["instrumentos"]["oro"],
           "DÓLAR: "+result["instrumentos"]["dolar"],
           "PERIODO: "+result["calidad"]["inicio_utc"]+" a "+result["calidad"]["fin_utc"],
           "VELAS COMPARTIDAS: "+str(result["calidad"]["filas_sincronizadas"]),
           "DATOS TEST INICIAN: "+result["division"]["prueba_inicio"],"",
           "VEREDICTO ESTADÍSTICO: "+result["veredicto_correlacion"],
           "VEREDICTO DE TRADING: "+result["veredicto_rentabilidad"],
           "RETRASOS ELEGIDOS SOLO EN ENTRENAMIENTO: "+str(result["seleccion_lags_entrenamiento"]),
           ""]
    for _,r in table.iterrows():
        lines.append(f"{r.direccion:10} {int(r.retraso_minutos):3}min | train={fnum(r.corr_entrenamiento)} n={r.pares_entrenamiento} | test={fnum(r.corr_prueba)} n={r.pares_prueba} | IC95={fnum(r.ic95_inf)}..{fnum(r.ic95_sup)}")
    lines += ["","SIMULACIÓN EN 30% FINAL FUERA DE MUESTRA, COSTES HIPOTÉTICOS:"]
    if metrics:
        lines += [f"Operaciones: {metrics['operaciones']}",f"Acierto: {metrics['tasa_acierto_pct']}%",
                  f"Resultado neto: {metrics['resultado_neto_pct']}%",
                  f"Capital de prueba: {metrics['capital_inicial_usd']} -> {metrics['capital_final_usd']} USD",
                  f"Mayor caída de saldo entre operaciones: {metrics['max_caida_pct']}%",
                  f"Referencia momentum oro: {result['backtest']['comparacion']['momentum_oro']['resultado_neto_pct']}%",
                  f"Referencia largo oro (mismos momentos de activación): {result['backtest']['comparacion']['oro_largo_en_mismas_ventanas']['resultado_neto_pct']}%"]
    else:lines.append("No se generaron operaciones válidas.")
    lines += ["",result["aviso"],"","ARCHIVOS: informe.json, correlaciones_por_retraso.csv, operaciones_simuladas.csv, reporte.html"]
    write_atomic(folder/"informe.txt","\n".join(lines)+"\n")

    # Visualización estática local; no necesita servidores externos.
    header="""<!doctype html><html lang='es'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Agente Oro | Estudio de adelanto</title><style>
    :root{font-family:system-ui,Segoe UI,sans-serif;color-scheme:dark}body{max-width:1150px;margin:auto;padding:22px;background:#101720;color:#e9eef4;line-height:1.5}
    h1{font-size:25px}h2{font-size:18px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}
    .card{background:#1c2836;border:1px solid #3c5061;border-radius:11px;padding:16px}.small{font-size:12px;color:#b0bfd0}.big{font-weight:700;font-size:22px;overflow-wrap:anywhere}
    table{border-collapse:collapse;width:100%;font-size:13px;min-width:650px}td,th{border-bottom:1px solid #405064;padding:9px;text-align:left}th{color:#bad1e2}
    .table{overflow:auto}.warn{border-left:4px solid #eab95e;background:#30291e;padding:13px 16px;border-radius:5px}a{color:#a9d2ff}
    </style><main>"""
    def esc(v):return html.escape(str(v))
    def card(label,value):return f"<div class='card'><div class='small'>{esc(label)}</div><div class='big'>{esc(value)}</div></div>"
    body=[header,"<h1>AGENTE ORO · ANÁLISIS HISTÓRICO DE ADELANTO</h1>",
          "<p class='warn'>NO SE HA EJECUTADO NINGUNA OPERACIÓN REAL. Los resultados son históricos y experimentales; no prueban ganancias futuras. Las señales se calculan después del cierre de cada vela.</p>",
          "<div class='grid'>",card("Resultado estadístico",result["veredicto_correlacion"].replace("_"," ")),
          card("Ganancias comprobadas", "NO DEMOSTRADAS" if result["veredicto_rentabilidad"].startswith("NO_") else "Solo hipotéticas"),
          card("Velas sincronizadas",result["calidad"]["filas_sincronizadas"]),
          card("Ventana de prueba",result["division"]["prueba_inicio"][:10]+" → "+result["division"]["prueba_fin"][:10]),
          "</div>","<h2>De quién a quién y cuántos minutos</h2>",
          "<p>Correlación NEGATIVA significa comportamiento inverso, no causalidad. El retraso se selecciona únicamente en los datos de entrenamiento. IC95 = intervalo de confianza experimental por bloques.</p>",
          "<div class='table'><table><thead><tr><th>Dirección</th><th>Retraso</th><th>r entrenamiento</th><th>r prueba</th><th>IC95 prueba</th><th>Pares prueba</th></tr></thead><tbody>"]
    for _,r in table.iterrows():
        body.append("<tr>"+"".join(f"<td>{esc(v)}</td>" for v in (r.direccion,str(int(r.retraso_minutos))+" min",fnum(r.corr_entrenamiento),fnum(r.corr_prueba),fnum(r.ic95_inf)+" a "+fnum(r.ic95_sup),r.pares_prueba))+"</tr>")
    body.extend(["</tbody></table></div>","<h2>Operaciones simuladas fuera de muestra</h2>","<div class='grid'>"])
    if metrics:
        body.extend([card("Número de operaciones",metrics["operaciones"]),card("Resultado neto hipotético",str(metrics["resultado_neto_pct"])+"%"),
                    card("Acierto",str(metrics["tasa_acierto_pct"])+"%"),
                    card("Caída máxima entre operaciones",str(metrics["max_caida_pct"])+"%"),
                    card("Referencia: momentum oro",str(result["backtest"]["comparacion"]["momentum_oro"]["resultado_neto_pct"])+"%")])
    body += ["</div>","<p class='small'>El backtest solo simula movimientos sobre un capital ficticio de 1.000 USD sin apalancamiento; eso no replica contratos de futuros ni una cuenta CFD. Los costes y el deslizamiento son supuestos. El drawdown se mide entre cierres de las operaciones, por lo que puede subestimar la caída durante una operación.</p>",
             "<p class='small'>Fuente: "+esc(result["proveedor"])+" · "+esc(result["instrumentos"])+"</p>",
             "<p class='small'>"+esc(result["aviso"])+"</p></main></html>"]
    write_atomic(folder/"reporte.html","\n".join(body))


def synthetic(n=3600, beta=0.7, seed=2026, interval=5):
    """Datos FICTICIOS para probar el motor, NO para evaluar el mercado."""
    rng=np.random.default_rng(seed)
    idx=pd.date_range("2026-08-01 00:00:00",periods=n,freq=f"{interval}min",tz="UTC")
    dxret=rng.normal(0,0.00035,n)
    gret=np.zeros(n)
    gret[1:]=-beta*dxret[:-1] + rng.normal(0,0.00023,n-1)
    dc=100*np.exp(np.cumsum(dxret));gc=2600*np.exp(np.cumsum(gret))
    go=np.r_[gc[0],gc[:-1]]
    hi=np.maximum(gc,go)*1.00007;lo=np.minimum(gc,go)*0.99993
    gold=pd.DataFrame({"Open":go,"High":hi,"Low":lo,"Close":gc},index=idx)
    dxy=pd.DataFrame({"Close":dc},index=idx)
    return gold,dxy


def parse_args(argv=None):
    parser=argparse.ArgumentParser(description="Estudio estadístico de adelanto oro–DXY y backtest demo")
    parser.add_argument("--intervalo",choices=["5m","15m","60m"],default="5m",help="5m y 15m ~59 días; 60m ~720 días según disponibilidad del proveedor")
    parser.add_argument("--oro-csv",help="CSV oro: Date/Time con zona UTC y Open,High,Low,Close")
    parser.add_argument("--dxy-csv",help="CSV DXY: Date/Time con zona UTC y Close")
    parser.add_argument("--prueba-sintetica",action="store_true",help="SOLO para comprobar la mecánica, NO precios reales")
    parser.add_argument("--sin-navegador",action="store_true")
    parser.add_argument("--salida",help="Carpeta final opcional para las salidas")
    return parser.parse_args(argv)


def main(argv=None):
    args=parse_args(argv)
    if bool(args.oro_csv)!=bool(args.dxy_csv):
        raise ValueError("Hay que proporcionar los dos CSV, oro y DXY. No se mezcla un CSV con otra fuente sin declararlo.")
    interval=int(args.intervalo.replace("m",""))
    if args.prueba_sintetica and args.oro_csv:raise ValueError("Elige CSV reales o datos sintéticos, no ambos")
    raw_files=[]
    if args.prueba_sintetica:
        gold,dxy=synthetic(interval=interval)
        gold_symbol="FICTICIO_ORO";dxy_symbol="FICTICIO_DXY"
        source="DATOS SINTÉTICOS CON CAUSALIDAD INYECTADA. NO PRECIOS REALES."
        report,table,ops=analyze(gold,dxy,interval,symbol_gold=gold_symbol,symbol_dxy=dxy_symbol,source=source,cutoff=datetime.now(timezone.utc))
    elif args.oro_csv:
        gold,dxy=csv_source(args.oro_csv),csv_source(args.dxy_csv)
        source=f"CSV aportados por el usuario (sin verificar independientemente): {Path(args.oro_csv).name}, {Path(args.dxy_csv).name}"
        raw_files=[Path(args.oro_csv),Path(args.dxy_csv)]
        report,table,ops=analyze(gold,dxy,interval,symbol_gold="CSV_ORO",symbol_dxy="CSV_DXY",source=source,cutoff=datetime.now(timezone.utc))
    else:
        period="720d" if interval==60 else "59d"
        gold=yahoo("GC=F",args.intervalo,period)
        errors=[]
        best=None
        for dollar_symbol in ("DX-Y.NYB","DX=F"):
            try:
                dxy=yahoo(dollar_symbol,args.intervalo,period)
                r,t,o=analyze(gold,dxy,interval,source=f"Yahoo Finance: GC=F y {dollar_symbol}, periodo {period}",symbol_dxy=dollar_symbol,cutoff=datetime.now(timezone.utc))
                best=(dollar_symbol,gold,dxy,r,t,o)
                break
            except Exception as exc:
                errors.append(f"{dollar_symbol}: {exc}")
                print("No se puede estudiar esta pareja:",errors[-1])
        if best is None:
            raise RuntimeError("No hay una pareja con suficientes datos intradía realmente sincronizados. "+" | ".join(errors)+". Es mejor detenerse que inventar correlaciones. Prueba con --intervalo 15m o 60m, o importa CSV históricos verificables.")
        dollar_symbol,gold,dxy,report,table,ops=best
        source=report["proveedor"]
        RAW.mkdir(parents=True,exist_ok=True)
        ts=datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        p1=RAW/f"oro_GC_F_{args.intervalo}_{ts}.csv"
        p2=RAW/f"dolar_{dollar_symbol.replace('=','_').replace('.','_')}_{args.intervalo}_{ts}.csv"
        gold.to_csv(p1,index_label="Date")
        dxy.to_csv(p2,index_label="Date")
        raw_files=[p1,p2]
    folder=Path(args.salida).expanduser() if args.salida else RESULTS/(datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")+("_SINTETICO" if args.prueba_sintetica else ""))
    hashes={str(p.name):hashlib.sha256(p.read_bytes()).hexdigest() for p in raw_files}
    write_report(report,table,ops,folder,hashes)
    print("\n--- RESULTADO ---")
    print("Veredicto estadístico:",report["veredicto_correlacion"])
    print("Trading:",report["veredicto_rentabilidad"])
    print("Retardos elegidos solo en el entrenamiento:",report["seleccion_lags_entrenamiento"])
    print("Carpeta de informes:",folder.resolve())
    print("Informe legible:",(folder/"informe.txt").resolve())
    print("Visualización:",(folder/"reporte.html").resolve())
    if not args.sin_navegador:webbrowser.open((folder/"reporte.html").resolve().as_uri())
    return report


if __name__=="__main__":
    try:main()
    except Exception as exc:
        print("\nERROR - No se fabricaron resultados:",str(exc),file=sys.stderr)
        print("Revisa acceso a Yahoo, ticker DXY, horario, cantidad de velas y zona horaria.\n",file=sys.stderr)
        sys.exit(1)
