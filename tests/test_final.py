import unittest
from html.parser import HTMLParser
from demo import demo_data
from engine import project,optimize,lineup,valid_squad
from intelligence import enhance
from decision import decision_summary,plan_matches
from ui import pitch_html,bench_html,hero,styles
from session_cache import SessionLRU

class PitchParser(HTMLParser):
    def __init__(self): super().__init__(); self.players=[]; self.roles=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'data-player-id' in a: self.players.append(int(a['data-player-id']))
        if a.get('aria-label') in ('Captain','Vice captain'): self.roles.append(a['aria-label'])

class FinalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b,f,t=demo_data(); p,fx,g=project(b,f,horizon=3)
        cls.p=enhance(p,fx,g,b,None,False); cls.g=g; cls.s,_=optimize(cls.p,1000,'next')
    def test_pitch_matches_actual_xi_and_bench(self):
        l=lineup(self.s,f'gw{self.g[0]}')
        a=PitchParser(); a.feed(pitch_html(l,f'gw{self.g[0]}'))
        b=PitchParser(); b.feed(bench_html(l,f'gw{self.g[0]}'))
        self.assertEqual(len(a.players),11); self.assertEqual(set(a.players),set(l['xi'].id))
        self.assertEqual(len(b.players),4); self.assertEqual(set(b.players),set(l['bench'].id))
        self.assertEqual(set(a.roles),{'Captain','Vice captain'})
        self.assertFalse(set(a.players)&set(b.players))
    def test_html_escape_and_mobile_css(self):
        h=hero(19,100,5,'<script>bad</script>','Demo offline','2027-01-01','<b>bad</b>',4.5)
        self.assertNotIn('<script>',h); self.assertIn('&lt;script&gt;',h)
        self.assertIn('@media(max-width:740px)',styles())
    def test_decision_filtered(self):
        r=decision_summary(self.p,self.s,self.g,self.g[0],10)
        self.assertLessEqual(len(r['top']),5)
        self.assertTrue((r['top'].availability>=.75).all())
        self.assertTrue((r['differentials'].owned<=10).all())
        self.assertEqual(len(r['lineup']['xi']),11)
        self.assertEqual(len(r['chip_hints']),len(self.g))
    def test_decision_no_squad(self):
        self.assertIsNone(decision_summary(self.p,None,self.g,self.g[0])['lineup'])
    def test_plan_scope(self):
        ids=tuple(sorted(self.s.id)); g=tuple(self.g)
        sig=((ids,g,0.,1,(),True,12),1,5)
        self.assertTrue(plan_matches(sig,ids,g,True,12,'multi'))
        self.assertFalse(plan_matches(sig,ids,g[1:],True,12,'multi'))
        self.assertFalse(plan_matches(sig,ids,g,False,12,'multi'))
        self.assertFalse(plan_matches(sig,ids[:-1],g,True,12,'multi'))
        cal=(ids,g,100.,('Triple Captain',),(),True,12)
        self.assertTrue(plan_matches(cal,ids,g,True,12,'calendar'))
        self.assertFalse(plan_matches(cal,ids,g[:-1],True,12,'calendar'))
    def test_lru_isolated_bounded(self):
        a=SessionLRU(2); b=SessionLRU(2)
        self.assertEqual(a.get('x',lambda:4),4)
        self.assertEqual(a.get('x',lambda:99),4)
        self.assertEqual(b.get('x',lambda:99),99)
        a.get('y',lambda:3);a.get('z',lambda:2)
        self.assertNotIn('x',a.data);self.assertEqual(len(a.data),2)
        a.clear();self.assertEqual(a.hits,0);self.assertFalse(a.data)
    def test_failed_request_not_cached(self):
        c=SessionLRU(2)
        def fail(): raise ValueError('network')
        with self.assertRaises(ValueError): c.get(1,fail)
        self.assertEqual(c.get(1,lambda:'ok'),'ok')
        self.assertEqual(c.misses,2)
if __name__=='__main__': unittest.main()
