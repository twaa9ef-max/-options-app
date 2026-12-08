import streamlit as st
import yfinance as yf
import requests
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن - سهم برو", page_icon="🟢", layout="centered", initial_sidebar_state="collapsed")

@st.cache_data(ttl=86400)
def get_stocks():
    top = ["^GSPC - SPX (سباكس)", "SPY - S&P 500", "QQQ - Nasdaq 100", "NVDA - NVIDIA", "TSLA - Tesla", "AAPL - Apple", "AMD - AMD", "META - Meta", "AMZN - Amazon", "MSFT - Microsoft", "GOOGL - Alphabet", "PLTR - Palantir", "COIN - Coinbase", "SMCI - Super Micro", "ARM - Arm", "AVGO - Broadcom", "MU - Micron", "INTC - Intel", "SOFI - SoFi", "MARA - Marathon", "BABA - Alibaba", "NIO - NIO"]
    try:
        r = requests.get("https://sec.gov", headers={"User-Agent": "SahmPro/1.0"}, timeout=5)
        if r.status_code == 200:
            return top + sorted(list(set([f"{v['ticker']} - {v['title']}" for v in r.json().values()])))
    except Exception:
        pass
    return top

@st.cache_data(ttl=180)
def analyze(ticker):
    yt = "^GSPC" if ticker.upper() in ["SPX", "SPXW", "^GSPC"] else ticker.upper()
    try:
        tk = yf.Ticker(yt)
        df = tk.history(period="1mo", interval="1h")
        if df.empty or len(df) < 25:
            return None
        df["E9"] = df["Close"].ewm(span=9, adjust=False).mean()
        df["E21"] = df["Close"].ewm(span=21, adjust=False).mean()
        d = df["Close"].diff()
        rs = d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean()
        df["RSI"] = 100 - (100 / (1 + rs))
        l14, h14 = df["Low"].rolling(14).min(), df["High"].rolling(14).max()
        df["K"] = 100 * ((df["Close"] - l14) / (h14 - l14))
        df["D"] = df["K"].rolling(3).mean()
        last = df.iloc[-1]
        p, rsi, k, dv = round(float(last["Close"]), 2), round(float(last["RSI"]), 1), round(float(last["K"]), 1), round(float(last["D"]), 1)
        e9, e21 = float(last["E9"]), float(last["E21"])
        tr, sc, rsn = "NEUTRAL", 20, f"عرضي (%K:{k} / %D:{dv})"
        if e9 > e21 and k > dv and k < 82:
            tr, sc, rsn = "CALL", (45 if k <= 35 else 37) + (10 if 45 <= rsi <= 70 else 0), f"صاعد + استوكاستك ({k})"
        elif e9 < e21 and k < dv and k > 18:
            tr, sc, rsn = "PUT", (45 if k >= 65 else 37) + (10 if 30 <= rsi <= 55 else 0), f"هابط + استوكاستك ({k})"
        return {"t": ticker.upper(), "yt": yt, "p": p, "rsi": rsi, "k": k, "d": dv, "tr": tr, "sc": sc, "rsn": rsn, "exps": tk.options}
    except Exception:
        return None

@st.cache_data(ttl=180)
def scan_opts(data, d1, d2, mp):
    out, today, tk, tr = [], datetime.now().date(), yf.Ticker(data["yt"]), data["tr"]
    for exp in data["exps"]:
        dte = (datetime.strptime(exp, "%Y-%m-%d").date() - today).days
        if d1 <= dte <= d2:
            try:
                ch = tk.option_chain(exp)
                df = ch.calls if tr == "CALL" else ch.puts
                df = df[(df["lastPrice"] > 0.15) & (df["lastPrice"] <= mp) & (df["volume"] >= 20) & (df["openInterest"] >= 20)].copy()
                if not df.empty:
                    df["rat"] = round(df["volume"] / df["openInterest"], 2)
                    df["spr"] = round(df["ask"] - df["bid"], 2)
                    df = df[df["spr"] <= (df["lastPrice"] * 0.35)].sort_values(by=["rat", "volume"], ascending=False).head(2)
                    for _, r in df.iterrows():
                        win = min(95, data["sc"] + (25 if r["rat"] >= 2 else 15) + (15 if r["spr"] <= 0.1 else 5))
                        ep = round(float(r["lastPrice"]), 2)
                        out.append({"sym": r["contractSymbol"], "t": data["t"], "tr": tr, "st": float(r["strike"]), "exp": exp, "dte": dte, "p": ep, "tgt": round(ep * 1.35, 2), "stp": round(ep * 0.70, 2), "vol": int(r["volume"]), "rat": float(r["rat"]), "win": int(win), "gold": bool(win >= 75 and r["rat"] >= 1.2)})
            except Exception:
                continue
    return sorted(out, key=lambda x: x["win"], reverse=True)[:2]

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
        tg = exp if exp in tk.options else (tk.options[0] if tk.options else None)
        if tg:
            ch = tk.option_chain(tg)
            df = ch.calls if tr == "CALL" else ch.puts
            row = df[df["strike"] == float(st_val)]
            if not row.empty:
                return round(float(row.iloc[0]["lastPrice"]), 2)
    except Exception:
        pass
    return None

