import os
import json
import pandas as pd
import streamlit as st

try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False


# 1. PAGE CONFIG & CUSTOM UX/UI STYLING (Pocket Fintech Theme)

st.set_page_config(
    page_title="Pocket — AI Data Health & Smart Reconciliation",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    .phone-frame {
        background: #F8FAFC;
        border: 10px solid #1E293B;
        border-radius: 36px;
        padding: 20px 18px;
        box-shadow: 0 20px 45px rgba(15, 23, 42, 0.14);
        max-width: 440px;
        margin: 0 auto;
    }
    .phone-notch {
        width: 110px;
        height: 6px;
        background: #CBD5E1;
        border-radius: 99px;
        margin: 0 auto 14px auto;
    }
    .app-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 14px;
    }
    .app-brand {
        font-weight: 700;
        font-size: 1.15rem;
        color: #0F172A;
        letter-spacing: -0.02em;
    }
    .goal-pill {
        background: #EEF2FF;
        color: #4338CA;
        font-size: 0.72rem;
        font-weight: 600;
        padding: 4px 10px;
        border-radius: 99px;
    }

    .health-card {
        border-radius: 16px;
        padding: 14px 16px;
        margin-bottom: 14px;
        border: 1px solid;
    }
    .health-ok { background: #ECFDF5; border-color: #A7F3D0; color: #065F46; }
    .health-warn { background: #FFFBEB; border-color: #FDE68A; color: #92400E; }
    .health-danger { background: #FEF2F2; border-color: #FECACA; color: #991B1B; }
    .health-title {
        font-weight: 700;
        font-size: 0.92rem;
        margin-bottom: 4px;
    }
    .health-desc { font-size: 0.82rem; line-height: 1.42; }

    .insight-box {
        background: linear-gradient(135deg, #1E1B4B 0%, #312E81 100%);
        color: #FFFFFF;
        border-radius: 18px;
        padding: 16px;
        margin-bottom: 14px;
    }
    .insight-label {
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #A5B4FC;
        font-weight: 600;
        margin-bottom: 6px;
    }
    .insight-main { font-size: 0.9rem; line-height: 1.45; font-weight: 500; }
    .insight-sub {
        margin-top: 8px;
        padding-top: 8px;
        border-top: 1px solid rgba(255,255,255,0.14);
        font-size: 0.78rem;
        color: #C7D2FE;
    }

    .tx-item {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 10px 12px;
        margin-bottom: 8px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .tx-flagged { border-left: 4px solid #EF4444; background: #FFFBFB; }
    .tx-cat-warn { border-left: 4px solid #F59E0B; }
    .tx-delayed { border-left: 4px solid #6366F1; }
    .tx-merchant { font-weight: 600; font-size: 0.88rem; color: #0F172A; }
    .tx-meta { font-size: 0.74rem; color: #64748B; margin-top: 2px; }
    .tx-amount { font-weight: 700; font-size: 0.9rem; color: #0F172A; text-align: right; }
    .badge {
        display: inline-block;
        padding: 2px 7px;
        border-radius: 6px;
        font-size: 0.68rem;
        font-weight: 600;
        margin-left: 4px;
    }
    .badge-dup { background: #FEE2E2; color: #B91C1C; }
    .badge-cat { background: #FEF3C7; color: #B45309; }
    .badge-delay { background: #E0E7FF; color: #4338CA; }
</style>
""", unsafe_allow_html=True)


# 2. EMBEDDED REAL DATASET TEST CASES (from Data #1.a, b, c)

TEST_CASES = {
    "Case 1: U0001 — Збій синхронізації (sync_failed + затримка імпорту)": {
        "user": {
            "user_id": "U0001", "country": "PL", "onboarding_goal": "saving",
            "bank_connected": 1, "first_renewal": "failed",
            "description": "Банк перестав віддавати транзакції 24.08 та 26.08 (sync_failed), а покупки від 23.08 (IKEA $105.64, Rewe $60.24) з'явилися в застосунку лише 31.08."
        },
        "as_of_date": "2026-08-31",
        "legacy_insight": {
            "category": "Shopping",
            "claimed_amount_usd": 105.64,
            "text": "Shopping spending is up: $105.64 in 14 days. Consider a weekly cap of $42."
        },
        "events": [
            {"event_id": "E00005", "event_date": "2026-08-17", "imported_date": "2026-08-17", "event_type": "transaction", "merchant": "Auchan", "category": "Groceries", "amount_usd": 40.10},
            {"event_id": "E00006", "event_date": "2026-08-18", "imported_date": "2026-08-18", "event_type": "transaction", "merchant": "Bistro Olive", "category": "Dining", "amount_usd": 21.40},
            {"event_id": "E00007", "event_date": "2026-08-23", "imported_date": "2026-08-31", "event_type": "transaction", "merchant": "IKEA", "category": "Shopping", "amount_usd": 105.64},
            {"event_id": "E00008", "event_date": "2026-08-23", "imported_date": "2026-08-31", "event_type": "transaction", "merchant": "Rewe", "category": "Groceries", "amount_usd": 60.24},
            {"event_id": "E00009", "event_date": "2026-08-24", "imported_date": None, "event_type": "sync_failed", "merchant": None, "category": None, "amount_usd": None},
            {"event_id": "E00010", "event_date": "2026-08-26", "imported_date": "2026-09-03", "event_type": "transaction", "merchant": "Internet Plan", "category": "Bills", "amount_usd": 47.93},
            {"event_id": "E00011", "event_date": "2026-08-26", "imported_date": "2026-09-01", "event_type": "transaction", "merchant": "Biedronka", "category": "Groceries", "amount_usd": 23.41},
            {"event_id": "E00012", "event_date": "2026-08-26", "imported_date": None, "event_type": "sync_failed", "merchant": None, "category": None, "amount_usd": None},
        ]
    },
    "Case 2: U0189 — Дублікат витрати + хибна автокатегоризація": {
        "user": {
            "user_id": "U0189", "country": "PL", "onboarding_goal": "subscriptions",
            "bank_connected": 1, "first_renewal": "cancelled (duplicate_expenses)",
            "description": "Biedronka $17.12 імпортувалася двічі 31.07 (E02615 і E02616). Раніше Zalando помилково падав у Bills, а Starbucks у Groceries — юзер скасував підписку."
        },
        "as_of_date": "2026-07-31",
        "legacy_insight": {
            "category": "All categories",
            "claimed_amount_usd": 228.95,
            "text": "In the last 14 days you spent $228.95 in total. That is above your usual pace - review your top category."
        },
        "events": [
            {"event_id": "E02599", "event_date": "2026-07-18", "imported_date": "2026-07-18", "event_type": "transaction", "merchant": "Zalando", "category": "Bills", "amount_usd": 40.29},
            {"event_id": "E02600", "event_date": "2026-07-18", "imported_date": "2026-07-18", "event_type": "transaction", "merchant": "Starbucks", "category": "Groceries", "amount_usd": 14.20},
            {"event_id": "E02609", "event_date": "2026-07-24", "imported_date": "2026-07-24", "event_type": "transaction", "merchant": "Cafe Luna", "category": "Dining", "amount_usd": 13.70},
            {"event_id": "E02610", "event_date": "2026-07-25", "imported_date": "2026-07-25", "event_type": "transaction", "merchant": "Auchan", "category": "Groceries", "amount_usd": 21.41},
            {"event_id": "E02611", "event_date": "2026-07-27", "imported_date": "2026-07-27", "event_type": "transaction", "merchant": "Spotify", "category": "Entertainment", "amount_usd": 8.26},
            {"event_id": "E02612", "event_date": "2026-07-28", "imported_date": "2026-07-28", "event_type": "transaction", "merchant": "Lidl", "category": "Groceries", "amount_usd": 26.41},
            {"event_id": "E02614", "event_date": "2026-07-30", "imported_date": "2026-07-30", "event_type": "transaction", "merchant": "Lidl", "category": "Groceries", "amount_usd": 12.06},
            {"event_id": "E02615", "event_date": "2026-07-31", "imported_date": "2026-07-31", "event_type": "transaction", "merchant": "Biedronka", "category": "Groceries", "amount_usd": 17.12},
            {"event_id": "E02616", "event_date": "2026-07-31", "imported_date": "2026-07-31", "event_type": "duplicate_transaction", "merchant": "Biedronka", "category": "Groceries", "amount_usd": 17.12},
        ]
    },
    "Case 3: U0135 — Комбінований збій (sync_failed + дублікат + категорії)": {
        "user": {
            "user_id": "U0135", "country": "PL", "onboarding_goal": "budgeting",
            "bank_connected": 1, "first_renewal": "cancelled (missing_transactions)",
            "description": "Найскладніший кейс: одночасно дублікат Energy Co ($38.02), IKEA у категорії Bills ($46.13) та затримка імпорту покупок на 9-12 днів із sync_failed."
        },
        "as_of_date": "2026-08-27",
        "legacy_insight": {
            "category": "Bills",
            "claimed_amount_usd": 122.17,
            "text": "Bills spending is up: $122.17 in 14 days. Consider a weekly cap of $30."
        },
        "events": [
            {"event_id": "E01863", "event_date": "2026-08-19", "imported_date": "2026-08-19", "event_type": "transaction", "merchant": "Energy Co", "category": "Bills", "amount_usd": 38.02},
            {"event_id": "E01865", "event_date": "2026-08-19", "imported_date": "2026-08-19", "event_type": "duplicate_transaction", "merchant": "Energy Co", "category": "Bills", "amount_usd": 38.02},
            {"event_id": "E01866", "event_date": "2026-08-20", "imported_date": "2026-08-20", "event_type": "transaction", "merchant": "Orlen", "category": "Shopping", "amount_usd": 25.09},
            {"event_id": "E01870", "event_date": "2026-08-23", "imported_date": "2026-09-04", "event_type": "transaction", "merchant": "Biedronka", "category": "Groceries", "amount_usd": 34.70},
            {"event_id": "E01874", "event_date": "2026-08-26", "imported_date": "2026-09-04", "event_type": "transaction", "merchant": "IKEA", "category": "Bills", "amount_usd": 46.13},
            {"event_id": "E01878", "event_date": "2026-08-27", "imported_date": None, "event_type": "sync_failed", "merchant": None, "category": None, "amount_usd": None},
        ]
    },
    "Case 4: U0002 — Повні та чисті дані (контрольний кейс)": {
        "user": {
            "user_id": "U0002", "country": "DE", "onboarding_goal": "saving",
            "bank_connected": 1, "first_renewal": "paid",
            "description": "Еталонний користувач: жодних дублікатів, затримок імпорту чи помилок категорій. Продовжив підписку та поставив thumbs_up інсайту."
        },
        "as_of_date": "2026-09-08",
        "legacy_insight": {
            "category": "All categories",
            "claimed_amount_usd": 71.55,
            "text": "In the last 14 days you spent $71.55 in total. That is above your usual pace - review your top category."
        },
        "events": [
            {"event_id": "E00026", "event_date": "2026-08-24", "imported_date": "2026-08-24", "event_type": "transaction", "merchant": "Tesco", "category": "Groceries", "amount_usd": 27.83},
            {"event_id": "E00027", "event_date": "2026-08-26", "imported_date": "2026-08-26", "event_type": "transaction", "merchant": "Metro ticket", "category": "Transport", "amount_usd": 11.17},
            {"event_id": "E00028", "event_date": "2026-08-28", "imported_date": "2026-08-28", "event_type": "transaction", "merchant": "Bolt", "category": "Transport", "amount_usd": 34.20},
            {"event_id": "E00029", "event_date": "2026-09-01", "imported_date": "2026-09-01", "event_type": "transaction", "merchant": "Mall Shop", "category": "Shopping", "amount_usd": 26.18},
        ]
    }
}

# ---------------------------------------------------------
# 3. AI DATA HEALTH ENGINE (Live Gemini API + Deterministic Fallback)
# ---------------------------------------------------------
SYSTEM_PROMPT = """You are Pocket AI Data Health & Smart Reconciliation Engine.
Your job is to audit a user's 14-day bank feed BEFORE generating spending advice, preventing false insights on incomplete or corrupted data.

Rules:
1. Check `sync_failed` events or missing/delayed imports (`imported_date` > `as_of_date` or `imported_date` - `event_date` >= 3 days). If present, mark data_status = "incomplete" and warn the user that recent bank transactions are still syncing. NEVER state an incomplete total as final.
2. Detect potential duplicates: transactions with identical `merchant`, `amount_usd`, and `event_date` within 1 day. Flag them for 1-click user confirmation (Human-in-the-loop: never auto-delete).
3. Detect obvious category mismatches (e.g., Zalando/IKEA in Bills, Starbucks in Groceries, Orlen in Shopping) and suggest the corrected category.
4. Compute clean visible spending (excluding resolved duplicates and unimported future-dated imports) and generate a helpful, goal-aligned insight (for `saving`, `budgeting`, `subscriptions`, or `expense_tracking`).

Return ONLY valid JSON with keys:
{
  "data_status": "healthy" | "warning" | "incomplete",
  "health_score": 0-100,
  "status_headline": "short Ukrainian headline",
  "status_explanation": "concise Ukrainian explanation of data state",
  "duplicates": [{"event_id": "...", "merchant": "...", "amount_usd": 0.0, "date": "...", "reason": "..."}],
  "category_suggestions": [{"event_id": "...", "merchant": "...", "current_category": "...", "suggested_category": "...", "amount_usd": 0.0}],
  "clean_visible_total_usd": 0.0,
  "hidden_delayed_total_usd": 0.0,
  "safe_ai_insight": "Ukrainian personalized insight respecting data completeness and user onboarding_goal"
}"""

MERCHANT_RULES = {
    "Zalando": "Shopping",
    "IKEA": "Shopping",
    "Starbucks": "Dining",
    "Orlen": "Transport",
    "Cinema City": "Entertainment",
    "Tesco": "Groceries",
    "Auchan": "Groceries",
    "Biedronka": "Groceries",
    "Lidl": "Groceries",
}

def deterministic_ai_engine(case_data, resolved_dups, accepted_cats, as_of_date):
    events = case_data["events"]
    goal = case_data["user"]["onboarding_goal"]
    sync_fails = [e for e in events if e["event_type"] == "sync_failed" and e["event_date"] <= as_of_date]

    visible_txs = []
    delayed_unimported = []

    for e in events:
        if e["event_type"] in ("transaction", "duplicate_transaction"):
            if e["event_id"] in resolved_dups:
                continue
            imp = e.get("imported_date")
            if imp and imp > as_of_date:
                delayed_unimported.append(e)
            else:
                visible_txs.append(e)

    duplicates = []
    seen = {}
    for tx in visible_txs:
        key = (tx["merchant"], tx["amount_usd"], tx["event_date"])
        if (key in seen or tx["event_type"] == "duplicate_transaction") and f"kept_{tx['event_id']}" not in resolved_dups:
            duplicates.append({
                "event_id": tx["event_id"],
                "merchant": tx["merchant"],
                "amount_usd": tx["amount_usd"],
                "date": tx["event_date"],
                "reason": f"Ідентичне списання {tx['merchant']} (${tx['amount_usd']:.2f}) за {tx['event_date']}"
            })
        else:
            seen[key] = tx["event_id"]

    cat_suggestions = []
    for tx in visible_txs:
        if tx["event_id"] in accepted_cats:
            continue
        expected = MERCHANT_RULES.get(tx["merchant"])
        if expected and tx["category"] != expected:
            cat_suggestions.append({
                "event_id": tx["event_id"],
                "merchant": tx["merchant"],
                "current_category": tx["category"],
                "suggested_category": expected,
                "amount_usd": tx["amount_usd"]
            })

    dup_ids = {d["event_id"] for d in duplicates}
    clean_total = round(sum(t["amount_usd"] for t in visible_txs if t["event_id"] not in dup_ids), 2)
    raw_visible_total = round(sum(t["amount_usd"] for t in visible_txs), 2)
    delayed_total = round(sum(t["amount_usd"] for t in delayed_unimported), 2)

    if sync_fails or delayed_unimported:
        status = "incomplete"
        score = 54
        headline = "Неповні дані: затримка синхронізації банку"
        explanation = (
            f"Зафіксовано {len(sync_fails)} збій(ї) синхронізації. Частина транзакцій (на суму ~${delayed_total:.2f}) "
            f"ще не надійшла від банку на дату {as_of_date}. Числові ліміти тимчасово призупинено."
        )
        insight = (
            f"Наразі завантажено витрат на ${clean_total:.2f}, але транзакції за останні дні ще синхронізуються. "
            f"Щойно банк оновить виписку, ми перерахуємо прогрес за ціллю «{goal}»."
        )
    elif duplicates or cat_suggestions:
        status = "warning"
        score = 72
        headline = f"Знайдено аномалії: {len(duplicates)} дубль(і), {len(cat_suggestions)} категорій"
        explanation = (
            "Дані синхронізовані вчасно, але виявлено дублювання витрати або нетипові категорії мерчантів. "
            "Підтвердьте виправлення в 1 клік, щоб баланс відображався без викривлень."
        )
        insight = (
            f"Чисті витрати за період — ${clean_total:.2f} (без урахування підозрілого дубля на "
            f"${raw_visible_total - clean_total:.2f}). Перевірте позначені операції для точного контролю «{goal}»."
        )
    else:
        status = "healthy"
        score = 100
        headline = "Дані перевірено: 100% повнота та точність"
        explanation = "Усі банківські операції імпортовані вчасно, дублікатів і помилок категорій не виявлено."
        insight = (
            f"Підтверджені витрати за останні 14 днів: ${clean_total:.2f}. "
            f"Усі категорії коректні — ви в межах плану для цілі «{goal}»."
        )

    return {
        "data_status": status,
        "health_score": score,
        "status_headline": headline,
        "status_explanation": explanation,
        "duplicates": duplicates,
        "category_suggestions": cat_suggestions,
        "clean_visible_total_usd": clean_total,
        "hidden_delayed_total_usd": delayed_total,
        "safe_ai_insight": insight,
    }


def run_ai_audit(case_data, resolved_dups, accepted_cats, use_live_api, api_key, model_name):
    as_of_date = case_data["as_of_date"]
    filtered_events = []
    for e in case_data["events"]:
        if e["event_id"] in resolved_dups:
            continue
        item = dict(e)
        if item["event_id"] in accepted_cats:
            item["category"] = accepted_cats[item["event_id"]]
        filtered_events.append(item)

    user_prompt = json.dumps({
        "user_profile": case_data["user"],
        "as_of_date": as_of_date,
        "events_log": filtered_events
    }, ensure_ascii=False, indent=2)

    est_input_tokens = max(180, len(SYSTEM_PROMPT + user_prompt) // 4)

    if use_live_api and api_key and HAS_GENAI:
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.1,
                    response_mime_type="application/json",
                ),
            )
            raw_text = response.text.strip()
            parsed = json.loads(raw_text)
            usage = getattr(response, "usage_metadata", None)
            in_tok = getattr(usage, "prompt_token_count", est_input_tokens) if usage else est_input_tokens
            out_tok = getattr(usage, "candidates_token_count", len(raw_text) // 4) if usage else len(raw_text) // 4
            return parsed, "Live Gemini API", in_tok, out_tok, user_prompt
        except Exception as exc:
            st.warning(f"Live API fallback ({exc}) — використано детермінований рушій.")

    result = deterministic_ai_engine(case_data, resolved_dups, accepted_cats, as_of_date)
    est_output_tokens = len(json.dumps(result, ensure_ascii=False)) // 4
    return result, "Deterministic Rule + AI Schema Simulator", est_input_tokens, est_output_tokens, user_prompt


# ---------------------------------------------------------
# 4. SESSION STATE FOR INTERACTIVE HUMAN-IN-THE-LOOP ACTIONS
# ---------------------------------------------------------
if "resolved_dups" not in st.session_state:
    st.session_state.resolved_dups = {}
if "accepted_cats" not in st.session_state:
    st.session_state.accepted_cats = {}

# ---------------------------------------------------------
# 5. SIDEBAR: TEST CASE SELECTOR & AI ENGINE CONTROLS
# ---------------------------------------------------------
with st.sidebar:
    st.header("Test Cases & AI Config")
    selected_case_name = st.selectbox("Оберіть сценарій з датасету:", list(TEST_CASES.keys()))
    case_data = TEST_CASES[selected_case_name]

    st.info(f"**Контекст кейсу:**\n\n{case_data['user']['description']}")

    if st.button("Скинути дії користувача в кейсі", use_container_width=True):
        st.session_state.resolved_dups[selected_case_name] = set()
        st.session_state.accepted_cats[selected_case_name] = {}
        st.rerun()

    st.divider()
    st.subheader("Налаштування AI-рушія")
    env_key = os.getenv("GEMINI_API_KEY", "")
    api_key = st.text_input("Gemini API Key (необов'язково)", value=env_key, type="password")
    model_choice = st.selectbox("Модель (згідно з Task 2):", ["gemini-2.5-flash-lite", "gemini-2.5-pro"])
    use_live = st.toggle("Використовувати Live Gemini API", value=bool(api_key))

resolved_dups = st.session_state.resolved_dups.setdefault(selected_case_name, set())
accepted_cats = st.session_state.accepted_cats.setdefault(selected_case_name, {})

audit_res, engine_mode, in_tokens, out_tokens, raw_prompt = run_ai_audit(
    case_data, resolved_dups, accepted_cats, use_live, api_key, model_choice
)

# ---------------------------------------------------------
# 6. MAIN LAYOUT: LEFT = MOBILE APP UI, RIGHT = AI INSPECTOR
# ---------------------------------------------------------
st.title("Pocket — AI Data Health & Smart Reconciliation")
st.caption("Інтерактивний прототип фічі утримання платних користувачів (IT School Case Task #2)")

col_phone, col_inspector = st.columns([1.05, 1.15], gap="large")

with col_phone:
    st.markdown('<div class="phone-frame">', unsafe_allow_html=True)
    st.markdown('<div class="phone-notch"></div>', unsafe_allow_html=True)

    goal_label = case_data["user"]["onboarding_goal"].replace("_", " ").title()
    st.markdown(f"""
    <div class="app-header">
        <div class="app-brand">Pocket <span style="color:#6366F1;">AI</span></div>
        <div class="goal-pill">Goal: {goal_label} · {case_data['user']['user_id']}</div>
    </div>
    """, unsafe_allow_html=True)

    status = audit_res["data_status"]
    css_class = {"healthy": "health-ok", "warning": "health-warn", "incomplete": "health-danger"}[status]
    icon = {"healthy": "✅", "warning": "⚠️", "incomplete": "🚨"}[status]

    st.markdown(f"""
    <div class="health-card {css_class}">
        <div class="health-title">{icon} {audit_res['status_headline']} (Data Health: {audit_res['health_score']}%)</div>
        <div class="health-desc">{audit_res['status_explanation']}</div>
    </div>
    """, unsafe_allow_html=True)

    for dup in audit_res["duplicates"]:
        with st.container(border=True):
            st.markdown(f"**Можливий дублікат:** `{dup['merchant']}` — **${dup['amount_usd']:.2f}** ({dup['date']})")
            st.caption("Human-in-the-loop: ми не видаляємо транзакцію без вашого підтвердження.")
            c1, c2 = st.columns(2)
            if c1.button("Об'єднати дубль", key=f"merge_{dup['event_id']}", use_container_width=True):
                resolved_dups.add(dup["event_id"])
                st.rerun()
            if c2.button("✓ Залишити обидві", key=f"keep_{dup['event_id']}", use_container_width=True):
                resolved_dups.add(f"kept_{dup['event_id']}")
                st.rerun()

    for cat_s in audit_res["category_suggestions"]:
        with st.container(border=True):
            st.markdown(
                f"**Уточнити категорію:** `{cat_s['merchant']}` (${cat_s['amount_usd']:.2f}): "
                f"~~{cat_s['current_category']}~~ → **{cat_s['suggested_category']}**"
            )
            if st.button(f"Застосувати «{cat_s['suggested_category']}» + автоправило", key=f"cat_{cat_s['event_id']}", use_container_width=True):
                accepted_cats[cat_s["event_id"]] = cat_s["suggested_category"]
                st.rerun()

    st.markdown(f"""
    <div class="insight-box">
        <div class="insight-label">Оновлений AI Insight (з перевіркою даних)</div>
        <div class="insight-main">{audit_res['safe_ai_insight']}</div>
        <div class="insight-sub">
            Видимі чисті витрати: <b>${audit_res['clean_visible_total_usd']:.2f}</b>
            {f" · Очікується з банку: <b>~${audit_res['hidden_delayed_total_usd']:.2f}</b>" if audit_res['hidden_delayed_total_usd'] > 0 else ""}
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("**Останні операції у стрічці:**")
    dup_ids = {d["event_id"] for d in audit_res["duplicates"]}
    cat_ids = {c["event_id"] for c in audit_res["category_suggestions"]}

    for ev in case_data["events"]:
        if ev["event_type"] == "sync_failed":
            st.markdown(f"""
            <div class="tx-item tx-flagged">
                <div>
                    <div class="tx-merchant">Збій синхронізації банку</div>
                    <div class="tx-meta">{ev['event_date']} · Дані не надходили 3+ дні</div>
                </div>
                <div class="tx-amount" style="color:#DC2626;">Sync Error</div>
            </div>
            """, unsafe_allow_html=True)
            continue

        if ev["event_id"] in resolved_dups:
            continue

        current_cat = accepted_cats.get(ev["event_id"], ev["category"])
        imp_date = ev.get("imported_date")
        is_unimported = imp_date and imp_date > case_data["as_of_date"]
        is_late = imp_date and imp_date > ev["event_date"] and not is_unimported

        row_cls = "tx-item"
        badges = ""
        if ev["event_id"] in dup_ids:
            row_cls += " tx-flagged"
            badges += '<span class="badge badge-dup">Дубль?</span>'
        if ev["event_id"] in cat_ids:
            row_cls += " tx-cat-warn"
            badges += '<span class="badge badge-cat">Категорія?</span>'
        if is_unimported:
            row_cls += " tx-delayed"
            badges += f'<span class="badge badge-delay">Затримка (імпорт {imp_date})</span>'
        elif is_late:
            badges += f'<span class="badge badge-delay">Імпортовано із запізненням {imp_date}</span>'

        st.markdown(f"""
        <div class="{row_cls}">
            <div>
                <div class="tx-merchant">{ev['merchant']}{badges}</div>
                <div class="tx-meta">{ev['event_date']} · {current_cat}</div>
            </div>
            <div class="tx-amount">${ev['amount_usd']:.2f}</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)

with col_inspector:
    st.subheader("Порівняння: До та Після впровадження фічі")

    c_before, c_after = st.columns(2)
    with c_before:
        st.error("**Старий AI Insights (без Data Guard)**")
        st.write(f"*Показана сума:* **${case_data['legacy_insight']['claimed_amount_usd']:.2f}**")
        st.caption(f"«{case_data['legacy_insight']['text']}»")
        st.markdown("• Не бачить `sync_failed` та дублікатів\n• 27% помилок на неповних даних (модель Lite)")

    with c_after:
        st.success("**Новий AI Data Health Guard**")
        st.write(f"*Підтверджена сума:* **${audit_res['clean_visible_total_usd']:.2f}**")
        st.caption(f"«{audit_res['safe_ai_insight']}»")
        st.markdown("• Попереджає про затримку банку\n• Запитує підтвердження дублів/категорій у 1 клік")

    st.divider()
    st.subheader("Телеметрія виклику AI та вартість токенів")
    m1, m2, m3 = st.columns(3)
    m1.metric("Режим роботи", "Lite / Simulator" if "Simulator" in engine_mode else model_choice)
    m2.metric("Input / Output tokens", f"{in_tokens} / {out_tokens}")

    call_cost_lite = (in_tokens * 0.35 + out_tokens * 1.50) / 1_000_000
    m3.metric("Вартість 1 виклику (Lite)", f"${call_cost_lite:.5f}")

    with st.expander("Переглянути системний промпт та JSON-відповідь AI"):
        st.markdown("**System Prompt:**")
        st.code(SYSTEM_PROMPT, language="text")
        st.markdown("**AI Structured Output (JSON):**")
        st.json(audit_res)