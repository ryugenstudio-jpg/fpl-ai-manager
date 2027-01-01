import streamlit as st
import json
import os
import time
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from fpl_api import load_data, player_history, team_snapshot, FPLAPIError
from engine import project, next_event, optimize, lineup, valid_squad, transfer_options, chip_plan, SIZE, parse_date, rolling_history
from demo import demo_data
from intelligence import choose_sample, train, enhance, demo_histories, completed_events
from planner import multi_transfer, calendar, CHIPS
from session_cache import SessionLRU
from ui import styles, hero, strip, pitch_html, bench_html
from decision import decision_summary, plan_matches

st.set_page_config(page_title='FPL AI Manager | V1.7',page_icon='⚽',layout='wide',initial_sidebar_state='auto')
st.html(styles())
st.title('FPL AI Manager')
st.caption('V1.7 FINAL EDITION  •  Analisis Fantasy Football')

def clear_derived():
    for k in ['squad_ids','squad_label','history','history_id','transfer_result','chip_result','personal','manual_ids','sell_rows','opt_result','build_budget','transfer_sig','chip_sig','opt_sig','manual_gk','manual_def','manual_mid','manual_fwd','bank','free','selling_editor','ml_bundle','ml_fetch_counts','ml_use','multi_result','multi_sig','calendar_result','calendar_sig','projection_cache','history_cache','ml_revision']:
        st.session_state.pop(k,None)

def save_snapshot(snapshot,mode):
    same_source=st.session_state.get('source')==mode
    keep_ids=st.session_state.get('squad_ids',[]) if same_source else []
    keep_label=st.session_state.get('squad_label','Squad sebelumnya')
    if keep_ids and 'snapshot' in st.session_state:
        old={e['id']:e.get('code',e.get('web_name')) for e in st.session_state.snapshot[0]['elements']}
        new={e['id']:e.get('code',e.get('web_name')) for e in snapshot[0]['elements']}
        if not all(i in new and i in old and new[i]==old[i] for i in keep_ids): keep_ids=[]
    personal=st.session_state.get('personal') if same_source else None
    st.session_state.snapshot=snapshot
    st.session_state.source=mode
    st.session_state.refresh_error=None
    clear_derived()
    # Player IDs alone can be reused across seasons, compare stable FPL codes where available.
    if keep_ids:
        st.session_state.squad_ids=keep_ids
        st.session_state.squad_label=keep_label
        if personal: st.session_state.personal=personal

with st.sidebar:
    st.header('Pusat kontrol')
    mode=st.radio('Sumber data',['FPL live','Demo offline'],index=1 if os.environ.get('FPL_DEFAULT_MODE','').lower()=='demo' else 0)
    refresh=st.button('↻ Refresh data',width='stretch')
    st.caption('Refresh manual. Data, model, dan cache hanya pada sesi browser.')
    st.divider()

if 'source' not in st.session_state or st.session_state.source!=mode or refresh:
    try:
        with st.spinner('Memuat snapshot data…'):
            snapshot=load_data() if mode=='FPL live' else demo_data()
        save_snapshot(snapshot,mode)
    except FPLAPIError as e:
        st.session_state.refresh_error=str(e)
        if st.session_state.get('source')!=mode:
            st.session_state.pop('snapshot',None)
            st.session_state.source=mode
if st.session_state.get('refresh_error'):
    st.warning(st.session_state.refresh_error)
    if 'snapshot' in st.session_state: st.warning('Snapshot terakhir masih ditampilkan. Data mungkin sudah tidak mutakhir.')
if 'snapshot' not in st.session_state:
    st.info('Tekan Refresh untuk mencoba kembali atau pilih Demo offline pada sidebar.')
    st.stop()

bootstrap,fixtures,stamp=st.session_state.snapshot
if mode=='Demo offline': st.warning('MODE DEMO — semua pemain, klub, fixture dan poin hanya contoh fiktif. Jangan digunakan untuk keputusan FPL nyata.')
st.caption(f'Snapshot: {stamp[:19]} UTC | Sumber: {mode}')
upcoming=next_event(bootstrap,fixtures)
with st.sidebar:
    horizon=st.slider('Horizon perencanaan (GW)',1,8,5)
bundle=st.session_state.get('ml_bundle')
use_ml=st.sidebar.checkbox('Gunakan ML jika lolos evaluasi',value=True,key='ml_use',disabled=not bool(bundle and bundle.get('accepted')))
if 'projection_cache' not in st.session_state: st.session_state.projection_cache=SessionLRU(4)
if 'history_cache' not in st.session_state: st.session_state.history_cache=SessionLRU(96)

def compute_projection():
    pp,ff,gg=project(bootstrap,fixtures,upcoming,horizon)
    return enhance(pp,ff,gg,bootstrap,bundle,use_ml),ff,gg

projection_key=(mode,stamp,upcoming,horizon,st.session_state.get('ml_revision',0),bool(use_ml))
try: p,fx,gws=st.session_state.projection_cache.get(projection_key,compute_projection)
except (ValueError,KeyError,TypeError) as e:
    st.error(f'Format data tidak dapat diproses: {e}'); st.stop()
ml_count=int((p.model!='Heuristik').sum())
model_label='Hybrid ML' if ml_count else 'Heuristik'
st.sidebar.caption(f'Model aktif: {model_label} | ML: {ml_count}/{len(p)} pemain')
st.sidebar.caption('Asisten hanya memberi rekomendasi. Tidak login atau mengubah tim di FPL.')
if not gws: st.warning('Tidak ada deadline Gameweek mendatang yang dapat diidentifikasi. Optimasi tidak tersedia.')
first=gws[0] if gws else None
event=next((e for e in bootstrap.get('events',[]) if e.get('id')==first),None)
deadline=(event or {}).get('deadline_time','')
if deadline:
    try: deadline=pd.Timestamp(deadline).strftime('%d %b %Y · %H:%M UTC')
    except (ValueError,TypeError): deadline=str(deadline)

