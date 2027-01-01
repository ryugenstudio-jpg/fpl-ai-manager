"""Time-ordered local ML; no future match statistics or current-season aggregate in features."""
from datetime import datetime, timezone, timedelta
from collections import defaultdict
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from threadpoolctl import threadpool_limits

FEATURES=['position','home','n_prior','pts3','pts5','pts10','min3','min5','min10','start5','xgi5']
HOUR_BUFFER=3
MIN_ROWS=90

def date(s):
    try:
        x=pd.Timestamp(s)
        if pd.isna(x): return None
        return x.tz_localize('UTC') if x.tzinfo is None else x.tz_convert('UTC')
    except (ValueError,TypeError,OverflowError): return None

def as_float(v,default=0):
    try:
        x=float(v)
        return x if np.isfinite(x) else default
    except (ValueError,TypeError): return default

def completed_events(bootstrap):
    return {int(e['id']):date(e.get('deadline_time')) for e in bootstrap.get('events',[]) if e.get('finished') and date(e.get('deadline_time')) is not None}

def choose_sample(players,n=24,priority=()):
    """Deterministic position-stratified sample of current roster; no ranking by form."""
    rng=np.random.default_rng(160)
    ids=set(int(x) for x in players.id)
    out=list(dict.fromkeys(int(x) for x in priority if int(x) in ids))[:n]
    groups=[list(rng.permutation(players.loc[players.pos==k,'id'].astype(int))) for k in ['GK','DEF','MID','FWD']]
    positions=[0]*len(groups)
    while len(out)<min(n,len(ids)):
        before=len(out)
        for j,group in enumerate(groups):
            while positions[j]<len(group):
                pid=int(group[positions[j]]); positions[j]+=1
                if pid not in out: out.append(pid); break
            if len(out)>=n: break
        if len(out)==before: break
    return out

def normalize_history(raw,finished,asof):
    """Only completed GW records with recorded kickoff and nominal end before snapshot."""
    out=[]; seen=set()
    for r in raw:
        try: gw=int(r['round'])
        except (KeyError,ValueError,TypeError): continue
        kick=date(r.get('kickoff_time'))
        if gw not in finished or kick is None or kick+pd.Timedelta(hours=HOUR_BUFFER)>asof: continue
        fixture=r.get('fixture',str(kick))
        if fixture in seen: continue
        seen.add(fixture)
        if r.get('total_points') is None or r.get('minutes') is None: continue
        out.append(dict(gw=gw,kick=kick,end=kick+pd.Timedelta(hours=HOUR_BUFFER),
                        points=as_float(r['total_points']),minutes=as_float(r['minutes']),
                        home=int(bool(r.get('was_home',False))),
                        xgi=as_float(r.get('expected_goals'))+as_float(r.get('expected_assists'))))
    return sorted(out,key=lambda r:(r['gw'],r['kick']))

def features(history,gw,deadline,pos,home):
    # A Double GW uses the same pre-deadline history for both fixtures.
    prior=[r for r in history if r['gw']<gw and r['end']<=deadline]
    if not prior: return None
    weeks=sorted({r['gw'] for r in prior})
    def window(k): return [r for r in prior if r['gw'] in weeks[-k:]]
    def avg(rows,key): return float(np.mean([r[key] for r in rows]))
    w3,w5,w10=window(3),window(5),window(10)
    return {'position':int(pos),'home':int(home),'n_prior':len(prior),
            'pts3':avg(w3,'points'),'pts5':avg(w5,'points'),'pts10':avg(w10,'points'),
            'min3':avg(w3,'minutes'),'min5':avg(w5,'minutes'),'min10':avg(w10,'minutes'),
            'start5':float(np.mean([r['minutes']>=60 for r in w5])), 'xgi5':avg(w5,'xgi')}

def dataset(bootstrap,histories,asof):
    finished=completed_events(bootstrap); asof=date(asof)
    if asof is None: raise ValueError('Waktu snapshot tidak valid.')
    meta={int(e['id']):int(e['element_type']) for e in bootstrap.get('elements',[]) if e.get('element_type') in (1,2,3,4)}
    rows=[]; normalized={}
    for pid,raw in histories.items():
        pid=int(pid)
        if pid not in meta: continue
        seq=normalize_history(raw,finished,asof); normalized[pid]=seq
        for r in seq:
            f=features(seq,r['gw'],finished[r['gw']],meta[pid],r['home'])
            if f is None or f['n_prior']<3: continue
            rows.append(dict(pid=pid,gw=r['gw'],deadline=finished[r['gw']],target_end=r['end'],target=r['points'],**f))
    return pd.DataFrame(rows),normalized

