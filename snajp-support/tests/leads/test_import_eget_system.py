"""Listimportens endpoint anropad direkt av ett eget system (Antons handoff 2026-11-30 § 5).

`POST /api/leads/import` är byggd för webben, där webbläsaren redan har läst
filen och tolkat värdena (`lib/leads/import*.ts`, hårdtestad i
`importkorpus.test.ts`). Ett eget system som anropar den direkt skickar
värdena som det har dem. Uppmätt 2026-11-30, före rättningen:

* samma bolag med numret skrivet på nio sätt blev tre rader, inte en:
  momsformen (`SE556036079301`) gav en nyckel av fel siffror och ett tal ur ett
  kalkylblad (`5560360793.0`) ingen nyckel alls,
* **en befintlig kund i CRM-kundlistan kändes inte igen** när numret stod i
  momsform där, och importerades som ett nytt lead,
* ett organisationsnummer skickat som tal fällde hela importen med 422.

Det som står kvar och är Antons att avgöra står i handoffen § 10: endpointen
kräver kundens fulla nyckel, och två bolag som heter lika räknas som dubbletter
också när numren skiljer sig.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.leads import upptagna
from app.main import app
from tests.crm import kunddata as kd

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _former(n: str) -> list:
    return [f"{n[:6]}-{n[6:]}", n, f"16{n}", f"SE{n}01", f"{n[:6]} {n[6:]}", f"{n}.0", f"16{n[:6]}-{n[6:]}",
            f"SE {n[:6]}-{n[6:]} 01", f"{n[:6]}–{n[6:]}", f"se{n}01", int(n), float(n), f" {n} ", f"{n},0"]


def test_numret_ger_samma_nyckel_hur_det_an_ar_skrivet():
    for i in range(40):
        n = kd.orgnr(i)
        nycklar = {upptagna.orgnr_nyckel(f) for f in _former(n)}
        assert nycklar == {f"orgnr:{n}"}, (n, nycklar)
    # Det som inte är ett nummer ger ingen nyckel, och ingen gissning.
    for skrap in ("", None, "se registret", "55603607", "5,56036E+09", "SE55603607930123", 0, "-"):
        assert upptagna.orgnr_nyckel(skrap) is None, skrap
    # Tolv siffror utan SE framför är sekel och nummer, också när numret slutar på 01.
    assert upptagna.orgnr_nyckel("165560360701") == "orgnr:5560360701"


async def test_samma_bolag_i_alla_skrivsatt_blir_en_rad():
    n = kd.orgnr(7)
    former = _former(n)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            svar = await c.post("/api/leads/import", headers=DEMO, json={"titel": "Former", "rader": [
                {"company_name": f"Bolag i form {nr}", "orgnr": f} for nr, f in enumerate(former)]})
            assert svar.status_code == 201, svar.text
            ut = svar.json()
            assert ut["antal"] == 1 and ut["hoppade"]["dubbletter"] == len(former) - 1, ut


async def test_en_befintlig_kund_kanns_igen_pa_numret_i_varje_skrivsatt():
    """Kundlistan (`kalla='crm'`) är de bolag Iris aldrig får bearbeta. Numret ska fälla
    bolaget också när kundens system och listan skriver det olika och namnet inte är detsamma."""
    kunder = [(f"Befintlig Kund {nr} AB", f) for nr, f in enumerate(_former(kd.orgnr(11))[:10])]
    async with app.router.lifespan_context(app):
        async with _client() as c:
            for nr, (namn, form) in enumerate(kunder):
                n = kd.orgnr(100 + nr)
                skriven = _former(n)[nr]
                svar = await c.post("/api/leads/import", headers=DEMO, json={
                    "titel": f"Kunder {nr}", "kalla": "crm", "rader": [{"company_name": namn, "orgnr": skriven}]})
                assert svar.status_code == 201, svar.text
                # Samma bolag under ett annat namn, med numret skrivet på varje annat sätt.
                for annan in _former(n):
                    nytt = await c.post("/api/leads/import", headers=DEMO, json={
                        "titel": "Nya leads", "rader": [{"company_name": f"Holding {nr}", "orgnr": annan}]})
                    assert nytt.status_code == 422, (skriven, annan, nytt.text[:200])
                    assert "redan kunder" in nytt.json()["detail"], nytt.text
                granskad = (await c.post("/api/leads/import/granska", headers=DEMO, json={
                    "rader": [{"company_name": f"Holding {nr}", "orgnr": f} for f in _former(n)]})).json()
                assert set(granskad["flaggor"]) == {"kund"}, (skriven, granskad)


async def test_tal_och_tomma_varden_faller_inte_importen():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            svar = await c.post("/api/leads/import", headers=DEMO, json={"titel": "Eget system", "rader": [
                {"company_name": "Tal AB", "orgnr": int(kd.orgnr(20)), "contact_phone": 701234567, "ort": None},
                {"company_name": "Flyttal AB", "orgnr": float(kd.orgnr(21)), "website": "", "contact_email": None},
                {"company_name": None, "orgnr": kd.orgnr(22)},
                {"company_name": "   ", "orgnr": kd.orgnr(23)},
                {"company_name": "Skrap AB", "orgnr": "se registret", "avtalsslut": "tills vidare", "extra": {"Rabatt": 10}},
            ]})
            assert svar.status_code == 201, svar.text
            ut = svar.json()
            assert ut["antal"] == 3 and ut["hoppade"]["utan_bolag"] == 2, ut
            rader = (await c.get(f"/api/leads/listor/{ut['list']['id']}", headers=DEMO)).json()["items"]
            assert [r["company_name"] for r in rader] == ["Tal AB", "Flyttal AB", "Skrap AB"]
            assert rader[2]["avtalsslut"] is None and rader[2]["extra"] == {"Rabatt": "10"}


async def test_fem_tusen_rader_i_delar_och_taket_sager_ifran():
    sann = kd.sanning(5001)
    rader = [{"company_name": s["name"], "orgnr": kd.f_orgnr(s, s["i"]), "contact_phone": kd.f_telefon(s["nsn"], s["i"]),
              "website": kd.f_webb(s["domain"], s["i"]), "ort": s["address.city"]} for s in sann]
    async with app.router.lifespan_context(app):
        async with _client() as c:
            forsta = await c.post("/api/leads/import", headers=DEMO, json={"titel": "Hela kundstocken", "kalla": "crm",
                                                                           "rader": rader[:2500]})
            assert forsta.status_code == 201, forsta.text[:200]
            lid = forsta.json()["list"]["id"]
            andra = await c.post("/api/leads/import", headers=DEMO, json={"list_id": lid, "kalla": "crm",
                                                                          "rader": rader[2500:5000]})
            assert andra.status_code == 201 and andra.json()["list"]["item_count"] == 5000, andra.text[:200]
            # Samma rader igen: allt är dubbletter, ingenting läggs till.
            igen = await c.post("/api/leads/import", headers=DEMO, json={"list_id": lid, "kalla": "crm",
                                                                         "rader": rader[:2500]})
            assert igen.status_code == 201 and igen.json()["antal"] == 0 and igen.json()["hoppade"]["dubbletter"] == 2500
            over = await c.post("/api/leads/import", headers=DEMO, json={"list_id": lid, "kalla": "crm",
                                                                         "rader": rader[5000:]})
            assert over.status_code == 422 and "5 000" in over.json()["detail"], over.text[:200]
