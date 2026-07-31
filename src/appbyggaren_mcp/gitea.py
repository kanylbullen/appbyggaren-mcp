"""Thin async Gitea client — only the calls this server needs."""

from __future__ import annotations

import base64
from typing import Any

import httpx


class GiteaError(Exception):
    """Raised when Gitea returns an unexpected response."""


class GiteaClient:
    def __init__(self, base_url: str, token: str, org: str, timeout: float = 30.0) -> None:
        self._org = org
        # Kept separately: httpx normalises base_url with a trailing slash, so deriving
        # the web URL from it silently yields '.../api/v1//org/repo' — which Coolify then
        # accepts as a plausible clone URL and fails to clone from.
        self._web_base = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=f"{base_url}/api/v1",
            headers={"Authorization": f"token {token}", "Content-Type": "application/json"},
            timeout=timeout,
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    @property
    def org(self) -> str:
        return self._org

    def repo_url(self, name: str) -> str:
        return f"{self._web_base}/{self._org}/{name}"

    def clone_url(self, name: str) -> str:
        """The URL Coolify must be given — full, with ``.git``.

        Handing Coolify anything shorter makes it assume a hosted provider and
        silently fail to clone.  See ``coolify.create_application``.
        """
        return f"{self.repo_url(name)}.git"

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        response = await self._client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise GiteaError(f"{method} {path} -> {response.status_code}: {response.text[:300]}")
        return response

    async def repo_exists(self, name: str) -> bool:
        response = await self._client.get(f"/repos/{self._org}/{name}")
        return response.status_code == 200

    async def create_repo(self, name: str, description: str = "") -> dict:
        response = await self._request(
            "POST",
            f"/orgs/{self._org}/repos",
            json={
                "name": name,
                "description": description[:255],
                "private": False,
                "auto_init": True,
                "default_branch": "main",
            },
        )
        return response.json()

    async def delete_repo(self, name: str) -> None:
        await self._request("DELETE", f"/repos/{self._org}/{name}")

    async def _file_sha(self, name: str, path: str) -> str | None:
        """Return the blob sha when the file exists — required to update it."""
        response = await self._client.get(
            f"/repos/{self._org}/{name}/contents/{path}", params={"ref": "main"}
        )
        if response.status_code != 200:
            return None
        data = response.json()
        return data.get("sha") if isinstance(data, dict) else None

    async def put_file(self, name: str, path: str, content: str, message: str) -> None:
        """Create or replace a file. Gitea uses POST to create and PUT to update."""
        payload: dict[str, Any] = {
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
            "message": message,
            "branch": "main",
        }
        sha = await self._file_sha(name, path)
        if sha:
            payload["sha"] = sha
            await self._request("PUT", f"/repos/{self._org}/{name}/contents/{path}", json=payload)
        else:
            await self._request("POST", f"/repos/{self._org}/{name}/contents/{path}", json=payload)

    async def list_files(self, name: str) -> list[str]:
        """Return the repository's file paths at the root of ``main``."""
        out: list[str] = []
        stack = [""]
        while stack:
            sub = stack.pop()
            response = await self._request(
                "GET", f"/repos/{self._org}/{name}/contents/{sub}", params={"ref": "main"}
            )
            for entry in response.json():
                if entry.get("type") == "file":
                    out.append(entry["path"])
                elif entry.get("type") == "dir":
                    stack.append(entry["path"])
        return out

    async def read_file(self, name: str, path: str) -> str:
        """Return a file's decoded contents."""
        response = await self._request(
            "GET", f"/repos/{self._org}/{name}/contents/{path}", params={"ref": "main"}
        )
        payload = response.json()
        return base64.b64decode(payload.get("content", "")).decode("utf-8", errors="replace")