def _estimator():
    return HistGradientBoostingRegressor(max_iter=100,learning_rate=.07,max_leaf_nodes=15,min_samples_leaf=12,l2_regularization=1.0,random_state=16,early_stopping=False)

def _metrics(y,forecast):
    return {'MAE':float(mean_absolute_error(y,forecast)),'RMSE':float(np.sqrt(mean_squared_error(y,forecast)))}

def train(bootstrap,histories,asof):
    df,normalized=dataset(bootstrap,histories,asof)
    if len(df)<MIN_ROWS or df.pid.nunique()<8 or df.gw.nunique()<6:
        raise ValueError('Data belum cukup. Perlu minimal 90 baris, 8 pemain dan 6 GW berfitur. Tambah sampel atau tunggu pertandingan.')
    weeks=sorted(df.gw.unique()); n=len(weeks); vi=max(2,int(n*.6)); ti=max(vi+1,int(n*.8)); ti=min(ti,n-1)
    v_start,t_start=weeks[vi],weeks[ti]
    v_cut=df.loc[df.gw==v_start,'deadline'].min(); t_cut=df.loc[df.gw==t_start,'deadline'].min()
    # Purge labels from postponed matches not yet played by split deadline.
    tr=df[(df.gw<v_start)&(df.target_end<=v_cut)]
    va=df[(df.gw>=v_start)&(df.gw<t_start)&(df.target_end<=t_cut)]
    te=df[df.gw>=t_start]
    if min(len(tr),len(va),len(te))<10 or len(tr)<40:
        raise ValueError('Split waktu terlalu kecil setelah menyaring pertandingan tertunda.')
    with threadpool_limits(limits=2):
        model=_estimator().fit(tr[FEATURES],tr.target)
        val_pred=model.predict(va[FEATURES]); val=_metrics(va.target,val_pred); vb=_metrics(va.target,va.pts5)
        # Fit again only with labels known before first test deadline.
        pretest=df[(df.gw<t_start)&(df.target_end<=t_cut)]
        test_model=_estimator().fit(pretest[FEATURES],pretest.target)
        tp=test_model.predict(te[FEATURES]); test=_metrics(te.target,tp); tb=_metrics(te.target,te.pts5)
        final=_estimator().fit(df[FEATURES],df.target)
    # Conservative acceptance: both blocks beat lag baseline. Test is a final acceptance
    # gate, NOT an untouched estimate after selecting the deploy decision.
    accepted=val['MAE']<vb['MAE'] and test['MAE']<tb['MAE']
    result=pd.DataFrame([
        {'Bagian':'Validasi','GW':f'{v_start}–{weeks[ti-1]}','Baris':len(va),'MAE ML':val['MAE'],'MAE baseline':vb['MAE'],'RMSE ML':val['RMSE'],'RMSE baseline':vb['RMSE']},
        {'Bagian':'Uji akhir','GW':f'{t_start}–{weeks[-1]}','Baris':len(te),'MAE ML':test['MAE'],'MAE baseline':tb['MAE'],'RMSE ML':test['RMSE'],'RMSE baseline':tb['RMSE']}])
    detail=te[['pid','gw','target']].copy(); detail['ML']=tp; detail['Baseline']=te.pts5.to_numpy(); detail['Galat ML']=(detail.target-detail.ML).abs()
    return {'model':final,'accepted':accepted,'metrics':result,'test_rows':detail,'normalized':normalized,'rows':len(df),'players':df.pid.nunique(),'train_gw':f'{weeks[0]}–{weeks[vi-1]}','asof':str(asof)}