page=st.sidebar.radio('Navigasi',['Dashboard','AI Decision Center','Scouting','Fixture','Detail & perbandingan','Squad builder','Tim saya','Starting XI & captain','Transfer planner','Chip strategy','Intelligence Lab','Analisis risiko','Metodologi'],key='nav')
if page!='Dashboard': st.html(strip(first,mode,model_label,stamp))

def go(page_name):
    st.session_state.nav=page_name

def cached_history(pid):
    return st.session_state.history_cache.get(int(pid),lambda:player_history(int(pid)))

def player_label(pid):
    a=p.loc[p.id==pid]
    if a.empty: return str(pid)
    r=a.iloc[0]; return f"{r['name']} · {r.club} · {r.pos} · £{r.price:.1f}m"
def active_squad():
    ids=st.session_state.get('squad_ids',[])
    squad=p[p.id.isin(ids)].copy()
    return squad if valid_squad(squad) else None
def pick_squad(ids,label):
    st.session_state.squad_ids=list(map(int,ids)); st.session_state.squad_label=label
    for k in ['transfer_result','chip_result','transfer_sig','chip_sig','selling_editor','multi_result','multi_sig','calendar_result','calendar_sig']: st.session_state.pop(k,None)
def table(data,cols):
    labels={'name':'Pemain','club':'Klub','pos':'Pos','price':'Harga (£m)','next':'GW berikutnya','total':'Total horizon','form':'Form','ppg':'Poin/laga','minutes':'Menit','owned':'Dimiliki (%)','xgi90':'xGI/90','value':'Nilai/£m','risk':'Risiko','points':'Poin musim','availability':'Ketersediaan (0–1)','model':'Model','risk_index':'Indeks risiko','recent_minutes':'Menit rata-rata 5 GW','start_rate':'Proporsi ≥60 menit','pts3':'Poin/laga 3 GW','pts5':'Poin/laga 5 GW','pts10':'Poin/laga 10 GW'}
    labels.update({f'gw{g}':f'GW {g}' for g in gws})
    st.dataframe(data[cols].rename(columns=labels).round(2),hide_index=True,width='stretch')
def require_squad():
    s=active_squad()
    if s is None: st.info('Buat squad di menu Squad builder, atau pilih 15 pemain di Tim saya.')
    else: st.caption('Squad aktif: '+st.session_state.get('squad_label','Simulasi'))
    return s

if page=='Dashboard':
    st.html(hero(first,len(p),len(gws),model_label,mode,stamp,deadline,float(p['next'].max())))
    s=active_squad()
    if s is not None and first is not None:
        l=lineup(s,f'gw{first}')
        st.subheader('Squad aktif')
        st.caption(st.session_state.get('squad_label','Simulasi'))
        a,b,c=st.columns(3)
        a.metric('Nilai pasar squad',f"£{s.price.sum():.1f}m")
        b.metric('Proyeksi XI + captain',f"{l['score']:.2f}")
        c.metric('Formasi',l['formation'])
        st.html(pitch_html(l,f'gw{first}'))
        st.caption('Poin pada kartu adalah proyeksi individu sebelum bonus captain.')
        st.button('Lihat Starting XI & captain',on_click=go,args=('Starting XI & captain',),width='stretch')
    else:
        st.subheader('Siapkan squad')
        st.write('Bangun tim baru sesuai anggaran atau impor squad FPL publik untuk memperoleh rekomendasi personal.')
        a,b=st.columns(2)
        a.button('Buat squad baru',on_click=go,args=('Squad builder',),width='stretch',type='primary')
        b.button('Impor / atur tim saya',on_click=go,args=('Tim saya',),width='stretch')
    if first is not None:
        d=decision_summary(p,s,gws,first)
        st.subheader(f'Scouting teratas · GW {first}')
        if d['top'].empty: st.info('Tidak ada kandidat yang memenuhi filter ketersediaan.')
        else: table(d['top'],['name','club','pos','price','next','owned','model'])
        st.caption('Kandidat dengan ketersediaan ≥75% (asumsi default bila FPL kosong) dan proyeksi positif. Bukan jaminan poin.')
    st.subheader('Langkah analisis')
    a,b,c=st.columns(3)
    a.button('AI Decision Center',on_click=go,args=('AI Decision Center',),width='stretch')
    b.button('Transfer planner',on_click=go,args=('Transfer planner',),width='stretch')
    c.button('Chip strategy',on_click=go,args=('Chip strategy',),width='stretch')
    with st.expander('Status data & model'):
        st.write(f'Proyeksi ML aktif pada {ml_count} dari {len(p)} pemain. Refresh hanya ketika tombol ditekan.')
        if bundle is None: st.caption('Belum ada model terlatih dalam snapshot.')
        elif not bundle.get('accepted'): st.caption('ML belum lulus gerbang akurasi, memakai heuristik.')
        else: st.caption('ML lulus gerbang akurasi untuk sampel; penggunaan model sesuai checkbox sidebar.')
        st.caption(f'Cache proyeksi sesi: {st.session_state.projection_cache.hits} hit; {st.session_state.projection_cache.misses} hitung ulang. Cache riwayat: {st.session_state.history_cache.hits} hit.')
        st.button('Buka Intelligence Lab',on_click=go,args=('Intelligence Lab',))

