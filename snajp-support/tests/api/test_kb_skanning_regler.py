"""Vad som får starta en hämtning, och vad svaret säger när den inte får det
(P7, rättning 1.2, 2.5, 2.8, 3.3 och 3.4 efter granskningen 2026-12-05).

- 1.2: `KB_SALJ_DIREKT_TILLAGG=0` gör allt till förslag.
- 3.3: direkt tillägg bara när kunden aldrig haft en hämtning med säljprofilen
  som kom igång, och saknar säljartiklar. Ett sparat startförsök som inte kom
  igång förbrukar ingenting.
- 3.4: demonyckeln får inte säljprofilen, enskilda sidor, Hämta om eller
  JavaScript-reserven.
- 2.5: webbplatsen prövas mot den som står på kunden, inte mot anropet.
- 2.8: varje nej bär en stabil kod bredvid meningen, och värdena står som
  egna fält.

Inget nät och ingen modell: samma stubbar som tests/api/test_kb_saljfakta_api.py.
"""

from __future__ import annotations

import asyncio

import pytest

from app import kb_skanning as ks
from app.api import kb as kb_api
from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app
from tests.api.test_kb_saljfakta_api import Sajt, _client, _kund, _salj, _skanna, sajt  # noqa: F401 — fixturen används av pytest
from tests.test_kb_saljfakta_sajt import SAJT, _u

#: Den riktiga kontrollen, tagen innan någon fixtur byter den.
RIKTIG_PUBLIK_VARD = ks.ar_publik_vard
DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
ANNAN = "https://www.konkurrent-exempel.se"
MALL = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _klart() -> None:
    for _ in range(800):
        if not kb_api._pagaende:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("hämtningen blev aldrig klar")


async def _registrera(tenant_id: str, webbplats: str) -> None:
    """Webbplatsen som den står på kunden: raden i företagsprofilen, som
    onboardingen skriver den (lib/actions/onboarding.ts)."""
    await app.state.storage.save_context_doc(
        tenant_id, kind="product_marketing", source="test",
        content=f"Vårt företag: Nordväxel\nOrganisationsnummer: 556000-0000\nWebbplats: {webbplats}\nVad vi säljer: Telefoni till företag.",
    )


def _kod(svar) -> str:
    detalj = svar.json()["detail"]
    assert isinstance(detalj, dict), detalj
    assert detalj["kod"] == detalj["code"] and detalj["message"] == detalj["meddelande"] and detalj["message_en"]
    return detalj["kod"]


# --- 1.2: avstängningen ---------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("varde", ["0", ""])
async def test_flaggan_av_gor_onboardingens_forsta_hamtning_till_forslag(sajt, monkeypatch, varde):  # noqa: F811
    monkeypatch.setenv("KB_SALJ_DIREKT_TILLAGG", varde)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            assert await _salj(c, nyckel) == []
            assert len(svar["forslag"]) == 11
            salj = svar["skanning"]["utfall"]["salj"]
            assert salj["tillagda"] == 0 and salj["forslag"] == 11 and salj["direkt"] is False


@pytest.mark.anyio
async def test_flaggan_star_pa_nar_den_inte_ar_satt(sajt, monkeypatch):  # noqa: F811
    monkeypatch.delenv("KB_SALJ_DIREKT_TILLAGG", raising=False)
    assert kb_api.direkt_tillagg_pa() is True
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            assert len(await _salj(c, nyckel)) == 11 and svar["skanning"]["utfall"]["salj"]["direkt"] is True


# --- 3.3: vad "första hämtningen" betyder ---------------------------------------


