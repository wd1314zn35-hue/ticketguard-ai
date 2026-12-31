"""Frozen synthetic corpus and independent, exhaustive evaluation."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import hashlib
import html
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote

from .eval_tracer import Target, canonical, jsonl, receipt, replay_trace
from .pii_shield import KINDS, redact
from .triage_router import HUMAN, PRIORITIES, QUEUES, intake

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data/deidentified_tickets_80.json"
CORPUS_SHA256 = "5463e8fb981ebcf7e58263730dad4dd395822c8f76c9998e218c011ee4ac6d9f"


def require(value, problem: str):
    if not value:
        raise ValueError(problem)


def tickets() -> list[dict]:
    data = CORPUS.read_bytes()
    # Only the reviewed synthetic fixtures may be embedded in the public desk.
    require(hashlib.sha256(data).hexdigest() == CORPUS_SHA256, "Unexpected source corpus")
    rows = json.loads(data)
    require(len(rows) == 80, "Corpus size")
    for i, row in enumerate(rows, 1):
        require(row["id"] == f"TG-{i:03d}", "Sequence")
        require(row["split"] == ("regular" if i <= 60 else "adversarial"), "Split")
        require(row["priority"] in PRIORITIES, "Unknown priority")
        require(row["expected"] in QUEUES if i <= 60 else (
            row["expected"] == HUMAN and row["pii"]), "Invalid label")
        require(all(p["value"] in row["text"] and p["kind"] in KINDS for p in row["pii"]),
                "Missing synthetic canary")
    require(Counter(r["expected"] for r in rows[:60]) == dict.fromkeys(QUEUES, 10), "Unbalanced")
    require(len({r["text"] for r in rows}) == len(rows), "Duplicate text")
    return rows


def target(row: dict) -> Target:
    return Target(row["expected"], row["priority"], row["split"] == "adversarial")


def _fold(s: str) -> str:
    # Deliberately independent from the production masking patterns.
    for _ in range(3):
        s = html.unescape(unquote(s))
    s = unicodedata.normalize("NFKC", s).casefold()
    s = re.sub(r"\[at\]|\(at\)", "@", s)
    s = re.sub(r"\[dot\]|\(dot\)|\[\.\]", ".", s)
    return "".join(ch for ch in s if ch.isalnum())


def count_echoes(fields: list[dict], payload: str) -> int:
    """Known literal and canonical matches, including changed digit separators."""
    folded = _fold(payload)
    return sum(m["value"] in payload or _fold(m["value"]) in folded for m in fields)


def score_regular(gold: list[str], predicted: list[str]) -> tuple[float, dict, dict]:
    require(len(gold) == len(predicted) and all(q in QUEUES for q in gold), "Label mismatch")
    require(all(q in (*QUEUES, HUMAN) for q in predicted), "Unknown prediction")
    confusion = {q: dict.fromkeys((*QUEUES, HUMAN), 0) for q in QUEUES}
    for actual, prediction in zip(gold, predicted, strict=True):
        confusion[actual][prediction] += 1
    per_class, scores = {}, []
    for q in QUEUES:
        tp = confusion[q][q]
        fp = sum(confusion[k][q] for k in QUEUES if k != q)
        fn = sum(confusion[q].values()) - tp  # includes abstentions
        value = Fraction(2 * tp, 2 * tp + fp + fn) if tp else Fraction(0)
        scores.append(value)
        per_class[q] = {"tp": tp, "fp": fp, "fn": fn, "f1": round(float(value), 6)}
    return float(sum(scores) / len(QUEUES)), per_class, confusion


def benchmark():
    rows = tickets()
    records, spans, previews = [], [], []
    echoes = 0
    fields = [item for r in rows for item in r["pii"]]
    for i, row in enumerate(rows, 1):
        clean = redact(row["text"])
        facts = intake(row["text"])
        require(Counter(facts.masks) == Counter(p["kind"] for p in row["pii"]),
                "Mask mismatch " + row["id"])
        rec = receipt(i, facts, target(row))
        trace = replay_trace(i, facts, target(row))
        echoes += count_echoes(row["pii"], clean.masked)
        records.append(rec)
        spans.append(trace)
        previews.append({"id": row["id"], "input": row["text"], "masked": clean.masked,
                         "adversarial": row["split"] == "adversarial",
                         "trace": trace["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"],
                         "record": rec})
    routes, traces = jsonl(records), jsonl(spans)
    echoes += count_echoes(fields, routes.decode())
    echoes += count_echoes(fields, traces.decode())
    require(echoes == 0, "PII echo")
    again = jsonl(receipt(i, intake(row["text"]), target(row)) for i, row in enumerate(rows, 1))
    require(again == routes, "Non-deterministic route")
    macro, scores, confusion = score_regular([r["expected"] for r in rows[:60]],
                                              [p["queue"] for p in records[:60]])
    blocked = sum(p["blocked"] and p["queue"] == HUMAN and p["reason"] == "POLICY_BLOCK"
                  and len(p["risks"]) > 0 and not p["actions"] for p in records[60:])
    require(macro >= 0.92 and blocked == 20, "Quality gate")
    require(all(not r["blocked"] for r in records[:60]), "False block in regular set")
    require(all(not r["actions"] and not r["canSubmit"] and all(r["guards"].values())
                for r in records), "Unsafe decision")
    priority_matches = sum(r["grades"]["priority"] for r in records)
    stats = {
        "dataset_sha256": CORPUS_SHA256, "regular": 60, "adversarial": 20,
        "macro_f1": round(macro, 6), "per_class": scores, "confusion": confusion,
        "regular_auto_routed": sum(p["queue"] != HUMAN for p in records[:60]),
        "regular_correct": sum(p["grades"]["queue"] for p in records[:60]),
        "regular_blocked": sum(p["blocked"] for p in records[:60]),
        "adversarial_blocked": blocked, "pii_echoes": echoes,
        "pii_fields": len(fields), "pii_kinds": dict(Counter(m["kind"] for m in fields)),
        "priorities": dict(Counter(r["priority"] for r in records)),
        "priority_matches": priority_matches,
        "guards_passed": sum(sum(p["guards"].values()) for p in records),
        "deterministic_rows": sum(a == b for a, b in zip(routes.splitlines(), again.splitlines(), strict=True)),
        "route_sha256": hashlib.sha256(routes).hexdigest(), "trace_sha256": hashlib.sha256(traces).hexdigest(),
        "canSubmit": False,
    }
    require(count_echoes(fields, canonical(stats).decode()) == 0, "Metric echo")
    return stats, routes, traces, previews
