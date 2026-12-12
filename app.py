import json
import re
from datetime import datetime, timezone
from io import BytesIO, StringIO

import pandas as pd
import streamlit as st

st.set_page_config(page_title="HomeNext | Review Intelligence", page_icon="🔎", layout="wide")

# ----------------------------- Taxonomy ------------------------------------
THEMES = {
    "Appointment reliability & availability": [
        "appointment", "slot", "available", "availability", "late", "delay", "delayed",
        "reschedule", "cancel", "cancelled", "canceled", "wait", "waiting", "no show",
        "did not arrive", "didn't arrive", "technician never came", "missed appointment",
    ],
    "Price / quote / payment transparency": [
        "price", "pricing", "quote", "quoted", "charge", "charged", "cost", "expensive",
        "refund", "payment", "hidden charge", "extra charge", "additional charge", "overcharged",
        "not transparent", "higher than", "more than quoted", "309", "2000",
    ],
    "Technical trust & service outcome": [
        "repair", "fixed", "not fixed", "still not working", "damage", "technician", "quality",
        "problem", "issue", "workmanship", "warranty", "fault", "incomplete", "not completed",
        "poor cleaning", "cleaning was incomplete", "did not solve", "didn't solve",
    ],
    "Service experience & professional conduct": [
        "rude", "polite", "professional", "behaviour", "behavior", "hygiene", "staff",
        "communication", "courteous", "unprofessional", "friendly", "respectful",
    ],
    "Category fit / general experience": [
        "cleaning", "salon", "massage", "ac service", "plumbing", "electrician", "appliance",
        "home service", "experience", "deep clean", "beauty service",
    ],
    "Provider choice / off-platform workaround": [
        "local provider", "local technician", "outside provider", "directly", "offline",
        "society", "whatsapp", "other provider", "booked elsewhere", "neighbourhood provider",
    ],
}

POSITIVE = [
    "good", "great", "excellent", "professional", "quick", "helpful", "satisfied", "fixed",
    "smooth", "on time", "polite", "recommend", "friendly", "resolved", "completed well",
]
NEGATIVE = [
    "bad", "poor", "worst", "rude", "late", "delay", "cancel", "not fixed", "damage",
    "overcharged", "expensive", "refund", "disappointed", "cheated", "unprofessional",
    "no show", "incomplete", "not transparent", "higher than", "still not working",
]
FUTURE_YES = [
    "i will book again", "i would book again", "would book again", "i will use again",
    "i would use again", "next time i will", "next time i'll", "would return",
    "definitely use again", "plan to book again",
]
FUTURE_NO = [
    "never again", "never book again", "will never book again", "will not book", "won't book", "wont book", "will not use again",
    "won't use again", "wont use again", "not use again", "never use", "avoid this service",
    "will not return", "would not return",
]
FUTURE_UNCERTAIN = ["not sure if i will", "not sure whether i will", "not sure if i would", "not sure whether i would", "might not", "maybe i will", "unsure whether i will"]
PAST_REPEAT = [
    "booked again", "have booked again", "used again", "second time", "multiple times",
    "twice before", "three times", "regular customer", "repeat customer", "booked them before",
]
NEGATORS = {"not", "no", "never", "neither", "without", "hardly", "isn't", "wasn't", "weren't", "don't", "didn't", "can't", "cannot", "won't"}


def phrase_hits(text, phrases):
    found = []
    padded = f" {text.lower()} "
    for phrase in phrases:
        p = phrase.lower().strip()
        if p and re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", padded):
            found.append(phrase)
    return found


def evidence_sentences(review, phrases):
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", review) if s.strip()]
    found = []
    for sentence in sentences:
        low = sentence.lower()
        if any(p.lower() in low for p in phrases):
            found.append(sentence)
    return list(dict.fromkeys(found))[:5]


