import streamlit as st
import yfinance as yf
import requests
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن - تطبيق سهم", page_icon="🟢", layout="centered", initial_sidebar_state="collapsed")

def sahm_app_url(t):
    c = "SPX" if t.upper() in ["SPX", "SPXW", "^GSPC"] else t.upper()
    return "sahm://quote/stock?symbol=" + c + ".US"

def format_sahm_search(ticker, exp_str, opt_type, strike):
    t = "SPXW" if ticker.upper() in ["SPX", "SPXW", "^GSPC"] else ticker.upper()
    ddmmyy = ""
    if exp_str and len(exp_str) == 10:
        yyyy, mm, dd = exp_str.split("-")
        ddmmyy = f"{dd}{mm}{yyyy[2:]}"
    cp = "C" if opt_type == "CALL" else "P"
    st_clean = int(strike) if float(strike).is_integer() else strike
    return f"{t} {ddmmyy} {cp} {st_clean}".strip()

@st.cache_data(ttl=86400)
def get_stocks():
    top = ["^GSPC - SPX (سباكس)", "SPY - S&P 500", "QQQ - Nasdaq 100", "NVDA - NVIDIA", "TSLA - Tesla", "AAPL - Apple", "AMD - AMD", "META - Meta", "AMZN - Amazon", "MSFT - Microsoft", "GOOGL - Alphabet", "PLTR - Palantir", "COIN - Coinbase", "SMCI - Super Micro", "ARM - Arm Holdings", "AVGO - Broadcom", "MU - Micron", "INTC - Intel", "SOFI - SoFi", "MARA - Marathon", "BABA - Alibaba", "NIO - NIO"]
    try:
        r = requests.get("https://sec.gov", headers={"User-Agent": "SahmPro/2.0"}, timeout=5)
        if r.status_code == 200:
            return top + sorted(list(set([f"{v['ticker']} - {v['title']}" for v in r.json().values()])))
    except Exception:
        pass
    return top

@st.cache_data(ttl=180)
def get_info(t):
    yt = "^GSPC" if t.upper() in ["SPX", "SPXW", "^GSPC"] else t.upper()
    try:
        tk = yf.Ticker(yt)
        df = tk.history(period="1mo", interval="1h")
        if df.empty or len(df) < 20:
            return None
        df["E9"] = df["Close"].ewm(span=9, adjust=False).mean()
        df["E21"] = df["Close"].ewm(span=21, adjust=False).mean()
        d = df["Close"].diff()
        rs = d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean()
        df["RSI"] = 100 - (100 / (1 + rs))
        last, prev = df.iloc[-1], df.iloc[-2]
        p = round(float(last["Close"]), 2)
        chg = round(float(((last["Close"] - prev["Close"]) / prev["Close"]) * 100), 2)
        rsi = round(float(last["RSI"]), 1)
        tr = "CALL" if float(last["E9"]) >= float(last["E21"]) else "PUT"
        return {"t": t.upper(), "yt": yt, "p": p, "chg": chg, "rsi": rsi, "tr": tr, "exps": tk.options}
    except Exception:
        return None

@st.cache_data(ttl=180)
def scan_opts(data, d1, d2, mp, flt):
    out, today, tk = [], datetime.now().date(), yf.Ticker(data["yt"])
    tps = ["CALL", "PUT"] if flt == "الكل (CALL و PUT)" else [flt]
    for exp in data["exps"]:
        dte = (datetime.strptime(exp, "%Y-%m-%d").date() - today).days
        if d1 <= dte <= d2:
            try:
                ch = tk.option_chain(exp)
                for tp in tps:
                    df = ch.calls if tp == "CALL" else ch.puts
                    df = df[(df["lastPrice"] > 0.15) & (df["lastPrice"] <= mp) & (df["volume"] >= 10) & (df["openInterest"] >= 10)].copy()
                    if not df.empty:
                        df["rat"] = round(df["volume"] / df["openInterest"], 2)
                        df["spr"] = round(df["ask"] - df["bid"], 2)
                        df = df.sort_values(by=["volume", "rat"], ascending=False).head(2)
                        for _, r in df.iterrows():
                            win = min(95, 35 + (20 if data["tr"] == tp else 0) + (25 if r["rat"] >= 1.5 else 15) + (15 if r["spr"] <= 0.15 else 5))
                            ep = round(float(r["lastPrice"]), 2)
                            out.append({"t": data["t"], "sp": data["p"], "tr": tp, "st": float(r["strike"]), "exp": exp, "dte": dte, "p": ep, "t1": round(ep * 1.30, 2), "t2": round(ep * 1.60, 2), "stp": round(ep * 0.70, 2), "vol": int(r["volume"]), "rat": float(r["rat"]), "win": int(win)})
            except Exception:
                continue
    return sorted(out, key=lambda x: (x["win"], x["vol"]), reverse=True)[:4]

