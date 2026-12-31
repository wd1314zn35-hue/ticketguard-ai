"""Offline CPU verification. No hidden network, browser, account, or service setup."""
from __future__ import annotations

import argparse
from importlib.util import find_spec
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
ENTRY = Path(__file__).resolve()
sys.path.insert(0, str(ROOT))


def offline(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise PermissionError("Offline verification forbids networking")
    if event in ("webbrowser.open", "os.startfile", "os.startfile/2", "os.system"):
        raise PermissionError("Offline verification forbids launchers")


sys.addaudithook(offline)
from src.benchmark import require
from src.eval_tracer import canonical
from scripts import build_release as build, omega_eval

PORTABLE = (ROOT / "PORTABLE.json").is_file()
if PORTABLE:
    require(build.source("PORTABLE.json") == build.PORTABLE_MARKER, "Invalid package marker")
    require(not (ROOT / "scripts/workspace_guard.py").exists(), "Ambiguous distribution")
else:
    from scripts import workspace_guard as local

LOCAL_REPORT = "reports/verification.json"
MANIFEST = "SHA256SUMS"


def isolated_env():
    allowed = ("SystemRoot", "WINDIR", "SystemDrive", "PATH", "LANG", "PATHEXT")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env.update(TICKETGUARD_TRACE="offline", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", CUDA_VISIBLE_DEVICES="-1",
               NODE_DISABLE_COMPILE_CACHE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    return env


def run_json(command, timeout=180):
    proc = subprocess.run(command, cwd=ROOT, env=isolated_env(), capture_output=True, timeout=timeout)
    if proc.returncode != 0:
        # Only these fixed verifier commands can reach this diagnostic. No tickets read from stdin.
        sys.stderr.buffer.write((proc.stdout + proc.stderr)[-3000:])
        raise ValueError("Isolated verification failed")
    return json.loads(proc.stdout)


def worker(mode, python=None, bundle=None):
    cmd = [str(python or sys.executable), "-I", "-B", "-X", "utf8", str(ENTRY), mode]
    if bundle is not None:
        cmd += ["--bundle", str(bundle)]
    return run_json(cmd)


def check_desk(full=False):
    program = ROOT / "tests/desk_check.cjs"
    page = ROOT / build.DESK
    node = shutil.which("node")
    require(bool(node), "Node is missing")
    cmd = [node, "--permission", "--allow-fs-read=" + str(program), "--allow-fs-read=" + str(page),
           str(program), str(page)]
    if full:
        cmd.append("--texts")
    result = run_json(cmd, timeout=40)
    require(result["tickets"] == result["receipts"] == 80 and result["keyboard"] >= 165
            and result["clipboardPaths"] == 3 and result["filters"] == 3 and result["jsErrors"] == 0
            and result["externalLinks"] == 0 and result["browser"] is False, "Desk regression")
    if full:
        result["layout"] = local.local_layout(result.pop("texts"))
        result["parse5_errors"] = local.parse_desk(isolated_env())
    return result


def suite():
    import pytest

    class Counts:
        passed = failed = skipped = collected = 0

        def pytest_collection_finish(self, session):
            self.collected = len(session.items)

        def pytest_collectreport(self, report):
            self.failed += int(report.failed)
            self.skipped += int(report.skipped)

        def pytest_runtest_logreport(self, report):
            self.passed += int(report.when == "call" and report.passed and not hasattr(report, "wasxfail"))
            self.skipped += int(report.skipped or hasattr(report, "wasxfail"))
            self.failed += int(report.failed)

    record = Counts()
    # Keep raw test output for failures only, with counts from the pytest plugin.
    import contextlib
    from io import StringIO
    out = StringIO()
    with contextlib.redirect_stdout(out):
        rc = pytest.main(["-p", "no:cacheprovider", "-p", "no:tmpdir", "-p", "no:logging",
                          "--capture=sys", "--tb=short", "-q", "--rootdir=" + str(ROOT),
                          "--confcutdir=" + str(ROOT / "tests"), str(ROOT / "tests")], plugins=[record])
    if rc or record.skipped or record.failed or record.passed != record.collected or record.passed < 215:
        print(out.getvalue()[-3000:], file=sys.stderr)
        raise ValueError("All discovered tests must pass")
    return {"collected": record.collected, "passed": record.passed, "failed": record.failed,
            "skipped": record.skipped, "exit": int(rc)}


def fresh(bundle=None):
    public = build.public_files(build.products())
    for name, content in public.items():
        if PORTABLE or name not in ("PORTABLE.json", MANIFEST):
            require(build.source(name) == content, "Rebuild differs " + name)
    blob = build.archive(public)
    build.audit_zip(blob, public)
    if not PORTABLE:
        require(blob == build.source(build.ARCHIVE), "Release ZIP differs")
    if bundle is not None:
        require(omega_eval.evidence(bundle) == public["evidence/omega_eval.json"], "Omega drift")
    return {name: build.digest(public[name]) for name in (*build.OUTPUTS, "evidence/omega_eval.json",
                                                           MANIFEST)} | {build.ARCHIVE: build.digest(blob)}


def snapshot(provisional=False):
    """Read actual inventory. Never follow unreviewed links or traverse job data."""
    wanted = set(build.MEMBERS if PORTABLE else (*build.PUBLIC, *build.OUTPUTS, build.ARCHIVE,
                                               *local.LOCAL, LOCAL_REPORT, MANIFEST))
    observed, dirs, unavailable, extra = {}, set(), [], set()
    expected_dirs = {str(Path(name).parent).replace("\\", "/") for name in wanted} - {"."}
    for directory in [".", *sorted(expected_dirs)]:
        folder = ROOT / directory
        require(folder.is_dir() and folder.resolve() == folder, "Unexpected inventory path")
        for p in folder.iterdir():
            rel = p.relative_to(ROOT).as_posix()
            if PORTABLE and rel == ".git":
                continue
            require(not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(),
                    "Unexpected link in delivery tree")
            if rel == "jobs" and p.is_dir():
                continue
            if PORTABLE and rel == "vendor" and p.is_dir():
                continue
            if p.is_dir():
                if rel not in expected_dirs:
                    try:
                        next(p.iterdir(), None)
                    except PermissionError:
                        unavailable.append(rel)
                        continue
                dirs.add(rel)
            else:
                if rel not in wanted:
                    extra.add(rel)
                else:
                    observed[rel] = build.digest(build.source(rel))
    extra.update(dirs - expected_dirs)
    missing = wanted - set(observed)
    if provisional:
        missing -= {LOCAL_REPORT, MANIFEST}
    require(not missing and not (expected_dirs - dirs), "Missing workspace entries")
    require(not extra, "Visible workspace residue count " + str(len(extra)))
    return observed, sorted(unavailable), len(extra)


def workspace_files():
    names = (*build.PUBLIC, *build.OUTPUTS, *local.LOCAL, LOCAL_REPORT, build.ARCHIVE)
    return {n: build.source(n) for n in names}


def save(name, data):
    from src.staging import staging
    dest = ROOT / name
    require(dest.resolve() == dest and ROOT in dest.parents, "Output outside release")
    dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        require(dest.is_file() and dest.stat().st_nlink == 1, "Unsafe output")
        if dest.read_bytes() == data:
            return
    with staging() as temp:
        new = temp / "payload"
        new.write_bytes(data)
        os.replace(new, dest)


def run_checks(bundle, writing=False):
    upstream = None if PORTABLE else local.upstream()
    if writing:
        require(not PORTABLE, "Build is local only")
        products = build.products()
        files = build.public_files(products)
        blob = build.archive(files)
        build.audit_zip(blob, files)
        for name, data in products.items():
            save(name, data)
        save(build.ARCHIVE, blob)
    before, denied, _ = snapshot(provisional=writing)
    require(not PORTABLE or not denied, "Cannot verify entire portable package")
    if not writing and not PORTABLE:
        require(build.manifest(workspace_files()) == build.source(MANIFEST), "Workspace manifest drift")
    hashes = worker("--cold", bundle=bundle)
    require(hashes == worker("--cold", bundle=bundle), "Cold replay mismatch")
    runner = Path(sys.executable)
    if not find_spec("pytest") and not PORTABLE:
        runner = local.TEST_PYTHON
    require(runner.is_file(), "pytest interpreter missing")
    tests = worker("--tests", python=runner)
    desk = check_desk(full=not PORTABLE)
    stats = json.loads(build.source("reports/benchmark.json"))
    result = {
        "scope": "portable" if PORTABLE else "local", "canSubmit": False, "offline": True,
        "cold_starts": 2, "byte_identical": True, "sha256": hashes, "pytest": tests,
        "omega": "executed_twice" if bundle else "stored_receipt_and_policy_parity",
        "sdk_passed": json.loads(build.source("evidence/omega_eval.json"))["passed_cases"],
        "desk": desk, "archive_isolated": True, "upstream": upstream,
        "metrics": {k: stats[k] for k in ("macro_f1", "adversarial_blocked", "pii_echoes",
                    "pii_fields", "priority_matches", "deterministic_rows", "guards_passed")},
    }
    if not PORTABLE:
        require(upstream == local.upstream(), "Upstream changed during verification")
        result["omega_resume"] = local.resume_check(bundle)
    after, uncertain, extras = snapshot(provisional=writing)
    require(before == after and denied == uncertain, "Workspace drift or verification residue")
    result["residue_scope"] = "visible extra files and folders plus new verification residue"
    result["residue"] = extras + len(set(uncertain) - set(denied))
    result["inaccessible_directories"] = uncertain
    result["workspace_residue_minimum"] = len(uncertain) + extras
    result["status"] = "PASS" if not uncertain else "CHECKS_PASSED_WORKSPACE_UNVERIFIED"
    if writing:
        save(LOCAL_REPORT, canonical(result) + b"\n")
        save(MANIFEST, build.manifest(workspace_files()))
        snapshot()
    elif not PORTABLE:
        recorded = json.loads(build.source(LOCAL_REPORT))
        # Removal of an inaccessible pre-build directory is an improvement. No
        # new inaccessible entry may pass by hiding behind this exception.
        require(set(uncertain) <= set(recorded["inaccessible_directories"]), "Unverified new directory")
        for key in ("inaccessible_directories", "workspace_residue_minimum", "status"):
            recorded[key] = result[key]
        require(recorded == result, "Verification report drift")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    for name in ("--check", "--build", "--self-test", "--cold", "--tests"):
        actions.add_argument(name, action="store_true")
    parser.add_argument("--bundle", type=Path, help="Offline Omega release for the portable package")
    options = parser.parse_args()
    bundle = options.bundle.resolve() if options.bundle else (None if PORTABLE else omega_eval.BUNDLE)
    if options.tests:
        value = suite()
    elif options.cold:
        value = fresh(bundle)
    elif options.self_test:
        value = {"outputs": fresh(None), "desk": check_desk(), "canSubmit": False}
    else:
        value = run_checks(bundle, options.build)
    sys.stdout.buffer.write(canonical(value) + b"\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("Verification failed", type(exc).__name__, str(exc)[:300], file=sys.stderr)
        sys.exit(1)
