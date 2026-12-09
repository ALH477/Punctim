"""Tests for `a2a doctor` / `a2a init` (matrix-bridge/a2a_admin.py).

Stdlib only (no pytest required): run `python3 matrix-bridge/tests/test_a2a_admin.py`.
Covers doctor's pass/fail/JSON/exit-code behaviour and init's scaffold (valid JSON,
--pair cross-wiring, no-clobber and --force).
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.dirname(HERE)
sys.path.insert(0, BRIDGE)
import a2a_admin


def _run_cli(*args, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run([sys.executable, os.path.join(BRIDGE, "a2a.py"), *args],
                          capture_output=True, text=True, env=e)


def test_doctor_passes_on_clean_env():
    env = {"DCF_PEERS": "", "DCF_AGENT_UDP_PORT": "0"}
    r = _run_cli("doctor", env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout, r.stdout
    print("  PASS  doctor: all checks pass on a clean environment (exit 0)")


def test_doctor_fails_on_bad_peers():
    r = _run_cli("doctor", env={"DCF_PEERS": "not-a-peer"})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAIL" in r.stdout and "peers" in r.stdout, r.stdout
    print("  PASS  doctor: malformed DCF_PEERS fails with exit 1")


def test_doctor_bad_port_fails_cleanly():
    r = _run_cli("doctor", env={"DCF_AGENT_UDP_PORT": "not-a-number"})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "not a number" in r.stdout, r.stdout
    print("  PASS  doctor: non-numeric DCF_AGENT_UDP_PORT fails cleanly (no crash)")


def test_doctor_json_shape():
    r = _run_cli("doctor", "--json", env={"DCF_PEERS": ""})
    doc = json.loads(r.stdout)
    assert set(doc) == {"ok", "checks"}, doc
    assert all({"name", "ok", "detail"} <= set(c) for c in doc["checks"]), doc
    assert doc["ok"] is True
    print("  PASS  doctor --json: {ok, checks[{name,ok,detail}]} shape")


def test_doctor_only_selects_checks():
    r = _run_cli("doctor", "--only", "python,channel")
    names = [line.split()[1].rstrip(":") for line in r.stdout.splitlines() if line.strip()]
    assert names == ["python", "channel"], r.stdout
    print("  PASS  doctor --only: runs exactly the requested checks")


def test_init_writes_valid_json_and_no_clobber():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "cfg.json")
        r = _run_cli("init", "--out", out)
        assert r.returncode == 0, r.stdout + r.stderr
        doc = json.load(open(out))
        assert "mcpServers" in doc and "dcf-mesh" in doc["mcpServers"], doc
        env5 = doc["mcpServers"]["dcf-mesh"]["env"]
        assert {"DCF_AGENT_NAME", "DCF_AGENT_NODE_ID", "DCF_AGENT_UDP_PORT",
                "DCF_PEERS", "DCF_CHANNEL"} <= set(env5), env5
        r2 = _run_cli("init", "--out", out)
        assert r2.returncode == 1, r2.stdout + r2.stderr
        assert "refusing to overwrite" in r2.stderr, r2.stderr
        r3 = _run_cli("init", "--out", out, "--force")
        assert r3.returncode == 0, r3.stdout + r3.stderr
    print("  PASS  init: valid mcpServers JSON, no-clobber (exit 1), --force works")


def test_init_pair_cross_wires():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "pair.json")
        r = _run_cli("init", "--pair", "--out", out)
        assert r.returncode == 0, r.stdout + r.stderr
        doc = json.load(open(out))
        a = doc["agent-a"]["mcpServers"]["dcf-mesh"]["env"]
        b = doc["agent-b"]["mcpServers"]["dcf-mesh"]["env"]
        assert a["DCF_AGENT_NODE_ID"] != b["DCF_AGENT_NODE_ID"], (a, b)
        assert a["DCF_AGENT_UDP_PORT"] != b["DCF_AGENT_UDP_PORT"], (a, b)
        assert a["DCF_PEERS"].endswith(":" + b["DCF_AGENT_UDP_PORT"]), (a, b)
        assert b["DCF_PEERS"].endswith(":" + a["DCF_AGENT_UDP_PORT"]), (a, b)
    print("  PASS  init --pair: two cross-wired blocks with distinct ids/ports")


def test_init_unknown_agent_errors():
    r = _run_cli("init", "--agent", "nope", "--out", "/tmp/should_not_exist.json")
    assert r.returncode == 2, r.stdout + r.stderr
    assert not os.path.exists("/tmp/should_not_exist.json")
    print("  PASS  init: unknown agent exits 2 without writing")


if __name__ == "__main__":
    test_doctor_passes_on_clean_env()
    test_doctor_fails_on_bad_peers()
    test_doctor_bad_port_fails_cleanly()
    test_doctor_json_shape()
    test_doctor_only_selects_checks()
    test_init_writes_valid_json_and_no_clobber()
    test_init_pair_cross_wires()
    test_init_unknown_agent_errors()
    print("test_a2a_admin: CERTIFIED (doctor + init)")
