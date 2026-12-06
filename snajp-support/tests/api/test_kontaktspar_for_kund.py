"""Spåret och efterkontrollen så som kunden får se dem (granskningen av P7/P8-gränssnitten 2026-12-06).

- S9: driftens uppgifter (kostnaden och felets klassnamn) lämnar aldrig kundens API, oavsett kund.
  De står kvar i lagringen. Bara plattformsadmin med ett giltigt adminbevis och master-anrop får
  dem (tests/api/test_adminbevis.py).
- Orkestratörens beslut: `avvecklat` (platshållarskälet AVVECKLAT) och `inte_bolagets` (delvis
  katalogsidorna, webbrevision.ar_katalog) härleds ur webbplatsbedömningen. En kund som inte får se
  bedömningen ser dem som `ej_vald`; plattformsadmin, Umeå Webdesign och Alunix ser dem som de är
  (CLAUDE.md, webbplatsbedömningen är hemlig, utan undantag).

Testet går genom HTTP-lagret mot MemoryStorage: ringlistan, prospektet, listraden och körningen.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads.efterkontroll import efterkontroll_for_kund, spar_for_kund
from app.main import app

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID

SPAR = {
    "v": 1, "nar": "efter_korning", "utfall": "avvecklat", "webbplats": None, "kontakt": None,
    "steg": [
        {"steg": "sokning", "provat": [{"url": "https://katalog.test/bolag", "utfall": "inte_bolagets"}], "traff": None},
        {"steg": "gissning", "provat": [
            {"url": "https://bolaget.test", "utfall": "avvecklat"},
            {"url": "https://bolaget.se", "utfall": "svarar_inte"},
        ], "tysta": 2, "traff": None},
    ],
    "kostnad": {"sokningar": 1, "js_sidor": 2}, "stangt": [{"steg": "sokning", "skal": "kredit_slut"}],
    "ofullstandig": False, "omprova": False,
}

EFTERKONTROLL = {
    "status": "fallen", "totalt": 6, "klara": 2, "hittade": {"mejl": 1, "telefon": 0, "sajt": 1},
    "kostnad": {"sokningar": 3, "js_sidor": 2}, "stangt": [{"steg": "sokning", "skal": "tak"}],
    "fore_placering": {"provade": 9, "till_iris": 2, "sokningar": 4, "js_sidor": 3},
    "startad": "2026-12-06T08:00:00+00:00", "klar_at": "2026-12-06T08:05:00+00:00",
    "fel": "TimeoutError", "fel_kod": "fel",
}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klient():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _koder(spar: dict) -> list[str]:
    return [p.get("utfall") for st in spar["steg"] for p in st.get("provat") or []]


def test_kunden_utan_bedomningen_ser_de_harledda_koderna_som_ej_vald_och_aldrig_kostnaden():
    ut = spar_for_kund(SPAR, far_se_webb=False)
    assert "kostnad" not in ut
    assert ut["utfall"] == "ej_vald"
    assert _koder(ut) == ["ej_vald", "ej_vald", "svarar_inte"]
    # Driftens skäl står kvar i svaret; ytan säger dem neutralt för kunden (M2).
    assert ut["stangt"] == SPAR["stangt"]
    # Lagringens spår rörs inte.
    assert SPAR["utfall"] == "avvecklat" and "kostnad" in SPAR


def test_kunden_med_bedomningen_ser_koderna_men_aldrig_kostnaden():
    ut = spar_for_kund(SPAR, far_se_webb=True)
    assert "kostnad" not in ut
    assert ut["utfall"] == "avvecklat"
    assert _koder(ut) == ["inte_bolagets", "avvecklat", "svarar_inte"]


def test_ett_spar_som_saknas_eller_ar_trasigt_gar_igenom():
    assert spar_for_kund(None, far_se_webb=False) is None
    assert spar_for_kund("trasigt", far_se_webb=False) == "trasigt"


def test_efterkontrollen_utan_driftens_uppgifter():
    ut = efterkontroll_for_kund(EFTERKONTROLL)
    assert "kostnad" not in ut and "fel" not in ut
    assert ut["fel_kod"] == "fel" and ut["status"] == "fallen"
    assert ut["fore_placering"] == {"provade": 9, "till_iris": 2}
    assert EFTERKONTROLL["fel"] == "TimeoutError"


async def _ringbolag(storage, namn: str = "Spårbolaget AB") -> dict:
    p = await storage.create_prospect(
        T, company_name=namn, contact_email="info@sparbolaget.test", origin="ring",
        profil={"website": "https://sparbolaget.test", "ort": "Umeå", "contact_phone": "090-12 34 56"},
    )
    await storage.spara_kontaktspar(T, prospect_id=p["id"], spar=SPAR)
    return p


@pytest.mark.parametrize("far_se", [False, True])
async def test_ringlistan_och_prospektet(monkeypatch, far_se):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        if far_se:
            monkeypatch.setenv("WEBBBEDOMNING_SYNLIG", T)
        else:
            monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
            monkeypatch.delenv("WEBBPOOL_INSPIRATION", raising=False)
        p = await _ringbolag(storage)
        # Prospektlistan bär inte ringbolagen: ett Iris-lead med spår (efterkontrollen före placeringen).
        iris = await storage.create_prospect(T, company_name="Irisbolaget AB", contact_email="info@iris.test", origin="iris")
        await storage.spara_kontaktspar(T, prospect_id=iris["id"], spar=SPAR)
        async with _klient() as klient:
            ring = await klient.get("/api/leads/samtal?lista=ring", headers=DEMO)
            ett = await klient.get(f"/api/leads/prospects/{p['id']}", headers=DEMO)
            alla = await klient.get("/api/leads/prospects", headers=DEMO)
        assert ring.status_code == 200, ring.text
        rad = next(r for r in ring.json()["rader"] if r["prospect_id"] == p["id"])
        spar_i_detalj = ett.json()["prospect"]["kontaktspar"]
        lista = alla.json()
        rader = lista["prospects"] if isinstance(lista, dict) else lista
        spar_i_lista = next(r for r in rader if r["id"] == iris["id"])["kontaktspar"]
        for spar in (rad["kontaktspar"], spar_i_detalj, spar_i_lista):
            assert "kostnad" not in spar
            assert spar["utfall"] == ("avvecklat" if far_se else "ej_vald")
            assert ("inte_bolagets" in _koder(spar)) is far_se
        # Lagringen har kvar allt.
        assert (await storage.get_prospect(T, p["id"]))["kontaktspar"]["kostnad"] == SPAR["kostnad"]


@pytest.mark.parametrize("far_se", [False, True])
async def test_listraden(monkeypatch, far_se):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        if far_se:
            monkeypatch.setenv("WEBBBEDOMNING_SYNLIG", T)
        else:
            monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
            monkeypatch.delenv("WEBBPOOL_INSPIRATION", raising=False)
        lista = await storage.create_lead_list(T, titel="Ej kvalificerade, spår", icp={}, antal=1)
        rad = await storage.add_lead_list_item(T, list_id=lista["id"], company_name="Listbolaget AB")
        await storage.spara_kontaktspar(T, item_id=rad["id"], spar=SPAR)
        async with _klient() as klient:
            svar = await klient.get(f"/api/leads/listor/{lista['id']}", headers=DEMO)
        assert svar.status_code == 200, svar.text
        spar = svar.json()["items"][0]["kontaktspar"]
        assert "kostnad" not in spar
        assert spar["utfall"] == ("avvecklat" if far_se else "ej_vald")


async def test_korningen_bar_aldrig_kostnaden_eller_felets_klass():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        jobb = "00000000-0000-4000-9000-00000000e1e1"
        await storage.set_leads_job_status(
            T, job_id=jobb, status="completed", scope="batch",
            korning={"klar": True, "mal": 5, "levererade": 5, "efterkontroll": EFTERKONTROLL,
                     "listspar_fel": "UndefinedColumnError"},
        )
        async with _klient() as klient:
            en = await klient.get(f"/api/leads/korningar/{jobb}", headers=DEMO)
            lista = await klient.get("/api/leads/korningar", headers=DEMO)
        assert en.status_code == 200, en.text
        k1 = en.json()["korning"]
        k2 = next(r for r in lista.json()["korningar"] if r["job_id"] == jobb)["korning"]
        for k in (k1, k2):
            ek = k["efterkontroll"]
            assert "kostnad" not in ek and "fel" not in ek
            assert ek["fore_placering"] == {"provade": 9, "till_iris": 2}
            # Listspårets fel: att det föll syns, klassnamnet inte.
            assert k["listspar_fel"] is True
