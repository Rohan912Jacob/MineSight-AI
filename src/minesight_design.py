"""Small, self-contained vector assets and styling for the MineSight workspace."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from html import escape
import math
import random

import streamlit as st


ICONS = {
    "chat": "M21 11a9 9 0 0 1-9 9H4l1.7-3A9 9 0 1 1 21 11Z M8 10h8 M8 14h5",
    "analytics": "M4 20V9h4v11Z M10 20V4h4v16Z M16 20v-7h4v7Z",
    "explore": "M13 3H5v18h8 M13 3v5h5l-5-5 M20 15a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z M19 18l3 3 M8 11h2 M8 15h1",
    "documents": "M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18",
    "compare": "M4 7h16l-4-4 M20 17H4l4 4 M20 7l-4 4 M4 17l4-4",
    "share": "M10 3a9 9 0 1 0 11 11H10Z M14 2v8h8a9 9 0 0 0-8-8Z",
    "growth": "M3 18l6-6 4 3 8-10 M14 5h7v7",
    "project": "M3 8l9-5 9 5-9 5-9-5Z M3 12l9 5 9-5 M3 16l9 5 9-5",
    "arrow": "M6 18 18 6M7 6h11v11",
    "upload": "M12 16V3m-5 5 5-5 5 5 M4 15v5h16v-5",
    "plus": "M12 5v14M5 12h14",
    "export": "M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5",
    "library": "M4 4h4v16H4z M11 4v16 M15 5l5 14",
}


def icon(name, colour="#A5B3C5", size=20):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="0 0 24 24" fill="none" stroke="{colour}" stroke-width="1.75" '
            f'stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[name]}"/></svg>')


def uri(svg):
    return 'url("data:image/svg+xml,' + quote(svg,safe="") + '")'


LOGO = """<svg xmlns="http://www.w3.org/2000/svg" width="39" height="39" viewBox="0 0 40 40" fill="none" aria-hidden="true">
    <path fill="#FFB461" d="M1 31 16 5l6 10-4 7-2-4-8 13Z"/>
    <path fill="#F08138" d="m12 31 13-22 14 22h-8l-6-10-6 10Z"/>
    <path fill="#FFD39B" d="m22 31 3-5 3 5Z"/></svg>"""


def brand():
    st.html('<div class="ms-brand"><span>MineSight <b>AI</b></span></div>')


@lru_cache(maxsize=1)
def landscape():
    """Render a layered, terraced mine with haul roads and a headframe."""
    rng = random.Random(527)
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="320" viewBox="0 0 1000 320">
    <defs>
    <radialGradient id="sky" cx="72%" cy="61%" r="68%">
      <stop stop-color="#ffac59"/><stop offset=".22" stop-color="#a95431"/>
      <stop offset=".5" stop-color="#493333"/><stop offset="1" stop-color="#15202b"/>
    </radialGradient>
    <linearGradient id="sun" x2="0" y2="1"><stop stop-color="#ffe5a6"/><stop offset="1" stop-color="#ff9947"/></linearGradient>
    <linearGradient id="road"><stop stop-color="#424453"/><stop offset=".62" stop-color="#e08848"/><stop offset="1" stop-color="#915132"/></linearGradient>
    </defs><rect width="1000" height="320" fill="url(#sky)"/>
    <circle cx="720" cy="133" r="64" fill="url(#sun)"/>''']
    for i in range(22):
        x = rng.randrange(430,1000)
        y = rng.randrange(28,156)
        out.append(f'<path d="M{x} {y}h{rng.randrange(16,145)}" stroke="#ffe5c0" opacity=".14"/>')
    for n,(fill,edge) in enumerate([("#9b563e","#d88a56"),("#683c34","#b36743"),
                                     ("#432f31","#a06143"),("#282731","#785042")]):
        points = []
        for i in range(251):
            x=i*4
            y=124+n*24 + 16*math.sin(i/17+2*n) + 9*math.cos(i/7+n) + rng.uniform(-3,3)
            y += (32 if n<2 else 12)*math.exp(-((x-710)/95)**2)
            points.append((x, round(y)))
        ridge = " ".join(f"{x},{y}" for x,y in points)
        out.append(f'<polygon points="0,320 {ridge} 1000,320" fill="{fill}"/>')
        for j in range(5,249,3):
            x,y=points[j]
            out.append(f'<path d="M{x} {y}l{-rng.randrange(5,38)} {rng.randrange(12,54)} 9 -6Z" fill="{edge}" opacity=".29"/>')
    # Far benches with a sweeping switchback.
    for i in range(8):
        y=170+13*i
        out.append(f'<path d="M300 {y-42} Q605 {y+10} 735 {y}T1000 {y-34}V320H300Z" fill="#352830"/>')
        out.append(f'<path d="M300 {y-42} Q605 {y+10} 735 {y}T1000 {y-34}" stroke="url(#road)" stroke-width="3" fill="none"/>')
    out.append('''<path d="M1000 130 928 146 905 156 855 160 826 174 763 181 747 197 802 203 785 217 875 231 1000 202Z" fill="#24242a"/>
    <g stroke="#1a1e25" fill="#1a1e25">
    <path d="M802 176 845 142H901L958 161V165L899 147H847L804 180Z"/>
    <path d="M857 163 865 93H880L895 164H888L876 102H869L863 163Z"/>
    <path d="M861 97V87H881V97ZM875 90 909 158H905L872 92Z"/>
    <path fill="none" stroke-width="2" d="m865 103 17 17h-19l20 21h-22l22-21-18 0 14-17M847 144v23m-12-16v22m63-30v20m22-12v12"/>
    <circle cx="870" cy="86" r="5" fill="none" stroke-width="2"/>
    <path fill="none" d="M870 81 800 172M870 84 813 170M869 80l55 76"/>
    <path d="M925 152v-14h19v12M949 145v-16h24v16"/>
    </g>''')
    for i in range(9):
        y=158+i*18
        x=505+i*10
        out.append(f'<path d="M50 {y-40} L{x} {y}l45 13 75 9 40 15-35 15-130 10L50 360Z" fill="#18212a" stroke="#614034" stroke-width="2"/>')
    for i in range(8):
        y=180+i*18
        x=760-i*24
        out.append(f'<path d="M1010 {y-17} Q940 {y-4} 907 {y+5}T{x} {y+26} Q{x-55} {y+37} {x+7} {y+45}L1010 {y+80}Z" fill="#171f29" stroke="#784535" stroke-width="2"/>')
    out.append('<path d="M0 300 348 227 484 259 512 262 592 279 685 320H0Z" fill="#121c26"/></svg>')
    return "".join(out)


def hero():
    st.html("""<section class="ms-hero">
      <div class="ms-kicker">Mining intelligence</div>
      <div class="ms-title">Ask MineSight<span>.</span></div>
      <p>Compare operations, trace production figures and explore the reports behind them.</p>
    </section>""")


def kicker(text):
    st.html('<div class="ms-kicker">'+escape(text)+'</div>')


def style(page, cards):
    css = Path(__file__).with_name("minesight.css").read_text(encoding="utf-8")
    css += '.ms-hero{background-image:linear-gradient(90deg,#15202b 0%,#15202b 26%,#15202bdb 41%,#15202b00 73%),'+uri(landscape())+';}'
    for name in ("chat","analytics","explore","documents","plus","export","upload"):
        colour = "#FFB56D" if page==name else "#A4B6C9"
        css += f'.st-key-ms_{name} button:before{{background-image:{uri(icon(name,colour))}}}'
    for name, colour in cards.items():
        css += (f'.st-key-ms_card_{name} button:before{{background-color:{colour}16;'
                f'background-image:{uri(icon(name,colour,21))};}}')
    css += '.ms-grid button:after,.st-key-ms_grid button:after{background-image:'+uri(icon("arrow","#90A0B4",17))+';}'
    css += ".ms-brand:before{background-image:"+uri(LOGO)+";}"
    if (st.get_option("theme.base") or getattr(getattr(st.context,"theme",None),"type","dark")) == "dark":
        css += """
        .stApp,[data-testid="stBottom"]>div{background-color:#0b121c;color:#edf2fa}
        [data-testid="stChatInput"]{background:#151f2e;border-color:#344358}
        .st-key-ms_grid button{background:#131e2b;border-color:#29394a}
        .st-key-ms_grid button p{color:#b0c2d6;opacity:1}
        .st-key-ms_grid button strong{color:#eef4fd}
        [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]){background:#152031}
        """
    css += '[data-testid="stChatMessageAvatarAssistant"]{background:#192637 '+uri(LOGO)+' center/76% no-repeat!important;}'
    st.html("<style>"+css+"</style>")
