"""Read-only decision summaries built from current forecasts, no external AI."""
from engine import lineup, valid_squad, chip_plan

def candidates(p, gw, ownership=10, min_avail=.75):
    col=f'gw{gw}'
    if col not in p: return p.iloc[0:0],p.iloc[0:0]
    available=p[p.eligible & (p.availability>=min_avail) & (p[col]>0)].copy()
    top=available.sort_values([col,'value'],ascending=False).head(5)
    diff=available[available.owned<=ownership].sort_values([col,'value'],ascending=False).head(5)
    return top,diff

def decision_summary(p,s,gws,gw,ownership=10):
    top,diff=candidates(p,gw,ownership)
    if gw not in gws or s is None or not valid_squad(s):
        return {'top':top,'differentials':diff,'lineup':None,'risk':p.iloc[0:0],'chip_hints':None}
    col=f'gw{gw}'
    l=lineup(s,col)
    risk=s[(s.availability<.75)|((s.risk_index.notna())&(s.risk_index>=35))|(s[f'n{gw}']==0)].copy()
    return {'top':top,'differentials':diff,'lineup':l,'risk':risk,'chip_hints':chip_plan(s,gws)}
def plan_matches(sig,ids,gws,use_ml,ml_count,kind):
    """Last result can be summarized only for same roster and forecast context."""
    if sig is None: return False
    try:
        base=sig[0] if kind=='multi' else sig
        if tuple(sorted(ids))!=tuple(base[0]): return False
        scoped=tuple(base[1])
        match_scope=scoped==tuple(gws) if kind=='calendar' else scoped==tuple(gws[:len(scoped)])
        return match_scope and tuple(base[-2:])==(bool(use_ml),int(ml_count))
    except (TypeError,IndexError,ValueError): return False
