"""Repo-metadata får aldrig hamna i det som serveras."""

from appbyggaren_mcp.readme import render_readme


def test_readme_lists_paths_without_public_prefix():
    # README:n beskriver appen för en människa — public/ är en byggdetalj.
    out = render_readme("a-b", "d", "a-b.example.com", [{"path": "index.html"}])
    assert "`index.html`" in out


def test_readme_mentions_the_live_url_not_a_file_path():
    out = render_readme("a-b", "d", "a-b.example.com", [{"path": "index.html"}])
    assert "https://a-b.example.com" in out
