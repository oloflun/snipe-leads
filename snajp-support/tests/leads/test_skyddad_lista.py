"""Skyddad uteslutningslista (P10, migration 200): servern får bara
kontrollsummor, och Iris hoppar ändå över bolagen."""

from __future__ import annotations

import json
import logging
import pathlib

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.leads import upptagna
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
VEKTORER = json.loads(
    (pathlib.Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "uteslutning_vektorer.json")
    .read_text(encoding="utf-8")
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _kund(c, slug: str) -> tuple[dict, str]:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    return {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]


def _rad(salt: str, **bolag) -> dict:
    """Det webbläsaren skickar för ett bolag: bara summorna."""
    return {"summor": upptagna.radsummor(salt, bolag.get("namn"), bolag.get("orgnr"),
                                         webbplats=bolag.get("webbplats"), epost=bolag.get("epost"))}


# -- Summan ------------------------------------------------------------------


def test_provvektorerna_ger_samma_nycklar_och_summor_som_webblasaren():
    """Samma fil läses av lib/leads/uteslutning.test.ts: glider normaliseringen
    isär mellan webbläsaren och servern känns kundens kunder inte igen."""
    salt = VEKTORER["salt"]
    assert len(VEKTORER["fall"]) >= 21
    for fall in VEKTORER["fall"]:
        i = fall["in"]
        assert upptagna.summanycklar(i.get("namn"), i.get("orgnr"), webbplats=i.get("webbplats"),
                                     epost=i.get("epost"), foraldrar=i.get("foraldrar", False)) == fall["nycklar"], i
        assert upptagna.radsummor(salt, i.get("namn"), i.get("orgnr"), webbplats=i.get("webbplats"),
                                  epost=i.get("epost"), foraldrar=i.get("foraldrar", False)) == fall["summor"], i


def test_domankandidaterna_och_flernivasuffixen_ar_desamma_som_webblasarens():
    """Granskningen 2026-12-06 (2e): en underdomän (shop.kund.se) känns igen mot
    den listade domänen (kund.se), aldrig tvärtom, och ett flernivåsuffix
    (co.uk) är aldrig en domän i sig. Listan över suffixen står i båda
    språken och ska vara densamma."""
    import re

    for fall in VEKTORER["domankandidater"]:
        assert upptagna.domankandidater(fall["vard"]) == fall["kandidater"], fall
    ts = (pathlib.Path(__file__).resolve().parents[3] / "lib" / "leads" / "uteslutning.ts").read_text(encoding="utf-8")
    block = re.search(r"const FLERNIVASUFFIX = new Set\(\[(.*?)\]\)", ts, re.S)
    assert block, "FLERNIVASUFFIX saknas i lib/leads/uteslutning.ts"
    assert set(re.findall(r'"([^"]+)"', block.group(1))) == set(upptagna.FLERNIVASUFFIX)
    assert {"co.uk", "com.au"} <= upptagna.FLERNIVASUFFIX


def test_underdomanen_och_punycode_kanns_igen_mot_den_skyddade_listan():
    """Kandidatens domän och varje överordnad domän räknas om till summor: en
    kund listad som kund.se fäller shop.kund.se, och åkeri.se är xn--keri-poa.se."""
    salt = VEKTORER["salt"]
    avtryck = "test-underdoman"
    upptagna._SALTER[avtryck] = bytes.fromhex(salt)
    try:
        sedda = {f"summor:{avtryck}", *(f"summa:{s}" for s in
                 upptagna.radsummor(salt, "Listnamnet", None, webbplats="https://www.åkeri.se"))}
        assert upptagna.upptagen(sedda, "Annat AB", "5560125790", webbplats="xn--keri-poa.se")
        assert upptagna.upptagen(sedda, "Annat AB", "5560125790", epost="vd@post.åkeri.se")
        assert upptagna.upptagen(sedda, "Annat AB", "5560125790", webbplats="//www.shop.ÅKERI.se/")
        assert not upptagna.upptagen(sedda, "Annat AB", "5560125790", webbplats="akeri.se")
        assert not upptagna.upptagen(sedda, "Annat AB", "5560125790", webbplats="åkeri.se.example.com")
    finally:
        upptagna._SALTER.pop(avtryck, None)


def test_summan_beror_pa_saltet_och_ar_64_hextecken():
    a = upptagna.radsummor("11" * 32, "Kunden AB", "556036-0793")
    b = upptagna.radsummor("22" * 32, "Kunden AB", "556036-0793")
    assert len(a) == 2 and all(len(s) == 64 and int(s, 16) >= 0 for s in a)
    assert not set(a) & set(b)


# -- Uppladdningen och uteslutningen -----------------------------------------


async def test_skyddad_lista_utesluter_pa_nummer_namn_och_doman_utan_klartext():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0001")
            forsta = (await c.get("/api/leads/uteslutning", headers=kund)).json()
            salt = forsta["salt"]
            assert len(salt) == 64 and forsta["listor"] == []
            # Saltet är detsamma vid nästa läsning: annars blir summorna oläsliga.
            assert (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"] == salt

            svar = await c.post("/api/leads/uteslutning", headers=kund, json={
                "titel": "Befintliga kunder",
                "rader": [
                    _rad(salt, namn="Nummerkunden", orgnr="556036-0793"),
                    _rad(salt, namn="Namnkunden AB"),
                    _rad(salt, namn="Varumärket", webbplats="https://www.domankunden.se/om"),
                ],
            })
            assert svar.status_code == 201, svar.text
            lista = svar.json()["list"]
            assert svar.json()["antal"] == 3 and lista["skyddad"] is True and lista["kalla"] == "crm"

            storage = app.state.storage
            sedda = await upptagna.hamta(storage, tenant_id)
            assert upptagna.upptagen(sedda, "Helt annat registernamn AB", "5560360793")
            assert upptagna.upptagen(sedda, "Namnkunden")
            assert upptagna.upptagen(sedda, "Registernamnet AB", None, webbplats="domankunden.se")
            assert not upptagna.upptagen(sedda, "Fria Bolaget AB", "5560160680", webbplats="fria.se")
            # Mängden överlever det körningen gör med den: union och en ny mängd.
            blandad = {n for n in (sedda | {"annat bolag"}) if n != "x"}
            assert upptagna.upptagen(upptagna.nycklar(blandad), "Namnkunden")

            # Ingenting i lagringen bär klartext: varken rader eller listans fält.
            assert await storage.list_lead_list_items(tenant_id, lista["id"]) == []
            dump = json.dumps([r for r in await storage.lista_upptagna_bolag(tenant_id)], default=str)
            for ord_ in ("Nummerkunden", "Namnkunden", "domankunden", "5560360793"):
                assert ord_ not in dump

            # Listan syns bland listorna med antalet, och i uteslutningens egen läsning.
            listor = (await c.get("/api/leads/listor", headers=kund)).json()["lists"]
            assert [(l["skyddad"], l["item_count"]) for l in listor if l["id"] == lista["id"]] == [(True, 3)]
            egna = (await c.get("/api/leads/uteslutning", headers=kund)).json()["listor"]
            assert [(l["id"], l["antal"]) for l in egna] == [(lista["id"], 3)]


async def test_klartext_tas_aldrig_emot():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, _ = await _kund(c, "kund-skydd0002")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            bra = _rad(salt, namn="Kunden AB")
            for kropp in (
                {"titel": "K", "rader": [{**bra, "company_name": "Kunden AB"}]},
                {"titel": "K", "rader": [{**bra, "orgnr": "556036-0793"}]},
                {"titel": "K", "rader": [{"summor": ["Kunden AB"]}]},
                {"titel": "K", "rader": [{"summor": ["556036-0793"]}]},
                {"titel": "K", "rader": [{"summor": []}]},
                {"titel": "K", "rader": [bra], "website": "kunden.se"},
            ):
                svar = await c.post("/api/leads/uteslutning", headers=kund, json=kropp)
                assert svar.status_code == 422, kropp
            assert (await c.get("/api/leads/uteslutning", headers=kund)).json()["listor"] == []


async def test_en_annan_kund_ser_varken_lista_salt_eller_traff():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            a, a_id = await _kund(c, "kund-skydd0003")
            b, b_id = await _kund(c, "kund-skydd0004")
            salt_a = (await c.get("/api/leads/uteslutning", headers=a)).json()["salt"]
            salt_b = (await c.get("/api/leads/uteslutning", headers=b)).json()["salt"]
            assert salt_a != salt_b
            rad = _rad(salt_a, namn="Kunden AB", orgnr="556036-0793")
            lista = (await c.post("/api/leads/uteslutning", headers=a, json={"titel": "K", "rader": [rad]})).json()["list"]

            assert (await c.get("/api/leads/uteslutning", headers=b)).json()["listor"] == []
            assert not upptagna.upptagen(await upptagna.hamta(app.state.storage, b_id), "Kunden AB", "5560360793")
            # B kan varken fråga mot A:s summor eller fylla på A:s lista.
            fraga = await c.post("/api/leads/uteslutning/finns", headers=b, json={"summor": rad["summor"]})
            assert fraga.json() == {"finns": False}
            assert (await c.post("/api/leads/uteslutning", headers=b,
                                 json={"list_id": lista["id"], "rader": [rad]})).status_code == 404
            assert (await c.post("/api/leads/uteslutning/finns", headers=a,
                                 json={"summor": rad["summor"]})).json() == {"finns": True}


async def test_fragan_tar_bara_ett_bolag_i_taget():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, _ = await _kund(c, "kund-skydd0005")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            manga = [s for i in range(5) for s in upptagna.radsummor(salt, f"Bolag {i} AB", None, webbplats=f"b{i}.se")]
            assert len(manga) == 10
            assert (await c.post("/api/leads/uteslutning/finns", headers=kund, json={"summor": manga})).status_code == 422
            # Den längsta frågan för ett bolag ryms: nummer, namn och sex domäner.
            en = upptagna.radsummor(salt, "Bolaget", "5560360793", webbplats="a.b.c.d.e.f.g.bolaget.se",
                                    foraldrar=True)
            assert len(en) == 8
            assert (await c.post("/api/leads/uteslutning/finns", headers=kund, json={"summor": en})).status_code == 200


async def test_demonyckeln_och_kundbesoket_nekas():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            assert (await c.get("/api/leads/uteslutning", headers=DEMO)).status_code == 403
            assert (await c.post("/api/leads/uteslutning", headers=DEMO,
                                 json={"titel": "K", "rader": [{"summor": ["ab" * 32]}]})).status_code == 403
            kund, _ = await _kund(c, "kund-skydd0006")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            # Kundbesöket: proxyn lägger is_test i kroppen på varje skrivning.
            besok = await c.post("/api/leads/uteslutning", headers=kund,
                                 json={"titel": "K", "rader": [_rad(salt, namn="Kunden AB")], "is_test": True})
            assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok"
            # Frågan nekas också: annars kunde den som tittar som kunden pröva bolag efter bolag.
            fraga = await c.post("/api/leads/uteslutning/finns", headers=kund,
                                 json={"summor": _rad(salt, namn="Kunden AB")["summor"], "is_test": True})
            assert fraga.status_code == 403 and fraga.json()["detail"]["code"] == "kundbesok"


async def test_pafyllning_radering_och_taket():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0007")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            lista = (await c.post("/api/leads/uteslutning", headers=kund,
                                  json={"titel": "K", "rader": [_rad(salt, namn="Ett AB")]})).json()["list"]
            mer = await c.post("/api/leads/uteslutning", headers=kund,
                               json={"list_id": lista["id"], "rader": [_rad(salt, namn="Två AB"), _rad(salt, namn="Ett AB")]})
            # Samma bolag två gånger blir en rad.
            assert mer.status_code == 201 and mer.json()["antal"] == 1 and mer.json()["list"]["item_count"] == 2
            # En vanlig lista går inte att fylla på med summor.
            vanlig = await app.state.storage.create_lead_list(tenant_id, titel="Bygg", icp={}, antal=1)
            assert (await c.post("/api/leads/uteslutning", headers=kund,
                                 json={"list_id": vanlig["id"], "rader": [_rad(salt, namn="Tre AB")]})).status_code == 409

            assert (await c.delete(f"/api/leads/listor/{lista['id']}", headers=kund)).status_code in (200, 204)
            assert not upptagna.upptagen(await upptagna.hamta(app.state.storage, tenant_id), "Ett AB")
            assert await app.state.storage.lista_uteslutningssummor(tenant_id) == []


