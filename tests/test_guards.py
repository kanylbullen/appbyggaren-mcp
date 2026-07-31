"""The guards are the security model, so they carry the tests."""

import pytest

from appbyggaren_mcp.guards import (
    GuardError,
    assert_app_in_project,
    assert_fqdn_in_scope,
    build_fqdn,
    validate_app_name,
    validate_files,
)

SUFFIX = "app.example.com"
PROJECT = "proj-1"


@pytest.mark.parametrize("name", ["a1", "min-app", "todo2", "x" * 32])
def test_valid_names(name):
    assert validate_app_name(name) == name.lower()


@pytest.mark.parametrize(
    "name",
    [
        "",
        "-leading",
        "trailing-",
        "UPPER CASE",
        "has space",
        "x" * 33,
        "dots.not.allowed",
        "under_score",
        "coolify",  # reserved
        "../etc",
    ],
)
def test_rejected_names(name):
    with pytest.raises(GuardError):
        validate_app_name(name)


def test_build_fqdn():
    assert build_fqdn("todo", SUFFIX) == f"todo.{SUFFIX}"


@pytest.mark.parametrize(
    "fqdn",
    [f"app.{SUFFIX}", f"https://app.{SUFFIX}", f"http://app.{SUFFIX}/path", f"app.{SUFFIX}:443"],
)
def test_fqdn_in_scope(fqdn):
    assert_fqdn_in_scope(fqdn, SUFFIX)


@pytest.mark.parametrize(
    "fqdn",
    [
        "evil.example.com",
        "https://other.example.net",
        f"app.{SUFFIX}.evil.com",  # suffix must be a real suffix
        SUFFIX,  # the bare suffix is not a child of itself
    ],
)
def test_fqdn_out_of_scope(fqdn):
    with pytest.raises(GuardError):
        assert_fqdn_in_scope(fqdn, SUFFIX)


def test_app_in_project_accepts_ours():
    assert_app_in_project(
        {"project_uuid": PROJECT, "fqdn": f"https://a.{SUFFIX}"}, PROJECT, SUFFIX
    )


def test_app_in_project_rejects_other_project():
    with pytest.raises(GuardError):
        assert_app_in_project({"project_uuid": "other", "fqdn": f"https://a.{SUFFIX}"}, PROJECT, SUFFIX)


def test_app_in_project_rejects_foreign_domain():
    with pytest.raises(GuardError):
        assert_app_in_project({"project_uuid": PROJECT, "fqdn": "https://prod.example.org"}, PROJECT, SUFFIX)


def test_app_in_project_rejects_unidentifiable():
    with pytest.raises(GuardError):
        assert_app_in_project({}, PROJECT, SUFFIX)


def test_files_happy_path():
    out = validate_files(
        [{"path": "index.html", "content": "<h1>hi</h1>"}, {"path": "css/x.css", "content": "b{}"}]
    )
    assert [f["path"] for f in out] == ["index.html", "css/x.css"]


@pytest.mark.parametrize(
    "files",
    [
        [],
        "not-a-list",
        [{"path": "style.css", "content": "b{}"}],  # missing index.html
        [{"path": "../escape.html", "content": "x"}],
        [{"path": "/abs.html", "content": "x"}],
        [{"path": "a\\b.html", "content": "x"}],
        [{"path": "index.html", "content": 123}],
        [{"path": "index.html", "content": "x"}, {"path": "index.html", "content": "y"}],
    ],
)
def test_files_rejected(files):
    with pytest.raises(GuardError):
        validate_files(files)


def test_files_reject_oversized_payload():
    with pytest.raises(GuardError):
        validate_files([{"path": "index.html", "content": "x" * (3 * 1024 * 1024)}])


def test_files_reject_too_many():
    files = [{"path": "index.html", "content": "x"}]
    files += [{"path": f"f{i}.html", "content": "x"} for i in range(60)]
    with pytest.raises(GuardError):
        validate_files(files)
