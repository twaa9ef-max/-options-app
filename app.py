import streamlit as st
import yfinance as yf
import requests
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن الذكي - سهم برو", page_icon="🟢", layout="centered", initial_sidebar_state="collapsed")

@st.cache_data(ttl=86400)
def load_us_stocks():
    top = ["^GSPC - SPX (S&P 500)", "SPY - S&P 500 ETF", "QQQ - Nasdaq 100", "NVDA - NVIDIA", "TSLA - Tesla", "AAPL - Apple", "AMD - AMD", "META - Meta", "AMZN - Amazon", "MSFT - Microsoft", "GOOGL - Alphabet", "PLTR - Palantir", "COIN - Coinbase", "SMCI - Super Micro", "ARM - Arm Holdings", "AVGO - Broadcom", "MU - Micron", "INTC - Intel", "SOFI - SoFi", "MARA - Marathon", "BABA - Alibaba", "NIO - NIO"]
    try:
        r = requests.get("https://sec.gov", headers={"User-Agent": "SahmPro/1.0"}, timeout=6)
        if r.status_code == 200:
            return top + sorted(list(set([f"{v['ticker']} - {v['title']}" for v in r.json().values()])))
    except Exception:
        pass
    return top

@st.cache_data(ttl=180)
def analyze_stock(ticker):
    clean_t = "^GSPC" if ticker.upper() in ["SPX", "SPXW", "^GSPC"] else ticker.upper()
    try:
        tk = yf.Ticker(clean_t)
        df = tk.history(period="1mo", interval="1h")
        if df.empty or len(df) < 25:
            return None
        df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
        df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()
        delta = df["Close"].diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        df["RSI"] = 100 - (100 / (1 + (gain / loss)))
        l14, h14 = df["Low"].rolling(14).min(), df["High"].rolling(14).max()
        df["%K"] = 100 * ((df["Close"] - l14) / (h14 - l14))
        df["%D"] = df["%K"].rolling(3).mean()
        last = df.iloc[-1]
        price, rsi = round(float(last["Close"]), 2), round(float(last["RSI"]), 1)
        k, d = round(float(last["%K"]), 1), round(float(last["%D"]), 1)
        e9, e21 = float(last["EMA9"]), float(last["EMA21"])
        trend, score, reason = "NEUTRAL", 20, f"انتظار تقاطع الاستوكاستك (%K:{k} / %D:{d})"
        if e9 > e21 and k > d and k < 82:
            trend = "CALL"
            score = (45 if k <= 35 else 37) + (10 if 45 <= rsi <= 70 else 0)
            reason = f"تقاطع صاعد + استوكاستك ({k})"
        elif e9 < e21 and k < d and k > 18:
            trend = "PUT"
            score = (45 if k >= 65 else 37) + (10 if 30 <= rsi <= 55 else 0)
            reason = f"تقاطع هابط + استوكاستك ({k})"
        return {"ticker": ticker.upper(), "yf": clean_t, "price": price, "rsi": rsi, "k": k, "d": d, "trend": trend, "score": score, "reason": reason, "exps": tk.options}
    except Exception:
        return None

