"""pipeline.ready(): cheap configuration check used by the server for 503 before streaming."""

from pipeline import create_pipeline


def test_api_backend_not_ready_without_credentials(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert create_pipeline({"backend": "api"}).ready() is False


def test_api_backend_ready_with_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    assert create_pipeline({"backend": "api"}).ready() is True


def test_cli_backend_needs_the_binary(monkeypatch):
    monkeypatch.setenv("GITA_CLAUDE_BIN", "/nonexistent/claude-binary")
    assert create_pipeline({"backend": "cli"}).ready() is False


def test_fake_is_ready():
    p = create_pipeline({"backend": "fake"})
    assert getattr(p, "ready", lambda: True)() is True