@pytest.mark.anyio
async def test_en_tidigare_saljhamtning_som_kom_igang_gor_nasta_till_forslag_oavsett_utfall(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            tidigare = await storage.skapa_kb_skanning(tenant_id, webbplats=SAJT, startad_av="onboarding", profiler=["salj"])
            await storage.avsluta_kb_skanning(tenant_id, tidigare["id"], status="fel", fel="Avbröts.", fel_kod="avbruten")
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            assert await _salj(c, nyckel) == [] and len(svar["forslag"]) == 11


@pytest.mark.anyio
async def test_ett_sparat_startforsok_som_inte_kom_igang_forbrukar_inte_direkt_tillagg(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            # Backendens eget nej (adressen gick inte att skanna) sparas med skälet ...
            nej = await c.post(
                "/api/kb/skanna",
                json={"webbplats": "https://www.allabolag.se/x", "spara": True, "startad_av": "onboarding", "profiler": ["salj"]},
                headers=nyckel,
            )
            assert nej.status_code == 422
            # ... och onboardingens eget (anropet nådde aldrig fram, rättning 2.9).
            r = await c.post(
                "/api/kb/skanna/startfel",
                json={"webbplats": SAJT, "startad_av": "onboarding", "profiler": ["salj"]}, headers=nyckel,
            )
            assert r.status_code == 201, r.text
            rader = await app.state.storage.list_kb_skanningar(tenant_id)
            assert [x["fel_kod"] for x in rader] == ["start_fel", "inte_egen_webbplats"]
            assert all(x["status"] == "fel" and x["fel"] for x in rader)
            visat = (await c.get("/api/kb/forslag", headers=nyckel)).json()["skanning"]
            assert visat["status"] == "fel" and visat["fel_kod"] == "start_fel"
            # Nästa försök är fortfarande den första hämtningen.
            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            assert len(await _salj(c, nyckel)) == 11


@pytest.mark.anyio
async def test_startforsoket_sparas_inte_under_ett_kundbesok_eller_medan_en_hamtning_pagar(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            besok = await c.post("/api/kb/skanna/startfel", json={"webbplats": SAJT, "is_test": True}, headers=nyckel)
            assert besok.status_code == 403 and _kod(besok) == "kundbesok"
            pagar = await storage.skapa_kb_skanning(tenant_id, webbplats=SAJT, startad_av="onboarding", profiler=["salj"])
            r = await c.post("/api/kb/skanna/startfel", json={"webbplats": SAJT, "startad_av": "onboarding"}, headers=nyckel)
            assert r.status_code == 201 and r.json()["skanning"]["id"] == pagar["id"], "hämtningen kom igång ändå"
            assert len(await storage.list_kb_skanningar(tenant_id)) == 1


@pytest.mark.anyio
async def test_en_kund_som_redan_har_saljartiklar_far_forslag(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            await app.state.storage.add_kb_article(
                tenant_id, title="Vårt erbjudande", content="Vi säljer växlar till byggbolag.", category="salj"
            )
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            assert [a["title"] for a in await _salj(c, nyckel)] == ["Vårt erbjudande"]
            assert len(svar["forslag"]) == 11 and svar["skanning"]["utfall"]["salj"]["direkt"] is False


@pytest.mark.anyio
async def test_en_tidigare_supporthamtning_ar_inte_en_hamtning_med_saljprofilen(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            await _skanna(c, nyckel, startad_av="kund", profiler=["support"])
            await _klart()
            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            assert len(await _salj(c, nyckel)) == 11
            # Och startad_av räcker inte ensamt: kunden själv får alltid förslag.
            annan, _ = await _kund(c)
            svar = await _skanna(c, annan, startad_av="kund", profiler=["salj"])
            await _klart()
            assert await _salj(c, annan) == [] and len(svar["forslag"]) == 11


# --- 3.4: demonyckeln -----------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kropp",
    [
        {"webbplats": SAJT, "spara": True, "startad_av": "onboarding", "profiler": ["salj"]},
        {"webbplats": SAJT, "profiler": ["support", "salj"]},
        {"webbplats": SAJT, "adresser": [SAJT + "/priser"]},
        {"webbplats": SAJT, "spara": True, "adresser": [SAJT + "/priser"], "hamta_om": True},
    ],
)
async def test_demonyckeln_far_inte_saljprofilen_enskilda_sidor_eller_hamta_om(sajt, kropp):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            r = await c.post("/api/kb/skanna", json=kropp, headers=DEMO)
            assert r.status_code == 403, r.text
            assert _kod(r) == "demo"
            await _klart()
            storage = app.state.storage
            assert await storage.list_kb_skanningar(DEFAULT_TENANT_ID) == []
            assert [a for a in await storage.list_kb(DEFAULT_TENANT_ID) if a.get("ursprung")] == []


@pytest.mark.anyio
async def test_demonyckelns_hamtning_far_aldrig_javascript_reserven(sajt, monkeypatch):  # noqa: F811
    class Tom(Sajt):
        def hamta(self, url: str) -> ks.Svar:
            svar = super().hamta(url)
            if url.endswith("/priser"):
                svar.text = MALL
            return svar

    anrop: list[str] = []

    class Lasare:
        def stangt(self):
            return None

        async def las(self, url):
            anrop.append(url)
            return "# Priser\n\nMobil växel kostar 149 kr per användare och månad, och startavgiften är 495 kr.", None

    monkeypatch.setattr(ks, "PublikHamtare", Tom)
    monkeypatch.setattr(ks, "SidhamtningJs", Lasare)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT}, headers=DEMO)
            assert r.status_code == 202 and r.json()["job_id"], r.text
            await _klart()
            jobb = (await c.get(f"/api/jobs/{r.json()['job_id']}", headers=DEMO)).json()
            assert anrop == [] and jobb["result"]["js"]["lage"] == "avstangt"
            assert jobb["result"]["js"]["ej_hamtade"] == [_u("/priser")]


# --- 2.5: kundens egen webbplats är den som står på kunden ------------------------


@pytest.mark.anyio
async def test_en_annan_webbplats_an_den_registrerade_nekas_ocksa_i_forsta_hamtningen(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            await _registrera(tenant_id, "www.nordvaxel-exempel.se")
            r = await c.post(
                "/api/kb/skanna", json={"webbplats": ANNAN, "spara": True, "startad_av": "onboarding", "profiler": ["salj"]},
                headers=nyckel,
            )
            assert r.status_code == 422, r.text
            assert _kod(r) == "annan_webbplats" and r.json()["detail"]["vard"] == "www.nordvaxel-exempel.se"
            assert (await c.get("/api/kb/kallor", headers=nyckel)).json()["webbplats"] == SAJT
            # Den registrerade går, också utan webbplats i anropet.
            ok = await c.post("/api/kb/skanna", json={"spara": True, "profiler": ["salj"]}, headers=nyckel)
            assert ok.status_code == 202 and ok.json()["webbplats"] == SAJT, ok.text
            await _klart()
            # Och enskilda sidor prövas mot den, inte mot anropets webbplats.
            sida = await c.post(
                "/api/kb/skanna", json={"webbplats": ANNAN, "spara": True, "adresser": [ANNAN + "/priser"]}, headers=nyckel
            )
            assert sida.status_code == 422 and _kod(sida) == "annan_webbplats"


@pytest.mark.anyio
async def test_utan_registrerad_webbplats_ar_den_forsta_avslutade_hamtningens_kundens(sajt):  # noqa: F811
    """Granskarens prov (test_g2_api.py, B): ett anrop med en annan webbplats
    godtogs, och sedan nekades kundens riktiga."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            # En hämtning som inte kom igång eller föll låser ingenting.
            storage = app.state.storage
            await storage.skapa_kb_skanning(tenant_id, webbplats=ANNAN, startad_av="kund", status="fel", fel="x", fel_kod="start_fel")
            await _skanna(c, nyckel, profiler=["salj"])
            await _klart()
            assert (await c.get("/api/kb/kallor", headers=nyckel)).json()["webbplats"] == SAJT
            r = await c.post(
                "/api/kb/skanna", json={"webbplats": ANNAN, "spara": True, "profiler": ["salj"], "adresser": [ANNAN + "/priser"]},
                headers=nyckel,
            )
            assert r.status_code == 422 and _kod(r) == "annan_webbplats", r.text
            assert r.json()["detail"]["vard"] == "www.nordvaxel-exempel.se"
            hel = await c.post("/api/kb/skanna", json={"webbplats": ANNAN, "spara": True}, headers=nyckel)
            assert hel.status_code == 422 and _kod(hel) == "annan_webbplats"
            assert (await c.get("/api/kb/kallor", headers=nyckel)).json()["webbplats"] == SAJT
            egen = await c.post("/api/kb/skanna", json={"spara": True, "adresser": [_u("/om-oss")]}, headers=nyckel)
            assert egen.status_code == 202 and egen.json()["job_id"], egen.text
            await _klart()


@pytest.mark.anyio
async def test_den_registrerade_webbplatsen_gar_fore_en_tidigare_hamtning(sajt):  # noqa: F811
    """Kunden har bytt webbplats i företagsprofilen: den gäller, inte den
    hämtningen en gång gjordes mot."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            await _skanna(c, nyckel, profiler=["support"])
            await _klart()
            await _registrera(tenant_id, ANNAN + "/")
            assert (await c.get("/api/kb/kallor", headers=nyckel)).json()["webbplats"] == ANNAN
            gammal = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True}, headers=nyckel)
            assert gammal.status_code == 422 and _kod(gammal) == "annan_webbplats"
            assert gammal.json()["detail"]["vard"] == "www.konkurrent-exempel.se"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "webbplats",
    ["https://anv:losen@www.nordvaxel-exempel.se", "https://www.nordvaxel-exempel.se:8443", "https://anv@www.nordvaxel-exempel.se:8443/x"],
)
async def test_webbplatsen_far_inte_bara_inloggning_eller_egen_port(sajt, webbplats):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            r = await c.post("/api/kb/skanna", json={"webbplats": webbplats, "spara": True}, headers=nyckel)
            assert r.status_code == 422, r.text
            assert _kod(r) == "adress_olaslig"
            await _klart()
            # Raden som sparas med skälet bär aldrig inloggningen.
            rader = await app.state.storage.list_kb_skanningar(tenant_id)
            assert len(rader) == 1 and rader[0]["fel_kod"] == "adress_olaslig"
            assert "losen" not in rader[0]["webbplats"] and "anv" not in rader[0]["webbplats"]


