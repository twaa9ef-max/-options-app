import streamlit as st
import yfinance as yf
import requests
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن - منصة سهم", page_icon="🟢", layout="centered", initial_sidebar_state="collapsed")

def build_sahm_url(ticker):
    clean = "SPY" if ticker.upper() in ["SPX", "SPXW", "^GSPC"] else ticker.upper()
    return "/".join(["https:/", "https://sahmcapital.com", "quote", f"{clean}.US"])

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
def get_stock_info(ticker):
    yt = "^GSPC" if ticker.upper() in ["SPX", "SPXW", "^GSPC"] else ticker.upper()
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
        last = df.iloc[-1]
        prev = df.iloc[-2]
        p = round(float(last["Close"]), 2)
        chg = round(float(((last["Close"] - prev["Close"]) / prev["Close"]) * 100), 2)
        rsi = round(float(last["RSI"]), 1)
        tr = "CALL" if float(last["E9"]) >= float(last["E21"]) else "PUT"
        return {"t": ticker.upper(), "yt": yt, "p": p, "chg": chg, "rsi": rsi, "tr": tr, "exps": tk.options}
    except Exception:
        return None

@st.cache_data(ttl=180)
def scan_best_contracts(data, d1, d2, mp, opt_filter):
    out, today, tk = [], datetime.now().date(), yf.Ticker(data["yt"])
    types_to_scan = ["CALL", "PUT"] if opt_filter == "الكل (CALL و PUT)" else [opt_filter]
    for exp in data["exps"]:
        dte = (datetime.strptime(exp, "%Y-%m-%d").date() - today).days
        if d1 <= dte <= d2:
            try:
                ch = tk.option_chain(exp)
                for tp in types_to_scan:
                    df = ch.calls if tp == "CALL" else ch.puts
                    df = df[(df["lastPrice"] > 0.15) & (df["lastPrice"] <= mp) & (df["volume"] >= 10) & (df["openInterest"] >= 10)].copy()
                    if not df.empty:
                        df["rat"] = round(df["volume"] / df["openInterest"], 2)
                        df["spr"] = round(df["ask"] - df["bid"], 2)
                        df = df.sort_values(by=["volume", "rat"], ascending=False).head(2)
                        for _, r in df.iterrows():
                            trend_bonus = 20 if data["tr"] == tp else 0
                            liq_score = 25 if r["rat"] >= 1.5 else 15
                            spr_score = 15 if r["spr"] <= 0.15 else 5
                            win = min(95, 35 + trend_bonus + liq_score + spr_score)
                            ep = round(float(r["lastPrice"]), 2)
                            out.append({"sym": r["contractSymbol"], "t": data["t"], "sp": data["p"], "tr": tp, "st": float(r["strike"]), "exp": exp, "dte": dte, "p": ep, "tgt": round(ep * 1.35, 2), "stp": round(ep * 0.70, 2), "vol": int(r["volume"]), "rat": float(r["rat"]), "win": int(win)})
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
        tg = exp if exp in tk.options else min(tk.options, key=lambda x: abs((datetime.strptime(x, "%Y-%m-%d") - datetime.strptime(exp, "%Y-%m-%d")).days)) if exp else tk.options[0]
        ch = tk.option_chain(tg)
        df = ch.calls if tr == "CALL" else ch.puts
        row = df[df["strike"] == float(st_val)]
        if not row.empty:
            return round(float(row.iloc[0]["lastPrice"]), 2)
    except Exception:
        pass
    return None

st.title("🟢 صائد الأوبشن • منصة سهم")
st.caption("فحص السوق الأمريكي وسباكس • كشف العقد الخارجي • ربط مباشر مع منصة سهم")
stocks = get_stocks()

with st.sidebar:
    st.header("⚙️ إعدادات الفحص والحاسبة")
    d1 = st.slider("أقل مدة للعقد (أيام)", 0, 30, 1)
    d2 = st.slider("أقصى مدة للعقد (أيام)", 1, 90, 14)
    mp = st.number_input("أقصى سعر للعقد ($)", 0.5, 300.0, 30.0, 0.5)
    qty = st.number_input("عدد العقود لحساب التكلفة", 1, 100, 1, 1)

t1, t2 = st.tabs(["📡 فحص السوق (سهم برو)", "🔬 كشف العقد الخارجي"])

