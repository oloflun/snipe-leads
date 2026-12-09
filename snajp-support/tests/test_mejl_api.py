"""API:t bakom Inställningar › Mejl och rutan Välj hur ni skickar (P2 steg 7,
app/api/mejl.py).

`GET /api/mejl`, `PUT /api/mejl/val`, `PUT /api/mejl/avsandare/{id}`: kunden ur
nyckeln, kundbesöket nekas, valet kräver en svarsväg, och efter valet går
utskicken (beredskapen har inget stoppande mejlkrav kvar).
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import mejl as api
from app.config import get_settings
from app.leads import autonomy, beredskap
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

DOMAN = "utskick.test"
#: Arbetsytans ägare: skrivningarna kräver rollen i backenden (deps.require_mejlratt,
#: prövat i tests/test_mejl_agarskap.py). Next-proxyn sätter X-Snajp-User ur sessionen.
AGARE = "00000000-0000-4000-a000-00000000a6a1"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = MemoryStorage()
    return app


async def _kund(app: FastAPI, slug: str = "exempelbolaget", namn: str = "Exempelbolaget AB") -> tuple[dict, str]:
    storage = app.state.storage
    tenant = await storage.create_tenant(slug=slug, name=namn, kraver_avtal=False)
    # Valet står uttryckligen som inte gjort (conftest fyller annars i ett).
    storage.tenants[tenant["id"]]["mejlval"] = None
    storage.notismottagare[tenant["id"]] = [{"user_id": AGARE, "email": f"agare@{slug}.test", "roll": "owner"}]
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    return tenant, nyckel


def _klient(app: FastAPI, nyckel: str) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel, "X-Snajp-User": AGARE, "X-Snajp-Roll": "agare"}
    )


def _inkorg(app: FastAPI, tenant_id: str, adress: str, syfte: str = "leads") -> None:
    app.state.storage.mailboxes[f"mb-{adress}"] = {
        "id": f"mb-{adress}", "tenant_id": tenant_id, "address": adress, "status": "active", "provider": "imap",
        "syfte": syfte,
    }


def _doman(app: FastAPI, tenant_id: str, status: str = "verified") -> None:
    app.state.storage.__dict__.setdefault("_sending_domains", {})[tenant_id] = {
        "tenant_id": tenant_id, "sending_domain": "exempelbolaget.test", "from_local_part": "hej",
        "from_name": "Exempelbolaget", "reply_to": "svar@exempelbolaget.test", "status": status, "dns_records": [],
    }


def _stoppande(krav: list[dict]) -> set[str]:
    return {k["nyckel"] for k in krav if k["stoppar"] and not k["uppfyllt"]}


# -- Läsningen -------------------------------------------------------------------


async def test_ny_kund_ser_tre_satt_och_att_valet_inte_ar_gjort(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        svar = await k.get("/api/mejl")
    assert svar.status_code == 200, svar.text
    data = svar.json()
    assert data["mejlval"] is None
    assert data["idag"]["hinder"] == "mejlval" and data["idag"]["fran_adress"] is None
    assert data["satt"]["snajp_adress"] == {
        "tillganglig": True, "skal": None, "adress": f"exempelbolaget@{DOMAN}", "klar": True,
    }
    assert data["satt"]["egen_doman"]["tillganglig"] is True and data["satt"]["egen_doman"]["klar"] is False
    assert data["satt"]["inkorg"]["klar"] is False and data["satt"]["inkorg"]["microsoft365"] == "kommer_snart"
    assert data["behover_svarsadress"] is True
    # Snajp-adressen finns redan: den skapas med kontot, före valet.
    assert [(r["slag"], r["adress"]) for r in data["avsandare"]] == [("snajp", f"exempelbolaget@{DOMAN}")]


async def test_utan_avsandardoman_gar_snajp_adress_inte_att_valja(app, monkeypatch):
    monkeypatch.delenv("SNAJP_AVSANDARDOMAN")
    get_settings.cache_clear()
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        data = (await k.get("/api/mejl")).json()
        assert data["satt"]["snajp_adress"] == {
            "tillganglig": False, "skal": "doman_saknas", "adress": None, "klar": False,
        }
        assert data["avsandare"] == [] and data["behover_svarsadress"] is False
        nekat = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": "agare@exempel.test"})
        assert nekat.status_code == 409 and nekat.json()["detail"]["code"] == "snajp_adress_saknas"
        assert (await app.state.storage.get_tenant(tenant["id"]))["mejlval"] is None
        # Egen domän går att välja ändå. Tills den är klar finns ingen avsändare,
        # och utskicken stoppas med kravet: aldrig plattformens adress.
        valt = await k.put("/api/mejl/val", json={"mejlval": "egen_doman"})
        assert valt.status_code == 200, valt.text
        assert valt.json()["mejlval"] == "egen_doman" and valt.json()["idag"]["hinder"] == "saknas"


async def test_en_kund_ser_aldrig_en_annans_avsandare(app):
    a, nyckel_a = await _kund(app)
    b, nyckel_b = await _kund(app, slug="andra-bolaget", namn="Andra Bolaget AB")
    async with _klient(app, nyckel_a) as k:
        await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": "agare@exempel.test"})
    async with _klient(app, nyckel_b) as k:
        data = (await k.get("/api/mejl")).json()
    assert data["mejlval"] is None
    assert [r["adress"] for r in data["avsandare"]] == [f"andra-bolaget@{DOMAN}"]
    assert "agare@exempel.test" not in str(data)


# -- Valet -----------------------------------------------------------------------


async def test_snajp_adress_kraver_en_adress_for_svaren(app):
    tenant, nyckel = await _kund(app)
    storage = app.state.storage
    async with _klient(app, nyckel) as k:
        utan = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress"})
        assert utan.status_code == 422 and utan.json()["detail"]["code"] == "vidare_till"
        assert (await storage.get_tenant(tenant["id"]))["mejlval"] is None
        fel = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": "inte en adress"})
        assert fel.status_code == 422 and fel.json()["detail"]["code"] == "vidare_till"

        assert "mejlval" in _stoppande((await beredskap.utskicksberedskap(storage, tenant["id"]))["krav"])
        svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": " Agare@Exempel.test "})
    assert svar.status_code == 200, svar.text
    data = svar.json()
    assert data["mejlval"] == "snajp_adress"
    snajprad = next(a for a in data["avsandare"] if a["slag"] == "snajp")
    assert data["idag"] == {
        "hinder": None, "fran_adress": f"exempelbolaget@{DOMAN}", "fran_namn": "Exempelbolaget AB",
        "svar_till": "agare@exempel.test", "svarsvag": "vidare", "svar_syns": False, "slag": "snajp",
        # Sidan ändrar namnet och svarsadressen på raden som skickar i dag.
        "avsandare_id": snajprad["id"],
    }
    assert data["behover_svarsadress"] is False
    assert not {"mejlval", "avsandare", "svarsvag"} & _stoppande(
        (await beredskap.utskicksberedskap(storage, tenant["id"]))["krav"]
    )


async def test_varje_val_kraver_svarsadressen_nar_snajp_adressen_skickar_under_tiden(app):
    """Tills egen domän eller inkorg är klar går mejlen från Snajp-adressen
    (tillägg A punkt 4), och den har ingen brevlåda."""
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        for val in ("egen_doman", "inkorg"):
            svar = await k.put("/api/mejl/val", json={"mejlval": val})
            assert svar.status_code == 422 and svar.json()["detail"]["code"] == "vidare_till"
        svar = await k.put("/api/mejl/val", json={"mejlval": "inkorg", "vidare_till": "agare@exempel.test"})
    assert svar.status_code == 200, svar.text
    assert svar.json()["idag"]["fran_adress"] == f"exempelbolaget@{DOMAN}"
    assert svar.json()["idag"]["svar_till"] == "agare@exempel.test"


async def test_svaren_far_inte_ga_till_snajps_egna_domaner(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        for adress in (f"exempelbolaget@{DOMAN}", f"nagon@svar.{DOMAN}"):
            svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": adress})
            # Egen felkod sedan andra rättningsrundan (2026-12-06), som också nekar plattformens domän.
            assert svar.status_code == 422 and svar.json()["detail"]["code"] == "vidare_reserverad"


async def test_ogiltigt_val_nekas(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        for kropp in ({"mejlval": "duva"}, {"mejlval": ""}, {}, {"mejlval": "snajp_adress", "okant": 1}):
            assert (await k.put("/api/mejl/val", json=kropp)).status_code == 422
    assert (await app.state.storage.get_tenant(tenant["id"]))["mejlval"] is None


async def test_kundbesoket_far_lasa_men_inte_valja(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        assert (await k.get("/api/mejl")).status_code == 200
        for vag, kropp in (
            ("/api/mejl/val?is_test=true", {"mejlval": "snajp_adress", "vidare_till": "admin@snajp.test"}),
            ("/api/mejl/val", {"mejlval": "snajp_adress", "vidare_till": "admin@snajp.test", "is_test": True}),
        ):
            svar = await k.put(vag, json=kropp)
            assert svar.status_code == 403 and svar.json()["detail"]["code"] == "kundbesok"
    assert (await app.state.storage.get_tenant(tenant["id"]))["mejlval"] is None
    assert all(not r.get("vidare_till") for r in await app.state.storage.list_avsandare(tenant["id"]))


async def test_kopplad_inkorg_tar_svaren_och_snajp_adressen_skickar_tills_domanen_ar_klar(app):
    tenant, nyckel = await _kund(app)
    _inkorg(app, tenant["id"], "leads@exempelbolaget.test")
    async with _klient(app, nyckel) as k:
        assert (await k.get("/api/mejl")).json()["behover_svarsadress"] is False
        svar = await k.put("/api/mejl/val", json={"mejlval": "inkorg"})
    assert svar.status_code == 200, svar.text
    data = svar.json()
    assert data["idag"]["fran_adress"] == f"exempelbolaget@{DOMAN}"
    assert data["idag"]["svar_till"] == "leads@exempelbolaget.test" and data["idag"]["svar_syns"] is True
    assert data["satt"]["inkorg"] == {
        "tillganglig": True, "klar": True, "inkorgar": ["leads@exempelbolaget.test"], "fran_inkorgen": False,
        "microsoft365": "kommer_snart", "inloggning": [], "smtp": False,
    }


async def test_egen_doman_skickar_fran_domanen_nar_den_ar_kontrollerad(app):
    tenant, nyckel = await _kund(app)
    _doman(app, tenant["id"], status="pending")
    async with _klient(app, nyckel) as k:
        vantar = await k.put("/api/mejl/val", json={"mejlval": "egen_doman", "vidare_till": "agare@exempel.test"})
        assert vantar.status_code == 200, vantar.text
        assert vantar.json()["satt"]["egen_doman"] == {
            "tillganglig": True, "klar": False, "doman": "exempelbolaget.test", "status": "pending",
        }
        # Inte kontrollerad än: Snajp-adressen skickar under tiden (tillägg A punkt 4).
        assert vantar.json()["idag"]["fran_adress"] == f"exempelbolaget@{DOMAN}"
        _doman(app, tenant["id"], status="verified")
        klar = (await k.get("/api/mejl")).json()
    assert klar["satt"]["egen_doman"]["klar"] is True
    assert klar["idag"]["fran_adress"] == "hej@exempelbolaget.test" and klar["idag"]["slag"] == "egen"


# -- Avsändaren ------------------------------------------------------------------


async def _vald(app, k) -> dict:
    svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": "agare@exempel.test"})
    assert svar.status_code == 200, svar.text
    return next(r for r in svar.json()["avsandare"] if r["slag"] == "snajp")


async def test_andra_namn_och_adressen_for_svaren(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        rad = await _vald(app, k)
        svar = await k.put(f"/api/mejl/avsandare/{rad['id']}", json={"namn": " Sara  Lind ", "vidare_till": "sara@exempel.test"})
    assert svar.status_code == 200, svar.text
    data = svar.json()
    assert data["idag"]["fran_namn"] == "Sara Lind" and data["idag"]["svar_till"] == "sara@exempel.test"


async def test_den_enda_svarsvagen_gar_inte_att_ta_bort(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        rad = await _vald(app, k)
        svar = await k.put(f"/api/mejl/avsandare/{rad['id']}", json={"vidare_till": ""})
        assert svar.status_code == 422 and svar.json()["detail"]["code"] == "vidare_till"
        _inkorg(app, tenant["id"], "leads@exempelbolaget.test")
        # Med en kopplad inkorg går svaren dit: adressen behövs inte längre.
        assert (await k.put(f"/api/mejl/avsandare/{rad['id']}", json={"vidare_till": ""})).status_code == 200


async def test_svarslaget_styr_om_svaren_gar_via_snajp(app, monkeypatch):
    """Snajp-adressen står på via Snajp från början. Det får verkan först när
    mottagningen är på; innan dess går svaren till adressen kunden angett."""
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        rad = await _vald(app, k)
        assert rad["svarslage"] == "via_snajp"
        fore = (await k.get("/api/mejl")).json()
        assert fore["mottagning"] is False and fore["idag"]["svarsvag"] == "vidare"
        for namn, varde in (("SNAJP_SVAR_IMAP_HOST", "imap.svar.test"), ("SNAJP_SVAR_IMAP_USER", "svar"),
                            ("SNAJP_SVAR_IMAP_PASSWORD", "x"), ("INBOX_POLL_SECONDS", "60")):
            monkeypatch.setenv(namn, varde)
        get_settings.cache_clear()
        pa = (await k.get("/api/mejl")).json()
        assert pa["mottagning"] is True
        assert pa["idag"]["svarsvag"] == "via_snajp" and pa["idag"]["svar_syns"] is True
        direkt = await k.put(f"/api/mejl/avsandare/{rad['id']}", json={"svarslage": "direkt"})
    assert direkt.status_code == 200, direkt.text
    assert direkt.json()["idag"]["svarsvag"] == "vidare" and direkt.json()["idag"]["svar_till"] == "agare@exempel.test"


async def test_en_annan_kunds_avsandare_finns_inte(app):
    a, nyckel_a = await _kund(app)
    b, nyckel_b = await _kund(app, slug="andra-bolaget", namn="Andra Bolaget AB")
    async with _klient(app, nyckel_a) as k:
        rad = await _vald(app, k)
    async with _klient(app, nyckel_b) as k:
        svar = await k.put(f"/api/mejl/avsandare/{rad['id']}", json={"namn": "Kapad"})
        assert svar.status_code == 404
        assert (await k.put("/api/mejl/avsandare/inte-ett-id", json={"namn": "Kapad"})).status_code == 404
    assert (await app.state.storage.list_avsandare(a["id"]))[0]["namn"] != "Kapad"


async def test_kundbesoket_andrar_ingen_avsandare(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        rad = await _vald(app, k)
        svar = await k.put(f"/api/mejl/avsandare/{rad['id']}?is_test=true", json={"namn": "Admin"})
    assert svar.status_code == 403 and svar.json()["detail"]["code"] == "kundbesok"


async def test_standard_valjs_bland_adresserna_i_det_valda_sattet(app):
    tenant, nyckel = await _kund(app)
    _inkorg(app, tenant["id"], "leads@exempelbolaget.test")
    _inkorg(app, tenant["id"], "salj@exempelbolaget.test", syfte="bada")
    async with _klient(app, nyckel) as k:
        data = (await k.put("/api/mejl/val", json={"mejlval": "inkorg"})).json()
        rader = {r["adress"]: r for r in data["avsandare"]}
        assert rader["leads@exempelbolaget.test"]["standard"] is True
        bytt = await k.put(f"/api/mejl/avsandare/{rader['salj@exempelbolaget.test']['id']}", json={"standard": True})
        assert bytt.status_code == 200, bytt.text
        assert {r["adress"] for r in bytt.json()["avsandare"] if r["standard"]} == {"salj@exempelbolaget.test"}
        snajp = rader[f"exempelbolaget@{DOMAN}"]
        fel = await k.put(f"/api/mejl/avsandare/{snajp['id']}", json={"standard": True})
        assert fel.status_code == 409 and fel.json()["detail"]["code"] == "standard_slag"
        kvar = (await k.get("/api/mejl")).json()
    assert {r["adress"] for r in kvar["avsandare"] if r["standard"]} == {"salj@exempelbolaget.test"}


# -- Följdrättningen: automatiskt utskick ----------------------------------------


def test_automatiskt_utskick_kraver_en_avsandare():
    utan = autonomy.kan_aktivera_auto_send(icp_ar_ifyllt=True, business_context_ar_ifyllt=True, avsandare=None)
    assert utan.tillaten is False and "Inställningar › Mejl" in " ".join(utan.hinder)
    med = autonomy.kan_aktivera_auto_send(
        icp_ar_ifyllt=True, business_context_ar_ifyllt=True, avsandare=f"exempelbolaget@{DOMAN}",
    )
    assert med.tillaten is True


# -- Kontot och hela appen -------------------------------------------------------


async def test_snajp_adressen_skapas_med_kontot_och_vagen_ar_monterad():
    """Hela appen: nyckelskapandet ger kunden dess Snajp-adress, och /api/mejl
    svarar med kundens nyckel. Automatiskt utskick går inte att slå på innan
    kunden valt hur den skickar."""
    from app.main import app as hela

    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with hela.router.lifespan_context(hela):
        async with AsyncClient(transport=ASGITransport(app=hela), base_url="http://test") as k:
            kropp = (await k.post("/api/keys", headers=master, json={
                "tenant_name": "Mejlbolaget AB", "slug": "kund-mejl0001", "kraver_avtal": False,
            })).json()
            storage = hela.state.storage
            assert [(r["slag"], r["adress"]) for r in await storage.list_avsandare(kropp["tenant_id"])] == [
                ("snajp", f"mejlbolaget@{DOMAN}")
            ]
            storage.tenants[kropp["tenant_id"]]["mejlval"] = None
            kund = {"X-API-Key": kropp["api_key"]}
            assert (await k.get("/api/mejl", headers=kund)).json()["mejlval"] is None
            nekat = await k.put("/api/leads/config", headers=kund, json={"autonomy": "auto_send"})
            assert nekat.status_code == 422 and "Inställningar › Mejl" in nekat.json()["detail"]
