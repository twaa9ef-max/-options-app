import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن — إصدار سهم", page_icon="🦅", layout="centered")

st.markdown("""
<style>
.main { direction: rtl; text-align: right; }
div.stButton > button { width: 100%; background-color: #00C853; color: white; font-size: 19px; font-weight: bold; border-radius: 12px; padding: 13px; border: none; }
.card-call { background-color: #0d2b1d; border-right: 6px solid #00E676; padding: 16px; border-radius: 12px; margin-bottom: 16px; color: white; }
.card-put { background-color: #2b0d11; border-right: 6px solid #FF1744; padding: 16px; border-radius: 12px; margin-bottom: 16px; color: white; }
.sahm-box { background-color: rgba(0, 0, 0, 0.35); padding: 12px; border-radius: 8px; margin-top: 10px; border: 1px dashed rgba(255,255,255,0.3); }
.badge { background-color: rgba(255,255,255,0.15); padding: 3px 8px; border-radius: 6px; font-size: 13px; margin-left: 5px; }
</style>
""", unsafe_allow_html=True)

st.title("🦅 صائد الأوبشن الذكي — إصدار سهم")
st.caption("ماسح آلي للفرص + فاحص ذكي لأي عقد تختاره من منصة سهم")

def build_occ(sym, exp_str, opt_type, strike_val):
    dt = datetime.strptime(exp_str, "%Y-%m-%d").strftime("%y%m%d")
    cp = "C" if opt_type == "CALL" else "P"
    return f"{sym}{dt}{cp}{int(round(strike_val * 1000)):08d}"

def parse_input(raw):
    clean = raw.strip().upper()
    m = re.match(r"^([A-Z]{1,6})", clean)
    sym = m.group(1) if m else clean
    otype = "PUT" if (" P " in f" {clean} " or re.search(r"\dP\d", clean)) else "CALL"
    sm = re.search(r"[CP]\s*(\d+(?:\.\d+)?)$", clean)
    strike = float(sm.group(1)) if sm else None
    return sym, otype, strike

def get_tech(ticker):
    hist = ticker.history(period="1mo")
    if hist is None or len(hist) < 15:
        return None
    close = hist["Close"]
    price = float(close.iloc[-1])
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean().iloc[-1]
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
    rsi = float(100 - (100 / (1 + (gain / loss)))) if loss != 0 else 50.0
    ema9 = float(close.ewm(span=9, adjust=False).mean().iloc[-1])
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    return {"price": price, "rsi": rsi, "ema9": ema9, "ema20": ema20}

def show_card(res, budget):
    cls = "card-call" if res["signal"] == "CALL" else "card-put"
    icon = "🟢" if res["signal"] == "CALL" else "🔴"
    lbl = "CALL (صعود)" if res["signal"] == "CALL" else "PUT (هبوط)"
    st.markdown(f"""
    <div class="{cls}">
        <h3>{icon} {res['symbol']} — عقد {lbl} <span class="badge">الجودة: {res['score']}/100</span></h3>
        <p><b>سعر السهم:</b> ${res['price']} | <b>السترايك:</b> ${res['strike']} | <b>الانتهاء:</b> {res['exp']} ({res['dte']} يوم)</p>
        <div class="sahm-box">
            <b>📋 خطوات التنفيذ في تطبيق سهم (بميزانية ${budget}):</b><br>
            1️⃣ <b>الكمية:</b> اشترِ <b>{res['qty']} عقد</b> بسعر <b>${res['c_price']}</b> (التكلفة: ${res['cost'] * res['qty']:.0f} | عمولة سهم: ${res['fees']})<br>
            2️⃣ <b>جني الربح (TP):</b> بيع عند <b>${res['tp1']}</b> (صافي ربح: <b>~{res['profit_sar']} ريال</b>) أو هدف ثاني <b>${res['tp2']}</b><br>
            3️⃣ <b>وقف الخسارة (SL):</b> بيع مشروط عند <b>${res['sl']}</b> لحماية المحفظة
        </div>
        <small>💡 {res['reason']} | السيولة: {res['spread']} | عقود مفتوحة: {res['oi']} | IV: {res['iv']}%</small>
    </div>
    """, unsafe_allow_html=True)
    st.caption("رمز العقد للنسخ والبحث في تطبيق سهم:")
    st.code(res["occ"], language="text")

tab1, tab2 = st.tabs(["🦅 ماسح السوق الذكي", "🔍 فحص عقد من عندي"])