elif page=='AI Decision Center':
    st.header('AI Decision Center')
    st.caption('Ringkasan berbasis proyeksi aktif dan aturan optimasi. Tidak menggunakan LLM atau API AI berbayar; keputusan akhir tetap pada kamu.')
    if not gws: st.info('Belum ada Gameweek mendatang.')
    else:
        a,b=st.columns(2)
        gw=a.selectbox('Gameweek evaluasi',gws)
        owned=b.slider('Batas kepemilikan differential (%)',1,25,10)
        col=f'gw{gw}'
        s=active_squad()
        d=decision_summary(p,s,gws,gw,owned)
        if d['lineup'] is not None:
            l=d['lineup']; cap=l['captain']; vice=l['vice']
            st.caption('Squad aktif: '+st.session_state.get('squad_label','Simulasi'))
            a,b,c=st.columns(3)
            a.metric('Formasi',l['formation'])
            b.metric('XI + captain',f"{l['score']:.2f}")
            c.metric('Cadangan',f"{l['bench_points']:.2f}")
            st.subheader('Captain & vice')
            table(pd.DataFrame([cap,vice]),['name','club','pos',col,'availability','risk','model'])
            st.caption(f"Captain: {cap['name']} · Vice: {vice['name']}. Estimasi tertinggi, bukan probabilitas hasil.")
            st.subheader('Pemain perlu diperiksa')
            risk=d['risk']
            if risk.empty: st.info('Tidak ada flag di atas ambang; risiko aktual tetap mungkin.')
            else: table(risk,['name','club','pos',col,'availability','risk_index','risk'])
            st.caption('Flag = ketersediaan <75%, tidak ada fixture, atau indeks risiko ≥35 jika riwayat tersedia.')
            st.button('Buka lapangan Starting XI',on_click=go,args=('Starting XI & captain',),width='stretch')
        else:
            st.info('Buat squad atau impor Team ID agar rekomendasi captain, transfer dan chip bersifat personal.')
            st.button('Ke Squad builder',on_click=go,args=('Squad builder',))
        st.subheader(f'Kandidat terbaik · GW {gw}')
        if not d['top'].empty: table(d['top'],['name','club','pos','price',col,'owned','availability','model'])
        else: st.info('Tidak ada kandidat tersedia.')
        st.subheader(f'Differential · kepemilikan ≤{owned}%')
        if not d['differentials'].empty: table(d['differentials'],['name','club','pos','price',col,'owned','availability','model'])
        else: st.info('Tidak ada differential yang memenuhi batas filter.')
        st.caption('Scouting umum menyaring ketersediaan ≥75% dan poin positif; harga, kepemilikan dan prediksi tidak menjamin return poin.')
        if s is not None:
            st.divider()
            st.subheader('Transfer · rencana terakhir')
            sig=st.session_state.get('multi_sig')
            result=st.session_state.get('multi_result')
            if result is not None and plan_matches(sig,s.id,gws,use_ml,ml_count,'multi'):
                st.metric('Gain neto horizon',f"{result['gain']:+.2f} pts")
                base=sig[0]
                st.caption(f'Perhitungan terakhir: awal bank £{base[2]:.1f}m · FT {base[3]} · GW {base[1][0]}–{base[1][-1]} (harga jual sesuai input terakhir).')
                st.dataframe(result['schedule'],hide_index=True,width='stretch')
            else: st.info('Belum ada rencana transfer yang sesuai dengan squad dan proyeksi aktif. Masukkan bank, FT dan harga jual aktual di Transfer planner.')
            st.button('Hitung / atur transfer',on_click=go,args=('Transfer planner',),width='stretch')
            st.subheader('Chip · kalender terakhir')
            sig=st.session_state.get('calendar_sig')
            result=st.session_state.get('calendar_result')
            if result is not None and plan_matches(sig,s.id,gws,use_ml,ml_count,'calendar'):
                st.metric('Gain estimasi skenario chip',f"{result['gain']:+.2f} pts")
                st.caption(f'Perhitungan terakhir: budget £{sig[2]:.1f}m · chip {", ".join(sig[3])}. Simulasi terpisah dari transfer.')
                st.dataframe(result['schedule'],hide_index=True,width='stretch')
            else:
                st.info('Kalender chip belum dihitung pada horizon ini. Alternatif awal di bawah hanya tambahan potensial TC/BB, bukan jadwal pemakaian atau status kepemilikan chip.')
                st.dataframe(d['chip_hints'][['GW','Triple Captain +','Bench Boost +']].round(2),hide_index=True,width='stretch')
            st.button('Hitung / atur kalender chip',on_click=go,args=('Chip strategy',),width='stretch')

elif page=='Scouting':
    st.header('Scouting pemain')
    a,b,c,d=st.columns(4)
    pos=a.multiselect('Posisi',list(SIZE),default=list(SIZE))
    clubs=b.multiselect('Klub',sorted(p.club.unique()),default=sorted(p.club.unique()))
    price=c.slider('Harga maksimum (£m)',3.0,20.0,20.0,.5)
    own=d.slider('Kepemilikan maksimum (%)',0,100,100)
    minimum=st.slider('Menit musim minimum',0,3000,0,90)
    target=st.radio('Urutkan',['GW berikutnya','Total horizon','Nilai per £m'],horizontal=True)
    order={'GW berikutnya':'next','Total horizon':'total','Nilai per £m':'value'}[target]
    df=p[p.pos.isin(pos)&p.club.isin(clubs)&(p.price<=price)&(p.owned<=own)&(p.minutes>=minimum)].sort_values(order,ascending=False)
    if df.empty: st.info('Tidak ada pemain sesuai filter.')
    else:
        st.bar_chart(df.head(12).groupby('name')[order].max().sort_values(ascending=False))
        cols=['name','club','pos','price','next','total','form','ppg','xgi90','minutes','owned','risk','model']
        table(df,cols)
        st.download_button('Unduh scouting CSV',df[cols+[f'gw{g}' for g in gws]].to_csv(index=False).encode('utf-8-sig'),'scouting.csv','text/csv')
    st.caption('Estimasi belum terkalibrasi; kepemilikan rendah bukan jaminan differential yang baik.')

