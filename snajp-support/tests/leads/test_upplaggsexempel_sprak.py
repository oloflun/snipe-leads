"""Visa exempel på engelska (granskningen av P6, S4): provets fynd bar bara
stilkontrollens svenska `beskrivning`, och ett fel bar felklassens namn. Varje
fynd har nu en engelsk text ur koden, och ett fel är en stabil kod som
gränssnittet översätter. Kör i minne, utkastkedjan är stubbad."""

from __future__ import annotations

import asyncio
import re
import uuid
from pathlib import Path

import pytest

from app.leads import produkter, upplaggsexempel
from app.leads import stilkontroll as stil
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio
APP = Path(__file__).resolve().parents[2] / "app"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _prov(skriv_utkast):
    storage = MemoryStorage()
    tid = str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": f"prov-{tid[:8]}"}
    golv = await produkter.skapa(storage, tid, namn="Golv", nytta="Nya golv.")
    rad = await storage.skapa_upplagg(tid, produkt_id=golv["id"], namn="Kort", falt={"langd": "kort", "avslut": "fraga"})
    prospekt = await storage.create_prospect(tid, company_name="Exempelbolaget AB", contact_email="info@exempel.test")
    return await upplaggsexempel.kor(
        storage, {"tenant_id": tid, "tenant_name": "Prov AB"}, rad, prospekt, {"citat": ["x"]},
        startad_at="2026-12-06T08:00:00+00:00", skriv_utkast=skriv_utkast,
    )


async def test_varje_fynd_har_en_engelsk_text():
    async def _utkast(_storage, _tid, **_kw):
        return {"subject": "Nya golv", "body": "Hej,\n\n" + "Vi lägger nya golv på en dag. " * 30,
                "escalated": True, "escalation_reason": "Faktagrinden: en siffra saknar belägg."}

    ut = await _prov(_utkast)
    assert ut["status"] == "klar" and ut["fynd"]
    assert ut["fynd"][0]["kod"] == "stoppat" and ut["fynd"][0]["beskrivning"].startswith("Faktagrinden")
    for f in ut["fynd"]:
        assert f["beskrivning_en"] and not re.search(r"[åäöÅÄÖ]", f["beskrivning_en"]), f


@pytest.mark.parametrize(("fel", "kod"), [
    (asyncio.TimeoutError(), "tidsgrans"),
    (RuntimeError("leverantören svarade 500 med nyckeln sk-hemlig"), "okant"),
])
async def test_ett_fel_ar_en_kod_och_aldrig_klassens_namn(fel, kod):
    async def _utkast(_storage, _tid, **_kw):
        raise fel

    ut = await _prov(_utkast)
    assert ut["status"] == "fel" and ut["fel"] == kod and ut["fel"] in upplaggsexempel.FELKODER


def test_ett_aldre_prov_lases_med_kod_och_engelsk_text():
    ut = upplaggsexempel.for_kunden({
        "status": "fel", "startad_at": "2026-12-06T08:00:00+00:00", "fel": "RuntimeError",
        "fynd": [{"kod": "utropstecken", "beskrivning": "Stil: utropstecken"}],
    })
    assert ut["fel"] == "okant"
    assert ut["fynd"][0]["beskrivning_en"] == upplaggsexempel.FYND_EN["utropstecken"]


def test_varje_kod_stilkontrollen_kan_ge_har_en_engelsk_text():
    kalla = (APP / "leads" / "stilkontroll.py").read_text(encoding="utf-8") + (APP / "leads" / "upplagg.py").read_text(encoding="utf-8")
    koder = set(re.findall(r'Anmarkning\(\s*"([a-z_]+)"', kalla))
    koder |= {kod for kod, _monster, _text in stil._MARKORER}
    koder |= set(re.findall(r'\blagg\(\s*"([a-z_]+)"', kalla))
    assert len(koder) > 30
    assert koder <= set(upplaggsexempel.FYND_EN), sorted(koder - set(upplaggsexempel.FYND_EN))


async def test_tva_samtidiga_starter_ger_ett_prov():
    """Granskningen av P6 (småfynd 3): kollen av ett pågående prov och starten hade
    väntande anrop emellan, så två snabba klick kunde starta två modellkörningar.
    Starten är nu en villkorad skrivning i lagringen."""
    storage = MemoryStorage()
    tid = str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": f"prov-{tid[:8]}"}
    golv = await produkter.skapa(storage, tid, namn="Golv", nytta="Nya golv.")
    rad = await storage.skapa_upplagg(tid, produkt_id=golv["id"], namn="Kort", falt={"langd": "kort"})
    forsta, andra = await asyncio.gather(
        upplaggsexempel.markera_start(storage, tid, rad["id"], "Exempelbolaget AB"),
        upplaggsexempel.markera_start(storage, tid, rad["id"], "Exempelbolaget AB"),
    )
    assert [forsta is None, andra is None].count(True) == 1
    # Ett prov som stått över fem minuter går att ersätta.
    gammalt = {**(forsta or andra), "startad_at": "2026-01-01T08:00:00+00:00"}
    await storage.uppdatera_upplagg(tid, rad["id"], exempel=gammalt)
    assert await upplaggsexempel.markera_start(storage, tid, rad["id"], "Exempelbolaget AB") is not None
    # Ett klart prov går att ersätta direkt.
    await storage.uppdatera_upplagg(tid, rad["id"], exempel={**gammalt, "status": "klar"})
    assert await upplaggsexempel.markera_start(storage, tid, rad["id"], "Exempelbolaget AB") is not None
