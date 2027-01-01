"""Constrained scenario search. Beam transfer planner and non-overlapping chip calendar."""
from dataclasses import dataclass
from collections import Counter
from itertools import product
import numpy as np
import pandas as pd
from engine import valid_squad, fast_score, lineup, optimize, SIZE

@dataclass
class State:
    ids: tuple
    bank: int
    free: int
    sales: dict
    net: float=0.
    rows: tuple=()

def multi_transfer(s,p,gws,bank,sell,free=1,max_swaps=1,beam_width=5,hit=4,cap=5):
    """Search over repeat weekly decisions, including hold; prices static, narrow beam."""
    if not valid_squad(s): raise ValueError('Squad awal tidak valid.')
    if not gws or max_swaps not in (1,2) or not 0<=free<=cap or bank<0: raise ValueError('Parameter transfer tidak valid.')
    rec={int(r['id']):r for r in p.to_dict('records')}; orig=tuple(sorted(map(int,s.id)))
    sales={i:int(sell.get(i,rec[i]['cost'])) for i in orig}
    if any(x<0 for x in sales.values()): raise ValueError('Harga jual tidak valid.')
    def xi(ids,g):
        key=(ids,g)
        if key not in cache: cache[key]=fast_score([rec[i] for i in ids],f'gw{g}')
        return cache[key]
    def future(ids,gs): return sum(xi(ids,g) for g in gs)
    cache={}; states=[State(orig,int(bank),int(free),sales)]
    hold_rows=[]; hold_free=free; baseline=0.
    for idx,g in enumerate(gws):
        remaining=gws[idx:]; shortlist={}
        for pos in SIZE:
            x=p[(p.pos==pos)&p.eligible].copy()
            x['r']=x[[f'gw{q}' for q in remaining]].sum(axis=1)
            # Keep high forecast and affordable candidates (including cheaper options).
            shortlist[pos]=list(dict.fromkeys(x.nlargest(7,'r').id.astype(int).tolist()+x.sort_values(['cost','r'],ascending=[True,False]).head(3).id.astype(int).tolist()+x.assign(v=x.r/x.cost.clip(lower=1)).nlargest(4,'v').id.astype(int).tolist()))
        def swaps(ids,cash,sale,seen=()):
            own=set(ids); clubs=Counter(rec[i]['team'] for i in ids)
            for old in ids:
                if old in seen: continue
                ro=rec[old]
                for new in shortlist[ro['pos']]:
                    if new in own or new in seen: continue
                    rn=rec[new]; new_cash=cash+sale[old]-int(rn['cost'])
                    if new_cash<0 or clubs[rn['team']]-(ro['team']==rn['team'])>=3: continue
                    new_ids=tuple(sorted((own-{old})|{new})); new_sales=dict(sale); new_sales.pop(old); new_sales[new]=int(rn['cost'])
                    yield new_ids,new_cash,new_sales,((old,new),)
        expanded=[]
        for st in states:
            choices=[(st.ids,st.bank,st.sales,())]
            singles=list(swaps(st.ids,st.bank,st.sales))
            # Top few partial first actions for pair search.
            singles.sort(key=lambda x:future(x[0],remaining)-hit*max(0,1-st.free),reverse=True)
            top_singles=singles[:max(5,beam_width)]
            choices+=top_singles
            if max_swaps==2:
                for ids,cash,sales1,moves in top_singles[:3]:
                    second=list(swaps(ids,cash,sales1,tuple(j for pair in moves for j in pair)))
                    second.sort(key=lambda x:future(x[0],remaining)-hit*max(0,2-st.free),reverse=True)
                    for ids2,cash2,sales2,m2 in second[:3]: choices.append((ids2,cash2,sales2,moves+m2))
            for ids,cash,sale,moves in choices:
                n=len(moves); fee=hit*max(0,n-st.free); next_free=min(cap,max(0,st.free-n)+1)
                points=xi(ids,g); net=st.net+points-fee
                row={'GW':g,'Transfer':'; '.join(f"{rec[a]['name']} → {rec[b]['name']}" for a,b in moves) or 'Simpan transfer','Jumlah transfer':n,'FT awal':st.free,'FT berikutnya':next_free,'Hit':fee,'Bank (£m)':cash/10,'XI + captain':round(points,2),'Neto':round(points-fee,2)}
                expanded.append(State(ids,cash,next_free,sale,net,st.rows+(row,)))
        # Distinct squad/financial state; beam score uses lookahead assuming hold.
        unique={}
        for st in expanded:
            key=(st.ids,st.bank,st.free,tuple(sorted(st.sales.items())))
            if key not in unique or unique[key].net<st.net: unique[key]=st
        states=sorted(unique.values(),key=lambda st:st.net+future(st.ids,gws[idx+1:]),reverse=True)[:beam_width]
        hp=xi(orig,g); baseline+=hp
        hold_rows.append({'GW':g,'Transfer':'Simpan transfer','Jumlah transfer':0,'FT awal':hold_free,'FT berikutnya':min(cap,hold_free+1),'Hit':0,'Bank (£m)':bank/10,'XI + captain':round(hp,2),'Neto':round(hp,2)})
        hold_free=min(cap,hold_free+1)
    best=max(states,key=lambda st:st.net)
    if best.net<baseline: best=State(orig,bank,hold_free,sales,baseline,tuple(hold_rows))
    final=p[p.id.isin(best.ids)]
    if not valid_squad(final): raise RuntimeError('Pencarian menghasilkan squad tidak valid.')
    table=pd.DataFrame(best.rows)
    table['Kumulatif neto']=table.Neto.cumsum().round(2)
    return {'schedule':table,'baseline':round(baseline,2),'score':round(best.net,2),'gain':round(best.net-baseline,2),'final_ids':list(best.ids)}

