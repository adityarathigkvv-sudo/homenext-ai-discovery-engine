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