st.title("🟢 صائد الأوبشن • سهم برو")
stocks = get_stocks()

with st.sidebar:
    d1 = st.slider("أقل مدة (أيام)", 0, 30, 1)
    d2 = st.slider("أقصى مدة (أيام)", 5, 90, 21)
    mp = st.number_input("أقصى سعر للعقد ($)", 0.5, 200.0, 25.0, 0.5)
    mw = st.slider("أقل نسبة نجاح (%)", 50, 90, 60)

t1, t2 = st.tabs(["📡 فحص السوق (سهم برو)", "🔬 كشف العقد الخارجي"])

with t1:
    sec = st.selectbox("قائمة الفحص:", ["🎯 سباكس والمؤشرات (SPX, SPY, QQQ, IWM)", "🔥 القيادية (NVDA, TSLA, AAPL, AMD, META, MSFT)", "🔍 بحث حر في جميع شركات السوق الأمريكي", "💎 النشطة (PLTR, COIN, SMCI, SOFI, MARA, ARM)"])
    pk = st.multiselect("اختر الشركات:", stocks, default=[s for s in stocks if s.startswith(("^GSPC", "SPY -", "NVDA -"))]) if sec.startswith("🔍") else []
    mp_t = {"🎯": ["SPX", "SPY", "QQQ", "IWM"], "🔥": ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT"], "🔍": [x.split(" - ")[0].replace("^GSPC", "SPX").strip() for x in pk], "💎": ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM"]}
    tks = mp_t.get(sec[0], ["SPX", "SPY"])
    c1, c2 = st.columns([3, 1])
    if c1.button("🚀 ابدأ فحص السوق سهم برو", type="primary", use_container_width=True) and tks:
        sl, cl, br = [], [], st.progress(0)
        for i, tk in enumerate(tks):
            br.progress((i + 1) / len(tks))
            inf = analyze(tk)
            if inf:
                sl.append(inf)
                if inf["tr"] in ["CALL", "PUT"]:
                    cl.extend([c for c in scan_opts(inf, d1, d2, mp) if c["win"] >= mw])
        br.empty()
        st.session_state["sl"], st.session_state["cl"] = sl, sorted(cl, key=lambda x: x["win"], reverse=True)
    if c2.button("🔄 تحديث", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.subheader("🏆 العقود الذهبية المرشحة")
    for c in (st.session_state.get("cl") or []):
        bx = st.container(border=True)
        bx.subheader(f"{'🟢' if c['tr']=='CALL' else '🔴'} {c['t']} | {c['tr']} ${c['st']}")
        bx.success(f"{'🏆 عقد ذهبي | ' if c['gold'] else ''}نسبة النجاح: {c['win']}% • سيولة: {c['rat']}x")
        m1, m2, m3 = bx.columns(3)
        m1.metric("السعر", f"${c['p']}", f"التكلفة: ${round(c['p']*100, 1)}")
        m2.metric("الهدف", f"${c['tgt']}")
        m3.metric("الوقف", f"${c['stp']}")
        bx.write(f"📅 الانتهاء: {c['exp']} ({c['dte']} يوم) | الحجم: {c['vol']}")
        bx.code(c["sym"], language=None)
    st.subheader("📊 حالة الأسهم (الاستوكاستك)")
    for s in (st.session_state.get("sl") or []):
        sb = st.container(border=True)
        sb.write(f"**{s['t']}** (${s['p']}) — **{s['tr']}** | {s['rsn']} | %K={s['k']} / %D={s['d']} | RSI={s['rsi']}")

with t2:
    st.subheader("🔬 كشف العقد الخارجي (خانة واحدة)")
    raw = st.text_input("أدخل الرمز والتاريخ والنوع والسترايك والسعر:", placeholder="SPX 181226 C 6000 12.5")
    if st.button("🔍 اكشف على العقد الآن", type="primary", use_container_width=True):
        p = parse_one(raw)
        if not p:
            st.error("اكتب البيانات هكذا: SPX 181226 C 6000 12.5")
        else:
            res = analyze(p["t"])
            if not res:
                st.error("تعذر جلب بيانات السهم.")
            else:
                ep = p["p"] if p["p"] else (live_opt(p["t"], p["exp"], p["tr"], p["st"]) or 2.50)
                ok = (res["tr"] == p["tr"])
                prb = min(94, max(25, res["sc"] + (25 if ok else 5)))
                st.info(f"📌 {p['t']} | {p['tr']} | سترايك ${p['st']} | التاريخ {p['exp'] or 'الأقرب'}")
                st.success(f"✅ نسبة النجاح: {prb}%") if ok else st.warning(f"⚠️ نسبة النجاح: {prb}% (الاتجاه {res['tr']} يعاكس العقد)")
                c1, c2, c3 = st.columns(3)
                c1.metric("سعر العقد", f"${ep}", f"التكلفة: ${round(ep*100, 1)}")
                c2.metric("الهدف", f"${round(ep*1.35, 2)}")
                c3.metric("الوقف", f"${round(ep*0.70, 2)}")
                st.write(f"سعر {p['t']} الحالي: ${res['p']} | {res['rsn']} | RSI: {res['rsi']}")
