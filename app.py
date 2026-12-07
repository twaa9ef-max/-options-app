import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن — نسخة منصة سهم", page_icon="🦅", layout="centered")

st.markdown("""
    <style>
    .main { direction: rtl; text-align: right; }
    div.stButton > button {
        width: 100%; background-color: #00C853; color: white;
        font-size: 19px; font-weight: bold; border-radius: 12px; padding: 13px;
        border: none;
    }
    .card-call {
        background-color: #0d2b1d; border-right: 6px solid #00E676;
        padding: 16px; border-radius: 12px; margin-bottom: 16px; color: white;
    }
    .card-put {
        background-color: #2b0d11; border-right: 6px solid #FF1744;
        padding: 16px; border-radius: 12px; margin-bottom: 16px; color: white;
    }
    .sahm-box {
        background-color: rgba(0, 0, 0, 0.35); padding: 12px;
        border-radius: 8px; margin-top: 10px; border: 1px dashed rgba(255,255,255,0.3);
    }
    .badge {
        background-color: rgba(255,255,255,0.15); padding: 3px 8px;
        border-radius: 6px; font-size: 13px; margin-left: 5px;
    }
    </style>
""", unsafe_allow_html=True)

st.title("🦅 صائد الأوبشن الذكي — إصدار سهم")
st.caption("ماسح آلي للفرص + فاحص مخصص للعقود التي تختارها بنفسك")

def build_occ_symbol(ticker_sym, exp_str, opt_type, strike_val):
    dt = datetime.strptime(exp_str, "%Y-%m-%d").strftime("%y%m%d")
    cp = "C" if opt_type == "CALL" else "P"
    strike_int = int(round(strike_val * 1000))
    return f"{ticker_sym}{dt}{cp}{strike_int:08d}"

def get_stock_technicals(ticker):
    hist = ticker.history(period="1mo")
    if hist is None or len(hist) < 15:
        return None
    close = hist['Close']
    current_price = float(close.iloc[-1])

    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean().iloc[-1]
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
    rsi = float(100 - (100 / (1 + (gain / loss)))) if loss != 0 else 50.0

    ema9 = float(close.ewm(span=9, adjust=False).mean().iloc[-1])
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])

    return {"price": current_price, "rsi": rsi, "ema9": ema9, "ema20": ema20}

def render_contract_card(res, budget):
    card_class = "card-call" if res['signal'] == "CALL" else "card-put"
    icon = "🟢" if res['signal'] == "CALL" else "🔴"
    label = "CALL (صعود)" if res['signal'] == "CALL" else "PUT (هبوط)"

    st.markdown(f"""
    <div class="{card_class}">
        <h3>{icon} {res['symbol']} — عقد {label} <span class="badge">تقييم الجودة: {res['score']}/100</span></h3>
        <p><b>سعر السهم:</b> ${res['price']} | <b>السترايك (Strike):</b> ${res['strike']} | <b>الانتهاء:</b> {res['exp']} ({res['dte']} يوم)</p>
        <div class="sahm-box">
            <b>📋 خطوات التنفيذ في تطبيق سهم (بميزانية ${budget}):</b><br>
            1️⃣ <b>الكمية المقترحة:</b> اشترِ <b>{res['qty']} عقد</b> بسعر حدود <b>${res['contract_price']}</b> (التكلفة: ${res['cost'] * res['qty']:.0f} | عمولة سهم التقديرية: ${res['fees']})<br>
            2️⃣ <b>أمر جني الربح (TP):</b> بيع محدد عند <b>${res['tp1']}</b> (صافي ربح متوقع: <b>~{res['profit_sar']} ريال</b>) أو هدف ثاني <b>${res['tp2']}</b><br>
            3️⃣ <b>أمر وقف الخسارة (SL):</b> بيع مشروط عند <b>${res['sl']}</b> لحماية المحفظة
        </div>
        <small>💡 التحليل: {res['reason']} | السيولة: {res['spread_status']} | عقود مفتوحة: {res['oi']} | التقلب IV: {res['iv']}%</small>
    </div>
    """, unsafe_allow_html=True)
    st.caption("رمز العقد للبحث المباشر في تطبيق سهم (اضغط أيقونة النسخ):")
    st.code(res['occ'], language="text")

tab1, tab2 = st.tabs(["🦅 ماسح السوق الذكي", "🔍 فحص عقد من عندي"])

