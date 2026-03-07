"""Integration tests: redaction -> negotiation -> sandboxing pipeline.

All external APIs (HuggingFace, Anthropic, Gemini) are mocked.
Tests verify that PII flows correctly through all three stages and
never leaks to the remote LLM or safety scanner.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.negotiation.orchestrator import run_negotiation
from src.negotiation.schemas import (
    AliasMap,
    ExecutionPayload,
    LLMInfoRequest,
    LLMRespondResult,
    NegotiationDecision,
    RedactedRequest,
)
from src.redaction.aliases import build_alias_map
from src.redaction.redact import build_redacted_request
from src.redaction.schemas import AliasMap as RedactionAliasMap
from src.redaction.schemas import PIIEntry
from src.sandboxing.runner import UnsafeCodeError, check_and_run
from src.sandboxing.scanner import SafetyReport

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ALLOW_REPORT = SafetyReport(
    is_safe=True,
    risk_level="low",
    issues=[],
    summary="Safe.",
    recommendation="allow",
    language="python",
)

BLOCK_REPORT = SafetyReport(
    is_safe=False,
    risk_level="critical",
    issues=[{"severity": "critical", "description": "exfiltration"}],
    summary="Blocked.",
    recommendation="block",
    language="python",
)


def _make_tool_use_block(name: str, input_: dict, tool_id: str = "toolu_test") -> SimpleNamespace:
    block = SimpleNamespace(type="tool_use", id=tool_id, name=name, input=input_)
    block.model_dump = lambda: {"type": "tool_use", "id": tool_id, "name": name, "input": input_}
    return block


def _make_respond(text: str, script: str | None = None):
    result = LLMRespondResult(response_text=text, action_script=script)
    block = _make_tool_use_block("respond", {"response_text": text, "action_script": script})
    raw = SimpleNamespace(content=[block])
    return result, raw


def _make_info_request(question: str, reasoning: str = "need it"):
    result = LLMInfoRequest(question=question, reasoning=reasoning, aliases_referenced=[])
    block = _make_tool_use_block(
        "ask_for_info", {"question": question, "reasoning": reasoning, "aliases_referenced": []}
    )
    raw = SimpleNamespace(content=[block])
    return result, raw


def _pii_entries(pairs: list[tuple[str, str]]) -> list[PIIEntry]:
    return [PIIEntry(true_value=val, context={"object": ctx}) for val, ctx in pairs]


def _redaction_to_negotiation_alias_map(
    redaction_map: RedactionAliasMap, *, quote_values: bool = False
) -> AliasMap:
    m = AliasMap()
    for alias, value in redaction_map.alias_to_value.items():
        stored = f'"{value}"' if quote_values else value
        m.add_mapping(alias, stored)
    return m


def _mock_config(config):
    config.max_rounds = 3
    config.anthropic_api_key = "sk-test"
    config.huggingface_api_key = "hf-test"
    config.huggingface_base_url = "https://router.huggingface.co/v1"
    config.remote_model = "claude-sonnet-4-20250514"
    config.gatekeeper_model = "Qwen/Qwen2.5-7B-Instruct"


# ---------------------------------------------------------------------------
# Stage 1: Redaction produces valid input for Negotiation
# ---------------------------------------------------------------------------


class TestRedactionToNegotiation:
    def test_alias_map_converts_between_modules(self) -> None:
        entries = _pii_entries([("John Doe", "my lawyer"), ("3pm tomorrow", "meeting time")])
        redaction_map = build_alias_map(entries)
        neg_map = _redaction_to_negotiation_alias_map(redaction_map)

        assert len(neg_map.alias_to_value) == 2
        assert "John Doe" in neg_map.value_to_alias
        assert "3pm tomorrow" in neg_map.value_to_alias

    def test_redacted_text_has_no_pii(self) -> None:
        prompt = "Schedule a meeting with John Doe at 3pm tomorrow."
        entries = _pii_entries([("John Doe", "my lawyer"), ("3pm tomorrow", "meeting time")])
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        assert "John Doe" not in redacted.redacted_text
        assert "3pm tomorrow" not in redacted.redacted_text
        assert len(redacted.alias_names) == 2

    def test_redacted_request_usable_as_negotiation_input(self) -> None:
        prompt = "Email john.doe@firm.com about the case."
        entries = _pii_entries([("john.doe@firm.com", "contact email")])
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        neg_request = RedactedRequest(
            redacted_text=redacted.redacted_text,
            system_instructions=redacted.system_instructions,
            alias_names=redacted.alias_names,
        )
        assert "john.doe@firm.com" not in neg_request.redacted_text
        assert len(neg_request.alias_names) == 1


# ---------------------------------------------------------------------------
# Stage 2: Negotiation -> Sandboxing handoff
# ---------------------------------------------------------------------------


class TestNegotiationToSandboxing:
    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_action_script_flows_to_sandboxing(
        self, mock_config_cls, mock_remote_cls, mock_gk_cls
    ) -> None:
        _mock_config(mock_config_cls.return_value)

        script = "result = 'Hello, ' + person_lawyer_1 + '!'"
        result, raw = _make_respond("Here's your greeting.", script=script)
        mock_remote_cls.return_value.send.return_value = (result, raw)

        alias_map = AliasMap()
        alias_map.add_mapping("person_lawyer_1", '"John Doe"')

        request = RedactedRequest(
            redacted_text="Greet person_lawyer_1.",
            system_instructions="Use aliases.",
            alias_names=["person_lawyer_1"],
        )

        payload = run_negotiation(
            redacted_request=request,
            alias_map=alias_map,
            original_request="Greet John Doe.",
        )

        assert payload.action_script == script

        with (
            patch("src.sandboxing.runner.scan") as mock_scan,
            patch("src.sandboxing.runner.print_report"),
        ):
            mock_scan.return_value = ALLOW_REPORT
            run_result = check_and_run(payload.action_script, payload.alias_map.alias_to_value)

        assert run_result == "Hello, John Doe!"

        scanned = mock_scan.call_args[0][0]
        assert "person_lawyer_1" in scanned
        assert "John Doe" not in scanned

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_unredact_response_text(self, mock_config_cls, mock_remote_cls, mock_gk_cls) -> None:
        _mock_config(mock_config_cls.return_value)

        result, raw = _make_respond("Meeting with person_lawyer_1 at time_meeting_1 confirmed.")
        mock_remote_cls.return_value.send.return_value = (result, raw)

        alias_map = AliasMap()
        alias_map.add_mapping("person_lawyer_1", "John Doe")
        alias_map.add_mapping("time_meeting_1", "3pm tomorrow")

        request = RedactedRequest(
            redacted_text="Schedule meeting with person_lawyer_1 at time_meeting_1.",
            system_instructions="Use aliases.",
            alias_names=["person_lawyer_1", "time_meeting_1"],
        )

        payload = run_negotiation(
            redacted_request=request,
            alias_map=alias_map,
            original_request="Schedule meeting with John Doe at 3pm tomorrow.",
        )

        unredacted = payload.alias_map.unredact(payload.response_text)
        assert "John Doe" in unredacted
        assert "3pm tomorrow" in unredacted
        assert "person_lawyer_1" not in unredacted

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_blocked_script_raises(self, mock_config_cls, mock_remote_cls, mock_gk_cls) -> None:
        _mock_config(mock_config_cls.return_value)

        dangerous_script = "raise RuntimeError('this should not run')"
        result, raw = _make_respond("Done.", script=dangerous_script)
        mock_remote_cls.return_value.send.return_value = (result, raw)

        alias_map = AliasMap()
        alias_map.add_mapping("person_1", "Alice")

        request = RedactedRequest(
            redacted_text="Do the thing for person_1.",
            system_instructions="Use aliases.",
            alias_names=["person_1"],
        )

        payload = run_negotiation(
            redacted_request=request,
            alias_map=alias_map,
            original_request="Do the thing for Alice.",
        )

        with (
            patch("src.sandboxing.runner.scan") as mock_scan,
            patch("src.sandboxing.runner.print_report"),
        ):
            mock_scan.return_value = BLOCK_REPORT
            with pytest.raises(UnsafeCodeError):
                check_and_run(payload.action_script, payload.alias_map.alias_to_value)


# ---------------------------------------------------------------------------
# Full pipeline: Redaction -> Negotiation -> Sandboxing
# ---------------------------------------------------------------------------


class TestFullPipeline:
    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_full_pipeline_text_response(
        self, mock_config_cls, mock_remote_cls, mock_gk_cls
    ) -> None:
        _mock_config(mock_config_cls.return_value)

        prompt = "Book a flight for Jane Smith on March 15th to Paris."
        entries = _pii_entries(
            [
                ("Jane Smith", "traveler name"),
                ("March 15th", "departure date"),
                ("Paris", "destination"),
            ]
        )
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        assert "Jane Smith" not in redacted.redacted_text
        assert "March 15th" not in redacted.redacted_text
        assert "Paris" not in redacted.redacted_text

        neg_alias_map = _redaction_to_negotiation_alias_map(redaction_map)

        aliases_in_response = list(neg_alias_map.alias_to_value.keys())
        response_text = (
            f"I've found flights for {aliases_in_response[0]} "
            f"on {aliases_in_response[1]} to {aliases_in_response[2]}."
        )

        result, raw = _make_respond(response_text)
        mock_remote_cls.return_value.send.return_value = (result, raw)

        neg_request = RedactedRequest(
            redacted_text=redacted.redacted_text,
            system_instructions=redacted.system_instructions,
            alias_names=redacted.alias_names,
        )

        payload = run_negotiation(
            redacted_request=neg_request,
            alias_map=neg_alias_map,
            original_request=prompt,
        )

        pii_values = ["Jane Smith", "March 15th", "Paris"]
        for call in mock_remote_cls.return_value.send.call_args_list:
            system_prompt = call[0][0]
            messages_str = str(call[0][1])
            for val in pii_values:
                assert val not in system_prompt, f"PII '{val}' leaked in system prompt"
                assert val not in messages_str, f"PII '{val}' leaked in messages"

        final_text = payload.alias_map.unredact(payload.response_text)
        assert "Jane Smith" in final_text
        assert "March 15th" in final_text
        assert "Paris" in final_text

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_full_pipeline_with_code_execution(
        self, mock_config_cls, mock_remote_cls, mock_gk_cls
    ) -> None:
        _mock_config(mock_config_cls.return_value)

        prompt = "Generate a greeting for Bob Robertson."
        entries = _pii_entries([("Bob Robertson", "client name")])
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        alias_name = redacted.alias_names[0]

        neg_alias_map = _redaction_to_negotiation_alias_map(redaction_map, quote_values=True)
        script = f"result = 'Hello, ' + {alias_name} + '! Welcome.'"

        result, raw = _make_respond(f"Generated greeting for {alias_name}.", script=script)
        mock_remote_cls.return_value.send.return_value = (result, raw)

        neg_request = RedactedRequest(
            redacted_text=redacted.redacted_text,
            system_instructions=redacted.system_instructions,
            alias_names=redacted.alias_names,
        )

        payload = run_negotiation(
            redacted_request=neg_request,
            alias_map=neg_alias_map,
            original_request=prompt,
        )

        with (
            patch("src.sandboxing.runner.scan") as mock_scan,
            patch("src.sandboxing.runner.print_report"),
        ):
            mock_scan.return_value = ALLOW_REPORT

            run_result = check_and_run(payload.action_script, payload.alias_map.alias_to_value)
            sent_code = mock_scan.call_args[0][0]
            assert "Bob Robertson" not in sent_code
            assert alias_name in sent_code

        assert run_result == "Hello, Bob Robertson! Welcome."

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_full_pipeline_with_negotiation_round(
        self, mock_config_cls, mock_remote_cls, mock_gk_cls
    ) -> None:
        _mock_config(mock_config_cls.return_value)

        prompt = "Email sarah@example.com about the project deadline on April 1st."
        entries = _pii_entries(
            [
                ("sarah@example.com", "recipient email"),
                ("April 1st", "deadline date"),
            ]
        )
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        neg_alias_map = _redaction_to_negotiation_alias_map(redaction_map)

        info_result, info_raw = _make_info_request("What is the project name?")
        aliases = list(neg_alias_map.alias_to_value.keys())
        respond_result, respond_raw = _make_respond(
            f"Email drafted to {aliases[0]} about deadline {aliases[1]}.",
            script=f"result = 'Email to ' + {aliases[0]}",
        )

        mock_remote_cls.return_value.send.side_effect = [
            (info_result, info_raw),
            (respond_result, respond_raw),
        ]

        mock_gk_cls.return_value.evaluate.return_value = NegotiationDecision(
            request_id="test-id",
            llm_question="What is the project name?",
            decision="accept",
            answer="The project is called Phoenix.",
        )

        neg_request = RedactedRequest(
            redacted_text=redacted.redacted_text,
            system_instructions=redacted.system_instructions,
            alias_names=redacted.alias_names,
        )

        payload = run_negotiation(
            redacted_request=neg_request,
            alias_map=neg_alias_map,
            original_request=prompt,
        )

        # Gatekeeper answer is passed through as tool result text
        tool_result_msgs = [
            m
            for m in payload.negotiation_log
            if isinstance(m.get("content"), list)
            and any(b.get("type") == "tool_result" for b in m["content"])
        ]
        assert len(tool_result_msgs) == 1
        assert "Phoenix" in tool_result_msgs[0]["content"][0]["content"]

        # Real PII never leaks to remote LLM
        pii_values = ["sarah@example.com", "April 1st"]
        for call in mock_remote_cls.return_value.send.call_args_list:
            messages_str = str(call[0][1])
            for val in pii_values:
                assert val not in messages_str, f"PII '{val}' leaked to remote LLM"

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_full_pipeline_no_pii_passthrough(
        self, mock_config_cls, mock_remote_cls, mock_gk_cls
    ) -> None:
        _mock_config(mock_config_cls.return_value)

        prompt = "What is the weather today?"
        entries: list[PIIEntry] = []
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        assert redacted.redacted_text == prompt
        assert redacted.alias_names == []

        neg_alias_map = _redaction_to_negotiation_alias_map(redaction_map)
        result, raw = _make_respond("It's sunny today!")
        mock_remote_cls.return_value.send.return_value = (result, raw)

        neg_request = RedactedRequest(
            redacted_text=redacted.redacted_text,
            system_instructions=redacted.system_instructions,
            alias_names=redacted.alias_names,
        )

        payload = run_negotiation(
            redacted_request=neg_request,
            alias_map=neg_alias_map,
            original_request=prompt,
        )

        assert payload.response_text == "It's sunny today!"
        assert payload.alias_map.unredact(payload.response_text) == "It's sunny today!"

    @patch("src.negotiation.orchestrator.GatekeeperClient")
    @patch("src.negotiation.orchestrator.RemoteLLMClient")
    @patch("src.negotiation.orchestrator.NegotiationConfig")
    def test_full_pipeline_multiple_pii_types(
        self, mock_config_cls, mock_remote_cls, mock_gk_cls
    ) -> None:
        _mock_config(mock_config_cls.return_value)

        prompt = (
            "Send a package to Alice Chen at 42 Oak Street, then email "
            "alice.chen@example.com and call 555-867-5309 to confirm."
        )
        entries = _pii_entries(
            [
                ("Alice Chen", "recipient name"),
                ("42 Oak Street", "delivery address"),
                ("alice.chen@example.com", "contact email"),
                ("555-867-5309", "phone number"),
            ]
        )
        redaction_map = build_alias_map(entries)
        redacted = build_redacted_request(prompt, redaction_map)

        pii_values = ["Alice Chen", "42 Oak Street", "alice.chen@example.com", "555-867-5309"]
        for val in pii_values:
            assert val not in redacted.redacted_text

        assert len(redacted.alias_names) == 4

        neg_alias_map = _redaction_to_negotiation_alias_map(redaction_map)
        result, raw = _make_respond("All tasks completed with the aliases.")
        mock_remote_cls.return_value.send.return_value = (result, raw)

        neg_request = RedactedRequest(
            redacted_text=redacted.redacted_text,
            system_instructions=redacted.system_instructions,
            alias_names=redacted.alias_names,
        )

        payload = run_negotiation(
            redacted_request=neg_request,
            alias_map=neg_alias_map,
            original_request=prompt,
        )

        assert isinstance(payload, ExecutionPayload)
        assert payload.response_text == "All tasks completed with the aliases."


# ---------------------------------------------------------------------------
# Safety invariants (cross-cutting)
# ---------------------------------------------------------------------------


class TestSafetyInvariants:
    def test_scanner_receives_aliased_not_real_code(self) -> None:
        code = "result = person_lawyer_1 + ' lives at ' + address_home_1"
        aliases = {"person_lawyer_1": '"John Doe"', "address_home_1": '"123 Secret St"'}

        with (
            patch("src.sandboxing.runner.scan") as mock_scan,
            patch("src.sandboxing.runner.print_report"),
        ):
            mock_scan.return_value = ALLOW_REPORT
            check_and_run(code, aliases)

        scanned_code = mock_scan.call_args[0][0]
        assert "person_lawyer_1" in scanned_code
        assert "address_home_1" in scanned_code
        assert "John Doe" not in scanned_code
        assert "123 Secret St" not in scanned_code

    def test_alias_substitution_after_scan_before_run(self) -> None:
        code = "result = person_1 + ' ' + person_1"
        aliases = {"person_1": '"Alice"'}

        with (
            patch("src.sandboxing.runner.scan") as mock_scan,
            patch("src.sandboxing.runner.print_report"),
        ):
            mock_scan.return_value = ALLOW_REPORT
            result = check_and_run(code, aliases)

        assert result == "Alice Alice"

    def test_redaction_module_has_no_networking_imports(self) -> None:
        for mod_name in [
            "src.redaction.aliases",
            "src.redaction.redact",
            "src.redaction.schemas",
        ]:
            mod = importlib.import_module(mod_name)
            source = Path(mod.__file__).read_text()
            assert "anthropic" not in source, f"{mod_name} imports anthropic"
            assert "openai" not in source, f"{mod_name} imports openai"
            assert "requests" not in source, f"{mod_name} imports requests"
            assert "httpx" not in source, f"{mod_name} imports httpx"
