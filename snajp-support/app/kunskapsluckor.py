"""Kunskapsluckorna: frågor kunskapsbasen inte kunde besvara, räknade.

Del 3 av chattwidgetens arbete (docs/PLAN-CHATT-LARANDE-2026-12-04.md). Luckan är
agentens öppna KB-förslag (`agent_suggestions`, INV-LEARN-001). Här bor det som
avgör om en fråga gäller en lucka som redan väntar, utan något AI-anrop.

Förslagets `content` bär utöver `title`, `content` och `category`:

  antal     hur många gånger frågan kommit (saknas i äldre förslag: en gång)
  nycklar   de sökordsnycklar som lett hit, se `lucknyckel`
"""

from __future__ import annotations

import json
import re
from typing import Any

#: Småord som inte skiljer två rubriker eller sökfrågor åt.
SMAORD = frozenset({"och", "för", "av", "på", "i", "om", "med", "till", "en", "ett", "the", "of", "and", "for"})

#: Så många ordval en lucka minns. Nyare ordval kostar då ett AI-anrop, som förut.
MAX_NYCKLAR = 20

#: Så många öppna luckor visas för steget som skriver nya förslag (~10 token styck).
MAX_VISADE = 15

#: Det modellen inte vet skriver den så här, och en människa fyller i det.
FYLL_I = "[fyll i"


def _orden(text: str) -> set[str]:
    ord_ = re.findall(r"[0-9a-zåäöéü]+", (text or "").casefold())
    return {o[:-1] if len(o) > 4 and o.endswith("s") else o for o in ord_ if o not in SMAORD}


def titelnyckel(titel: str) -> str:
    """Rubriken som en jämförelsenyckel. Två utkast med samma nyckel är samma
    artikel för kunden.

    Skiftläge, skiljetecken, småord och ordföljd räknas inte, och ett
    genitiv-s tas bort, så att "Priser för Snajp-tjänster" och "Priser för
    Snajps tjänster" blir samma. Uppmätt i development 2026-11-18: skanningen
    av snajp.se gav båda som egna förslag.
    """
    return " ".join(sorted(_orden(titel)))


def lucknyckel(sokfraga: str) -> str:
    """Triagens sökord som en nyckel, eller tomt när de säger för lite. Ett
    ensamt ord ("pris") gäller för många olika frågor för att slå ihop dem."""
    orden = _orden(sokfraga)
    return " ".join(sorted(orden))[:200] if len(orden) >= 2 else ""


def innehall(forslag: dict[str, Any]) -> dict[str, Any]:
    """Förslagets innehåll. jsonb kommer som text ur Postgres."""
    rad = forslag.get("content") or {}
    if isinstance(rad, str):
        try:
            rad = json.loads(rad)
        except ValueError:
            return {}
    return rad if isinstance(rad, dict) else {}


def antal(forslag: dict[str, Any]) -> int:
    varde = innehall(forslag).get("antal")
    return varde if isinstance(varde, int) and varde > 0 else 1


def rakna_upp(nuvarande: dict[str, Any], nyckel: str) -> dict[str, Any]:
    """Innehållet efter en fråga till. Samma regel som satsen i PostgresStorage."""
    nycklar = [n for n in nuvarande.get("nycklar") or [] if isinstance(n, str)]
    if nyckel and nyckel not in nycklar and len(nycklar) < MAX_NYCKLAR:
        nycklar.append(nyckel)
    return {**nuvarande, "antal": antal({"content": nuvarande}) + 1, "nycklar": nycklar}


def oppna_luckor(forslag: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Supportens öppna KB-förslag, flest frågor först och sedan i listans ordning."""
    luckor = [
        f
        for f in forslag
        if f.get("kind") == "kb_article" and f.get("agent_type") == "support" and f.get("status") == "ny"
    ]
    return sorted(luckor, key=antal, reverse=True)


def med_nyckel(luckor: list[dict[str, Any]], nyckel: str) -> dict[str, Any] | None:
    if not nyckel:
        return None
    return next((f for f in luckor if nyckel in (innehall(f).get("nycklar") or [])), None)


def vald(luckor: list[dict[str, Any]], nummer: Any) -> dict[str, Any] | None:
    """Luckan modellen pekade på (1 är den första). Allt annat än ett giltigt
    nummer betyder ingen: hellre ett förslag till än fel lucka uppräknad."""
    if isinstance(nummer, bool):
        return None
    if isinstance(nummer, str) and nummer.strip().isdecimal():
        nummer = int(nummer)
    if not isinstance(nummer, int) or not 1 <= nummer <= len(luckor):
        return None
    return luckor[nummer - 1]