def enhance(p,fx,gws,bootstrap,bundle,use_ml=True):
    """Apply accepted model only to covered players; risk indicators remain descriptive."""
    p=p.copy(); p['model']='Heuristik'; p['risk_index']=np.nan; p['recent_minutes']=np.nan
    p['start_rate']=np.nan; p['pts3']=np.nan; p['pts5']=np.nan; p['pts10']=np.nan
    for g in gws: p[f'heur{g}']=p[f'gw{g}']
    if not gws: return p
    deadlines={int(e['id']):date(e.get('deadline_time')) for e in bootstrap.get('events',[])}
    deadline=deadlines.get(gws[0])
    if deadline is None: return p
    hist=bundle.get('normalized',{}) if bundle else {}
    active=bool(use_ml and bundle and bundle.get('accepted'))
    predict=[]; refs=[]
    for i,r in p.iterrows():
        pid=int(r.id); seq=hist.get(pid,[]); f=features(seq,gws[0],deadline,r.element_type,False)
        avail=float(r.availability)
        # Descriptive risk score (not calibrated probability); unknown minutes retained as NaN.
        if f is not None:
            p.loc[i,['recent_minutes','start_rate','pts3','pts5','pts10']]=[f['min5'],f['start5'],f['pts3'],f['pts5'],f['pts10']]
            risk=100*(.65*(1-avail)+.35*(1-f['start5']))
            if avail<.75: label='Risiko absen (FPL)'
            elif f['n_prior']<5: label='Sampel riwayat kecil'
            elif f['start5']<.6: label='Menit/rotasi tidak pasti'
            else: label='Risiko relatif rendah'
        else:
            risk=np.nan
            label='Risiko absen (FPL)' if avail<.75 else 'Riwayat belum tersedia'
        p.at[i,'risk_index']=round(risk,1); p.at[i,'risk']=label
        if not active or f is None or f['n_prior']<3 or not r.eligible: continue
        p.at[i,'model']='ML (disesuaikan)'
        for k,g in enumerate(gws):
            p.at[i,f'gw{g}']=0.0
            current=fx[(fx.team==r.team)&(fx.gw==g)]
            for ff in current.itertuples():
                data=dict(f,home=int(ff.home))
                later=avail if k==0 else avail+(1-avail)*min(.6,k*.15)
                # Both adjustments are explicit forecast assumptions, not validated by ML backtest.
                factor=later*float(np.clip(1+(3-ff.fdr)*.10,.65,1.35))
                predict.append(data); refs.append((i,g,factor))
    if predict:
        with threadpool_limits(limits=2):
            y=bundle['model'].predict(pd.DataFrame(predict)[FEATURES])
        for (i,g,factor),v in zip(refs,y): p.at[i,f'gw{g}']+=max(0,float(v))*factor
    for g in gws: p[f'gw{g}']=p[f'gw{g}'].round(2)
    p['next']=p[f'gw{gws[0]}']; p['total']=p[[f'gw{g}' for g in gws]].sum(axis=1).round(2)
    p['value']=(p['next']/(p.cost.clip(lower=1)/10)).round(2)
    return p

def demo_histories(bootstrap,ids,asof):
    """Deterministic fictitious histories, intentionally separate from live snapshots."""
    t=date(asof); b=dict(bootstrap); past=[]
    for gw in range(1,18):
        dl=t-pd.Timedelta(days=(18-gw)*7)
        past.append({'id':gw,'deadline_time':dl.isoformat(),'finished':True})
    b['events']=past+list(bootstrap.get('events',[])); histories={}
    rng=np.random.default_rng(160)
    for pid in ids:
        pos=next(e['element_type'] for e in b['elements'] if e['id']==pid)
        skill=(pid%9)/2; form=0; seq=[]
        for e in past:
            gw=e['id']; form=.7*form+rng.normal(0,.9)
            home=(pid+gw)%2==0; minutes=90 if rng.random()>(pid%5)*.055 else int(rng.integers(0,45))
            pts=0 if minutes==0 else max(-2,round(1.2+skill+form+.4*home+rng.normal(0,1.3)))
            seq.append({'round':gw,'fixture':gw*1000+pid,'kickoff_time':(date(e['deadline_time'])+pd.Timedelta(hours=2)).isoformat(),'was_home':home,'minutes':minutes,'total_points':pts,'expected_goals':max(0,skill*.06+rng.normal(.08,.07)),'expected_assists':max(0,skill*.025+rng.normal(.04,.04))})
        histories[pid]=seq
    return b,histories
