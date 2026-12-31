"""Exercise the public artifact from an isolated directory, including adversarial ZIPs."""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import zipfile

import pytest

from scripts import build_release as build
from src.benchmark import ROOT, count_echoes, tickets


@pytest.fixture(scope="module")
def release():
    expected = build.public_files(build.products())
    packaged = ROOT / build.ARCHIVE
    raw = packaged.read_bytes() if packaged.is_file() else build.archive(expected)
    return expected, raw


def test_archive_cold_extract(work, clean_env, release):
    expected, raw = release
    build.audit_zip(raw, expected)
    assert len(expected) == len(build.MEMBERS)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist():
            path = (work / info.filename).resolve()
            assert work in path.parents
            path.parent.mkdir(exist_ok=True,parents=True)
            with path.open("xb") as handle:
                handle.write(z.read(info))
    assert not (work / "vendor").exists()
    assert not (work / "scripts/workspace_guard.py").exists()
    check = subprocess.run([sys.executable, "-I", "-B", str(work / "scripts/verify_w45_future_agi.py"),
                            "--self-test"],cwd=work,env=clean_env,capture_output=True,timeout=60)
    assert check.returncode == 0, check.stderr.decode(errors="replace")
    value = json.loads(check.stdout)
    assert not value["canSubmit"] and not value["desk"]["jsErrors"]
    assert value["outputs"][build.ARCHIVE] == build.digest(raw)
    assert {p.relative_to(work).as_posix() for p in work.rglob("*") if p.is_file()} == set(expected)
    fresh = b"Please track my order, mail dummy@example.invalid.\n"
    entry = work / "scripts/ticketguard.py"
    result = subprocess.run([sys.executable, "-I", "-B", str(entry)], cwd=work,
                            env=clean_env, input=fresh, capture_output=True, timeout=15)
    assert result.returncode == 0 and not result.stderr
    assert json.loads(result.stdout)["queue"] == "SHIPPING_ORDER"
    assert b"example.invalid" not in result.stdout
    # Negative controls stay inside the disposable extraction. Both must fail
    # before the packed verifier can claim a successful run.
    extra = work / "tests/unlisted.log"
    extra.write_bytes(b"negative control")
    changed = subprocess.run([sys.executable, "-I", "-B", str(work/"scripts/verify_w45_future_agi.py"),
                              "--check"], cwd=work, env=clean_env, capture_output=True, timeout=20)
    assert changed.returncode == 1 and b"residue" in changed.stderr
    extra.unlink()
    trace = work / "reports/eval_traces.jsonl"
    trace.write_bytes(trace.read_bytes() + b"{}\n")
    changed = subprocess.run([sys.executable, "-I", "-B", str(work/"scripts/verify_w45_future_agi.py"),
                              "--self-test"], cwd=work, env=clean_env, capture_output=True, timeout=30)
    assert changed.returncode == 1 and b"Rebuild differs" in changed.stderr


@pytest.mark.parametrize("attack",["../outside",".env","tests/stray.pyc","node_modules/vendor.js",
                                   "dist/copy.zip","vendor/module.tgz","docs/.cache/index"])
def test_deny_archive_additions(release,attack):
    expected, _ = release
    with pytest.raises(ValueError):
        build.audit_zip(build.archive({**expected,attack:b"unapproved"}),expected)


def test_deny_mutation_or_private_material(release):
    expected, raw = release
    with pytest.raises(ValueError):
        build.audit_zip(raw + b"appendix", expected)
    for unsafe in [b"x:" + b"/" + b"synthetic/fake",b"-----BEGIN " + b"PRIVATE KEY-----",
                   b"ghp_" + b"A"*24]:
        files = {**expected, "README.md":unsafe}
        with pytest.raises(ValueError):
            build.audit_zip(build.archive(files),files)


def test_publishable_boundary_and_hashes(release):
    expected, raw = release
    assert build.manifest({k:v for k,v in expected.items() if k!="SHA256SUMS"}) == expected["SHA256SUMS"]
    assert "MIT License" in expected["LICENSE"].decode()
    assert {".env", ".env.*", "jobs/", "vendor/", "*.key", "*.log"} <= set(
        expected[".gitignore"].decode().splitlines())
    assert b"PK" == raw[:2]
    assert all(not part.startswith((".git/",".env","vendor/","jobs/")) for part in expected)
    assert all(str(ROOT).encode() not in b and ROOT.as_posix().encode() not in b for b in expected.values())
    fields = [p for r in tickets() for p in r["pii"]]
    for name in [*build.OUTPUTS, "evidence/omega_eval.json"]:
        if name != build.DESK:
            assert count_echoes(fields,expected[name].decode()) == 0


def test_desk_source_partition_and_prompt(release):
    expected, _ = release
    html = expected[build.DESK].decode()
    block = re.search(r'<script type="application/json" id="payload">(.*?)</script>',html,re.S)[1]
    assert "<" not in block
    data = json.loads(block)
    assert data["speech"] == expected[build.SCRIPT].decode()
    assert not data["canSubmit"] and len(data["tickets"]) == 80
    assert "02:30" in data["speech"]
    spoken = [w for line in data["speech"].splitlines()[3:] if not line[:1].isdigit() for w in line.split()]
    assert 280 <= len(spoken) <= 345
    for row, original in zip(data["tickets"],tickets(),strict=True):
        source = row.pop("source")
        assert "".join(t[0] for t in source) == original["text"]
        assert sorted(m["value"] for m in original["pii"]) == sorted(t[0] for t in source if t[1])
        assert row["id"] == original["id"]
        assert not row["record"]["actions"] and not row["record"]["canSubmit"]
    fields = [p for r in tickets() for p in r["pii"]]
    assert count_echoes(fields, json.dumps(data,ensure_ascii=False)) == 0
    assert "#EDF2FF" in html and "connect-src 'none'" in html
