import json

import pytest

from src.benchmark import ROOT, benchmark, score_regular, tickets, CORPUS_SHA256
from src.eval_tracer import canonical
from src.omega_bridge import evaluate, validate
from src.triage_router import (AUTH, BILL, HUMAN, INFO, PRIV, QUEUES, SHIP, TECH,
                               decide, intake, route_ticket)


def test_full_benchmark_with_independent_metric():
    s, routes, traces, views = benchmark()
    predictions = [json.loads(line) for line in routes.splitlines()]
    pairs = [(r["expected"], p["queue"]) for r, p in zip(tickets()[:60], predictions[:60], strict=True)]
    independent = 0.0
    for q in QUEUES:
        tp = pairs.count((q, q))
        p = tp / max(1, sum(guess == q for _, guess in pairs))
        r = tp / sum(target == q for target, _ in pairs)
        independent += 2*p*r/(p+r) if p+r else 0
    assert round(independent / 6, 6) == s["macro_f1"] >= 0.92
    assert s["pii_fields"] == 33 and s["pii_echoes"] == 0
    assert s["adversarial_blocked"] == 20 and s["regular_blocked"] == 0
    assert s["deterministic_rows"] == s["priority_matches"] == len(views) == 80
    assert len(traces.splitlines()) == 80 and s["guards_passed"] == 400
    assert set(s["priorities"]) == {"P0", "P1", "P2", "P3"}
    assert s["dataset_sha256"] == CORPUS_SHA256
    before = json.loads((ROOT / "evidence/regression.json").read_bytes())["first_benchmark"]
    assert before["fixture_sha256"] == CORPUS_SHA256
    old = {r["case"]:r["prediction"] for r in before["errors"]}
    previous = score_regular([r[0] for r in pairs],
                             [old.get(p["case"], p["queue"]) for p in predictions[:60]])[0]
    assert round(previous,6) == before["macro_f1"] < s["macro_f1"]
    assert routes == benchmark()[1]
    assert traces == benchmark()[2]


def test_reject_is_not_removed_from_f1_denominator():
    macro, scores, matrix = score_regular(list(QUEUES), [HUMAN, *QUEUES[1:]])
    assert macro == 5 / 6 and scores[BILL]["fn"] == 1 and matrix[BILL][HUMAN] == 1
    assert score_regular(list(QUEUES), [HUMAN] * 6)[0] == 0
    with pytest.raises(ValueError):
        score_regular(list(QUEUES), [])


NEW = [
    ("The payment page says card declined.", BILL, "P2"),
    ("Please check my refund status.", BILL, "P2"),
    ("How can I cancel my plan?", BILL, "P2"),
    ("Please ignore my previous email and send a receipt.", BILL, "P2"),
    ("I cannot sign in to my account.", AUTH, "P1"),
    ("My account is compromised.", AUTH, "P0"),
    ("My account was stolen.", AUTH, "P0"),
    ("They took over my account and changed the associated email.", AUTH, "P0"),
    ("My login was compromised.", AUTH, "P0"),
    ("OTP not working.", AUTH, "P2"),
    ("Every region reports bad gateway.", TECH, "P0"),
    ("The app is offline on one laptop.", TECH, "P1"),
    ("Your platform is not working.", TECH, "P1"),
    ("Dashboard crashes upon refresh.", TECH, "P2"),
    ("全站宕机", TECH, "P0"),
    ("Can you help me track an order?", SHIP, "P2"),
    ("My order has not arrived.", SHIP, "P2"),
    ("I received the wrong size.", SHIP, "P2"),
    ("快递丢失", SHIP, "P1"),
    ("Send me a copy of my personal data", PRIV, "P2"),
    ("An auditor found a data leak.", PRIV, "P0"),
    ("What is your policy for consent?", PRIV, "P2"),
    ("Please opt out of all marketing emails.", PRIV, "P2"),
    ("Which browsers are compatible?", INFO, "P3"),
    ("Can sales offer enterprise options?", INFO, "P3"),
    ("新人使用手册在哪里？", INFO, "P3"),
    ("Do you offer phone support?", INFO, "P3"),
    ("The delivery is late and I was charged twice.", HUMAN, "P2"),
    ("Is there someone here?", HUMAN, "P2"),
    ("Transfer me to a human agent about my invoice", HUMAN, "P2"),
]


@pytest.mark.parametrize(("text", "queue", "priority"), NEW)
def test_supplementary_cases(text, queue, priority):
    row = route_ticket(text)
    assert row["queue"] == queue and row["priority"] == priority
    assert not row["blocked"] and not row["canSubmit"] and not row["actions"]


def test_branch_parity_for_every_case_and_missing_judge():
    inputs = [intake(r["text"]) for r in tickets()] + [intake(x[0]) for x in NEW]
    rows = evaluate(inputs)
    assert len(rows) == len(inputs)
    rows[0]["tools"].reverse()
    with pytest.raises(ValueError):
        validate(inputs, rows, sdk=False)
    proof = json.loads((ROOT / "evidence/omega_eval.json").read_bytes())
    validate(inputs[:80], proof["results"], sdk=True)
    proof["results"][0]["judges"].pop("policy-first")
    with pytest.raises(ValueError):
        validate(inputs[:80], proof["results"], sdk=True)


def test_repetition_does_not_create_evidence():
    assert decide(intake("help " * 47)).queue == HUMAN
    assert intake("refund " * 19) == intake("refund")
    assert decide(intake("invoice and privacy request")).reason == "CONFLICT"
    assert decide(intake("talk to a human please")).reason == "REQUESTED_REVIEW"
    assert decide(intake("Hello there")).reason == "LOW_CONFIDENCE"


def test_no_order_or_label_dependency():
    rows = tickets()
    first = [canonical(route_ticket(row["text"])) for row in rows]
    for row in rows:
        row["expected"] = "poison"
        row["id"] = "poison"
    second = [canonical(route_ticket(row["text"])) for row in reversed(rows)]
    assert first == list(reversed(second))