@st.cache_data(ttl=180)
def scan_contracts(data, min_d, max_d, max_p):
    out, today, tk, trend = [], datetime.now().date(), yf.Ticker(data["yf"]), data["trend"]
    for exp in data["exps"]:
        dte = (datetime.strptime(exp, "%Y-%m-%d").date() - today).days
        if min_d <= dte <= max_d:
            try:
                ch = tk.option_chain(exp)
                df = ch.calls if trend == "CALL" else ch.puts
                df = df[(df["lastPrice"] > 0.15) & (df["lastPrice"] <= max_p) & (df["volume"] >= 20) & (df["openInterest"] >= 20)].copy()
                if not df.empty:
                    df["ratio"] = round(df["volume"] / df["openInterest"], 2)
                    df["spread"] = round(df["ask"] - df["bid"], 2)
                    df = df[df["spread"] <= (df["lastPrice"] * 0.35)].sort_values(by=["ratio", "volume"], ascending=False).head(2)
                    for _, r in df.iterrows():
                        liq = 25 if r["ratio"] >= 2.0 else (18 if r["ratio"] >= 1.0 else 10)
                        spr = 15 if r["spread"] <= 0.05 else (10 if r["spread"] <= 0.15 else 5)
                        win = min(95, data["score"] + liq + spr)
                        ep = round(float(r["lastPrice"]), 2)
                        out.append({"sym": r["contractSymbol"], "ticker": data["ticker"], "type": trend, "strike": float(r["strike"]), "exp": exp, "dte": dte, "price": ep, "target": round(ep * 1.35, 2), "stop": round(ep * 0.70, 2), "vol": int(r["volume"]), "ratio": float(r["ratio"]), "win": int(win), "gold": bool(win >= 75 and r["ratio"] >= 1.2)})
            except Exception:
                continue
    return sorted(out, key=lambda x: x["win"], reverse=True)[:2]

def smart_parse(raw):
    txt = raw.strip().upper()
    if not txt:
        return None
    m = re.match(r"^([A-Z\^]+)(\d{2})(\d{2})(\d{2})([CP])(\d{8})$", txt.replace(" ", ""))
    if m:
        t, yy, mm, dd, cp, sr = m.groups()
        return {"ticker": t, "exp": f"20{yy}-{mm}-{dd}", "type": "CALL" if cp == "C" else "PUT", "strike": int(sr) / 1000.0, "price": None}
    parts = re.split(r"[\s/\-]+", txt)
    ticker, opt_type, exp_str, price, nums = None, "CALL", "", None, []
    for p in parts:
        if p.isalpha() and len(p) >= 2 and p not in ["CALL", "PUT", "C", "P"] and not ticker:
            ticker = p
        elif p in ["C", "CALL"]:
            opt_type = "CALL"
        elif p in ["P", "PUT"]:
            opt_type = "PUT"
        elif p.startswith("$"):
            price = float(p[1:])
        elif re.match(r"^\d{6}$", p):
            d1, d2, d3 = p[:2], p[2:4], p[4:6]
            exp_str = f"20{d1}-{d2}-{d3}" if int(d1) > 12 else (f"20{d3}-{d1}-{d2}" if int(d2) > 12 else f"20{d3}-{d2}-{d1}")
        else:
            try:
                nums.append(float(p))
            except Exception:
                pass
    if ticker and nums:
        return {"ticker": ticker, "exp": exp_str, "type": opt_type, "strike": nums[0], "price": price if price else (nums[1] if len(nums) > 1 else None)}
    return None

def get_live_price(ticker, exp_str, opt_type, strike):
    clean_t = "^GSPC" if ticker.upper() in ["SPX", "SPXW", "^GSPC"] else ticker.upper()
    try:
        tk = yf.Ticker(clean_t)
        target = exp_str if exp_str in tk.options else (tk.options[0] if tk.options else None)
        if target:
            ch = tk.option_chain(target)
            df = ch.calls if opt_type == "CALL" else ch.puts
            row = df[df["strike"] == float(strike)]
            if not row.empty:
                return round(float(row.iloc[0]["lastPrice"]), 2)
    except Exception:
        pass
    return None

st.title("🟢 صائد الأوبشن الذكي • سهم برو")
st.caption("فحص السوق سهم برو • سباكس SPX • العقود الذهبية • كشف العقد بخانة واحدة")
us_stocks = load_us_stocks()

with st.sidebar:
    st.header("⚙️ إعدادات الفلترة")
    min_dte = st.slider("أقل مدة للعقد (أيام)", 0, 30, 1)
    max_dte = st.slider("أقصى مدة للعقد (أيام)", 5, 90, 21)
    max_price = st.number_input("أقصى سعر للعقد ($)", 0.5, 200.0, 20.0, 0.5)
    min_win = st.slider("أقل نسبة نجاح (%)", 50, 90, 60)

