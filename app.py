"""RETROFEVER buzzer - BCA KCU Indrapura
Player : https://<app-url>/?table=5      (or open the app and pick a table)
Admin  : https://<app-url>/?mode=admin   (PIN-protected, shown on the stage screen)
"""
import math
import os
import threading
import time

import streamlit as st

# ---------- palette (from the Retro Fever assets) ----------
NAVY, PURPLE, DEEP = "#161040", "#4F338F", "#2B1B4E"
PINK, ORANGE, YELLOW, CYAN = "#F0307F", "#F7941D", "#FCD536", "#14B8C8"

mode = st.query_params.get("mode", "player")
IS_ADMIN = mode == "admin"
st.set_page_config(
    page_title="Retro Fever",
    page_icon="🕹️",
    layout="wide" if IS_ADMIN else "centered",
    initial_sidebar_state="collapsed",
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Press+Start+2P&family=Montserrat:ital,wght@0,500;0,700;1,800&display=swap');
html, body, .stApp {{ font-family: 'Montserrat', sans-serif; }}
.stApp {{ background: linear-gradient(180deg, #1b0f3a 0%, {PURPLE} 62%, {DEEP} 100%); }}
.stApp::before {{
  content: ""; position: fixed; left: 0; right: 0; bottom: 0; height: 32vh; z-index: 0;
  pointer-events: none; opacity: .22;
  background-image: linear-gradient({PINK} 1px, transparent 1px), linear-gradient(90deg, {PINK} 1px, transparent 1px);
  background-size: 52px 52px;
  -webkit-mask-image: linear-gradient(transparent, #000); mask-image: linear-gradient(transparent, #000);
}}
footer, [data-testid="stToolbar"] {{ display: none; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.rf-kicker {{ text-align: center; font-weight: 700; font-style: italic; color: {PINK}; font-size: 1.1rem; margin: 0; }}
.rf-brand {{ text-align: center; font-weight: 800; font-style: italic; color: {ORANGE};
  font-size: clamp(1.8rem, 6vw, 3.2rem); line-height: 1.05; margin: 0 0 .3rem; }}
.rf-title {{ text-align: center; font-family: 'Press Start 2P', monospace; color: #F9A27A;
  font-size: clamp(1.1rem, 4.5vw, 2rem); margin: .2rem 0 1.2rem; }}
.rf-card {{ background: {NAVY}; border: 3px solid {PINK}; border-radius: 18px;
  padding: 1.2rem 1.4rem; margin: .8rem 0; text-align: center; }}
.rf-label {{ color: #cbbcf5; font-weight: 700; font-size: clamp(.9rem, 2.5vw, 1.2rem); }}
.rf-time {{ font-family: 'Press Start 2P', monospace; font-size: clamp(2rem, 9vw, 5rem); margin: .6rem 0; }}
.rf-sub {{ color: #cbbcf5; font-size: 1rem; }}
.rf-badge {{ display: inline-block; background: {ORANGE}; color: {NAVY}; font-family: 'Press Start 2P', monospace;
  padding: .6rem 1rem; border-radius: 10px; font-size: 1rem; }}
.rf-row {{ display: flex; justify-content: space-between; gap: 1rem; padding: .55rem .2rem;
  border-bottom: 1px solid rgba(166,108,255,.35); font-size: 1.15rem; color: #fff; }}
.rf-row:last-child {{ border-bottom: 0; }}
.rf-row b {{ color: {YELLOW}; }}
.rf-row .dim {{ color: #cbbcf5; }}
.st-key-bigbtn button {{ height: 34vh; min-height: 190px; border-radius: 24px; border: 4px solid {YELLOW};
  background: linear-gradient(180deg, {ORANGE}, {PINK}); box-shadow: 0 8px 0 #8d1b50; }}
.st-key-bigbtn button p {{ font-family: 'Press Start 2P', monospace; font-size: clamp(1.6rem, 8vw, 3rem); color: #fff; }}
.st-key-bigbtn button:active {{ transform: translateY(6px); box-shadow: 0 2px 0 #8d1b50; }}
.st-key-bigbtn button:disabled {{ background: #3b2a6b; border-color: #6a55a8; box-shadow: none; }}
.st-key-bigbtn button:disabled p {{ color: #8f80bf; }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------- shared game state (one object shared by every browser session) ----------
class Game:
    def __init__(self):
        self.mutex = threading.Lock()
        self.tables = 15
        self.reset()

    def reset(self):
        self.start = self.unlock = self.end = None
        self.presses = []  # {"table": int, "t": epoch seconds, set by the server}
        self.scores = {}   # table -> number of correct answers (entered by admin)

    def begin(self, tables, duration_min, lock_min):
        with self.mutex:
            self.reset()
            now = time.time()
            self.tables = tables
            self.start, self.unlock, self.end = now, now + lock_min * 60, now + duration_min * 60

    def phase(self, now=None):
        now = now or time.time()
        if self.start is None:
            return "idle"
        if now >= self.end:
            return "ended"
        return "locked" if now < self.unlock else "open"

    def press(self, table):
        now = time.time()  # server-side timestamp, taken the moment the click arrives
        with self.mutex:
            if self.phase(now) != "open" or any(p["table"] == table for p in self.presses):
                return
            self.presses.append({"table": table, "t": now})

    def ordered(self):
        return sorted(self.presses, key=lambda p: p["t"])

    def final(self):  # most correct answers first, then fastest
        return sorted(self.presses, key=lambda p: (-self.scores.get(p["table"], 0), p["t"]))

    def rank_of(self, table):
        for i, p in enumerate(self.ordered(), 1):
            if p["table"] == table:
                return i
        return None


@st.cache_resource
def get_game():
    return Game()


def mmss(seconds):
    s = max(0, math.ceil(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


def card(label, value="", sub="", color=YELLOW):
    st.markdown(
        f'<div class="rf-card"><div class="rf-label">{label}</div>'
        f'<div class="rf-time" style="color:{color}">{value}</div><div class="rf-sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def header():
    st.markdown(
        '<p class="rf-kicker">BCA KCU</p><p class="rf-brand">INDRAPURA</p><p class="rf-title">RETROFEVER</p>',
        unsafe_allow_html=True,
    )


# ---------- player ----------
@st.fragment(run_every=0.5)
def player_view(table):
    g = get_game()
    now = time.time()
    ph = g.phase(now)
    rank = g.rank_of(table)

    if rank:
        card("✓ JAWABAN TERKIRIM", f"#{rank}", f"Meja {table} menekan di urutan ke-{rank}", color=CYAN)
    elif ph == "idle":
        card("Menunggu permainan dimulai", "--:--", "Layar akan berubah otomatis")
    elif ph == "locked":
        card("Tombol aktif dalam", mmss(g.unlock - now), f"Sisa waktu permainan {mmss(g.end - now)}")
    elif ph == "open":
        card("Sisa waktu", mmss(g.end - now), "Tekan hanya saat TTS meja Anda sudah selesai", color=ORANGE)
    else:
        card("Waktu habis", "00:00", "Permainan selesai", color=PINK)

    if not rank:
        with st.container(key="bigbtn"):
            st.button("TEKAN!", key="press", disabled=ph != "open", use_container_width=True,
                      on_click=g.press, args=(table,))


def player_page():
    header()
    g = get_game()
    table = st.query_params.get("table")
    if not (table and table.isdigit()):
        st.markdown('<div class="rf-card"><div class="rf-label">Pilih nomor meja Anda</div></div>', unsafe_allow_html=True)
        choice = st.selectbox("Nomor meja", range(1, g.tables + 1), label_visibility="collapsed")
        if st.button("Masuk", type="primary", use_container_width=True):
            st.query_params["table"] = str(choice)
            st.rerun()
        return
    table = int(table)
    st.markdown(f'<div style="text-align:center"><span class="rf-badge">No. MEJA {table}</span></div>', unsafe_allow_html=True)
    player_view(table)
    if st.button("Ganti meja", type="tertiary"):
        del st.query_params["table"]
        st.rerun()


# ---------- admin ----------
def admin_pin():
    try:
        return str(st.secrets["ADMIN_PIN"])
    except Exception:
        return os.environ.get("ADMIN_PIN", "1234")


def set_score(table, key):
    get_game().scores[table] = st.session_state[key]


@st.fragment(run_every=2)
def scoring():
    g = get_game()
    st.subheader("Penilaian")
    if not g.presses:
        st.caption("Belum ada meja yang menekan tombol.")
    for p in g.ordered():
        key = f"sc{p['table']}_{g.start}"
        st.number_input(f"Meja {p['table']} - jawaban benar", 0, 200, 0, key=key,
                        on_change=set_score, args=(p["table"], key))


@st.fragment(run_every=0.5)
def admin_view():
    g = get_game()
    now = time.time()
    ph = g.phase(now)
    header()

    if ph == "idle":
        card("Siap dimulai", "--:--", "Atur waktu lalu tekan Mulai di panel kiri (panah di pojok kiri atas)")
    elif ph == "locked":
        card("Tombol pemain aktif dalam", mmss(g.unlock - now), f"Sisa waktu permainan {mmss(g.end - now)}")
    elif ph == "open":
        card("Sisa waktu", mmss(g.end - now), "Tombol pemain sudah aktif", color=ORANGE)
    else:
        card("Waktu habis", "00:00", "", color=PINK)

    ps = g.ordered()
    if not ps:
        if ph == "open":
            card("Menunggu meja tercepat...", "?", "", color=CYAN)
        return

    first = ps[0]
    card("Tercepat menekan", f"MEJA {first['table']}", f"{len(ps)} dari {g.tables} meja sudah menekan", color=CYAN)

    if g.scores:
        w = g.final()[0]
        card("🏆 Pemenang (benar terbanyak, lalu tercepat)", f"MEJA {w['table']}",
             f"{g.scores.get(w['table'], 0)} jawaban benar", color=YELLOW)

    rows = ""
    for i, p in enumerate(ps, 1):
        since = p["t"] - g.start
        delta = "" if i == 1 else f"+{p['t'] - first['t']:.2f} dtk"
        score = f"{g.scores[p['table']]} benar" if p["table"] in g.scores else ""
        rows += (f'<div class="rf-row"><span class="dim">#{i}</span><b>MEJA {p["table"]}</b>'
                 f'<span class="dim">{int(since) // 60:02d}:{since % 60:04.1f}</span>'
                 f'<span class="dim">{delta}</span><span>{score}</span></div>')
    st.markdown(f'<div class="rf-card" style="text-align:left">{rows}</div>', unsafe_allow_html=True)


def admin_page():
    if not st.session_state.get("admin_ok"):
        header()
        pin = st.text_input("PIN admin", type="password")
        if pin:
            if pin == admin_pin():
                st.session_state["admin_ok"] = True
                st.rerun()
            else:
                st.error("PIN salah.")
        return

    g = get_game()
    with st.sidebar:
        st.header("Kontrol")
        duration = st.number_input("Durasi permainan (menit)", 1, 180, 15)
        lock = st.number_input("Tombol aktif setelah (menit)", 0, 179, 5)
        tables = st.number_input("Jumlah meja", 1, 100, g.tables)
        a, b = st.columns(2)
        if a.button("▶ Mulai", type="primary", use_container_width=True):
            if lock >= duration:
                st.error("Waktu aktif tombol harus lebih kecil dari durasi.")
            else:
                g.begin(int(tables), int(duration), int(lock))
        if b.button("■ Reset", use_container_width=True):
            g.reset()
        st.divider()
        scoring()
    admin_view()


(admin_page if IS_ADMIN else player_page)()
