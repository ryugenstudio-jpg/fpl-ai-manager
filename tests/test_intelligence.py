import unittest
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from engine import project,optimize,valid_squad,rolling_history
from demo import demo_data
from intelligence import *
from planner import multi_transfer,calendar,CHIPS

class IntelligenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b,cls.f,cls.t=demo_data()
        cls.p,cls.fx,cls.g=project(cls.b,cls.f,horizon=3)
        cls.bd,cls.h=demo_histories(cls.b,choose_sample(cls.p,24),cls.t)
        cls.bundle=train(cls.bd,cls.h,cls.t)
        cls.s,_=optimize(cls.p,1000,'next')
    def test_model_metrics(self):
        m=self.bundle
        self.assertGreaterEqual(m['rows'],90)
        self.assertTrue(np.isfinite(m['metrics'][['MAE ML','MAE baseline']]).all().all())
        self.assertEqual(m['accepted'],bool((m['metrics']['MAE ML']<m['metrics']['MAE baseline']).all()))
    def test_no_target_leakage(self):
        df,_=dataset(self.bd,self.h,self.t)
        pid=next(iter(self.h)); history={k:[dict(r) for r in v] for k,v in self.h.items()}
        for r in history[pid]:
            if r['round']>=10: r['total_points']=999
        after,_=dataset(self.bd,history,self.t)
        a=df[(df.pid==pid)&(df.gw<=10)][FEATURES].reset_index(drop=True)
        b=after[(after.pid==pid)&(after.gw<=10)][FEATURES].reset_index(drop=True)
        pd.testing.assert_frame_equal(a,b)
    def test_double_gw_same_history(self):
        pid=next(iter(self.h)); h={pid:[dict(r) for r in self.h[pid]]}; row=dict(h[pid][9]); row['fixture']=99999; row['total_points']=99; row['was_home']=not row['was_home']; h[pid].append(row)
        df,_=dataset(self.bd,h,self.t); x=df[df.gw==10]
        self.assertEqual(len(x),2)
        self.assertTrue((x[FEATURES[2:]].iloc[0]==x[FEATURES[2:]].iloc[1]).all())
    def test_postponed_match_availability(self):
        pid=next(iter(self.h)); seq=[dict(r) for r in self.h[pid]]
        ev=completed_events(self.bd); cutoff=ev[10]
        seq[7]['kickoff_time']=(cutoff+pd.Timedelta(hours=4)).isoformat(); seq[7]['total_points']=10000
        normalized=normalize_history(seq,ev,date(self.t))
        feat=features(normalized,10,cutoff,2,True)
        self.assertLess(feat['pts5'],100)
    def test_missing_data_gate(self):
        with self.assertRaises(ValueError): train(self.bd,{},self.t)
    def test_fallback_and_active(self):
        b=dict(self.bundle,accepted=False)
        out=enhance(self.p,self.fx,self.g,self.b,b)
        self.assertTrue((out['next']==self.p['next']).all())
        self.assertTrue((out.model=='Heuristik').all())
        # Exercise actual prediction path even if synthetic acceptance is false.
        b=dict(self.bundle,accepted=True)
        out=enhance(self.p,self.fx,self.g,self.b,b)
        self.assertGreater((out.model!='Heuristik').sum(),0)
        self.assertTrue(np.isfinite(out['next']).all())
        self.assertTrue((out.loc[out[f'n{self.g[0]}']==0,'next']==0).all())
        self.assertTrue(np.allclose(out.total,out[[f'gw{g}' for g in self.g]].sum(axis=1),atol=.01))
    def test_demo_isolated(self):
        self.assertTrue(all(x['finished'] for x in self.bd['events'][:17]))
        self.assertEqual(len(completed_events(self.b)),0)
    def test_recent_baseline_double(self):
        h=[{'round':i,'total_points':i} for i in range(1,7)]
        h.append({'round':6,'total_points':99})
        bt=rolling_history(h); self.assertEqual(bt.loc[bt['round']==6,'prediction'].tolist(),[3.,3.])
    def test_multigw_transfer_ledger(self):
        result=multi_transfer(self.s,self.p,self.g,10,{},0,2,3)
        rows=result['schedule']; self.assertEqual(len(rows),len(self.g))
        self.assertTrue((rows['Bank (£m)']>=0).all())
        self.assertTrue((rows.Hit==4*(rows['Jumlah transfer']-rows['FT awal']).clip(lower=0)).all())
        self.assertTrue((rows['FT berikutnya']==((rows['FT awal']-rows['Jumlah transfer']).clip(lower=0)+1).clip(upper=5)).all())
        self.assertEqual(rows['FT awal'].iloc[1:].tolist(),rows['FT berikutnya'].iloc[:-1].tolist())
        self.assertTrue(valid_squad(self.p[self.p.id.isin(result['final_ids'])]))
        self.assertGreaterEqual(result['gain'],0)
    def test_chip_calendar_all(self):
        result=calendar(self.s,self.p,self.g,CHIPS,1000,{'Triple Captain':self.g[0]},time_limit=3)
        t=result['schedule']; self.assertEqual(t.GW.nunique(),len(self.g))
        chips=t[t.Chip!='—']; self.assertEqual(chips.Chip.nunique(),len(chips))
        self.assertTrue((chips.loc[chips.Chip=='Triple Captain','GW']<=self.g[0]).all())
        self.assertGreaterEqual(result['gain'],0)
        self.assertAlmostEqual(result['score'],t['Total skenario'].sum(),places=1)
        for label,ids in result['chip_squads'].items():
            self.assertTrue(valid_squad(self.p[self.p.id.isin(ids)],1000))
        wc=t.loc[t.Chip=='Wildcard','GW']
        if not wc.empty: self.assertTrue((t.loc[t.GW<wc.iloc[0],'Efek WC vs awal']==0).all())
        else: self.assertTrue((t['Efek WC vs awal']==0).all())
    def test_chip_no_chips_is_hold(self):
        result=calendar(self.s,self.p,self.g,[],1000)
        self.assertEqual(result['gain'],0); self.assertTrue((result['schedule'].Chip=='—').all())

if __name__=='__main__': unittest.main()
