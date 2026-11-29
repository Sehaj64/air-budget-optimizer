from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[2] / "streamlit_app.py"


def test_streamlit_initial_render_and_chatbot_greeting():
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    assert not at.exception
    html_text = " ".join(m.value for m in at.markdown)
    assert "1,270 µg" in html_text
    assert len(at.chat_message) >= 1


def test_streamlit_apply_smart_swaps_drops_to_620_ug():
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    swap_btn = [b for b in at.button if "Apply Smart Swaps" in b.label][0]
    swap_btn.click().run()
    assert not at.exception
    html_text = " ".join(m.value for m in at.markdown)
    assert "620 µg" in html_text
    assert "−51%" in html_text


def test_streamlit_chatbot_handles_senior_asthma_voice_query():
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.query_params["voice_q"] = "What should a senior with asthma do today?"
    at.run()
    assert not at.exception
    assert len(at.chat_message) >= 3
    last_msg = at.chat_message[-1].markdown[0].value
    assert "1:00 PM" in last_msg or "inhaler" in last_msg.lower()
