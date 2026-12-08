import streamlit as st
import yfinance as yf
import pandas as pd
import requests
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن الذكي - سهم برو", page_icon="🟢", layout="centered", initial_sidebar_state="collapsed")

@st.cache_data(ttl=86400)
def load_us_stocks():
    fallback = ["NVDA - NVIDIA", "TSLA - Tesla", "AAPL - Apple", "AMD - AMD", "META - Meta", "AMZN - Amazon", "MSFT - Microsoft", "GOOGL - Alphabet", "SPY - S&P 500", "QQQ - Nasdaq 100", "PLTR - Palantir", "COIN - Coinbase", "SMCI - Super Micro", "ARM - Arm Holdings", "AVGO - Broadcom", "MU - Micron", "INTC - Intel", "SOFI - SoFi", "MARA - Marathon", "BABA - Alibaba", "NIO - NIO"]
    try:
        r = requests.get("https://sec.gov", headers={"User-Agent": "SahmPro/1.0"}, timeout=6)
        if r.status_code == 200: return sorted(list(set([f"{v['ticker']} - {v['title']}" for v in r.json().values()])))
    except Exception: pass
    return fallback

@st.cache_data(ttl=180)
def analyze_stock(ticker):
    try:
        stock = yf.Ticker(ticker)
        df = stock.history(period="1mo", interval="1h")
        if df.empty or len(df) < 25: return None
        df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
        df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()
        delta = df["Close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        df["RSI"] = 100 - (100 / (1 + (gain / loss)))
        low14 = df["Low"].rolling(window=14).min()
        high14 = df["High"].rolling(window=14).max()
        df["%K"] = 100 * ((df["Close"] - low14) / (high14 - low14))
        df["%D"] = df["%K"].rolling(window=3).mean()
        last = df.iloc[-1]
        price = round(float(last["Close"]), 2)
        rsi = round(float(last["RSI"]), 1)
        k_val = round(float(last["%K"]), 1)
        d_val = round(float(last["%D"]), 1)
        ema9, ema21 = float(last["EMA9"]), float(last["EMA21"])
        trend, score, reason = "NEUTRAL", 20, f"انتظار تقاطع الاستوكاستك (%K:{k_val} / %D:{d_val})"
        if ema9 > ema21 and k_val > d_val and k_val < 82:
            trend = "CALL"
            score = (45 if k_val <= 35 else 37) + (10 if 45 <= rsi <= 70 else 0)
            reason = f"تقاطع متوسطات صاعد + استوكاستك ({k_val})"
        if ema9 < ema21 and k_val < d_val and k_val > 18:
            trend = "PUT"
            score = (45 if k_val >= 65 else 37) + (10 if 30 <= rsi <= 55 else 0)
            reason = f"تقاطع متوسطات هابط + استوكاستك ({k_val})"
        return {"ticker": ticker, "price": price, "rsi": rsi, "k": k_val, "d": d_val, "trend": trend, "score": score, "reason": reason, "exps": stock.options}
    except Exception: return None

@st.cache_data(ttl=180)
def scan_contracts(ticker, data, min_d, max_d, max_p):
    out = []
    today = datetime.now().date()
    stock = yf.Ticker(ticker)
    trend = data["trend"]
    for exp in data["exps"]:
        dte = (datetime.strptime(exp, "%Y-%m-%d").date() - today).days
        if min_d <= dte <= max_d:
            try:
                chain = stock.option_chain(exp)
                df = chain.calls if trend == "CALL" else chain.puts
                df = df[(df["lastPrice"] > 0.15) & (df["lastPrice"] <= max_p) & (df["volume"] >= 30) & (df["openInterest"] >= 30)].copy()
                if not df.empty:
                    df["ratio"] = round(df["volume"] / df["openInterest"], 2)
                    df["spread"] = round(df["ask"] - df["bid"], 2)
                    df = df[df["spread"] <= (df["lastPrice"] * 0.30)].sort_values(by=["ratio", "volume"], ascending=False).head(2)
                    for _, r in df.iterrows():
                        liq = 25 if r["ratio"] >= 2.0 else (18 if r["ratio"] >= 1.0 else 10)
                        spr = 15 if r["spread"] <= 0.05 else (10 if r["spread"] <= 0.15 else 5)
                        win = min(95, data["score"] + liq + spr)
                        ep = round(float(r["lastPrice"]), 2)
                        out.append({"sym": r["contractSymbol"], "ticker": ticker, "type": trend, "strike": float(r["strike"]), "exp": exp, "dte": dte, "price": ep, "target": round(ep * 1.35, 2), "stop": round(ep * 0.70, 2), "vol": int(r["volume"]), "ratio": float(r["ratio"]), "iv": round(float(r["impliedVolatility"]) * 100, 1), "win": int(win), "gold": bool(win >= 75 and r["ratio"] >= 1.2)})
            except Exception: continue
    return sorted(out, key=lambda x: x["win"], reverse=True)[:2]

def parse_occ(sym):
    m = re.match(r"^([A-Z]+)(\d{2})(\d{2})(\d{2})([CP])(\d{8})$", sym.strip().upper())
    if not m: return None
    t, yy, mm, dd, cp, st_raw = m.groups()
    return {"ticker": t, "exp": f"20{yy}-{mm}-{dd}", "type": "CALL" if cp == "C" else "PUT", "strike": int(st_raw) / 1000.0}

st.title("🟢 صائد الأوبشن الذكي • سهم برو")
st.caption("فحص السوق سهم برو • ترشيح العقود الذهبية • كشف العقد الخارجي • استوكاستك")

us_stocks = load_us_stocks()

st.sidebar.header("⚙️ إعدادات الفلترة")
min_dte = st.sidebar.slider("أقل مدة للعقد (أيام)", 1, 30, 5)
max_dte = st.sidebar.slider("أقصى مدة للعقد (أيام)", 7, 90, 21)
max_price = st.sidebar.number_input("أقصى سعر للعقد ($)", min_value=0.5, max_value=100.0, value=6.0, step=0.5)
min_win = st.sidebar.slider("أقل نسبة نجاح (%)", 50, 90, 60)

tab_sahm, tab_ext = st.tabs(["📡 فحص السوق (سهم برو)", "🔬 كشف العقد الخارجي"])

with tab_sahm:
    st.caption(f"📚 قاعدة البيانات: {len(us_stocks):,} شركة وصندوق في السوق الأمريكي")
    sec = st.selectbox("اختر قائمة الفحص أو ابحث في السوق الأمريكي:", ["🔥 الأسهم القيادية", "🔍 بحث واختيار حر من السوق الأمريكي", "📈 المؤشرات", "💎 الأسهم النشطة"])
    def_s = [s for s in us_stocks if s.startswith(("NVDA -", "TSLA -", "AAPL -", "AMD -"))]
    picked = st.multiselect("اختر الشركات:", options=us_stocks, default=def_s) if sec.startswith("🔍") else []
    t_map = {"🔍": [x.split(" - ")[0].strip() for x in picked], "🔥": ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT", "AMZN", "GOOGL"], "📈": ["SPY", "QQQ", "IWM", "DIA", "SMH", "TQQQ"], "💎": ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM", "MU", "BABA"]}
    tickers = t_map.get(sec[0], ["NVDA", "TSLA", "AAPL"])

    b1, b2 = st.columns([3, 1])
    scan_now = b1.button("🚀 ابدأ فحص السوق سهم برو", type="primary", use_container_width=True)
    if b2.button("🔄 تحديث", use_container_width=True): st.cache_data.clear(); st.rerun()

    if scan_now and tickers:
        s_list, c_list = [], []
        bar = st.progress(0)
        for i, t in enumerate(tickers):
            bar.progress((i + 1) / len(tickers))
            inf = analyze_stock(t)
            if inf: s_list.append(inf)
            if inf and inf["trend"] in ["CALL", "PUT"]: c_list.extend([c for c in scan_contracts(t, inf, min_dte, max_dte, max_price) if c["win"] >= min_win])
        bar.empty()
        st.session_state["s_list"] = s_list
        st.session_state["c_list"] = sorted(c_list, key=lambda x: x["win"], reverse=True)

    st.subheader("🏆 العقود الذهبية المرشحة")
    contracts = st.session_state.get("c_list", None)
    if contracts is None: st.info("👆 اضغط على زر (ابدأ فحص السوق سهم برو) بالأعلى لاستخراج العقود الذهبية.")
    if contracts == []: st.warning("لا توجد عقود تطابق شروط الفلترة حالياً.")
    for c in (contracts or []):
        box = st.container(border=True)
        ico = "🟢" if c["type"] == "CALL" else "🔴"
        g_tag = "🏆 عقد ذهبي | " if c["gold"] else ""
        box.subheader(f"{ico} {c['ticker']} | {c['type']} ${c['strike']}")
        box.success(f"{g_tag}نسبة النجاح: **{c['win']}%** • سيولة: **{c['ratio']}x**")
        m1, m2, m3 = box.columns(3)
        m1.metric("سعر العقد", f"${c['price']}", f"التكلفة: ${round(c['price']*100, 1)}")
        m2.metric("الهدف (+35%)", f"${c['target']}")
        m3.metric("الوقف (-30%)", f"${c['stop']}")
        box.write(f"📅 **الانتهاء:** {c['exp']} ({c['dte']} يوم) | **الحجم:** {c['vol']} | **IV:** {c['iv']}%")
        box.code(c["sym"], language=None)
        box.link_button(f"📲 فتح {c['ticker']} في منصة سهم", "https://sahmcapital.com" + c["ticker"] + ".US", use_container_width=True)

    st.divider()
    st.subheader("📊 حالة الأسهم والمؤشرات (الاستوكاستك)")
    stocks_res = st.session_state.get("s_list", None)
    for s in (stocks_res or []):
        sb = st.container(border=True)
        ca, cb = sb.columns([3, 1])
        ca.markdown(f"**{s['ticker']}** (${s['price']})")
        if s["trend"] == "CALL": cb.success("🟢 CALL")
        if s["trend"] == "PUT": cb.error("🔴 PUT")
        if s["trend"] == "NEUTRAL": cb.info("⚪ عرضي")
        sb.caption(f"{s['reason']} | استوكاستك %K={s['k']} / %D={s['d']} | RSI={s['rsi']}")

