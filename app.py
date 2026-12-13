"""
Streamlit UI:  streamlit run app.py

Paste a brief -> see the parsed brief, the shortlist (with every score component),
reasons, trade-offs and budget split -> refine with follow-ups in the chat box.
"""
import pandas as pd
import streamlit as st

from creator_agent import embeddings, llm, storage
from creator_agent.agent import Session
from creator_agent.shortlist import as_of, inr

st.set_page_config(page_title="Creator Shortlister", layout="wide")
storage.ensure_db()

if "session" not in st.session_state:
    st.session_state.session = Session()
    st.session_state.chat = []      # list of (role, text)
    st.session_state.turn = None
session: Session = st.session_state.session

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.subheader("Mode")
    st.caption(llm.status())
    st.caption(f"Matching: {embeddings.backend()}")
    data = storage.all_creators()
    st.caption(f"{len(data)} creators in database")
    if "is_synthetic" in data and data["is_synthetic"].astype(str).str.lower().eq("true").all():
        st.warning("Demo data: every creator here is SYNTHETIC (made up).")
    if st.button("New brief"):
        for k in ("session", "chat", "turn"):
            st.session_state.pop(k, None)
        st.rerun()

st.title("Creator Shortlister")

# ---------------------------------------------------------------- brief input
if session.brief is None:
    text = st.text_area("Campaign brief", height=160, placeholder=(
        "e.g. Launching a clean beauty serum for college students in Mumbai. Instagram, each creator does "
        "1 reel + 2 stories. Budget 4 lakh. Goal: app installs. Avoid anyone who worked with DermaPure."))
    if st.button("Find creators", type="primary") and text.strip():
        with st.spinner("Reading the brief and searching the whole database..."):
            st.session_state.turn = session.start(text)
        st.session_state.chat.append(("assistant", st.session_state.turn.message))
        st.rerun()
    st.stop()

turn = st.session_state.turn

# Ask for required fields the brief didn't give.
if turn and turn.needs:
    st.info(turn.message)
    with st.form("missing"):
        budget = st.number_input("Total budget (₹)", min_value=0, step=10000) if "budget_total" in turn.needs else None
        platforms = st.multiselect("Platform(s)", ["Instagram", "YouTube"]) if "platforms" in turn.needs else None
        goal = st.selectbox("Goal", ["awareness", "engagement", "conversions"]) if "goal" in turn.needs else None
        if st.form_submit_button("Search"):
            with st.spinner("Searching..."):
                st.session_state.turn = session.answer_missing(budget, platforms, goal)
            st.session_state.chat.append(("assistant", st.session_state.turn.message))
            st.rerun()
    st.stop()

with st.expander("How I read the brief", expanded=False):
    st.json(session.brief.model_dump(exclude_defaults=True))

# ---------------------------------------------------------------- results
r = session.last
if r is not None and len(r["shortlist"]):
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Shortlisted", len(r["shortlist"]))
    c2.metric("Total cost", inr(r["total_cost"]))
    c3.metric("Budget", inr(r["budget"]))
    c4.metric("Left", inr(r["remaining"]))
    for note in r["notes"] + r["warnings"]:
        st.warning(note)

    sl = r["shortlist"]
    table = pd.DataFrame({
        "Creator": sl["handle"], "Platform": sl["platform"], "Niche": sl["niche"], "Tier": sl["tier"],
        "Followers": sl["followers"].astype(int), "ER %": sl["engagement_rate"],
        "Package cost": sl["package_cost"].map(inr), "Budget share": (sl["share_of_budget"] * 100).round(1),
        "Score": sl["score"].round(2), "Fit": sl["score_fit"].round(2), "Engagement": sl["score_engagement"].round(2),
        "Value": sl["score_value"].round(2), "Audience": sl["score_audience"].round(2),
        "₹ / engagement": sl["cost_per_engagement"].round(1), "Prices as of": sl["last_updated"].map(as_of),
    })
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(f"Ranked by: {r['method']} · weights: {r['weights']} · {r['pool_size']} creators passed the filters")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Why each creator")
        for _, row in sl.iterrows():
            st.markdown(f"**{row['handle']}** ({inr(row['package_cost'])}): {row['reason']}")
    with right:
        st.subheader("Trade-offs")
        for t in r["tradeoffs"]:
            st.markdown(f"- {t}")
        if len(r["alternates"]):
            st.subheader("Next in line")
            for _, row in r["alternates"].iterrows():
                st.markdown(f"- {row['handle']} · {inr(row['package_cost'])} · score {row['score']:.2f}")

if turn and turn.creator:
    st.subheader(turn.creator["handle"])
    st.json(turn.creator)

# ---------------------------------------------------------------- chat follow-ups
st.divider()
for role, msg in st.session_state.chat:
    st.chat_message(role).write(msg)
q = st.chat_input('Refine: "show cheaper options", "swap out anyone under 50k followers", "remove @handle"...')
if q:
    st.session_state.chat.append(("user", q))
    with st.spinner("Updating..."):
        st.session_state.turn = session.follow_up(q)
    st.session_state.chat.append(("assistant", st.session_state.turn.message))
    st.rerun()
