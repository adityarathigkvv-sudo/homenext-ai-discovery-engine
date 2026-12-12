import re
import json
from datetime import datetime
import streamlit as st

st.set_page_config(page_title="HomeNext AI Discovery Engine", page_icon="🔎", layout="wide")

st.title("🔎 HomeNext — AI Discovery Engine")
st.caption("Review analysis prototype | Consumer Growth Research | Urban Company")
st.info("Paste one customer review to generate a structured first-pass analysis. This demo uses transparent keyword-based rules (no external AI/API call); treat outputs as hypotheses and validate them against the original review.")

THEMES = {
    "Appointment reliability & availability": ["appointment", "slot", "available", "availability", "late", "delay", "reschedule", "cancel", "wait", "waiting", "time", "technician did not come", "no show"],
    "Price / quote / payment transparency": ["price", "pricing", "quote", "quoted", "charge", "charged", "cost", "expensive", "refund", "payment", "309", "2000", "hidden", "extra"],
    "Technical trust & service outcome": ["repair", "fixed", "not fixed", "damage", "technician", "quality", "problem", "issue", "again", "workmanship", "warranty", "fault"],
    "Service experience & professional conduct": ["rude", "polite", "professional", "behaviour", "behavior", "clean", "hygiene", "staff", "service experience", "communication"],
    "Category fit / general experience": ["cleaning", "salon", "massage", "ac", "plumbing", "electrician", "appliance", "home service", "experience"],
    "Provider choice / off-platform workaround": ["local provider", "local technician", "outside", "directly", "offline", "society", "whatsapp", "other provider"]
}
POSITIVE = ["good", "great", "excellent", "professional", "quick", "helpful", "satisfied", "fixed", "smooth", "on time", "polite", "recommend"]
NEGATIVE = ["bad", "poor", "worst", "rude", "late", "delay", "cancel", "not fixed", "damage", "overcharged", "expensive", "refund", "disappointed", "cheated", "unprofessional", "no show"]
FUTURE_YES = ["will book again", "book again", "use again", "next time", "recommend", "would return", "repeat booking"]
FUTURE_NO = ["never again", "will not book", "won't book", "wont book", "not use again", "never use", "avoid"]

def hits(text, terms):
    return [term for term in terms if term in text]

def analyse(review):
    t = review.lower()
    theme_scores = {theme: len(hits(t, terms)) for theme, terms in THEMES.items()}
    ranked = sorted(theme_scores.items(), key=lambda x: x[1], reverse=True)
    primary = ranked[0][0] if ranked and ranked[0][1] > 0 else "Unclear / insufficient detail"
    secondary = [name for name, score in ranked[1:] if score > 0][:2]
    pos, neg = hits(t, POSITIVE), hits(t, NEGATIVE)
    if len(pos) > len(neg): sentiment = "Positive"
    elif len(neg) > len(pos): sentiment = "Negative"
    elif pos and neg: sentiment = "Mixed"
    else: sentiment = "Neutral / unclear"
    yes, no = hits(t, FUTURE_YES), hits(t, FUTURE_NO)
    intent = "Unknown"
    if yes and not no: intent = "Yes (explicit positive signal)"
    elif no and not yes: intent = "No (explicit negative signal)"
    pain = "The review does not provide enough detail to identify a specific pain point."
    if sentiment == "Negative":
        pain = f"Potential friction related to {primary.lower()}. Check the exact customer wording before treating this as a confirmed root cause."
    elif sentiment == "Mixed":
        pain = f"The review contains both positive and negative signals; inspect the specific incident related to {primary.lower()}."
    elif sentiment == "Positive":
        pain = "No clear negative pain point detected; identify what drove satisfaction."
    explanation = f"Sentiment was assigned from {len(pos)} positive and {len(neg)} negative keyword matches. Theme ranking is based on keyword matches; future intent is only assigned when explicit intent phrases are detected."
    return {"sentiment": sentiment, "primary_theme": primary, "secondary_themes": secondary, "future_booking_intent": intent, "pain_point_hypothesis": pain, "explanation": explanation, "matched_positive_terms": pos, "matched_negative_terms": neg, "theme_scores": theme_scores}

sample = "I booked at INR 309, but the on-site quote became INR 2,000. I felt the pricing was not transparent. I am not sure whether I will book again."
with st.expander("Try a sample review"):
    st.code(sample)

review = st.text_area("Customer review", height=170, placeholder="Paste one customer review here...")
col1, col2 = st.columns([1, 4])
with col1:
    run = st.button("Analyse review", type="primary", use_container_width=True)
with col2:
    st.caption("Use one review at a time. Remove names, phone numbers, addresses and other personal information before pasting.")

if run:
    if not review.strip():
        st.warning("Please paste a review first.")
    else:
        result = analyse(review.strip())
        st.session_state["last_review"] = review.strip()
        st.session_state["last_result"] = result

if "last_result" in st.session_state:
    result = st.session_state["last_result"]
    st.subheader("Structured output")
    a,b,c = st.columns(3)
    a.metric("Sentiment", result["sentiment"])
    b.metric("Primary theme", result["primary_theme"])
    c.metric("Future booking intent", result["future_booking_intent"])
    st.markdown("**Secondary themes:** " + (", ".join(result["secondary_themes"]) if result["secondary_themes"] else "None detected"))
    st.markdown("**Pain-point hypothesis**")
    st.write(result["pain_point_hypothesis"])
    st.markdown("**Why this output?**")
    st.write(result["explanation"])
    with st.expander("Audit details"):
        st.json(result)
    st.markdown("**Human review / correction**")
    sent_options = ["Positive", "Negative", "Mixed", "Neutral / unclear"]
    theme_options = list(THEMES.keys()) + ["Unclear / insufficient detail"]
    intent_options = ["Yes", "No", "Unknown"]
    cc1, cc2, cc3 = st.columns(3)
    corrected_sentiment = cc1.selectbox("Confirm/correct sentiment", sent_options, index=sent_options.index(result["sentiment"]) if result["sentiment"] in sent_options else 3)
    corrected_theme = cc2.selectbox("Confirm/correct primary theme", theme_options, index=theme_options.index(result["primary_theme"]) if result["primary_theme"] in theme_options else len(theme_options)-1)
    intent_default = 0 if result["future_booking_intent"].startswith("Yes") else 1 if result["future_booking_intent"].startswith("No") else 2
    corrected_intent = cc3.selectbox("Confirm/correct future intent", intent_options, index=intent_default)
    correction_reason = st.text_input("Reason for correction (optional)")
    record = {"review": st.session_state["last_review"], "engine_output": result, "human_checked_sentiment": corrected_sentiment, "human_checked_theme": corrected_theme, "human_checked_future_intent": corrected_intent, "correction_reason": correction_reason, "created_at": datetime.utcnow().isoformat() + "Z"}
    st.download_button("Download analysis + human review (JSON)", data=json.dumps(record, indent=2), file_name="homenext_review_analysis.json", mime="application/json")

st.divider()
st.caption("Research safeguards: outputs are first-pass classifications, not verified customer facts. 'Unknown' is retained when the review does not explicitly establish future booking intent. Keyword rules can miss context, sarcasm, negation and synonyms; human validation is required.")
