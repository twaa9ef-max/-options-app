import streamlit as st
import yfinance as yf
import numpy as np
import re
from datetime import datetime

st.set_page_config(page_title="صائد الأوبشن — سهم", page_icon="🦅", layout="centered")
st.markdown("<style>.main{direction:rtl;text-align:right}div.stButton>button{width:100%;background:#00C853;color:#fff;font-size:19px;font-weight:bold;border-radius:10px;padding:13px;border:none}.c-call{background:#0d2b1d;border-right:6px solid #00E676;padding:14px;border-radius:10px;margin-bottom:14px;color:#fff}.c-put{background:#2b0d11;border-right:6px solid #FF1744;padding:14px;border-radius:10px;margin-bottom:14px;color:#fff}.s-box{background:rgba(0,0,0,0.35);padding:10px;border-radius:8px;margin-top:8px;border:1px dashed rgba(255,255,255,0.3)}</style>", unsafe_allow_html=True)

st.title("🦅 صائد الأوبشن الذكي — إصدار سهم")

def get_tech(tk):
    h = tk.history(period="1mo")
    if h is None or len(h) < 15: return None
    c = h["Close"]
    d = c.diff()
    g = d.where(d > 0, 0).rolling(14).mean().iloc[-1]
    l = (-d.where(d < 0, 0)).rolling(14).mean().iloc[-1]
    rsi = float(100 - (100 / (1 + g / l))) if l != 0 else 50.0
    return {"p": float(c.iloc[-1]), "rsi": rsi, "e9": float(c.ewm(span=9, adjust=False).mean().iloc[-1])}

def parse_sahm_contract(text):
    clean = re.sub(r"\s+", " ", text.strip().upper())
    # صيغة سهم: CBRS 111226 C 120
    m1 = re.match(r"^([A-Z]{1,6})\s*(\d{6})\s*([CP])\s*(\d+(?:\.\d+)?)$", clean)
    if m1:
        sym, d_str, cp, st_str = m1.groups()
        sig = "CALL" if cp == "C" else "PUT"
        strike = float(st_str)
        for fmt in ("%d%m%y", "%y%m%d"):
            try:
                return sym, datetime.strptime(d_str, fmt).strftime("%Y-%m-%d"), sig, strike
            except ValueError:
                pass
    # صيغة OCC القياسية: CBRS261211C00120000
    m2 = re.match(r"^([A-Z]{1,6})(\d{6})([CP])(\d{8})$", clean.replace(" ", ""))
    if m2:
        sym, d_str, cp, st_str = m2.groups()
        return sym, datetime.strptime(d_str, "%y%m%d").strftime("%Y-%m-%d"), ("CALL" if cp == "C" else "PUT"), int(st_str) / 1000.0
    return None

