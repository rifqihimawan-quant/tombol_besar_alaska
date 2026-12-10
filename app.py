"""RETROFEVER buzzer - BCA KCU Indrapura
Player : https://<app-url>/?table=5      (or open the app and pick a table)
Admin  : https://<app-url>/?mode=admin   (PIN-protected, shown on the stage screen)
"""
import hashlib
import inspect
import math
import os
import threading
import time

import streamlit as st

# ---------- palette (from the Retro Fever assets) ----------
NAVY, PURPLE, DEEP = "#161040", "#4F338F", "#2B1B4E"
PINK, ORANGE, YELLOW, CYAN = "#F0307F", "#F7941D", "#FCD536", "#14B8C8"
TABLES = 30  # tables numbered 1-30

mode = st.query_params.get("mode", "player")
IS_ADMIN = mode == "admin"
st.set_page_config(
    page_title="Retro Fever",
    page_icon="🕹️",
    layout="wide" if IS_ADMIN else "centered",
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
.rf-clocks {{ display: flex; gap: .8rem; }}
.rf-clocks .rf-card {{ flex: 1; min-width: 0; padding: 1rem .6rem; }}
.rf-clocks .rf-time {{ font-size: clamp(1.1rem, 5.5vw, 3.2rem); }}
.rf-clocks.big .rf-time {{ font-size: clamp(1.5rem, 5vw, 6rem); }}
[class*="st-key-bigbtn"] button {{ height: 34vh; min-height: 190px; border-radius: 24px; border: 4px solid {YELLOW};
  background: linear-gradient(180deg, {ORANGE}, {PINK}); box-shadow: 0 8px 0 #8d1b50; }}
[class*="st-key-bigbtn"] button p {{ font-family: 'Press Start 2P', monospace; font-size: clamp(1.6rem, 8vw, 3rem); color: #fff; }}
[class*="st-key-bigbtn"] button:active {{ transform: translateY(6px); box-shadow: 0 2px 0 #8d1b50; }}
[class*="st-key-bigbtn"] button:disabled {{ background: #3b2a6b; border-color: #6a55a8; box-shadow: none; }}
[class*="st-key-bigbtn"] button:disabled p {{ color: #8f80bf; }}
.st-key-bigbtn-locked button {{ flex-direction: column; gap: .5rem; }}
.st-key-bigbtn-locked button::before {{ content: "TOMBOL AKTIF DALAM"; font-family: 'Montserrat', sans-serif;
  font-weight: 700; font-size: clamp(1rem, 4.6vw, 1.5rem); color: #cbbcf5; }}
.st-key-bigbtn-locked button p, .st-key-bigbtn-locked button:disabled p {{
  font-size: clamp(2.4rem, 14vw, 4.8rem); color: {YELLOW}; }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------- shared game state (one object shared by every browser session) ----------
class Game:
    def __init__(self):
        self.mutex = threading.Lock()
        self.reset()

    def reset(self):
        self.start = self.unlock = self.end = None
        self.presses = []  # {"table": int, "t": epoch seconds, set by the server}
        self.scores = {}   # table -> number of correct answers (entered by admin)

    def begin(self, duration_s, lock_s):
        with self.mutex:
            self.reset()
            now = time.time()
            self.start, self.unlock, self.end = now, now + lock_s, now + duration_s

    def adjust(self, seconds):  # add/remove time while the game is running
        with self.mutex:
            if self.phase() in ("locked", "open"):
                new_end = self.end + seconds
                if new_end > max(time.time(), self.unlock) + 1:
                    self.end = new_end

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


# The game object is cached across reruns. Keying the cache on the class source means a
# redeploy with new code automatically gets a fresh Game, instead of an old cached one
# that is missing the new methods.
GAME_SIG = hashlib.md5(inspect.getsource(Game).encode()).hexdigest()


@st.cache_resource
def _make_game(signature):
    return Game()


def get_game():
    return _make_game(GAME_SIG)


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


# ---------- clocks: both screens read the same server timestamps ----------
def clocks(g, now, ph, big=False):
    if ph == "idle":
        a, b = ("Tombol aktif dalam", "--:--", "", YELLOW), ("Sisa waktu", "--:--", "", ORANGE)
    elif ph == "locked":
        a = ("Tombol aktif dalam", mmss(g.unlock - now), "tombol terkunci", YELLOW)
        b = ("Sisa waktu", mmss(g.end - now), "", ORANGE)
    elif ph == "open":
        a = ("Tombol pemain", "AKTIF", "boleh menekan", CYAN)
        b = ("Sisa waktu", mmss(g.end - now), "", ORANGE)
    else:
        a = ("Tombol pemain", "TUTUP", "", PINK)
        b = ("Sisa waktu", "00:00", "waktu habis", PINK)
    html = "".join(
        f'<div class="rf-card"><div class="rf-label">{l}</div><div class="rf-time" style="color:{c}">{v}</div>'
        f'<div class="rf-sub">{sub}&nbsp;</div></div>' for l, v, sub, c in (a, b))
    st.markdown(f'<div class="rf-clocks{" big" if big else ""}">{html}</div>', unsafe_allow_html=True)


def hint(text):
    st.markdown(f'<p class="rf-sub" style="text-align:center">{text}</p>', unsafe_allow_html=True)


# ---------- player ----------
HINTS = {"idle": "Menunggu admin memulai permainan",
         "locked": "Tombol belum aktif, tunggu hitung mundur selesai",
         "open": "Tekan hanya saat TTS meja Anda sudah selesai",
         "ended": "Waktu habis"}


@st.fragment(run_every=0.5)
def player_view(table):
    g = get_game()
    now = time.time()
    ph = g.phase(now)
    rank = g.rank_of(table)

    left = {"idle": "--:--", "ended": "00:00"}.get(ph) or mmss(g.end - now)
    card("Sisa waktu", left, "", color=PINK if ph == "ended" else ORANGE)

    if rank:
        card("✓ JAWABAN TERKIRIM", f"#{rank}", f"Meja {table} menekan di urutan ke-{rank}", color=CYAN)
        return
    # while locked, the button itself shows the "unlocks in" countdown
    label = mmss(g.unlock - now) if ph == "locked" else {"idle": "MENUNGGU", "open": "TEKAN!", "ended": "SELESAI"}[ph]
    with st.container(key=f"bigbtn-{ph}"):
        st.button(label, key="press", disabled=ph != "open", use_container_width=True,
                  on_click=g.press, args=(table,))
    hint(HINTS[ph])


def player_page():
    header()
    t = st.query_params.get("table")
    if not (t and t.isdigit() and 1 <= int(t) <= TABLES):
        st.markdown('<div class="rf-card"><div class="rf-label">Pilih nomor meja Anda</div></div>', unsafe_allow_html=True)
        choice = st.selectbox("Nomor meja", range(1, TABLES + 1), label_visibility="collapsed")
        if st.button("Masuk", type="primary", use_container_width=True):
            st.query_params["table"] = str(choice)
            st.rerun()
        return
    table = int(t)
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
    st.markdown("**Penilaian (jumlah jawaban benar)**")
    if not g.presses:
        st.caption("Belum ada meja yang menekan tombol.")
    for p in g.ordered():
        key = f"sc{p['table']}_{g.start}"
        st.number_input(f"Meja {p['table']}", 0, 200, 0, key=key, on_change=set_score, args=(p["table"], key))


@st.fragment(run_every=0.5)
def admin_view():
    g = get_game()
    now = time.time()
    ph = g.phase(now)
    clocks(g, now, ph, big=True)

    if ph == "idle":
        hint("Atur waktu di panel pengaturan di atas, lalu tekan Mulai")
        return
    ps = g.ordered()
    if not ps:
        if ph == "open":
            card("Menunggu meja tercepat...", "?", "", color=CYAN)
        return

    first = ps[0]
    card("Tercepat menekan", f"MEJA {first['table']}", f"{len(ps)} dari {TABLES} meja sudah menekan", color=CYAN)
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
    header()
    if not st.session_state.get("admin_ok"):
        pin = st.text_input("PIN admin", type="password")
        if pin:
            if pin == admin_pin():
                st.session_state["admin_ok"] = True
                st.rerun()
            else:
                st.error("PIN salah.")
        return

    g = get_game()
    running = g.phase() in ("locked", "open")
    admin_view()  # stage display first; the settings panel sits below it
    st.markdown('<div style="height:3rem"></div>', unsafe_allow_html=True)
    with st.expander("⚙ Pengaturan waktu & kontrol", expanded=not running):
        st.markdown("**Durasi permainan**")
        c = st.columns(2)
        dm = c[0].number_input("Menit", 0, 180, 15, key="dur_m")
        ds = c[1].number_input("Detik", 0, 59, 0, key="dur_s")
        st.markdown("**Tombol pemain aktif setelah**")
        c = st.columns(2)
        lm = c[0].number_input("Menit", 0, 179, 5, key="lock_m")
        ls = c[1].number_input("Detik", 0, 59, 0, key="lock_s")
        duration, lock = int(dm * 60 + ds), int(lm * 60 + ls)

        a, b = st.columns(2)
        if a.button("▶ Mulai", type="primary", use_container_width=True, disabled=running):
            if duration <= 0 or lock >= duration:
                st.error("Waktu aktif tombol harus lebih kecil dari durasi permainan.")
            else:
                g.begin(duration, lock)
                st.rerun()
        if b.button("■ Reset", use_container_width=True):
            g.reset()
            st.rerun()
        if running:
            st.caption("Permainan berjalan. Tekan Reset dulu jika ingin mengulang.")
            st.markdown("**Ubah sisa waktu (langsung terlihat di semua layar)**")
            c = st.columns(2)
            if c[0].button("+1 menit", use_container_width=True):
                g.adjust(60)
                st.rerun()
            if c[1].button("−1 menit", use_container_width=True):
                g.adjust(-60)
                st.rerun()
        st.divider()
        scoring()


(admin_page if IS_ADMIN else player_page)()