async def test_summorna_skrivs_aldrig_i_loggen(caplog):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, _ = await _kund(c, "kund-skydd0008")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            rad = _rad(salt, namn="Loggkunden AB", orgnr="556036-0793")
            with caplog.at_level(logging.DEBUG):
                await c.post("/api/leads/uteslutning", headers=kund, json={"titel": "K", "rader": [rad]})
                await c.post("/api/leads/uteslutning/finns", headers=kund, json={"summor": rad["summor"]})
            allt = caplog.text
            assert salt not in allt
            for summa in rad["summor"]:
                assert summa not in allt


async def test_sandsparren_och_importen_laser_den_skyddade_listan():
    from datetime import datetime, timezone

    from app.leads import scheduler

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0009")
            storage = app.state.storage
            lead = await storage.create_prospect(tenant_id, company_name="Kunden AB", contact_email="vd@kunden.se",
                                                 origin="manual")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            await c.post("/api/leads/uteslutning", headers=kund,
                         json={"titel": "K", "rader": [_rad(salt, namn="Annat namn", epost="info@kunden.se")]})
            trad = {"prospect_id": lead["id"], "prospect_email": "vd@kunden.se"}
            beslut = await scheduler._kor_send_guard(storage, tenant_id, trad, {}, now=datetime.now(timezone.utc))
            assert (beslut.atgard, beslut.regel) == (scheduler.SG_BLOCKERA, "kundlista")
            # Importens förhandsgranskning flaggar bolaget som befintlig kund.
            granskning = await c.post("/api/leads/import/granska", headers=kund, json={
                "kalla": "import", "rader": [{"company_name": "Tredje namnet AB", "contact_email": "anna@kunden.se"}]})
            assert granskning.json()["flaggor"] == ["kund"]


