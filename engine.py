"""Transparent projections, fixture planning and squad optimization."""
from datetime import datetime, timezone
from itertools import product
from collections import Counter
import numpy as np
import pandas as pd
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix

POS = {1:'GK',2:'DEF',3:'MID',4:'FWD'}
SIZE = {'GK':2,'DEF':5,'MID':5,'FWD':3}
FORMATION = [(d,10-d-f,f) for d in range(3,6) for f in range(1,4) if 2<=10-d-f<=5]

def parse_date(s):
    try: return datetime.fromisoformat(str(s).replace('Z','+00:00'))
    except (ValueError,TypeError): return None

def next_event(bootstrap, fixtures, now=None):
    now=now or datetime.now(timezone.utc)
    events=bootstrap.get('events',[])
    future=[int(e['id']) for e in events if parse_date(e.get('deadline_time')) and parse_date(e['deadline_time'])>now and not e.get('finished')]
    if future: return min(future)
    if events: return next((int(e['id']) for e in events if e.get('is_next') and not e.get('finished') and not parse_date(e.get('deadline_time'))),None)
    return min((int(f['event']) for f in fixtures if f.get('event') and not f.get('started') and not f.get('finished')),default=None)

def project(bootstrap, fixtures, start=None, horizon=5):
    p=pd.DataFrame(bootstrap.get('elements',[])).copy()
    if p.empty: raise ValueError('Tidak ada pemain.')
    if not {'id','team','element_type','now_cost','web_name'}.issubset(p.columns): raise ValueError('Kolom pemain FPL tidak lengkap.')
    teams={int(t['id']):t.get('short_name',str(t['id'])) for t in bootstrap.get('teams',[])}
    p=p[p.element_type.isin(POS)].copy().reset_index(drop=True)
    p['pos']=p.element_type.map(POS); p['club']=p.team.map(teams).fillna('?'); p['name']=p.web_name.fillna('?')
    p['cost']=pd.to_numeric(p.now_cost,errors='coerce').fillna(0).astype(int)
    def num(c,default=0): return pd.to_numeric(p[c],errors='coerce').fillna(default) if c in p else pd.Series(default,index=p.index,dtype=float)
    for key,field in [('minutes','minutes'),('points','total_points'),('form','form'),('ppg','points_per_game'),('owned','selected_by_percent'),('goals','goals_scored'),('assists','assists'),('xg','expected_goals'),('xa','expected_assists'),('cs','clean_sheets'),('saves','saves')]: p[key]=num(field)
    p['xgi90']=(90*(p.xg+p.xa)/p.minutes.clip(lower=90)).clip(0,2.5)
    p['availability']=num('chance_of_playing_next_round',100).clip(0,100)/100
    status=p['status'].fillna('a') if 'status' in p else pd.Series('a',index=p.index)
    p['availability']=np.where(status.isin(['u','s','i']) & (p.availability==1),0,p.availability)
    p['risk']=np.where(p.availability<.75,'Risiko absen',np.where(p.minutes<180,'Menit terbatas','Normal'))
    p['eligible']=(~status.isin(['u'])) & (p.cost>0)
    # PPG is per appearance. Shrink small samples, combine recent form and season rate.
    reliability=(p.minutes/450).clip(0,1)
    prior=p.pos.map({'GK':2.5,'DEF':2.2,'MID':2.6,'FWD':2.7}).astype(float)
    rate=.55*p.ppg+.45*p['form']
    if 'form' not in p or rate.isna().all(): rate=p.ppg
    base=(reliability*rate+(1-reliability)*prior).clip(0,10)
    availability=p.availability
    p['base']=base * (.35+.65*reliability)
    start=next_event(bootstrap,fixtures) if start is None else start
    gws=list(range(start,min(39,start+horizon))) if start is not None else []
    if bootstrap.get('events'):
        known={int(e['id']) for e in bootstrap['events']}; gws=[g for g in gws if g in known]
    rows=[]
    for f in fixtures:
        if f.get('event') not in gws or f.get('finished') or f.get('started'): continue
        for side,other,home in [('h','a',True),('a','h',False)]:
            raw=f.get(f'team_{side}_difficulty')
            try: difficulty=float(raw); difficulty=difficulty if np.isfinite(difficulty) else 3
            except (ValueError,TypeError): difficulty=3
            rows.append({'team':int(f[f'team_{side}']),'gw':int(f['event']),'opponent':teams.get(int(f[f'team_{other}']),'?'),'home':home,'fdr':difficulty})
    fx=pd.DataFrame(rows,columns=['team','gw','opponent','home','fdr'])
    for k,g in enumerate(gws):
        fg=fx[fx.gw==g]; weights=fg.assign(weight=(1+(3-fg.fdr)*.10+np.where(fg.home,.05,-.05)).clip(.65,1.35)).groupby('team').weight.sum(); count=fg.groupby('team').size()
        p[f'n{g}']=p.team.map(count).fillna(0).astype(int)
        # Later weeks assume partial recovery for doubtful players; never guarantee it.
        avail=availability if k==0 else np.where(status=='u',0,availability+(1-availability)*min(.6,k*.15))
        p[f'gw{g}']=(p.base*p.team.map(weights).fillna(0)*avail).round(2)
    p['next']=p[f'gw{gws[0]}'] if gws else 0.0
    p['total']=p[[f'gw{g}' for g in gws]].sum(axis=1).round(2) if gws else 0.0
    p['value']=(p['next']/(p.cost.clip(lower=1)/10)).round(2)
    p['price']=p.cost/10
    return p,fx,gws

