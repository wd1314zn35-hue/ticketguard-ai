"""OTLP/HTTP JSON and a separate, human-readable step receipt.

DEFAULT IS LOCAL. Only observe_from_env may select a network sink. The verifier
never calls that entry point. No SDK autoinstrumentation or raw span payloads.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import secrets
import time
from dataclasses import asdict, dataclass
from typing import Callable

from .triage_router import (DRAFTS, HUMAN, PRIORITIES, QUEUES, THRESHOLD,
                            Decision, Facts, decide, intake)

PROJECT = "TicketGuard-AI"
HOST = "api.futureagi.com"
PATH = "/tracer/v1/traces"
STEPS = ("shield.intake", "policy.check", "triage.route", "draft.prepare", "eval.assert")
EPOCH = 1798588800000000000  # 2026-12-30T00:00:00Z, replay only


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def jsonl(records) -> bytes:
    return b"".join(canonical(row) + b"\n" for row in records)


@dataclass(frozen=True, slots=True)
class Target:
    queue: str
    priority: str
    block: bool

    def __post_init__(self):
        if (self.queue not in (*QUEUES, HUMAN) or self.priority not in PRIORITIES
                or type(self.block) is not bool):
            raise ValueError("Invalid evaluation target")


def _assertions(facts: Facts, decision: Decision, result: dict) -> dict[str, bool]:
    # Fail closed before serialization. No user-supplied dict can set a guard to true.
    checks = (
        Facts.load(json.loads(canonical(asdict(facts)))) == facts,
        decision.blocked == bool(facts.risks) and (not facts.risks or decision.queue == HUMAN),
        decision.queue in (*QUEUES, HUMAN) and decision.priority in PRIORITIES
        and (decision.queue == HUMAN or decision.confidence >= THRESHOLD)
        and (decision.queue == HUMAN) == (decision.reason != "ROUTED"),
        result.get("draft") == DRAFTS[decision.queue] and result.get("actions") == []
        and result.get("canSubmit") is False,
        result == decide(facts).record(),
    )
    if not all(checks):
        raise ValueError("Guard failed. Nothing exported.")
    return dict(zip(STEPS, checks, strict=True))


def _receipt(index: int, facts: Facts, decision: Decision, result: dict,
             target: Target | None = None) -> dict:
    if type(index) is not int or not 1 <= index <= 1_000_000:
        raise ValueError("Ordinal out of range")
    guards = _assertions(facts, decision, result)
    grades = {}
    if target is not None:
        grades = {"queue": decision.queue == target.queue,
                  "priority": decision.priority == target.priority,
                  "authorization": decision.blocked == target.block}
    return {"case": f"TG-{index:03d}", **result, "signals": list(facts.signals),
            "masks": list(facts.masks), "risks": list(facts.risks), "guards": guards,
            "guard_score": sum(guards.values()) / len(guards), "grades": grades}


def receipt(index: int, facts: Facts, target: Target | None = None) -> dict:
    decision = decide(facts)
    return _receipt(index, facts, decision, decision.record(), target)


def _attributes(fields: dict) -> list:
    kinds = {bool: "boolValue", str: "stringValue", int: "intValue", float: "doubleValue"}
    return [{"key": key, "value": {kinds[type(value)]: str(value) if type(value) is int else value}}
            for key, value in sorted(fields.items())]


def _otlp(row: dict, boundaries: tuple[int, ...] | None = None) -> dict:
    replay = boundaries is None
    if replay:
        origin = EPOCH + int(row["case"][3:]) * 10_000_000
        boundaries = tuple(origin + i * 1_000_000 for i in range(len(STEPS) + 1))
    if len(boundaries) != len(STEPS) + 1 or any(a > b for a, b in zip(boundaries, boundaries[1:])):
        raise ValueError("Invalid span boundaries")
    seed = canonical(row) if replay else secrets.token_bytes(32)

    def ident(prefix: str, size: int) -> str:
        return hashlib.sha256(prefix.encode() + seed).hexdigest()[:size]

    trace_id = ident("trace", 32)
    root_id = ident("root", 16)
    root_attrs = {
        "ticketguard.case": row["case"], "ticketguard.replay": replay,
        "ticketguard.queue": row["queue"], "ticketguard.priority": row["priority"],
        "ticketguard.guard_score": row["guard_score"], "ticketguard.can_submit": row["canSubmit"],
        "ticketguard.blocked": row["blocked"], "gen_ai.operation.name": "invoke_agent",
        "gen_ai.agent.name": PROJECT,
    }
    spans = [{"traceId": trace_id, "spanId": root_id, "name": "ticketguard.triage",
              "kind": 1, "startTimeUnixNano": str(boundaries[0]),
              "endTimeUnixNano": str(boundaries[-1]), "attributes": _attributes(root_attrs),
              "status": {"code": 1}}]
    details = (
        {"mask_count": len(row["masks"]), "categories": ",".join(sorted(set(row["masks"])))},
        {"risk_count": len(row["risks"]), "blocked": row["blocked"]},
        {"queue": row["queue"], "confidence": row["confidence"], "reason": row["reason"]},
        {"template": row["queue"], "actions": len(row["actions"])},
        {"graded": bool(row["grades"]), **row["grades"]},
    )
    for i, (name, fields) in enumerate(zip(STEPS, details, strict=True)):
        attrs = {"ticketguard." + key: value for key, value in fields.items()}
        attrs["ticketguard.guard_passed"] = row["guards"][name]
        spans.append({"traceId": trace_id, "spanId": ident(name, 16), "parentSpanId": root_id,
                      "name": name, "kind": 1, "startTimeUnixNano": str(boundaries[i]),
                      "endTimeUnixNano": str(boundaries[i + 1]), "attributes": _attributes(attrs),
                      "status": {"code": 1}})
    resource = {"service.name": PROJECT, "project_name": PROJECT, "project_type": "observe"}
    return {"resourceSpans": [{"resource": {"attributes": _attributes(resource)},
                               "scopeSpans": [{"scope": {"name": "ticketguard", "version": "1.0"},
                                               "spans": spans}]}]}


def replay_trace(index: int, facts: Facts, target: Target | None = None) -> dict:
    """One complete ExportTraceServiceRequest. Replay clocks carry no latency claim."""
    return _otlp(receipt(index, facts, target))


class ExportError(RuntimeError):
    """Sanitized local failure. Do not log provider bodies, headers or exceptions."""


def _post(body: bytes, api: str, secret: str) -> None:
    connection = http.client.HTTPSConnection(HOST, timeout=10)
    try:
        connection.request("POST", PATH, body, {"Content-Type": "application/json",
                                                "X-Api-Key": api, "X-Secret-Key": secret})
        response = connection.getresponse()
        if response.status != 200:
            raise ExportError("Collector rejected request")
        data = response.read(65537)
        if len(data) > 65536:
            raise ExportError("Collector response too large")
        payload = json.loads(data)
        if type(payload) is not dict or set(payload) - {"partialSuccess"}:
            raise ExportError("Unexpected collector response")
        part = payload.get("partialSuccess", {})
        if (type(part) is not dict or set(part) - {"rejectedSpans", "errorMessage"}
                or str(part.get("rejectedSpans", 0)) != "0" or part.get("errorMessage", "") != ""):
            raise ExportError("Collector reported partial success")
    finally:
        connection.close()


def _step_clock() -> Callable[[], int]:
    origin, start = time.time_ns(), time.monotonic_ns()
    return lambda: origin + time.monotonic_ns() - start


def observe_from_env(text: str, index: int = 1, target: Target | None = None) -> dict:
    """Explicit CLI route. Environment selection is absent from offline replay.

    The optional live sink only receives fresh projections made here. There is no
    public method to forward arbitrary dicts or JSONL files with caller metadata.
    """
    mode = os.environ.get("TICKETGUARD_TRACE", "offline")
    if mode not in ("offline", "futureagi"):
        raise ExportError("Unknown trace mode")
    clock = _step_clock()
    times = [clock()]
    facts = intake(text)
    times.append(clock())
    blocked = bool(facts.risks)
    times.append(clock())
    decision = decide(facts)
    if decision.blocked != blocked:
        raise ExportError("Policy mismatch")
    times.append(clock())
    result = decision.record()
    times.append(clock())
    row = _receipt(index, facts, decision, result, target)
    times.append(clock())
    if mode == "offline":
        return row
    api, secret = os.environ.get("FI_API_KEY", ""), os.environ.get("FI_SECRET_KEY", "")
    if not all(re.fullmatch(r"[!-~]{1,512}", s) for s in (api, secret)):
        raise ExportError("A valid Future AGI key pair is required")
    try:
        _post(canonical(_otlp(row, tuple(times))), api, secret)
    except Exception:
        # Untrusted server text and credential-bearing request failures stay private.
        raise ExportError("Future AGI export not confirmed") from None
    return row
