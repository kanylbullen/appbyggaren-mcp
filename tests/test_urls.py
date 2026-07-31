"""Regression: the clone URL is what Coolify gets — it must be exact."""

from appbyggaren_mcp.gitea import GiteaClient


def _client(base):
    return GiteaClient(base, "t", "appbyggaren")


def test_repo_url_has_no_api_path():
    c = _client("https://gitea.example.com")
    assert c.repo_url("todo") == "https://gitea.example.com/appbyggaren/todo"


def test_repo_url_tolerates_trailing_slash():
    c = _client("https://gitea.example.com/")
    assert c.repo_url("todo") == "https://gitea.example.com/appbyggaren/todo"


def test_clone_url_ends_in_git():
    c = _client("https://gitea.example.com")
    assert c.clone_url("todo") == "https://gitea.example.com/appbyggaren/todo.git"


def test_no_doubled_slashes_in_path():
    c = _client("https://gitea.example.com")
    assert "//" not in c.clone_url("todo").removeprefix("https://")
    assert "/api/v1" not in c.clone_url("todo")
