"""Tests for the negotiation component. All mocked — no real API calls."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src.negotiation.orchestrator import (
    _build_system_prompt,
    _generate_alias,
    _next_alias_index,
    _summarize_messages,
    run_negotiation,
)
from src.negotiation.schemas import (
    AliasMap,
    ExecutionPayload,
    LLMInfoRequest,
    LLMRespondResult,
    NegotiationDecision,
    RedactedRequest,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def alias_map() -> AliasMap:
    m = AliasMap()
    m.add_mapping("person_lawyer_1", "John Doe")
    m.add_mapping("time_of_meeting_1", "3pm tomorrow")
    return m


@pytest.fixture()
def redacted_request() -> RedactedRequest:
    return RedactedRequest(
        redacted_text="Schedule a meeting with person_lawyer_1 at time_of_meeting_1.",
        system_instructions="Use aliases verbatim.",
        alias_names=["person_lawyer_1", "time_of_meeting_1"],
    )


def _make_tool_use_block(
    name: str, input_: dict, tool_id: str = "toolu_test123"
) -> SimpleNamespace:
    """Fake Anthropic ToolUseBlock."""
    block = SimpleNamespace(type="tool_use", id=tool_id, name=name, input=input_)
    block.model_dump = lambda: {
        "type": "tool_use",
        "id": tool_id,
        "name": name,
        "input": input_,
    }
    return block


def _make_respond_response(
    text: str, script: str | None = None
) -> tuple[LLMRespondResult, SimpleNamespace]:
    result = LLMRespondResult(response_text=text, action_script=script)
    block = _make_tool_use_block(
        "respond", {"response_text": text, "action_script": script}
    )
    raw = SimpleNamespace(content=[block])
    return result, raw


def _make_info_request_response(
    question: str, reasoning: str = "need it", aliases: list[str] | None = None
) -> tuple[LLMInfoRequest, SimpleNamespace]:
    aliases = aliases or []
    result = LLMInfoRequest(
        question=question, reasoning=reasoning, aliases_referenced=aliases
    )
    block = _make_tool_use_block(
        "ask_for_info",
        {"question": question, "reasoning": reasoning, "aliases_referenced": aliases},
    )
    raw = SimpleNamespace(content=[block])
    return result, raw


# ---------------------------------------------------------------------------
# Unit tests: AliasMap
# ---------------------------------------------------------------------------


class TestAliasMap:
    def test_add_mapping(self) -> None:
        m = AliasMap()
        m.add_mapping("alias_1", "real_value")
        assert m.alias_to_value["alias_1"] == "real_value"
        assert m.value_to_alias["real_value"] == "alias_1"

    def test_redact(self, alias_map: AliasMap) -> None:
        text = "Meeting with John Doe at 3pm tomorrow."
        result = alias_map.redact(text)
        assert "John Doe" not in result
        assert "person_lawyer_1" in result
        assert "time_of_meeting_1" in result

    def test_unredact(self, alias_map: AliasMap) -> None:
        text = "Meeting with person_lawyer_1 at time_of_meeting_1."
        result = alias_map.unredact(text)
        assert "John Doe" in result
        assert "3pm tomorrow" in result

    def test_redact_longest_first(self) -> None:
        """Longer values should be replaced before shorter ones to avoid partial matches."""
        m = AliasMap()
        m.add_mapping("city_1", "New York")
        m.add_mapping("state_1", "New York City")
        result = m.redact("I live in New York City")
        assert "state_1" in result


# ---------------------------------------------------------------------------
# Unit tests: helper functions
# ---------------------------------------------------------------------------


class TestHelpers:
    def test_build_system_prompt(self, redacted_request: RedactedRequest) -> None:
        prompt = _build_system_prompt(redacted_request)
        assert "person_lawyer_1" in prompt
        assert "time_of_meeting_1" in prompt
        assert "Use aliases verbatim." in prompt

    def test_next_alias_index_empty(self) -> None:
        assert _next_alias_index(AliasMap()) == 1

    def test_next_alias_index(self, alias_map: AliasMap) -> None:
        assert _next_alias_index(alias_map) == 2

    def test_generate_alias(self, alias_map: AliasMap) -> None:
        alias = _generate_alias(alias_map)
        assert alias == "info_2"

    def test_generate_alias_collision(self) -> None:
        m = AliasMap()
        m.add_mapping("info_1", "x")
        alias = _generate_alias(m)
        assert alias == "info_2"

    def test_summarize_string_content(self) -> None:
        msgs = [{"role": "user", "content": "hello world"}]
        result = _summarize_messages(msgs)
        assert "user: hello world" in result

    def test_summarize_tool_use(self) -> None:
        msgs = [
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "t1",
                        "name": "respond",
                        "input": {"response_text": "done"},
                    }
                ],
            }
        ]
        result = _summarize_messages(msgs)
        assert "[tool_use:respond]" in result

    def test_summarize_tool_result(self) -> None:
        msgs = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t1",
                        "content": "info provided",
                    }
                ],
            }
        ]
        result = _summarize_messages(msgs)
        assert "[tool_result]" in result
        assert "info provided" in result

    def test_summarize_text_block(self) -> None:
        msgs = [
            {
                "role": "assistant",
                "content": [{"type": "text", "text": "thinking about it"}],
            }
        ]
        result = _summarize_messages(msgs)
        assert "thinking about it" in result

    def test_summarize_truncates_to_last_6(self) -> None:
        msgs = [{"role": "user", "content": f"msg {i}"} for i in range(10)]
        result = _summarize_messages(msgs)
        lines = result.strip().split("\n")
        assert len(lines) == 6


# ---------------------------------------------------------------------------
# Integration tests: run_negotiation (mocked clients)
# ---------------------------------------------------------------------------

MOCK_CONFIG_ENV = {
    "ANTHROPIC_API_KEY": "sk-test",
    "HUGGINGFACE_API_KEY": "hf-test",
}


class TestRunNegotiation:
    """All tests mock RemoteLLMClient and GatekeeperClient."""

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_immediate_respond(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """LLM responds on the first call — no gatekeeper needed."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        result, raw = _make_respond_response("I'll schedule the meeting.")
        mock_remote_cls.return_value.send.return_value = (result, raw)

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting with John Doe at 3pm tomorrow.",
        )

        assert isinstance(payload, ExecutionPayload)
        assert payload.response_text == "I'll schedule the meeting."
        assert payload.alias_map is alias_map
        mock_gk_cls.return_value.evaluate.assert_not_called()

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_info_request_accepted(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """LLM asks for info, gatekeeper accepts, LLM responds on round 2."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info_result, info_raw = _make_info_request_response("What location?")
        respond_result, respond_raw = _make_respond_response("Meeting scheduled.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What location?",
            decision="accept",
            new_aliases={"location_office_1": "123 Main St"},
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting with John Doe.",
        )

        assert payload.response_text == "Meeting scheduled."
        assert "location_office_1" in alias_map.alias_to_value
        assert alias_map.alias_to_value["location_office_1"] == "123 Main St"

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_info_request_refused(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """LLM asks for info, gatekeeper refuses, LLM responds anyway."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info_result, info_raw = _make_info_request_response("What's their SSN?")
        respond_result, respond_raw = _make_respond_response("Done without SSN.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What's their SSN?",
            decision="refuse",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting.",
        )

        assert payload.response_text == "Done without SSN."
        # No new aliases should have been added
        assert len(alias_map.alias_to_value) == 2

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_defer_to_user_provides_info(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """Gatekeeper defers, user provides info, alias created."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info_result, info_raw = _make_info_request_response("What city?")
        respond_result, respond_raw = _make_respond_response("Got it.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What city?",
            decision="defer_to_user",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting.",
            user_input_fn=lambda q, am: "San Francisco",
        )

        assert payload.response_text == "Got it."
        # User's input passes through directly — no new aliases
        assert len(alias_map.alias_to_value) == 2

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_defer_to_user_refuses(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """Gatekeeper defers, user types 'refuse'."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info_result, info_raw = _make_info_request_response("What city?")
        respond_result, respond_raw = _make_respond_response("OK, no city.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What city?",
            decision="defer_to_user",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting.",
            user_input_fn=lambda q, am: None,
        )

        assert payload.response_text == "OK, no city."
        assert len(alias_map.alias_to_value) == 2  # no new aliases

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_defer_no_user_fn(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """Gatekeeper defers but no user_input_fn — treated as refuse."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info_result, info_raw = _make_info_request_response("What city?")
        respond_result, respond_raw = _make_respond_response("Fine.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What city?",
            decision="defer_to_user",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting.",
            user_input_fn=None,
        )

        assert payload.response_text == "Fine."

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_defer_non_pii_passthrough(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """Non-PII user responses pass through directly, not aliased."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://router.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-20250514"
        config.gatekeeper_model = "Qwen/Qwen2.5-72B-Instruct"

        info_result, info_raw = _make_info_request_response("What should the email say?")
        respond_result, respond_raw = _make_respond_response("Email drafted.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What should the email say?",
            decision="defer_to_user",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Send an email.",
            user_input_fn=lambda q, am: "they should both say hi",
        )

        assert payload.response_text == "Email drafted."
        # Non-PII: no new aliases added
        assert len(alias_map.alias_to_value) == 2
        # The non-PII text should appear verbatim in the messages (not aliased)
        all_messages_str = str(mock_remote_cls.return_value.send.call_args_list)
        assert "they should both say hi" in all_messages_str
        # And it should NOT appear as an alias key
        assert "they should both say hi" not in alias_map.value_to_alias

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_max_rounds_nudge_responds(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """LLM keeps asking; after max_rounds, nudge gets a respond."""
        config = mock_config_cls.return_value
        config.max_rounds = 2
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info1, raw1 = _make_info_request_response("Q1?")
        info2, raw2 = _make_info_request_response("Q2?")
        respond_result, respond_raw = _make_respond_response("Forced response.")

        mock_remote_cls.return_value.send.side_effect = [
            (info1, raw1),
            (info2, raw2),
            (respond_result, respond_raw),  # nudge
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="Q",
            decision="refuse",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting.",
        )

        assert payload.response_text == "Forced response."
        # Nudge message should contain text block with nudge
        nudge_call = mock_remote_cls.return_value.send.call_args_list[2]
        nudge_msgs = nudge_call[0][1]
        last_msg = nudge_msgs[-1]
        # Should have tool_result + text nudge in same message
        assert last_msg["role"] == "user"
        content_types = [b["type"] for b in last_msg["content"]]
        assert "tool_result" in content_types
        assert "text" in content_types

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_max_rounds_failure(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """LLM never responds — even after nudge. Returns failure payload."""
        config = mock_config_cls.return_value
        config.max_rounds = 1
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info1, raw1 = _make_info_request_response("Q?")
        info2, raw2 = _make_info_request_response("Still Q?")

        mock_remote_cls.return_value.send.side_effect = [
            (info1, raw1),
            (info2, raw2),  # nudge still asks
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="Q?",
            decision="refuse",
        )

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Schedule a meeting.",
        )

        assert "[CLOAK] Negotiation failed" in payload.response_text
        assert payload.action_script is None

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_real_values_never_in_messages(
        self,
        mock_config_cls: MagicMock,
        mock_remote_cls: MagicMock,
        mock_gk_cls: MagicMock,
        redacted_request: RedactedRequest,
        alias_map: AliasMap,
    ) -> None:
        """Core safety invariant: real PII values never appear in messages sent to remote LLM."""
        config = mock_config_cls.return_value
        config.max_rounds = 3
        config.anthropic_api_key = "sk-test"
        config.huggingface_api_key = "hf-test"
        config.huggingface_base_url = "https://api-inference.huggingface.co/v1"
        config.remote_model = "claude-sonnet-4-6-20250514"
        config.gatekeeper_model = "kimi-k2"

        info_result, info_raw = _make_info_request_response("Where?")
        respond_result, respond_raw = _make_respond_response("Done.")

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="Where?",
            decision="accept",
            new_aliases={"location_1": "456 Secret Ave"},
        )

        run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request="Meet at 456 Secret Ave.",
        )

        # Check every message sent to the remote LLM
        real_values = ["John Doe", "3pm tomorrow", "456 Secret Ave"]
        for call in mock_remote_cls.return_value.send.call_args_list:
            messages = call[0][1]
            messages_str = str(messages)
            for val in real_values:
                assert val not in messages_str, (
                    f"Real value '{val}' leaked to remote LLM in: {messages_str}"
                )
