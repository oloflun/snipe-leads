"""Sändspärrarnas skäl finns på engelska (granskningen av P1 2026-12-05, rättning 14).

De nyare spärrarna (testläget, mejlvalet, spärren före svaret) skriver
`send_guard_skal_en` på köposten. De sex spärrarna i send_guard.py hade bara
svenska, så en kund med engelskt gränssnitt fick P1:s nya texter om
företagsnamnet och policylänken på svenska. Här:

1. Varje stoppande beslut i send_guard.py bär `skal_en`.
2. Regel 1 och 2:s fyra orsaker ger rätt krav ur `SPARR_KRAV` och en engelsk text.
3. Ett stoppat Godkänn skriver `send_guard_skal_en` på köposten, och svaret
   och utkaststatusen bär den.

Inget utskick, inget nätverk.
"""

from __future__ import annotations

import ast
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import leads as leads_api
from app.leads import beredskap, scheduler, send_guard, utkaststatus
from app.leads.send_guard import (
    BLOCKERA,
    Avsandare,
    Leveransutfall,
    TenantHistorik,
    Utskick,
    check_send_guard,
)
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _FakeSendProvider, _seed

SVENSKA_BOKSTAVER = set("åäöÅÄÖ")

FOT = (
    "Hej Anna, jag såg en signal.\n\n"
    "Testbolaget AB\n"
    "Avregistrera dig: https://snajp.test/avregistrera/abc\n"
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _beslut(*, namn="Testbolaget AB", brodtext=FOT, mottagare="info@exempel.test", personlig=False):
    return check_send_guard(
        avsandare=Avsandare(foretagsnamn=namn, orgnr="556000-0000", postadress="Testgatan 1"),
        utskick=Utskick(
            mottagare=mottagare, amne="En idé", brodtext=brodtext, personlig_adress=personlig, foretagsnyckel="exempel",
        ),
        historik=_historik(),
        nu=WITHIN_WINDOW_UTC,
    )


def _historik() -> TenantHistorik:
    falt = {f.name for f in TenantHistorik.__dataclass_fields__.values()}
    varden = {
        "tenant_alder_dagar": 400,
        "skickade_idag": 0,
        "skickade_totalt": 50,
        "storsta_dagsvolym": 20,
        "senaste_kontakt_med_foretaget": None,
        "suppressions": frozenset(),
        "tidigare_kontaktade": frozenset(),
        "egna_kunder": frozenset(),
        "leverans": Leveransutfall(skickade=0, studsade=0, klagomal=0),
    }
    return TenantHistorik(**{k: v for k, v in varden.items() if k in falt})


def test_varje_stoppande_beslut_i_send_guard_bar_engelska():
    kod = Path(send_guard.__file__).read_text(encoding="utf-8")
    utan: list[int] = []
    antal = 0
    for nod in ast.walk(ast.parse(kod)):
        if not (isinstance(nod, ast.Call) and getattr(nod.func, "id", None) == "GuardBeslut"):
            continue
        forsta = nod.args[0] if nod.args else None
        if isinstance(forsta, ast.Name) and forsta.id == "SKICKA":
            continue
        antal += 1
        if not any(k.arg == "skal_en" for k in nod.keywords):
            utan.append(nod.lineno)
    assert antal >= 15, "send_guard.py ska ha sina stoppande beslut kvar"
    assert utan == [], f"GuardBeslut utan skal_en på rad {utan} i send_guard.py"


@pytest.mark.parametrize(
    ("orsak", "regel", "krav", "falt", "kwargs"),
    [
        ("foretagsnamn", "1_avsandaridentifikation", "foretagsnamn", "foretagsnamn", {"namn": "  "}),
        ("fot", "1_avsandaridentifikation", "fot", None, {"brodtext": "Hej Anna, jag såg en signal.\n"}),
        (
            "avregistreringslank", "2_avregistrering", "fot", None,
            {"brodtext": "Hej Anna.\n\nTestbolaget AB\nSvara STOPP så slutar vi.\n"},
        ),
        (
            "policylank", "2_avregistrering", "policylank", "policy_url",
            {"mottagare": "anna.svensson@exempel.test", "personlig": True},
        ),
    ],
)
def test_regel_1_och_2_pekar_ut_kravet_och_talar_engelska(orsak, regel, krav, falt, kwargs):
    b = _beslut(**kwargs)
    assert (b.atgard, b.regel, b.orsak) == (BLOCKERA, regel, orsak)
    par = beredskap.krav_for(b.regel, b.orsak)
    assert par is not None and (par.krav, par.falt) == (krav, falt)
    assert b.skal_en and b.skal_en != b.skal
    assert not (SVENSKA_BOKSTAVER & set(b.skal_en)), b.skal_en
    # Samma väg på båda språken: fältet kunden fyller i, eller att Snajp ordnar foten.
    if falt:
        assert "Inställningar › Företaget" in b.skal and "Settings › Company" in b.skal_en
    else:
        assert "Snajp" in b.skal and "Snajp" in b.skal_en


def test_de_ovriga_reglerna_talar_ocksa_engelska():
    # Regel 3 (avregistrerad), 4 (art. 14) och 5 (helg): texterna bär samma uppgifter på båda språken.
    hist = _historik()
    avs = Avsandare(foretagsnamn="Testbolaget AB", orgnr="556000-0000", postadress="Testgatan 1")
    avreg = check_send_guard(
        avsandare=avs,
        utskick=Utskick(mottagare="info@exempel.test", amne="En idé", brodtext=FOT, personlig_adress=False, foretagsnyckel="exempel"),
        historik=TenantHistorik(**{**hist.__dict__, "suppressions": frozenset({"info@exempel.test"})}),
        nu=WITHIN_WINDOW_UTC,
    )
    assert avreg.regel == "3_suppression" and "info@exempel.test" in avreg.skal_en and "unsubscribed" in avreg.skal_en
    helg = check_send_guard(
        avsandare=avs,
        utskick=Utskick(mottagare="info@exempel.test", amne="En idé", brodtext=FOT, personlig_adress=False, foretagsnyckel="exempel"),
        historik=hist,
        nu=WITHIN_WINDOW_UTC + timedelta(days=3),  # lördag
    )
    assert helg.regel == "5_volymtak" and helg.skal.startswith("Lördag") and helg.skal_en.startswith("Saturday")
    tak = send_guard.kundens_volymgrind(TenantHistorik(**{**hist.__dict__, "skickade_idag": 500}))
    assert tak is not None and "500" in tak.skal_en and not (SVENSKA_BOKSTAVER & set(tak.skal_en))


@pytest.mark.anyio
async def test_ett_stoppat_godkann_bar_det_engelska_skalet_hela_vagen(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy="draft", body="Hej Anna, jag såg en signal.\n")
    storage.outreach_messages[TENANT] = [m for m in storage.outreach_messages[TENANT] if m["thread_id"] != "historik"]
    storage.send_queue[TENANT][-1]["status"] = "awaiting_review"
    storage.outreach_threads[TENANT][thread_id]["prospect_email"] = "anna.svensson@exempel.test"
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "active": True, "kraver_avtal": False})
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(TENANT, tenant_name="Testbolaget AB", raw_key=nyckel)
    riktig = scheduler.skicka_godkant
    monkeypatch.setattr(scheduler, "skicka_godkant", lambda *a, now, **k: riktig(*a, now=WITHIN_WINDOW_UTC, **k))
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)

    app = FastAPI()
    app.include_router(leads_api.router)
    app.state.storage = storage
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel}) as k:
        stopp = (await k.post(f"/api/leads/queue/{item_id}/approve")).json()
    assert stopp["utfall"] == "blocked" and stopp["krav"]["nyckel"] == "policylank", stopp
    assert "Inställningar › Företaget" in stopp["skal"]
    assert "Settings › Company" in stopp["skal_en"]
    assert provider.sent == []

    gc = storage.send_queue[TENANT][-1]["gate_checks"]
    assert gc["send_guard_orsak"] == "policylank"
    assert gc["send_guard_skal_en"] == stopp["skal_en"]

    # Listan och lådan läser utkaststatusen: skälet följer med på båda språken.
    harlett = utkaststatus.harled({"ko_status": "blocked", "queue_item_id": item_id, "gate_checks": gc, "antal_osanda": 1})
    assert harlett["utkast_status"] == "stoppat"
    assert harlett["utkast_skal"] == stopp["skal"] and harlett["utkast_skal_en"] == stopp["skal_en"]


def test_ett_aldre_stopp_utan_engelska_ger_inget_engelskt_skal():
    gc = {"send_guard_regel": "3_suppression", "send_guard_skal": "Avregistrerad."}
    harlett = utkaststatus.harled({"ko_status": "blocked", "queue_item_id": "q", "gate_checks": gc, "antal_osanda": 1})
    assert harlett["utkast_skal"] == "Avregistrerad." and harlett["utkast_skal_en"] is None
