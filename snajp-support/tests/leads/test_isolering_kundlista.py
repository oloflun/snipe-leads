"""Kundens kunder kommer aldrig ut ur en körning (P10, 2026-12-05).

Planens prov, automatiskt: en körning ger kandidaterna, hälften läggs som
kundlista (`kalla='crm'`), körningen görs om. Godkänt när inget listat bolag
finns bland leads, ringlistan, ej kvalificerade eller webbpoolens rader, och
de olistade finns där.

Registersökningen är utbytt mot en fast lista som INTE själv sållar på
uteslutningen: det är det sämsta fallet (källans tidiga sållning missar), och
då ska körningens egna kontroller hålla."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.api.leads import _fyll_pa, _spara_listspar
from app.jobs.store import MemoryJobStore
from app.leads import korning, upptagna, webbpool
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


#: Bolagen registret lämnar. De fyra första läggs i kundlistan, var och en på
#: sitt sätt: nummer, namn, webbplatsens domän och mejladressens domän.
KANDIDATER = [
    {"company_name": "Nummerkunden Registernamn AB", "orgnr": "556036-0793", "website": "https://nummerkunden.se"},
    {"company_name": "Namnkunden AB", "orgnr": "556016-0680", "website": "https://namnkunden.se"},
    {"company_name": "Domänkunden Holding AB", "orgnr": "556012-5790", "website": "https://www.domankunden.se"},
    {"company_name": "Mejlkunden Sverige AB", "orgnr": "556000-4615", "website": "https://mejlkunden.se"},
    {"company_name": "Fria Ett AB", "orgnr": "556703-7485", "website": "https://friaett.se"},
    {"company_name": "Fria Två AB", "orgnr": "556074-7551", "website": "https://friatva.se"},
    {"company_name": "Fria Tre AB", "orgnr": "556056-6258", "website": "https://friatre.se"},
    {"company_name": "Fria Fyra AB", "orgnr": "556042-7220", "website": "https://friafyra.se"},
]
#: Listspåret: ringlistan och ej kvalificerade. Varannan står i kundlistan.
LISTSPAR = [
    {"company_name": "Ringkunden AB", "orgnr": "556005-4909", "contact_phone": "090-10 00 01", "spar": "ring",
     "signal": "ring", "signal_detalj": "Bara telefon på sajten", "website": "https://ringkunden.se", "anstallda": 4},
    {"company_name": "Fria Ring AB", "orgnr": "556013-9700", "contact_phone": "090-10 00 02", "spar": "ring",
     "signal": "ring", "signal_detalj": "Bara telefon på sajten", "website": "https://friaring.se", "anstallda": 6},
    {"company_name": "Okvalad Kund Registernamn AB", "website": "https://okvaladkund.se",
     "signal": "listspar", "signal_detalj": "Ingen kontaktväg"},
    {"company_name": "Fria Okvalad AB", "signal": "listspar", "signal_detalj": "Ingen webbplats"},
]
#: Kundlistan så som kunden själv skrivit den: andra namn än registrets, och
#: inte alltid ett organisationsnummer.
KUNDLISTA = [
    {"company_name": "Nummerkunden", "orgnr": "5560360793"},
    {"company_name": "Namnkunden"},
    {"company_name": "DK Gruppen", "website": "domankunden.se"},
    {"company_name": "MK", "contact_email": "anna@mejlkunden.se"},
    {"company_name": "Ringkunden", "orgnr": "556005-4909"},
    {"company_name": "OK Bygg", "website": "https://okvaladkund.se/kontakt"},
]
LISTADE = {"Nummerkunden Registernamn AB", "Namnkunden AB", "Domänkunden Holding AB", "Mejlkunden Sverige AB",
           "Ringkunden AB", "Okvalad Kund Registernamn AB"}
FRIA = {"Fria Ett AB", "Fria Två AB", "Fria Tre AB", "Fria Fyra AB", "Fria Ring AB", "Fria Okvalad AB"}


async def _registret(icp, antal, *, listspar=None, **_k):
    listspar.extend(dict(r) for r in LISTSPAR)
    return [dict(k) for k in KANDIDATER]


async def _kor(storage: MemoryStorage, tenant_id: str, monkeypatch) -> dict:
    """En körning från sökrundan till sparade leads och listor. Returnerar
    vad som hamnade var, som bolagsnamn."""
    monkeypatch.setattr(korning, "hitta_bolag", _registret)
    monkeypatch.setattr(korning, "mat_webbplats", AsyncMock(return_value={"rader": [], "utdrag": ""}))
    monkeypatch.setattr(korning, "styrk", lambda kandidat, fakta: None)
    monkeypatch.setattr(korning.jev, "triage", AsyncMock(return_value=None))
    monkeypatch.setattr(korning, "forfiltrera", lambda *a, **k: None)

    k = korning.ny_korning(mal=len(KANDIDATER), scope="research", overrides=None, is_test=False)
    # Samma läsning som körningen gör före rundan (app/api/leads.py: _fyll_pa_last).
    uteslut = await upptagna.hamta(storage, tenant_id, kanal="mejl")
    await korning.sokrunda({}, {}, k, uteslut=uteslut)

    # Kandidaterna blir prospekt genom körningens egen väg, med den sista kontrollen.
    jobs = MemoryJobStore()
    app_state = SimpleNamespace(storage=storage, jobs=jobs)
    k["rundor"] = korning.MAX_RUNDOR
    batch_id = await jobs.create(tenant_id=tenant_id, status="processing")
    await jobs.complete(batch_id, {"korning": k})
    with patch("app.api.leads._las_korning", new=AsyncMock(return_value=({}, k))), \
         patch("app.api.leads.kontrollera_leads_budget", new=AsyncMock()), \
         patch("app.api.leads._spara_korning", new=AsyncMock()), \
         patch("app.api.leads._styrning", new=AsyncMock(return_value=None)), \
         patch("app.api.leads._lagg_prospektjobb", new=AsyncMock(return_value=[])):
        await _fyll_pa(app_state, {"tenant_id": tenant_id, "tenant_name": "Test"}, batch_id)
    await _spara_listspar(storage, tenant_id, k)

    leads = {p["company_name"] for p in await storage.list_prospects(tenant_id, limit=500)}
    ring = {p["company_name"] for p in await storage.list_prospects(tenant_id, limit=500) if p.get("contact_phone")
            and not p.get("contact_email")}
    listrader: set[str] = set()
    for lista in await storage.list_lead_lists(tenant_id, limit=50):
        if lista.get("kalla") == "crm":
            continue
        listrader |= {r["company_name"] for r in await storage.list_lead_list_items(tenant_id, lista["id"])}
    pool = {r["company_name"] for r in webbpool.rader_ur_korning(k)}
    return {"leads": leads, "ring": ring, "listrader": listrader, "pool": pool, "alla": leads | listrader | pool}


async def test_korningen_utan_kundlista_ger_alla_bolag(monkeypatch):
    """Kontrollen av själva provet: utan kundlista kommer varje bolag ut. Annars
    hade testet nedan kunnat bli grönt av att ingenting alls kom ut."""
    ut = await _kor(MemoryStorage(), "00000000-0000-4000-a000-000000000001", monkeypatch)
    assert LISTADE | FRIA <= ut["alla"]
    assert {"Domänkunden Holding AB", "Fria Ett AB"} <= ut["pool"]


async def test_inget_bolag_ur_kundlistan_kommer_ut_ur_korningen(monkeypatch):
    storage = MemoryStorage()
    tenant = "00000000-0000-4000-a000-000000000002"
    lista = await storage.create_lead_list(tenant, titel="Befintliga kunder", icp={}, antal=len(KUNDLISTA), kalla="crm")
    for rad in KUNDLISTA:
        await storage.add_lead_list_item(tenant, list_id=lista["id"], **rad)

    ut = await _kor(storage, tenant, monkeypatch)

    for var in ("leads", "ring", "listrader", "pool"):
        assert not (ut[var] & LISTADE), f"ett bolag ur kundlistan kom ut bland {var}: {sorted(ut[var] & LISTADE)}"
    assert FRIA <= ut["alla"], f"olistade bolag föll bort: {sorted(FRIA - ut['alla'])}"
    assert {"Fria Ett AB", "Fria Två AB", "Fria Tre AB", "Fria Fyra AB"} <= ut["leads"]


async def test_en_annan_kunds_kundlista_paverkar_inte_korningen(monkeypatch):
    storage = MemoryStorage()
    annan = "00000000-0000-4000-a000-0000000000ff"
    lista = await storage.create_lead_list(annan, titel="Befintliga kunder", icp={}, antal=len(KUNDLISTA), kalla="crm")
    for rad in KUNDLISTA:
        await storage.add_lead_list_item(annan, list_id=lista["id"], **rad)
    ut = await _kor(storage, "00000000-0000-4000-a000-000000000003", monkeypatch)
    assert LISTADE | FRIA <= ut["alla"]