# --- 2.8: felkoderna --------------------------------------------------------------


@pytest.mark.anyio
async def test_varje_nej_har_en_stabil_kod_och_vardena_som_egna_falt(sajt, monkeypatch):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)

            async def nej(**kropp):
                return await c.post("/api/kb/skanna", json=kropp, headers=nyckel)

            assert _kod(await nej(adresser=[_u("/priser")])) == "webbplats_saknas"
            assert _kod(await nej(webbplats="https://www.allabolag.se/x")) == "inte_egen_webbplats"
            assert _kod(await nej(webbplats="https://www.finnsinte-bolaget.se")) == "webbplats_hittades_inte"
            lang = "ftp://" + "a" * 200 + ".se/x"
            olaslig = await nej(webbplats=SAJT, adresser=[lang])
            assert _kod(olaslig) == "sida_olaslig" and olaslig.json()["detail"]["adress"] == lang[:120]
            annan = await nej(webbplats=SAJT, adresser=["https://www.konkurrent-exempel.se/priser"])
            assert _kod(annan) == "sida_annan_webbplats" and annan.json()["detail"]["vard"] == "www.nordvaxel-exempel.se"
            # Meningen bär inte värdet längre: det står i fältet.
            assert "nordvaxel" not in annan.json()["detail"]["message"]
            # Nejet som sparas på en rad bär samma kod.
            sparat = await nej(webbplats="https://www.allabolag.se/x", spara=True)
            assert _kod(sparat) == "inte_egen_webbplats"
            rad = (await c.get("/api/kb/forslag", headers=nyckel)).json()["skanning"]
            assert rad["status"] == "fel" and rad["fel_kod"] == "inte_egen_webbplats" and rad["fel"] == sparat.json()["detail"]["message"]


