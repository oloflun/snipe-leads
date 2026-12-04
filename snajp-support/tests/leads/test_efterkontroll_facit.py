"""Efterkontrollens facit och grind (P8, planen 2026-12-04 avsnitt 4 rad 3).

Fixturen `fixtures/efterkontroll_facit_2026-12-05.json` har ett påhittat bolag
per mönster vi känner till (och Svea Elresurser AB med planens adresser), med
sidorna sparade och facit satt av en människa. Grinden: minst 90 % av bolagen
som har en sajt får rätt sajt, och inget bolag utan sajt får en.

Vad facit mäter, ärligt: att logiken klarar de mönster vi känner till, mot
sidor vi själva skrivit. Den mäter inte träffsäkerheten mot riktiga svenska
sajter; det kräver bolag ur ringlistan med facit satt av en människa, och
sådana fall läggs till i fixturen utan ny kod.

Inga nätanrop: `PahittatNat` svarar ur fixturen, och sidorna går genom samma
`html_till_text` som den riktiga hämtningen.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.leads import discovery, efterkontroll
from app.leads.platshallare import html_till_text

FIXTUR = Path(__file__).parent / "fixtures" / "efterkontroll_facit_2026-12-05.json"
GRIND = 0.90


def _norm(url: str) -> str:
    return discovery.normalisera_webbplats(url).lower()


class PahittatNat:
    """Nätet ur ett facitbolag. Räknar anropen så att taken kan prövas.

    Vanlig läsning och läsning med JavaScript är skilda (granskningen
    2026-12-05): `las` ger bara `sidor`, `las_js` bara `js_sidor`, så att
    facit ser vilken väg en sida kom och vad den kostade. `omdirigerade` är
    adresser som svarar på HEAD med en omdirigering till en annan domän."""

    def __init__(self, fall: dict[str, Any], *, js_stangt: str | None = None, sok_fel: str | None = None):
        self.sidor = {_norm(u): h for u, h in (fall.get("sidor") or {}).items()}
        self.js_sidor = {_norm(u): h for u, h in (fall.get("js_sidor") or {}).items()}
        self.levande = {_norm(u) for u in fall.get("levande") or []}
        self.omdirigerade = {_norm(u): m for u, m in (fall.get("omdirigerade") or {}).items()}
        self.sokträff = fall.get("sok")
        self.reg = fall.get("register") or {}
        self._js_stangt = js_stangt
        self.sok_fel = sok_fel
        self.anrop: dict[str, list[str]] = {"head": [], "las": [], "las_js": [], "sok": [], "stannar": []}

    async def head(self, url: str) -> bool:
        self.anrop["head"].append(url)
        n = _norm(url)
        return n in self.sidor or n in self.js_sidor or n in self.levande or n in self.omdirigerade

    async def stannar(self, url: str) -> bool:
        self.anrop["stannar"].append(url)
        return _norm(url) not in self.omdirigerade

    async def las(self, url: str) -> str | None:
        self.anrop["las"].append(url)
        html = self.sidor.get(_norm(url))
        return html_till_text(html) if html else None

    def js_stangt(self) -> str | None:
        return self._js_stangt

    async def las_js(self, url: str) -> tuple[str | None, str | None]:
        self.anrop["las_js"].append(url)
        html = self.js_sidor.get(_norm(url))
        return (html_till_text(html) if html else None), None

    async def sok(self, namn: str, ort: str | None) -> tuple[str | None, str | None]:
        self.anrop["sok"].append(namn)
        if self.sok_fel:
            return None, self.sok_fel
        return self.sokträff, None

    async def register(self, k: dict[str, Any]) -> dict[str, Any]:
        return {"kallor": ["allabolag", "hitta"], "hemsidor": list(self.reg.get("hemsidor") or []),
                "eposter": list(self.reg.get("eposter") or []), "telefon": self.reg.get("telefon")}


def facitfall() -> list[dict[str, Any]]:
    return json.loads(FIXTUR.read_text(encoding="utf-8"))["bolag"]


def fall(fall_id: str) -> dict[str, Any]:
    return next(f for f in facitfall() if f["id"] == fall_id)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _betalt_pa(monkeypatch):
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "1")
    monkeypatch.delenv("EFTERKONTROLL_BETALT", raising=False)


@pytest.mark.anyio
async def test_facit_grind_90_procent(capsys):
    med_sajt = ratt_sajt = kontakt_ratt = 0
    falska: list[str] = []
    missar: list[str] = []
    for f in facitfall():
        utfall = await efterkontroll.kontrollera(
            f["kandidat"], nat=PahittatNat(f), budget=efterkontroll.Budget(), nar="efter_korning"
        )
        facit = f["facit"]
        # Ett annat bolags avvecklingssida kastar aldrig vårt bolag.
        assert utfall.avvecklat == bool(facit.get("avvecklat")), f["id"]
        # Sidor med JavaScript kostar: bara så många som facit räknat med.
        assert utfall.spar["kostnad"]["js_sidor"] <= int(facit.get("js_sidor", 0)), (f["id"], utfall.spar)
        if facit["webbplats"] is None:
            if utfall.webbplats:
                falska.append(f"{f['id']}: {utfall.webbplats}")
            continue
        med_sajt += 1
        if utfall.webbplats and _norm(utfall.webbplats) == _norm(facit["webbplats"]):
            ratt_sajt += 1
        else:
            missar.append(f"{f['id']}: {utfall.webbplats} ({json.dumps(utfall.spar['steg'], ensure_ascii=False)[:400]})")
        kontakt = utfall.kontakt or {}
        if facit.get("kontakt") and kontakt.get("contact_email") == facit["kontakt"]:
            kontakt_ratt += 1
        elif facit.get("telefon") and kontakt.get("contact_phone") and not kontakt.get("contact_email"):
            kontakt_ratt += 1
        else:
            missar.append(f"{f['id']} kontakt: {kontakt}")
    andel = ratt_sajt / med_sajt
    print(f"Efterkontrollens facit: {ratt_sajt}/{med_sajt} rätt sajt ({andel:.0%}), "
          f"{kontakt_ratt}/{med_sajt} rätt kontakt, {len(falska)} falska sajter.")
    for m in missar:
        print("  miss:", m)
    assert not falska, falska
    assert andel >= GRIND, missar
    assert kontakt_ratt / med_sajt >= GRIND, missar


@pytest.mark.anyio
async def test_sveas_spar_visar_vagen():
    f = fall("svea_elresurser")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=PahittatNat(f), budget=efterkontroll.Budget())
    spar = utfall.spar
    assert (spar["utfall"], spar["webbplats"]) == ("mejl", "https://elresurser.se")
    assert spar["kontakt"]["contact_email"] == "info@sveahus.se"
    register, gissning, sajt = spar["steg"]
    assert register["steg"] == "register" and register["kallor"] == ["register", "allabolag", "hitta"]
    # sveahus.se (e-postens domän) svarar men bär inte namnet.
    assert gissning["provat"][0] == {"url": "https://sveahus.se", "utfall": "fel_bolag"}
    assert gissning["traff"] == "https://elresurser.se"
    assert {"url": "https://elresurser.se", "utfall": "godkand"} in gissning["provat"]
    assert sajt["traff"] == "info@sveahus.se"
    # Inget betalt steg behövdes.
    assert spar["kostnad"] == {"sokningar": 0, "js_sidor": 0} and not spar["ofullstandig"]
    json.dumps(spar)  # spåret går att spara som jsonb


@pytest.mark.anyio
async def test_sparet_bar_aldrig_webbplatsbedomningens_skal():
    """Webbplatsbedömningen är hemlig (CLAUDE.md 2026-10-08): en parkerad sajt
    står som den neutrala koden ej_vald, aldrig med skälet."""
    f = fall("parkerad")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=PahittatNat(f), budget=efterkontroll.Budget())
    text = json.dumps(utfall.spar, ensure_ascii=False).casefold()
    assert "ej_vald" in text
    for ord_ in ("parkerad", "platshåll", "betyg", "webbniva", "akut"):
        assert ord_ not in text