def analyse_rules(review):
    text = re.sub(r"\s+", " ", review).strip()
    low = text.lower()
    theme_scores = {theme: len(phrase_hits(low, terms)) for theme, terms in THEMES.items()}
    ranked = sorted(theme_scores.items(), key=lambda x: (-x[1], x[0]))
    matched_themes = [name for name, score in ranked if score > 0]
    primary = matched_themes[0] if matched_themes else "Unclear / insufficient detail"
    secondary = matched_themes[1:3]

    pos_hits = phrase_hits(low, POSITIVE)
    neg_hits = phrase_hits(low, NEGATIVE)
    # Guard against common negated positive phrases (e.g. "not good", "not helpful").
    negated_positive = []
    for term in list(pos_hits):
        pattern = r"\b(?:not|never|no|hardly|isn't|wasn't|don't|didn't)\s+" + re.escape(term) + r"\b"
        if re.search(pattern, low):
            negated_positive.append(term)
            pos_hits.remove(term)
            neg_hits.append(f"not {term}")

    if pos_hits and neg_hits:
        sentiment = "Mixed"
    elif neg_hits:
        sentiment = "Negative"
    elif pos_hits:
        sentiment = "Positive"
    else:
        sentiment = "Neutral / unclear"

    yes_hits = phrase_hits(low, FUTURE_YES)
    no_hits = phrase_hits(low, FUTURE_NO)
    uncertain_hits = phrase_hits(low, FUTURE_UNCERTAIN)
    if uncertain_hits:
        future_intent = "Unknown"
    elif yes_hits and no_hits:
        future_intent = "Conflicting / needs review"
    elif yes_hits:
        future_intent = "Yes"
    elif no_hits:
        future_intent = "No"
    else:
        future_intent = "Unknown"

    past_hits = phrase_hits(low, PAST_REPEAT)
    past_repeat_signal = "Explicit past repeat signal present" if past_hits else "Not established from this review"

    all_matches = len(pos_hits) + len(neg_hits) + sum(theme_scores.values())
    if not matched_themes or all_matches <= 1:
        evidence_strength = "Low"
    elif len(matched_themes) >= 2 or (pos_hits and neg_hits):
        evidence_strength = "Medium"
    else:
        evidence_strength = "Medium"

    if sentiment == "Negative":
        pain = f"Potential customer friction related to {primary.lower()}. Treat this as a hypothesis and verify the exact incident and context."
    elif sentiment == "Mixed":
        pain = f"The review contains positive and negative signals. Investigate the negative evidence associated with {primary.lower()} without losing the positive context."
    elif sentiment == "Positive":
        pain = "No clear negative pain point was detected by the first-pass rules; identify the experience driver behind satisfaction."
    else:
        pain = "Insufficient sentiment evidence. Human review is needed before assigning a pain-point interpretation."

    caveats = []
    if not matched_themes:
        caveats.append("No taxonomy phrase matched; theme is left unclear rather than guessed.")
    if negated_positive:
        caveats.append("A positive phrase appeared in a negated context and was treated as negative evidence.")
    if future_intent == "Unknown":
        caveats.append("No clear explicit future-use commitment was established (or the wording expresses uncertainty). Unknown is not the same as No.")
    if future_intent == "Conflicting / needs review":
        caveats.append("Both positive and negative future-use phrases were found; manual adjudication is required.")
    if past_hits:
        caveats.append("Past repeat wording is separate from future intent and does not establish a completed repeat within 90 days.")

    return {
        "method": "Transparent rules-based NLP baseline",
        "sentiment": sentiment,
        "primary_theme": primary,
        "secondary_themes": secondary,
        "all_detected_themes": matched_themes,
        "future_booking_intent": future_intent,
        "past_repeat_signal": past_repeat_signal,
        "pain_point_hypothesis": pain,
        "evidence_strength": evidence_strength,
        # Use polarity-filtered matches so a negated positive term such as
        # "not fixed" cannot appear in the Positive evidence panel.
        "positive_evidence": evidence_sentences(text, pos_hits),
        "negative_evidence": evidence_sentences(text, neg_hits),
        "matched_positive_terms": pos_hits,
        "matched_negative_terms": neg_hits,
        "negated_positive_terms": negated_positive,
        "future_yes_phrases": yes_hits,
        "future_no_phrases": no_hits,
        "future_uncertainty_phrases": uncertain_hits,
        "past_repeat_phrases": past_hits,
        "theme_scores": theme_scores,
        "caveats": caveats,
        "explanation": "Labels are generated from explicit phrase matches in the supplied text. Evidence strength is a qualitative rule-based indicator, not a calibrated probability or model confidence score.",
    }


