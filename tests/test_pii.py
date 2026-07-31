"""PII-scannern är grinden mellan privat och publikt — den bär tester därefter."""

import pytest

from appbyggaren_mcp.pii import scan, summarise


def f(content, path="index.html"):
    return [{"path": path, "content": content}]


@pytest.mark.parametrize(
    "text",
    [
        "Kontakt: 19780101-1234",
        "pnr 7801011234",
        "födelsedag 780101-1234 står här",
    ],
)
def test_personnummer_is_found(text):
    assert any(x.kind == "personnummer" for x in scan(f(text)))


def test_email_is_found():
    assert any(x.kind == "e-postadress" for x in scan(f("mejla anna@example.com")))


def test_phone_is_found():
    assert any(x.kind == "telefonnummer" for x in scan(f("ring 070-123 45 67")))


@pytest.mark.parametrize("ip", ["192.168.1.10", "10.0.1.2", "172.16.4.9"])
def test_private_ip_is_found(ip):
    assert any(x.kind == "privat IP-adress" for x in scan(f(f"server på {ip}")))


def test_internal_hostname_is_found(monkeypatch):
    monkeypatch.setenv("APPBYGGAREN_INTERNAL_DOMAINS", "corp.example.com")
    assert any(x.kind == "internt hostnamn" for x in scan(f("se dns1.corp.example.com")))


def test_internal_hostname_needs_configuration(monkeypatch):
    monkeypatch.delenv("APPBYGGAREN_INTERNAL_DOMAINS", raising=False)
    assert not any(x.kind == "internt hostnamn" for x in scan(f("se dns1.corp.example.com")))


def test_secret_is_found():
    assert any(x.kind == "hemlighet" for x in scan(f("token sk-abcdefghijklmnopqrstuv")))


def test_clean_content_passes():
    html = "<!doctype html><h1>Nedräkning</h1><p>18 augusti 2026</p>"
    assert scan(f(html)) == []


def test_public_ip_is_not_flagged():
    assert scan(f("dns 1.1.1.1 och 8.8.8.8")) == []


def test_finding_records_path_and_line():
    findings = scan(f("rad ett\nmejl: a@b.se", path="app/x.html"))
    assert findings[0].path == "app/x.html"
    assert findings[0].line == 2


def test_excerpt_is_redacted():
    excerpt = scan(f("19780101-1234"))[0].excerpt
    assert "19780101-1234" not in excerpt


def test_names_from_env_are_flagged(monkeypatch):
    monkeypatch.setenv("APPBYGGAREN_PII_NAMES", "Alice,Bob,Carol")
    assert any(x.kind == "namn" for x in scan(f("Grattis Alice!")))


def test_names_are_case_insensitive(monkeypatch):
    monkeypatch.setenv("APPBYGGAREN_PII_NAMES", "Alice")
    assert any(x.kind == "namn" for x in scan(f("hej alice")))


def test_no_names_configured_flags_nothing(monkeypatch):
    monkeypatch.delenv("APPBYGGAREN_PII_NAMES", raising=False)
    assert scan(f("Grattis Alice!")) == []


def test_summary_is_one_line_per_finding():
    out = summarise(scan(f("a@b.se\nc@d.se")))
    assert len(out.splitlines()) == 2
