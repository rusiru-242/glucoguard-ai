"""scripts/smoke_test_deploy.py against a live uvicorn server (fixture models, SQLite, a stub
frontend build, a small rate limit), plus its failure reporting."""

from __future__ import annotations

import importlib.util
import socket
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
import uvicorn

from backend.app.main import create_app
from backend.app.services.registry import ModelRegistry, ModulePaths
from shared.utilities.paths import get_project_root
from tests.backend.conftest import make_settings

SCRIPT = get_project_root() / "scripts" / "smoke_test_deploy.py"
INDEX = '<!doctype html><title>GlucoGuard AI</title><div id="root"></div>'


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("smoke_test_deploy", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up while it executes
    spec.loader.exec_module(mod)
    return mod


smoke = _load()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def server(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> Iterator[str]:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX, encoding="utf-8")
    settings = make_settings(
        tmp_path / "api",
        frontend_dist=dist,
        cors_origins="",
        public_demo=True,
        rate_limit_enabled=True,
        rate_limit_per_minute=30,
    )
    app = create_app(settings, registry=registry, module_paths=module_paths)
    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    end = time.monotonic() + 30
    while not srv.started:
        assert time.monotonic() < end, "server did not start"
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.should_exit = True
        thread.join(timeout=30)


def test_all_checks_pass_against_a_live_server(
    server: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = smoke.main([server, "--wait-ready", "30", "--expect-demo-notice", "--burst-max", "60"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "8/8 checks passed" in out
    assert "PASS rate-limit: 429 after" in out
    assert "notice column" in out
    assert "FAIL" not in out


def test_failures_are_reported_and_exit_1(
    server: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(smoke.API_HEADERS, "x-frame-options", "SAMEORIGIN")
    code = smoke.main([server, "--skip-burst"])
    out = capsys.readouterr().out
    assert code == 1
    assert "FAIL security-headers: x-frame-options: 'DENY', expected 'SAMEORIGIN'" in out
    assert "6/7 checks passed" in out


def test_unreachable_server_fails_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    code = smoke.main([f"http://127.0.0.1:{_free_port()}", "--skip-burst", "--timeout", "2"])
    out = capsys.readouterr().out
    assert code == 1 and "0/7 checks passed" in out


def test_rejects_non_http_urls() -> None:
    with pytest.raises(SystemExit):
        smoke.main(["file:///etc/passwd"])


# ------------------------------------------------------------------ API and frontend apart
def _static_frontend(api_origin: str) -> tuple[str, object]:
    """A stub of the Vercel site: index.html with its <meta> CSP and the header CSP."""
    import http.server

    csp = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        f"connect-src 'self' {api_origin}; frame-ancestors 'none'"
    )
    page = INDEX.replace(
        "<title>",
        f'<meta http-equiv="Content-Security-Policy" content="connect-src &#39;self&#39; '
        f'{api_origin}"><title>',
    ).encode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - http.server API
            if self.path.startswith("/assets/"):
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", csp)
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *args: object) -> None:
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}", httpd


def test_api_and_frontend_on_two_origins(
    tmp_path: Path,
    module_paths: dict[str, ModulePaths],
    registry: ModelRegistry,
    capsys: pytest.CaptureFixture[str],
) -> None:
    port = _free_port()
    api = f"http://127.0.0.1:{port}"
    web, httpd = _static_frontend(api)
    settings = make_settings(
        tmp_path / "api", frontend_dist=None, cors_origins=web, public_demo=True
    )
    app = create_app(settings, registry=registry, module_paths=module_paths)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    try:
        code = smoke.main(
            [api, "--wait-ready", "30", "--frontend-url", web, "--skip-burst", "--batch-rows", "25"]
        )
        out = capsys.readouterr().out
        assert code == 0, out
        assert "PASS frontend: / and /assess serve the app (frontend host)" in out
        assert "PASS cors: " in out and "25 row(s)" in out
        assert "8/8 checks passed" in out
        # API only: no frontend check
        assert smoke.main([api, "--api-only", "--skip-burst"]) == 0
        assert "6/6 checks passed" in capsys.readouterr().out
    finally:
        srv.should_exit = True
        thread.join(timeout=30)
        httpd.shutdown()  # type: ignore[attr-defined]
