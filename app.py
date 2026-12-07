import streamlit as st
from engine import load_all_us_stocks, analyze_stock, find_golden_contracts, parse_occ_symbol, send_telegram_alert

st.set_page_config(page_title="صائد الأوبشن الذكي", page_icon="🟢", layout="centered", initial_sidebar_state="collapsed")

get_stocks = st.cache_data(ttl=86400)(load_all_us_stocks)
cached_analyze = st.cache_data(ttl=180)(analyze_stock)
cached_contracts = st.cache_data(ttl=180)(find_golden_contracts)

st.title("🟢 صائد الأوبشن الذكي • منصة سهم")
st.caption("ماسح السوق الشامل • ترشيح العقود الذهبية • فاحص العقود • استوكاستك")

all_us_stocks = get_stocks()

st.sidebar.header("⚙️ إعدادات الفلترة")
min_dte = st.sidebar.slider("أقل مدة للعقد (أيام)", 1, 30, 5)
max_dte = st.sidebar.slider("أقصى مدة للعقد (أيام)", 7, 90, 21)
max_price = st.sidebar.number_input("أقصى سعر للعقد ($)", min_value=0.5, max_value=100.0, value=6.0, step=0.5)
min_win = st.sidebar.slider("أقل نسبة نجاح (%)", 50, 90, 60)
st.sidebar.divider()
enable_tg = st.sidebar.checkbox("تفعيل تنبيهات تيليجرام")
tg_token = st.sidebar.text_input("Bot Token", type="password")
tg_chat_id = st.sidebar.text_input("Chat ID")

st.caption(f"📚 قاعدة البيانات محدثة: {len(all_us_stocks):,} شركة وصندوق في السوق الأمريكي")
sector = st.selectbox("اختر قائمة المسح أو ابحث في السوق الأمريكي:", ["🔥 الأسهم القيادية", "🔍 اختيار حر من السوق الأمريكي", "📈 المؤشرات", "💎 الأسهم النشطة"])

default_list = [s for s in all_us_stocks if s.startswith(("NVDA -", "TSLA -", "AAPL -", "AMD -"))]
picked = st.multiselect("ابحث واختر الشركات:", options=all_us_stocks, default=default_list) if sector.startswith("🔍") else []

tickers_map = {
    "🔍": [x.split(" - ")[0].strip() for x in picked],
    "🔥": ["NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT", "AMZN", "GOOGL"],
    "📈": ["SPY", "QQQ", "IWM", "DIA", "SMH", "TQQQ"],
    "💎": ["PLTR", "COIN", "SMCI", "SOFI", "MARA", "ARM", "MU", "BABA"]
}
tickers = tickers_map.get(sector[0], ["NVDA", "TSLA", "AAPL"])

c1, c2 = st.columns([3, 1])
run_scan = c1.button("🚀 تشغيل ماسح السوق وصائد العقود", type="primary", use_container_width=True)
refresh_btn = c2.button("🔄 تحديث", use_container_width=True)
if refresh_btn: st.cache_data.clear(); st.rerun()

tab1, tab2, tab3 = st.tabs(["🏆 العقود الذهبية المرشحة", "📡 ماسح السوق الشامل", "🔬 فحص عقد من سهم"])

if run_scan and tickers:
    s_res, c_res = [], []
    bar = st.progress(0)
    for i, t in enumerate(tickers):
        bar.progress((i + 1) / len(tickers))
        info = cached_analyze(t)
        if info: s_res.append(info)
        if info and info["trend"] in ["CALL", "PUT"]: c_res.extend([c for c in cached_contracts(t, info, min_dte, max_dte, max_price) if c["win_rate"] >= min_win])
    bar.empty()
    st.session_state["s_res"] = s_res
    st.session_state["c_res"] = sorted(c_res, key=lambda x: x["win_rate"], reverse=True)

