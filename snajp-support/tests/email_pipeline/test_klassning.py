"""Klassningen av inkommande mejl (plan del D, migration 084): support, lead
eller ej relaterat — kodregler först, Jev bara när den är säker, annars
standard. Jev och LLM är stubbade; lagret är MemoryStorage."""

from __future__ import annotations

import pytest

from app.email_pipeline import klassning
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-00000000d0d0"
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _mejl(fran: str, amne: str = "Fråga", text: str = "Hej, en fråga om ordern."):
    return {"id": "e1", "from_email": fran, "from_name": None, "subject": amne, "body_text": text}


async def test_avregistrerad_avsandare_ar_ej_relaterat():
    storage = MemoryStorage()
    await storage.add_suppression(TENANT, email="spam@exempel.se", reason="avregistrerad")
    ut = await klassning.klassa(storage, TENANT, _mejl("Spam@Exempel.se"))
    assert ut["klass"] == "ej_relaterat" and ut["kalla"] == "regel"


async def test_nyhetsbrev_och_noreply_ar_ej_relaterat():
    storage = MemoryStorage()
    assert (await klassning.klassa(storage, TENANT, _mejl("info@x.se", amne="Vårt nyhetsbrev v40")))["klass"] == "ej_relaterat"
    assert (await klassning.klassa(storage, TENANT, _mejl("noreply@bank.se", amne="Kontoutdrag")))["klass"] == "ej_relaterat"


async def test_prospektets_adress_och_doman_ar_lead():
    storage = MemoryStorage()
    p = await storage.create_prospect(
        TENANT, company_name="Alfa Bygg AB", contact_email="vd@alfabygg.se", origin="import",
        profil={"website": "https://www.alfabygg.se"},
    )
    trad = await storage.ensure_outreach_thread(TENANT, prospect_id=p["id"])
    ut = await klassning.klassa(storage, TENANT, _mejl("vd@alfabygg.se"))
    assert ut["klass"] == "lead" and ut["prospect_id"] == p["id"] and ut["thread_id"] == str(trad["id"])
    # Annan adress på samma domän → samma prospekt (granskningsfokus 4).
    ut2 = await klassning.klassa(storage, TENANT, _mejl("ekonomi@alfabygg.se"))
    assert ut2["klass"] == "lead" and ut2["prospect_id"] == p["id"]
    # Gratisdomän matchar aldrig på domän.
    p2 = await storage.create_prospect(TENANT, company_name="Beta", contact_email="beta@gmail.com", origin="import")
    assert p2
    assert (await klassning.klassa(storage, TENANT, _mejl("annan@gmail.com")))["klass"] == "support"


async def test_brevladans_syfte_leads_ger_lead():
    storage = MemoryStorage()
    ut = await klassning.klassa(storage, TENANT, _mejl("ny@kund.se"), syfte="leads")
    assert ut["klass"] == "lead" and ut["kalla"] == "syfte"


async def test_jev_avgor_bara_nar_den_ar_saker(monkeypatch):
    storage = MemoryStorage()
    monkeypatch.setattr(klassning, "_jev_nyckel", lambda: True)

    async def _saker(state, fragor):
        return {"klass": {"choice": "lead", "confidence": 0.95}}

    async def _osaker(state, fragor):
        return {"klass": {"choice": "ej_relaterat", "confidence": 0.6}}

    monkeypatch.setattr(klassning.jev, "fraga", _saker)
    ut = await klassning.klassa(storage, TENANT, _mejl("ny@kund.se"), med_jev=True)
    assert ut["klass"] == "lead" and ut["kalla"] == "jev"
    monkeypatch.setattr(klassning.jev, "fraga", _osaker)
    ut = await klassning.klassa(storage, TENANT, _mejl("ny@kund.se"), med_jev=True)
    assert ut["klass"] == "support" and ut["kalla"] == "standard"

    async def _faller(state, fragor):
        raise RuntimeError("nere")

    monkeypatch.setattr(klassning.jev, "fraga", _faller)
    assert (await klassning.klassa(storage, TENANT, _mejl("ny@kund.se"), med_jev=True))["klass"] == "support"