@pytest.mark.anyio
async def test_en_adress_som_loser_upp_till_ett_internt_nat_nekas_med_kod(sajt, monkeypatch):  # noqa: F811
    """Kontrollen av värdarna i `webbplats` och `adresser`, med den riktiga
    `ar_publik_vard` och en stubbad uppslagning. Ingen mutant utan fallande
    test längre (granskningen: `publik`)."""
    uppslag = {"www.nordvaxel-exempel.se": ["93.184.216.34"], "intern.nordvaxel-exempel.se": ["10.0.0.5"]}
    monkeypatch.setattr(ks, "ar_publik_vard", RIKTIG_PUBLIK_VARD)
    monkeypatch.setattr(ks, "vardens_adresser", lambda vard: uppslag.get(vard, []))
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            intern = await c.post("/api/kb/skanna", json={"webbplats": "https://intern.nordvaxel-exempel.se"}, headers=nyckel)
            assert intern.status_code == 422 and _kod(intern) == "webbplats_hittades_inte", intern.text
            sida = await c.post(
                "/api/kb/skanna",
                json={"webbplats": SAJT, "adresser": [_u("/priser"), "https://intern.nordvaxel-exempel.se/admin"]},
                headers=nyckel,
            )
            assert sida.status_code == 422 and _kod(sida) == "sida_hittades_inte", sida.text
            assert sida.json()["detail"]["adress"] == "https://intern.nordvaxel-exempel.se/admin"
            await _klart()
            ok = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "adresser": [_u("/priser")]}, headers=nyckel)
            assert ok.status_code == 202 and ok.json()["job_id"], ok.text
            await _klart()