async def test_allmanna_domaner_pekar_inte_ut_ett_bolag():
    """Webbläsaren räknar en summa för varje domän, också gmail.com. Servern
    stryker dem: två kunder med gmail-adress är inte samma bolag, och frågan
    om en annan gmail-adress får inget ja av det."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0010")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            svar = await c.post("/api/leads/uteslutning", headers=kund, json={"titel": "K", "rader": [
                _rad(salt, namn="Första AB", epost="forsta@gmail.com"),
                _rad(salt, namn="Andra AB", epost="andra@gmail.com"),
                {"summor": upptagna.radsummor(salt, None, None, epost="bara@hotmail.com")},
            ]})
            # Två bolag sparas, och raden som bara bar en allmän domän hoppas över.
            assert (svar.json()["antal"], svar.json()["hoppade_over"]) == (2, 1)
            allmanna = upptagna.allmanna_summor(salt)
            assert not set(await app.state.storage.lista_uteslutningssummor(tenant_id)) & allmanna
            fraga = upptagna.radsummor(salt, None, None, epost="tredje@gmail.com")
            assert (await c.post("/api/leads/uteslutning/finns", headers=kund,
                                 json={"summor": fraga})).json() == {"finns": False}
            # Ett bolag med gmail-adress som står där känns igen på namnet.
            fraga = upptagna.radsummor(salt, "Första", None, epost="forsta@gmail.com")
            assert (await c.post("/api/leads/uteslutning/finns", headers=kund,
                                 json={"summor": fraga})).json() == {"finns": True}


async def test_en_ny_version_av_listan_bar_hela_kundbasen():
    """Kunden laddar upp en nyare fil och tar bort den gamla: bolagen som stod
    i båda ska fortfarande vara uteslutna. Dedupliceringen gäller därför bara
    inom en lista."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0011")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            gammal = (await c.post("/api/leads/uteslutning", headers=kund, json={
                "titel": "2025", "rader": [_rad(salt, namn="Kvar AB"), _rad(salt, namn="Borta AB")]})).json()
            ny = (await c.post("/api/leads/uteslutning", headers=kund, json={
                "titel": "2026", "rader": [_rad(salt, namn="Kvar AB"), _rad(salt, namn="Ny AB")]})).json()
            assert (gammal["antal"], ny["antal"]) == (2, 2)
            await c.delete(f"/api/leads/listor/{gammal['list']['id']}", headers=kund)
            sedda = await upptagna.hamta(app.state.storage, tenant_id)
            assert upptagna.upptagen(sedda, "Kvar AB") and upptagna.upptagen(sedda, "Ny AB")
            assert not upptagna.upptagen(sedda, "Borta AB")