tab_sahm, tab_ext = st.tabs(["📡 فحص السوق (سهم برو)", "🔬 كشف العقد الخارجي"])

with tab_sahm:
    st.caption(f"📚 يشمل {len(us_stocks):,} شركة ومؤشر في السوق الأمريكي (بما فيها سباكس SPX)")
    sec = st.selectbox("اختر قائمة الفحص أو ابحث في جميع الشركات:", ["🎯 سباكس والمؤشرات (SPX, SPY, QQQ, IWM)", "🔥 الأسهم القيادية (NVDA, TSLA, AAPL, AMD, META, MSFT, AMZN)", "🔍 بحث واختيار حر من جميع شركات السوق الأمريكي", "💎 الأسهم النشطة (PLTR, COIN, SMCI, SOFI, MARA, ARM, MU)"])
    picked = st.multiselect("ابحث واختر الشركات:", options=us_stocks, default=[s for s in us_stocks if s.startswith(("^GSPC", "SPY -", "NVDA -", "TSLA -"))]) if sec.startswith("🔍") else []
    t_map = {"🎯": ["SPX", "SPY", "QQQ", "IWM"], "🔥": ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT", "AMZN"], "🔍": [x.split(" - ")[0].replace("^GSPC", "SPX").strip() for x in picked], "💎": ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM", "MU"]}
    tickers = t_map.get(sec[0], ["SPX", "SPY", "NVDA"])

    b1, b2 = st.columns([3, 1])
    if b1.button("🚀 ابدأ فحص السوق سهم برو", type="primary", use_container_width=True) and tickers:
        s_list, c_list, bar = [], [], st.progress(0)
        for i, t in enumerate(tickers):
            bar.progress((i + 1) / len(tickers))
            inf = analyze_stock(t)
            if inf:
                s_list.append(inf)
                if inf["trend"] in ["CALL", "PUT"]:
                    c_list.extend([c for c in scan_contracts(inf, min_dte, max_dte, max_price) if c["win"] >= min_win])
        bar.empty()
        st.session_state["s_list"] = s_list
        st.session_state["c_list"] = sorted(c_list, key=lambda x: x["win"], reverse=True)
    if b2.button("🔄 تحديث", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.subheader("🏆 العقود الذهبية المرشحة")
    contracts = st.session_state.get("c_list")
    if contracts is None:
        st.info("👆 اضغط على زر (ابدأ فحص السوق سهم برو) لاستخراج عقود سباكس والأسهم الذهبية.")
    elif not contracts:
        st.warning("لا توجد عقود تطابق شروط الفلترة حالياً.")
    for c in (contracts or []):
        with st.container(border=True):
            st.subheader(f"{'🟢' if c['type']=='CALL' else '🔴'} {c['ticker']} | {c['type']} ${c['strike']}")
            st.success(f"{'🏆 عقد ذهبي | ' if c['gold'] else ''}نسبة النجاح: **{c['win']}%** • سيولة: **{c['ratio']}x**")
            m1, m2, m3 = st.columns(3)
            m1.metric("سعر العقد", f"${c['price']}", f"التكلفة: ${round(c['price']*100, 1)}")
            m2.metric("الهدف (+35%)", f"${c['target']}")
            m3.metric("الوقف (-30%)", f"${c['stop']}")
            st.write(f"📅 **الانتهاء:** {c['exp']} ({c['dte']} يوم) | **الحجم:** {c['vol']}")
            st.code(c["sym"], language=None)
            st.link_button(f"📲 فتح {c['ticker']} في منصة سهم", f"https://sahmcapital.com{c['ticker']}.US", use_container_width=True)

    st.divider()
    st.subheader("📊 حالة الأسهم والمؤشرات (الاستوكاستك)")
    for s in (st.session_state.get("s_list") or []):
        with st.container(border=True):