async def test_jev_ser_aldrig_adresser_och_fragas_bara_med_lov(monkeypatch):
    """INKORG_JEV: utan `med_jev` inget anrop alls; med det bara domän och
    text utan adresser/telefon (Antons beslut 2026-09-30 i app/leads/jev.py)."""
    storage = MemoryStorage()
    monkeypatch.setattr(klassning, "_jev_nyckel", lambda: True)
    sett = []

    async def _fanga(state, fragor):
        sett.append(state)
        return {"klass": {"choice": "lead", "confidence": 0.7}}

    monkeypatch.setattr(klassning.jev, "fraga", _fanga)
    mejl = _mejl("anna@kund.se", text="Ring mig på 070-123 45 67 eller anna@kund.se")
    await klassning.klassa(storage, TENANT, mejl)
    assert sett == []
    ut = await klassning.klassa(storage, TENANT, mejl, med_jev=True)
    assert ut["kalla"] == "standard" and ut["jev"] == {"klass": "lead", "konfidens": 0.7}
    skickat = repr(sett[0])
    assert "anna@" not in skickat and "070-123" not in skickat and sett[0]["sender_domain"] == "kund.se"


async def test_standard_ar_support():
    storage = MemoryStorage()
    ut = await klassning.klassa(storage, TENANT, _mejl("kund@foretag.se"))
    assert ut == {"klass": "support", "kalla": "standard", "stodrad": None, "prospect_id": None, "thread_id": None, "jev": None}


async def test_lagret_bar_klass_och_filtrerar():
    """update_email(klass=…) och list_emails(klass=…) i minneslagret — samma
    kontrakt som Postgres (INV-STORE-001)."""
    storage = MemoryStorage()
    e = await storage.save_email(
        TENANT, provider="mock", provider_message_id="m1", from_email="vd@alfabygg.se",
        from_name="VD", subject="Svar", body_text="Ja tack", received_at=None,
    )
    await storage.update_email(TENANT, e["id"], klass="lead", klass_kalla="regel", status="lead")
    rader = await storage.list_emails(TENANT, klass="lead", is_test=None)
    assert [r["id"] for r in rader] == [e["id"]] and rader[0]["klass_kalla"] == "regel"
    assert await storage.list_emails(TENANT, klass="support", is_test=None) == []


async def test_utskick_enligt_headers_och_maskinadress_ar_ej_relaterat():
    """Alunix 2026-10-04: Railway-, Google Cloud- och Render-notiser blev
    kundärenden och eskalerades. Headerflaggan, maskinadressen var som helst i
    lokaldelen och sidfoten fäller dem före Jev."""
    storage = MemoryStorage()
    med_header = {**_mejl("team@railway.app", amne="Sandboxes are here"), "automatutskick": True}
    assert (await klassning.klassa(storage, TENANT, med_header))["klass"] == "ej_relaterat"
    for fran in ("CloudPlatform-noreply@google.com", "notifications@github.com", "mailer-daemon@x.se"):
        assert (await klassning.klassa(storage, TENANT, _mejl(fran)))["klass"] == "ej_relaterat", fran
    sidfot = _mejl("hej@verktyg.io", amne="Nyheter i oktober", text="Massa text.\n\nAvregistrera dig här.")
    assert (await klassning.klassa(storage, TENANT, sidfot))["klass"] == "ej_relaterat"
    # En kund som nämner no-reply mitt i ett ärende är fortfarande ett ärende.
    kund = _mejl("anna@kund.se", text="Jag fick ett mejl från no-reply men inget kvitto. Kan ni hjälpa?")
    assert (await klassning.klassa(storage, TENANT, kund))["klass"] == "support"


async def test_kontaktpersonens_svar_med_listheader_ar_lead_men_bolagets_utskick_inte():
    storage = MemoryStorage()
    await storage.create_prospect(
        TENANT, company_name="Alfa Bygg AB", contact_email="vd@alfabygg.se", origin="import",
        profil={"website": "https://www.alfabygg.se"},
    )
    svar = {**_mejl("vd@alfabygg.se"), "automatutskick": True}
    assert (await klassning.klassa(storage, TENANT, svar))["klass"] == "lead"
    nyhetsbrev = {**_mejl("nyheter@alfabygg.se"), "automatutskick": True}
    assert (await klassning.klassa(storage, TENANT, nyhetsbrev))["klass"] == "ej_relaterat"


async def test_exakt_adress_gar_fore_doman_nar_tva_prospekt_delar_doman():
    """Fel 4 (2026-12-04): förut vann första prospektet i listan på domän, fast
    ett annat prospekt hade avsändarens exakta adress."""
    storage = MemoryStorage()
    forsta = await storage.create_prospect(
        TENANT, company_name="Alfa Bygg AB", contact_email="vd@alfabygg.se", origin="import",
        profil={"website": "https://www.alfabygg.se"},
    )
    andra = await storage.create_prospect(
        TENANT, company_name="Alfa Bygg Service AB", contact_email="service@alfabygg.se", origin="import",
        profil={"website": "https://www.alfabygg.se"},
    )
    assert forsta["id"] != andra["id"]
    # Båda håll: vilket prospekt listan än lämnar först ska den exakta träffen vinna.
    ut = await klassning.klassa(storage, TENANT, _mejl("service@alfabygg.se"))
    assert ut["klass"] == "lead" and ut["prospect_id"] == andra["id"]
    ut = await klassning.klassa(storage, TENANT, _mejl("vd@alfabygg.se"))
    assert ut["klass"] == "lead" and ut["prospect_id"] == forsta["id"]


async def test_tradens_svarsadress_ar_en_exakt_traff_och_raknas_som_kontakten():
    """En kollega som svarat förut (trådens svarsadress, migration 175) hittar sin
    tråd på exakt adress, före ett annat prospekt på samma domän, och hens svar
    räknas inte som ett utskick bara för att mejlklienten satt en listheader."""
    storage = MemoryStorage()
    forsta = await storage.create_prospect(
        TENANT, company_name="Alfa Bygg AB", contact_email="vd@alfabygg.se", origin="import",
        profil={"website": "https://www.alfabygg.se"},
    )
    # Det senare prospektet listas först: en domänträff hade landat här.
    await storage.create_prospect(
        TENANT, company_name="Alfa Bygg Service AB", contact_email="service@alfabygg.se", origin="import",
        profil={"website": "https://www.alfabygg.se"},
    )
    trad = await storage.ensure_outreach_thread(TENANT, prospect_id=forsta["id"])
    await storage.satt_svarsadress(TENANT, trad["id"], epost="Sara.Lind@alfabygg.se", namn="Sara Lind")
    svar = {**_mejl("sara.lind@alfabygg.se"), "automatutskick": True}
    ut = await klassning.klassa(storage, TENANT, svar)
    assert ut["klass"] == "lead" and ut["prospect_id"] == forsta["id"] and ut["thread_id"] == str(trad["id"])


# -- Kontomejl (planen 2026-12-04, del C, fel 3) -------------------------------


@pytest.mark.parametrize(
    ("fran", "amne", "text", "automat"),
    [
        ("noreply@leverantor.se", "Faktura 10442 från Leverantören", "Fakturan förfaller den 15 december.", False),
        ("support@snajp.se", "Er provperiod hos Snajp går ut imorgon", "Hej! Provperioden går ut imorgon.", True),
        ("billing@saas.example", "Action required", "Your payment failed. We could not charge your card.", True),
        ("notifications@host.example", "Ditt konto", "Ditt konto stängs om sju dagar om fakturan inte betalas.", False),
        ("info@inkasso.example", "Ärende 77", "Skulden har lämnats till inkasso.", True),
    ],
)
async def test_maskinskickat_mejl_om_kundens_konto_ar_kontomejl(fran, amne, text, automat):
    ut = await klassning.klassa(MemoryStorage(), TENANT, {**_mejl(fran, amne, text), "automatutskick": automat})
    assert ut["klass"] == "kontomejl" and ut["kalla"] == "regel"


async def test_faktura_fran_en_manniska_ar_support():
    """Grundpromptens regel om betalningsproblem gäller där, inte kodregeln."""
    ut = await klassning.klassa(MemoryStorage(), TENANT, _mejl("anna@kund.se", "Fakturan är fel", "Ni har dubbeldebiterat mig."))
    assert ut["klass"] == "support"


async def test_nyhetsbrev_ar_fortfarande_ej_relaterat():
    storage = MemoryStorage()
    brev = {**_mejl("nyheter@butik.se", "Vårt nyhetsbrev: betala mot faktura", "Nu kan du betala mot faktura. Avregistrera dig här."), "automatutskick": True}
    assert (await klassning.klassa(storage, TENANT, brev))["klass"] == "ej_relaterat"
    reklam = {**_mejl("kampanj@butik.se", "Veckans erbjudanden", "Spara 20 % på allt. Klicka här för att avregistrera dig"), "automatutskick": True}
    assert (await klassning.klassa(storage, TENANT, reklam))["klass"] == "ej_relaterat"
