"""Kundens egen fot (Anton 2026-12-11): "den delen av foten ska också kunna
anpassas, så länge den innehåller länkarna som behövs."

Kunden skriver raderna och vad de två länkarna säger. Adresserna sätter
koden, så länken till policyn och avregistreringslänken finns alltid kvar, och
det som sparas prövas mot samma predikat som sändspärren läser.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.agent.leads_tools import lagstadgad_fot, provfot
from app.config import get_settings
from app.leads import egen_fot
from app.leads.send_guard import Avsandare, Utskick, _regel_1_avsandaridentifikation, _regel_2_avregistrering, _regel_4_personuppgiftsflagga
from app.leads.signatur import bygg_html
from app.leads.utskicksfot import bygg_fot, standarddelar
from app.main import app
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
POLICY = "https://exempelbolaget.se/integritet"
EGEN = {
    "text": "Exempelbolaget AB, org.nr 556000-0000\nVi skriver bara till företag.",
    "policytext": "Så hanterar vi personuppgifter",
    "avregistreringstext": "Slipp fler mejl från mig",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _normalisera(**over):
    return egen_fot.normalisera({**EGEN, **over}, foretagsnamn="Exempelbolaget AB", policy_url=POLICY)


def _fot(egen: dict, **over) -> str:
    return bygg_fot(**{
        "foretagsnamn": "Exempelbolaget AB", "orgnr": "556000-0000", "postadress": "Storgatan 1",
        "lank": "https://snajp.se/a/abcdefghijklmnop", "policy_url": POLICY, "egen": egen, **over,
    })


def test_foten_bar_kundens_rader_och_alltid_de_tva_lankarna():
    fot = _fot(_normalisera())
    assert fot.split("\n") == [
        "--",
        "Exempelbolaget AB, org.nr 556000-0000",
        "Vi skriver bara till företag.",
        f"Så hanterar vi personuppgifter: {POLICY}",
        "Slipp fler mejl från mig: https://snajp.se/a/abcdefghijklmnop",
    ]
    # Engelska utkast: samma text, och länken bär språket.
    assert _fot(_normalisera(), sprak="en").endswith("https://snajp.se/a/abcdefghijklmnop?l=en")
    # I mejlet är länktexten kundens, och ingen adress står naken.
    html = bygg_html("Hej!\n\n" + fot, None)
    assert f'<a href="{POLICY}" style="color:#8a8a8a;">Så hanterar vi personuppgifter</a>' in html
    assert '<a href="https://snajp.se/a/abcdefghijklmnop" style="color:#8a8a8a;">Slipp fler mejl från mig</a>' in html
    assert ">https://" not in html and "Vi skriver bara till företag." in html


def test_den_sparade_foten_gar_igenom_sandsparrens_regler():
    text = "Hej Anna!\n\n" + _fot(_normalisera())
    kw = {
        "avsandare": Avsandare(foretagsnamn="Exempelbolaget AB", orgnr="556000-0000", postadress="", minimal_fot=True),
        "utskick": Utskick(mottagare="anna.andersson@bolaget.se", amne="Hej", brodtext=text, foretagsnyckel="x", personlig_adress=True),
        "historik": None, "nu": datetime(2026, 12, 11, 9, tzinfo=timezone.utc),
    }
    for regel in (_regel_1_avsandaridentifikation, _regel_2_avregistrering, _regel_4_personuppgiftsflagga):
        assert regel(**kw) is None, regel.__name__


@pytest.mark.parametrize(
    ("over", "kod"),
    [
        ({"policytext": " "}, "lanktext_tom"),
        ({"avregistreringstext": ""}, "lanktext_tom"),
        ({"avregistreringstext": "Klicka på https://exempel.se"}, "lanktext_adress"),
        ({"policytext": "x" * 121}, "lanktext_lang"),
        ({"text": "\n".join(f"Rad {i}" for i in range(7))}, "text_lang"),
        ({"text": "Avregistrera: https://snajp.se/a/abcdefghijklmnop"}, "text_lank"),
        # Företagsnamnet står varken i raderna eller i länktexterna.
        ({"text": "Hälsningar från oss"}, "foretagsnamn_saknas"),
    ],
)
def test_det_som_hade_stoppat_utskicken_sparas_inte(over, kod):
    with pytest.raises(egen_fot.EgenFotFel) as fel:
        _normalisera(**over)
    assert fel.value.kod == kod and fel.value.sv and fel.value.en


def test_utan_policylank_finns_ingen_egen_fot_att_spara():
    with pytest.raises(egen_fot.EgenFotFel) as fel:
        egen_fot.normalisera(EGEN, foretagsnamn="Exempelbolaget AB", policy_url="")
    assert fel.value.kod == "policylank_saknas"


def test_policytexten_ska_kannas_igen_av_sparren_nar_adressen_inte_gor_det():
    # Adressen säger inte att det är en policy: då måste texten göra det.
    with pytest.raises(egen_fot.EgenFotFel) as fel:
        egen_fot.normalisera({**EGEN, "policytext": "Läs mer"}, foretagsnamn="Exempelbolaget AB", policy_url="https://exempelbolaget.se/om-oss")
    assert fel.value.kod == "policytext"
    ok = egen_fot.normalisera(EGEN, foretagsnamn="Exempelbolaget AB", policy_url="https://exempelbolaget.se/om-oss")
    assert ok["policytext"] == "Så hanterar vi personuppgifter"


def test_forvalet_ar_den_minimala_fotens_delar():
    delar = standarddelar(foretagsnamn="Exempelbolaget AB", orgnr="556000-0000", jag=True)
    assert delar == {
        "text": "Exempelbolaget AB, org.nr 556000-0000",
        "policytext": "Så behandlar Exempelbolaget AB personuppgifter",
        "avregistreringstext": "Vill du inte få fler mejl från mig",
    }
    # Förvalet går självt att spara.
    assert egen_fot.normalisera(delar, foretagsnamn="Exempelbolaget AB", policy_url=POLICY) == delar


def _kund(storage: MemoryStorage, **installningar) -> None:
    storage.tenants[TENANT] = {
        "id": TENANT, "name": "Exempelbolaget", "company_name": "Exempelbolaget AB", "orgnr": "556000-0000",
        "postal_address": "Storgatan 1, 111 22 Stockholm", "policy_url": POLICY,
    }
    storage.agent_settings[(TENANT, "leads")] = installningar


@pytest.mark.anyio
async def test_utkastets_fot_ar_kundens_men_kaspr_kontakten_far_kallan(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    storage = MemoryStorage()
    _kund(storage, fot_egen=_normalisera())

    text = await lagstadgad_fot(storage, TENANT, "anna.andersson@bolaget.se", "Hej Anna!")
    assert "Vi skriver bara till företag." in text and "personuppgiftsansvarig" not in text
    assert (await provfot(storage, TENANT)).endswith("Slipp fler mejl från mig: https://snajp.se/a/prov")

    kaspr = await lagstadgad_fot(storage, TENANT, "anna.andersson@bolaget.se", "Hej Anna!", kontakt_kalla="kaspr")
    assert "Kaspr" in kaspr and "personuppgiftsansvarig" in kaspr and "Vi skriver bara" not in kaspr

    # Byter kunden företagsnamn säger den egna foten inte längre vem som skriver: standardfoten går ut.
    storage.tenants[TENANT]["company_name"] = "Nya Namnet AB"
    bytt = await lagstadgad_fot(storage, TENANT, "anna.andersson@bolaget.se", "Hej Anna!")
    assert "Nya Namnet AB" in bytt and "Vi skriver bara" not in bytt


@pytest.mark.anyio
async def test_sparningen_byter_foten_i_osanda_utkast_och_aterstallningen_ger_standardfoten(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    kim = str(uuid.uuid4())

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Egenfot {uuid.uuid4().hex[:6]}"})
            assert svar.status_code == 201, svar.text
            kund, tenant_id = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            storage = app.state.storage
            storage.medlemmar[tenant_id] = {kim}
            storage.tenants[tenant_id]["policy_url"] = POLICY
            namn = storage.tenants[tenant_id]["name"]

            # Ett utkast som väntar på granskning, med standardfoten till en namngiven person.
            body = await lagstadgad_fot(storage, tenant_id, "anna.andersson@verkstaden.test", "Hej Anna!\n\nVänliga hälsningar,")
            assert "personuppgiftsansvarig" in body
            trad_id, meddelande = str(uuid.uuid4()), {"id": str(uuid.uuid4())}
            storage.outreach_threads.setdefault(tenant_id, {})[trad_id] = {
                "id": trad_id, "language_state": "sv", "prospect_email": "anna.andersson@verkstaden.test",
            }
            storage.outreach_messages.setdefault(tenant_id, []).append({
                "id": meddelande["id"], "thread_id": trad_id, "direction": "outbound", "sent_at": None,
                "body": body, "subject": "Hej",
            })
            storage.send_queue.setdefault(tenant_id, []).append({
                "id": str(uuid.uuid4()), "thread_id": trad_id, "scheduled_at": None, "status": "awaiting_review", "gate_checks": {},
            })

            vy = (await client.get("/api/leads/signaturer", headers=kund)).json()
            red = vy["fotredigering"]
            assert red["egen"] is None and red["standard"]["text"] == namn and red["policy_url"] == POLICY
            assert red["provlank"] == "https://snajp.se/a/prov"
            # Standardfoten som exempel, med kundens egna uppgifter: till en namngiven person
            # med stycket om personuppgifter, till en funktionsadress utan.
            person, funktion = vy["fot_standard"]["sv"], vy["fot_standard_funktion"]["sv"]
            assert person.startswith(f"--\n{namn}") and "personuppgiftsansvarig" in person
            assert funktion.startswith(f"--\n{namn}") and "personuppgiftsansvarig" not in funktion
            assert POLICY in person and POLICY in funktion and funktion.endswith("https://snajp.se/a/prov")

            # En säljare får inte ändra foten.
            saljare = {**kund, "X-Snajp-User": kim, "X-Snajp-Roll": "saljare"}
            nekad = await client.put("/api/leads/signaturer/fot", headers=saljare, json={**red["standard"]})
            assert nekad.status_code == 403

            # En fot utan företagsnamnet sparas inte, och felet säger varför.
            fel = await client.put("/api/leads/signaturer/fot", headers=kund, json={**red["standard"], "text": "Hej från oss", "policytext": "Vår policy för personuppgifter"})
            assert fel.status_code == 422 and fel.json()["detail"]["code"] == "fot_foretagsnamn_saknas"

            ny = {"text": f"{namn}\nVi skriver bara till företag.", "policytext": "Så hanterar vi personuppgifter", "avregistreringstext": "Slipp fler mejl"}
            sparad = await client.put("/api/leads/signaturer/fot", headers=kund, json=ny)
            assert sparad.status_code == 200, sparad.text
            assert sparad.json()["utkast_uppdaterade"] == 1 and sparad.json()["fotredigering"]["egen"] == ny
            assert sparad.json()["fot"]["sv"].split("\n")[-1] == "Slipp fler mejl: https://snajp.se/a/prov"
            # Exemplet är fortfarande Snajps fot, inte kundens egen.
            assert sparad.json()["fot_standard"]["sv"] == person and sparad.json()["fot_standard_funktion"]["sv"] == funktion
            nu = next(m for m in storage.outreach_messages[tenant_id] if m["id"] == meddelande["id"])["body"]
            assert "Vi skriver bara till företag." in nu and "personuppgiftsansvarig" not in nu
            # Utkastet behåller sin egen avregistreringslänk.
            lank = body.rsplit(": ", 1)[-1]
            assert nu.endswith(f"Slipp fler mejl: {lank}") and "/a/prov" not in nu

            aterstalld = await client.delete("/api/leads/signaturer/fot", headers=kund)
            assert aterstalld.status_code == 200 and aterstalld.json()["fotredigering"]["egen"] is None
            assert aterstalld.json()["utkast_uppdaterade"] == 1
            tillbaka = next(m for m in storage.outreach_messages[tenant_id] if m["id"] == meddelande["id"])["body"]
            assert tillbaka == body
