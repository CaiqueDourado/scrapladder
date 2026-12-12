import pytest
import requests

from scrapladder.methods import CloudflareBrowserRun, MethodUnavailable


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
        self.headers = {"content-type": "application/json"}
        self.text = str(body)

    def json(self):
        return self._body


def test_unavailable_without_credentials(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    assert not CloudflareBrowserRun().available()
    with pytest.raises(MethodUnavailable):
        CloudflareBrowserRun().check()


def test_credentials_from_env(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc123")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok456")
    assert CloudflareBrowserRun().available()


def test_fetch_posts_to_content_quick_action(monkeypatch):
    seen = {}

    def fake_post(endpoint, headers=None, json=None, timeout=None):
        seen.update(endpoint=endpoint, headers=headers, json=json)
        return FakeResponse(200, {"success": True, "result": "<html>preço</html>"})

    monkeypatch.setattr(requests, "post", fake_post)
    m = CloudflareBrowserRun(account_id="acc123", api_token="tok456")
    r = m.fetch("https://loja.example/produto")
    assert r.status == 200
    assert r.html == "<html>preço</html>"
    assert seen["endpoint"] == (
        "https://api.cloudflare.com/client/v4/accounts/acc123/browser-rendering/content")
    assert seen["headers"]["Authorization"] == "Bearer tok456"
    assert seen["json"]["url"] == "https://loja.example/produto"


def test_fetch_raises_on_api_error(monkeypatch):
    def fake_post(endpoint, headers=None, json=None, timeout=None):
        return FakeResponse(403, {"success": False,
                                  "errors": [{"code": 10000, "message": "Authentication error"}]})

    monkeypatch.setattr(requests, "post", fake_post)
    m = CloudflareBrowserRun(account_id="acc123", api_token="bad")
    with pytest.raises(RuntimeError, match="Authentication error"):
        m.fetch("https://loja.example/produto")


def test_rung_flags():
    m = CloudflareBrowserRun(account_id="a", api_token="t")
    assert m.name == "cloudflare"
    assert m.is_browser and m.paid
    assert 0.1 < m.default_priority < 0.4  # before per-request APIs, after local browsers
