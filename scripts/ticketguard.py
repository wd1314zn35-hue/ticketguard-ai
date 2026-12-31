"""Process new UTF-8 tickets (one per line) or run the reviewed synthetic cases."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.benchmark import target, tickets
from src.eval_tracer import ExportError, jsonl, observe_from_env
from src.jobs import run_job
from src.omega_bridge import evaluate
from src.triage_router import intake


def _read_lines() -> list[str]:
    rows = []
    while True:
        raw = sys.stdin.buffer.readline(16386)
        if not raw:
            break
        if len(rows) >= 256 or len(raw) > 16385:
            raise ValueError("Batch too large")
        rows.append(raw.rstrip(b"\r\n").decode("utf-8-sig", errors="replace"))
    if not rows:
        raise ValueError("Empty batch")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--benchmark", action="store_true")
    mode.add_argument("--job", metavar="NAME", help="Seal a fresh batch to a local checkpoint")
    mode.add_argument("--resume", metavar="NAME", help="Continue an existing sealed batch")
    parser.add_argument("--pause-after", type=int, metavar="N", help="Pause after N committed tickets")
    parser.add_argument("--omega", action="store_true", help="Require official Omega tool evaluation")
    parser.add_argument("--bundle", type=Path, help="Local verified Omega release tarball, implies --omega")
    args = parser.parse_args()
    bundle = args.bundle or (ROOT / "vendor/omega-cli-1.17.0.tar.gz" if args.omega else None)
    if args.pause_after is not None and not (args.job or args.resume):
        raise ValueError("Pause requires a job")
    if args.job or args.resume:
        if os.environ.get("TICKETGUARD_TRACE", "offline") != "offline":
            raise ValueError("Durable replay is offline only")
        texts = None if args.resume else _read_lines()
        rows, done = run_job(Path.cwd(), args.job or args.resume, texts,
                             pause_after=args.pause_after, bundle=bundle)
        if not done:
            print(f"PAUSED completed={len(rows)} canSubmit=false", file=sys.stderr)
            return 0
    else:
        corpus = tickets() if args.benchmark else []
        texts = [r["text"] for r in corpus] if corpus else _read_lines()
        omega = evaluate([intake(s) for s in texts], bundle) if bundle else []
        rows = []
        for i, text in enumerate(texts):
            row = observe_from_env(text, i + 1, target(corpus[i]) if corpus else None)
            if bundle:
                row["omega"] = omega[i]
            rows.append(row)
    sys.stdout.buffer.write(jsonl(rows))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ExportError:
        print("Trace export not confirmed. Check credentials and collector settings privately.", file=sys.stderr)
        sys.exit(3)
    except Exception:
        print("Cannot process request. Check UTF-8 input, batch size, job state and runtime.", file=sys.stderr)
        sys.exit(2)
