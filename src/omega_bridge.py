"""Run the public Omega release offline under a restricted Node process.

The SDK is optional for local replay. No npm install, lifecycle script, vendor
call or background service. Only checked ESM files are materialized temporarily.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

from .eval_tracer import canonical
from .staging import staging
from .triage_router import Facts, HUMAN, decide, queue_votes

BASE = Path(__file__).resolve().parents[1]
ASSET_SHA256 = "9bf804d7e71fe6cf812df3896439ebcdd3d4ed75e5dafcbbd92b076f9a3bed97"
JUDGES = {"policy-first", "one-policy", "no-refund", "success", "budget",
          "no-failure", "branch", "handoff"}


def _input(facts: Facts) -> dict:
    hits = set(facts.signals)
    return {
        "votes": queue_votes(facts), "blocked": bool(facts.risks),
        "review": "WANTS_HUMAN" in hits,
        "urgent": bool(hits & {"ACCESS", "INTRUSION", "OUTAGE", "TIME_SENSITIVE"}),
        "critical": bool(hits & {"BREACH", "TAKEOVER"}) or (
            "WIDESPREAD" in hits and bool(hits & {"OUTAGE", "SERVER", "FAILURE", "ACCESS"})),
    }


def validate(facts: list[Facts], results: list, *, sdk: bool) -> None:
    if type(results) is not list or len(facts) != len(results):
        raise ValueError("Incomplete runtime receipt")
    for item, row in zip(facts, results, strict=True):
        d = decide(item)
        wanted = ["check_policy"] + ([] if d.blocked else ["rank_queues"])
        wanted += ["prepare_review" if d.queue == HUMAN else "prepare_draft"]
        decision = {key: getattr(d, key) for key in ("queue", "reason", "blocked", "confidence", "priority")}
        expected = {"tools": wanted, "decision": decision}
        if sdk:
            cycle = ["model.requested", "model.responded", "tool.started", "tool.finished"]
            events = ["run.started"] + cycle * len(wanted) + ["model.requested", "model.responded", "run.finished"]
            expected.update(judges=dict.fromkeys(JUDGES, 1), events=events)
        # JavaScript serializes 0.0 as 0. Compare numeric values, reject booleans.
        if (row != expected or type(row["decision"]["blocked"]) is not bool
                or type(row["decision"]["confidence"]) not in (int, float)
                or any(type(x) is not int for x in row.get("judges", {}).values())):
            raise ValueError("Python / Omega outcome or tool order mismatch")


def _extract(bundle: Path, target: Path):
    if bundle.stat().st_size != 26198860:
        raise ValueError("Wrong Omega archive size")
    blob = bundle.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ASSET_SHA256:
        raise ValueError("Unrecognized Omega archive")
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for member in tar:
            if not re.fullmatch(r"package/(?:hub-(?:core|core-testing|memory|resolve)|chunks/[\w-]+(?:\.[\w-]+)*)\.mjs",
                                member.name):
                continue
            if not member.isfile() or member.size > 10_000_000:
                raise ValueError("Unsafe runtime entry")
            path = target / member.name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as file:
                file.write(tar.extractfile(member).read())


def _invoke(items: list[Facts], sdk: Path | None) -> list:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js required")
    script = BASE / "src" / "omega_agent.mjs"
    cmd = [node, "--permission", "--allow-fs-read=" + str(script)]
    if sdk:
        cmd.extend(["--allow-fs-read=" + str(sdk), "--import", (sdk / "hub-resolve.mjs").as_uri()])
    cmd.append(str(script))
    if not sdk:
        cmd.append("--policy-only")
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "SystemDrive") if k in os.environ}
    proc = subprocess.run(cmd, cwd=BASE, env=env, input=canonical([_input(f) for f in items]),
                          capture_output=True, timeout=120)
    if proc.returncode:
        raise RuntimeError("Restricted Node evaluation failed")
    result = json.loads(proc.stdout)
    validate(items, result, sdk=sdk is not None)
    return result


def evaluate(items: list[Facts], bundle: Path | None = None) -> list:
    """With no archive this is JS policy parity only, never an SDK claim."""
    if not items or len(items) > 256:
        raise ValueError("One to 256 sealed inputs expected")
    if bundle is None:
        return _invoke(items, None)
    with staging() as tmp:
        _extract(bundle, tmp)
        return _invoke(items, tmp / "package")