elif page=='Fixture':
    st.header('Fixture analyser')
    if fx.empty: st.info('Jadwal mendatang belum tersedia.')
    else:
        fx=fx.copy(); fx['club']=fx.team.map({t['id']:t.get('short_name','?') for t in bootstrap['teams']})
        fx['label']=fx.opponent+fx.home.map({True:' (H)',False:' (A)'})+' · '+fx.fdr.astype(int).astype(str)
        grid=fx.groupby(['club','gw']).label.apply(lambda s:' / '.join(s)).unstack().reindex(index=sorted(p.club.unique()),columns=gws)
        st.dataframe(grid.fillna('BLANK'),width='stretch')
        st.caption('H = kandang, A = tandang; angka 1–5 adalah FDR. Beberapa lawan = double/multiple fixture. BLANK = tanpa fixture terjadwal.')
        fdr=fx.groupby(['club','gw']).fdr.mean().unstack().reindex(index=grid.index,columns=gws)
        st.dataframe(fdr.round(1),width='stretch')
        st.caption('FDR resmi rata-rata per klub/GW; bukan probabilitas atau jaminan clean sheet.')

elif page=='Detail & perbandingan':
    st.header('Detail dan perbandingan pemain')
    ids=st.multiselect('Pilih maksimal 4 pemain',p.sort_values('name').id.tolist(),format_func=player_label,max_selections=4)
    if ids:
        subset=p[p.id.isin(ids)]
        table(subset,['name','club','pos','price','form','ppg','points','minutes','xgi90','owned','risk']+[f'gw{g}' for g in gws])
        if gws:
            chart=subset.set_index('name')[[f'gw{g}' for g in gws]].T; chart.index=[f'GW {g}' for g in gws]; st.line_chart(chart)
    if ids and mode=='FPL live':
        pid=st.selectbox('Ambil riwayat pertandingan',ids,format_func=player_label)
        if st.button('Ambil 5 laga terakhir'):
            try:
                raw=cached_history(pid); st.session_state.history=raw.get('history',[]); st.session_state.history_id=pid
            except FPLAPIError as e: st.error(str(e))
        if st.session_state.get('history_id')==pid:
            h=pd.DataFrame(st.session_state.get('history',[]))
            if h.empty: st.info('Belum ada riwayat.')
            else:
                if 'kickoff_time' in h: h=h.sort_values('kickoff_time')
                h=h.tail(5); cols=[x for x in ['round','minutes','total_points','goals_scored','assists','expected_goals','expected_assists'] if x in h]
                st.dataframe(h[cols],hide_index=True,width='stretch')
                if 'total_points' in h: st.metric('Rata-rata poin 5 laga',f'{pd.to_numeric(h.total_points,errors="coerce").mean():.2f}')
                bt=rolling_history(st.session_state.history,deadlines={int(e['id']):e.get('deadline_time') for e in bootstrap.get('events',[]) if e.get('finished')})
                if not bt.empty:
                    st.subheader('Uji historis baseline (walk-forward)')
                    st.metric('MAE baseline rata-rata 5 laga',f"{bt.error.mean():.2f}",help='Rata-rata kesalahan absolut poin. Lebih kecil lebih baik.')
                    st.line_chart(bt[['actual','prediction']].rename(columns={'actual':'Aktual','prediction':'Prediksi baseline'}))
                    st.caption(f'{len(bt)} pertandingan diuji. Prediksi hanya memakai lima pertandingan dari GW sebelumnya yang sudah tersedia sebelum deadline.  Ini menguji baseline sederhana, bukan formula proyeksi multi-GW utama.')

    elif mode=='Demo offline': st.info('Riwayat pertandingan live tidak tersedia di mode demo.')

elif page=='Squad builder':
    st.header('Squad builder')
    st.write('Susun 15 pemain sesuai aturan posisi, batas klub, dan anggaran. Solver mempertimbangkan XI, captain dan bobot cadangan.')
    budget=st.number_input('Budget (£m)',min_value=60.0,max_value=150.0,value=100.0,step=.1)
    objective=st.radio('Tujuan',['GW berikutnya','Total horizon'],horizontal=True)
    weight=st.slider('Bobot poin cadangan',0.0,1.0,.15,.05)
    if st.button('Buat squad',type='primary',disabled=not bool(gws)):
        try:
            with st.spinner('Mencari solusi squad (hingga sekitar 12 detik)…'):
                s,msg=optimize(p,round(budget*10),'next' if objective=='GW berikutnya' else 'total',weight)
            pick_squad(s.id,'Squad otomatis'); st.session_state.opt_result=msg; st.session_state.build_budget=budget
        except (ValueError,RuntimeError) as e: st.error(str(e))
    s=active_squad()
    if s is not None:
        st.caption(st.session_state.get('squad_label',''))
        if st.session_state.get('squad_label')=='Squad otomatis':
            st.success(st.session_state.get('opt_result','Solusi valid'))
            st.caption(f"Budget saat squad dibuat: £{st.session_state.get('build_budget',0):.1f}m")
        st.metric('Nilai squad saat ini',f'£{s.price.sum():.1f}m')
        table(s.sort_values('pos'),['name','club','pos','price','next','total','risk'])
        st.download_button('Unduh squad CSV',s[['id','name','club','pos','price','next','total']].to_csv(index=False),'squad.csv','text/csv')
    st.caption('Tujuan total horizon memakai jumlah proyeksi pemain sebagai proxy; tidak mengoptimalkan transfer atau XI berbeda per pekan secara serentak.')