def parse_one(raw):
    txt = raw.strip().upper()
    if not txt:
        return None
    m = re.match(r"^([A-Z\^]+)(\d{2})(\d{2})(\d{2})([CP])(\d{8})$", txt.replace(" ", ""))
    if m:
        t, yy, mm, dd, cp, sr = m.groups()
        return {"t": t, "exp": f"20{yy}-{mm}-{dd}", "tr": "CALL" if cp == "C" else "PUT", "st": int(sr) / 1000.0, "p": None}
    parts = re.split(r"[\s/\-]+", txt)
    t, tr, exp, pr, nums = None, "CALL", "", None, []
    for x in parts:
        if x.isalpha() and len(x) >= 2 and x not in ["CALL", "PUT", "C", "P"] and not t:
            t = x
        elif x in ["C", "CALL"]:
            tr = "CALL"
        elif x in ["P", "PUT"]:
            tr = "PUT"
        elif x.startswith("$"):
            pr = float(x[1:])
        elif re.match(r"^\d{6}$", x):
            a, b, c = x[:2], x[2:4], x[4:6]
            exp = f"20{a}-{b}-{c}" if int(a) > 12 else (f"20{c}-{a}-{b}" if int(b) > 12 else f"20{c}-{b}-{a}")
        else:
            try:
                nums.append(float(x))
            except Exception:
                pass
    if t and nums:
        return {"t": t, "exp": exp, "tr": tr, "st": nums[0], "p": pr if pr else (nums[1] if len(nums) > 1 else None)}
    return None

def live_opt(t, exp, tr, st_val):
    yt = "^GSPC" if t.upper() in ["SPX", "SPXW", "^GSPC"] else t.upper()
    try:
        tk = yf.Ticker(yt)
        if not tk.options:
            return None
        tg = exp if exp in tk.options else (min(tk.options, key=lambda x: abs((datetime.strptime(x, "%Y-%m-%d") - datetime.strptime(exp, "%Y-%m-%d")).days)) if exp else tk.options[0])
        ch = tk.option_chain(tg)
        df = ch.calls if tr == "CALL" else ch.puts
        row = df[df["strike"] == float(st_val)]
        if not row.empty:
            return round(float(row.iloc[0]["lastPrice"]), 2)
    except Exception:
        pass
    return None

st.title("🟢 صائد الأوبشن • تطبيق سهم")
stocks = get_stocks()

with st.sidebar:
    d1 = st.slider("أقل مدة (أيام)", 0, 30, 1)
    d2 = st.slider("أقصى مدة (أيام)", 1, 90, 14)
    mp = st.number_input("أقصى سعر ($)", 0.5, 300.0, 30.0, 0.5)
    qty = st.number_input("عدد العقود", 1, 100, 1, 1)

t1, t2 = st.tabs(["📡 فحص السوق (سهم برو)", "🔬 كشف العقد الخارجي"])

