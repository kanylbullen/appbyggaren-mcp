"""MCP server exposing a small, bounded app-publishing surface.

Five verbs over Gitea + Coolify.  The credentials it holds are broader than the
verbs it offers — that asymmetry is the point.  See ``guards`` for the checks
every mutating path runs through.
"""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from .cloudflare import AccessClient, CloudflareError
from .config import ConfigError, Settings
from .coolify import CoolifyClient, CoolifyError
from .gitea import GiteaClient, GiteaError
from .guards import (
    GuardError,
    assert_app_in_project,
    build_fqdn,
    generate_app_name,
    validate_app_name,
    validate_files,
)
from .pii import scan as pii_scan
from .pii import summarise as pii_summarise
from .readme import render_readme

mcp = FastMCP("appbyggaren")

_settings: Settings | None = None
_coolify: CoolifyClient | None = None
_gitea: GiteaClient | None = None


def _ctx() -> tuple[Settings, CoolifyClient, GiteaClient]:
    global _settings, _coolify, _gitea
    if _settings is None:
        _settings = Settings.from_env()
        _coolify = CoolifyClient(
            _settings.coolify_base_url, _settings.coolify_token, _settings.request_timeout
        )
        _gitea = GiteaClient(
            _settings.gitea_base_url,
            _settings.gitea_token,
            _settings.gitea_org,
            _settings.request_timeout,
        )
    assert _coolify is not None and _gitea is not None
    return _settings, _coolify, _gitea


def _fail(exc: Exception) -> str:
    return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


async def _our_apps() -> list[dict]:
    """Applications that belong to the configured project and domain."""
    settings, coolify, _ = _ctx()
    out: list[dict] = []
    for app in await coolify.list_applications():
        try:
            assert_app_in_project(app, settings.coolify_project_uuid, settings.domain_suffix)
        except GuardError:
            continue
        out.append(app)
    return out


async def _resolve(name: str) -> dict:
    """Find one of our applications by app name, or raise."""
    settings, _, _ = _ctx()
    slug = validate_app_name(name)
    wanted = build_fqdn(slug, settings.domain_suffix)
    for app in await _our_apps():
        if app.get("name") == slug or str(app.get("fqdn") or "").endswith(wanted):
            return app
    raise GuardError(f"No app named {slug!r} in this project.")


@mcp.tool()
async def list_apps() -> str:
    """List the apps published by this server, with status and URL."""
    try:
        apps = await _our_apps()
        return _ok(
            count=len(apps),
            apps=[
                {
                    "name": a.get("name"),
                    "url": a.get("fqdn"),
                    "status": a.get("status"),
                    "uuid": a.get("uuid"),
                }
                for a in apps
            ],
        )
    except (GuardError, CoolifyError, ConfigError) as exc:
        return _fail(exc)


@mcp.tool()
async def get_app(name: str) -> str:
    """Get status, URL and repository for one app."""
    try:
        _, _, gitea = _ctx()
        app = await _resolve(name)
        return _ok(
            app={
                "name": app.get("name"),
                "url": app.get("fqdn"),
                "status": app.get("status"),
                "uuid": app.get("uuid"),
                "repository": gitea.repo_url(str(app.get("name"))),
                "updated_at": app.get("updated_at"),
            }
        )
    except (GuardError, CoolifyError, ConfigError) as exc:
        return _fail(exc)


@mcp.tool()
async def create_app(
    files: list[dict], description: str = "", requested_by: str = ""
) -> str:
    """Publish a new static web app and return its generated name and URL.

    ``files`` is a list of ``{"path": "index.html", "content": "<!doctype html>…"}``;
    an ``index.html`` at the root is required.

    **The name is assigned by this server, not by you.** It becomes a DNS label
    in a zone that hosts real services, so it is generated here — you cannot
    request one. Use ``description`` for the human-readable purpose; report the
    returned name and URL back to the user verbatim.

    The build is a static site served by nginx — HTML, CSS and client-side JS.
    There is no server-side runtime and no database.
    """
    try:
        settings, coolify, gitea = _ctx()
        payload = validate_files(files)

        taken = {str(a.get("name") or "") for a in await _our_apps()}
        slug = generate_app_name(taken)
        # Namnet är genererat, men repot kan finnas kvar efter en raderad app.
        while await gitea.repo_exists(slug):
            taken.add(slug)
            slug = generate_app_name(taken)
        fqdn = build_fqdn(slug, settings.domain_suffix)

        await gitea.create_repo(slug, description or f"Byggd av appbyggaren: {slug}")
        for entry in payload:
            # Under public/ — allt utanför den katalogen serveras aldrig.
            await gitea.put_file(
                slug, f"public/{entry['path']}", entry["content"], f"add {entry['path']}"
            )
        # Skriv över den README auto_init lämnade — den säger bara reponamnet.
        await gitea.put_file(
            slug, "README.md",
            render_readme(slug, description, fqdn, payload, requested_by=requested_by),
            "describe the app",
        )

        uuid = await coolify.create_application(
            name=slug,
            project_uuid=settings.coolify_project_uuid,
            server_uuid=settings.coolify_server_uuid,
            environment=settings.coolify_environment,
            clone_url=gitea.clone_url(slug),
            fqdn=fqdn,
        )
        await coolify.deploy(uuid)
        return _ok(
            name=slug,
            url=f"https://{fqdn}",
            repository=gitea.repo_url(slug),
            uuid=uuid,
            note=(
                "Deploy queued. The build takes ~30-60s, and the TLS certificate is "
                "issued a little after that — a certificate warning immediately after "
                "publishing is expected and clears on its own."
            ),
        )
    except (GuardError, CoolifyError, GiteaError, ConfigError) as exc:
        return _fail(exc)