elif page=='Tim saya':
    st.header('Tim saya (opsional)')
    st.write('Tidak memerlukan password. Impor publik hanya menampilkan squad pada GW yang sudah dipublikasikan, bukan perubahan transfer yang masih privat.')
    if mode=='FPL live':
        now=datetime.now(timezone.utc)
        past=[int(e['id']) for e in bootstrap.get('events',[]) if parse_date(e.get('deadline_time')) and parse_date(e['deadline_time'])<=now]
        if past:
            a,b=st.columns(2); team_id=a.number_input('FPL Team ID',min_value=1,value=1,step=1); gw=b.selectbox('Gameweek publik',sorted(past,reverse=True))
            if st.button('Impor squad publik'):
                try:
                    entry,picks=team_snapshot(team_id,gw); ids=[x['element'] for x in picks.get('picks',[])]; s=p[p.id.isin(ids)]
                    if not valid_squad(s): raise ValueError('Picks tidak lengkap atau aturan klub/posisi telah berubah; koreksi dengan pilihan manual.')
                    pick_squad(ids,f"Team ID {team_id} | GW {gw} (snapshot publik)")
                    st.session_state.personal={'team_id':team_id,'gw':gw,'name':entry.get('name',''),'bank':picks.get('entry_history',{}).get('bank',0)}
                    st.success('Impor berhasil. Periksa apakah squad kamu masih sama.')
                except (FPLAPIError,ValueError,KeyError,TypeError) as e: st.error(str(e))
        else: st.info('Belum ada GW publik.')
    if 'personal' in st.session_state:
        info=st.session_state.personal; st.caption(f"Tim: {info['name']} | bank snapshot £{(info.get('bank') or 0)/10:.1f}m (belum tentu bank sekarang)")
    st.subheader('Pilih atau koreksi squad secara manual')
    existing=st.session_state.get('squad_ids',[])
    if st.button('Isi pilihan dari squad aktif'):
        for pos in SIZE: st.session_state['manual_'+pos.lower()]=p[p.id.isin(existing)&(p.pos==pos)].id.tolist()
    ids=[]
    for pos,n in SIZE.items():
        options=p[p.pos==pos].sort_values('name').id.tolist(); ids+=st.multiselect(f'{pos} — pilih {n}',options,format_func=player_label,max_selections=n,key='manual_'+pos.lower())
    if st.button('Simpan squad manual',type='primary'):
        s=p[p.id.isin(ids)]
        if valid_squad(s): pick_squad(ids,'Squad manual'); st.success('Squad aktif tersimpan dalam sesi ini.')
        else: st.error('Pilih 15 pemain sesuai posisinya dan maksimum 3 pemain per klub.')
    s=active_squad()
    if s is not None:
        table(s,['name','club','pos','price','next','risk'])
        backup={'source':mode,'players':[{'id':int(r.id),'name':r.name,'code':int(r.code) if hasattr(r,'code') and pd.notna(r.code) else None} for r in s.itertuples()]}
        st.download_button('Simpan cadangan squad (JSON)',json.dumps(backup,ensure_ascii=False),file_name='fpl_squad.json',mime='application/json')
    upload=st.file_uploader('Pulihkan cadangan squad JSON',type=['json'])
    if upload is not None and st.button('Pulihkan squad'):
        try:
            if upload.size>100_000: raise ValueError('File terlalu besar.')
            data=json.load(upload)
            if data['source']!=mode: raise ValueError('Sumber data live/demo tidak sesuai.')
            ids=[int(r['id']) for r in data['players']]; loaded=p[p.id.isin(ids)]
            if not valid_squad(loaded): raise ValueError('Squad tidak valid untuk musim ini.')
            for r in data['players']:
                row=loaded.loc[loaded.id==int(r['id'])].iloc[0]
                if row['name']!=r['name'] or (r.get('code') is not None and ('code' not in row or row['code']!=r['code'])): raise ValueError('Identitas pemain berbeda: periksa musim.')
            pick_squad(ids,'Squad dipulihkan'); st.success('Cadangan dipulihkan.')
        except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e: st.error(f'Cadangan tidak dapat dipulihkan: {e}')

elif page=='Starting XI & captain':
    st.header('Starting XI & captain')
    s=require_squad()
    if s is not None and gws:
        gw=st.selectbox('Gameweek',gws); col=f'gw{gw}'; l=lineup(s,col)
        a,b,c=st.columns(3); a.metric('Formasi',l['formation']); b.metric('XI + captain',l['score']); c.metric('Cadangan',l['bench_points'])
        st.success(f"Captain: {l['captain']['name']} | Vice: {l['vice']['name']}")
        st.subheader('Starting XI')
        st.html(pitch_html(l,col))
        st.caption('C = captain; VC = vice captain. Poin pemain sebelum bonus captain.')
        table(l['xi'],['name','club','pos','price',col,'risk'])
        st.subheader('Cadangan')
        st.html(bench_html(l,col))
        table(l['bench'],['name','club','pos',col,'risk'])
        st.caption('Urutan cadangan otomatis dan auto-sub belum disimulasikan.')
        st.subheader('Kandidat captain: poin dan risiko')
        table(l['xi'].sort_values(col,ascending=False).head(5),['name','club','pos',col,'availability','recent_minutes','start_rate','risk','model'])
        st.caption('Captain mengikuti estimasi poin tertinggi pada XI; indikator risiko membantu keputusan akhir, bukan probabilitas rotasi terkalibrasi.')