def valid_squad(s,budget=None):
    return len(s)==15 and s.id.nunique()==15 and s.pos.value_counts().to_dict()==SIZE and s.team.value_counts().max()<=3 and (budget is None or int(s.cost.sum())<=budget)

def lineup(s,col):
    if not valid_squad(s): raise ValueError('Squad tidak valid: diperlukan 2 GK, 5 DEF, 5 MID, 3 FWD; maksimal 3 per klub.')
    groups={k:s[s.pos==k].sort_values([col,'id'],ascending=[False,True]) for k in SIZE}
    options=[]
    for d,m,f in FORMATION:
        xi=pd.concat([groups['GK'].head(1),groups['DEF'].head(d),groups['MID'].head(m),groups['FWD'].head(f)])
        top=xi.sort_values([col,'id'],ascending=[False,True]); cap=top.iloc[0]; vice=top.iloc[1]
        score=float(xi[col].sum()+cap[col]); options.append((score,(d,m,f),xi,cap,vice))
    score,formation,xi,cap,vice=max(options,key=lambda x:x[0]); bench=s[~s.id.isin(xi.id)].copy()
    return {'score':round(score,2),'formation':'-'.join(map(str,formation)),'xi':xi,'bench':bench,'captain':cap,'vice':vice,'bench_points':round(float(bench[col].sum()),2),'tc_extra':round(float(cap[col]),2)}

def optimize(p,budget,col,bench_weight=.15,time_limit=10):
    if col not in p or p[col].max()<=0: raise ValueError('Tidak ada proyeksi positif untuk Gameweek ini.')
    pool=p[p.eligible].reset_index(drop=True); n=len(pool)
    if n<15: raise ValueError('Kandidat yang memenuhi syarat tidak cukup.')
    # s, x, c: squad/starting XI/captain, all binary. Objective matches XI+captain+weighted bench.
    score=pool[col].to_numpy(float)
    objective=-np.r_[bench_weight*score,(1-bench_weight)*score,score]
    rows=[]; lo=[]; hi=[]
    def add(indices,values,lower,upper): rows.append((indices,values)); lo.append(lower); hi.append(upper)
    add(list(range(n)),pool.cost.to_numpy(),0,budget)
    for pos,k in SIZE.items():
        ids=np.flatnonzero(pool.pos.to_numpy()==pos); add(ids,np.ones(len(ids)),k,k)
        a,b={'GK':(1,1),'DEF':(3,5),'MID':(2,5),'FWD':(1,3)}[pos]; add(ids+n,np.ones(len(ids)),a,b)
    for team in pool.team.unique():
        ids=np.flatnonzero(pool.team.to_numpy()==team); add(ids,np.ones(len(ids)),0,3)
    add(list(range(n,2*n)),np.ones(n),11,11); add(list(range(2*n,3*n)),np.ones(n),1,1)
    for i in range(n): add([i,i+n],[-1,1],-np.inf,0); add([i+n,i+2*n],[-1,1],-np.inf,0)
    mat=lil_matrix((len(rows),3*n),dtype=float)
    for i,(indices,values) in enumerate(rows): mat[i,indices]=values
    result=milp(objective,integrality=np.ones(3*n),bounds=Bounds(0,1),constraints=LinearConstraint(mat.tocsr(),lo,hi),options={'time_limit':time_limit,'mip_rel_gap':.005})
    if result.x is None: raise ValueError('Belum ditemukan squad valid dalam waktu optimasi. Coba budget lebih tinggi atau GW lain.')
    selected=pool[result.x[:n]>.5].copy()
    if not valid_squad(selected,budget): raise ValueError('Solver tidak mengembalikan squad yang valid.')
    return selected,('Solver selesai (toleransi 0,5%)' if result.success else 'Solusi valid; batas waktu tercapai, belum terbukti optimal')

