import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timedelta

# 1. إعدادات الصفحة لتناسب شاشة الجوال
st.set_page_config(
    page_title="صائد الأوبشن الذكي Pro",
    page_icon="🎯",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# 2. تحسين التصميم (CSS) للجوال والأزرار الكبيرة
st.markdown("""
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        padding-left: 1rem;
        padding-right: 1rem;
    }
    .stButton>button {
        width: 100%;
        border-radius: 12px;
        height: 3.2em;
        font-weight: bold;
        font-size: 16px;
    }
    .option-card {
        background-color: #1E2129;
        border-radius: 15px;
        padding: 16px;
        margin-bottom: 14px;
        border-right: 6px solid #00C853;
        box-shadow: 0 4px 6px rgba(0,0,0,0.3);
    }
    .option-card.put {
        border-right-color: #FF3D00;
    }
    .metric-badge {
        background-color: #2B303C;
        padding: 4px 10px;
        border-radius: 8px;
        font-size: 13px;
        margin-left: 5px;
        display: inline-block;
        margin-top: 5px;
    }
    </style>
""", unsafe_allow_html=True)

# 3. دالة إرسال تنبيهات تيليجرام
def send_telegram_alert(bot_token, chat_id, message):
    if not bot_token or not chat_id:
        return False
    url = f"https://telegram.org{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, json=payload, timeout=5)
        return r.status_code == 200
    except Exception:
        return False

# 4. دالة حساب المؤشرات الفنية للسهم (مع تسريع الأداء)
@st.cache_data(ttl=180)
def get_stock_signals(ticker):
    try:
        stock = yf.Ticker(ticker)
        df = stock.history(period="1mo", interval="1h")
        if df.empty or len(df) < 25:
            return None

        # حساب المتوسطات المتحركة EMA 9 و EMA 21
        df['EMA9'] = df['Close'].ewm(span=9, adjust=False).mean()
        df['EMA21'] = df['Close'].ewm(span=21, adjust=False).mean()

        # حساب مؤشر القوة النسبية RSI
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))

        latest = df.iloc[-1]
        price = round(latest['Close'], 2)
        ema9 = latest['EMA9']
        ema21 = latest['EMA21']
        rsi = round(latest['RSI'], 1)

        # تحديد الاتجاه الذكي
        if ema9 > ema21 and 45 <= rsi <= 68:
            trend = "CALL"
            reason = f"تقاطع إيجابي (EMA9 > EMA21) وزخم صاعد (RSI: {rsi})"
        elif ema9 < ema21 and 32 <= rsi <= 55:
            trend = "PUT"
            reason = f"تقاطع سلبي (EMA9 < EMA21) وزخم هابط (RSI: {rsi})"
        else:
            trend = "NEUTRAL"
            reason = f"اتجاه عرضي أو تشبع (RSI: {rsi})"

        return {
            "price": price,
            "rsi": rsi,
            "trend": trend,
            "reason": reason,
            "expirations": stock.options
        }
    except Exception:
        return None

# 5. دالة جلب وفلترة أفضل العقود
@st.cache_data(ttl=180)
def scan_best_contracts(ticker, trend, expirations, min_days, max_days, max_price):
    results = []
    today = datetime.now().date()
    stock = yf.Ticker(ticker)

    for exp_str in expirations:
        exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
        dte = (exp_date - today).days

        if min_days <= dte <= max_days:
            try:
                chain = stock.option_chain(exp_str)
                df = chain.calls if trend == "CALL" else chain.puts
                
                # فلترة العقود حسب السعر والسيولة
                df = df[
                    (df['lastPrice'] > 0.10) &
                    (df['lastPrice'] <= max_price) &
                    (df['volume'] >= 50) &
                    (df['openInterest'] >= 50)
                ].copy()

                if not df.empty:
                    # معادلة تقييم قوة العقد (السيولة غير الاعتيادية)
                    df['Vol_OI_Ratio'] = round(df['volume'] / df['openInterest'], 2)
                    df['Spread'] = round(df['ask'] - df['bid'], 2)
                    
                    # استبعاد العقود ذات الفارق السعري الكبير (Spread)
                    df = df[df['Spread'] <= (df['lastPrice'] * 0.25)]
                    
                    # ترتيب حسب أعلى نسبة سيولة
                    df = df.sort_values(by=['Vol_OI_Ratio', 'volume'], ascending=False).head(3)

                    for _, row in df.iterrows():
                        results.append({
                            "contractSymbol": row['contractSymbol'],
                            "type": trend,
                            "strike": row['strike'],
                            "exp": exp_str,
                            "dte": dte,
                            "price": round(row['lastPrice'], 2),
                            "bid": round(row['bid'], 2),
                            "ask": round(row['ask'], 2),
                            "volume": int(row['volume']),
                            "oi": int(row['openInterest']),
                            "ratio": row['Vol_OI_Ratio'],
                            "iv": round(row['impliedVolatility'] * 100, 1)
                        })
            except Exception:
                continue

    # ترتيب النتائج النهائية من الأقوى للأضعف
    results = sorted(results, key=lambda x: x['ratio'], reverse=True)
    return results[:5]