elif page=='Transfer planner':
    st.header('Transfer planner')
    s=require_squad()
    if s is not None and gws:
        st.caption('Satu transfer independen: evaluasi perubahan XI + captain pada beberapa GW. Tidak menjalankan transfer sungguhan.')
        a,b,c=st.columns(3)
        bank=a.number_input('Bank saat ini (£m)',0.0,50.0,0.0,.1,key='bank')
        free=b.number_input('Free transfer tersedia',0,5,1,1,key='free')
        count=c.slider('Horizon transfer',1,len(gws),len(gws)) if len(gws)>1 else 1
        st.warning('Harga jual harus disesuaikan. Default = harga pasar sekarang, bukan harga jual akun pribadi.')
        selling=s[['id','name','price']].rename(columns={'name':'Pemain','price':'Harga jual (£m)'})
        edit=st.data_editor(selling,hide_index=True,disabled=['id','Pemain'],column_config={'id':None,'Harga jual (£m)':st.column_config.NumberColumn(min_value=0,max_value=30,step=.1,required=True)},key='selling_editor')
        sig=(tuple(sorted(s.id)),tuple(gws[:count]),bank,free,tuple(edit['Harga jual (£m)']),bool(use_ml),ml_count)
        if st.button('Hitung rekomendasi transfer',type='primary'):
            try:
                sell={int(r.id):round(float(value)*10) for r,value in zip(selling.itertuples(),edit['Harga jual (£m)'])}
                with st.spinner('Membandingkan kandidat transfer…'):
                    st.session_state.transfer_result=transfer_options(s,p,gws[:count],round(bank*10),sell,free)
                st.session_state.transfer_sig=sig
            except (ValueError,TypeError) as e: st.error(str(e))
        if st.session_state.get('transfer_sig')==sig:
            r=st.session_state.transfer_result
            if r.empty: st.info('Tidak ada kandidat transfer yang memenuhi batas anggaran/klub.')
            else: st.dataframe(r,hide_index=True,width='stretch')
            st.caption('Gain neto memasukkan potongan 4 poin jika free transfer = 0. Kandidat dibatasi top 12 per posisi untuk setiap pemain keluar; hasil bukan optimal global. Bandingkan dengan tidak transfer (gain 0).')
        st.divider()
        st.subheader('Perencana transfer berurutan multi-GW')
        st.write('Simulasi transfer atau simpan FT tiap pekan. Perhitungan membawa squad, saldo, FT, hit, dan harga jual ke GW berikutnya.')
        max_swaps=st.radio('Batas transfer per GW dalam pencarian',[1,2],horizontal=True)
        beam=st.slider('Lebar pencarian (lebih tinggi lebih lambat)',3,8,5)
        multi_sig=(sig,max_swaps,beam)
        if st.button('Rencanakan transfer multi-GW',type='primary'):
            try:
                sell={int(r.id):round(float(value)*10) for r,value in zip(selling.itertuples(),edit['Harga jual (£m)'])}
                with st.spinner('Mencari rencana transfer dan rollover FT…'):
                    st.session_state.multi_result=multi_transfer(s,p,gws[:count],round(bank*10),sell,int(free),max_swaps,beam)
                st.session_state.multi_sig=multi_sig
            except (ValueError,RuntimeError,TypeError,OverflowError) as e: st.error(str(e))
        if st.session_state.get('multi_sig')==multi_sig:
            result=st.session_state.multi_result
            a,b,c=st.columns(3); a.metric('Tanpa transfer',result['baseline']); b.metric('Rencana neto',result['score']); c.metric('Gain neto',result['gain'])
            st.dataframe(result['schedule'],hide_index=True,width='stretch')
            st.download_button('Unduh rencana transfer CSV',result['schedule'].to_csv(index=False).encode('utf-8-sig'),'transfer_multi_gw.csv','text/csv')
            with st.expander('Lihat squad setelah seluruh rencana'):
                table(p[p.id.isin(result['final_ids'])],['name','club','pos','price','total','risk'])
            st.caption('Pencarian beam terbatas: 1–2 transfer/GW, kandidat shortlist, harga tetap, FT maksimum 5, hit 4. Jalur optimal global tidak dijamin. Tidak ada chip di simulasi ini.')


