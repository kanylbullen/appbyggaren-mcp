"""README-rendering för genererade appar."""

from __future__ import annotations

import datetime


def render_readme(
    name: str,
    description: str,
    fqdn: str,
    files: list[dict],
    *,
    requested_by: str = "",
    channel: str = "#appbyggaren",
) -> str:
    """Return the README written into a generated app's repository.

    Deliberately front-loads the live URL: whoever finds this repo later wants
    to see the app before reading about it.
    """
    today = datetime.date.today().isoformat()
    listed = "\n".join(f"- `{f['path']}`" for f in files)
    who = requested_by.strip() or "okänd"
    body = f"""# {name}

{description.strip() or "Ingen beskrivning angiven."}

**Live:** <https://{fqdn}>

---

Statisk sajt byggd av Hermes appbyggaren — HTML, CSS och JavaScript som körs i
webbläsaren. Ingen server-kod, ingen databas.

| | |
|---|---|
| Beställd av | {who} |
| Skapad | {today} |
| Adress | `{fqdn}` |
| Bygge | Coolify, `static` build pack (nginx) |

## Filer

{listed}

## Ändra appen

Fråga i `{channel}` — beskriv vad du vill ändra så gör Hermes det och deployar om.

Redigerar du här i stället läser bygget alltid `main`, så en push räcker för att
utlösa en ny deploy.

## Nå appen

- **Hemifrån** går trafiken direkt till servern, ingen inloggning.
- **Utifrån** krävs inloggning via Cloudflare Access.
"""
    return body
