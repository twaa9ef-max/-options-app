import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import re
from datetime import datetime

st.set_page_config(
    page_title="صائد الأوبشن الذكي - منصة سهم",
    page_icon="🟢",
    layout="centered",
    initial_sidebar_state="collapsed"
)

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
        headers = {"User-Agent": "SahmOptionsApp/2.0 (contact@example.com)"}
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
def analyze_stock(ticker):
    try:
        stock = yf.Ticker(ticker)
        df = stock.history(period="1mo", interval="1h")
        if df.empty or len(df) < 25:
            return None

        df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
        df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()

        delta = df["Close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df["RSI"] = 100 - (100 / (1 + rs))

        low_14 = df["Low"].rolling(window=14).min()
        high_14 = df["High"].rolling(window=14).max()
        df["%K"] = 100 * ((df["Close"] - low_14) / (high_14 - low_14))
        df["%D"] = df["%K"].rolling(window=3).mean()

        latest = df.iloc[-1]
        prev = df.iloc[-2]
        price = round(float(latest["Close"]), 2)
        change_pct = round(float(((latest["Close"] - prev["Close"]) / prev["Close"]) * 100), 2)
        ema9 = float(latest["EMA9"])
        ema21 = float(latest["EMA21"])
        rsi = round(float(latest["RSI"]), 1)
        k_val = round(float(latest["%K"]), 1)
        d_val = round(float(latest["%D"]), 1)

        tech_score = 0
        reasons = []

        if ema9 > ema21 and k_val > d_val and k_val < 82:
            trend = "CALL"
            tech_score += 25
            reasons.append("تقاطع متوسطات صاعد")
            if k_val <= 35:
                tech_score += 20
                reasons.append(f"ارتداد استوكاستك من قاع ({k_val})")
            else:
                tech_score += 12
                reasons.append(f"زخم استوكاستك صاعد ({k_val})")
            if 45 <= rsi <= 70:
                tech_score += 10
        elif ema9 < ema21 and k_val < d_val and k_val > 18:
            trend = "PUT"
            tech_score += 25
            reasons.append("تقاطع متوسطات هابط")
            if k_val >= 65:
                tech_score += 20
                reasons.append(f"انعكاس استوكاستك من قمة ({k_val})")
            else:
                tech_score += 12
                reasons.append(f"زخم استوكاستك هابط ({k_val})")
            if 30 <= rsi <= 55:
                tech_score += 10
        else:
            trend = "NEUTRAL"
            reasons.append(f"انتظار تقاطع الاستوكاستك (%K:{k_val} / %D:{d_val})")

        return {
            "ticker": ticker,
            "price": price,
            "change_pct": change_pct,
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
def find_golden_contracts(ticker, stock_data, min_days, max_days, max_price):
    golden_list = []
    today = datetime.now().date()
    stock = yf.Ticker(ticker)
    trend = stock_data["trend"]

    for exp_str in stock_data["expirations"]:
        exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
        dte = (exp_date - today).days

        if min_days <= dte <= max_days:
            try:
                chain = stock.option_chain(exp_str)
                df = chain.calls if trend == "CALL" else chain.puts

                df = df[
                    (df["lastPrice"] > 0.15) &
                    (df["lastPrice"] <= max_price) &
                    (df["volume"] >= 30) &
                    (df["openInterest"] >= 30)
                ].copy()

                if not df.empty:
                    df["Vol_OI"] = round(df["volume"] / df["openInterest"], 2)
                    df["Spread"] = round(df["ask"] - df["bid"], 2)
                    df = df[df["Spread"] <= (df["lastPrice"] * 0.30)]
                    df = df.sort_values(by=["Vol_OI", "volume"], ascending=False).head(3)

                    for _, row in df.iterrows():
                        liq_score = 25 if row["Vol_OI"] >= 2.0 else (18 if row["Vol_OI"] >= 1.0 else 10)
                        spread_score = 15 if row["Spread"] <= 0.05 else (10 if row["Spread"] <= 0.15 else 5)
                        win_rate = min(95, stock_data["tech_score"] + liq_score + spread_score)

                        entry_price = round(float(row["lastPrice"]), 2)
                        golden_list.append({
                            "contractSymbol": row["contractSymbol"],
                            "ticker": ticker,
                            "type": trend,
                            "strike": float(row["strike"]),
                            "exp": exp_str,
                            "dte": dte,
                            "price": entry_price,
                            "target": round(entry_price * 1.35, 2),
                            "stop": round(entry_price * 0.70, 2),
                            "volume": int(row["volume"]),
                            "oi": int(row["openInterest"]),
                            "ratio": float(row["Vol_OI"]),
                            "iv": round(float(row["impliedVolatility"]) * 100, 1),
                            "win_rate": int(win_rate),
                            "is_golden": bool(win_rate >= 75 and row["Vol_OI"] >= 1.2)
                        })
            except Exception:
                continue

    return sorted(golden_list, key=lambda x: x["win_rate"], reverse=True)[:3]

def parse_occ_symbol(symbol):
    clean = symbol.strip().upper()
    match = re.match(r"^([A-Z]+)(\d{2})(\d{2})(\d{2})([CP])(\d{8})$", clean)
    if not match:
        return None
    ticker, yy, mm, dd, cp, strike_raw = match.groups()
    exp_date = f"20{yy}-{mm}-{dd}"
    opt_type = "CALL" if cp == "C" else "PUT"
    strike = int(strike_raw) / 1000.0
    return {"ticker": ticker, "exp": exp_date, "type": opt_type, "strike": strike}

st.title("🟢 صائد الأوبشن الذكي • منصة سهم")
st.caption("ماسح السوق الشامل • ترشيح العقود الذهبية • فاحص العقود • استوكاستك")

all_us_stocks = load_all_us_stocks()

with st.sidebar:
    st.header("⚙️ إعدادات الفلترة والتنبيهات")
    min_dte = st.slider("أقل مدة للعقد (أيام)", 1, 30, 5)
    max_dte = st.slider("أقصى مدة للعقد (أيام)", 7, 90, 21)
    max_contract_price = st.number_input("أقصى سعر للعقد ($)", min_value=0.5, max_value=100.0, value=6.0, step=0.5)
    min_win_rate = st.slider("أقل نسبة نجاح للترشيح (%)", 50, 90, 60)
    st.divider()
    st.subheader("📲 تنبيهات تيليجرام")
    enable_tg = st.checkbox("تفعيل إرسال العقود الذهبية")
    tg_token = st.text_input("Bot Token", type="password")
    tg_chat_id = st.text_input("Chat ID")

st.caption(f"📚 قاعدة البيانات محدثة: {len(all_us_stocks):,} شركة وصندوق في السوق الأمريكي")
sector_choice = st.selectbox(
    "اختر قائمة المسح أو ابحث في جميع شركات السوق الأمريكي:",
    [
        "🔥 الأسهم القيادية والتكنولوجيا (NVDA, TSLA, AAPL, AMD, META, MSFT, AMZN, GOOGL)",
        "🔍 اختيار حر من جميع شركات السوق الأمريكي (أكثر من 6000 شركة)",
        "📈 المؤشرات وصناديق السوق (SPY, QQQ, IWM, DIA, SMH, TQQQ)",
        "💎 الأسهم النشطة والمتذبذبة (PLTR, COIN, SMCI, SOFI, MARA, ARM, MU, BABA)"
    ]
)

if sector_choice.startswith("🔍"):
    selected_items = st.multiselect(
        "ابحث واختر أي شركة أمريكية:",
        options=all_us_stocks,
        default=[s for s in all_us_stocks if s.startswith(("NVDA -", "TSLA -", "AAPL -", "AMD -"))]
    )
    tickers = [item.split(" - ")[0].strip() for item in selected_items]
elif sector_choice.startswith("🔥"):
    tickers = ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT", "AMZN", "GOOGL"]
elif sector_choice.startswith("📈"):
    tickers = ["SPY", "QQQ", "IWM", "DIA", "SMH", "TQQQ"]
else:
    tickers = ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM", "MU", "BABA"]

col_btn1, col_btn2 = st.columns([3, 1])
with col_btn1:
