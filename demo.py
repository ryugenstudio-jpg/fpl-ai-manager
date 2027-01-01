"""Fictional data for offline testing. Never mix with real FPL data."""
from datetime import datetime, timezone, timedelta

def demo_data():
    now=datetime.now(timezone.utc)
    teams=[{'id':i,'short_name':f'T{i:02d}','name':f'Klub Demo {i}'} for i in range(1,21)]
    elements=[]; idx=0
    for t in teams:
        for pos,n in [(1,2),(2,5),(3,5),(4,3)]:
            for j in range(n):
                idx+=1
                elements.append({'id':idx,'team':t['id'],'element_type':pos,'web_name':f'Demo {idx:03d}','now_cost':40+(i:=((idx*7)%55)), 'minutes':400+(idx*23)%1000,'total_points':20+(idx*3)%75,'form':str(round(1.5+(idx*13%65)/10,1)),'points_per_game':str(round(2+(idx*17%45)/10,1)),'expected_goals':str((idx%20)/3),'expected_assists':str((idx%12)/4),'selected_by_percent':str(idx%35),'status':'a','chance_of_playing_next_round':100 if idx%11 else 50})
    fixtures=[]
    for gw in range(18,26):
        for t in range(1,11):
            opponent=11+(t+gw)%10
            if gw==21 and t==1: continue
            fixtures.append({'event':gw,'team_h':t,'team_a':opponent,'team_h_difficulty':2+(t+gw)%4,'team_a_difficulty':2+(t+gw+1)%4,'finished':False,'started':False})
        if gw==22: fixtures.append(dict(event=gw,team_h=1,team_a=11,team_h_difficulty=2,team_a_difficulty=3,finished=False,started=False))
    events=[{'id':g,'deadline_time':(now+timedelta(days=(g-18)*7+2)).isoformat(),'is_next':g==18,'finished':False} for g in range(18,26)]
    return {'elements':elements,'teams':teams,'events':events}, fixtures, now.isoformat()
