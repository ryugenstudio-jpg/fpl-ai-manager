import unittest
from datetime import datetime,timezone,timedelta
import numpy as np
from demo import demo_data
from engine import *

class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b,cls.f,_=demo_data()
        cls.p,cls.fx,cls.g=project(cls.b,cls.f,horizon=8)
        cls.s,cls.msg=optimize(cls.p,1000,'next')
    def test_api_shape(self):
        self.assertEqual(len(self.p),300)
        self.assertEqual(len(self.g),8)
        self.assertTrue(np.isfinite(self.p['total']).all())
    def test_deadline(self):
        now=datetime.now(timezone.utc)
        b={'events':[{'id':3,'deadline_time':(now-timedelta(hours=2)).isoformat(),'is_current':True},{'id':4,'deadline_time':(now+timedelta(hours=3)).isoformat(),'is_next':True}]}
        self.assertEqual(next_event(b,[],now),4)
    def test_blank_and_double(self):
        a=self.p[self.p.team==1]
        self.assertTrue((a['gw21']==0).all()); self.assertTrue((a.n22==2).all())
    def test_horizon_sum(self):
        self.assertTrue(np.allclose(self.p.total,self.p[[f'gw{g}' for g in self.g]].sum(axis=1),atol=.01))
    def test_squad(self):
        self.assertTrue(valid_squad(self.s,1000))
        self.assertLessEqual(self.s.cost.sum(),1000)
        self.assertEqual(self.s.id.nunique(),15)
    def test_lineup(self):
        l=lineup(self.s,'next')
        self.assertEqual(len(l['xi']),11); self.assertEqual(len(l['bench']),4)
        self.assertEqual(len(set(l['xi'].id)&set(l['bench'].id)),0)
        self.assertIn(l['captain'].id,l['xi'].id.values)
        self.assertNotEqual(l['captain'].id,l['vice'].id)
        self.assertAlmostEqual(l['score'],l['xi']['next'].sum()+l['captain']['next'],places=2)
        self.assertAlmostEqual(l['score'],fast_score(self.s.to_dict('records'),'next'),places=2)
        self.assertIn(tuple(map(int,l['formation'].split('-'))),FORMATION)
    def test_bad_squad(self):
        with self.assertRaises(ValueError): lineup(self.s.head(14),'next')
    def test_budget_infeasible(self):
        with self.assertRaises(ValueError): optimize(self.p,100,'next')
    def test_transfer_hit(self):
        a=transfer_options(self.s,self.p,self.g[:2],10,{},0)
        self.assertFalse(a.empty)
        self.assertTrue((a['Biaya poin']==4).all())
        self.assertTrue((a['Sisa bank']>=0).all())
        self.assertTrue(np.allclose(a['Gain XI']-4,a['Gain neto'],atol=.01))
    def test_chip(self):
        plan=chip_plan(self.s,self.g)
        self.assertEqual(len(plan),len(self.g))
        l=lineup(self.s,f'gw{self.g[0]}')
        self.assertAlmostEqual(plan.iloc[0]['Triple Captain +'],l['tc_extra'])
        self.assertAlmostEqual(plan.iloc[0]['Bench Boost +'],l['bench_points'])
    def test_no_fixture(self):
        p,fx,g=project({'elements':self.b['elements'],'teams':self.b['teams']},[])
        self.assertEqual(g,[]); self.assertTrue((p['next']==0).all())
    def test_history_baseline_no_lookahead(self):
        h=[{'round':i+1,'total_points':x} for i,x in enumerate([1,2,3,4,5,10,20])]
        result=rolling_history(h)
        self.assertEqual(len(result),2)
        self.assertAlmostEqual(result.iloc[0].prediction,3.0)
        self.assertAlmostEqual(result.iloc[1].prediction,4.8)
        self.assertAlmostEqual(result.iloc[0].error,7)
    def test_missing_optional_fields(self):
        b={'elements':[{'id':1,'team':1,'element_type':2,'now_cost':40,'web_name':'Example'}],'teams':self.b['teams'],'events':self.b['events']}
        p,_,_=project(b,self.f); self.assertTrue(np.isfinite(p['next']).all())

if __name__=='__main__': unittest.main()