elif page=='Chip strategy':
    st.header('Chip strategy')
    s=require_squad()
    if s is not None and gws:
        plan=chip_plan(s,gws); st.dataframe(plan,hide_index=True,width='stretch')
        st.caption('Tambahan TC = proyeksi captain ekstra. Tambahan BB = proyeksi seluruh cadangan; auto-sub dan perubahan XI karena chip tidak dimodelkan.')
        chips=st.multiselect('Chip yang masih tersedia (cek akun FPL)', ['Triple Captain','Bench Boost','Free Hit','Wildcard'])
        if 'Triple Captain' in chips:
            r=plan.loc[plan['Triple Captain +'].idxmax()]; st.info(f"Triple Captain: GW {int(r.GW)} (+{r['Triple Captain +']:.2f}) — {r.Captain}")
        if 'Bench Boost' in chips:
            r=plan.loc[plan['Bench Boost +'].idxmax()]; st.info(f"Bench Boost: GW {int(r.GW)} (+{r['Bench Boost +']:.2f})")
        budget=st.number_input('Budget simulasi FH/WC (£m)',60.0,150.0,float(max(60,min(150,s.price.sum()))),.1)
        target=st.selectbox('GW untuk simulasi Free Hit',gws)
        signature=(tuple(sorted(s.id)),tuple(gws),budget,target,tuple(chips),bool(use_ml),ml_count)
        if st.button('Simulasikan Free Hit / Wildcard',disabled=not bool(set(chips)&{'Free Hit','Wildcard'})):
            result=[]
            try:
                with st.spinner('Optimasi skenario chip…'):
                    if 'Free Hit' in chips:
                        new,msg=optimize(p,round(budget*10),f'gw{target}',0.0)
                        gain=lineup(new,f'gw{target}')['score']-lineup(s,f'gw{target}')['score']
                        result.append({'Chip':'Free Hit','GW':target,'Gain estimasi':round(gain,2),'Catatan':msg})
                    if 'Wildcard' in chips:
                        new,msg=optimize(p,round(budget*10),'total',.15)
                        gain=sum(lineup(new,f'gw{g}')['score']-lineup(s,f'gw{g}')['score'] for g in gws)
                        result.append({'Chip':'Wildcard','GW':gws[0],'Gain estimasi':round(gain,2),'Catatan':msg+'; horizon tetap'})
                st.session_state.chip_result=result; st.session_state.chip_sig=signature
            except (ValueError,RuntimeError) as e: st.error(str(e))
        if st.session_state.get('chip_sig')==signature: st.dataframe(pd.DataFrame(st.session_state.chip_result),hide_index=True,width='stretch')
        st.caption('Simulasi individual di atas dipertahankan untuk perbandingan. Gunakan kalender di bawah agar tidak bentrok.')
        st.divider()
        st.subheader('Kalender chip terkoordinasi')
        st.write('Pilih chip yang tersedia di atas dan batas terakhir penggunaan setiap chip. Kalender dapat memilih tidak memakai chip apabila lebih baik disimpan di luar horizon.')
        expiry={c:st.selectbox(f'Batas GW {c}',gws,index=len(gws)-1,key='expiry_'+c) for c in chips}
        cal_sig=(tuple(sorted(s.id)),tuple(gws),budget,tuple(chips),tuple(expiry.items()),bool(use_ml),ml_count)
        if st.button('Optimasi kalender chip',type='primary',disabled=not bool(chips)):
            try:
                with st.spinner('Mencari kandidat squad FH/WC dan kalender chip (bisa sekitar 1 menit)…'):
                    st.session_state.calendar_result=calendar(s,p,gws,chips,round(budget*10),expiry)
                st.session_state.calendar_sig=cal_sig
            except (ValueError,RuntimeError) as e: st.error(str(e))
        if st.session_state.get('calendar_sig')==cal_sig:
            result=st.session_state.calendar_result
            a,b,c=st.columns(3); a.metric('Tanpa chip',result['baseline']); b.metric('Skenario chip',result['score']); c.metric('Gain',result['gain'])
            st.dataframe(result['schedule'],hide_index=True,width='stretch')
            st.download_button('Unduh kalender chip CSV',result['schedule'].to_csv(index=False).encode('utf-8-sig'),'kalender_chip.csv','text/csv')
            for label,ids in result['chip_squads'].items():
                with st.expander('Squad rekomendasi '+label):
                    table(p[p.id.isin(ids)],['name','club','pos','price']+[f'gw{g}' for g in gws])
            for note in result['notes']: st.caption(note)
            if result['failures']: st.warning('Beberapa kandidat solver gagal: '+ '; '.join(result['failures']))
        st.warning('Satu chip per GW, maksimal satu kali tiap jenis dalam horizon. FH hanya satu GW, WC bertahan. Simulasi chip terpisah dari transfer biasa dan mengasumsikan budget FH/WC tetap. Cek chip dan expiry aktual di akun FPL.')


elif page=='Intelligence Lab':
    st.header('Intelligence Lab • Machine learning lokal')
    st.write('Latih model HistGradientBoosting menggunakan riwayat pertandingan, tanpa API AI. Model dibandingkan dengan baseline rata-rata poin dari lima GW sebelumnya.')
    n=st.select_slider('Jumlah pemain sampel maksimum',options=[12,24,36,48],value=24)
    priority=st.multiselect('Pemain prioritas tambahan (maksimal 15)',p.sort_values('name').id.tolist(),format_func=player_label,max_selections=15)
    include=st.checkbox('Prioritaskan squad aktif',value=True)
    targets=choose_sample(p,n,(st.session_state.get('squad_ids',[]) if include else [])+priority)
    st.caption(f'{len(targets)} pemain dipilih. Sampel mencakup posisi berbeda; pemain prioritas dapat membuat sampel tidak representatif. Riwayat diambil hanya setelah tombol ditekan.')
    if mode=='FPL live':
        st.caption(f'GW selesai pada snapshot: {len(completed_events(bootstrap))}. Riwayat cache snapshot dipakai ulang; request baru berhenti jika 3 kegagalan berturut-turut. Dapat berlangsung beberapa menit.')
    if st.button('Latih dan uji model lokal',type='primary'):
        try:
            if mode=='Demo offline':
                training_bootstrap,histories=demo_histories(bootstrap,targets,stamp)
                missed=0
            else:
                training_bootstrap=bootstrap; histories={}; missed=0; consecutive=0
                progress=st.progress(0,text='Mengambil riwayat FPL…')
                for i,pid in enumerate(targets):
                    try:
                        raw=cached_history(pid); histories[pid]=raw.get('history',[]); consecutive=0
                    except (FPLAPIError,AttributeError):
                        missed+=1; consecutive+=1
                    progress.progress((i+1)/len(targets),text=f'Riwayat {i+1}/{len(targets)} · gagal {missed}')
                    if consecutive>=3: break
                    time.sleep(.2)
                progress.empty()
            with st.spinner('Menyusun fitur dan backtest kronologis…'):
                st.session_state.ml_bundle=train(training_bootstrap,histories,stamp)
            st.session_state.ml_revision=st.session_state.get('ml_revision',0)+1
            st.session_state.projection_cache.clear()
            st.session_state.ml_fetch_counts=(len(histories),len(targets),missed)
            for k in ['transfer_result','transfer_sig','multi_result','multi_sig','chip_result','chip_sig','calendar_result','calendar_sig']: st.session_state.pop(k,None)
            st.rerun()
        except (ValueError,RuntimeError,TypeError,KeyError) as e: st.error(f'Pelatihan belum berhasil: {e}. Heuristik atau model sebelumnya (jika ada) tetap dapat digunakan.')
    result=st.session_state.get('ml_bundle')
    if result:
        if mode=='Demo offline': st.warning('Model ini dilatih pada data FIKTIF. Tidak boleh dianggap bukti akurasi pada data nyata.')
        a,b,c=st.columns(3); a.metric('Baris historis',result['rows']); b.metric('Pemain berfitur',result['players']); c.metric('GW latih awal',result['train_gw'])
        if result['accepted']: st.success('Lolos gerbang MAE dibanding baseline pada validasi dan uji akhir. ML dapat digunakan untuk pemain yang punya riwayat cukup.')
        else: st.warning('Tidak lolos gerbang akurasi: ML tetap tersedia untuk evaluasi, tetapi proyeksi aktif memakai heuristik.')
        st.dataframe(result['metrics'].round(3),hide_index=True,width='stretch')
        st.caption('MAE/RMSE dalam poin per fixture; lebih kecil lebih baik. Baseline memakai rata-rata poin per fixture dari lima GW historis. Gerbang ini tidak membuktikan ML lebih baik dari rumus heuristik V1.5 yang berbeda.')
        counts=st.session_state.get('ml_fetch_counts')
        if counts: st.caption(f'Riwayat berhasil: {counts[0]}/{counts[1]}; kesalahan request: {counts[2]} (jika berhenti awal, sisa tidak diminta).')
        t=result['test_rows']; plot=t.groupby('gw')[['target','ML','Baseline']].mean().rename(columns={'target':'Aktual'})
        st.line_chart(plot)
        st.download_button('Unduh hasil uji CSV',t.to_csv(index=False).encode('utf-8-sig'),'fpl_backtest.csv','text/csv')
        st.caption('Pelatihan → validasi → uji akhir secara urut GW. Label yang dimainkan setelah batas split dikeluarkan. Uji akhir ikut menentukan keputusan deploy, bukan estimasi independen setelah seleksi. Model final dilatih ulang pada data yang tersedia. Refresh snapshot membatalkan model lama; latih ulang jika diperlukan.')
    else: st.info('Belum ada model pada snapshot ini. Mode heuristik tetap bekerja tanpa training.')
    st.caption('Data historis dari API dapat dikoreksi setelah pertandingan; waktu tersedia diperkirakan kickoff + 3 jam. Posisi saat ini dan roster saat ini dapat menimbulkan bias historis. Penyesuaian FDR/ketersediaan saat forecast belum tervalidasi dalam backtest.')

