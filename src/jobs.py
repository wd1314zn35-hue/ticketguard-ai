"""Single-writer, resumable, local jobs. State contains no free-form text.

Interruption before the first durable intake requires re-supplying input. After
that, restart needs only the state file. No irreversible tool exists on replay.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Callable

from .eval_tracer import canonical, receipt
from .omega_bridge import evaluate, validate
from .triage_router import Facts, intake


def _check(condition):
    if not condition:
        raise ValueError("Invalid job, checkpoint, or arguments")


def _save(path: Path, payload: dict) -> None:
    envelope = {"state": payload, "sha256": hashlib.sha256(canonical(payload)).hexdigest()}
    swap = path.with_suffix(".pending")
    # One job per directory. Replace a torn, regular *staging* file only.
    if swap.is_symlink() or (swap.exists() and (not swap.is_file() or swap.stat().st_nlink != 1)):
        raise ValueError("Unsafe swap")
    if swap.exists():
        swap.unlink()
    with swap.open("xb") as f:
        f.write(canonical(envelope) + b"\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(swap, path)


def _load(path: Path, engine: str) -> tuple[list[Facts], list[dict]]:
    _check(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1
           and path.stat().st_size <= 8_000_000)
    data = json.loads(path.read_bytes())
    _check(type(data) is dict and set(data) == {"sha256", "state"})
    state = data["state"]
    _check(hashlib.sha256(canonical(state)).hexdigest() == data["sha256"])
    _check(set(state) == {"version", "sealed", "completed", "engine"}
           and state["version"] == 1 and state["engine"] == engine)
    facts = [Facts.load(f) for f in state["sealed"]]
    done = state["completed"]
    _check(type(done) is list and 0 <= len(done) <= len(facts) <= 256 and bool(facts))
    for i, row in enumerate(done):
        if engine == "omega":
            validate([facts[i]], [row["omega"]], sdk=True)
        wanted = receipt(i + 1, facts[i])
        if engine == "omega":
            wanted["omega"] = row["omega"]
        _check(canonical(row) == canonical(wanted))
    return facts, done


def _directory(root: Path, name: str, resume: bool) -> Path:
    _check(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name)
           and not re.fullmatch(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", name))
    base = root.resolve() / "jobs"
    base.mkdir(exist_ok=True)
    _check(base.resolve() == base and not base.is_symlink())
    directory = base / name
    if not resume:
        directory.mkdir(exist_ok=False)
    _check(directory.is_dir() and directory.resolve() == directory and not directory.is_symlink())
    return directory


def run_job(root: Path, name: str, texts: list[str] | None, *, pause_after: int | None = None,
            bundle: Path | None = None, on_commit: Callable[[int], None] | None = None) -> tuple[list, bool]:
    """Use texts=None to resume. pause_after denotes total committed tickets."""
    if texts is not None:
        _check(0 < len(texts) <= 256)
        facts = [intake(t) for t in texts]
    _check(pause_after is None or type(pause_after) is int and pause_after >= 0)
    directory = _directory(root, name, texts is None)
    path = directory / "checkpoint.json"
    engine = "omega" if bundle else "python"
    if texts is None:
        facts, done = _load(path, engine)
    else:
        done = []
    state = {"version": 1, "engine": engine, "sealed": [asdict(f) for f in facts], "completed": done}
    if texts is not None:
        _save(path, state)
        if on_commit:
            on_commit(0)
    stop = len(facts) if pause_after is None else min(pause_after, len(facts))
    start = len(done)
    sdk = evaluate(facts[start:stop], bundle) if bundle and stop > start else []
    for i in range(start, stop):
        row = receipt(i + 1, facts[i])
        if bundle:
            row["omega"] = sdk[i - start]
        done.append(row)
        _save(path, state)
        if on_commit:
            on_commit(i + 1)
    return done, len(done) == len(facts)
