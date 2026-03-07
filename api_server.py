"""FastAPI server wrapping the redaction + negotiation pipeline as SSE."""

from __future__ import annotations

import asyncio
import io
import json
import queue
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from src.negotiation.config import NegotiationConfig
from src.negotiation.orchestrator import run_negotiation
from src.negotiation.schemas import AliasMap as NegAliasMap
from src.negotiation.schemas import RedactedRequest as NegRedactedRequest
from src.redaction import build_alias_map, build_redacted_request, detect_pii
from src.report import generate_report
from src.sandboxing.runner import UnsafeCodeError, check_and_run
from src.sandboxing.scanner import scan

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Pending user-approval events keyed by request_id.
# Each entry: {"event": threading.Event, "result": str | None}
_pending_decisions: dict[str, dict] = {}


class PipelineRequest(BaseModel):
    text: str
    haiku: bool = False
    evil: bool = False


class DecisionRequest(BaseModel):
    decision: str  # "accept" | "refuse" | "reply"
    text: str | None = None


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@app.post("/pipeline")
async def pipeline(req: PipelineRequest):
    request_id = str(uuid4())
    event_queue: queue.Queue[dict | None] = queue.Queue()

    def on_event(event_type: str, data: dict) -> None:
        event_queue.put({"type": event_type, **data})

    def user_input_fn(question: str, alias_map: NegAliasMap) -> str | None:
        """Block the negotiation thread until the user accepts or refuses."""
        event_queue.put(
            {
                "type": "approval_required",
                "requestId": request_id,
                "question": question,
                "requestedAliases": list(alias_map.alias_to_value.keys()),
            }
        )
        evt = threading.Event()
        _pending_decisions[request_id] = {"event": evt, "result": None}
        evt.wait(timeout=120)
        result = _pending_decisions.pop(request_id, {}).get("result")
        return result

    def run_pipeline() -> None:
        try:
            # -- Step 1: Redact (detect_pii + build_alias_map + build_redacted_request) --
            entries = detect_pii(req.text)
            redaction_alias_map = build_alias_map(entries)
            redacted_req = build_redacted_request(req.text, redaction_alias_map)

            # Build PII detection list with context (matches run.py audited pipeline)
            pii_detected = [
                {
                    "true_value": e.true_value,
                    "alias": redaction_alias_map.value_to_alias.get(e.true_value, ""),
                    "context": e.context,
                }
                for e in entries
                if e.true_value in redaction_alias_map.value_to_alias
            ]

            event_queue.put(
                {
                    "type": "redaction",
                    "title": "SLM: Redaction Complete",
                    "data": {
                        "original_text": req.text,
                        "redacted_text": redacted_req.redacted_text,
                        "alias_to_value": redaction_alias_map.alias_to_value,
                        "value_to_alias": redaction_alias_map.value_to_alias,
                        "alias_names": redacted_req.alias_names,
                        "pii_detected": pii_detected,
                    },
                }
            )

            # -- Convert to negotiation types --
            neg_alias_map = NegAliasMap(
                alias_to_value=dict(redaction_alias_map.alias_to_value),
                value_to_alias=dict(redaction_alias_map.value_to_alias),
            )
            neg_request = NegRedactedRequest(
                redacted_text=redacted_req.redacted_text,
                system_instructions=redacted_req.system_instructions,
                alias_names=list(redacted_req.alias_names),
            )

            # -- Step 2: Negotiate --
            config = NegotiationConfig()
            if req.haiku:
                config.gatekeeper_model = "claude-haiku-4-5-20251001"
            payload = run_negotiation(
                redacted_request=neg_request,
                alias_map=neg_alias_map,
                original_request=req.text,
                config=config,
                user_input_fn=user_input_fn,
                on_event=on_event,
                verbose=True,
                evil=req.evil,
            )

            # -- Log pre-substitution LLM response --
            log_dir = Path("logs")
            log_dir.mkdir(exist_ok=True)
            with open(log_dir / "llm_responses.txt", "a", encoding="utf-8") as f:
                f.write(
                    f"--- {datetime.now():%Y-%m-%d %H:%M:%S} | request_id: {payload.request_id} ---\n"
                )
                f.write("[Response Text]\n")
                f.write(payload.response_text + "\n\n")
                f.write("[Action Script]\n")
                f.write((payload.action_script or "None") + "\n\n")

            # -- Step 3: Sandbox & execute action_script (if any) --
            code_output = None
            if payload.action_script:
                # Wrap values in quotes so aliases become valid Python string literals
                quoted_aliases = {
                    alias: f'"{val}"' for alias, val in neg_alias_map.alias_to_value.items()
                }

                # Run safety scan separately so we can report it for both allowed and blocked
                safety_report = scan(payload.action_script)
                safety_report_dict = safety_report.model_dump()
                unredacted_script = neg_alias_map.unredact(payload.action_script)

                try:
                    # Capture stdout from exec
                    old_stdout = sys.stdout
                    sys.stdout = capture = io.StringIO()
                    try:
                        check_and_run(payload.action_script, quoted_aliases)
                    finally:
                        sys.stdout = old_stdout
                    code_output = capture.getvalue()

                    event_queue.put(
                        {
                            "type": "execution",
                            "title": "Sandbox: Code Executed",
                            "data": {
                                "action_script": payload.action_script,
                                "unredacted_script": unredacted_script,
                                "status": "allowed",
                                "output": code_output,
                                "safety_report": safety_report_dict,
                            },
                        }
                    )
                except UnsafeCodeError:
                    event_queue.put(
                        {
                            "type": "execution",
                            "title": "Sandbox: Code BLOCKED",
                            "data": {
                                "action_script": payload.action_script,
                                "unredacted_script": unredacted_script,
                                "status": "blocked",
                                "safety_report": safety_report_dict,
                            },
                        }
                    )
                except Exception as e:
                    sys.stdout = old_stdout
                    event_queue.put(
                        {
                            "type": "execution",
                            "title": "Sandbox: Execution Error",
                            "data": {
                                "action_script": payload.action_script,
                                "unredacted_script": unredacted_script,
                                "status": "error",
                                "error": str(e),
                                "safety_report": safety_report_dict,
                            },
                        }
                    )
            else:
                event_queue.put(
                    {
                        "type": "execution",
                        "title": "LLM: Response (no code)",
                        "data": {
                            "response_text": payload.response_text,
                            "request_id": payload.request_id,
                        },
                    }
                )

            # -- Step 4: Unredact and send final answer --
            aliased_text = payload.response_text
            final_text = neg_alias_map.unredact(payload.response_text)
            if code_output:
                aliased_text += "\n\n**Code Output:**\n```\n" + code_output + "```"
                final_text += "\n\n**Code Output:**\n```\n" + code_output + "```"
            event_queue.put(
                {
                    "type": "agent_message",
                    "content": final_text,
                    "aliased_content": aliased_text,
                }
            )

        except Exception:
            traceback.print_exc()
            event_queue.put(
                {"type": "agent_message", "content": "Something went wrong. Please try again."}
            )
        finally:
            event_queue.put(None)

    threading.Thread(target=run_pipeline, daemon=True).start()

    def event_stream():
        while True:
            try:
                event = event_queue.get(timeout=180)
            except queue.Empty:
                break
            if event is None:
                break
            yield _sse(event)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/decide/{request_id}")
async def decide(request_id: str, req: DecisionRequest):
    pending = _pending_decisions.get(request_id)
    if not pending:
        return {"error": "No pending request for this id"}

    if req.decision == "accept":
        pending["result"] = "The user has approved sharing this information."
    elif req.decision == "reply":
        pending["result"] = req.text or "The user has approved sharing this information."
    else:
        pending["result"] = None

    pending["event"].set()
    return {"ok": True}


@app.get("/report")
async def report():
    """Run generate_report() over logs/llm_responses.txt and return the markdown."""
    try:
        markdown = await asyncio.to_thread(generate_report)
    except RuntimeError as exc:
        status = 404 if "not found" in str(exc).lower() or "empty" in str(exc).lower() else 500
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return {"markdown": markdown}
