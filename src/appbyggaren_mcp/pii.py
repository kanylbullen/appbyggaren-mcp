"""Sökning efter uppgifter som inte bör bli publika.

Körs när en app ska publiceras utan inloggning — inte vid varje bygge. Bakom
Access får en app innehålla vad som helst; det är exponeringen som motiverar
granskningen.

Detta är ett mönsterfilter, inte en garanti. Det hittar personnummer och
e-postadresser. Det hittar inte "nedräkning till vår resa 14 juli", som inte
innehåller några personuppgifter men ändå berättar när huset står tomt. Den
bedömningen måste en människa göra.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Finding:
    kind: str
    path: str
    line: int
    excerpt: str


# Personnummer: 10 eller 12 siffror, valfritt bindestreck. Kräver ett rimligt
# månadstal så att godtyckliga sifferrader i minifierad JS inte träffar.
_PERSONNUMMER = re.compile(
    r"\b(?:19|20)?\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]|6[1-9]|7[01])[-+]?\d{4}\b"
)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b")
_PHONE_SE = re.compile(r"(?:\+46|\b0)7[02369][-\s]?\d{3}[-\s]?\d{2}[-\s]?\d{2}\b")
_PRIVATE_IP = re.compile(
    r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"
)
def _internal_host_pattern() -> re.Pattern[str] | None:
    """Hostnames under the deployment's own domains, from APPBYGGAREN_INTERNAL_DOMAINS.

    Comma-separated, e.g. "corp.example.com,dmz.example.com". Left unset the
    check simply does not run — which domains are internal is a property of the
    installation, and baking them into the source would publish them.
    """
    raw = os.environ.get("APPBYGGAREN_INTERNAL_DOMAINS", "")
    domains = [d.strip() for d in raw.split(",") if d.strip()]
    if not domains:
        return None
    alt = "|".join(re.escape(d) for d in domains)
    return re.compile(rf"\b[\w-]+\.(?:{alt})\b")
_SECRET = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|cfut_[A-Za-z0-9]{20,})\b")

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("personnummer", _PERSONNUMMER),
    ("e-postadress", _EMAIL),
    ("telefonnummer", _PHONE_SE),
    ("privat IP-adress", _PRIVATE_IP),
    ("hemlighet", _SECRET),
)


def _configured_names() -> tuple[str, ...]:
    """Namn som ska flaggas, från ``APPBYGGAREN_PII_NAMES`` (kommaseparerat)."""
    raw = os.environ.get("APPBYGGAREN_PII_NAMES", "")
    return tuple(n.strip() for n in raw.split(",") if n.strip())


def _redact(text: str) -> str:
    """Korta ned och maskera mitten, så fyndet går att känna igen utan att röjas."""
    t = text.strip()
    if len(t) <= 8:
        return t[:2] + "…"
    return f"{t[:3]}…{t[-3:]}"


def scan(files: list[dict]) -> list[Finding]:
    """Returnera allt som ser ut att vara känsligt i filerna."""
    findings: list[Finding] = []
    names = _configured_names()
    internal_host = _internal_host_pattern()
    name_re = (
        re.compile(r"\b(?:" + "|".join(re.escape(n) for n in names) + r")\b", re.IGNORECASE)
        if names
        else None
    )

    for f in files:
        path = str(f.get("path", "?"))
        for lineno, line in enumerate(str(f.get("content", "")).splitlines(), start=1):
            for kind, pattern in _PATTERNS:
                for m in pattern.finditer(line):
                    findings.append(Finding(kind, path, lineno, _redact(m.group(0))))
            if internal_host:
                for m in internal_host.finditer(line):
                    findings.append(
                        Finding("internt hostnamn", path, lineno, _redact(m.group(0)))
                    )
            if name_re:
                for m in name_re.finditer(line):
                    findings.append(Finding("namn", path, lineno, m.group(0)))
    return findings


def summarise(findings: list[Finding]) -> str:
    """En rad per fynd, tillräckligt för att kunna åtgärda utan att öppna repot."""
    return "\n".join(
        f"{f.path}:{f.line} — {f.kind}: {f.excerpt}" for f in findings
    )