def fast_score(records, col):
    groups={pos:sorted((float(r[col]) for r in records if r['pos']==pos),reverse=True) for pos in SIZE}
    return max(groups['GK'][0]+sum(groups['DEF'][:d])+sum(groups['MID'][:m])+sum(groups['FWD'][:f])+max(groups[k][0] for k in SIZE) for d,m,f in FORMATION)

def transfer_options(s,p,gws,bank,sell,free=1,hit=4,limit=15):
    """Independent single swaps, comparing starting XI + captain over chosen GWs."""
    if not valid_squad(s): raise ValueError('Squad tidak valid.')
    if not gws: return pd.DataFrame()
    owned=set(s.id); records=s.to_dict('records'); base=sum(fast_score(records,f'gw{g}') for g in gws); clubs=Counter(s.team)
    rows=[]
    for old in s.itertuples():
        proceeds=int(sell.get(int(old.id),old.cost)); budget=proceeds+bank
        pool=p[(p.pos==old.pos)&(~p.id.isin(owned))&p.eligible&(p.cost<=budget)].copy()
        pool=pool[pool.team.map(lambda t:clubs[t]-(t==old.team)<3)]
        # Preselect by horizon sum for tractable comparison; further candidates may be better.
        pool['rank']=pool[[f'gw{g}' for g in gws]].sum(axis=1); pool=pool.nlargest(12,'rank')
        for _,new in pool.iterrows():
            revised=[r for r in records if r['id']!=old.id]+[new.to_dict()]
            gain=sum(fast_score(revised,f'gw{g}') for g in gws)-base; penalty=0 if free>0 else hit
            rows.append({'Keluar':old.name,'Masuk':new['name'],'Klub':new.club,'Pos':old.pos,'Harga beli':new.cost/10,'Harga jual asumsi':proceeds/10,'Sisa bank':(budget-new.cost)/10,'Gain XI':round(gain,2),'Biaya poin':penalty,'Gain neto':round(gain-penalty,2)})
    return pd.DataFrame(rows).sort_values('Gain neto',ascending=False).head(limit) if rows else pd.DataFrame()

def chip_plan(s,gws):
    rows=[]
    for g in gws:
        l=lineup(s,f'gw{g}'); col=f'n{g}'
        rows.append({'GW':g,'Formasi':l['formation'],'XI + captain':l['score'],'Captain':l['captain']['name'],'Triple Captain +':l['tc_extra'],'Bench Boost +':l['bench_points'],'Pemain blank':int((s[col]==0).sum()),'Pemain double+':int((s[col]>1).sum())})
    return pd.DataFrame(rows)

def rolling_history(history, window=5, deadlines=None):
    """Walk-forward baseline; previous GWs only, optionally enforce known deadline."""
    h=pd.DataFrame(history)
    if h.empty or 'total_points' not in h or 'round' not in h: return pd.DataFrame()
    h=h.sort_values(['round']+(['kickoff_time'] if 'kickoff_time' in h else []),kind='stable').reset_index(drop=True)
    h['actual']=pd.to_numeric(h.total_points,errors='coerce')
    if deadlines is not None: h=h[h['round'].isin(deadlines)].copy()
    kick=pd.to_datetime(h.get('kickoff_time',pd.Series(pd.NaT,index=h.index)),utc=True,errors='coerce')
    predictions=[]
    for idx,r in h.iterrows():
        prev=h['round']<r['round']
        if deadlines is not None:
            cut=pd.to_datetime(deadlines.get(r['round']),utc=True,errors='coerce')
            prev=prev & ((kick+pd.Timedelta(hours=3))<=cut)
        vals=h.loc[prev,'actual'].dropna().tail(window)
        predictions.append(float(vals.mean()) if len(vals)>=window else np.nan)
    h['prediction']=predictions; h['error']=(h.actual-h.prediction).abs()
    return h.dropna(subset=['actual','prediction'])