def analyse_with_gemini(review, api_key, model_name):
    """Optional LLM pass. If unavailable or malformed, caller falls back to rules."""
    from google import genai
    client = genai.Client(api_key=api_key)
    prompt = f'''You are a cautious qualitative customer-research analyst for a home-services product.
Classify ONLY what the review explicitly supports. Do not infer actual bookings, dates, prevalence, or root causes.
Return valid JSON only with keys: sentiment (Positive/Negative/Mixed/Neutral / unclear), primary_theme (one of: {list(THEMES.keys()) + ['Unclear / insufficient detail']}), secondary_themes (array), future_booking_intent (Yes/No/Unknown/Conflicting / needs review), past_repeat_signal (string), pain_point_hypothesis (string), positive_evidence (array of exact short quotes), negative_evidence (array of exact short quotes), caveats (array), explanation (string).
Important: intent to book again is NOT a completed repeat booking. Unknown is not No. Do not call a hypothesis a verified root cause.
Review: {review}'''
    response = client.models.generate_content(model=model_name, contents=prompt)
    raw = (response.text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
    data = json.loads(raw)
    required = ["sentiment", "primary_theme", "secondary_themes", "future_booking_intent", "pain_point_hypothesis", "explanation"]
    if not all(k in data for k in required):
        raise ValueError("The model response did not contain the required fields.")
    allowed_sent = {"Positive", "Negative", "Mixed", "Neutral / unclear"}
    allowed_theme = set(THEMES) | {"Unclear / insufficient detail"}
    allowed_intent = {"Yes", "No", "Unknown", "Conflicting / needs review"}
    if data["sentiment"] not in allowed_sent or data["primary_theme"] not in allowed_theme or data["future_booking_intent"] not in allowed_intent:
        raise ValueError("The model returned a label outside the approved taxonomy.")
    data["method"] = f"Gemini LLM ({model_name}) — human validation required"
    data.setdefault("past_repeat_signal", "Not established unless explicitly stated")
    data.setdefault("positive_evidence", [])
    data.setdefault("negative_evidence", [])
    # Evidence must be verbatim text from the submitted review.
    data["positive_evidence"] = [q for q in data["positive_evidence"] if isinstance(q, str) and q.strip() and q.strip() in review]
    data["negative_evidence"] = [q for q in data["negative_evidence"] if isinstance(q, str) and q.strip() and q.strip() in review]
    data.setdefault("caveats", [])
    data.setdefault("secondary_themes", [])
    data["evidence_strength"] = "LLM-assessed; not calibrated"
    return data


def run_analysis(review, mode, api_key=None, model_name="gemini-3.5-flash-lite"):
    if mode == "Gemini LLM (optional)" and api_key:
        try:
            return analyse_with_gemini(review, api_key, model_name), "Gemini analysis completed. Validate every output against the original text."
        except Exception as exc:
            # Show a useful diagnostic while ensuring the API key is never echoed.
            detail = " ".join(str(exc).split())
            if api_key:
                detail = detail.replace(api_key, "[REDACTED API KEY]")
            detail = detail[:500] if detail else "No additional error message was provided."
            return analyse_rules(review), (
                f"Gemini call failed ({type(exc).__name__}): {detail} "
                "Transparent rules-based fallback was used."
            )
    return analyse_rules(review), "Transparent rules-based analysis completed. No external API call was made."


def make_record(review, result, status="Pending human review"):
    return {
        "review": review,
        "engine_output": result,
        "human_review_status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }


# ------------------------------- Styling -----------------------------------
st.markdown("""
<style>
.block-container {padding-top: 1.8rem; padding-bottom: 3rem; max-width: 1180px;}
.hero {padding: 1.2rem 1.4rem; border-radius: 16px; background: linear-gradient(115deg,#10243a,#174d59); color: #f7fbff; margin-bottom: 1rem;}
.hero p {color:#d9e8ef; margin-bottom:0;}
.small-note {font-size:0.88rem; color: #64748b;}
div[data-testid="stMetric"] {background:rgba(120,140,160,.09); border:1px solid rgba(120,140,160,.22); padding:12px; border-radius:12px;}
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="hero"><h1>🔎 HomeNext — Review Intelligence</h1><p>Customer-feedback discovery engine | Urban Company Consumer Growth | Classify → inspect evidence → human adjudication</p></div>', unsafe_allow_html=True)
st.caption("A research prototype for structured first-pass review analysis. It does not measure actual 90-day retention from review text.")

with st.sidebar:
    st.header("Analysis settings")
    mode = st.radio("Engine mode", ["Transparent rules baseline", "Gemini LLM (optional)"], index=0,
                    help="The baseline works without a key. Gemini requires your own Google AI Studio API key and may incur quota limits.")
    api_key = ""
    model_name = "gemini-3.5-flash-lite"
    if mode == "Gemini LLM (optional)":
        api_key = st.text_input("Google AI Studio API key", type="password", help="Used only for this session; do not paste the key into a review or share it.")
        model_name = st.selectbox("Gemini model", ["gemini-3.5-flash-lite"], index=0)
        if not api_key:
            st.warning("Add your API key to run Gemini. The app will use the rules baseline until then.")
    st.divider()
    st.markdown("**Research guardrails**")
    st.caption("• Unknown ≠ No\n\n• Intent ≠ completed repeat booking\n\n• Themes are hypotheses, not verified root causes\n\n• Public feedback is not a representative sample")
    st.caption("Do not upload names, phone numbers, addresses or other personal information.")

single_tab, batch_tab, method_tab = st.tabs(["Single review", "Batch analysis", "Method & limitations"])

with single_tab:
    left, right = st.columns([1.35, 0.85], gap="large")
    with left:
        st.subheader("Analyse a customer review")
        sample = "I booked at INR 309, but the on-site quote became INR 2,000. I felt the pricing was not transparent. I am not sure whether I will book again."
        with st.expander("Load the project example"):
            st.write(sample)
            if st.button("Use this example", key="use_sample"):
                st.session_state["review_input"] = sample
        review = st.text_area("Customer review", key="review_input", height=190,
                              placeholder="Paste one anonymised customer review here...")
        analyse_btn = st.button("Analyse review", type="primary", use_container_width=True)
    with right:
        st.subheader("What this engine returns")
        st.markdown("- Sentiment and detected themes\n- Exact evidence snippets\n- Future-use intent (kept separate from past repeat)\n- Pain-point hypothesis and caveats\n- Human review and downloadable audit record")
        st.info("For a defensible research workflow, inspect the evidence and correct the output before using it in a product decision.")

    if analyse_btn:
        if len(review.strip()) < 12:
            st.warning("Please enter a little more review text (at least 12 characters).")
        elif len(review) > 8000:
            st.warning("Please keep each review under 8,000 characters.")
        else:
            result, notice = run_analysis(review.strip(), mode, api_key, model_name)
            st.session_state["active_review"] = review.strip()
            st.session_state["active_result"] = result
            st.session_state["analysis_notice"] = notice
            st.session_state["active_record_id"] = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")

    if "active_result" in st.session_state:
        result = st.session_state["active_result"]
        st.divider()
        st.subheader("Structured analysis")
        notice = st.session_state.get("analysis_notice", "Analysis completed.")
        if notice.startswith("Gemini call failed"):
            st.error(notice)
        else:
            st.success(notice)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Sentiment", result.get("sentiment", "—"))
        m2.metric("Primary theme", result.get("primary_theme", "—"))
        m3.metric("Future intent", result.get("future_booking_intent", "Unknown"))
        m4.metric("Evidence strength", result.get("evidence_strength", "—"))

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Other detected themes**")
            themes = result.get("secondary_themes") or result.get("all_detected_themes", [])[1:]
            st.write(", ".join(themes) if themes else "No additional theme detected.")
            st.markdown("**Past repeat signal**")
            st.write(result.get("past_repeat_signal", "Not established from this review"))
        with c2:
            st.markdown("**Pain-point hypothesis**")
            st.write(result.get("pain_point_hypothesis", "Needs human review."))
            st.markdown("**Method**")
            st.write(result.get("method", "Not specified"))

        ev1, ev2 = st.columns(2)
        with ev1:
            st.markdown("**Positive evidence**")
            for item in result.get("positive_evidence", []): st.success(item)
            if not result.get("positive_evidence"): st.caption("No positive evidence snippet detected.")
        with ev2:
            st.markdown("**Negative evidence**")
            for item in result.get("negative_evidence", []): st.error(item)
            if not result.get("negative_evidence"): st.caption("No negative evidence snippet detected.")

        with st.expander("Full audit details"):
            st.json(result)
            st.markdown("**Theme match counts (not probabilities)**")
            scores = result.get("theme_scores", {})
            if scores: st.bar_chart(pd.DataFrame({"Matched phrases": scores}).sort_values("Matched phrases", ascending=False))
            st.write(result.get("explanation", ""))
            if result.get("caveats"):
                st.markdown("**Caveats**")
                for caveat in result["caveats"]: st.warning(caveat)

        st.divider()
        st.subheader("Human adjudication")
        st.caption("Reviewers can confirm or override the machine suggestion. Corrections are exported with the original output; they do not silently overwrite it.")
        sent_options = ["Positive", "Negative", "Mixed", "Neutral / unclear"]
        theme_options = list(THEMES.keys()) + ["Unclear / insufficient detail"]
        intent_options = ["Yes", "No", "Unknown", "Conflicting / needs review"]
        h1, h2, h3 = st.columns(3)
        sent_default = result.get("sentiment") if result.get("sentiment") in sent_options else "Neutral / unclear"
        theme_default = result.get("primary_theme") if result.get("primary_theme") in theme_options else "Unclear / insufficient detail"
        intent_default = result.get("future_booking_intent") if result.get("future_booking_intent") in intent_options else "Unknown"
        human_sent = h1.selectbox("Human sentiment", sent_options, index=sent_options.index(sent_default), key="human_sent")
        human_theme = h2.selectbox("Human primary theme", theme_options, index=theme_options.index(theme_default), key="human_theme")
        human_intent = h3.selectbox("Human future intent", intent_options, index=intent_options.index(intent_default), key="human_intent")
        human_note = st.text_input("Reviewer rationale / correction note", key="human_note")
        human_status = "Corrected" if (human_sent != sent_default or human_theme != theme_default or human_intent != intent_default) else "Confirmed"
        record = make_record(st.session_state["active_review"], result, human_status)
        record["human_adjudication"] = {"sentiment": human_sent, "primary_theme": human_theme, "future_booking_intent": human_intent, "rationale": human_note, "status": human_status}
        st.download_button("Download complete audit record (JSON)", json.dumps(record, ensure_ascii=False, indent=2),
                           file_name="homenext_review_audit.json", mime="application/json", use_container_width=True)

with batch_tab:
    st.subheader("Analyse multiple reviews")
    st.write("Upload a CSV containing a column named `review`, `text`, `feedback` or `comment`. The app creates a row-level output file for review and adjudication.")
    st.info("Batch analysis currently uses the transparent rules-based baseline; Gemini is used only for single-review analysis.")
    uploaded = st.file_uploader("Upload review CSV", type=["csv"], key="batch_upload")
    if uploaded:
        try:
            frame = pd.read_csv(uploaded)
            candidate_cols = [c for c in frame.columns if str(c).strip().lower() in {"review", "text", "feedback", "comment", "review_text"}]
            if not candidate_cols:
                st.error("No review text column found. Rename the relevant column to `review` and upload again.")
            else:
                text_col = candidate_cols[0]
                st.caption(f"Detected text column: {text_col} · {len(frame)} rows")
                limit = min(len(frame), 500)
                if len(frame) > limit: st.warning("Only the first 500 rows will be processed in this prototype.")
                if st.button("Run batch analysis", type="primary"):
                    rows = []
                    for idx, value in frame.head(limit)[text_col].fillna("").items():
                        review_text = str(value).strip()
                        if not review_text:
                            rows.append({"source_row": idx + 1, "review": "", "sentiment": "Not analysed", "primary_theme": "", "secondary_themes": "", "future_booking_intent": "Unknown", "past_repeat_signal": "Not established", "pain_point_hypothesis": "Empty row", "evidence_strength": "None", "method": "Skipped"})
                            continue
                        out = analyse_rules(review_text)
                        rows.append({"source_row": idx + 1, "review": review_text, "sentiment": out["sentiment"], "primary_theme": out["primary_theme"], "secondary_themes": " | ".join(out["secondary_themes"]), "future_booking_intent": out["future_booking_intent"], "past_repeat_signal": out["past_repeat_signal"], "pain_point_hypothesis": out["pain_point_hypothesis"], "evidence_strength": out["evidence_strength"], "positive_evidence": " | ".join(out["positive_evidence"]), "negative_evidence": " | ".join(out["negative_evidence"]), "caveats": " | ".join(out["caveats"]), "method": out["method"]})
                    batch = pd.DataFrame(rows)
                    st.session_state["batch_result"] = batch
        except Exception as exc:
            st.error(f"Could not read this CSV: {type(exc).__name__}: {exc}")

    if "batch_result" in st.session_state:
        batch = st.session_state["batch_result"]
        st.markdown("**Batch output preview**")
        st.dataframe(batch, use_container_width=True, hide_index=True)
        st.download_button("Download batch analysis (CSV)", batch.to_csv(index=False).encode("utf-8-sig"),
                           file_name="homenext_batch_analysis.csv", mime="text/csv", use_container_width=True)
        summary = batch[batch["sentiment"] != "Not analysed"]
        if not summary.empty:
            st.markdown("**Descriptive output counts — not population estimates**")
            s1, s2, s3 = st.columns(3)
            s1.metric("Rows analysed", len(summary))
            s2.metric("Negative or mixed", int(summary["sentiment"].isin(["Negative", "Mixed"]).sum()))
            s3.metric("Future intent unknown", int((summary["future_booking_intent"] == "Unknown").sum()))

with method_tab:
    st.subheader("How the discovery engine works")
    st.markdown("""
    **Workflow**
    1. **Ingest** one anonymised review or a CSV of reviews.
    2. **Normalise** whitespace and inspect text against a fixed research taxonomy.
    3. **Classify** sentiment, primary/secondary themes and explicit future-use intent.
    4. **Extract evidence** as short text snippets and matched phrases.
    5. **Adjudicate** through a human correction layer that preserves the original output.
    6. **Export** an auditable JSON or CSV record for the evidence log.

    **Research definitions**
    - *Future booking intent* is what a reviewer says they may do next.
    - *Past repeat signal* is wording that suggests prior repeated use.
    - Neither field proves a completed repeat booking within 90 days. That requires eligible anchor-booking and subsequent transaction dates.
    - *Evidence strength* is a qualitative rule-based indicator, not a probability, accuracy score or calibrated confidence.
    """)
    st.warning("Limitations: phrase-based rules can miss sarcasm, context, spelling variants and nuanced negation. The optional Gemini mode can also hallucinate or misread context and must be checked by a human. Public reviews are self-selected and cannot establish market prevalence or the assignment's 90-day repeat-booking metric.")
    st.markdown("**Recommended validation protocol**")
    st.write("Freeze independently human-labelled examples before running the engine; compare each label; log disagreements and corrections; report per-class agreement only when the human labels were created blind to engine outputs. Do not describe the current prototype as production-ready or statistically validated.")

st.divider()
st.caption("HomeNext research prototype · No review data is saved to a server-side database by this app. Session state is temporary. Remove personal information before upload.")
