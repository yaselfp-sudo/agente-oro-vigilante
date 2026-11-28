"""AGENTE ORO v0.4 — investigación temporal y simulación 100% local.

NUNCA envía órdenes. Las únicas decisiones simuladas se toman con información
conocida al CIERRE de una vela, nunca con datos de la vela abierta o futura.
No afirma que sea posible ejecutar un contrato real con capital fraccionario.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Optional
import math
import numpy as np
import pandas as pd

HORIZONS=(1,2,3,6,12)

@dataclass(frozen=True)
class Config:
    minutes:int=5
    delay_bars:int=1          # una vela ENTERA entre disponibilidad y orden
    train_fraction:float=.60
    validation_fraction:float=.20
    threshold_quantile:float=.65
    min_pairs:int=80
    min_validation_trades:int=15
    min_abs_train_corr:float=.08
    min_abs_validation_corr:float=.08
    fee_bps_side:float=4.0
    slippage_bps_side:float=2.0
    stop_pct:float=.0035
    target_pct:float=.0070
    max_notional_fraction:float=.25
    risk_fraction:float=.005
    daily_loss_limit:float=.02
    total_drawdown_limit:float=.08
    initial_equity:float=1000.0
    bootstrap_reps:int=400
    def __post_init__(self):
        if self.minutes <= 0 or self.delay_bars<1:raise ValueError('La demora debe ser >= una vela completa')
        if self.train_fraction <=0 or self.validation_fraction<=0 or self.train_fraction+self.validation_fraction>=1:raise ValueError('División temporal inválida')
        if self.fee_bps_side<0 or self.slippage_bps_side<0:raise ValueError('Costes no negativos')
        if not (0<self.stop_pct<.5 and self.target_pct>0 and 0<self.max_notional_fraction<=1 and 0<self.risk_fraction<=.05):raise ValueError('Parámetros de riesgo no válidos')
        if not(0<self.daily_loss_limit<1 and 0<self.total_drawdown_limit<1):raise ValueError('Límites no válidos')


def prepare(gold:pd.DataFrame, dxy:pd.DataFrame, cfg:Config, cutoff=None):
    def clean(src, required):
        if src is None or src.empty: raise ValueError('Histórico vacío')
        out=src.copy(); out.columns=[str(c).lower().strip() for c in out.columns]
        if not set(required).issubset(out.columns):raise ValueError(f'Columnas requeridas: {required}')
        if not isinstance(out.index,pd.DatetimeIndex) or out.index.tz is None:raise ValueError('Se necesitan fechas con zona horaria')
        out.index=out.index.tz_convert('UTC');out=out.sort_index()
        if out.index.has_duplicates:raise ValueError('Hay velas duplicadas; corrige el origen de datos')
        out=out[list(required)].apply(pd.to_numeric,errors='coerce').dropna()
        out=out.loc[(out>0).all(axis=1)]
        if 'high' in out:
            valid=(out.low<=out[['open','close']].min(axis=1))&(out.high>=out[['open','close']].max(axis=1))
            out=out.loc[valid]
        if cutoff is not None:
            c=pd.Timestamp(cutoff)
            if c.tz is None:raise ValueError('cutoff debe incluir zona UTC')
            c=c.tz_convert('UTC')
            out=out.loc[out.index+pd.Timedelta(minutes=cfg.minutes)<=c-pd.Timedelta(seconds=5)]
        return out
    g=clean(gold,('open','high','low','close'))
    d=clean(dxy,('open','close'))
    j=g.add_prefix('gold_').join(d.add_prefix('dxy_'),how='inner')
    if len(j)<500:raise ValueError(f'Solo {len(j)} velas conjuntas: mínimo 500')
    step=pd.Timedelta(minutes=cfg.minutes)
    contiguous=j.index.to_series().diff().eq(step)
    j['gold_ret']=np.log(j.gold_close/j.gold_close.shift(1)).where(contiguous)
    j['dxy_ret']=np.log(j.dxy_close/j.dxy_close.shift(1)).where(contiguous)
    # segment es un identificador entero; ninguna predicción/simulación cruza huecos
    j['segment']=(~contiguous).cumsum().astype(int)
    if int(contiguous.sum())<int(len(j)*.7):raise ValueError('Demasiados huecos de tiempo')
    q={'velas_oro':len(g),'velas_dxy':len(d),'velas_coincidentes':len(j),
       'transiciones_consecutivas':int(contiguous.sum()),
       'inicio_utc':j.index[0].isoformat(),'fin_utc':j.index[-1].isoformat(),
       'intervalo_min':cfg.minutes,'retornos_esperados':len(j)-int(contiguous.sum()),
       'descartadas_oro':len(g)-len(j),'descartadas_dxy':len(d)-len(j)}
    return j,q


def boundaries(j,cfg):
    n=len(j); t=int(n*cfg.train_fraction);v=int(n*(cfg.train_fraction+cfg.validation_fraction))
    if t<250 or v-t<100 or n-v<100:raise ValueError('División 60/20/20 insuficiente')
    return {'train':(0,t),'valid':(t,v),'test':(v,n)}, {'train_hasta_exclusivo':j.index[t].isoformat(),
                'valid_desde':j.index[t].isoformat(),'test_desde':j.index[v].isoformat(),
                'train_n':t,'valid_n':v-t,'test_n':n-v}


def pairs(j,part,cause,effect,horizon,cfg):
    """r(causa) de cierre t, frente al retorno ejecutable open(entrada) -> open(salida).
    entrada = t+1+delay_bars; salida = entrada+horizon.
    Para la relación oro->DXY utilizamos también aperturas auténticas del DXY.
    """
    begin,end=part
    i=np.arange(begin,end,dtype=int)
    entry=i+1+cfg.delay_bars
    exit_=entry+horizon
    inside=exit_<end
    i=i[inside];entry=entry[inside];exit_=exit_[inside]
    if not len(i):return pd.DataFrame(columns=['x','y','utc','segment'])
    seg=j['segment'].to_numpy()
    valid=(seg[i]==seg[entry])&(seg[i]==seg[exit_])&(i>0)
    x=j[cause+'_ret'].to_numpy()[i]
    op=j[effect+'_open'].to_numpy()
    y=np.log(op[exit_]/op[entry])
    valid &= np.isfinite(x)&np.isfinite(y)
    return pd.DataFrame({'x':x[valid],'y':y[valid],'utc':j.index[i[valid]],'segment':seg[i[valid]]})


def pearson(a,b):
    if len(a)<3 or np.std(a)<1e-12 or np.std(b)<1e-12:return None
    return float(np.corrcoef(a,b)[0,1])


def day_bootstrap_ci(df,reps=400,seed=31):
    """Remuestrea días UTC completos; no enlaza artificialmente series discontinuas."""
    if len(df)<80:return (None,None)
    day=pd.DatetimeIndex(df['utc']).floor('D')
    groups=[np.flatnonzero(day==d) for d in day.unique()]
    if len(groups)<5:return (None,None)
    rng=np.random.default_rng(seed);cors=[]
    for _ in range(reps):
        chosen=rng.integers(0,len(groups),size=len(groups))
        ix=np.concatenate([groups[n] for n in chosen])
        r=pearson(df.x.to_numpy()[ix],df.y.to_numpy()[ix])
        if r is not None:cors.append(r)
    if len(cors)<reps*.75:return (None,None)
    return round(float(np.quantile(cors,.025)),6),round(float(np.quantile(cors,.975)),6)


def analyze_correlations(j,parts,cfg):
    records=[]
    for horizon in HORIZONS:
        for direction,cause,effect in [('DXY->ORO','dxy','gold'),('ORO->DXY','gold','dxy')]:
            p={name:pairs(j,section,cause,effect,horizon,cfg) for name,section in parts.items()}
            result={'direccion':direction,'horizonte_velas':horizon,'horizonte_minutos':horizon*cfg.minutes,
                    'demora_minutos':cfg.delay_bars*cfg.minutes}
            for name,samples in p.items():
                result[name+'_n']=len(samples)
                result[name+'_r']=pearson(samples.x.to_numpy(),samples.y.to_numpy())
                lo,hi=day_bootstrap_ci(samples,cfg.bootstrap_reps,seed=1729+horizon+ (1 if name=='train' else 2 if name=='valid' else 3))
                result[name+'_ic95_inf']=lo;result[name+'_ic95_sup']=hi
            records.append(result)
    table=pd.DataFrame(records)
    selected={}
    for direction in ('DXY->ORO','ORO->DXY'):
        options=table.loc[(table.direccion==direction)&(table.train_n>=cfg.min_pairs)&(table.train_r<=-cfg.min_abs_train_corr)]
        selected[direction]=int(options.sort_values(['train_r','horizonte_velas']).iloc[0].horizonte_velas) if not options.empty else None
    # Diagnóstico simultáneo, no entrada: sólo barras en las que los dos retornos están disponibles
    concurrent={}
    for name,(begin,end) in parts.items():
        s=j.iloc[begin:end][['gold_ret','dxy_ret']].dropna()
        concurrent[name]={'n':len(s),'r':pearson(s.gold_ret.to_numpy(),s.dxy_ret.to_numpy())}
    return table,selected,concurrent


def candidate_windows(j,part,cfg,horizon,threshold):
    """Todas las estrategias deben recibir exactamente las mismas ventanas de señales."""
    begin,end=part;seg=j.segment.to_numpy();delta=j.dxy_ret.to_numpy()
    ix=[];i=begin
    while i+cfg.delay_bars+1+horizon < end:
        en=i+1+cfg.delay_bars;out=en+horizon
        if (i>0 and np.isfinite(delta[i]) and abs(delta[i])>=threshold
            and seg[i]==seg[en]==seg[out]):
            ix.append((i,en,out))
            i=out+1   # no solapa ni permite usar señales mientras sigue abierta la ventana
        else:i+=1
    return ix


def execution(j,windows,strategy,cfg,horizon, section_name):
    fee=cfg.fee_bps_side/10000;slip=cfg.slippage_bps_side/10000
    eq=float(cfg.initial_equity);peak=eq;trades=[];blocked_days=set();daily_start={};worst_marked=eq
    # Se usa cantidad teórica fraccionaria de oro, SIN lotes/contratos reales ni margen.
    for ix,(i,en,out) in enumerate(windows):
        day=j.index[en].date().isoformat()
        if day not in daily_start:daily_start[day]=eq
        if eq<=cfg.initial_equity*(1-cfg.total_drawdown_limit) or eq<=peak*(1-cfg.total_drawdown_limit):
            break
        if day in blocked_days or eq < daily_start[day]*(1-cfg.daily_loss_limit):
            blocked_days.add(day);continue
        rd=float(j.dxy_ret.iloc[i]);rg=float(j.gold_ret.iloc[i])
        if strategy=='dxy_inverso': side=-int(np.sign(rd))
        elif strategy=='momentum_oro':side=int(np.sign(rg))
        elif strategy=='solo_largo':side=1
        else:raise ValueError('Estrategia desconocida')
        if side==0:continue
        raw_entry=float(j.gold_open.iloc[en]);entry=raw_entry*(1+side*slip)
        stop=raw_entry*(1-side*cfg.stop_pct)
        target=raw_entry*(1+side*cfg.target_pct)
        # Riesgo incluye stop y coste de ida/vuelta; se limita nominal a <=25% capital.
        max_nominal=eq*cfg.max_notional_fraction
        worst_per_unit=abs(entry-stop*(1-side*slip))+fee*(entry+stop*(1-side*slip))
        qty=min(max_nominal/entry,eq*cfg.risk_fraction/max(worst_per_unit,1e-9))
        if qty<=0:continue
        exit_raw=float(j.gold_open.iloc[out]);exit_idx=out;reason='HORIZONTE'
        worst_equity=eq
        for p in range(en,out):
            bar=j.iloc[p]
            o=float(bar.gold_open);hi=float(bar.gold_high);lo=float(bar.gold_low)
            adverse=lo if side==1 else hi
            adverse_fill=adverse*(1-side*slip)
            mark=eq+qty*side*(adverse_fill-entry)-qty*fee*(entry+adverse_fill)
            worst_equity=min(worst_equity,mark)
            # Gaps: si al abrir ya se atravesó el stop/objetivo, ejecuta al precio abierto.
            hit_stop=(lo<=stop) if side>0 else (hi>=stop)
            hit_target=(hi>=target) if side>0 else (lo<=target)
            if hit_stop:
                exit_raw=o if ((o<=stop) if side>0 else (o>=stop)) else stop
                exit_idx=p;reason='STOP' if not hit_target else 'STOP_PRIORITARIO_AMBOS'
                break
            if hit_target:
                exit_raw=o if ((o>=target) if side>0 else (o<=target)) else target
                exit_idx=p;reason='OBJETIVO'
                break
        exit_fill=exit_raw*(1-side*slip)
        gross=qty*side*(exit_fill-entry)
        commission=qty*fee*(entry+exit_fill)
        net=gross-commission
        before=eq;eq=max(0,eq+net);peak=max(eq,peak);worst_marked=min(worst_marked,worst_equity)
        if eq < daily_start[day]*(1-cfg.daily_loss_limit):blocked_days.add(day)
        trades.append({'segmento':section_name,'estrategia':strategy,
                       'vela_senal_inicio_utc':j.index[i].isoformat(),
                       'senal_disponible_utc':(j.index[i]+pd.Timedelta(minutes=cfg.minutes)).isoformat(),
                       'entrada_utc':j.index[en].isoformat(),'salida_utc':j.index[exit_idx].isoformat(),
                       'direccion':'COMPRA' if side>0 else 'VENTA',
                       'dxy_retorno_senal_pct':(math.exp(rd)-1)*100,
                       'oro_retorno_senal_pct':(math.exp(rg)-1)*100,
                       'apertura_original':raw_entry,'entrada_ejecutada':entry,
                       'salida_original':exit_raw,'salida_ejecutada':exit_fill,
                       'stop':stop,'objetivo':target,'cantidad_teorica':qty,
                       'nominal_entrada_usd':qty*entry,'nominal_pct_capital':100*qty*entry/before,
                       'ganancia_bruta_usd':gross,'comisiones_usd':commission,
                       'ganancia_neta_usd':net,'saldo_previo_usd':before,'saldo_final_usd':eq,
                       'salida_por':reason,'horizonte_maximo_min':horizon*cfg.minutes})
    gains=np.array([r['ganancia_neta_usd'] for r in trades]);balance=np.array([cfg.initial_equity]+[t['saldo_final_usd'] for t in trades])
    peak_curve=np.maximum.accumulate(balance);dd=float(np.min(balance/peak_curve-1)*100)
    wins=gains[gains>0];losses=gains[gains<0]
    metrics={'operaciones':len(trades),'ganadoras':len(wins),'tasa_acierto_pct':100*len(wins)/len(trades) if trades else None,
             'capital_inicial_usd':cfg.initial_equity,'capital_final_usd':eq,
             'rentabilidad_pct':100*(eq/cfg.initial_equity-1),
             'drawdown_cerradas_pct':dd,
             'peor_equidad_intraposicion_aproximada_usd':worst_marked,
             'factor_beneficio':float(wins.sum()/-losses.sum()) if len(losses) else None,
             'operaciones_por_stop':sum(str(t['salida_por']).startswith('STOP') for t in trades),
             'operaciones_por_objetivo':sum(t['salida_por']=='OBJETIVO' for t in trades),
             'dias_bloqueados':len(blocked_days)}
    return metrics,trades


def simulate_block(j,part,cfg,horizon,threshold,label):
    win=candidate_windows(j,part,cfg,horizon,threshold)
    metrics={};rows=[]
    for strategy in ('dxy_inverso','momentum_oro','solo_largo'):
        m,t=execution(j,win,strategy,cfg,horizon,label)
        metrics[strategy]=m;rows.extend(t)
    return {'ventanas_identicas':len(win),'referencias':metrics},pd.DataFrame(rows)


def run(gold,dxy,cfg=Config(),*,cutoff=None,source='CSV usuario sin verificación',symbols=('GC=F','DX-Y.NYB'),already_seen=True):
    j,quality=prepare(gold,dxy,cfg,cutoff=cutoff)
    parts,split=boundaries(j,cfg)
    correlations,selected,concurrent=analyze_correlations(j,parts,cfg)
    selection=selected['DXY->ORO']
    threshold=float(j.dxy_ret.iloc[parts['train'][0]:parts['train'][1]].dropna().abs().quantile(cfg.threshold_quantile))
    val_info=None;val_ops=pd.DataFrame();test_info=None;test_ops=pd.DataFrame();decision_reasons=[]
    if selection is None:
        decision_reasons.append('Entrenamiento: no hay relación inversa suficiente para seleccionar horizonte')
    else:
        row=correlations.loc[(correlations.direccion=='DXY->ORO')&(correlations.horizonte_velas==selection)].iloc[0]
        val_info,val_ops=simulate_block(j,parts['valid'],cfg,selection,threshold,'validacion')
        dx=val_info['referencias']['dxy_inverso'];base=val_info['referencias']['solo_largo']
        if pd.isna(row.valid_r) or row.valid_r > -cfg.min_abs_validation_corr:
            decision_reasons.append('Validación: correlación negativa demasiado débil o de signo contrario')
        if pd.isna(row.valid_ic95_sup) or row.valid_ic95_sup>=0:
            decision_reasons.append('Validación: el intervalo exploratorio incluye cero')
        if dx['operaciones']<cfg.min_validation_trades:
            decision_reasons.append('Validación: insuficientes operaciones independientes')
        if dx['rentabilidad_pct']<=0:
            decision_reasons.append('Validación: rentabilidad neta no positiva')
        if dx['rentabilidad_pct']<=base['rentabilidad_pct']:
            decision_reasons.append('Validación: no supera referencia de compra en mismas ventanas')
        # El test final se calcula SOLO para valorar una política fijada con train+valid.
        # Si no supera las puertas, no se autoriza siquiera una operación de papel.
        if not decision_reasons:
            test_info,test_ops=simulate_block(j,parts['test'],cfg,selection,threshold,'prueba_politica')
    allowed=not decision_reasons
    test_corr=correlations.loc[(correlations.direccion=='DXY->ORO')&(correlations.horizonte_velas==selection)].iloc[0].test_r if selection is not None else None
    report={'version':'0.4','tipo':'INVESTIGACION_PAPER_SIN_ORDENES',
            'fuente':source,'simbolos':{'oro':symbols[0],'dxy':symbols[1]},
            'muestra_previamente_inspeccionada':already_seen,
            'nota_independencia':('Estos históricos SE SOLAPAN con el período examinado en v0.3; la prueba es retrospectiva y NO constituye una nueva validación independiente.' if already_seen else 'No se detectó solapamiento con el período v0.3, pero hay que verificar que no se utilizaron estas fechas para diseñar o ajustar reglas.'),
            'configuracion':asdict(cfg),'calidad':quality,'division':split,
            'hipotesis':{'medida':'Correlación entre retorno de CIERRE de causa en t y retorno de APERTURA desde entrada retrasada hasta salida: open(t+1+demora) -> open(t+1+demora+horizonte).',
                        'horizontes_minutos':[x*cfg.minutes for x in HORIZONS],
                        'demora_operativa_minutos':cfg.delay_bars*cfg.minutes,
                        'seleccion_solo_entrenamiento':selected,
                        'correlacion_simultanea':concurrent,
                        'correlacion_prueba_hipotesis_elegida':float(test_corr) if pd.notna(test_corr) else None},
            'politica':{'autoriza_operar_en_papel':allowed,
                       'estado':'PAPER_PERMITIDO_POR_VALIDACION_NO_CERTIFICA_RENTABILIDAD' if allowed else 'NO_OPERAR',
                       'motivos_bloqueo':decision_reasons,
                       'umbral_retorno_abs_dxy_solo_train':threshold,
                       'validacion':val_info,
                       'prueba_independiente_de_esta_configuracion':test_info,
                       'atencion':'Sin órdenes reales, lotes/fracciones teóricas, sin margen, spread ni fondeo real. Stop/take aproximados con OHLC; stop antes que objetivo si ambos se tocan. La prueba puede no ser verdaderamente nueva si estos datos ya se observaron.'},
            'avisos':['La correlación NO demuestra causalidad ni garantiza anticipación en directo.',
                     'GC=F son futuros de oro, distintos de XAU/USD spot; DXY tiene múltiples referencias.',
                     'El proveedor gratuito puede retrasar las velas; el simulador utiliza velas cerradas con demora artificial.',
                     'El drawdown principal se calcula al cerrar operaciones, no con mark-to-market continuo.',
                     'Nunca rebajar costes solo para conseguir beneficios.']}
    return report,correlations,val_ops,test_ops