with tab1:
    with st.expander("⚙️ إعدادات المحفظة والفلاتر", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            budget = st.number_input("ميزانيتك ($):", 100, 50000, 1500, 100, key="b1")
            style = st.selectbox("مدة العقد:", ["متوازن (7 إلى 35 يوم)", "مضاربة سريعة (2 إلى 7 أيام)"])
        with c2:
            mode = st.selectbox("وضع الفحص:", ["مرن (24 ساعة)", "صارم (وقت التداول فقط)"])
            lchoice = st.selectbox("قائمة الأسهم:", ["أسهم تقنية قيادية", "السوق العام", "قائمة مخصصة"])
        if lchoice == "أسهم تقنية قيادية":
            t_in = "NVDA, AAPL, MSFT, AMD, AVGO, CRM, ADBE, QCOM, MU, ORCL"
        elif lchoice == "السوق العام":
            t_in = "NVDA, TSLA, AAPL, AMD, META, MSFT, AMZN, SPY, QQQ"
        else:
            t_in = st.text_input("رموز الأسهم:", "NVDA, AAPL, TSLA, AMD")

    min_d, max_d = (7, 35) if "متوازن" in style else (2, 7)

    if st.button("🚀 افحص السوق وجهّز أوامر سهم"):
        syms = [s.strip().upper() for s in t_in.split(",") if s.strip()]
        results = []
        bar = st.progress(0)
        for idx, s in enumerate(syms):
            try:
                tk = yf.Ticker(s)
                tech = get_tech(tk)
                if not tech:
                    continue
                cp, rsi, e9, e20 = tech["price"], tech["rsi"], tech["ema9"], tech["ema20"]
                score = 50
                if "صارم" in mode:
                    if rsi > 55 and cp > e9 > e20:
                        sig, rsn, score = "CALL", f"اتجاه صاعد مؤكد (RSI: {rsi:.1f})", score + 25
                    elif rsi < 45 and cp < e9 < e20:
                        sig, rsn, score = "PUT", f"اتجاه هابط مؤكد (RSI: {rsi:.1f})", score + 25
                    else:
                        continue
                else:
                    if cp >= e9 or rsi >= 50:
                        sig, rsn = "CALL", f"ميل صاعد (RSI: {rsi:.1f})"
                        score += 15 if cp > e20 else 5
                    else:
                        sig, rsn = "PUT", f"ميل هابط (RSI: {rsi:.1f})"
                        score += 15 if cp < e20 else 5

                today = datetime.now()
                exps = [(e, (datetime.strptime(e, "%Y-%m-%d") - today).days) for e in tk.options if min_d <= (datetime.strptime(e, "%Y-%m-%d") - today).days <= max_d]
                if not exps:
                    continue
                cexp, dte = exps[0]
                ch = tk.option_chain(cexp)
                df = ch.calls.copy() if sig == "CALL" else ch.puts.copy()
                df = df[df["openInterest"].fillna(0) >= 20]
                if "صارم" in mode:
                    df = df[df["volume"].fillna(0) >= 50]
                df["mid"] = np.where((df["bid"] > 0) & (df["ask"] > 0), (df["bid"] + df["ask"]) / 2, df["lastPrice"])
                df = df[(df["mid"] > 0.10) & (df["mid"] * 100 <= budget)]
                if sig == "CALL":
                    df = df[(df["strike"] >= cp * 0.97) & (df["strike"] <= cp * 1.06)]
                else:
                    df = df[(df["strike"] <= cp * 1.03) & (df["strike"] >= cp * 0.94)]
                if df.empty:
                    continue
                df["liq"] = df["openInterest"].fillna(0) + (df["volume"].fillna(0) * 2)
                best = df.sort_values(by="liq", ascending=False).iloc[0]

                sp_txt = "السوق مغلق"
                if best["ask"] > 0 and best["bid"] > 0:
                    sp = best["ask"] - best["bid"]
                    sp_txt = "ممتازة" if sp <= 0.15 else ("جيدة" if sp <= 0.40 else "واسعة")
                    score += 15 if sp <= 0.15 else (5 if sp <= 0.40 else -10)

                c_pr = float(best["mid"])
                qty = max(1, int(budget // (c_pr * 100)))
                fees = round(qty * 1.50, 2)
                tp1 = round(c_pr * 1.25, 2)
                results.append({
                    "symbol": s, "occ": build_occ(s, cexp, sig, float(best["strike"])),
                    "price": round(cp, 2), "signal": sig, "strike": float(best["strike"]),
                    "exp": cexp, "dte": dte, "c_price": round(c_pr, 2), "cost": round(c_pr * 100, 2),
                    "qty": qty, "fees": fees, "tp1": tp1, "tp2": round(c_pr * 1.50, 2), "sl": round(c_pr * 0.80, 2),
                    "profit_sar": round((((tp1 - c_pr) * 100 * qty) - fees) * 3.75, 1),
                    "spread": sp_txt, "iv": round(float(best["impliedVolatility"]) * 100, 1) if pd.notna(best["impliedVolatility"]) else 0,
                    "oi": int(best["openInterest"]), "score": min(score, 98), "reason": rsn
                })
            except Exception:
                pass
            bar.progress((idx + 1) / len(syms))

        results = sorted(results, key=lambda x: x["score"], reverse=True)
        if results:
            for r in results:
                show_card(r, budget)
        else:
            st.warning("⚠️ لا توجد عقود مطابقة لميزانيتك الحالية.")

with tab2:
    st.subheader("افحص أي عقد من اختيارك")
    raw_in = st.text_input("اكتب رمز السهم (مثل NVDA) أو صيغة العقد:", "NVDA")
    p_sym, p_type, p_strike = parse_input(raw_in)

    col_a, col_b = st.columns(2)
    with col_a:
        sel_type = st.selectbox("اتجاه العقد:", ["CALL (صعود)", "PUT (هبوط)"], index=0 if p_type == "CALL" else 1)
        clean_t = "CALL" if "CALL" in sel_type else "PUT"
    with col_b:
        b2 = st.number_input("ميزانيتك ($):", 100, 50000, 1500, 100, key="b2")

    if p_sym:
        try:
            tk2 = yf.Ticker(p_sym)
            exps2 = tk2.options
            if exps2:
                sel_exp = st.selectbox("تاريخ الانتهاء:", exps2)
                ch2 = tk2.option_chain(sel_exp)
                df2 = ch2.calls if clean_t == "CALL" else ch2.puts
                s_list = sorted(df2["strike"].tolist())
                tech2 = get_tech(tk2)
                cp2 = tech2["price"] if tech2 else s_list[len(s_list) // 2]
                tgt = p_strike if p_strike else cp2
                c_idx = min(range(len(s_list)), key=lambda i: abs(s_list[i] - tgt))
                sel_strike = st.selectbox("سعر التنفيذ (Strike):", s_list, index=c_idx)

                if st.button("🔍 قيّم هذا العقد الآن"):
