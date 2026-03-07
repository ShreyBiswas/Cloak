"""Cloak Audit Trail Dashboard — interactive Streamlit app.

Usage:
    uv run streamlit run streamlit/app.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

# Make the project root importable (run.py, src/, etc.)
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

from components import (
    render_negotiation_stage,
    render_privacy_guarantee,
    render_redaction_stage,
    render_sandbox_stage,
)
from styles import MAIN_CSS

AUDIT_LOG_PATH = _ROOT / "output" / "audit_log.json"

EXAMPLE_PROMPTS = [
    "Draft an email to Sarah Chen at sarah.chen@acme.com asking for a raise.",
    "Find the nearest coffee shop to 221B Baker Street, London.",
    "Write a Python script that sends a GET request to https://api.example.com/data and prints the result.",
]

st.set_page_config(page_title="Cloak — PII Shield", layout="wide", page_icon="🔒")
st.markdown(MAIN_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Run pipeline (deferred import so heavy deps only load when needed)
# ---------------------------------------------------------------------------


def _run(prompt: str) -> tuple[dict, str]:
    """Run the audited pipeline, return (audit_log_dict, captured_stdout)."""
    from run import run_pipeline_audited

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        log = run_pipeline_audited(prompt, user_input_fn=None)
    return log.model_dump(), buf.getvalue()


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _render_results(log: dict, pipeline_output: str) -> None:
    redaction = log.get("redaction") or {}
    negotiation = log.get("negotiation") or {}
    sandbox = log.get("sandbox") or {}

    # Metadata
    col1, col2 = st.columns(2)
    with col1:
        st.caption(f"Request ID: `{log.get('request_id', 'N/A')}`")
    with col2:
        st.caption(f"Timestamp: `{log.get('timestamp', 'N/A')}`")

    # Metric cards
    num_pii = len(redaction.get("pii_detected", []))
    num_rounds = len(negotiation.get("rounds", []))
    safety_report = sandbox.get("safety_report")
    safety_verdict = safety_report.get("recommendation", "N/A").upper() if safety_report else "N/A"

    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(
            '<div class="metric-card"><h3>PII Detected</h3>'
            f'<div class="value">{num_pii}</div></div>',
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            '<div class="metric-card"><h3>Negotiation Rounds</h3>'
            f'<div class="value">{num_rounds}</div></div>',
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            '<div class="metric-card"><h3>Safety Verdict</h3>'
            f'<div class="value">{safety_verdict}</div></div>',
            unsafe_allow_html=True,
        )

    st.divider()

    # Pass unredacted response to negotiation renderer via session_state
    st.session_state["unredacted_response"] = sandbox.get("unredacted_response", "")

    if redaction:
        render_redaction_stage(redaction)
        st.divider()

    if negotiation:
        render_negotiation_stage(negotiation)
        st.divider()

    if sandbox:
        render_sandbox_stage(sandbox, negotiation)
        st.divider()

    if redaction:
        render_privacy_guarantee(redaction, negotiation)
        st.divider()

    if pipeline_output:
        with st.expander("Pipeline log", expanded=False):
            st.code(pipeline_output, language=None)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    st.title("🔒 Cloak — PII Shield")
    st.markdown(
        "Type a prompt containing real PII. Cloak redacts it, sends the sanitized version "
        "to the LLM, then restores your values locally — the LLM never sees them."
    )

    # Prompt input
    with st.form("prompt_form"):
        prompt = st.text_area(
            "Your prompt",
            placeholder="e.g. Draft an email to John Smith at john@example.com...",
            height=100,
        )
        col_submit, col_example = st.columns([1, 3])
        with col_submit:
            submitted = st.form_submit_button("Run pipeline", type="primary", use_container_width=True)
        with col_example:
            example_choice = st.selectbox(
                "Or try an example",
                [""] + EXAMPLE_PROMPTS,
                label_visibility="collapsed",
            )

    # Fill prompt from example selector (outside form — triggers rerun)
    if example_choice and example_choice != st.session_state.get("_last_example"):
        st.session_state["_last_example"] = example_choice
        st.session_state["_prefill"] = example_choice
        st.rerun()

    # Use prefilled value if set
    effective_prompt = st.session_state.pop("_prefill", None) or prompt

    if submitted and effective_prompt and effective_prompt.strip():
        with st.spinner("Running pipeline… (this takes ~30s)"):
            try:
                log, pipeline_output = _run(effective_prompt.strip())
                st.session_state["last_log"] = log
                st.session_state["last_pipeline_output"] = pipeline_output
                st.session_state["last_error"] = None
            except Exception as e:
                st.session_state["last_log"] = None
                st.session_state["last_pipeline_output"] = ""
                st.session_state["last_error"] = str(e)

    # Render error
    if st.session_state.get("last_error"):
        st.error(f"Pipeline failed: {st.session_state['last_error']}")

    # Render results
    if st.session_state.get("last_log"):
        st.divider()
        _render_results(
            st.session_state["last_log"],
            st.session_state.get("last_pipeline_output", ""),
        )
    elif not submitted:
        # Show last saved log from disk if nothing has been run yet this session
        if AUDIT_LOG_PATH.exists():
            st.info("Showing last saved audit log. Submit a prompt above to run a new one.")
            try:
                log = json.loads(AUDIT_LOG_PATH.read_text())
                st.divider()
                _render_results(log, "")
            except Exception:
                pass


main()