# --- واجهة المستخدم الرئيسية ---
st.title("🎯 صائد الأوبشن الذكي Pro")
st.caption("نسخة الجوال المطورة • تحليل فني + فلترة سيولة + نسخ سريع لمنصة سهم")

# القائمة الجانبية للإعدادات والتنبيهات
with st.sidebar:
    st.header("⚙️ إعدادات الفلترة والتنبيهات")
    min_dte = st.slider("أقل مدة للعقد (أيام)", 1, 30, 5)
    max_dte = st.slider("أقصى مدة للعقد (أيام)", 7, 90, 21)
    max_contract_price = st.number_input("أقصى سعر للعقد ($)", min_value=0.5, max_value=50.0, value=5.0, step=0.5)
    
    st.divider()
    st.subheader("📲 تنبيهات تيليجرام الفورية")
    enable_tg = st.checkbox("تفعيل إرسال التنبيهات")
    tg_token = st.text_input("Bot Token", type="password")
    tg_chat_id = st.text_input("Chat ID")

# اختيار الأسهم أو كتابتها
default_tickers = "NVDA, TSLA, AAPL, AMD, META, AMZN, MSFT, SPY, QQQ"
tickers_input = st.text_input("الأسهم المستهدفة (افصل بينها بفاصلة):", value=default_tickers)

# أزرار التحكم السريعة
col1, col2 = st.columns([2, 1])
with col1:
    scan_btn = st.button("🚀 افحص السوق الآن", type="primary")
with col2:
    if st.button("🔄 تحديث"):
        st.cache_data.clear()
        st.rerun()

# تنفيذ الفحص وعرض النتائج
if scan_btn:
    tickers = [t.strip().upper() for t in tickers_input.split(",") if t.strip()]
    
    if not tickers:
        st.warning("الرجاء إدخال رمز سهم واحد على الأقل.")
    else:
        progress_bar = st.progress(0)
        found_any = False

        for idx, ticker in enumerate(tickers):
            progress_bar.progress((idx + 1) / len(tickers))
            signal = get_stock_signals(ticker)

            if signal and signal['trend'] in ["CALL", "PUT"]:
                contracts = scan_best_contracts(
                    ticker, 
                    signal['trend'], 
                    signal['expirations'], 
                    min_dte, 
                    max_dte, 
                    max_contract_price
                )

                if contracts:
                    found_any = True
                    st.subheader(f"📌 {ticker} (${signal['price']}) — إشارة {signal['trend']}")
                    st.info(f"💡 **سبب الدخول:** {signal['reason']}")

                    for c in contracts:
                        card_class = "option-card" if c['type'] == "CALL" else "option-card put"
                        emoji = "🟢" if c['type'] == "CALL" else "🔴"
                        
                        # تصميم بطاقة العقد للجوال
                        st.markdown(f"""
                        <div class="{card_class}">
                            <div style="display:flex; justify-content:space-between; align-items:center;">
                                <span style="font-size:18px; font-weight:bold;">{emoji} {c['type']} ${c['strike']}</span>
                                <span style="font-size:18px; font-weight:bold; color:#00E676;">${c['price']}</span>
                            </div>
                            <div style="color:#B0BEC5; font-size:14px; margin-top:4px;">
                                📅 الانتهاء: <b>{c['exp']}</b> (متبقي {c['dte']} يوم)
                            </div>
                            <div style="margin-top:8px;">
                                <span class="metric-badge">🔥 سيولة Vol/OI: <b>{c['ratio']}x</b></span>
                                <span class="metric-badge">📊 الحجم: <b>{c['volume']}</b></span>
                                <span class="metric-badge">⚡ التذبذب IV: <b>{c['iv']}%</b></span>
                            </div>
                        </div>
                        """, unsafe_allow_html=True)

                        # مربع نسخ سريع لرمز العقد (ممتاز لمنصة سهم)
                        st.caption("اضغط على أيقونة النسخ بالأسفل للبحث عن العقد في منصة سهم:")
                        st.code(c['contractSymbol'], language=None)

                        # إرسال تنبيه تيليجرام إذا كان مفعلاً وقوة السيولة عالية
                        if enable_tg and c['ratio'] >= 1.5:
                            msg = (
                                f"🎯 *فرصة أوبشن ذهبية ({ticker})*\n"
                                f"النوع: *{c['type']}* | سترايك: *${c['strike']}*\n"
                                f"السعر: *${c['price']}* | الانتهاء: *{c['exp']}* ({c['dte']} يوم)\n"