CHIPS=['Triple Captain','Bench Boost','Free Hit','Wildcard']

def calendar(s,p,gws,chips,budget,expiry=None,time_limit=3):
    """Optimize mutually exclusive chip assignments over candidate squads.
    FH temporary, WC persistent. No ordinary transfers in this scenario."""
    if not valid_squad(s) or not gws or budget<0: raise ValueError('Parameter kalender tidak valid.')
    chips=list(dict.fromkeys(chips)); expiry=expiry or {}
    if any(c not in CHIPS for c in chips): raise ValueError('Chip tidak dikenal.')
    def allowed(c,g): return g<=expiry.get(c,gws[-1])
    def lk(sq,g): return lineup(sq,f'gw{g}')
    basic={g:lk(s,g) for g in gws}; base=sum(v['score'] for v in basic.values())
    fh={}; wc={}; failures=[]
    for i,g in enumerate(gws):
        if 'Free Hit' in chips and allowed('Free Hit',g):
            try:
                sq,msg=optimize(p,budget,f'gw{g}',0,time_limit); fh[g]=(lk(sq,g)['score'],msg,list(map(int,sq.id)))
            except (ValueError,RuntimeError) as e: failures.append(f'FH GW{g}: {e}')
        if 'Wildcard' in chips and allowed('Wildcard',g):
            pool=p.copy(); pool['wc_total']=pool[[f'gw{q}' for q in gws[i:]]].sum(axis=1)
            try:
                sq,msg=optimize(pool,budget,'wc_total',.15,time_limit); wc[g]=({q:lk(sq,q) for q in gws[i:]},msg,list(map(int,sq.id)))
            except (ValueError,RuntimeError) as e: failures.append(f'WC GW{g}: {e}')
    best=None
    # At most one candidate per WC week, plus no WC. Then enumerate all other chip dates.
    for wcgw in [None]+list(wc):
        active={g:(wc[wcgw][0][g] if wcgw is not None and g>=wcgw else basic[g]) for g in gws}
        ordinary=sum(v['score'] for v in active.values())
        other=[c for c in chips if c!='Wildcard']
        slots=[[None]+[g for g in gws if g!=wcgw and allowed(c,g) and (c!='Free Hit' or g in fh)] for c in other]
        for combo in product(*slots):
            used=[g for g in combo if g is not None]
            if len(set(used))!=len(used): continue
            score=ordinary
            gains={}
            for c,g in zip(other,combo):
                if g is None: continue
                l=active[g]
                gain=l['tc_extra'] if c=='Triple Captain' else l['bench_points'] if c=='Bench Boost' else fh[g][0]-l['score']
                score+=gain; gains[g]=(c,gain)
            if best is None or score>best[0]+1e-8: best=(score,wcgw,active,gains)
    score,wcgw,active,gains=best
    rows=[]
    for g in gws:
        l=active[g]; selection,bonus=gains.get(g,('Wildcard' if g==wcgw else '—',0.))
        wc_delta=l['score']-basic[g]['score']
        rows.append({'GW':g,'Chip':selection,'Poin dasar':basic[g]['score'],'XI + captain skenario':l['score'],'Tambahan TC/BB/FH':round(bonus,2),'Efek WC vs awal':round(wc_delta,2),'Total skenario':round(l['score']+bonus,2)})
    notes=['Satu kali per chip dalam horizon; tidak ada transfer biasa, harga dan budget tetap. FH sementara, WC berlaku sampai akhir horizon.']
    for g,(v,msg,ids) in fh.items():
        if 'batas waktu' in msg: notes.append(f'FH GW{g}: solusi solver belum terbukti optimal.')
    for g,(v,msg,ids) in wc.items():
        if 'batas waktu' in msg: notes.append(f'WC GW{g}: solusi solver belum terbukti optimal.')
    chip_squads={}
    if wcgw is not None: chip_squads[f'Wildcard GW {wcgw}']=wc[wcgw][2]
    for g,(c,_) in gains.items():
        if c=='Free Hit': chip_squads[f'Free Hit GW {g}']=fh[g][2]
    return {'schedule':pd.DataFrame(rows),'baseline':round(base,2),'score':round(score,2),'gain':round(score-base,2),'failures':failures,'notes':notes,'chip_squads':chip_squads}
