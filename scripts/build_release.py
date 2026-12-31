"""Rebuild all release bytes in memory from a closed list of public inputs."""
from __future__ import annotations

import base64
from hashlib import sha256
import io
import json
from pathlib import PurePosixPath
import re
import zipfile

from src.benchmark import ROOT, benchmark, count_echoes, require, tickets
from src.eval_tracer import canonical, STEPS
from scripts import omega_eval
from scripts.release_text import speech, submission, scorecard

ARCHIVE = "dist/TicketGuard-FutureAGI-clean.zip"
DESK = "dist/ticketguard_desk.html"
SCRIPT = "dist/DEMO_SCRIPT_150S_EN.md"
ENTRY = "dist/FUTURE_AGI_SUBMISSION_EN.md"
PORTABLE_MARKER = b'{"distribution":"TicketGuard-AI","version":1}\n'
PUBLIC = tuple("""
LICENSE README.md DESIGN.md PRODUCT.md .gitattributes .gitignore
data/deidentified_tickets_80.json
docs/FUTURE_AGI_GAP_AND_SPEC.md
evidence/omega_eval.json evidence/public_sources.json evidence/regression.json
scripts/__init__.py scripts/build_release.py scripts/omega_eval.py scripts/release_text.py
scripts/ticketguard.py scripts/verify_w45_future_agi.py
src/__init__.py src/benchmark.py src/eval_tracer.py src/jobs.py src/omega_bridge.py
src/omega_agent.mjs src/pii_shield.py src/staging.py src/triage_router.py
tests/conftest.py tests/test_safety.py tests/test_routes.py tests/test_tracing.py
tests/test_jobs.py tests/test_release.py tests/desk_check.cjs
web/desk.html web/desk.js web/desk.css web/ticketguard.png
""".split())
OUTPUTS = (DESK, SCRIPT, ENTRY, "reports/benchmark.json", "reports/BENCHMARK.md",
           "reports/eval_traces.jsonl", "reports/guard_receipts.jsonl")
MEMBERS = frozenset((*PUBLIC, *OUTPUTS, "PORTABLE.json", "SHA256SUMS"))


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def manifest(files: dict[str, bytes]) -> bytes:
    return "".join(f"{digest(data)}  {name}\n" for name, data in sorted(files.items())).encode()


def source(name: str) -> bytes:
    p = ROOT / name
    require(p.resolve() == p and p.is_file() and p.stat().st_nlink == 1, "Unexpected source " + name)
    return p.read_bytes()


def _segments(text: str, needles: list[str]) -> list:
    if not needles:
        return [[text, False]]
    alternatives = "|".join(re.escape(s) for s in sorted(set(needles), key=len, reverse=True))
    return [[part, part in needles] for part in re.split("(" + alternatives + ")", text) if part]


def desk(stats, views, script, sdk) -> bytes:
    script_js = source("web/desk.js").decode()
    css = source("web/desk.css").decode()
    html = source("web/desk.html").decode()
    corpus = tickets()
    fields = [p for r in corpus for p in r["pii"]]
    rows = []
    for view, original, result in zip(views, corpus, sdk["results"], strict=True):
        masked = view["masked"]
        row = {k: view[k] for k in ("id", "trace", "adversarial", "record")}
        row["safe"] = _segments(masked, re.findall(r"\[[A-Z_]+\]", masked))
        row["omega"] = result
        rows.append(row)
    payload = {"tickets": rows, "speech": script, "stages": STEPS, "canSubmit": False}
    require(count_echoes(fields, canonical(payload).decode()) == 0, "Desk leaks outside source")
    for row, view, fixture in zip(rows, views, corpus, strict=True):
        row["source"] = _segments(view["input"], [p["value"] for p in fixture["pii"]])

    def integrity(s):
        return base64.b64encode(sha256(s.encode()).digest()).decode()

    safe_json = canonical(payload).decode().replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    values = {"ICON": base64.b64encode(source("web/ticketguard.png")).decode(),
              "CSSHASH": integrity(css), "JSHASH": integrity(script_js),
              "CSS": css, "JS": script_js, "PAYLOAD": safe_json,
              "F1": f"{stats['macro_f1']:.3f}", "FIELDS": stats["pii_fields"],
              "ECHO": stats["pii_echoes"], "BLOCKS": stats["adversarial_blocked"]}
    for key, value in values.items():
        html = html.replace("@@" + key + "@@", str(value))
    require(not re.search("@@[A-Z]+@@", html), "Unfilled desk placeholder")
    return html.encode()


def products() -> dict[str, bytes]:
    stats, routes, traces, views = benchmark()
    evidence = omega_eval.evidence(None)
    require(evidence == omega_eval.PROOF.read_bytes(), "Stale Omega evidence")
    sdk = json.loads(evidence)
    script = speech(stats)
    snapshots = {
        DESK: desk(stats, views, script, sdk),
        SCRIPT: script.encode(), ENTRY: submission(stats, sdk).encode(),
        "reports/benchmark.json": canonical(stats) + b"\n",
        "reports/BENCHMARK.md": scorecard(stats, sdk).encode(),
        "reports/guard_receipts.jsonl": routes, "reports/eval_traces.jsonl": traces,
    }
    require(set(snapshots) == set(OUTPUTS), "Output inventory")
    return snapshots


def public_files(generated: dict[str, bytes]) -> dict[str, bytes]:
    files = {name: source(name) for name in PUBLIC}
    files.update({name: generated[name] for name in OUTPUTS})
    files["PORTABLE.json"] = PORTABLE_MARKER
    files["SHA256SUMS"] = manifest(files)
    return files


def archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    # Stored entries avoid host zlib differences. A single sorted, fixed-date layout.
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, date_time=(2026, 12, 30, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    return buffer.getvalue()


def audit_zip(blob: bytes, expected: dict[str, bytes]) -> None:
    """Reject unknown, duplicate, link, oversized, or changed entries before extracting."""
    require(set(expected) == MEMBERS and len(blob) < 6_000_000, "Unrecognized inventory")
    # Assemble detectors in fragments so the scanner need not exempt itself.
    private = re.compile(r"(?i)(?:\b[a-z]:[\\/]|/(?:home|users|mnt|tmp)/|file:" + r"//|"
                         r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----|"
                         r"(?:gh[pousr]_|github_pat_|sk-(?:live|proj)-)[a-z0-9_-]{20,}|"
                         r"(?m:^\s*(?:FI_API_KEY|FI_SECRET_KEY)\s*=\s*[a-z0-9_-]{8,}))")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(z.namelist() == sorted(MEMBERS) and z.comment == b"", "Invalid ZIP entries")
        for item in z.infolist():
            name = item.filename
            path = PurePosixPath(name)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in name
                    and ":" not in name and item.external_attr >> 16 == 0o100644
                    and item.file_size == len(expected[name]) and item.extra == b""
                    and item.compress_type == zipfile.ZIP_STORED
                    and item.date_time == (2026, 12, 30, 0, 0, 0), "Unsafe ZIP member")
            content = z.read(item)
            require(content == expected[name], "ZIP drift " + name)
            if not name.endswith(".png"):
                require(not private.search(content.decode("utf-8")), "Private material " + name)
        require(z.testzip() is None and blob == archive(expected), "Non-canonical ZIP")
