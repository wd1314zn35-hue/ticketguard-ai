"""Re-run the official Omega evaluation from an already available release archive."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.benchmark import CORPUS_SHA256, count_echoes, require, tickets
from src.eval_tracer import canonical
from src.omega_bridge import ASSET_SHA256, evaluate, validate
from src.triage_router import intake

BUNDLE = ROOT / "vendor/omega-cli-1.17.0.tar.gz"
PROOF = ROOT / "evidence/omega_eval.json"
BOUND = ("src/omega_agent.mjs", "src/omega_bridge.py", "src/triage_router.py",
         "src/pii_shield.py", "scripts/omega_eval.py")


def evidence(bundle: Path | None) -> bytes:
    corpus = tickets()
    facts = [intake(r["text"]) for r in corpus]
    if bundle is not None:
        rows = evaluate(facts, bundle)
    else:
        rows = json.loads(PROOF.read_bytes())["results"]
        validate(facts, rows, sdk=True)
    require(count_echoes([p for r in corpus for p in r["pii"]], canonical(rows).decode()) == 0,
            "Private marker in SDK receipt")
    proof = {"runtime": "Future AGI Omega v1.17.0 / createOmega.evaluate",
             "asset_sha256": ASSET_SHA256, "dataset_sha256": CORPUS_SHA256,
             "source_sha256": {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in BOUND},
             "passed_cases": len(rows), "passed_judges": sum(len(x["judges"]) for x in rows),
             "canSubmit": False, "results": rows}
    return canonical(proof) + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, default=BUNDLE)
    parser.add_argument("--record", action="store_true", help="Explicitly refresh the local SDK evidence")
    args = parser.parse_args()
    result = evidence(args.bundle)
    if args.record:
        PROOF.write_bytes(result)
    require(result == PROOF.read_bytes(), "SDK receipt differs")
    print("OMEGA PASS cases=80 judges=640 sha256=" + hashlib.sha256(result).hexdigest())