with tab_ext:
    st.subheader("🔬 كشف وتحليل العقد الخارجي")
    st.caption("ألصق رمز العقد المنسوخ من منصة سهم أو اختر السهم وأدخل بيانات العقد لفحصه:")
    occ = st.text_input("لصق رمز العقد الخارجي (مثال: NVDA261218C00145000):")
    p = parse_occ(occ) if occ else None
    if p: st.success(f"تم التعرف على العقد: **{p['ticker']}** | **{p['type']}** | سترايك **${p['strike']}** | ينتهي **{p['exp']}**")
    sel = st.selectbox("أو اختر الشركة من السوق الأمريكي:", options=us_stocks, index=0)
    def_t = p["ticker"] if p else sel.split(" - ")[0].strip()
    def_idx = (0 if p["type"] == "CALL" else 1) if p else 0
    def_str = float(p["strike"]) if p else 140.0
    col1, col2 = st.columns(2)
    c_type = col1.selectbox("نوع العقد:", ["CALL", "PUT"], index=def_idx)
    c_entry = col1.number_input("سعر العقد في سهم ($):", min_value=0.05, value=2.50, step=0.05)
    c_strike = col2.number_input("سعر التنفيذ (Strike):", min_value=0.5, value=def_str, step=0.5)
    c_qty = col2.number_input("عدد العقود:", min_value=1, value=1, step=1)
    if st.button("🔍 اكشف على العقد واحسب نسبة النجاح", type="primary", use_container_width=True):
        res = analyze_stock(def_t)
        if not res: st.error("تعذر جلب بيانات السهم حالياً.")
        if res:
