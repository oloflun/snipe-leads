"""Sändspärren läser kundens uppladdade kundlista (P10, 2026-12-05).

Förut lästes kundens kunder bara ur supportens kundregister och CRM:ets
kundadresser. Ett lead som fanns före uppladdningen av kundlistan kunde därför
få ett utskick, fast bolaget nu står som kund."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.leads import scheduler
from app.storage.memory import MemoryStorage

A = "00000000-0000-4000-a000-000000000001"
B = "00000000-0000-4000-a000-0000000000ff"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _lead(storage, tenant_id: str, namn: str, *, epost: str, orgnr: str | None = None,
                webbplats: str | None = None) -> dict:
    p = await storage.create_prospect(tenant_id, company_name=namn, contact_email=epost, origin="manual",
                                      profil={"website": webbplats} if webbplats else None)
    if orgnr:
        await storage.update_prospect(tenant_id, p["id"], orgnr=orgnr)
    return await storage.get_prospect(tenant_id, p["id"])


async def _beslut(storage, tenant_id: str, lead: dict):
    trad = {"prospect_id": lead["id"], "prospect_email": lead["contact_email"]}
    return await scheduler._kor_send_guard(storage, tenant_id, trad, {}, now=datetime.now(timezone.utc))


async def _kundlista(storage, tenant_id: str, **rad) -> dict:
    lista = await storage.create_lead_list(tenant_id, titel="Befintliga kunder", icp={}, antal=1, kalla="crm")
    await storage.add_lead_list_item(tenant_id, list_id=lista["id"], **rad)
    return lista


async def test_ett_lead_som_sedan_laggs_i_kundlistan_far_inget_utskick():
    storage = MemoryStorage()
    lead = await _lead(storage, A, "Kunden AB", epost="vd@kunden.se", orgnr="5560360793")
    assert (await _beslut(storage, A, lead)).regel != "kundlista"

    await _kundlista(storage, A, company_name="Kunden Aktiebolag i Umeå", orgnr="556036-0793")
    beslut = await _beslut(storage, A, lead)
    assert (beslut.atgard, beslut.regel) == (scheduler.SG_BLOCKERA, "kundlista")
    # Skälet säger vad som stoppade, aldrig vilket bolag eller vilken adress.
    assert "kundlista" in beslut.skal.casefold()
    assert "kunden" not in beslut.skal.casefold().replace("kundlista", "") and "@" not in beslut.skal


async def test_kundlistan_stoppar_pa_namn_och_pa_doman():
    storage = MemoryStorage()
    pa_namn = await _lead(storage, A, "Namnkunden AB", epost="info@namnkunden.se")
    pa_doman = await _lead(storage, A, "Registernamnet AB", epost="vd@varumarket.se")
    pa_webb = await _lead(storage, A, "Tredje Bolaget AB", epost="anna@gmail.com", webbplats="https://tredje.se")
    fri = await _lead(storage, A, "Fria Bolaget AB", epost="vd@fria.se")
    lista = await _kundlista(storage, A, company_name="Namnkunden")
    await storage.add_lead_list_item(A, list_id=lista["id"], company_name="Varumärket", website="www.varumarket.se")
    await storage.add_lead_list_item(A, list_id=lista["id"], company_name="Tredje", website="tredje.se")

    for lead in (pa_namn, pa_doman, pa_webb):
        assert (await _beslut(storage, A, lead)).regel == "kundlista", lead["company_name"]
    assert (await _beslut(storage, A, fri)).regel != "kundlista"


async def test_en_annan_kunds_kundlista_och_en_vanlig_lista_stoppar_ingenting():
    storage = MemoryStorage()
    lead = await _lead(storage, A, "Kunden AB", epost="vd@kunden.se", orgnr="5560360793")
    await _kundlista(storage, B, company_name="Kunden AB", orgnr="5560360793")
    # En vanlig leadslista hos samma kund är inga kunder: leadet får sitt mejl.
    vanlig = await storage.create_lead_list(A, titel="Bygg i Umeå", icp={}, antal=1)
    await storage.add_lead_list_item(A, list_id=vanlig["id"], company_name="Kunden AB", orgnr="5560360793")
    assert (await _beslut(storage, A, lead)).regel != "kundlista"


async def test_gar_kundlistan_inte_att_lasa_vantar_utskicket(monkeypatch):
    storage = MemoryStorage()
    lead = await _lead(storage, A, "Kunden AB", epost="vd@kunden.se")

    async def trasig(tenant_id):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(storage, "lista_kundlistans_bolag", trasig)
    beslut = await _beslut(storage, A, lead)
    assert (beslut.atgard, beslut.regel) == (scheduler.SG_KOLA_OM, "kundlista_okand")


async def test_en_sparrad_doman_stoppar_ocksa_underdomaner_och_punycode():
    """Granskningen 2026-12-06 (2e): spärrlistans domän kund.se stoppar också
    vd@mail.kund.se, och åkeri.se samma adress skriven som xn--keri-poa.se."""
    from datetime import datetime, timezone

    from app.crm import sparr
    from app.leads import scheduler

    storage = MemoryStorage()
    await sparr.lagg_till(storage, A, kanal="mejl", slag="doman", varde="sparrad.se", orsak="kunden_bad", kalla="app")
    await sparr.lagg_till(storage, A, kanal="mejl", slag="doman", varde="åkeri.se", orsak="kunden_bad", kalla="app")
    nu = datetime.now(timezone.utc)
    for adress in ("vd@sparrad.se", "vd@mail.sparrad.se", "info@xn--keri-poa.se", "info@post.ÅKERI.se"):
        beslut = await scheduler._kor_send_guard(storage, A, {"prospect_email": adress}, {}, now=nu)
        assert (beslut.atgard, beslut.regel) == (scheduler.SG_BLOCKERA, "sparrad_doman"), adress
    for adress in ("vd@intesparrad.se", "vd@sparrad.se.example.com"):
        beslut = await scheduler._kor_send_guard(storage, A, {"prospect_email": adress}, {}, now=nu)
        assert beslut.regel != "sparrad_doman", adress


# -- Kunder uppladdade i Snajp CRM (Sebbe 2026-12-18, Buddy AB) ----------------------


async def _crm_bolag(storage, tenant_id: str, **falt) -> dict:
    from app.crm import synk

    bolag, _ = await synk.skapa(storage, tenant_id, "bolag", falt, kalla="import")
    return bolag


async def test_en_kund_uppladdad_i_crm_stoppas_aven_med_en_annan_adress_an_crmets():
    """Leadet hittades med info@ före uppladdningen; CRM:et har bara bolaget.
    Förut stoppades CRM-kunder bara på sina adresser, och mejlet gick."""
    storage = MemoryStorage()
    pa_nummer = await _lead(storage, A, "Buddy Kund AB", epost="info@buddykund.se", orgnr="5560360793")
    pa_namn = await _lead(storage, A, "Namnkunden AB", epost="info@namnkunden.se")
    pa_doman = await _lead(storage, A, "Registernamnet AB", epost="hej@varumarket.se")
    for lead in (pa_nummer, pa_namn, pa_doman):
        assert (await _beslut(storage, A, lead)).regel != "kundlista"

    await _crm_bolag(storage, A, namn="Buddy Kund Aktiebolag", orgnr="556036-0793", relation="kund")
    await _crm_bolag(storage, A, namn="Namnkunden", relation="kund")
    await _crm_bolag(storage, A, namn="Varumärket", webbplats="https://www.varumarket.se", relation="kund")
    for lead in (pa_nummer, pa_namn, pa_doman):
        beslut = await _beslut(storage, A, lead)
        assert (beslut.atgard, beslut.regel) == (scheduler.SG_BLOCKERA, "kundlista"), lead["company_name"]


async def test_prospekt_och_tidigare_kunder_i_crm_stoppas_inte():
    """Leads som flyttats till CRM:et bearbetas (relationen prospekt), och en
    tidigare kund är fri att bearbeta (Antons svar 2026-11-26)."""
    storage = MemoryStorage()
    prospekt = await _lead(storage, A, "Prospektet AB", epost="vd@prospektet.se")
    tidigare = await _lead(storage, A, "Tidigare AB", epost="vd@tidigare.se")
    await _crm_bolag(storage, A, namn="Prospektet AB", relation="prospekt")
    await _crm_bolag(storage, A, namn="Tidigare AB", relation="tidigare_kund")
    for lead in (prospekt, tidigare):
        assert (await _beslut(storage, A, lead)).regel != "kundlista", lead["company_name"]


async def test_en_annan_kunds_crm_stoppar_ingenting():
    storage = MemoryStorage()
    lead = await _lead(storage, A, "Kunden AB", epost="info@kunden.se", orgnr="5560360793")
    await _crm_bolag(storage, B, namn="Kunden AB", orgnr="5560360793", relation="kund")
    assert (await _beslut(storage, A, lead)).regel != "kundlista"
