"""Paid scraping APIs as the top rung.

They fetch the page from their own pool of IPs and browsers and charge per request (more when
JavaScript rendering is on). The ladder tries them only after every free rung failed, unless
one of them already won on that domain. Keys come from the constructor or the environment
(``SCRAPERAPI_KEY``, ``SCRAPINGBEE_KEY``, ``SCRAPINGDOG_KEY``, ``SCRAPEDO_KEY``).

Cloudflare Browser Run sits in this module too, but it is a different animal: a real
headless Chrome on Cloudflare's network, billed by browser time (10 hours a month
included in Workers Paid, then US$ 0.09 an hour), not per request. That makes a
rendered page roughly ten times cheaper than the per-request APIs. The catch is the
IP: a Cloudflare datacenter address, no rotation, no residential pool. Where that
passes, it is the cheapest browser rung there is; where it is blocked, the ladder
climbs on and the domain memory records it.
"""

from __future__ import annotations

import os

from .base import Method, MethodUnavailable, Response, require


class _ScrapingApi(Method):
    paid = True
    default_priority = 0.1
    endpoint = ""
    key_param = "api_key"
    env = ""
    render_param: tuple[str, str] = ("render", "true")

    def __init__(self, *, key: str | None = None, render: bool = True, **kw):
        kw.setdefault("timeout", 125.0)  # rendering APIs are slow
        super().__init__(**kw)
        self.key = key or os.environ.get(self.env)
        self.render = render

    def check(self) -> None:
        require("requests", "http")
        if not self.key:
            raise MethodUnavailable(f"{self.name}: no key (set {self.env})")

    def params(self, url: str) -> dict:
        p = {self.key_param: self.key, "url": url}
        if self.render:
            p[self.render_param[0]] = self.render_param[1]
        return p

    def fetch(self, url: str) -> Response:
        import requests
        r = requests.get(self.endpoint, params=self.params(url), timeout=self.timeout)
        return Response(r.status_code, r.text, dict(r.headers), url)


class ScraperAPI(_ScrapingApi):
    name, endpoint, env = "scraperapi", "https://api.scraperapi.com/", "SCRAPERAPI_KEY"


class ScrapingBee(_ScrapingApi):
    name, endpoint, env = "scrapingbee", "https://app.scrapingbee.com/api/v1/", "SCRAPINGBEE_KEY"
    render_param = ("render_js", "true")


class ScrapingDog(_ScrapingApi):
    name, endpoint, env = "scrapingdog", "https://api.scrapingdog.com/scrape", "SCRAPINGDOG_KEY"
    render_param = ("dynamic", "true")


class ScrapeDo(_ScrapingApi):
    name, endpoint, env, key_param = "scrapedo", "https://api.scrape.do/", "SCRAPEDO_KEY", "token"


class CloudflareBrowserRun(Method):
    """Cloudflare Browser Run (formerly Browser Rendering): headless Chrome on their network.

    Uses the ``/content`` Quick Action, which renders the page and returns the HTML.
    Needs an account id and an API token with the Browser Rendering permission, from
    the constructor or ``CLOUDFLARE_ACCOUNT_ID`` / ``CLOUDFLARE_API_TOKEN``.
    """

    name = "cloudflare"
    default_priority = 0.35
    paid = True
    is_browser = True

    def __init__(self, *, account_id: str | None = None, api_token: str | None = None,
                 wait_until: str = "networkidle0", **kw):
        kw.setdefault("timeout", 60.0)
        super().__init__(**kw)
        self.account_id = account_id or os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        self.api_token = api_token or os.environ.get("CLOUDFLARE_API_TOKEN")
        self.wait_until = wait_until

    def check(self) -> None:
        require("requests", "http")
        if not self.account_id or not self.api_token:
            raise MethodUnavailable(
                "cloudflare: no account/token (set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN)")

    def fetch(self, url: str) -> Response:
        import requests
        endpoint = (f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}"
                    "/browser-rendering/content")
        r = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {self.api_token}"},
            json={"url": url, "gotoOptions": {"waitUntil": self.wait_until}},
            timeout=self.timeout,
        )
        try:
            body = r.json()
        except ValueError:
            body = {}
        if not body.get("success"):
            errors = body.get("errors") or [{"message": r.text[:200]}]
            raise RuntimeError(f"cloudflare browser run failed ({r.status_code}): {errors}")
        return Response(200, body.get("result") or "", dict(r.headers), url)
