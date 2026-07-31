"""Minimal Cloudflare Access-klient — bara det publiceringen behöver.

Servern kan skapa och ta bort Access-applikationer, men bara för värdar under
det konfigurerade domänsuffixet. Token är instansbred; avgränsningen finns här,
precis som för Coolify.
"""

from __future__ import annotations

from typing import Any

import httpx

API = "https://api.cloudflare.com/client/v4"


class CloudflareError(Exception):
    """Raised when Cloudflare returns an unexpected response."""


class AccessClient:
    def __init__(self, token: str, account_id: str, timeout: float = 30.0) -> None:
        self._account = account_id
        self._client = httpx.AsyncClient(
            base_url=f"{API}/accounts/{account_id}",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=timeout,
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        r = await self._client.request(method, path, **kwargs)
        try:
            data = r.json()
        except ValueError:
            raise CloudflareError(f"{method} {path} -> {r.status_code}: {r.text[:200]}") from None
        if not data.get("success"):
            raise CloudflareError(
                f"{method} {path} -> {r.status_code}: {data.get('errors')}"
            )
        return data.get("result")

    async def find_app(self, hostname: str) -> dict | None:
        """Return the Access application whose domain is exactly *hostname*."""
        apps = await self._request("GET", "/access/apps", params={"per_page": 100})
        for a in apps or []:
            if str(a.get("domain", "")).lower() == hostname.lower():
                return a
        return None

    async def create_bypass_app(self, hostname: str) -> dict:
        """Create an Access app for *hostname* that lets everyone through.

        A host-specific application takes precedence over the wildcard one, so
        this is what makes a single app public while the rest stay behind login.
        """
        app = await self._request(
            "POST", "/access/apps",
            json={
                "name": f"{hostname} (publik)",
                "domain": hostname,
                "type": "self_hosted",
                "session_duration": "24h",
                "app_launcher_visible": False,
            },
        )
        await self._request(
            "POST", f"/access/apps/{app['id']}/policies",
            json={
                "name": "publik — ingen inloggning",
                "decision": "bypass",
                "include": [{"everyone": {}}],
            },
        )
        return app

    async def delete_app(self, app_id: str) -> None:
        await self._request("DELETE", f"/access/apps/{app_id}")
