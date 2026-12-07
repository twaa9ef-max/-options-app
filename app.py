import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

# إعدادات الصفحة لتظهر كتطبيق جوال أنيق
st.set_page_config(page_title="صائد الأوبشن الذكي AI", page_icon="📈", layout="centered")

# تنسيق عربي وواجهة داكنة احترافية
st.markdown("""
    <style>
    .main { direction: rtl; text-align: right; }
    div.stButton > button {
        width: 100%; background-color: #00C853; color: white;
        font-size: 20px; font-weight: bold; border-radius: 12px; padding: 14px;
    }
    .card-call {
        background-color: #0d2b1d; border-right: 6px solid #00E676;
        padding: 15px; border-radius: 10px; margin-bottom: 15px; color: white;
    }
    .card-put {
        background-color: #2b0d11; border-right: 6px solid #FF1744;
        padding: 15px; border-radius: 10px; margin-bottom: 15px; color: white;
    }
    </style>
""", unsafe_allow_html=True)

st.title("🤖 صائد عقود الأوبشن الذكي")
st.caption("ماسح آلي يحلل الزخم والسيولة لاقتناص أفضل عقود Call و Put")

# إعدادات المستخدم السهلة في الواجهة
with st.expander("⚙️ ضبط الفلاتر وقائمة الأسهم (اضغط للتعديل)", expanded=False):
    tickers_input = st.text_input("قائمة الأسهم (افصل بينها بفاصلة):", "NVDA, TSLA, AAPL, AMD, META, MSFT, AMZN, SPY, QQQ")
    style = st.selectbox("نوع المضاربة (مدة العقد):", [
        "متوازن (من 10 إلى 30 يوم - الأفضل والأكثر أماناً)",
        "مضاربة سريعة (من 3 إلى 9 أيام - مخاطرة عالية)"
    ])
    max_price = st.number_input("أقصى سعر للعقد الواحد بالدولار ($):", min_value=50, max_value=5000, value=600)

min_dte, max_dte = (10, 30) if "متوازن" in style else (3, 9)

def analyze_stock(symbol):
    ticker = yf.Ticker(symbol.strip().upper())
    hist = ticker.history(period="1mo")
    if len(hist) < 20:
        return None

    close = hist['Close']
    current_price = close.iloc[-1]

    # 1. حساب مؤشر RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean().iloc[-1]
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
    rsi = 100 - (100 / (1 + (gain / loss))) if loss != 0 else 50

    # 2. حساب المتوسطات المتحركة (EMA 9 و EMA 20) لتأكيد الاتجاه
    ema9 = close.ewm(span=9, adjust=False).mean().iloc[-1]
    ema20 = close.ewm(span=20, adjust=False).mean().iloc[-1]

    # منطق القرار الذكي
    if rsi > 56 and current_price > ema9 > ema20:
        signal = "CALL"
        reason = f"اتجاه صاعد قوي (RSI: {rsi:.1f} | السعر فوق المتوسطات)"
    elif rsi < 44 and current_price < ema9 < ema20:
        signal = "PUT"
        reason = f"اتجاه هابط قوي (RSI: {rsi:.1f} | السعر تحت المتوسطات)"
    else:
        return None

    # 3. البحث عن أفضل تاريخ انتهاء
    today = datetime.now()
    valid_exps = []
    for exp in ticker.options:
        dte = (datetime.strptime(exp, "%Y-%m-%d") - today).days
        if min_dte <= dte <= max_dte:
            valid_exps.append((exp, dte))

    if not valid_exps:
        return None

    chosen_exp, dte = valid_exps[0]
    chain = ticker.option_chain(chosen_exp)
    df = chain.calls if signal == "CALL" else chain.puts

    # فلترة السيولة والميزانية
    df = df[(df['volume'] >= 50) & (df['openInterest'] >= 100)].copy()
    df['contract_cost'] = df['lastPrice'] * 100
    df = df[df['contract_cost'] <= max_price]

    if signal == "CALL":
        df = df[(df['strike'] >= current_price * 0.99) & (df['strike'] <= current_price * 1.04)]
    else:
        df = df[(df['strike'] <= current_price * 1.01) & (df['strike'] >= current_price * 0.96)]

    if df.empty:
        return None

    # اختيار العقد الأعلى سيولة وزخم
    df['score'] = (df['volume'] / (df['openInterest'] + 1)) * df['volume']
    best = df.sort_values(by='score', ascending=False).iloc[0]

    return {
        "symbol": symbol.strip().upper(),
        "price": round(current_price, 2),
        "signal": signal,
        "strike": best['strike'],
        "exp": chosen_exp,
        "dte": dte,
        "cost": round(best['contract_cost'], 2),
        "iv": round(best['impliedVolatility'] * 100, 1),
        "vol": int(best['volume']),
        "reason": reason
    }

# زر التشغيل الرئيسي
if st.button("🚀 افحص السوق وأعطني أفضل العقود الآن"):
    symbols = [s for s in tickers_input.split(",") if s.strip()]
    found = 0
    progress = st.progress(0)

    for idx, sym in enumerate(symbols):
        try:
            res = analyze_stock(sym)
            if res:
                found += 1
                if res['signal'] == "CALL":
                    st.markdown(f"""
                    <div class="card-call">
                        <h3>🟢 {res['symbol']} — ادخل عقد CALL (صعود)</h3>
                        <p><b>سعر السهم الحالي:</b> ${res['price']}</p>
                        <p><b>سعر التنفيذ (Strike):</b> ${res['strike']} | <b>المدة:</b> {res['dte']} يوم ({res['exp']})</p>
                        <p><b>تكلفة العقد الواحد:</b> ${res['cost']} | <b>التقلب الضمني (IV):</b> {res['iv']}%</p>
                        <small>💡 السبب الفني: {res['reason']}</small>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class="card-put">
                        <h3>🔴 {res['symbol']} — ادخل عقد PUT (هبوط)</h3>
                        <p><b>سعر السهم الحالي:</b> ${res['price']}</p>
                        <p><b>سعر التنفيذ (Strike):</b> ${res['strike']} | <b>المدة:</b> {res['dte']} يوم ({res['exp']})</p>
                        <p><b>تكلفة العقد الواحد:</b> ${res['cost']} | <b>التقلب الضمني (IV):</b> {res['iv']}%</p>
                        <small>💡 السبب الفني: {res['reason']}</small>
                    </div>
                    """, unsafe_allow_html=True)
        except Exception:
            pass
        progress.progress((idx + 1) / len(symbols))

    if found == 0:
        st.warning("⚠️ السوق حالياً في مسار عرضي أو لا توجد عقود تطابق شروط السيولة والميزانية. جرب توسيع الفلاتر أو إضافة أسهم أخرى.")

