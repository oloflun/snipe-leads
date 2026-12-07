"""Beredskapen och spärren dömer policylänken lika, och fälten tar bara det
som hör hemma i en fot.

Granskningen 2026-12-05 (P1 rättning 3 och 10):

* En policylänk utan schema (`testbolaget.example/om-oss/policy`, skriven av
  plattformsadmin) gav `uppfyllt: true` i beredskapen medan spärren stoppade
  varje mejl till en namngiven person. Nu avgörs kravet med samma mönster som
  spärren läser, på samma rad som foten skriver.
* Adminvägen normaliserar länken som kundens väg gör.
* Styrtecken (NUL, tab, radbrytning) nekas i alla fyra fälten. `https://.se`,
  `a..se`, `mailto:` och rena IP-adresser nekas som policylänk. Postadressen är
  en adress, inte en sidfot: ingen länk, inga rader med bara streck.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import admin_kunddata
from app.api import beredskap as api
from app.api.deps import require_master_key
from app.leads import beredskap as b
from app.leads import kunduppgifter as ku
from app.leads import send_guard, utskicksfot
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

LANK = "https://app.exempel.test/avregistrera/0123456789abcdef0123456789abcdef"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _krav(svar: dict, nyckel: str) -> dict:
    return next(k for k in svar["krav"] if k["nyckel"] == nyckel)


def _sparren_slapper(policy_url: str) -> bool:
    """Regel 2 mot foten som byggs ur värdet, till en namngiven person."""
    fot = utskicksfot.bygg_fot(
        foretagsnamn="Exempelbolaget AB", orgnr="", postadress="", lank=LANK, policy_url=policy_url, personlig=True,
    )
    beslut = send_guard._regel_2_avregistrering(
        avsandare=send_guard.Avsandare("Exempelbolaget AB", "", ""),
        utskick=send_guard.Utskick(
            mottagare="anna.svensson@kund.test", amne="Fråga", brodtext="Hej Anna,\n\nEn rad.\n\n" + fot,
            foretagsnyckel="kund.test", personlig_adress=True,
        ),
        historik=None,
        nu=datetime.now(timezone.utc),
    )
    return beslut is None


# -- Punkt 3: samma dom i beredskapen som i spärren ------------------------------


@pytest.mark.parametrize(
    "varde",
    [
        "",
        "testbolaget.example/om-oss/policy",  # granskningens prov: utan schema
        "www.kund.test/integritetspolicy",
        "https://kund.test/om-oss/policy",
        "http://kund.test/villkor",
        "https://kund.test/integritetspolicy",
        "ftp://kund.test/policy",
        "kund.test",
    ],
)
async def test_beredskapen_sager_uppfyllt_precis_nar_sparren_slapper(varde):
    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug="kund-ab12cd34", name="Exempelbolaget AB"))["id"]
    # Rakt i registret, som ett värde skrivet innan valideringen fanns.
    storage.customer_details[tid] = {"tenant_id": tid, "policy_url": varde or None}
    svar = await b.utskicksberedskap(storage, tid, mottagare="anna.svensson@kund.test")
    policy = _krav(svar, "policylank")
    assert policy["uppfyllt"] is _sparren_slapper(varde), varde
    assert policy["galler"] is (not policy["uppfyllt"])
    assert b.policylank_duger("Exempelbolaget AB", varde) is _sparren_slapper(varde)


async def test_en_lank_som_inte_gar_att_anvanda_sags_med_skal():
    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug="kund-ab12cd34", name="Exempelbolaget AB"))["id"]
    storage.customer_details[tid] = {"tenant_id": tid, "policy_url": "testbolaget.example/om-oss/policy"}
    svar = await b.utskicksberedskap(storage, tid, mottagare="anna.svensson@kund.test")
    policy = _krav(svar, "policylank")
    assert policy["uppfyllt"] is False and policy["stoppar"] == b.PERSONLIG and policy["galler"] is True
    assert "går inte att använda" in policy["lage"]["sv"] and "testbolaget.example/om-oss/policy" in policy["lage"]["sv"]
    assert "https://" in policy["lage"]["sv"] and "saknas" not in policy["lage"]["sv"]
    assert "cannot be used" in policy["lage"]["en"] and "https://" in policy["lage"]["en"]
    assert policy["atgard"]["ankare"] == "kund-policy"
    # Mejl till info@ går ut ändå, som när länken saknas.
    till_info = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    assert _krav(till_info, "policylank")["galler"] is False and till_info["redo"] is True


async def test_ett_langt_varde_kapas_i_beskedet():
    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug="kund-ab12cd34", name="Exempelbolaget AB"))["id"]
    storage.customer_details[tid] = {"tenant_id": tid, "policy_url": "kund.test/" + "a" * 400}
    policy = _krav(await b.utskicksberedskap(storage, tid), "policylank")
    assert policy["uppfyllt"] is False and len(policy["lage"]["sv"]) < 400


async def test_adminvagen_normaliserar_policylanken_som_kundens_vag():
    app = FastAPI()
    app.include_router(admin_kunddata.router)
    app.state.storage = storage = MemoryStorage()
    app.dependency_overrides[require_master_key] = lambda: {"master": True, "tenant_id": None}
    tid = (await storage.create_tenant(slug="kund-ab12cd34", name="Exempelbolaget AB"))["id"]
    vag = f"/api/admin/tenants/{tid}/kunddata"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as k:
        utan_schema = await k.put(vag, json={"policy_url": "testbolaget.example/om-oss/policy"})
        assert utan_schema.status_code == 200, utan_schema.text
        assert (await storage.get_tenant(tid))["policy_url"] == "https://testbolaget.example/om-oss/policy"
        policy = _krav(await b.utskicksberedskap(storage, tid, mottagare="anna.svensson@kund.test"), "policylank")
        assert policy["uppfyllt"] is True and policy["galler"] is False

        for skrap in ("https://.se", "mailto:kim@kund.test", "inte en adress", "https://192.168.1.10/policy"):
            svar = await k.put(vag, json={"policy_url": skrap})
            assert svar.status_code == 422, (skrap, svar.text)
        assert (await storage.get_tenant(tid))["policy_url"] == "https://testbolaget.example/om-oss/policy"
        # Tom sträng nollställer, som förut.
        assert (await k.put(vag, json={"policy_url": ""})).status_code == 200
        assert (await storage.get_tenant(tid))["policy_url"] is None


# -- Punkt 10: valideringen -------------------------------------------------------


@pytest.mark.parametrize(
    "in_, ut",
    [
        ("", ""),
        ("  ", ""),
        ("bolaget.se/policy", "https://bolaget.se/policy"),
        ("HTTPS://Bolaget.se/Integritetspolicy", "https://Bolaget.se/Integritetspolicy"),
        ("http://bolaget.se/policy?x=1#del", "http://bolaget.se/policy?x=1#del"),
        ("https://räksmörgås.se/integritet", "https://räksmörgås.se/integritet"),
        ("https://www.bolaget.co.uk:8443/privacy", "https://www.bolaget.co.uk:8443/privacy"),
    ],
)
def test_policylanken_normaliseras(in_, ut):
    assert ku.policy_url_ur(in_) == ut


@pytest.mark.parametrize(
    "skrap",
    [
        "https://.se",
        "https://a..se/policy",
        "a..se",
        ".se",
        "https://bolaget.se./policy",
        "mailto:kim@bolaget.se",
        "https://bolaget.se/policy?kontakt=mailto:kim@bolaget.se",
        "https://192.168.1.10/policy",
        "10.0.0.1/policy",
        "https://[::1]/policy",
        "https://2130706433/policy",
        "https://bolaget.123/policy",
        "https://kim@bolaget.se/policy",
        "https://kim:hemligt@bolaget.se/policy",
        "https://bolaget.se:port/policy",
        "javascript:alert(1)",
        "ftp://bolaget.se/policy",
        "//bolaget.se/policy",
        "https://bolaget.se/po licy",
        "https://bolaget.se/policy\nBcc: x@y.se",
        "https://bolaget.se/\tpolicy",
        "https://bolaget.se/policy\x00",
        "https://bolaget.se/policy" + chr(0x2028) + "rad",
        'https://bolaget.se/"><script>',
        "https://bolaget.se/policy<b>",
        "https://-bolaget.se/policy",
        "https://bolaget",
        "inte en adress",
        "https://",
    ],
)
def test_skrap_nekas_som_policylank(skrap):
    with pytest.raises(ku.Faltfel) as fel:
        ku.policy_url_ur(skrap)
    assert fel.value.falt == "policy_url" and fel.value.sv != fel.value.en


async def _app() -> tuple[FastAPI, dict, AsyncClient]:
    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-ab12cd34", name="Exempelbolaget AB", kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    klient = AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})
    return app, tenant, klient


@pytest.mark.parametrize("tecken", ["\x00", "\t", "\n", "\r", "\x1b", "\x7f", chr(0x2028), chr(0x2029), "\u0085"])
@pytest.mark.parametrize(
    "falt, varde",
    [
        ("foretagsnamn", "Exempel{}bolaget AB"),
        ("orgnr", "556824{}-9022"),
        ("foretagsadress", "Exempelgatan 1,{}123 45 Exempelstad"),
        ("policy_url", "https://exempelbolaget.test/{}policy"),
    ],
)
async def test_styrtecken_nekas_i_alla_fyra_falten(falt, varde, tecken):
    app, tenant, klient = await _app()
    fore = dict(await app.state.storage.get_tenant(tenant["id"]))
    async with klient as k:
        svar = await k.put("/api/kunduppgifter", json={falt: varde.format(tecken)})
    assert svar.status_code == 422, svar.text
    detalj = svar.json()["detail"]
    # Koden är fältets namn, så att formuläret sätter felet vid rätt fält.
    assert detalj["code"] == falt and detalj["kod"] == falt
    assert detalj["meddelande"] and detalj["message"] and detalj["meddelande"] != detalj["message"]
    assert dict(await app.state.storage.get_tenant(tenant["id"])) == fore


@pytest.mark.parametrize(
    "adress",
    [
        "Se http://annons.test för erbjudanden",
        "Exempelgatan 1, https://exempelbolaget.test",
        "Besök www.exempelbolaget.test",
        "Exempelgatan 1 mailto:kim@exempelbolaget.test",
        "--",
        "- - -",
        "–––",
        "___",
    ],
)
async def test_postadressen_ar_en_adress_inte_en_sidfot(adress):
    app, tenant, klient = await _app()
    async with klient as k:
        svar = await k.put("/api/kunduppgifter", json={"foretagsadress": adress})
    assert svar.status_code == 422, (adress, svar.text)
    detalj = svar.json()["detail"]
    assert detalj["code"] == "foretagsadress" and detalj["meddelande"] != detalj["message"]
    assert (await app.state.storage.get_tenant(tenant["id"])).get("postal_address") is None


@pytest.mark.parametrize(
    "adress",
    [
        "Exempelgatan 1, 123 45 Exempelstad",
        "Box 123, 111 22 Stockholm",
        "c/o Exempel, Storgatan 12 B lgh 1101, 123 45 Exempelstad",
        "Västra Hamngatan 3-5, 411 17 Göteborg",
        "",
    ],
)
async def test_en_vanlig_postadress_gar_igenom(adress):
    app, tenant, klient = await _app()
    async with klient as k:
        svar = await k.put("/api/kunduppgifter", json={"foretagsadress": adress})
    assert svar.status_code == 200, (adress, svar.text)
    assert svar.json()["foretagsadress"] == (adress or None)


async def test_felet_sager_vad_som_ar_fel_i_lanken():
    app, _tenant, klient = await _app()
    async with klient as k:
        ip = (await k.put("/api/kunduppgifter", json={"policy_url": "https://192.168.1.10/policy"})).json()["detail"]
        mejl = (await k.put("/api/kunduppgifter", json={"policy_url": "mailto:kim@exempelbolaget.test"})).json()["detail"]
    assert ip["code"] == mejl["code"] == "policy_url"
    assert "webbadress" in ip["meddelande"] and "web address" in ip["message"]
