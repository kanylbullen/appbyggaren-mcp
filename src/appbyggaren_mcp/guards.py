"""Boundary checks — the reason this server exists.

The write credentials it holds are broader than what it exposes.  Every mutating
path funnels through these helpers, so a prompt cannot express an action outside
the configured project, organisation and domain.
"""

from __future__ import annotations

import os
import posixpath
import re

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$")

# Names that would collide with Coolify/Traefik internals or read as system apps.
# Generic baseline. Names that already exist in *your* zone belong in
# APPBYGGAREN_RESERVED_NAMES — which hostnames are taken is a property of the
# deployment, not of this tool, and hard-coding them here would publish your
# DNS layout to anyone reading the source.
_BASELINE_RESERVED = frozenset(
    {
        "admin", "api", "auth", "cdn", "coolify", "dev", "email", "git",
        "login", "mail", "proxy", "smtp", "staging", "test", "traefik",
        "vpn", "www",
        # Microsoft 365 / Autodiscover records that commonly exist in a zone.
        "autodiscover", "enterpriseenrollment", "enterpriseregistration",
        "lyncdiscover", "msoid",
    }
)


def _reserved_names() -> frozenset:
    """Baseline plus whatever the deployment declares as already taken."""
    extra = os.environ.get("APPBYGGAREN_RESERVED_NAMES", "")
    return _BASELINE_RESERVED | {n.strip().lower() for n in extra.split(",") if n.strip()}


RESERVED_NAMES = _BASELINE_RESERVED

MAX_FILES = 40
MAX_TOTAL_BYTES = 2 * 1024 * 1024
MAX_PATH_LENGTH = 120


class GuardError(Exception):
    """Raised when a request falls outside the configured boundaries."""


def validate_app_name(name: str) -> str:
    """Return the normalised app slug, or raise.

    The slug becomes a DNS label, a repo name and a container name, so it has to
    survive all three.
    """
    candidate = (name or "").strip().lower()
    if not SLUG_RE.match(candidate):
        raise GuardError(
            f"Invalid app name {name!r}. Use 2-32 chars, lowercase a-z, 0-9 and hyphens, "
            "starting and ending alphanumeric."
        )
    if candidate in _reserved_names():
        raise GuardError(f"App name {candidate!r} is reserved.")
    return candidate


def build_fqdn(name: str, domain_suffix: str) -> str:
    """Compose the only domain shape this server is allowed to publish."""
    return f"{validate_app_name(name)}.{domain_suffix}"


def assert_fqdn_in_scope(fqdn: str, domain_suffix: str) -> None:
    """Reject any domain outside the configured suffix.

    Guards against an app that was re-pointed elsewhere in the Coolify UI and
    would otherwise be mutable through this server.
    """
    host = (fqdn or "").strip().lower()
    for prefix in ("https://", "http://"):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    host = host.split("/", 1)[0].split(":", 1)[0]
    if not host.endswith("." + domain_suffix):
        raise GuardError(f"Refusing to touch {fqdn!r}: outside *.{domain_suffix}.")


def assert_app_in_project(app: dict, project_uuid: str, domain_suffix: str) -> None:
    """Verify a Coolify application really is one of ours before mutating it.

    Checked on every mutating call rather than trusted from the caller, because
    the UUID is the only thing the model supplies.
    """
    env = app.get("environment") or {}
    found = (
        app.get("project_uuid")
        or (app.get("project") or {}).get("uuid")
        or env.get("project_uuid")
        or ((env.get("project") or {}).get("uuid"))
    )
    if found and found != project_uuid:
        raise GuardError(
            f"Refusing to touch application in project {found!r}; this server is scoped to {project_uuid!r}."
        )
    fqdn = app.get("fqdn")
    if fqdn:
        assert_fqdn_in_scope(fqdn, domain_suffix)
    if not found and not fqdn:
        raise GuardError("Cannot establish that this application belongs to the configured project.")


