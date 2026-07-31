"""Thin async Coolify client — only the calls this server needs."""

from __future__ import annotations

import json
from typing import Any

import httpx


class CoolifyError(Exception):
    """Raised when Coolify returns an unexpected response."""


class CoolifyClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=f"{base_url}/api/v1",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=timeout,
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = await self._client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise CoolifyError(f"{method} {path} -> {response.status_code}: {response.text[:300]}")
        if not response.content:
            return {}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"raw": response.text}

    async def list_applications(self) -> list[dict]:
        data = await self._request("GET", "/applications")
        return data if isinstance(data, list) else []

    async def get_application(self, uuid: str) -> dict:
        data = await self._request("GET", f"/applications/{uuid}")
        if not isinstance(data, dict):
            raise CoolifyError(f"Unexpected response for application {uuid}")
        return data

    async def create_application(
        self,
        *,
        name: str,
        project_uuid: str,
        server_uuid: str,
        environment: str,
        clone_url: str,
        fqdn: str,
    ) -> str:
        """Create a static-site application and return its UUID.

        Two-step on purpose.  ``/applications/public`` stores only ``owner/repo``
        and leaves ``git_full_url``/``source_type`` null — it assumes a hosted
        provider, so a self-hosted Gitea URL never clones.  The failure is silent:
        HTTP 201, no deployment, no container, status ``exited:unhealthy``.  The
        PATCH below restores the full URL before anything is deployed.
        """
        created = await self._request(
            "POST",
            "/applications/public",
            json={
                "project_uuid": project_uuid,
                "server_uuid": server_uuid,
                "environment_name": environment,
                "git_repository": clone_url,
                "git_branch": "main",
                "build_pack": "static",
                # Bara public/ serveras — README och annat repo-innehåll
                # ska aldrig bli publikt läsbart.
                "base_directory": "/public",
                "ports_exposes": "80",
                "domains": f"https://{fqdn}",
                "name": name,
                "instant_deploy": False,
            },
        )
        uuid = (created or {}).get("uuid")
        if not uuid:
            raise CoolifyError(f"Coolify did not return an application uuid: {created!r}")

        await self._request(
            "PATCH",
            f"/applications/{uuid}",
            json={"git_repository": clone_url, "git_branch": "main"},
        )

        check = await self.get_application(uuid)
        stored = str(check.get("git_repository") or "")
        if not stored.startswith("http"):
            raise CoolifyError(
                f"Coolify still holds a truncated git URL ({stored!r}); deploy would fail silently."
            )
        return str(uuid)

    async def deploy(self, uuid: str) -> dict:
        data = await self._request("GET", "/deploy", params={"uuid": uuid})
        return data if isinstance(data, dict) else {"result": data}

    async def delete_application(self, uuid: str) -> None:
        await self._request("DELETE", f"/applications/{uuid}")

    async def deployments(self) -> list[dict]:
        data = await self._request("GET", "/deployments")
        return data if isinstance(data, list) else []

    async def deployment(self, deployment_uuid: str) -> dict:
        data = await self._request("GET", f"/deployments/{deployment_uuid}")
        return data if isinstance(data, dict) else {}