def show_card(sym, sig, cp, strike, exp, dte, c_pr, budget, reason, score):
    cls = "card-call" if sig == "CALL" else "card-put"
    icon = "🟢 CALL (صعود)" if sig == "CALL" else "🔴 PUT (هبوط)"
    qty = max(1, int(budget // (c_pr * 100)))
    fees = round(qty * 1.5, 2)
    tp1, tp2, sl = round(c_pr * 1.25, 2), round(c_pr * 1.50, 2), round(c_pr * 0.80, 2)
    sar = round((((tp1 - c_pr) * 100 * qty) - fees) * 3.75, 1)
    occ = f"{sym}{datetime.strptime(exp, '%Y-%m-%d').strftime('%y%m%d')}{'C' if sig=='CALL' else 'P'}{int(round(strike*1000)):08d}"
    st.markdown(f'<div class="c-{sig.lower()}"><h4>{icon} | {sym} (الجودة: {score}/100)</h4><p>السهم: <b>${cp:.2f}</b> | السترايك: <b>${strike}</b> | الانتهاء: <b>{exp}</b> ({dte} يوم)</p><div class="s-box"><b>📋 أوامر منصة سهم (ميزانية ${budget}):</b><br>1️⃣ اشترِ <b>{qty} عقد</b> بسعر <b>${c_pr:.2f}</b> (عمولة سهم: ~${fees})<br>2️⃣ جني الربح: هدف1 <b>${tp1}</b> (~{sar} ريال) | هدف2 <b>${tp2}</b><br>3️⃣ وقف الخسارة: بيع مشروط عند <b>${sl}</b></div><small>💡 {reason}</small></div>', unsafe_allow_html=True)
    st.code(occ, language="text")

t1, t2 = st.tabs(["⚡ فحص سريع باللصق", "🦅 ماسح السوق"])

with t1:
    contract_txt = st.text_input("الصق العقد هنا مباشرة (مثال: CBRS 111226 C 120):", placeholder="CBRS 111226 C 120")
    budget_fast = st.number_input("ميزانيتك ($):", 100, 50000, 1000, 100, key="bf")
    if st.button("⚡ افحص العقد فوراً"):
        parsed = parse_sahm_contract(contract_txt)
        if not parsed:
            st.error("⚠️ الصيغة غير واضحة. الصقها بهذا الشكل: CBRS 111226 C 120")
        else:
            sym, exp_d, sig, st_val = parsed
            try:
                tk = yf.Ticker(sym)
                if exp_d not in tk.options:
                    st.warning(f"⚠️ تاريخ الانتهاء {exp_d} غير متاح للسهم {sym}. التواريخ المتاحة: {', '.join(tk.options[:4])}")
                else:
                    df = tk.option_chain(exp_d).calls if sig == "CALL" else tk.option_chain(exp_d).puts
                    row_df = df[np.isclose(df["strike"], st_val)]
                    if row_df.empty:
                        st.warning(f"⚠️ السترايك {st_val} غير موجود لهذا التاريخ.")
                    else:
                        row = row_df.iloc[0]
                        c_pr = float((row["bid"] + row["ask"]) / 2) if (row["bid"] > 0 and row["ask"] > 0) else float(row["lastPrice"])
                        tc = get_tech(tk)
                        cp = tc["p"] if tc else st_val
                        dte = (datetime.strptime(exp_d, "%Y-%m-%d") - datetime.now()).days
                        ok = (sig == "CALL" and cp >= tc["e9"]) or (sig == "PUT" and cp < tc["e9"]) if tc else True
                        rsn = f"{'✅ العقد مع اتجاه السهم الصاعد' if (ok and sig=='CALL') else ('✅ العقد مع اتجاه السهم الهابط' if ok else '⚠️ تنبيه: العقد عكس اتجاه السهم الحالي')} (RSI: {tc['rsi']:.1f})" if tc else "تم جلب بيانات العقد"
                        show_card(sym, sig, cp, st_val, exp_d, dte, c_pr, budget_fast, rsn, 85 if ok else 45)
            except Exception:
                st.error("⚠️ تعذر جلب بيانات السهم، تأكد من الرمز.")

with t2:
    c1, c2 = st.columns(2)
    b1 = c1.number_input("ميزانيتك ($):", 100, 50000, 1500, 100, key="b1")
    d_mode = c2.selectbox("المدة:", ["متوازن (7-35 يوم)", "سريع (2-7 أيام)"])
    syms_in = st.text_input("الأسهم:", "NVDA, TSLA, AAPL, AMD, META, MSFT, SPY, QQQ")
    mn, mx = (7, 35) if "متوازن" in d_mode else (2, 7)
    if st.button("🚀 افحص السوق الآن"):
        for s in [x.strip().upper() for x in syms_in.split(",") if x.strip()]:
            try:
                tk = yf.Ticker(s)
                tc = get_tech(tk)
                if not tc: continue
                sig = "CALL" if tc["p"] >= tc["e9"] else "PUT"
                exps = [(e, (datetime.strptime(e, "%Y-%m-%d") - datetime.now()).days) for e in tk.options if mn <= (datetime.strptime(e, "%Y-%m-%d") - datetime.now()).days <= mx]
                if not exps: continue
                cexp, dte = exps[0]
                df = (tk.option_chain(cexp).calls if sig == "CALL" else tk.option_chain(cexp).puts).copy()
                df["mid"] = np.where((df["bid"] > 0) & (df["ask"] > 0), (df["bid"] + df["ask"]) / 2, df["lastPrice"])
                df = df[(df["openInterest"].fillna(0) >= 20) & (df["mid"] > 0.1) & (df["mid"] * 100 <= b1)]
                df = df[(df["strike"] >= tc["p"] * 0.97) & (df["strike"] <= tc["p"] * 1.04)] if sig == "CALL" else df[(df["strike"] <= tc["p"] * 1.03) & (df["strike"] >= tc["p"] * 0.96)]
                if df.empty: continue
                best = df.sort_values(by="openInterest", ascending=False).iloc[0]
                show_card(s, sig, tc["p"], float(best["strike"]), cexp, dte, float(best["mid"]), b1, f"RSI: {tc['rsi']:.1f} | سيولة مفتوحة: {int(best['openInterest'])}", 75)
            except Exception:
                pass
