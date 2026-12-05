"""Webbplatsbedömningen är hemlig även i SKRIVSVAREN (Fas 0-fyndet H9, 2026-11-09).

Antons beslut 2026-10-08: `webbrevision` och `webbniva` syns bara för
plattformsadmin, Umeå Webdesign och Alunix. Läsvägarna grindade fälten, men
svaren från ändra, befordra, degradera, skapa och "lista → prospekt" bar hela
prospektraden. Testet går genom HTTP-lagret mot MemoryStorage och håller
dessutom räkningen: varje `"prospect":` i api/leads.py ska gå genom grinden.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID
HEMLIGT = ("webbrevision", "webbniva")

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _bedomt_lead(storage, namn: str, **k) -> dict:
    lead = await storage.create_prospect(
        T, company_name=namn, contact_email=f"info@{namn.split()[0].lower()}.se", **k
    )
    # Prospektraden bär bedömningen i `webbrevision` (migration 094); `webbniva`
    # som egen kolumn finns på listrader och i webbpoolen, och göms av samma grind.
    return await storage.spara_bedomning(
        T, lead["id"], bedomning={"webbrevision": {"modernitet": 2, "webbniva": "akut", "brister": ["Liten text"]}}
    )


def _utan_hemligt(rad: dict) -> bool:
    return not any(falt in rad for falt in HEMLIGT)


async def test_andra_prospekt_svarar_utan_bedomningen(monkeypatch):
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        lead = await _bedomt_lead(storage, "Tystbolaget AB")
        assert lead["webbrevision"]["webbniva"] == "akut", "förutsättningen: raden bär bedömningen i lagringen"

        async with _klient() as klient:
            svar = await klient.patch(
                f"/api/leads/prospects/{lead['id']}", headers=DEMO, json={"qualified": True}
            )
        assert svar.status_code == 200, svar.text
        assert _utan_hemligt(svar.json()["prospect"])
        # Lagringen är orörd: grinden gömmer, den raderar inte.
        assert (await storage.get_prospect(T, lead["id"]))["webbrevision"]["webbniva"] == "akut"


async def test_degradera_och_befordra_svarar_utan_bedomningen(monkeypatch):
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        lead = await _bedomt_lead(storage, "Flyttbolaget AB")

        async with _klient() as klient:
            ned = await klient.post(f"/api/leads/prospects/{lead['id']}/degradera", headers=DEMO)
            igen = await klient.post(f"/api/leads/prospects/{lead['id']}/degradera", headers=DEMO)
            redan = await _bedomt_lead(storage, "Riktigtbolaget AB")
            upp = await klient.post(f"/api/leads/prospects/{redan['id']}/befordra", headers=DEMO)

        for svar in (ned, igen, upp):
            assert svar.status_code == 200, svar.text
            assert _utan_hemligt(svar.json()["prospect"])


async def test_synlig_kund_far_bedomningen_i_skrivsvaret(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        monkeypatch.setenv("WEBBBEDOMNING_SYNLIG", T)
        lead = await _bedomt_lead(storage, "Synligtbolaget AB")

        async with _klient() as klient:
            svar = await klient.patch(
                f"/api/leads/prospects/{lead['id']}", headers=DEMO, json={"qualified": True}
            )
        assert svar.status_code == 200, svar.text
        assert svar.json()["prospect"]["webbrevision"]["webbniva"] == "akut"


async def test_lanet_gar_inte_ut_till_en_kund_som_inte_far_se_bedomningen(monkeypatch):
    """SEC-02 (2026-11-29): länet är webbpoolens fördelning och lika hemligt
    som betyget, i läsvägarna, skrivsvaren och listorna."""
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        lead = await _bedomt_lead(storage, "Lanbolaget AB", profil={"lan": "hallands-lan"})
        assert lead["lan"] == "hallands-lan", "förutsättningen: raden bär länet i lagringen"
        lista = await storage.create_lead_list(T, titel="Länlistan", icp={}, antal=1)
        await storage.add_lead_list_item(T, list_id=lista["id"], company_name="Lanrad AB", lan="hallands-lan")
        await storage.set_lead_list_status(T, lista["id"], status="klar")

        async with _klient() as klient:
            alla = await klient.get("/api/leads/prospects", headers=DEMO)
            en = await klient.get(f"/api/leads/prospects/{lead['id']}", headers=DEMO)
            skriv = await klient.patch(
                f"/api/leads/prospects/{lead['id']}", headers=DEMO, json={"qualified": True}
            )
            listan = await klient.get(f"/api/leads/listor/{lista['id']}", headers=DEMO)

        for svar in (alla, en, skriv, listan):
            assert svar.status_code == 200, svar.text
        rader = alla.json()["prospects"] + [en.json()["prospect"], skriv.json()["prospect"]]
        rader += listan.json()["items"]
        assert [r for r in rader if r.get("company_name") in ("Lanbolaget AB", "Lanrad AB")], "raderna finns i svaren"
        assert all("lan" not in r for r in rader)


async def test_webbpoolsradens_skal_och_kalla_gar_inte_ut(monkeypatch):
    """SEC-03 (2026-11-29): en webbpoolsrads signal_detalj ÄR bedömningen och
    source_name avslöjar poolen. Båda nollas för en kund utanför synliga(),
    i listan och i Kombinera listors svar, också i den kombinerade listan."""
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        listor = []
        for titel, kalla in (("Poolen", "webbpool"), ("Egna", "sok")):
            lista = await storage.create_lead_list(T, titel=titel, icp={}, antal=1, kalla=kalla)
            await storage.add_lead_list_item(
                T, list_id=lista["id"], company_name=f"{titel}bolaget AB", source_name="webbpool",
                signal_detalj="Akut · modernitet 3/10", contact_email=f"info@{titel.lower()}.se",
            )
            await storage.set_lead_list_status(T, lista["id"], status="klar")
            listor.append(lista)

        async with _klient() as klient:
            pool = await klient.get(f"/api/leads/listor/{listor[0]['id']}", headers=DEMO)
            komb = await klient.post(
                "/api/leads/listor/kombinera", headers=DEMO,
                json={"titel": "Ihop", "list_ids": [l["id"] for l in listor], "kontaktfilter": "alla"},
            )
            assert komb.status_code == 201, komb.text
            ihop = await klient.get(f"/api/leads/listor/{komb.json()['list']['id']}", headers=DEMO)

        assert pool.status_code == 200 and ihop.status_code == 200
        rader = pool.json()["items"] + komb.json()["items"] + ihop.json()["items"]
        assert len(rader) == 5
        assert all(r["signal_detalj"] is None and r["source_name"] is None for r in rader)


def test_varje_prospektsvar_gar_genom_grinden():
    """En ny väg som svarar med en prospektrad ska inte kunna glömma grinden,
    i någon fil under app/api: Gör till lead (api/efterkontroll.py) bar raden
    ogrindad (granskningen av P8, 2026-12-05)."""
    api = Path(__file__).resolve().parents[2] / "app" / "api"
    ogrindade = [
        f"{fil.name}: {rad.strip()}"
        for fil in sorted(api.rglob("*.py"))
        for rad in fil.read_text(encoding="utf-8").splitlines()
        if re.search(r'"prospect":\s', rad)
        and "_utan_dold_bedomning(" not in rad
        and "med_rollflagga(" not in rad
    ]
    assert not ogrindade, (
        "Prospektsvar utan grind för webbplatsbedömningen under app/api:\n  "
        + "\n  ".join(ogrindade)
        + "\nSvara med `await _utan_dold_bedomning(request, tenant, rad)` (api/leads.py)."
    )


# -- Webbpoolslistan hos en kund utan bedömningen (handoffen 2026-12-02, § 4) --

POOLFALT_HEMLIGA = ("webbrevision", "webbniva", "lan")


async def _poollista(storage, tenant_id: str, *, bolag: str = "Poolbolaget AB", orgnr: str = "5560001234") -> dict:
    """En webbpoolslista så som webbpool._lagg_i_lista skriver den."""
    lista = await storage.create_lead_list(
        tenant_id, titel="Webbleads vecka 48, 2026", icp={}, antal=200, kalla="webbpool"
    )
    await storage.add_lead_list_item(
        tenant_id, list_id=lista["id"], company_name=bolag, website="https://pool.se/",
        ort="Umeå", orgnr=orgnr, lan="vasterbottens-lan", postnr="903 25", webbniva="akut",
        webbrevision={"modernitet": 2, "webbniva": "akut", "brister": ["Liten text"]},
        source_name="webbpool", signal_detalj="Akut · modernitet 2/10 · Liten text",
    )
    await storage.set_lead_list_status(tenant_id, lista["id"], status="klar")
    return lista


def _rojer_poolen(rad: dict) -> list[str]:
    fynd = [f for f in POOLFALT_HEMLIGA if rad.get(f) is not None]
    if rad.get("source_name") == "webbpool":
        fynd.append("source_name")
    if rad.get("signal_detalj"):
        fynd.append("signal_detalj")
    return fynd


async def test_kund_utan_ratt_ser_inte_att_en_lista_kom_ur_webbpoolen(monkeypatch):
    """Listhuvudet (`kalla`) röjde poolen i listöversikten, i listan och i
    kampanjernas källval, fast raderna var grindade."""
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        lista = await _poollista(storage, T)

        async with _klient() as klient:
            oversikt = await klient.get("/api/leads/listor", headers=DEMO)
            en = await klient.get(f"/api/leads/listor/{lista['id']}", headers=DEMO)
            kampanjer = await klient.get("/api/leads/kampanjer", headers=DEMO)

        for svar in (oversikt, en, kampanjer):
            assert svar.status_code == 200, svar.text
        huvuden = [l for l in oversikt.json()["lists"] if str(l["id"]) == str(lista["id"])]
        huvuden += [en.json()["list"]]
        huvuden += [l for l in kampanjer.json()["listor"] if l["id"] == str(lista["id"])]
        assert len(huvuden) == 3, "listan finns i alla tre svaren"
        assert all(h["kalla"] != "webbpool" for h in huvuden)
        rader = en.json()["items"]
        assert [r["company_name"] for r in rader] == ["Poolbolaget AB"]
        assert all(not _rojer_poolen(r) for r in rader), [_rojer_poolen(r) for r in rader]
        # Lagringen är orörd: grinden gömmer, den raderar inte.
        assert (await storage.get_lead_list(T, lista["id"]))["kalla"] == "webbpool"


async def test_behorig_kund_ser_webbpoolslistan_som_forut(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        monkeypatch.setenv("WEBBBEDOMNING_SYNLIG", T)
        lista = await _poollista(storage, T)

        async with _klient() as klient:
            oversikt = await klient.get("/api/leads/listor", headers=DEMO)
            en = await klient.get(f"/api/leads/listor/{lista['id']}", headers=DEMO)
            kampanjer = await klient.get("/api/leads/kampanjer", headers=DEMO)

        assert next(l for l in oversikt.json()["lists"] if str(l["id"]) == str(lista["id"]))["kalla"] == "webbpool"
        assert en.json()["list"]["kalla"] == "webbpool"
        assert next(l for l in kampanjer.json()["listor"] if l["id"] == str(lista["id"]))["kalla"] == "webbpool"
        rad = en.json()["items"][0]
        assert rad["source_name"] == "webbpool" and rad["signal_detalj"].startswith("Akut")
        assert (rad["webbniva"], rad["lan"]) == ("akut", "vasterbottens-lan")
        assert rad["webbrevision"]["modernitet"] == 2


async def test_admin_kopia_av_poollista_till_kund_utan_ratt_rojer_inte_poolen(monkeypatch):
    """admin_listor.lista_till_kund förde över source_name="webbpool" och
    kalla="webbpool" till mottagaren. Till en kund utan rätten blir båda
    neutrala i lagringen; till en behörig kund följer källan med som förut.
    Källkundens lista är orörd."""
    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        annan = await storage.create_tenant(slug="redovisning-x", name="Annan AB")
        webbyra = await storage.create_tenant(slug="webbyran-x", name="Webbyrån AB")
        monkeypatch.setenv("WEBBBEDOMNING_SYNLIG", f"{T},webbyran-x")
        lista = await _poollista(storage, T)

        kopior = {}
        async with _klient() as klient:
            for slug in ("redovisning-x", "webbyran-x"):
                svar = await klient.post(
                    f"/api/admin/listor/{lista['id']}/till-kund", headers=master,
                    json={"fran_tenant": T, "till_tenant": slug},
                )
                assert svar.status_code == 200, svar.text
                kopior[slug] = svar.json()["list"]["id"]

        assert (await storage.get_lead_list(annan["id"], kopior["redovisning-x"]))["kalla"] != "webbpool"
        rader = await storage.list_lead_list_items(annan["id"], kopior["redovisning-x"])
        assert [r["company_name"] for r in rader] == ["Poolbolaget AB"]
        assert all(not _rojer_poolen(r) for r in rader), [_rojer_poolen(r) for r in rader]

        assert (await storage.get_lead_list(webbyra["id"], kopior["webbyran-x"]))["kalla"] == "webbpool"
        rader = await storage.list_lead_list_items(webbyra["id"], kopior["webbyran-x"])
        assert rader[0]["source_name"] == "webbpool"
        assert (await storage.list_lead_list_items(T, lista["id"]))[0]["webbniva"] == "akut"


async def test_listrad_till_prospekt_bar_inte_bedomningen_hos_kund_utan_ratt(monkeypatch):
    """Lista → prospekt sparade radens webbrevision i prospektets bedömning
    oavsett kund. Hos en kund utan rätten sparas den inte; hos en behörig
    kund följer den med som förut."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        utfall = {}
        for synlig, bolag, orgnr in ((False, "Doldbolaget AB", "5560001111"), (True, "Synligbolaget AB", "5560002222")):
            if synlig:
                monkeypatch.setenv("WEBBBEDOMNING_SYNLIG", T)
            else:
                monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
            lista = await _poollista(storage, T, bolag=bolag, orgnr=orgnr)
            rad = (await storage.list_lead_list_items(T, lista["id"]))[0]
            async with _klient() as klient:
                svar = await klient.post(f"/api/leads/listor/{lista['id']}/items/{rad['id']}/prospekt", headers=DEMO)
            assert svar.status_code == 200, svar.text
            assert svar.json()["skapad"] is True
            utfall[synlig] = (svar.json()["prospect"], await storage.get_prospect(T, svar.json()["prospect"]["id"]))

        svar_dold, lagrad_dold = utfall[False]
        assert not _rojer_poolen(svar_dold)
        assert not lagrad_dold.get("webbrevision")
        svar_synlig, lagrad_synlig = utfall[True]
        assert svar_synlig["webbrevision"]["webbniva"] == "akut"
        assert lagrad_synlig["webbrevision"]["webbniva"] == "akut"
