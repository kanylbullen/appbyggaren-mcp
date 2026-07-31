"""Genererade namn blir DNS-etiketter i en delad zon — de måste vara ofarliga."""

import pytest

from appbyggaren_mcp.guards import (
    RESERVED_NAMES,
    generate_app_name,
    validate_app_name,
)


def test_generated_name_is_always_valid():
    for _ in range(300):
        validate_app_name(generate_app_name(set()))


def test_generated_name_is_two_words():
    for _ in range(50):
        assert generate_app_name(set()).count("-") == 1


def test_generated_name_avoids_taken():
    taken = {generate_app_name(set()) for _ in range(40)}
    for _ in range(60):
        assert generate_app_name(taken) not in taken


def test_generated_name_never_reserved():
    for _ in range(400):
        assert generate_app_name(set()) not in RESERVED_NAMES


def test_exhausted_wordlist_falls_back():
    huge = {generate_app_name(set()) for _ in range(3000)}
    validate_app_name(generate_app_name(huge, attempts=3))


@pytest.mark.parametrize("host", ["www", "api", "admin", "email", "login", "auth", "mail"])
def test_baseline_hosts_are_reserved(host):
    # Ett genererat namn får aldrig skugga en post som brukar finnas i en zon.
    assert host in RESERVED_NAMES


def test_deployment_can_reserve_more(monkeypatch):
    from appbyggaren_mcp.guards import GuardError, validate_app_name

    monkeypatch.setenv("APPBYGGAREN_RESERVED_NAMES", "wiki,intranet")
    with pytest.raises(GuardError):
        validate_app_name("wiki")


def test_reserved_names_are_never_generated_in_bulk():
    generated = {generate_app_name(set()) for _ in range(600)}
    assert not (generated & RESERVED_NAMES)
