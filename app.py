import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from datetime import datetime

st.set_page_config(
    page_title="صائد الأوبشن الذكي - منصة سهم",
    page_icon="🟢",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# تصميم الواجهة والألوان المطابقة لمنصة سهم (Sahm Capital)
st.markdown("""
    <style>
    .stApp {
        background-color: #0B0F17;
        color: #FFFFFF;
    }
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2rem;
        padding-left: 0.8rem;
        padding-right: 0.8rem;
    }
    .stButton>button {
        width: 100%;
        border-radius: 12px;
        height: 3.2em;
        font-weight: bold;
        font-size: 16px;
        background: linear-gradient(90deg, #00C076 0%, #00995E 100%);
        color: white;
        border: none;
    }
    .sahm-header {
        background: linear-gradient(135deg, #121824 0%, #192233 100%);
        padding: 15px;
        border-radius: 15px;
        border-bottom: 3px solid #00C076;
        margin-bottom: 15px;
        text-align: center;
    }
    .sahm-card {
        background: #141A26;
        border-radius: 16px;
        padding: 16px;
        margin-bottom: 14px;
        border-right: 6px solid #00C076;
        box-shadow: 0 4px 12px rgba(0,0,0,0.4);
    }
    .sahm-card.put {
        border-right-color: #F6465D;
    }
    .win-badge {
        background-color: #00C076;
        color: #FFFFFF;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: bold;
        font-size: 14px;
    }
    .win-badge.med {
        background-color: #F0B90B;
        color: #0B0F17;
    }
    .info-pill {
        background-color: #1E2638;
        padding: 5px 10px;
        border-radius: 8px;
        font-size: 13px;
        margin-left: 4px;
        margin-top: 6px;
        display: inline-block;
        color: #EAECEF;
    }
    .sahm-link-btn {
        display: block;
        text-align: center;
        background-color: #1E293B;
        color: #00C076 !important;
        border: 1px solid #00C076;
        padding: 10px;
        border-radius: 10px;
        text-decoration: none;
        font-weight: bold;
        margin-top: 10px;
    }
    </style>
""", unsafe_allow_html=True)

# جلب قائمة جميع الشركات المدرجة في السوق الأمريكي (NASDAQ & NYSE)
@st.cache_data(ttl=86400)
def load_all_us_stocks():
    fallback = [
        "NVDA - NVIDIA Corp", "TSLA - Tesla Inc", "AAPL - Apple Inc",
        "AMD - Advanced Micro Devices", "META - Meta Platforms",
        "AMZN - Amazon.com Inc", "MSFT - Microsoft Corp", "GOOGL - Alphabet Inc",
        "SPY - SPDR S&P 500 ETF", "QQQ - Invesco QQQ Trust",
        "NFLX - Netflix Inc", "COIN - Coinbase Global", "PLTR - Palantir Technologies",
        "SMCI - Super Micro Computer", "ARM - Arm Holdings", "AVGO - Broadcom Inc",
        "MU - Micron Technology", "INTC - Intel Corp", "SOFI - SoFi Technologies",
        "MARA - Marathon Digital", "RIOT - Riot Platforms", "BABA - Alibaba Group",
        "NIO - NIO Inc", "RIVN - Rivian Automotive", "LCID - Lucid Group",
        "BA - Boeing Co", "DIS - Walt Disney Co", "UBER - Uber Technologies",
        "SHOP - Shopify Inc", "SQ - Block Inc", "PYPL - PayPal Holdings",
        "CRM - Salesforce Inc", "ORCL - Oracle Corp", "SNOW - Snowflake Inc"
    ]
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        r = requests.get("https://sec.gov", headers=headers, timeout=8)
        if r.status_code == 200:
            data = r.json()
            stocks_list = [f"{v['ticker']} - {v['title']}" for v in data.values()]
            return sorted(list(set(stocks_list)))
    except Exception:
        pass
    return fallback

def send_telegram_alert(bot_token, chat_id, message):
    if not bot_token or not chat_id:
        return False
    url = "https://telegram.org" + str(bot_token) + "/sendMessage"
    payload = {"chat_id": chat_id, "text": message, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, json=payload, timeout=5)
        return r.status_code == 200
    except Exception:
        return False

@st.cache_data(ttl=180)
def analyze_stock_with_stochastic(ticker):
    try:
        stock = yf.Ticker(ticker)
        df = stock.history(period="1mo", interval="1h")
        if df.empty or len(df) < 25:
            return None

        df['EMA9'] = df['Close'].ewm(span=9, adjust=False).mean()
        df['EMA21'] = df['Close'].ewm(span=21, adjust=False).mean()

        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))

        low_14 = df['Low'].rolling(window=14).min()
        high_14 = df['High'].rolling(window=14).max()
        df['%K'] = 100 * ((df['Close'] - low_14) / (high_14 - low_14))
        df['%D'] = df['%K'].rolling(window=3).mean()

        latest = df.iloc[-1]
        price = round(latest['Close'], 2)
        ema9 = latest['EMA9']
        ema21 = latest['EMA21']
        rsi = round(latest['RSI'], 1)
        k_val = round(latest['%K'], 1)
        d_val = round(latest['%D'], 1)

        tech_score = 0
        reasons = []

        if ema9 > ema21 and k_val > d_val and k_val < 80:
            trend = "CALL"
            tech_score += 25
            reasons.append("تقاطع متوسطات صاعد")
            if k_val <= 35:
                tech_score += 20
                reasons.append(f"ارتداد استوكاستك من قاع ({k_val})")
            else:
                tech_score += 12
                reasons.append(f"زخم استوكاستك صاعد ({k_val})")
            if 45 <= rsi <= 68:
                tech_score += 10
        elif ema9 < ema21 and k_val < d_val and k_val > 20:
            trend = "PUT"
            tech_score += 25
            reasons.append("تقاطع متوسطات هابط")
            if k_val >= 65:
                tech_score += 20
                reasons.append(f"انعكاس استوكاستك من قمة ({k_val})")
            else:
                tech_score += 12
                reasons.append(f"زخم استوكاستك هابط ({k_val})")
            if 32 <= rsi <= 55:
                tech_score += 10
        else:
            trend = "NEUTRAL"
            reasons.append(f"انتظار تقاطع الاستوكاستك (%K:{k_val} / %D:{d_val})")

        return {
            "price": price,
            "rsi": rsi,
            "stoch_k": k_val,
            "stoch_d": d_val,
            "trend": trend,
            "tech_score": tech_score,
            "reason": " + ".join(reasons),
            "expirations": stock.options
        }
    except Exception:
        return None

