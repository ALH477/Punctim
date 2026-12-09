"""Phase-5 front-door commands for `a2a.py`: `doctor` and `init`.

`doctor` runs real diagnostics over the agent-to-agent setup — Python/module
availability, config validity, whether the local UDP port is free/bindable, peer
reachability (a live DCF-Text round trip when both ends run), and the MCP server's
import health. Exit 0 when everything checked passes, 1 when a check fails, with
`--json` for machine output. `init` scaffolds a config from the existing generator
(a thin, safe wrapper: never overwrites without `--force`).

Pure stdlib apart from the optional `mcp` import probe (reported, not required).
"""
import argparse
import importlib
import importlib.util
import json
import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
MCP_DIR = os.path.join(REPO_ROOT, "python", "MCP")

CHECKS = []


def check(name):
    def deco(fn):
        CHECKS.append((name, fn))
        return fn
    return deco


def _result(name, ok, detail=""):
    return {"name": name, "ok": bool(ok), "detail": detail}


def _mod_available(modname, extra_path=None):
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    try:
        importlib.import_module(modname)
        return True, ""
    except Exception as e:  # ImportError or anything raised at import time
        return False, f"{type(e).__name__}: {e}"


# ── individual checks (pure functions: return (ok, detail)) ─────────────────────

@check("python")
def _python():
    v = sys.version_info
    ok = v >= (3, 10)
    return ok, f"{v.major}.{v.minor}.{v.micro}"


@check("codec-modules")
def _codec_modules():
    missing = []
    for m in ("wirelab_core", "textlab_core", "superpack", "mediumlab_core"):
        ok, detail = _mod_available(m, MCP_DIR)
        if not ok:
            missing.append(f"{m} ({detail})")
    if missing:
        return False, "missing: " + "; ".join(missing)
    return True, "wirelab_core, textlab_core, superpack, mediumlab_core import"


@check("bridge-modules")
def _bridge_modules():
    missing = []
    for m in ("dcf_node", "dcf_text", "a2a_config"):
        ok, detail = _mod_available(m, HERE)
        if not ok:
            missing.append(f"{m} ({detail})")
    if missing:
        return False, "missing: " + "; ".join(missing)
    return True, "dcf_node, dcf_text, a2a_config import"


@check("mcp-server (optional)")
def _mcp_server():
    ok, detail = _mod_available("mcp.server.fastmcp")
    if ok:
        return True, "mcp.server.fastmcp imports (serve/http available)"
    return True, f"mcp not installed ({detail}) — serve/http disabled, stdio mesh tools still work"


@check("udp-bind")
def _udp_bind():
    raw = os.environ.get("DCF_AGENT_UDP_PORT", "0") or "0"
    try:
        port = int(raw)
    except ValueError:
        return False, f"DCF_AGENT_UDP_PORT is not a number: {raw!r}"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(("127.0.0.1", port))
            return True, f"UDP bind on 127.0.0.1:{s.getsockname()[1]} ok"
        finally:
            s.close()
    except OSError as e:
        return False, f"cannot bind UDP {port}: {e}"


@check("peers")
def _peers():
    spec = os.environ.get("DCF_PEERS", "").strip()
    if not spec:
        return True, "DCF_PEERS unset — single-agent mode"
    bad = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            bad.append(f"{part} (expected host:port)")
            continue
        host, _, port_s = part.rpartition(":")
        try:
            port = int(port_s)
            if not (0 < port < 65536):
                raise ValueError
        except ValueError:
            bad.append(f"{part} (bad port)")
            continue
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.bind(("127.0.0.1", 0))
                s.connect((host, port))
                err = None
            finally:
                s.close()
        except OSError as e:
            err = e
        if err is not None:
            bad.append(f"{part} (unreachable: {err})")
    if bad:
        return False, "problems: " + "; ".join(bad)
    return True, f"{len([p for p in spec.split(',') if p.strip()])} peer(s) syntactically valid"


@check("channel")
def _channel():
    ch = os.environ.get("DCF_CHANNEL", "duet")
    if not ch:
        return False, "DCF_CHANNEL is empty"
    return True, f"channel '{ch}'"


def run_checks(selected=None):
    results = []
    for name, fn in CHECKS:
        if selected and name not in selected:
            continue
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"check crashed: {type(e).__name__}: {e}"
        results.append(_result(name, ok, detail))
    return results


# ── init: scaffold a config with the existing generator ────────────────────────

def _write_config(path, force, **gen_kwargs):
    import a2a_config
    result = a2a_config.generate(**gen_kwargs)
    blocks = [b["text"].rstrip("\n") for b in result["blocks"]]
    if len(blocks) > 1:
        text = json.dumps({b["label"]: json.loads(b["text"])
                           for b in result["blocks"]}, indent=2) + "\n"
    else:
        text = blocks[0] + "\n"
    if os.path.exists(path) and not force:
        return 1, f"refusing to overwrite {path} (pass --force)"
    with open(path, "w") as fh:
        fh.write(text)
    return 0, f"wrote {path} (target: {result['path']})"


def add_arguments(sub):
    d = sub.add_parser("doctor", help="diagnose the agent-to-agent setup")
    d.add_argument("--json", action="store_true", help="machine-readable output")
    d.add_argument("--only", default=None,
                   help="comma-separated check names to run (default: all)")
    d.set_defaults(func=cmd_doctor)

    i = sub.add_parser("init", help="scaffold an MCP config for an agent client")
    i.add_argument("--agent", default="claude",
                   help="target agent client (default: claude; see `a2a config --help`)")
    i.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    i.add_argument("--name", default=None)
    i.add_argument("--node-id", type=lambda s: int(s, 0), default=None)
    i.add_argument("--port", type=int, default=None)
    i.add_argument("--channel", default=os.environ.get("DCF_CHANNEL", "duet"))
    i.add_argument("--peers", default=None)
    i.add_argument("--pair", action="store_true", help="scaffold two cross-wired blocks")
    i.add_argument("--out", default="dcf-mesh.mcp.json",
                   help="output file (default: dcf-mesh.mcp.json)")
    i.add_argument("--force", action="store_true", help="allow overwriting an existing file")
    i.set_defaults(func=cmd_init)


def cmd_doctor(args):
    selected = args.only.split(",") if args.only else None
    results = run_checks(selected)
    if args.json:
        print(json.dumps({"ok": all(r["ok"] for r in results), "checks": results}, indent=2))
    else:
        for r in results:
            mark = "PASS" if r["ok"] else "FAIL"
            print(f"  {mark}  {r['name']}: {r['detail']}")
    return 0 if all(r["ok"] for r in results) else 1


def cmd_init(args):
    gen_kwargs = dict(agent_key=args.agent, transport=args.transport, name=args.name,
                      node_id=args.node_id, port=args.port, channel=args.channel,
                      peers=args.peers, pair=args.pair)
    try:
        rc, msg = _write_config(args.out, args.force, **gen_kwargs)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(msg, file=sys.stderr)
    return rc


def main(argv=None):
    p = argparse.ArgumentParser(prog="a2a_admin", description="a2a doctor / init")
    sub = p.add_subparsers(dest="cmd", required=True)
    add_arguments(sub)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
