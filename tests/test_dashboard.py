"""Streamlit AppTest integration, offline fixtures only."""
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from demo import demo_data

APP=str(Path(__file__).resolve().parents[1]/'app.py')
class DashboardTests(unittest.TestCase):
    def check(self,at):
        self.assertEqual(len(at.exception),0, [e.message for e in at.exception])
    def nav(self,at,name):
        at.sidebar.radio[1].set_value(name).run(timeout=30); self.check(at)
    def button(self,at,label):
        next(b for b in at.button if b.label==label).click().run(timeout=40); self.check(at)
    def test_all_pages_and_workflow(self):
        with patch('fpl_api.load_data',side_effect=demo_data):
            at=AppTest.from_file(APP,default_timeout=30).run()
        self.check(at)
        at.sidebar.radio[0].set_value('Demo offline').run(); self.check(at)
        self.nav(at,'Scouting')
        self.nav(at,'Fixture')
        self.nav(at,'Detail & perbandingan')
        at.multiselect[0].set_value([1,2]).run(); self.check(at)
        self.nav(at,'Squad builder')
        self.button(at,'Buat squad')
        self.assertEqual(len(at.session_state['squad_ids']),15)
        self.nav(at,'Tim saya')
        self.button(at,'Isi pilihan dari squad aktif')
        self.button(at,'Simpan squad manual')
        self.nav(at,'Starting XI & captain')
        self.assertEqual(len(at.success),1)
        self.nav(at,'Transfer planner')
        self.button(at,'Hitung rekomendasi transfer')
        self.assertIn('Gain neto',at.session_state['transfer_result'].columns)
        self.nav(at,'Chip strategy')
        at.multiselect[0].set_value(['Triple Captain','Bench Boost','Free Hit','Wildcard']).run(); self.check(at)
        self.button(at,'Simulasikan Free Hit / Wildcard')
        self.assertEqual(len(at.session_state['chip_result']),2)
        self.nav(at,'Metodologi')
        self.button(at,'↻ Refresh data')
        self.assertEqual(len(at.session_state['squad_ids']),15)
    def test_intelligence_and_planners(self):
        with patch('fpl_api.load_data',side_effect=demo_data):
            at=AppTest.from_file(APP,default_timeout=40).run()
        self.check(at); at.sidebar.radio[0].set_value('Demo offline').run(); self.check(at)
        at.sidebar.slider[0].set_value(3).run(); self.check(at)
        self.nav(at,'Intelligence Lab')
        self.button(at,'Latih dan uji model lokal')
        self.assertGreater(at.session_state['ml_bundle']['rows'],90)
        self.nav(at,'Analisis risiko')
        self.nav(at,'Squad builder')
        self.button(at,'Buat squad')
        self.nav(at,'Transfer planner')
        self.button(at,'Rencanakan transfer multi-GW')
        self.assertEqual(len(at.session_state['multi_result']['schedule']),3)
        self.nav(at,'Chip strategy')
        at.multiselect[0].set_value(['Triple Captain','Bench Boost','Free Hit','Wildcard']).run(); self.check(at)
        self.button(at,'Optimasi kalender chip')
        self.assertEqual(len(at.session_state['calendar_result']['schedule']),3)
        self.nav(at,'Intelligence Lab')
        self.button(at,'↻ Refresh data')
        self.assertNotIn('ml_bundle',at.session_state)

    def test_dashboard_decision_cache(self):
        with patch('fpl_api.load_data',side_effect=demo_data):
            at=AppTest.from_file(APP,default_timeout=40).run()
        self.check(at)
        self.assertEqual(at.sidebar.radio[1].value,'Dashboard')
        at.sidebar.radio[0].set_value('Demo offline').run(); self.check(at)
        self.nav(at,'AI Decision Center')
        self.assertGreater(at.session_state.projection_cache.hits,0)
        self.nav(at,'Squad builder'); self.button(at,'Buat squad')
        self.nav(at,'Dashboard'); self.assertTrue(any('Nilai pasar squad'==m.label for m in at.metric))
        self.button(at,'Lihat Starting XI & captain')
        self.assertEqual(at.sidebar.radio[1].value,'Starting XI & captain')
        self.nav(at,'AI Decision Center')
        self.assertTrue(any(h.value=='Captain & vice' for h in at.subheader))
        self.assertTrue(any('Belum ada rencana transfer' in x.value for x in at.info))
        self.nav(at,'Transfer planner'); self.button(at,'Rencanakan transfer multi-GW')
        self.nav(at,'AI Decision Center')
        self.assertTrue(any(m.label=='Gain neto horizon' for m in at.metric))
        self.nav(at,'Dashboard'); self.button(at,'↻ Refresh data')
        self.assertEqual(at.session_state.projection_cache.hits,0)
        self.assertEqual(at.session_state.history_cache.hits,0)
        self.assertNotIn('multi_result',at.session_state)
    def test_history_cache_reused(self):
        b,f,t=demo_data()
        raw={'history':[]}
        with patch('fpl_api.load_data',return_value=(b,f,t)), patch('fpl_api.player_history',return_value=raw) as mock:
            at=AppTest.from_file(APP,default_timeout=30).run(); self.check(at)
            self.nav(at,'Detail & perbandingan')
            at.multiselect[0].set_value([1]).run(); self.check(at)
            self.button(at,'Ambil 5 laga terakhir'); self.button(at,'Ambil 5 laga terakhir')
            self.assertEqual(mock.call_count,1)
            self.assertEqual(at.session_state.history_cache.hits,1)

    def test_live_import_mock(self):
        b,f,t=demo_data()
        from engine import project,optimize
        p,_,_=project(b,f); s,_=optimize(p,1000,'next')
        b['events'].insert(0,{'id':17,'deadline_time':'2020-01-01T00:00:00Z','finished':True})
        fake={'picks':[{'element':int(i)} for i in s.id], 'entry_history':{'bank':5}}
        with patch('fpl_api.load_data',return_value=(b,f,t)), patch('fpl_api.team_snapshot',return_value=({'name':'Testing'},fake)):
            at=AppTest.from_file(APP,default_timeout=30).run(); self.check(at)
            self.nav(at,'Tim saya')
            self.button(at,'Impor squad publik')
            self.assertEqual(len(at.session_state['squad_ids']),15)

if __name__=='__main__': unittest.main()
