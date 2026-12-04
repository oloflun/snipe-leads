"""INV-HJALP-003 — Hjälpens artiklar bär ingen kod, inga hemligheter och inga kunder.

Plan: docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J2 steg 11, och
underlag-4-hjalpagenten-och-kodgrafen.md § 4. Allt i hjälpens kunskapsbas ska räknas
som läsbart för en utomstående: registreringen är öppen, varje inloggad når hjälpen,
och ingenting hindrar en kund från att få en artikel återgiven ordagrant. Snajps
marknadsartiklar läses dessutom av den anonyma chatten på snajp.se.

Testet läser varje artikel i hjälpens tre källor (app/tenants/snajp_kb.py,
snajp_hjalp.py och snajp_hjalp_crm.py, med skelettet ur funktionsgrafen som agenten
får det) och fäller på:

  * källsökvägar och filändelser,
  * interna ändpunkter: allt under /api/ utom det publika /api/crm/v1,
  * namn på miljövariabler,
  * tabellnamn och migrationsnummer,
  * invarianternas id,
  * ord ur webbplatsbedömningen (hemlig utom för plattformsadmin och två kunder,
    CLAUDE.md, och hjälpens kund är gemensam för alla),
  * belopp,
  * kundnamn ur listan KUNDNAMN.

En träff rättas i artikeln. Ett undantag läggs aldrig in för att komma förbi.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.tenants import snajp_hjalp
from app.tenants.snajp_kb import KB_ARTICLES as SNAJP_KB

ROT = Path(__file__).resolve().parents[3]

#: Snajps riktiga kunder. Lägg till en ny kund här när den kommer. Demokundernas påhittade
#: bolag (Nordlys Handel, Dummy Transport) är inga kunder och står inte här.
KUNDNAMN: tuple[str, ...] = ("Livrustning", "Nice To Be Alive", "Alunix", "Umeå Webdesign", "Umeå Webbdesign")


def _tabellnamn() -> set[str]:
    """Tabellerna migrationerna skapar, som de heter i databasen."""
    namn: set[str] = set()
    for fil in (ROT / "db" / "migrations").rglob("*.sql"):
        for traff in re.finditer(
            r"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.|[a-z_]+\.)?\"?([a-z][a-z0-9_]+)\"?",
            fil.read_text(encoding="utf-8", errors="replace"),
            re.IGNORECASE,
        ):
            namn.add(traff.group(1).lower())
    return namn


TABELLER = _tabellnamn()

#: (vad, mönster). Varje mönster fäller en artikel som bär det.
SPARRAR: list[tuple[str, re.Pattern[str]]] = [
    ("källsökväg", re.compile(r"\b(?:lib|app|components|snajp-support|scripts|db|docs|tests|agent-core|supabase)/[\w\-./\[\]]+")),
    ("filändelse", re.compile(r"\w\.(?:tsx?|jsx?|mjs|py|sql|json|ya?ml|md|env)\b")),
    ("intern ändpunkt", re.compile(r"/api/(?!crm/v1\b)")),
    ("miljövariabel", re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]*[A-Z0-9]\b")),
    ("migrationsnummer", re.compile(r"\bmigration(?:en|s)?\s*(?:nummer\s*)?\d+|\b\d{14}_\d{3}\b", re.IGNORECASE)),
    ("invariantens id", re.compile(r"\bINV-[A-Z]+-\d+")),
    (
        "webbplatsbedömningen",
        re.compile(
            r"webbrevision|webbniv[aå]|webbpool|platshållarskäl|inspirationslista|länsfördelning|"
            r"webbplatsbedömning|pagespeed",
            re.IGNORECASE,
        ),
    ),
    ("belopp", re.compile(r"\d[\d  ]*(?:,\d+)?\s?(?:kr\b|kronor\b|SEK\b|:-)|€\s?\d|\d\s?€|\$\s?\d", re.IGNORECASE)),
    ("tabellnamn", re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, TABELLER), key=len, reverse=True)) + r")\b")),
    ("kundnamn", re.compile("|".join(re.escape(k) for k in KUNDNAMN), re.IGNORECASE)),
]


def _artiklarna() -> list[dict]:
    """Hjälpens tre källor: Snajps marknadsartiklar (alla, också den hjälpen utesluter, för
    den anonyma chatten läser dem) och hjälpens artiklar som agenten får dem, med skelett."""
    sedda: set[str] = set()
    ut = []
    for artikel in [*SNAJP_KB, *snajp_hjalp.KB_ARTICLES]:
        if artikel["title"] not in sedda:
            sedda.add(artikel["title"])
            ut.append(artikel)
    return ut


def traffar(text: str) -> list[tuple[str, str]]:
    """(vad, träffen) för varje spärr texten bryter mot."""
    return [(vad, m.group(0)) for vad, monster in SPARRAR for m in monster.finditer(text)]


def test_det_finns_artiklar_och_tabeller_att_pröva():
    assert len(_artiklarna()) > 40, "testet läser inga artiklar och mäter ingenting"
    assert {"prospects", "plattformsarenden", "ss_knowledge_base"} <= TABELLER, "tabellnamnen lästes inte"


@pytest.mark.parametrize("artikel", _artiklarna(), ids=lambda a: a["title"])
def test_artikeln_bar_ingen_kod_inga_hemligheter_och_inga_kunder(artikel):
    fynd = traffar(f"{artikel['title']}\n{artikel['content']}")
    assert not fynd, (
        f"{artikel['title']!r} bär {fynd}. Allt i hjälpens kunskapsbas är läsbart för den som skaffar ett "
        "konto: rätta texten i artikeln. Ett undantag läggs aldrig in för att komma förbi (INV-HJALP-003)."
    )


@pytest.mark.parametrize(
    ("planterad", "vad"),
    [
        ("Knappen sitter i components/crm/app/iris/UtkastVy.tsx.", "källsökväg"),
        ("Rutan läser snajp_hjalp.py när den startar.", "filändelse"),
        ("Hämta listan med GET /api/leads/queue.", "intern ändpunkt"),
        ("Nyckeln står i SNAJP_KEY_SNAJP_HJALP.", "miljövariabel"),
        ("Fältet kom i migration 156.", "migrationsnummer"),
        ("Regeln heter INV-HJALP-001.", "invariantens id"),
        ("Sajten fick webbnivå akut i webbrevisionen.", "webbplatsbedömningen"),
        ("Paketet kostar 12 990 kr i månaden.", "belopp"),
        ("Raden sparas i ss_knowledge_base.", "tabellnamn"),
        ("Fråga Alunix hur de gjort.", "kundnamn"),
    ],
)
def test_sparren_faller_en_planterad_rad(planterad, vad):
    """Varje spärr fäller det den ska: en artikel med en planterad rad faller testet ovan."""
    artikel = dict(next(a for a in snajp_hjalp.KB_ARTICLES if a.get("noder")))
    artikel["content"] = f"{artikel['content']}\n{planterad}"
    assert vad in {v for v, _ in traffar(artikel["content"])}
    with pytest.raises(AssertionError, match="INV-HJALP-003"):
        test_artikeln_bar_ingen_kod_inga_hemligheter_och_inga_kunder(artikel)


def test_det_publika_api_t_och_sidornas_adresser_far_sta():
    """Det publika CRM-API:t är dokumenterat för kunder, och en sidas adress är det kunden ser."""
    assert traffar("API:t ligger under /api/crm/v1, och nyckeln skickas i huvudet X-API-Key.") == []
    assert traffar("Adressen börjar med /dashboard, och Leads › Utkast ligger där.") == []
