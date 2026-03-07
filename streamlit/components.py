"""Rendering components for the Cloak audit dashboard."""

from __future__ import annotations

import streamlit as st


def _decision_badge(decision: str) -> str:
    css_class = f"badge-{decision.replace('defer_to_user', 'defer')}"
    label = decision.replace("_", " ").title()
    return f'<span class="badge {css_class}">{label}</span>'


def _safety_badge(recommendation: str) -> str:
    css_class = f"badge-{recommendation}"
    return f'<span class="badge {css_class}">{recommendation.upper()}</span>'


def render_redaction_stage(redaction: dict) -> None:
    st.subheader("Redaction")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Original Prompt**")
        st.code(redaction["original_prompt"], language=None)
    with col2:
        st.markdown("**Redacted Prompt** (sent to LLM)")
        st.code(redaction["redacted_prompt"], language=None)

    pii = redaction.get("pii_detected", [])
    if pii:
        st.markdown("**PII Detected**")
        rows = ""
        for item in pii:
            ctx = ", ".join(f"{k}: {v}" for k, v in item.get("context", {}).items())
            rows += f"<tr><td><code>{item['true_value']}</code></td><td><code>{item['alias']}</code></td><td>{ctx}</td></tr>"
        st.markdown(
            f'<table class="pii-table"><tr><th>True Value</th><th>Alias</th><th>Context</th></tr>{rows}</table>',
            unsafe_allow_html=True,
        )
    else:
        st.info("No PII detected in the prompt.")


def render_negotiation_stage(negotiation: dict) -> None:
    st.subheader("Negotiation")

    rounds = negotiation.get("rounds", [])
    if rounds:
        for r in rounds:
            with st.expander(
                f"Round {r['round_number']}: {_decision_badge(r['gatekeeper_decision'])}",
                expanded=False,
            ):
                st.markdown(f"**LLM Question:** {r['llm_question']}")
                st.markdown(f"**LLM Reasoning:** {r['llm_reasoning']}")
                st.markdown(
                    f"**Gatekeeper Decision:** {_decision_badge(r['gatekeeper_decision'])}",
                    unsafe_allow_html=True,
                )
                if r.get("gatekeeper_reasoning"):
                    st.markdown(f"**Gatekeeper Reasoning:** {r['gatekeeper_reasoning']}")
                if r.get("new_aliases"):
                    st.markdown(f"**New Aliases:** {', '.join(r['new_aliases'])}")
                st.markdown(f"**Tool Result:** {r['tool_result_text']}")
    else:
        st.info("LLM responded directly with no info requests.")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**LLM Response (aliased)**")
        st.code(negotiation.get("llm_response_text", ""), language=None)
    with col2:
        st.markdown("**Unredacted Response**")
        # Comes from sandbox stage — caller passes it
        if "unredacted_response" in st.session_state:
            st.code(st.session_state["unredacted_response"], language=None)


def render_sandbox_stage(sandbox: dict, negotiation: dict) -> None:
    report = sandbox.get("safety_report")
    if report is None and not sandbox.get("unredacted_script"):
        st.subheader("Sandbox")
        st.info("No action script — text-only response. No safety scan needed.")
        return

    st.subheader("Safety Scan")

    if report:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown(
                f"**Verdict:** {_safety_badge(report.get('recommendation', 'unknown'))}",
                unsafe_allow_html=True,
            )
        with col2:
            st.metric("Risk Level", report.get("risk_level", "unknown").upper())
        with col3:
            st.metric("Code Executed", "Yes" if sandbox.get("code_executed") else "No")

        st.markdown(f"**Summary:** {report.get('summary', '')}")

        issues = report.get("issues", [])
        if issues:
            st.markdown("**Issues:**")
            for issue in issues:
                st.markdown(f"- **[{issue['severity'].upper()}]** {issue['description']}")

    action_script = negotiation.get("action_script")
    unredacted_script = sandbox.get("unredacted_script")
    if action_script or unredacted_script:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Action Script (aliased)**")
            st.code(action_script or "", language="python")
        with col2:
            st.markdown("**Action Script (unredacted)**")
            st.code(unredacted_script or "", language="python")


def render_privacy_guarantee(redaction: dict, negotiation: dict) -> None:
    st.subheader("Privacy Guarantee")

    col1, col2 = st.columns(2)

    with col1:
        alias_names = list(redaction.get("alias_map_snapshot", {}).keys())
        saw_items = [redaction.get("redacted_prompt", "")]
        if alias_names:
            saw_items.append("Alias names: " + ", ".join(alias_names))

        st.markdown('<div class="privacy-saw">', unsafe_allow_html=True)
        st.markdown("**The LLM only saw:**")
        for item in saw_items:
            st.code(item, language=None)
        st.markdown("</div>", unsafe_allow_html=True)

    with col2:
        real_values = list(redaction.get("alias_map_snapshot", {}).values())

        st.markdown('<div class="privacy-never">', unsafe_allow_html=True)
        st.markdown("**It never saw:**")
        if real_values:
            for val in real_values:
                st.code(val, language=None)
        else:
            st.write("(no PII was detected)")
        st.markdown("</div>", unsafe_allow_html=True)
