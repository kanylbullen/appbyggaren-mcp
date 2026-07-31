"""README:n är den enda platsen där appens kontext överlever."""

import datetime

from appbyggaren_mcp.readme import render_readme

FILES = [{"path": "index.html", "content": "x"}, {"path": "style.css", "content": "y"}]


def _render(**kw):
    return render_readme("clear-cave", "En nedräkning", "clear-cave.example.com", FILES, **kw)


def test_live_url_is_present_and_linked():
    assert "<https://clear-cave.example.com>" in _render()


def test_name_is_the_heading():
    assert _render().startswith("# clear-cave")


def test_description_is_included():
    assert "En nedräkning" in _render()


def test_missing_description_gets_placeholder():
    out = render_readme("a-b", "   ", "a-b.example.com", FILES)
    assert "Ingen beskrivning angiven" in out


def test_requester_is_named():
    assert "Alice" in _render(requested_by="Alice")


def test_missing_requester_says_unknown():
    assert "okänd" in _render()


def test_requester_whitespace_is_treated_as_missing():
    assert "okänd" in _render(requested_by="   ")


def test_every_file_is_listed():
    out = _render()
    assert "`index.html`" in out and "`style.css`" in out


def test_date_is_today():
    assert datetime.date.today().isoformat() in _render()


def test_channel_is_mentioned_for_changes():
    assert "#appbyggaren" in _render()


def test_custom_channel_is_respected():
    assert "#test" in _render(channel="#test")