with t1:
    sec = st.selectbox("قائمة الفحص:", ["🎯 سباكس والمؤشرات (SPX, SPY, QQQ, IWM)", "🔥 القيادية (NVDA, TSLA, AAPL, AMD, META, MSFT)", "🔍 بحث حر في جميع شركات السوق الأمريكي", "💎 النشطة (PLTR, COIN, SMCI, SOFI, MARA, ARM)"])
    pk = st.multiselect("اختر الشركات:", stocks, default=[s for s in stocks if s.startswith(("^GSPC", "SPY -", "NVDA -"))]) if sec.startswith("🔍") else []
    opt_filter = st.radio("نوع العقود المطلوبة:", ["الكل (CALL و PUT)", "CALL", "PUT"], horizontal=True)
    mp_t = {"🎯": ["SPX", "SPY", "QQQ", "IWM"], "🔥": ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT"], "🔍": [x.split(" - ")[0].replace("^GSPC", "SPX").strip() for x in pk], "💎": ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM"]}
    tks = mp_t.get(sec[0], ["SPX", "SPY"])
    c1, c2 = st.columns([3, 1])
    if c1.button("🚀 ابدأ فحص السوق", type="primary", use_container_width=True) and tks:
        cl, br = [], st.progress(0)
        for i, tk in enumerate(tks):
            br.progress((i + 1) / len(tks))
            inf = get_stock_info(tk)
            if inf:
                cl.extend(scan_best_contracts(inf, d1, d2, mp, opt_filter))
        br.empty()
        st.session_state["cl"] = sorted(cl, key=lambda x: (x["win"], x["vol"]), reverse=True)
    if c2.button("🔄 تحديث", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.subheader("🎯 أفضل فرص العقود (منصة سهم)")
    contracts = st.session_state.get("cl")
    if contracts is None:
        st.info("👆 اضغط على زر (ابدأ فحص السوق) لعرض أفضل فرص الكول والبوت.")
    elif not contracts:
        st.warning("لم يتم العثور على عقود ضمن نطاق السعر والأيام المحدد في القائمة الجانبية.")
    for c in (contracts or []):
        bx = st.container(border=True)
        if c["tr"] == "CALL":
            bx.success(f"🟢 CALL | {c['t']} (${c['sp']}) — سترايك ${c['st']}")
        else:
            bx.error(f"🔴 PUT | {c['t']} (${c['sp']}) — سترايك ${c['st']}")
        m1, m2, m3, m4 = bx.columns(4)
        m1.metric("نسبة النجاح", f"{c['win']}%")
        m2.metric("سعر العقد", f"${c['p']}")
        m3.metric("الهدف", f"${c['tgt']}")
        m4.metric("الوقف", f"${c['stp']}")
        bx.caption(f"💰 التكلفة ({qty} عقد): ${round(c['p']*100*qty, 1)} | 📅 الانتهاء: {c['exp']} ({c['dte']} يوم) | 📊 الحجم: {c['vol']} | 🔥 السيولة: {c['rat']}x")
        bx.code(c["sym"], language=None)
        bx.link_button(f"📲 فتح {c['t']} في منصة سهم", build_sahm_url(c["t"]), use_container_width=True)

with t2:
    st.subheader("🔬 كشف العقد الخارجي (خانة واحدة)")
    st.caption("اكتب الرمز والتاريخ والنوع والسترايك والسعر الاختياري في سطر واحد")
    raw = st.text_input("📝 بيانات العقد:", placeholder="مثال: SPX 181226 C 6000 12.5 أو NVDA 201226 C 145")
    if st.button("🔍 اكشف على العقد الآن", type="primary", use_container_width=True):
        p = parse_one(raw)
        if not p:
            st.error("⚠️ الصيغة غير واضحة. اكتب البيانات هكذا: SPX 181226 C 6000 12.5")
        else:
            res = get_stock_info(p["t"])
            if not res:
                st.error(f"تعذر جلب بيانات ({p['t']}) من السوق.")
            else:
                ep = p["p"] if p["p"] else (live_opt(p["t"], p["exp"], p["tr"], p["st"]) or 2.50)
                ok = (res["tr"] == p["tr"])
                prb = 82 if ok else 52
                bx2 = st.container(border=True)
                if p["tr"] == "CALL":
                    bx2.success(f"🟢 عقد CALL | {p['t']} (${res['p']}) — سترايك ${p['st']}")
                else:
                    bx2.error(f"🔴 عقد PUT | {p['t']} (${res['p']}) — سترايك ${p['st']}")
