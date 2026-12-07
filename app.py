import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن الذكي AI Pro", page_icon="🎯", layout="centered")

st.markdown("""
    <style>
    .main { direction: rtl; text-align: right; }
    div.stButton > button {
        width: 100%; background-color: #00C853; color: white;
        font-size: 20px; font-weight: bold; border-radius: 12px; padding: 14px;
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
    .badge {
        background-color: rgba(255,255,255,0.15); padding: 3px 8px;
        border-radius: 6px; font-size: 13px; margin-left: 5px;
    }
    </style>
""", unsafe_allow_html=True)

st.title("🎯 صائد الأوبشن الذكي Pro")
st.caption("تحليل آلي للاتجاه والسيولة مع إدارة رأس المال وأهداف الخروج")

with st.expander("⚙️ إعدادات المحفظة والفلاتر (اضغط للتعديل)", expanded=True):
    col1, col2 = st.columns(2)
    with col1:
        budget = st.number_input("ميزانيتك للصفقة ($):", min_value=100, max_value=50000, value=1000, step=100)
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

def analyze_stock(symbol):
    ticker = yf.Ticker(symbol.strip().upper())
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

    score = 50
    if "صارم" in mode:
        if rsi > 55 and current_price > ema9 > ema20:
            signal, reason = "CALL", f"اتجاه صاعد مؤكد (RSI: {rsi:.1f})"
            score += 25
        elif rsi < 45 and current_price < ema9 < ema20:
            signal, reason = "PUT", f"اتجاه هابط مؤكد (RSI: {rsi:.1f})"
            score += 25
        else:
            return None
    else:
        if current_price >= ema9 or rsi >= 50:
            signal, reason = "CALL", f"ميل صاعد (RSI: {rsi:.1f} | فوق متوسط 9)"
            score += 15 if current_price > ema20 else 5
        else:
            signal, reason = "PUT", f"ميل هابط (RSI: {rsi:.1f} | تحت متوسط 9)"
            score += 15 if current_price < ema20 else 5

    exps = ticker.options
    if not exps:
        return None

    today = datetime.now()
    valid_exps = []
    for exp in exps:
        dte = (datetime.strptime(exp, "%Y-%m-%d") - today).days
        if min_dte <= dte <= max_dte:
            valid_exps.append((exp, dte))

    if not valid_exps:
        return None

    chosen_exp, dte = valid_exps[0]
    chain = ticker.option_chain(chosen_exp)
    df = chain.calls.copy() if signal == "CALL" else chain.puts.copy()

    df['openInterest'] = df['openInterest'].fillna(0)
    df['volume'] = df['volume'].fillna(0)
    df['bid'] = df['bid'].fillna(0)
    df['ask'] = df['ask'].fillna(0)
    df['lastPrice'] = df['lastPrice'].fillna(0)

    df = df[df['openInterest'] >= 20]
    if "صارم" in mode:
        df = df[df['volume'] >= 50]

    # استخدام متوسط العرض والطلب إذا كان السوق مفتوحاً، أو آخر سعر إذا كان مغلقاً
    df['mid_price'] = np.where((df['bid'] > 0) & (df['ask'] > 0), (df['bid'] + df['ask']) / 2, df['lastPrice'])
    df = df[df['mid_price'] > 0.10]
    df['contract_cost'] = df['mid_price'] * 100
    df = df[df['contract_cost'] <= budget]

    if signal == "CALL":
        df = df[(df['strike'] >= current_price * 0.97) & (df['strike'] <= current_price * 1.06)]
    else:
        df = df[(df['strike'] <= current_price * 1.03) & (df['strike'] >= current_price * 0.94)]

    if df.empty:
        return None

    df['liquidity'] = df['openInterest'] + (df['volume'] * 2)
    best = df.sort_values(by='liquidity', ascending=False).iloc[0]

    if best['ask'] > 0 and best['bid'] > 0:
        spread = best['ask'] - best['bid']
        if spread <= 0.15:
            spread_status = "ممتازة (سبريد ضيق)"
            score += 15
        elif spread <= 0.40:
            spread_status = "جيدة"
            score += 5
        else:
            spread_status = "سبريد واسع"
            score -= 10
    else:
        spread_status = "السوق مغلق (آخر إغلاق)"

    qty = max(1, int(budget // best['contract_cost']))
    tp1 = round(float(best['mid_price']) * 1.25, 2)
    tp2 = round(float(best['mid_price']) * 1.50, 2)
    sl = round(float(best['mid_price']) * 0.80, 2)
    iv_val = round(float(best['impliedVolatility']) * 100, 1) if pd.notna(best['impliedVolatility']) else 0

    return {
        "symbol": symbol.strip().upper(),
        "price": round(current_price, 2),
        "signal": signal,
        "strike": float(best['strike']),
        "exp": chosen_exp,
        "dte": dte,
        "contract_price": round(float(best['mid_price']), 2),
        "cost": round(float(best['contract_cost']), 2),
        "qty": qty,
        "tp1": tp1,
        "tp2": tp2,
        "sl": sl,
        "spread_status": spread_status,
        "iv": iv_val,
        "oi": int(best['openInterest']),
        "score": min(score, 98),
        "reason": reason
    }

if st.button("🚀 افحص السوق وأعطني أفضل العقود الآن"):
    symbols = [s for s in tickers_input.split(",") if s.strip()]
    results = []
    errors = []
    progress = st.progress(0)

    for idx, sym in enumerate(symbols):
        try:
            res = analyze_stock(sym)
            if res:
                results.append(res)
        except Exception as e:
            errors.append(f"{sym}: {str(e)}")
        progress.progress((idx + 1) / len(symbols))

    results = sorted(results, key=lambda x: x['score'], reverse=True)

    if results:
        st.success(f"تم العثور على {len(results)} فرص مطابقة لميزانيتك (${budget}):")
        for res in results:
            card_class = "card-call" if res['signal'] == "CALL" else "card-put"
            icon = "🟢" if res['signal'] == "CALL" else "🔴"
            label = "CALL (صعود)" if res['signal'] == "CALL" else "PUT (هبوط)"
            st.markdown(f"""
            <div class="{card_class}">
                <h3>{icon} {res['symbol']} — ادخل عقد {label} <span class="badge">تقييم القوة: {res['score']}/100</span></h3>
                <p><b>سعر السهم:</b> ${res['price']} | <b>سعر التنفيذ (Strike):</b> ${res['strike']}</p>
                <p><b>المدة:</b> {res['dte']} يوم ({res['exp']}) | <b>السيولة:</b> {res['spread_status']}</p>
                <hr style="border-color: rgba(255,255,255,0.1);">
                <p>💰 <b>سعر العقد:</b> ${res['contract_price']} (التكلفة: ${res['cost']}) ⬅️ <b>اشترِ {res['qty']} عقد</b></p>
                <p>🎯 <b>أهداف البيع:</b> هدف أول <b>${res['tp1']}</b> (+25%) | هدف ثاني <b>${res['tp2']}</b> (+50%)</p>
                <p>🛑 <b>وقف الخسارة:</b> بيع فوري إذا نزل العقد إلى <b>${res['sl']}</b> (-20%)</p>
                <small>💡 التحليل: {res['reason']} | عقود مفتوحة (OI): {res['oi']} | التقلب IV: {res['iv']}%</small>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.warning("⚠️ لا توجد عقود مطابقة للميزانية الحالية، جرب زيادة الميزانية إلى 2000$ من الأعلى.")
        if errors:
            with st.expander("تفاصيل تقنية (للمراجعة)"):
                st.write(errors[:3])