async def test_en_skyddad_lista_kan_varken_laesas_fyllas_med_klartext_eller_lamna_kunden():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0012")
            _, annan_id = await _kund(c, "kund-skydd0013")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            lista = (await c.post("/api/leads/uteslutning", headers=kund,
                                  json={"titel": "K", "rader": [_rad(salt, namn="Kunden AB")]})).json()["list"]
            # Listan öppnad: inga rader, och märket som säger varför.
            oppnad = (await c.get(f"/api/leads/listor/{lista['id']}", headers=kund)).json()
            assert oppnad["items"] == [] and oppnad["list"]["skyddad"] is True
            # Importen kan inte fortsätta på listans id med klartext.
            fortsatt = await c.post("/api/leads/import", headers=kund, json={
                "kalla": "crm", "list_id": lista["id"], "rader": [{"company_name": "Klartext AB"}]})
            assert fortsatt.status_code == 409, fortsatt.text
            assert await app.state.storage.list_lead_list_items(tenant_id, lista["id"]) == []
            # Adminen kan inte ge kundlistan till en annan kund, varken skyddad eller läsbar.
            for lid in (lista["id"], (await app.state.storage.create_lead_list(
                    tenant_id, titel="Läsbar", icp={}, antal=1, kalla="crm"))["id"]):
                await app.state.storage.set_lead_list_status(tenant_id, lid, status="klar")
                flytt = await c.post(f"/api/admin/listor/{lid}/till-kund", headers=MASTER,
                                     json={"fran_tenant": tenant_id, "till_tenant": annan_id})
                assert flytt.status_code == 409, flytt.text
            assert await app.state.storage.list_lead_lists(annan_id) == []