with tab1:
    c_list = st.session_state.get("c_res", None)
    if c_list is None: st.info("👆 اضغط على زر التشغيل بالأعلى لاقتناص العقود الذهبية.")
    if c_list == []: st.warning("لا توجد عقود مطابقة للشروط حالياً.")
    for c in (c_list or []):
        box = st.container(border=True)
        icon = "🟢" if c["type"] == "CALL" else "🔴"
        gold = "🏆 عقد ذهبي | " if c["is_golden"] else ""
        box.subheader(f"{icon} {c['ticker']} | {c['type']} ${c['strike']}")
        box.success(f"{gold}نسبة النجاح: **{c['win_rate']}%** • سيولة: **{c['ratio']}x**")
        m1, m2, m3 = box.columns(3)
        m1.metric("سعر العقد", f"${c['price']}", f"التكلفة: ${round(c['price']*100, 1)}")
        m2.metric("الهدف (+35%)", f"${c['target']}")
        m3.metric("الوقف (-30%)", f"${c['stop']}")
        box.write(f"📅 **الانتهاء:** {c['exp']} ({c['dte']} يوم) | **الحجم:** {c['volume']} | **IV:** {c['iv']}%")
        box.code(c["contractSymbol"], language=None)
        box.link_button(f"📲 فتح {c['ticker']} في منصة سهم", "https://sahmcapital.com" + c["ticker"] + ".US", use_container_width=True)
        if enable_tg and c["is_golden"]: send_telegram_alert(tg_token, tg_chat_id, f"🏆 عقد ذهبي {c['ticker']} {c['type']} ${c['strike']} | نجاح {c['win_rate']}% | `{c['contractSymbol']}`")

with tab2:
    s_list = st.session_state.get("s_res", None)
    if s_list is None: st.info("اضغط على زر المسح بالأعلى لعرض حالة السوق.")
    for s in (s_list or []):
        sbox = st.container(border=True)
        col_a, col_b = sbox.columns([3, 1])
        col_a.markdown(f"### {s['ticker']} (${s['price']})")
        if s["trend"] == "CALL": col_b.success("🟢 CALL")
        if s["trend"] == "PUT": col_b.error("🔴 PUT")
        if s["trend"] == "NEUTRAL": col_b.info("⚪ NEUTRAL")
        sbox.write(s["reason"])
        sbox.caption(f"الاستوكاستك: %K={s['stoch_k']} | %D={s['stoch_d']} • RSI: {s['rsi']}")

with tab3:
    occ = st.text_input("لصق رمز العقد من منصة سهم (مثال: NVDA261218C00145000):")
    p = parse_occ_symbol(occ) if occ else None
    if p: st.success(f"تم التعرف: {p['ticker']} | {p['type']} | سترايك ${p['strike']} | ينتهي {p['exp']}")
    sel = st.selectbox("أو اختر الشركة:", options=all_us_stocks, index=0)
    def_t = p["ticker"] if p else sel.split(" - ")[0].strip()
    def_idx = (0 if p["type"] == "CALL" else 1) if p else 0
    def_str = float(p["strike"]) if p else 140.0
    ca, cb = st.columns(2)
    c_type = ca.selectbox("النوع:", ["CALL", "PUT"], index=def_idx)
    c_entry = ca.number_input("سعر العقد ($):", min_value=0.05, value=2.50, step=0.05)
    c_strike = cb.number_input("السترايك:", min_value=0.5, value=def_str, step=0.5)
    c_qty = cb.number_input("العدد:", min_value=1, value=1, step=1)
    if st.button("🔍 افحص العقد واحسب نسبة النجاح", type="primary", use_container_width=True):
        res = cached_analyze(def_t)
        if not res: st.error("تعذر جلب بيانات السهم.")
        if res: match = (res["trend"] == c_type); prob = min(94, max(25, res["tech_score"] + (25 if match else 5))); st.success(f"✅ نسبة النجاح المقدرة: **{prob}%**") if match else st.warning(f"⚠️ الاتجاه يعاكس العقد! نسبة النجاح: **{prob}%**"); st.write(f"- **التحليل:** {res['reason']} | **RSI:** `{res['rsi']}`"); st.write(f"- **التكلفة في سهم:** `${round(c_entry * 100 * c_qty, 2)}` | **الهدف:** `${round(c_entry * 1.35, 2)}` | **الوقف:** `${round(c_entry * 0.70, 2)}`"); st.link_button(f"📲 فتح {def_t} في منصة سهم", "https://sahmcapital.com" + def_t + ".US", use_container_width=True)