with tab1:
    with st.expander("⚙️ إعدادات المحفظة والفلاتر", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            budget = st.number_input("ميزانيتك للصفقة ($):", min_value=100, max_value=50000, value=1500, step=100, key="b1")
            style = st.selectbox("مدة العقد (DTE):", [
                "متوازن (7 إلى 35 يوم - الأفضل)",
                "مضاربة سريعة (2 إلى 7 أيام)"
            ])
        with col2:
            mode = st.selectbox("وضع الفحص:", [
                "مرن (يعمل 24 ساعة حتى قبل الافتتاح)",
                "صارم (وقت تداول السوق الأمريكي فقط)"
            ])
            list_choice = st.selectbox("قائمة الأسهم:", [
                "أسهم تقنية قيادية (نقية)",
                "السوق العام (شامل المؤشرات)",
                "قائمة مخصصة (أكتبها بنفسي)"
            ])

        if list_choice == "أسهم تقنية قيادية (نقية)":
            tickers_input = "NVDA, AAPL, MSFT, AMD, AVGO, CRM, ADBE, QCOM, MU, ORCL"
        elif list_choice == "السوق العام (شامل المؤشرات)":
            tickers_input = "NVDA, TSLA, AAPL, AMD, META, MSFT, AMZN, SPY, QQQ"
        else:
            tickers_input = st.text_input("اكتب رموز الأسهم مفصولة بفاصلة:", "NVDA, AAPL, TSLA, AMD")

    min_dte, max_dte = (7, 35) if "متوازن" in style else (2, 7)

    if st.button("🚀 افحص السوق وجهّز أوامر سهم"):
        symbols = [s for s in tickers_input.split(",") if s.strip()]
        results = []
        progress = st.progress(0)

        for idx, sym in enumerate(symbols):
            try:
                s_clean = sym.strip().upper()
                ticker = yf.Ticker(s_clean)
                tech = get_stock_technicals(ticker)
                if not tech:
                    continue

                current_price, rsi, ema9, ema20 = tech['price'], tech['rsi'], tech['ema9'], tech['ema20']
                score = 50
                if "صارم" in mode:
                    if rsi > 55 and current_price > ema9 > ema20:
                        signal, reason = "CALL", f"اتجاه صاعد مؤكد (RSI: {rsi:.1f})"
                        score += 25
                    elif rsi < 45 and current_price < ema9 < ema20:
                        signal, reason = "PUT", f"اتجاه هابط مؤكد (RSI: {rsi:.1f})"
                        score += 25
                    else:
                        continue
                else:
                    if current_price >= ema9 or rsi >= 50:
                        signal, reason = "CALL", f"ميل صاعد (RSI: {rsi:.1f} | فوق متوسط 9)"
                        score += 15 if current_price > ema20 else 5
                    else:
                        signal, reason = "PUT", f"ميل هابط (RSI: {rsi:.1f} | تحت متوسط 9)"
                        score += 15 if current_price < ema20 else 5

                today = datetime.now()
                valid_exps = [(exp, (datetime.strptime(exp, "%Y-%m-%d") - today).days) for exp in ticker.options if min_dte <= (datetime.strptime(exp, "%Y-%m-%d") - today).days <= max_dte]
                if not valid_exps:
                    continue

                chosen_exp, dte = valid_exps[0]
                chain = ticker.option_chain(chosen_exp)
                df = chain.calls.copy() if signal == "CALL" else chain.puts.copy()
                df = df[df['openInterest'].fillna(0) >= 20]
                if "صارم" in mode:
                    df = df[df['volume'].fillna(0) >= 50]

                df['mid_price'] = np.where((df['bid'] > 0) & (df['ask'] > 0), (df['bid'] + df['ask']) / 2, df['lastPrice'])
                df = df[df['mid_price'] > 0.10]
                df['contract_cost'] = df['mid_price'] * 100
                df = df[df['contract_cost'] <= budget]

                if signal == "CALL":
                    df = df[(df['strike'] >= current_price * 0.97) & (df['strike'] <= current_price * 1.06)]
                else:
                    df = df[(df['strike'] <= current_price * 1.03) & (df['strike'] >= current_price * 0.94)]

                if df.empty:
                    continue

                df['liquidity'] = df['openInterest'].fillna(0) + (df['volume'].fillna(0) * 2)
                best = df.sort_values(by='liquidity', ascending=False).iloc[0]

                spread_status = "السوق مغلق (آخر إغلاق)"
                if best['ask'] > 0 and best['bid'] > 0:
                    spread = best['ask'] - best['bid']
                    spread_status = "ممتازة (سبريد ضيق)" if spread <= 0.15 else ("جيدة" if spread <= 0.40 else "سبريد واسع")
                    score += 15 if spread <= 0.15 else (5 if spread <= 0.40 else -10)

                c_price = float(best['mid_price'])
                qty = max(1, int(budget // (c_price * 100)))
                fees = round(qty * 1.50, 2)
                tp1 = round(c_price * 1.25, 2)

                results.append({
                    "symbol": s_clean, "occ": build_occ_symbol(s_clean, chosen_exp, signal, float(best['strike'])),
                    "price": round(current_price, 2), "signal": signal, "strike": float(best['strike']),
                    "exp": chosen_exp, "dte": dte, "contract_price": round(c_price, 2), "cost": round(c_price * 100, 2),
                    "qty": qty, "fees": fees, "tp1": tp1, "tp2": round(c_price * 1.50, 2), "sl": round(c_price * 0.80, 2),
                    "profit_sar": round((((tp1 - c_price) * 100 * qty) - fees) * 3.75, 1),
                    "spread_status": spread_status, "iv": round(float(best['impliedVolatility']) * 100, 1) if pd.notna(best['impliedVolatility']) else 0,
                    "oi": int(best['openInterest']), "score": min(score, 98), "reason": reason
                })
            except Exception:
                pass
            progress.progress((idx + 1) / len(symbols))

        results = sorted(results, key=lambda x: x['score'], reverse=True)
        if results:
            for res in results:
                render_contract_card(res, budget)
        else:
            st.warning("⚠️ لا توجد عقود مطابقة لميزانيتك الحالية، جرب زيادة الميزانية.")

with tab2:
    st.subheader("أدخل بيانات العقد لفحصه وتقييمه فوراً")
    c1, c2 = st.columns(2)
    with c1:
        custom_sym = st.text_input("رمز السهم (مثال: NVDA):", "NVDA").strip().upper()