elif page=='Analisis risiko':
    st.header('Analisis risiko pemain')
    st.write('Bandingkan status ketersediaan resmi FPL dengan menit bermain historis. Riwayat pemain diisi setelah training di Intelligence Lab; tanpa riwayat, risiko menit belum diketahui.')
    a,b,c=st.columns(3)
    pp=a.multiselect('Posisi',list(SIZE),default=list(SIZE))
    risklabels=b.multiselect('Kategori risiko',sorted(p.risk.unique().tolist()),default=sorted(p.risk.unique().tolist()))
    sort=c.selectbox('Urutkan',['Risiko tertinggi','Proyeksi tertinggi'])
    view=p[p.pos.isin(pp)&p.risk.isin(risklabels)].sort_values('risk_index' if sort=='Risiko tertinggi' else 'next',ascending=False)
    table(view,['name','club','pos','price','availability','recent_minutes','start_rate','pts3','pts5','pts10','risk','risk_index','next','model'])
    st.caption('Indeks risiko 0–100: 65% ketidaktersediaan FPL dan 35% proporsi laga di bawah 60 menit pada lima GW historis. Tanpa riwayat, indeks kosong; gunakan status FPL. Tidak memprediksi diagnosis atau alasan rotasi.')

else:
    st.header('Metodologi dan batasan')
    st.markdown('''- **Skor:** gabungan 55% poin per penampilan + 45% form, dengan shrinkage ke baseline posisi untuk sampel menit kecil; skala menit, FDR, kandang/tandang dan ketersediaan menyesuaikan estimasi. Semua proyeksi dibulatkan.
- **Multi-GW:** data fixture aktual yang belum dimulai; blank = 0, double = penjumlahan tiap fixture. Ketersediaan pemain meragukan diasumsikan pulih sebagian pada GW jauh (bukan data medis).
- **Solver:** SciPy MILP memeriksa batas posisi/klub/anggaran dan mencari XI + captain + bobot bench terbaik; ada time limit dan toleransi 0,5%.
- **Machine learning lokal:** HistGradientBoostingRegressor dengan fitur historis lag 3/5/10 GW, split waktu dan gerbang MAE terhadap baseline. Hanya pemain tercakup memakai ML jika lulus. FDR dan ketersediaan diterapkan di masa depan sebagai penyesuaian heuristik, bukan bagian backtest.
- **Perencanaan:** beam search transfer berurutan dan kalender chip tanpa bentrok; kandidat terbatas, harga statis, skenario transfer dan chip terpisah. Tidak menjamin hasil optimal global.
- **Data:** FPL API publik, read-only. Tidak ada API berbayar atau login. Impor tim hanya snapshot GW publik.
- **Refresh:** manual. Cache proyeksi terbatas 4 kombinasi per sesi, cache riwayat 96 pemain per snapshot; refresh sukses atau berganti sumber menghapus cache. Saat gagal, snapshot terakhir diberi peringatan. Data demo fiktif untuk pengujian.
- **Privasi:** ID tim hanya dikirim ke FPL ketika kamu menekan impor. Tidak ada database akun atau password.
- **Aturan:** [Panduan resmi FPL](https://fantasy.premierleague.com/en/help). Periksa perubahan aturan, chip, saldo, dan warna status pemain sebelum mengambil keputusan.
''')