@st.cache_data(ttl=180)
def scan_sahm_contracts(ticker, stock_data, min_days, max_days, max_price):
    results = []
    today = datetime.now().date()
    stock = yf.Ticker(ticker)
    trend = stock_data['trend']

    for exp_str in stock_data['expirations']:
        exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
        dte = (exp_date - today).days

        if min_days <= dte <= max_days:
            try:
                chain = stock.option_chain(exp_str)
                df = chain.calls if trend == "CALL" else chain.puts

                df = df[
                    (df['lastPrice'] > 0.15) &
                    (df['lastPrice'] <= max_price) &
                    (df['volume'] >= 30) &
                    (df['openInterest'] >= 30)
                ].copy()

                if not df.empty:
                    df['Vol_OI'] = round(df['volume'] / df['openInterest'], 2)
                    df['Spread'] = round(df['ask'] - df['bid'], 2)
                    df = df[df['Spread'] <= (df['lastPrice'] * 0.30)]
                    df = df.sort_values(by=['Vol_OI', 'volume'], ascending=False).head(3)

                    for _, row in df.iterrows():
                        liq_score = 25 if row['Vol_OI'] >= 2.0 else (18 if row['Vol_OI'] >= 1.0 else 10)
                        spread_score = 15 if row['Spread'] <= 0.05 else (10 if row['Spread'] <= 0.15 else 5)
                        win_rate = min(94, stock_data['tech_score'] + liq_score + spread_score)

                        entry_price = round(row['lastPrice'], 2)
                        results.append({
                            "contractSymbol": row['contractSymbol'],
                            "ticker": ticker,
                            "type": trend,
                            "strike": row['strike'],
                            "exp": exp_str,
                            "dte": dte,
                            "price": entry_price,
                            "target": round(entry_price * 1.35, 2),
                            "stop": round(entry_price * 0.70, 2),
                            "volume": int(row['volume']),
                            "ratio": row['Vol_OI'],
                            "win_rate": win_rate
                        })
            except Exception:
                continue

    return sorted(results, key=lambda x: x['win_rate'], reverse=True)[:4]

# --- رأس التطبيق بهوية منصة سهم ---
st.markdown("""
    <div class="sahm-header">
        <h2 style="margin:0; color:#00C076;">🟢 صائد الأوبشن الذكي • منصة سهم</h2>
        <p style="margin:5px 0 0 0; font-size:13px; color:#94A3B8;">
            متوافق مع منصة Sahm • جميع شركات السوق الأمريكي • استوكاستك + نسبة النجاح
        </p>
    </div>
""", unsafe_allow_html=True)

all_us_stocks = load_all_us_stocks()

with st.sidebar:
    st.header("⚙️ إعدادات الفلترة ومنصة سهم")
    min_dte = st.slider("أقل مدة للعقد (أيام)", 1, 30, 5)
    max_dte = st.slider("أقصى مدة للعقد (أيام)", 7, 90, 21)
    max_contract_price = st.number_input("أقصى سعر للعقد ($)", min_value=0.5, max_value=100.0, value=6.0, step=0.5)
    min_win_rate = st.slider("أقل نسبة نجاح مقبولة (%)", 50, 90, 60)
    
    st.divider()
    st.subheader("📲 تنبيهات تيليجرام")
    enable_tg = st.checkbox("تفعيل التنبيهات")
