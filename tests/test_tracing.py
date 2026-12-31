from dataclasses import replace
import json
import re
from types import SimpleNamespace

import pytest

from src import eval_tracer as tr
from src.benchmark import count_echoes, target, tickets
from src.triage_router import decide, intake


def attrs(obj):
    return {a["key"]:next(iter(a["value"].values())) for a in obj["attributes"]}


def inspect_otlp(trace, replay=True):
    assert set(trace) == {"resourceSpans"}
    [group] = trace["resourceSpans"]
    resource = attrs(group["resource"])
    assert resource["project_name"] == resource["service.name"] == "TicketGuard-AI"
    assert resource["project_type"] == "observe"
    [scope] = group["scopeSpans"]
    spans = scope["spans"]
    root = spans[0]
    assert attrs(root)["ticketguard.replay"] is replay
    assert attrs(root)["ticketguard.can_submit"] is False
    assert "parentSpanId" not in root and len(spans) == 6
    assert [s["name"] for s in spans[1:]] == list(tr.STEPS)
    assert len({s["spanId"] for s in spans}) == 6
    for s in spans:
        assert re.fullmatch("[0-9a-f]{32}", s["traceId"]) and int(s["traceId"], 16)
        assert s["traceId"] == root["traceId"]
        assert re.fullmatch("[0-9a-f]{16}", s["spanId"]) and int(s["spanId"], 16)
        assert s["kind"] == 1 and s["status"]["code"] == 1
        assert type(s["startTimeUnixNano"]) is type(s["endTimeUnixNano"]) is str
        assert int(root["startTimeUnixNano"]) <= int(s["startTimeUnixNano"]) <= int(
            s["endTimeUnixNano"]) <= int(root["endTimeUnixNano"])
        if s != root:
            assert s["parentSpanId"] == root["spanId"]
            assert attrs(s)["ticketguard.guard_passed"] is True
        for a in s["attributes"]:
            assert len(a["value"]) == 1
            key, value = next(iter(a["value"].items()))
            if key == "intValue":
                assert value.isdigit()
            else:
                assert type(value) is {"stringValue":str, "boolValue":bool, "doubleValue":float}[key]
    for s, following in zip(spans[1:], spans[2:]):
        assert s["endTimeUnixNano"] == following["startTimeUnixNano"]
    return root["traceId"]


def test_complete_otlp_forest():
    traces = set()
    for i, row in enumerate(tickets(),1):
        fact = intake(row["text"])
        trace = tr.replay_trace(i, fact, target(row))
        traces.add(inspect_otlp(trace))
        assert tr.replay_trace(i, fact, target(row)) == trace
        assert count_echoes(row["pii"], tr.canonical(trace).decode()) == 0
        assert row["text"] not in tr.canonical(trace).decode()
    assert len(traces) == 80


def test_no_user_metadata_in_trace_oracle():
    f = intake("Can you check the courier?")
    for ordinal in [0, -1, 1.2, "TG-123", True]:
        with pytest.raises(ValueError):
            tr.replay_trace(ordinal, f)
    wrong = tr.receipt(1, f, tr.Target("ACCOUNT_SECURITY","P0",True))
    assert not any(wrong["grades"].values()) and all(wrong["guards"].values())
    d = decide(f)
    for bad in [{"draft":"Echo"}, {"actions":["pay"]}, {"canSubmit":True}, {"extra":"unsafe"}]:
        with pytest.raises(ValueError):
            tr._receipt(1, f, d, {**d.record(), **bad})
    with pytest.raises(ValueError):
        tr._receipt(1, f, replace(d, blocked=True), d.record())


class FakeConnection:
    def __init__(self, status, body):
        self.status = status
        self.body = body
        self.sent = []
        self.closed = False

    def request(self, method, path, body, headers):
        self.sent.append((method, path, body, headers))
        if self.status == 0:
            raise OSError("Synthetic failure containing MOCK_KEY_VALUE")
        if self.status == -1:
            raise TimeoutError("Synthetic timeout")

    def getresponse(self):
        return self

    def read(self, size):
        return self.body[:size]

    def close(self):
        self.closed = True


