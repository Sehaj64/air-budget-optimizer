from __future__ import annotations

import streamlit as st

from backend.gemini_coach import ask_gemini_coach
from backend.models import CoachContextPayload, DailyBudgetResult
from .browser_widgets import render_voice_mic_widget, speak_browser_tts


def render_assistant_chatbot(
    *,
    active_location_name: str,
    persona_name: str,
    budget_result: DailyBudgetResult,
    coach_ctx: CoachContextPayload,
    gemini_key: str,
) -> None:
    """Render the always-visible multilingual AirBudget Assistant Chatbot panel."""
    with st.container(border=True):
        ch_head_l, ch_head_r = st.columns([2.0, 1.1])
        ch_head_l.markdown("### 💬 AirBudget Assistant Chatbot")
        if ch_head_r.button("Clear", width="stretch"):
            st.session_state.coach_history = []
            st.session_state.pending_coach_q = None
            st.rerun()

        st.caption(
            "Talk or type in **English, Hindi, or Hinglish** — cites only verified numbers from your schedule."
        )

        render_voice_mic_widget()
        tts_on = st.checkbox("🔊 Speak replies aloud (Voice Output)", value=True)

        quick_prompts = [
            "Kya main shaam ko balcony khol sakta hoon?",
            "When is the safest time for my run today?",
            "What should a senior with asthma do today?",
            "क्या मैं बाहर दौड़ सकता हूँ?",
        ]
        q_row1 = st.columns(2)
        q_row2 = st.columns(2)
        q_cols = q_row1 + q_row2
        for idx, qp_text in enumerate(quick_prompts):
            if q_cols[idx].button(qp_text, key=f"qchat-{idx}", width="stretch"):
                st.session_state.pending_coach_q = qp_text

        with st.form("coach_chat_form", clear_on_submit=True):
            fc1, fc2 = st.columns([2.4, 1.1])
            typed_q = fc1.text_input(
                "Ask assistant",
                placeholder="Ask anything (balcony, mask, senior)...",
                label_visibility="collapsed",
            )
            send_clicked = fc2.form_submit_button("Send", type="primary", width="stretch")

        if send_clicked and typed_q.strip():
            st.session_state.pending_coach_q = typed_q.strip()

        if st.session_state.pending_coach_q:
            q_run = st.session_state.pending_coach_q
            st.session_state.pending_coach_q = None
            reply = ask_gemini_coach(q_run, coach_ctx, gemini_key or None)
            st.session_state.coach_history.append({"q": q_run, "r": reply})
            st.session_state.coach_history = st.session_state.coach_history[-6:]
            if tts_on:
                speak_browser_tts(reply.spokenReply, reply.language)

        with st.chat_message("assistant"):
            st.markdown(
                f"Namaste! I'm your grounded **AirBudget Assistant** for **{active_location_name}** "
                f"(*{persona_name}*).\n\n"
                f"• **Today's budget:** `{budget_result.baselineDoseUg} µg` → "
                f"**`{budget_result.optimizedDoseUg} µg`** (`−{budget_result.savingsPercent}%`)\n"
                f"• **Cleanest window:** `{budget_result.cleanestWindow.label}` "
                f"(`{budget_result.cleanestWindow.avgPm25} µg/m³`)"
            )

        for turn in st.session_state.coach_history:
            with st.chat_message("user"):
                st.write(turn["q"])
            rep = turn["r"]
            lang_label = {"hi": "Hindi", "hinglish": "Hinglish", "en": "English"}[rep.language]
            src_label = "Gemini JSON" if rep.source == "gemini" else "Grounded Engine"
            with st.chat_message("assistant"):
                st.markdown(f"**{rep.spokenReply}**")
                for pt in rep.summaryPoints:
                    st.markdown(f"- {pt}")
                st.caption(f"{lang_label} · {src_label} · Cited: " + " | ".join(rep.groundedNumbersCited))

        with st.expander("Inspect Pre-Computed JSON Context"):
            st.json(coach_ctx.model_dump())