def validate_files(files: object) -> list[dict]:
    """Validate the file set for a publish, or raise.

    Path traversal is the interesting failure here: the Gitea contents API takes
    the path verbatim, so ``../`` would escape the repository.
    """
    if not isinstance(files, list) or not files:
        raise GuardError("files must be a non-empty list of {path, content} objects.")
    if len(files) > MAX_FILES:
        raise GuardError(f"Too many files ({len(files)}); maximum is {MAX_FILES}.")

    total = 0
    cleaned: list[dict] = []
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise GuardError("Each file must be an object with 'path' and 'content'.")
        raw_path = str(entry.get("path", "")).strip().lstrip("/")
        content = entry.get("content")
        if not raw_path:
            raise GuardError("Each file needs a non-empty 'path'.")
        if not isinstance(content, str):
            raise GuardError(f"File {raw_path!r}: 'content' must be a string.")
        if len(raw_path) > MAX_PATH_LENGTH:
            raise GuardError(f"File path too long: {raw_path!r}")
        if "\\" in raw_path or raw_path.startswith("."):
            raise GuardError(f"Invalid file path: {raw_path!r}")
        normalised = posixpath.normpath(raw_path)
        if normalised.startswith("..") or normalised.startswith("/") or normalised == ".":
            raise GuardError(f"Path escapes the repository: {raw_path!r}")
        if normalised in seen:
            raise GuardError(f"Duplicate file path: {normalised!r}")
        seen.add(normalised)
        total += len(content.encode("utf-8"))
        if total > MAX_TOTAL_BYTES:
            raise GuardError(f"Payload too large; maximum is {MAX_TOTAL_BYTES} bytes total.")
        cleaned.append({"path": normalised, "content": content})

    if not any(f["path"] == "index.html" for f in cleaned):
        raise GuardError("A static site needs an index.html at the repository root.")
    return cleaned


# Ordlistor för genererade namn. Korta, lätta att säga i telefon, och tydligt
# icke-systemaktiga så de aldrig förväxlas med en riktig tjänst.
_ADJ = (
    "bold", "calm", "clear", "cool", "crisp", "deep", "fair", "fast", "fine",
    "kind", "lean", "light", "lone", "loud", "mild", "neat", "pale", "plain",
    "quick", "rare", "ripe", "safe", "sharp", "short", "slim", "soft", "solid",
    "still", "sweet", "swift", "tall", "tidy", "true", "vast", "warm", "wide",
    "wild", "wise",
)
_NOUN = (
    "arch", "bay", "beam", "bell", "bird", "brook", "cave", "cliff", "cloud",
    "cove", "dawn", "dune", "echo", "elm", "fern", "fire", "fog", "forge",
    "glen", "grove", "hill", "isle", "lake", "leaf", "moon", "moss", "oak",
    "path", "peak", "pine", "pond", "rain", "reef", "ridge", "river", "rock",
    "root", "sand", "shore", "sky", "snow", "star", "stone", "storm", "sun",
    "tide", "trail", "tree", "vale", "wave", "well", "wind", "wood",
)


def generate_app_name(taken: set[str] | None = None, attempts: int = 40) -> str:
    """Returnera ett ledigt, genererat appnamn.

    Formen är ``<adjektiv>-<substantiv>``, korta engelska ord. Kollisioner
    hindras av ``_reserved_names()`` plus kontroll mot det som faktiskt finns
    deployat — inte av ett prefix.
    """
    import secrets

    used = {n.lower() for n in (taken or set())}
    for _ in range(attempts):
        candidate = f"{secrets.choice(_ADJ)}-{secrets.choice(_NOUN)}"
        if candidate not in used and candidate not in _reserved_names():
            return validate_app_name(candidate)
    # Ordlistorna räcker inte — fall tillbaka på ett kort slumpsuffix.
    return validate_app_name(f"{secrets.choice(_ADJ)}-{secrets.token_hex(3)}")