def connect(monkeypatch,status=200,body=b"{}",env=None):
    fake = FakeConnection(status,body)
    def factory(host, timeout):
        assert host == "api.futureagi.com" and timeout == 10
        return fake
    if env is None:
        env = {"TICKETGUARD_TRACE":"futureagi", "FI_API_KEY":"MOCK_KEY_VALUE",
               "FI_SECRET_KEY":"MOCK_SECRET_VALUE", "FI_TRACES_URL":"invalid"}
    monkeypatch.setattr(tr, "os", SimpleNamespace(environ=env))
    monkeypatch.setattr(tr.http.client, "HTTPSConnection", factory)
    return fake


@pytest.mark.parametrize("body", [b"{}",b'{"partialSuccess":{}}',b'{"partialSuccess":{"rejectedSpans":"0"}}'])
def test_opt_in_cloud_contract_without_network(monkeypatch, body):
    fake = connect(monkeypatch,body=body)
    case = tickets()[63]
    result = tr.observe_from_env(case["text"], 64, target(case))
    assert result["blocked"] and fake.closed and len(fake.sent) == 1
    method, path, raw, headers = fake.sent[0]
    assert method == "POST" and path == "/tracer/v1/traces"
    assert headers == {"Content-Type":"application/json","X-Api-Key":"MOCK_KEY_VALUE",
                       "X-Secret-Key":"MOCK_SECRET_VALUE"}
    assert b"MOCK_" not in raw and count_echoes(case["pii"], raw.decode()) == 0
    assert result["draft"].encode() not in raw and case["text"].encode() not in raw
    inspect_otlp(json.loads(raw),False)
    assert not result["canSubmit"]


@pytest.mark.parametrize(("status","body"),[
    (302,b"{}"), (401,b"{}"), (429,b"{}"), (503,b"{}"), (0,b""), (-1,b""), (200,b"-"),
    (200,b"[]"), (200,b""), (200,b'{"error":"MOCK_KEY_VALUE"}'),
    (200,b'{"partialSuccess":{"rejectedSpans":"1"}}'),
    (200,b'{"partialSuccess":{"errorMessage":"MOCK_KEY_VALUE"}}'),
    (200,b'{"partialSuccess":null}'), (200,b'{"partialSuccess":{"rejectedSpans":false}}'),
    (200,b" " * 65537 + b"{}")])
def test_export_fail_closed_no_retry_or_server_echo(monkeypatch, status, body):
    fake = connect(monkeypatch,status,body)
    with pytest.raises(tr.ExportError) as exc:
        tr.observe_from_env("Invoice please")
    assert len(fake.sent) == 1 and fake.closed
    assert "MOCK" not in str(exc.value) and "Invoice" not in str(exc.value)


@pytest.mark.parametrize("env",[
    {"TICKETGUARD_TRACE":"futureagi"}, {"TICKETGUARD_TRACE":"futureagi","FI_API_KEY":"MOCK"},
    {"TICKETGUARD_TRACE":"futureagi","FI_SECRET_KEY":"MOCK","FI_API_KEY":"x\ny"},
    {"TICKETGUARD_TRACE":"true"}])
def test_missing_opt_in_or_key(monkeypatch,env):
    fake = connect(monkeypatch,env=env)
    with pytest.raises(tr.ExportError):
        tr.observe_from_env("need help")
    assert not fake.sent


def test_offline_never_reads_credentials(monkeypatch):
    class Environment:
        def get(self,key,default):
            assert key == "TICKETGUARD_TRACE"
            return default
    fake = connect(monkeypatch,env=Environment())
    assert tr.observe_from_env("refund")["queue"] == "BILLING_REFUND"
    tr.replay_trace(1,intake("refund"))
    assert not fake.sent
