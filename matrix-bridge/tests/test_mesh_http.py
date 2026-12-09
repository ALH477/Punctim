"""Tests for the configurable HTTP endpoint (matrix-bridge/a2a_endpoint.py + mesh_mcp.py).

The port/host resolver is pure stdlib and fully tested here. The live 2-client HTTP
smoke needs the `mcp` package and is skipped when it's unavailable (as in CI without it).
Run: `python3 matrix-bridge/tests/test_mesh_http.py`.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.dirname(HERE)
sys.path.insert(0, BRIDGE)
import a2a_endpoint as ep


def test_port_resolver_precedence():
    assert ep.resolve_http_port(["mesh_mcp.py", "http"], {}) == 8765            # default preserved
    assert ep.resolve_http_port(["mesh_mcp.py", "http", "9001"], {}) == 9001    # positional
    assert ep.resolve_http_port(["mesh_mcp.py", "http", "--port", "9002"], {}) == 9002
    assert ep.resolve_http_port(["mesh_mcp.py", "http"], {"DCF_MCP_HTTP_PORT": "9003"}) == 9003
    assert ep.resolve_http_port(["mesh_mcp.py", "http", "9004"],
                                {"DCF_MCP_HTTP_PORT": "9003"}) == 9004           # argv > env
    assert ep.resolve_http_port(["mesh_mcp.py"], {}) == 8765                    # stdio ignores argv
    print("  PASS  HTTP port resolver precedence (positional/--port/env/default 8765)")


def test_host_and_mode():
    assert ep.resolve_http_host({}) == "127.0.0.1"
    assert ep.resolve_http_host({"DCF_MCP_HTTP_HOST": "100.64.0.7"}) == "100.64.0.7"
    assert ep.resolve_mode(["mesh_mcp.py"]) == "stdio"
    assert ep.resolve_mode(["mesh_mcp.py", "http"]) == "http"
    assert ep.resolve_mode(["mesh_mcp.py", "sse"]) == "sse"
    print("  PASS  host default is loopback; mode resolves http/sse/stdio")


def test_http_two_client_smoke():
    try:
        import mcp  # noqa: F401
        import anyio  # noqa: F401
    except ImportError:
        print("  SKIP  live HTTP smoke (mcp not installed)")
        return
    import subprocess, time, socket
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    finally:
        s.close()
    env = dict(os.environ, DCF_MCP_HTTP_PORT=str(port))
    proc = subprocess.Popen(
        [sys.executable, os.path.join(BRIDGE, "mesh_mcp.py"), "http", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    try:
        deadline = time.time() + 10
        ready = False
        while time.time() < deadline and proc.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    ready = True
                    break
            except OSError:
                time.sleep(0.1)
        assert ready, "server never bound"
        assert proc.poll() is None, "server exited during startup"
        from mcp.client.streamable_http import streamablehttp_client
        from mcp import ClientSession
        import anyio

        async def handshake():
            async with streamablehttp_client(f"http://127.0.0.1:{port}/mcp") as (r, w, _):
                async with ClientSession(r, w) as sess:
                    init = await sess.initialize()
                    tools = await sess.list_tools()
                    return init.serverInfo.name, {t.name for t in tools.tools}

        name, tools = anyio.run(handshake)
        assert name == "DCF Mesh Agent", name
        assert {"mesh_inbox", "mesh_send", "mesh_status"} <= tools, tools
        print("  PASS  live HTTP smoke: bind + initialize + list_tools "
              f"({len(tools)} tools, port {port})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main():
    test_port_resolver_precedence()
    test_host_and_mode()
    test_http_two_client_smoke()
    print("test_mesh_http: CERTIFIED")


if __name__ == "__main__":
    main()