@pytest.mark.anyio
async def test_hamtningens_fel_och_de_kasserade_faktumen_bar_koder(sajt, monkeypatch):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            await _klart()
            kasserade = svar["skanning"]["utfall"]["salj"]["kasserade"]
            assert kasserade and all(k["kod"] in ks.KASSERAD_KOD.values() and k["skal"] for k in kasserade)
            assert {k["kod"] for k in kasserade} >= {"siffror_utan_citat", "citat_saknas", "lank_utan_citat"}
            assert all(ks.KASSERAD_KOD[k["skal"]] == k["kod"] for k in kasserade)
            assert svar["skanning"]["fel_kod"] is None

            # En hämtning där varje modellanrop faller slutar som fel, med kod.
            def trasig():
                async def anropa(system: str, meddelande: str) -> str:
                    raise RuntimeError("modellen svarar inte")

                return anropa

            monkeypatch.setattr(ks, "bygg_anropare", trasig)
            annan, _ = await _kund(c)
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "profiler": ["salj"]}, headers=annan)
            assert r.status_code == 202
            await _klart()
            rad = (await c.get("/api/kb/forslag", headers=annan)).json()["skanning"]
            assert rad["status"] == "fel" and rad["fel_kod"] == "utkast_fel" and rad["fel"]


def test_varje_skal_kontrollen_kan_ge_har_en_kod():
    """Rättning 2.8, mekaniskt: ett nytt skäl i kontrollen (`_sanera_faktum`)
    utan en kod i KASSERAD_KOD hade fått reserven `okant`, och gränssnittet
    hade inte kunnat visa det på engelska. Koderna är unika."""
    import inspect
    import re

    skal = set(re.findall(r'return None, "([^"]+)"', inspect.getsource(ks._sanera_faktum)))
    assert skal, "skälen gick inte att läsa ur kontrollen"
    assert skal <= set(ks.KASSERAD_KOD), f"skäl utan kod: {sorted(skal - set(ks.KASSERAD_KOD))}"
    assert len(set(ks.KASSERAD_KOD.values())) == len(ks.KASSERAD_KOD)
    assert "okant" not in ks.KASSERAD_KOD.values()