@mcp.tool()
async def update_app(name: str, files: list[dict], message: str = "update") -> str:
    """Replace files in an existing app and redeploy it."""
    try:
        settings, coolify, gitea = _ctx()
        app = await _resolve(name)
        slug = str(app.get("name"))
        payload = validate_files(files)
        for entry in payload:
            await gitea.put_file(
                slug, f"public/{entry['path']}", entry["content"], message[:120] or "update"
            )
        await coolify.deploy(str(app.get("uuid")))
        return _ok(
            name=slug,
            url=f"https://{build_fqdn(slug, settings.domain_suffix)}",
            updated=[e["path"] for e in payload],
            note="Redeploy queued.",
        )
    except (GuardError, CoolifyError, GiteaError, ConfigError) as exc:
        return _fail(exc)


@mcp.tool()
async def get_deploy_logs(name: str) -> str:
    """Return the most recent deployment log for an app — use when a build fails."""
    try:
        _, coolify, _ = _ctx()
        app = await _resolve(name)
        uuid = str(app.get("uuid"))
        mine = [d for d in await coolify.deployments() if d.get("resource_uuid") == uuid]
        if not mine:
            return _ok(name=app.get("name"), status=app.get("status"), lines=[], note="No deployment recorded yet.")
        latest = mine[0]
        detail = await coolify.deployment(str(latest.get("deployment_uuid")))
        lines: list[str] = []
        raw = detail.get("logs")
        if raw:
            try:
                for entry in json.loads(raw)[-40:]:
                    text = (entry.get("output") or "").strip()
                    if text:
                        lines.append(text[:400])
            except (json.JSONDecodeError, TypeError, AttributeError):
                lines = [str(raw)[-2000:]]
        return _ok(name=app.get("name"), status=detail.get("status"), lines=lines)
    except (GuardError, CoolifyError, ConfigError) as exc:
        return _fail(exc)


@mcp.tool()
async def delete_app(name: str, delete_repository: bool = False) -> str:
    """Delete an app. The source repository is kept unless ``delete_repository`` is true."""
    try:
        settings, coolify, gitea = _ctx()
        app = await _resolve(name)
        assert_app_in_project(app, settings.coolify_project_uuid, settings.domain_suffix)
        slug = str(app.get("name"))
        await coolify.delete_application(str(app.get("uuid")))
        repo_deleted = False
        if delete_repository:
            await gitea.delete_repo(slug)
            repo_deleted = True
        return _ok(name=slug, deleted=True, repository_deleted=repo_deleted)
    except (GuardError, CoolifyError, GiteaError, ConfigError) as exc:
        return _fail(exc)


def _access() -> AccessClient:
    """Access-klient, eller ett tydligt fel om publicering inte är konfigurerat."""
    settings, _, _ = _ctx()
    if not (settings.cloudflare_token and settings.cloudflare_account_id):
        raise GuardError(
            "Publicering är inte konfigurerad — CLOUDFLARE_ACCESS_TOKEN och "
            "CLOUDFLARE_ACCOUNT_ID saknas."
        )
    return AccessClient(
        settings.cloudflare_token, settings.cloudflare_account_id, settings.request_timeout
    )


async def _repo_files(gitea: GiteaClient, slug: str) -> list[dict]:
    """Hämta appens filer så de kan granskas före publicering."""
    listing = await gitea.list_files(slug)
    out = []
    for path in listing:
        out.append({"path": path, "content": await gitea.read_file(slug, path)})
    return out


@mcp.tool()
async def publish_app(name: str) -> str:
    """Make an app reachable from outside without a login.

    Scans the repository first and **refuses** if it finds personal data,
    internal hostnames or secrets — a published app is readable by anyone.

    The scan is a pattern filter, not a judgement. It cannot tell that
    "countdown to our holiday" reveals when the house is empty. Read what the
    app actually says before asking for this.
    """
    try:
        settings, _, gitea = _ctx()
        app = await _resolve(name)
        slug = str(app.get("name"))
        fqdn = build_fqdn(slug, settings.domain_suffix)

        # Granska bara det som faktiskt serveras — repots rot når ingen utifrån.
        served = [f for f in await _repo_files(gitea, slug)
                  if f["path"].startswith("public/")]
        findings = pii_scan(served)
        if findings:
            return _fail(
                GuardError(
                    "Vägrar publicera — hittade känsliga uppgifter:\n"
                    + pii_summarise(findings)
                )
            )

        cf = _access()
        try:
            if await cf.find_app(fqdn):
                return _ok(name=slug, url=f"https://{fqdn}", note="Redan publik.")
            await cf.create_bypass_app(fqdn)
        finally:
            await cf.aclose()
        return _ok(
            name=slug, url=f"https://{fqdn}", public=True,
            note="Appen är nu nåbar utan inloggning. Använd unpublish_app för att ångra.",
        )
    except (GuardError, CoolifyError, GiteaError, CloudflareError, ConfigError) as exc:
        return _fail(exc)


@mcp.tool()
async def unpublish_app(name: str) -> str:
    """Put an app back behind the login."""
    try:
        settings, _, _ = _ctx()
        app = await _resolve(name)
        slug = str(app.get("name"))
        fqdn = build_fqdn(slug, settings.domain_suffix)
        cf = _access()
        try:
            existing = await cf.find_app(fqdn)
            if not existing:
                return _ok(name=slug, public=False, note="Var inte publik.")
            await cf.delete_app(str(existing["id"]))
        finally:
            await cf.aclose()
        return _ok(name=slug, public=False, note="Kräver inloggning igen.")
    except (GuardError, CloudflareError, ConfigError) as exc:
        return _fail(exc)


def run() -> None:
    mcp.run()
