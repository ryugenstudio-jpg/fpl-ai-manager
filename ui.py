"""UI HTML builders; all API-derived text is escaped. No remote assets or scripts."""
from html import escape
from pathlib import Path

CSS=Path(__file__).resolve().parent/'assets'/'dashboard.css'
def styles():
    return '<style>'+CSS.read_text(encoding='utf-8')+'</style>'
def esc(x): return escape(str(x),quote=True)
def stat(label,value):
    return f'<div class="fpl-stat"><div class="fpl-stat-label">{esc(label)}</div><div class="fpl-stat-value">{esc(value)}</div></div>'
def hero(gw,player_count,horizon,label,source,stamp,deadline,highest):
    demo=source=='Demo offline'
    title=f'Gameweek {gw}' if gw is not None else 'Belum ada deadline'
    stats=[('Pemain',player_count),('Horizon',f'{horizon} GW'),('Proyeksi tertinggi',f'{highest:.2f} pts'),('Model aktif',label)]
    return ('<section class="fpl-hero" aria-label="Ringkasan gameweek">'
            '<div class="fpl-hero-top"><div><div class="fpl-kicker">Pusat analisis gameweek</div>'
            f'<div class="fpl-title">{esc(title)}</div><p class="fpl-sub">Deadline: {esc(deadline or "Belum tersedia")}</p>'
            f'<p class="fpl-sub">Snapshot {esc(stamp[:19])} UTC</p></div>'
            f'<span class="fpl-badge{" demo" if demo else ""}">{esc(source)}</span></div>'
            f'<div class="fpl-grid">{"".join(stat(a,b) for a,b in stats)}</div></section>')
def strip(gw,source,label,stamp):
    return '<div class="fpl-strip">'+''.join(f'<span>{esc(x)}</span>' for x in [f'GW {gw}' if gw is not None else 'GW belum tersedia',source,label,f'Snapshot {stamp[:16]} UTC'])+'</div>'
def card(row,col,captain,vice):
    player_id=int(row.id)
    role='C' if player_id==captain else 'VC' if player_id==vice else ''
    cls=' captain' if role=='C' else ''
    badge=f'<span class="fpl-role{" vice" if role=="VC" else ""}" aria-label="{"Captain" if role=="C" else "Vice captain"}">{role}</span>' if role else ''
    return (f'<div class="fpl-player{cls}" data-player-id="{player_id}">'
            f'<div class="fpl-jersey">{esc(row.pos)}{badge}</div>'
            f'<div class="fpl-name">{esc(row["name"])}</div>'
            f'<div class="fpl-club">{esc(row.club)}</div>'
            f'<div class="fpl-points">{float(row[col]):.2f} pts</div></div>')
def pitch_html(line,col):
    """Starting XI from the actual lineup engine. No placeholder athletes."""
    captain=int(line['captain'].id); vice=int(line['vice'].id)
    rows=[]
    for position in ('GK','DEF','MID','FWD'):
        group=line['xi'].loc[line['xi'].pos==position]
        if not group.empty:
            rows.append('<div class="fpl-pitch-row" aria-label="'+position+'">'+''.join(card(row,col,captain,vice) for _,row in group.iterrows())+'</div>')
    return ('<div class="fpl-pitch" role="group" aria-label="Lapangan Starting XI, formasi '+esc(line['formation'])+'">'
        '<div class="fpl-midline"></div><div class="fpl-circle"></div><div class="fpl-box top"></div><div class="fpl-box bottom"></div>'
        +''.join(rows)+'</div>')
def bench_html(line,col):
    return '<div class="fpl-bench" role="group" aria-label="Empat pemain cadangan">'+''.join(card(row,col,-1,-1) for _,row in line['bench'].iterrows())+'</div>'