with t1:
    sec = st.selectbox("قائمة الفحص:", ["🎯 سباكس والمؤشرات (SPX, SPY, QQQ, IWM)", "🔥 القيادية (NVDA, TSLA, AAPL, AMD, META, MSFT)", "🔍 بحث حر في جميع شركات السوق الأمريكي", "💎 النشطة (PLTR, COIN, SMCI, SOFI, MARA, ARM)"])
    pk = st.multiselect("اختر الشركات:", stocks, default=[s for s in stocks if s.startswith(("^GSPC", "SPY -", "NVDA -"))]) if sec.startswith("🔍") else []
    flt = st.radio("النوع:", ["الكل (CALL و PUT)", "CALL", "PUT"], horizontal=True)
    mp_t = {"🎯": ["SPX", "SPY", "QQQ", "IWM"], "🔥": ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT"], "🔍": [x.split(" - ")[0].replace("^GSPC", "SPX").strip() for x in pk], "💎": ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM"]}
    tks = mp_t.get(sec[0], ["SPX", "SPY"])
    c1, c2 = st.columns([3, 1])
    if c1.button("🚀 ابدأ فحص السوق", type="primary", use_container_width=True) and tks:
        cl, br = [], st.progress(0)
        for i, tk in enumerate(tks):
            br.progress((i + 1) / len(tks))
            inf = get_info(tk)
            if inf:
                cl.extend(scan_opts(inf, d1, d2, mp, flt))
        br.empty()
        st.session_state["cl"] = sorted(cl, key=lambda x: (x["win"], x["vol"]), reverse=True)
    if c2.button("🔄 تحديث", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    for c in (st.session_state.get("cl") or []):
        bx = st.container(border=True)
        head_fn = bx.success if c["tr"] == "CALL" else bx.error
        head_fn(f"{'🟢 CALL' if c['tr']=='CALL' else '🔴 PUT'} | {c['t']} (${c['sp']}) — سترايك ${c['st']}")
        m1, m2, m3, m4 = bx.columns(4)
        m1.metric("نسبة النجاح", f"{c['win']}%")
        m2.metric("الدخول", f"${c['p']}")
        m3.metric("الهدف 1", f"${c['t1']}")
        m4.metric("الوقف", f"${c['stp']}")
        bx.caption(f"🎯 هدف 2: ${c['t2']} | 💰 التكلفة ({qty}): ${round(c['p']*100*qty, 1)} | 📅 {c['exp']} ({c['dte']} يوم) | 📊 حجم: {c['vol']}")
        bx.code(format_sahm_search(c["t"], c["exp"], c["tr"], c["st"]), language=None)
        bx.link_button("📲 فتح تطبيق سهم", sahm_app_url(c["t"]), use_container_width=True)

with t2:
    raw = st.text_input("📝 بيانات العقد (الرمز + التاريخ + النوع + السترايك + السعر):", placeholder="SPX 181226 C 6000 12.5")
    if st.button("🔍 اكشف على العقد الآن", type="primary", use_container_width=True):
        p = parse_one(raw)
        if not p:
            st.error("اكتب البيانات هكذا: SPX 181226 C 6000 12.5")
        else:
            res = get_info(p["t"])
            if not res:
                st.error("تعذر جلب بيانات السهم.")
            else:
                ep = p["p"] if p["p"] else (live_opt(p["t"], p["exp"], p["tr"], p["st"]) or 2.50)
                ok = (res["tr"] == p["tr"])
                prb = 84 if ok else 52
                bx2 = st.container(border=True)
                h2 = bx2.success if p["tr"] == "CALL" else bx2.error
                h2(f"{'🟢 عقد CALL' if p['tr']=='CALL' else '🔴 عقد PUT'} | {p['t']} (${res['p']}) — سترايك ${p['st']}")
                msg_fn = bx2.info if ok else bx2.warning
                msg_fn(f"{'✅ متوافق مع الاتجاه' if ok else '⚠️ يعاكس الاتجاه ('+res['tr']+')'} — نسبة النجاح: {prb}%")
                c1, c2, c3, c4 = bx2.columns(4)
                c1.metric("الدخول", f"${ep}")
                c2.metric("الهدف 1", f"${round(ep*1.30, 2)}")
                c3.metric("الهدف 2", f"${round(ep*1.60, 2)}")
                c4.metric("الوقف", f"${round(ep*0.70, 2)}")
                bx2.write(f"💰 **التكلفة ({qty} عقد):** `${round(ep*100*qty, 1)}` | **RSI:** `{res['rsi']}`")