async def test_kundbesoket_nekas_pa_fragestrangen_for_uppladdning_fraga_och_radering():
    """Granskningen 2026-12-06 (fynd 1a och 2a). Proxyn lägger `?is_test=true` på
    varje skrivning under ett kundbesök; kroppen bär `is_test` bara när den är ett
    JSON-objekt. Uppladdningen, frågan och raderingen av en lista nekas nu på
    frågesträngen, också med en kropp i UTF-16 som Python läser men proxyn inte kunde
    märka. Raderingen nekas för varje lista, skyddad eller läsbar: att radera kundens
    spärr släpper bolagen igen."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-skydd0020")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            lista = (await c.post("/api/leads/uteslutning", headers=kund,
                                  json={"titel": "K", "rader": [_rad(salt, namn="Kunden AB", orgnr="5560360793")]})).json()["list"]
            utf16 = {**kund, "Content-Type": "application/json"}

            upp = await c.post("/api/leads/uteslutning?is_test=true", headers=utf16,
                               content=json.dumps({"list_id": lista["id"], "rader": [_rad(salt, namn="Ny AB")]}).encode("utf-16-le"))
            assert upp.status_code == 403 and upp.json()["detail"]["code"] == "kundbesok"
            fraga = await c.post("/api/leads/uteslutning/finns?is_test=true", headers=utf16,
                                 content=json.dumps({"summor": _rad(salt, orgnr="5560360793")["summor"]}).encode("utf-16-le"))
            assert fraga.status_code == 403 and fraga.json()["detail"]["code"] == "kundbesok"

            lasbar = await app.state.storage.create_lead_list(tenant_id, titel="Kunder", icp={}, antal=1, kalla="crm")
            for list_id in (lista["id"], lasbar["id"]):
                radera = await c.delete(f"/api/leads/listor/{list_id}?is_test=true", headers=kund)
                assert radera.status_code == 403 and radera.json()["detail"]["code"] == "kundbesok", radera.text
                assert await app.state.storage.get_lead_list(tenant_id, list_id)
            assert upptagna.upptagen(await upptagna.hamta(app.state.storage, tenant_id), "X", "556036-0793")
            # Kontroll: kunden själv raderar.
            assert (await c.delete(f"/api/leads/listor/{lista['id']}", headers=kund)).status_code == 200


async def test_fragan_har_ett_tak_per_kund_och_timme_och_varje_fraga_loggas():
    """Granskningen av P10 2026-12-06 (2b): /finns tog hur många frågor som helst,
    ett nummer i taget, och ingen syntes i någon logg. Nu: 30 frågor per kund och
    timme, räknade i lagringen (platform_rate_events), sedan 429 med felkod; och en
    rad i kundens åtkomstlogg per fråga, utan värdena."""
    from app.api.uteslutning import FRAGOR_PER_TIMME

    assert FRAGOR_PER_TIMME == 30
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, _ = await _kund(c, "kund-skydd0021")
            annan, _ = await _kund(c, "kund-skydd0022")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            await c.post("/api/leads/uteslutning", headers=kund, json={"titel": "K", "rader": [_rad(salt, orgnr="5560000999")]})
            for nr in range(FRAGOR_PER_TIMME):
                svar = await c.post("/api/leads/uteslutning/finns", headers=kund,
                                    json={"summor": _rad(salt, orgnr=str(5560000900 + nr))["summor"]})
                assert svar.status_code == 200, (nr, svar.text)
            stopp = await c.post("/api/leads/uteslutning/finns", headers=kund,
                                 json={"summor": _rad(salt, orgnr="5560000999")["summor"]})
            assert stopp.status_code == 429 and stopp.json()["detail"]["code"] == "for_manga_fragor"
            assert stopp.json()["detail"]["meddelande"] and stopp.json()["detail"]["message"]
            # En annan kund har sitt eget tak.
            salt_b = (await c.get("/api/leads/uteslutning", headers=annan)).json()["salt"]
            assert (await c.post("/api/leads/uteslutning/finns", headers=annan,
                                 json={"summor": _rad(salt_b, orgnr="5560000999")["summor"]})).status_code == 200

            logg = (await c.get("/api/sakerhet/atkomstlogg", headers=kund)).json()["rader"]
            fragor = [r for r in logg if r["kanal"] == "kund"]
            assert len(fragor) == FRAGOR_PER_TIMME
            assert all(r == {**r, "atgard": "fraga", "resurs": "/api/leads/uteslutning/finns", "aktor": "kund"} for r in fragor)
            assert salt not in str(logg) and "5560000" not in str(logg)


async def test_uppladdningen_raknar_dubbletter_och_allmanna_domaner_var_for_sig():
    """Granskningen 2026-12-06 (småsakerna): kvittot sa "dubbletter" också om
    rader som bara bar en gmail-adress. Svaret skiljer dem åt."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, _ = await _kund(c, "kund-skydd0012")
            salt = (await c.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            svar = await c.post("/api/leads/uteslutning", headers=kund, json={"titel": "K", "rader": [
                _rad(salt, namn="Första AB", orgnr="556036-0793"),
                _rad(salt, namn="Första AB", orgnr="556036-0793"),
                {"summor": upptagna.radsummor(salt, None, None, epost="bara@hotmail.com")},
                {"summor": upptagna.radsummor(salt, None, None, epost="annan@gmail.com")},
            ]})
            assert svar.status_code == 201, svar.text
            ut = svar.json()
            assert (ut["antal"], ut["dubbletter"], ut["allman_doman"], ut["hoppade_over"]) == (1, 1, 2, 3)
