"""Efterkontrollens tak, stängda lägen och robusthet (P8).

Facit och grind: test_efterkontroll_facit.py. Lagringen:
test_efterkontroll_lagring.py. Inga nätanrop: PahittatNat svarar ur fixturen.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from app.leads import efterkontroll
from tests.leads.test_efterkontroll_facit import PahittatNat, fall

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _pa(monkeypatch):
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "1")
    monkeypatch.delenv("EFTERKONTROLL_BETALT", raising=False)


def test_av_i_testsviten_och_pa_i_driften(monkeypatch):
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "")
    assert not efterkontroll.aktiv()
    monkeypatch.delenv("LEADS_EFTERKONTROLL")
    assert efterkontroll.aktiv()
    monkeypatch.setenv("EFTERKONTROLL_BETALT", "0")
    assert not efterkontroll.betalt_pa()


async def test_betalt_avstangt_ger_spar_och_ofullstandig(monkeypatch):
    monkeypatch.setenv("EFTERKONTROLL_BETALT", "0")
    f = fall("bara_sokningen")
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert nat.anrop["sok"] == []
    assert utfall.webbplats is None
    assert utfall.spar["stangt"] == [{"steg": "sokning", "skal": "avstangt"}]
    assert utfall.spar["ofullstandig"] is True
    assert utfall.spar["kostnad"] == {"sokningar": 0, "js_sidor": 0}


async def test_javascript_stangt_markerar_kraver_js(monkeypatch):
    f = fall("javascript")
    nat = PahittatNat(f, js_stangt="nyckel_saknas")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert nat.anrop["las_js"] == []
    assert utfall.webbplats is None
    gissning = next(s for s in utfall.spar["steg"] if s["steg"] == "gissning")
    assert {"url": "https://ljusgardenelektriska.se", "utfall": "kraver_js"} in gissning["provat"]
    assert {"steg": "js", "skal": "nyckel_saknas"} in utfall.spar["stangt"]
    assert utfall.spar["ofullstandig"] is True


async def test_ett_delnamn_far_aldrig_en_betald_sida():
    """elresurser.se svarar men ger ingen text: för ett delnamn läses den inte
    med JavaScript (en omdirigering bort eller någon annans skal)."""
    f = {"kandidat": {"company_name": "Svea Elresurser AB", "orgnr": "559900-0101", "ort": "Sundsvall"},
         "levande": ["https://elresurser.se"]}
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert nat.anrop["las_js"] == [] and utfall.spar["kostnad"]["js_sidor"] == 0
    gissning = next(s for s in utfall.spar["steg"] if s["steg"] == "gissning")
    assert {"url": "https://elresurser.se", "utfall": "svarar_inte"} in gissning["provat"]


async def test_tak_per_bolag_tre_javascriptsidor():
    f = {
        "kandidat": {"company_name": "Kronans Data AB", "orgnr": "559900-1313", "ort": "Kalmar"},
        "register": {"hemsidor": ["https://kronansdata.se"]},
        "sidor": {"https://kronansdata.se": "<html><body><h1>Kronans Data AB</h1><p>IT i Kalmar.</p></body></html>"},
        "js_sidor": {
            "https://kronansdata.se": "<html><body><h1>Kronans Data AB</h1>"
            + "".join(f'<a href="/kontakt-{i}">Kontakt {i}</a>' for i in range(6))
            + "</body></html>",
        },
    }
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert len(nat.anrop["las_js"]) == efterkontroll.TAK_JS_SIDOR == 3
    assert utfall.spar["kostnad"]["js_sidor"] == 3
    assert utfall.spar["utfall"] == "sajt_utan_kontakt"


async def test_budgeten_stanger_sokningen_med_skalet_tak():
    budget = efterkontroll.Budget(sokningar=1)
    for fid, sokt in (("bara_sokningen", True), ("ingenting", False)):
        f = fall(fid)
        nat = PahittatNat(f)
        utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=budget)
        assert bool(nat.anrop["sok"]) is sokt
    assert utfall.spar["stangt"] == [{"steg": "sokning", "skal": "tak"}]
    assert budget.anvant["sokningar"] == 1


async def test_kreditfel_stanger_sokningen_i_processen():
    f = fall("ingenting")
    forsta = PahittatNat(f, sok_fel="429 RESOURCE_EXHAUSTED: quota exceeded")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=forsta, budget=efterkontroll.Budget())
    assert {"steg": "sokning", "skal": "kredit_slut"} in utfall.spar["stangt"]
    assert efterkontroll._SOK_STANGD_TILL[0] > time.monotonic()
    andra = PahittatNat(fall("bara_sokningen"))
    utfall = await efterkontroll.kontrollera(fall("bara_sokningen")["kandidat"], nat=andra,
                                             budget=efterkontroll.Budget())
    assert andra.anrop["sok"] == []
    assert utfall.spar["stangt"] == [{"steg": "sokning", "skal": "kredit_slut"}]


async def test_ett_fel_i_natet_faller_aldrig_kontrollen():
    class TrasigtNat(PahittatNat):
        async def register(self, k: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("nere")

    f = fall("svea_elresurser")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=TrasigtNat(f), budget=efterkontroll.Budget())
    assert utfall.webbplats is None and utfall.spar["ofullstandig"] is True


async def test_falld_adress_provas_inte_igen():
    f = fall("svea_elresurser")
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(
        {**f["kandidat"], "_fallda": ["https://sveahus.se"]}, nat=nat, budget=efterkontroll.Budget()
    )
    assert "https://sveahus.se" not in nat.anrop["las"]
    assert utfall.webbplats == "https://elresurser.se"


async def test_sokningens_fel_foljer_med_till_efterkontrollen(monkeypatch):
    """discovery.sok_webbplats: samma uppslag som sla_upp_webbplats (som ensam
    anropar sökningen, INV-DATA-007), med felet så att kvoten kan stänga."""
    from app.leads import discovery

    async def kvot_slut(prompt: str) -> str:
        try:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        except RuntimeError as orsak:
            raise discovery.DiscoveryError("Sökningen misslyckades.") from orsak

    monkeypatch.setattr(discovery, "_gemini_med_sokning", kvot_slut)
    url, fel, _anropad = await discovery.sok_webbplats("Svea Elresurser AB", geografi="Sundsvall")
    assert url is None and "429" in fel and efterkontroll._KREDITFEL.search(fel)
    assert await discovery.sla_upp_webbplats("Svea Elresurser AB") is None

    async def svar(prompt: str) -> str:
        return '[{"company_name": "Svea Elresurser AB", "website": "https://elresurser.se"}]'

    monkeypatch.setattr(discovery, "_gemini_med_sokning", svar)
    url, fel, _anropad = await discovery.sok_webbplats("Svea Elresurser AB")
    assert fel is None and url and "elresurser.se" in url


# -- Före placeringen (steg 4) -------------------------------------------------------


def _svea_kandidat(**andring) -> dict:
    from tests.leads.test_efterkontroll_smaratt import _svea

    return _svea(**andring)


def _korningens_nat(monkeypatch, fall_ut: dict, *, webbplats: str | None = "https://sveahus.se") -> PahittatNat:
    """Körningens egen väg som före P8: registrets e-postdomän (sveahus.se)
    och sedan inget; efterkontrollen får facitbolagets nät."""
    from app.leads import discovery, webbsignal
    from app.leads.sources import merinfo as m

    async def _webbplats(k, *, betald=True, utom=frozenset()):
        return webbplats if webbplats and webbplats not in utom else None

    async def _mat(url):
        return {"matt": True, "sidtext": "Sveahus bygger trygga hus i hela landet"}

    async def _kontakt(webb, vd=None, **_k):
        return None

    nat = PahittatNat(fall_ut)
    monkeypatch.setattr(m, "_webbplats", _webbplats)
    monkeypatch.setattr(webbsignal, "mat_webbplats", _mat)
    monkeypatch.setattr(discovery, "hamta_person_kontakt", _kontakt)
    monkeypatch.setattr(efterkontroll, "standardnat", nat)
    return nat


async def test_svea_blir_iris_kandidat(monkeypatch):
    """Planen avsnitt 4 rad 1: registret ger Svea Elresurser AB med
    info@sveahus.se och telefon men ingen hemsida; sveahus.se fälls på namnet.
    Efterkontrollen före placeringen hittar elresurser.se och adressen på
    kontaktsidan, och bolaget blir Iris-kandidat i stället för ringbolag."""
    from app.leads.sources import merinfo as m

    _korningens_nat(monkeypatch, fall("svea_elresurser"))
    listspar: list[dict] = []
    ut = await m._komplettera([_svea_kandidat()], 1, lage="iris", puls=None, listspar=listspar)

    assert listspar == []
    [kandidat] = ut
    assert (kandidat["website"], kandidat["contact_email"]) == ("https://elresurser.se", "info@sveahus.se")
    assert kandidat["kontaktspar"]["nar"] == "fore_placering"
    assert kandidat["kontaktspar"]["utfall"] == "mejl"


async def test_utan_efterkontrollen_blir_svea_ringbolag_som_forut(monkeypatch):
    from app.leads.sources import merinfo as m

    nat = _korningens_nat(monkeypatch, fall("svea_elresurser"))
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "")
    listspar: list[dict] = []
    ut = await m._komplettera([_svea_kandidat()], 1, lage="iris", puls=None, listspar=listspar)
    assert ut == [] and [r["spar"] for r in listspar] == ["ring"]
    assert "kontaktspar" not in listspar[0]
    assert nat.anrop["head"] == []


async def test_ringraden_och_ej_kvalificerade_bar_sparet_till_lagringen(monkeypatch):
    from app.api.leads import _spara_listspar
    from app.leads.sources import merinfo as m
    from app.storage.memory import MemoryStorage

    _korningens_nat(monkeypatch, fall("ingenting"), webbplats=None)
    listspar: list[dict] = []
    kandidater = [
        _svea_kandidat(company_name="Hagens Åkeri AB", orgnr="559900-1919", _epost=None),
        _svea_kandidat(company_name="Byns Städ AB", orgnr="559900-2020", _epost=None, vd_namn=None),
    ]
    ut = await m._komplettera(kandidater, 2, lage="iris", puls=None, listspar=listspar)
    assert ut == []
    assert [r["spar"] for r in listspar] == ["ring", "ej_kvalificerad"]
    assert all(r["kontaktspar"]["utfall"] == "ingen_sajt" for r in listspar)

    tenant = "00000000-0000-4000-a000-0000000f0e02"
    lager = MemoryStorage()
    k = {"listspar": listspar, "is_test": False}
    await _spara_listspar(lager, tenant, k)
    [p] = await lager.list_prospects(tenant)
    assert p["origin"] == "ring" and p["kontaktspar"]["nar"] == "fore_placering"
    [item] = await lager.list_lead_list_items(tenant, k["listspar_lista"])
    assert item["kontaktspar"]["utfall"] == "ingen_sajt"


async def test_avvecklat_bolag_kastas_fore_placeringen(monkeypatch):
    from app.leads.sources import merinfo as m

    f = fall("avvecklat")
    _korningens_nat(monkeypatch, f, webbplats=None)
    listspar: list[dict] = []
    kandidat = _svea_kandidat(**{k: v for k, v in f["kandidat"].items()}, _epost=None)
    ut = await m._komplettera([kandidat], 1, lage="iris", puls=None, listspar=listspar)
    assert ut == [] and listspar == []


# -- Svepet efter körningen (steg 5) --------------------------------------------------


async def _korning_med_listspar(storage, jobs, tid: str, listspar: list[dict]) -> tuple[str, dict]:
    from types import SimpleNamespace

    from app.api.leads import _spara_korning, _spara_listspar

    state = SimpleNamespace(storage=storage, jobs=jobs)
    batch = await jobs.create(tenant_id=tid, status="processing")
    k = {"listspar": listspar, "is_test": False, "jobs": [], "klar": True}
    await _spara_listspar(storage, tid, k)
    await jobs.complete(batch, {"fase": "research", "jobs": [], "count": 0, "korning": k})
    await _spara_korning(state, tid, batch, k)
    return batch, k


async def test_svepet_efter_korningen_skriver_sparet_och_forloppet(monkeypatch):
    from types import SimpleNamespace

    from app.api.leads import _utan_kandidater
    from app.jobs.store import MemoryJobStore
    from app.leads.sources import merinfo as m
    from app.storage.memory import MemoryStorage

    storage, jobs = MemoryStorage(), MemoryJobStore()
    tenant = await storage.create_tenant(slug="ek-svep", name="Svep AB")
    tid = tenant["id"]
    # Rader utan spår: körningen gick innan efterkontrollen fanns, eller den var av.
    listspar = [
        m.ringrad(_svea_kandidat(), None),
        m._listrad(_svea_kandidat(company_name="Byns Städ AB", orgnr="559900-2020", _epost=None), "Ingen namngiven VD"),
    ]
    batch, _k = await _korning_med_listspar(storage, jobs, tid, listspar)
    monkeypatch.setattr(efterkontroll, "standardnat", PahittatNat(fall("svea_elresurser")))

    forlopp = await efterkontroll.svep_efter_korning(SimpleNamespace(storage=storage, jobs=jobs), tid, batch)

    assert forlopp["status"] == "klar" and (forlopp["totalt"], forlopp["klara"]) == (2, 2)
    assert forlopp["hittade"]["mejl"] == 1
    rad = await storage.get_leads_korning(tid, batch)
    sparat = _utan_kandidater(rad)["korning"]["efterkontroll"]
    assert sparat["status"] == "klar" and sparat["klar_at"]
    # Regel 24: bolaget blir inget lead av sig självt; raden står kvar med fynden.
    [p] = await storage.list_prospects(tid)
    assert p["origin"] == "ring"
    assert (p["website"], p["contact_email"]) == ("https://elresurser.se", "info@sveahus.se")
    assert p["kontaktspar"]["nar"] == "efter_korning"
    [item] = await storage.list_lead_list_items(tid, _k["listspar_lista"])
    assert item["kontaktspar"]["utfall"] == "ingen_sajt"
    # Registrets nummer utan VD skrivs aldrig på ej kvalificerade-raden (regel 5, 15).
    assert item["contact_phone"] is None


async def test_svepet_tar_inte_rader_som_redan_kontrollerats(monkeypatch):
    from types import SimpleNamespace

    from app.jobs.store import MemoryJobStore
    from app.leads.sources import merinfo as m
    from app.storage.memory import MemoryStorage

    storage, jobs = MemoryStorage(), MemoryJobStore()
    tid = (await storage.create_tenant(slug="ek-svep2", name="Svep2 AB"))["id"]
    hel = {"v": 1, "nar": "fore_placering", "utfall": "ingen_sajt", "steg": [], "stangt": [],
           "kostnad": {"sokningar": 1, "js_sidor": 0}, "ofullstandig": False}
    ofullstandig = {**hel, "stangt": [{"steg": "sokning", "skal": "tak"}], "ofullstandig": True, "omprova": True}
    # Betalt avstängt i inställningarna: ofullständig, men ett nytt försök ger
    # samma svar och tas inte (granskningen 2026-12-05, standardlägena).
    avstangt = {**hel, "stangt": [{"steg": "sokning", "skal": "avstangt"}], "ofullstandig": True, "omprova": False}
    listspar = [
        m.ringrad(_svea_kandidat(kontaktspar=hel), None),
        m.ringrad(_svea_kandidat(company_name="Hagens Åkeri AB", orgnr="559900-1919", kontaktspar=ofullstandig), None),
        m.ringrad(_svea_kandidat(company_name="Byns Städ AB", orgnr="559900-2020", kontaktspar=avstangt), None),
    ]
    batch, _k = await _korning_med_listspar(storage, jobs, tid, listspar)
    nat = PahittatNat(fall("ingenting"))
    monkeypatch.setattr(efterkontroll, "standardnat", nat)
    forlopp = await efterkontroll.svep_efter_korning(SimpleNamespace(storage=storage, jobs=jobs), tid, batch)
    assert (forlopp["totalt"], forlopp["klara"]) == (1, 1)
    # Räkningen före placeringen görs när rundan slås in (rakna_fore), inte
    # här: test_efterkontroll_granskning::test_kontrollen_fore_placeringen_raknas_nar_rundan_slas_in.


async def test_svepet_startas_en_gang_per_korning(monkeypatch):
    import asyncio

    startade: list[str] = []

    async def svep(app_state, tenant_id, batch_id):
        startade.append(batch_id)

    monkeypatch.setattr(efterkontroll, "svep_efter_korning", svep)
    k = {"listspar": [{"company_name": "Ett AB", "spar": "ring"}]}
    efterkontroll.starta_efter_korning(None, "t", k, "b1")
    efterkontroll.starta_efter_korning(None, "t", k, "b1")
    await asyncio.sleep(0)
    assert startade == ["b1"] and k["efterkontroll_startad"] is True
    # Ingen rad att kontrollera, eller efterkontrollen av: inget svep.
    efterkontroll.starta_efter_korning(None, "t", {"listspar": [{"spar": "prova_om"}]}, "b2")
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "")
    efterkontroll.starta_efter_korning(None, "t", {"listspar": [{"spar": "ring"}]}, "b3")
    await asyncio.sleep(0)
    assert startade == ["b1"]


def test_budgeten_delas_av_korningens_rundor():
    import contextvars

    from app.leads import sidhamtning

    budget = efterkontroll.budget_for_korning("b1")
    assert efterkontroll.budget_for_korning("b1") is budget
    assert (budget.sokningar, budget.js_sidor) == (20, 30)

    def i_rundan() -> None:
        # Som api/leads._kor_sokrunda: rundans kontext bär körningens budget.
        kontext = sidhamtning.starta(None, "t")
        kontext.efterkontroll_budget = budget
        assert efterkontroll.korningsbudget() is budget

    # En egen kontext: rundans sidhämtningskontext får inte läcka till nästa test.
    contextvars.copy_context().run(i_rundan)
    assert sidhamtning.aktuell() is None


# -- Det dagliga svepet (steg 6) ------------------------------------------------------


async def _kund_med_ringrader(storage, slug: str, namn: list[str]) -> str:
    tid = (await storage.create_tenant(slug=slug, name=slug))["id"]
    for i, n in enumerate(namn):
        await storage.create_prospect(
            tid, company_name=n, origin="ring",
            profil={"orgnr": f"559900-30{i:02d}", "ort": "Sundsvall", "contact_phone": "060-12 34 56"},
        )
    return tid


async def test_dagliga_svepet_haller_dagstaket_per_kund(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from app.storage.memory import MemoryStorage

    monkeypatch.setenv("EFTERKONTROLL_DAGSTAK", "2")
    storage = MemoryStorage()
    a = await _kund_med_ringrader(storage, "ek-a", ["Ett AB", "Två AB", "Tre AB"])
    b = await _kund_med_ringrader(storage, "ek-b", ["Fyra AB"])
    nat = PahittatNat(fall("ingenting"))
    # Verklig tid: lagringen stämplar efterkontroll_at med sin egen klocka.
    nu = datetime.now(timezone.utc)

    resultat = await efterkontroll.dagligt_svep(SimpleNamespace(storage=storage), nu=nu, nat=nat)
    assert resultat[a]["klara"] == 2 and resultat[b]["klara"] == 1
    # Samma dygn: ingenting till, inte ens efter en omstart (dagstaket i databasen).
    assert await efterkontroll.dagligt_svep(SimpleNamespace(storage=storage), nu=nu, nat=nat) is None
    efterkontroll._SENAST_DAG[0] = None
    assert await efterkontroll.dagligt_svep(SimpleNamespace(storage=storage), nu=nu, nat=nat) == {}
    # Nästa dygn tas den tredje, aldrig kontrollerade, raden först.
    morgon = await efterkontroll.dagligt_svep(
        SimpleNamespace(storage=storage), nu=nu + timedelta(days=1), nat=nat
    )
    assert morgon[a]["klara"] == 1
    sparen = [p.get("kontaktspar") for p in await storage.list_prospects(a)]
    assert all(s and s["nar"] == "dagligt" for s in sparen)


async def test_dagliga_svepet_kor_inte_i_spegeln_eller_for_pausade_kunder(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tid = await _kund_med_ringrader(storage, "ek-c", ["Ett AB"])
    nat = PahittatNat(fall("ingenting"))
    nu = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)

    async def spegel():
        return {"kalla": "main"}

    monkeypatch.setattr(storage, "spegel_info", spegel)
    assert await efterkontroll.dagligt_svep(SimpleNamespace(storage=storage), nu=nu, nat=nat) is None
    assert nat.anrop["head"] == []

    monkeypatch.undo()
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "1")
    efterkontroll._SENAST_DAG[0] = None
    await storage.set_tenant_status(tid, status="pausad")
    assert await efterkontroll.dagligt_svep(SimpleNamespace(storage=storage), nu=nu, nat=nat) == {}
    assert nat.anrop["head"] == []


async def test_dagliga_svepet_startas_i_egen_uppgift_en_gang(monkeypatch):
    import asyncio

    korda: list[int] = []

    async def svep(app_state, **_k):
        korda.append(1)
        await asyncio.sleep(0)

    monkeypatch.setattr(efterkontroll, "dagligt_svep", svep)
    efterkontroll.starta_dagligt_svep(None)
    efterkontroll.starta_dagligt_svep(None)  # pågår redan
    await asyncio.sleep(0.01)
    assert korda == [1]
    monkeypatch.setenv("EFTERKONTROLL_DAGSTAK", "0")
    efterkontroll.starta_dagligt_svep(None)
    await asyncio.sleep(0.01)
    assert korda == [1]


def test_gissningarna():
    gissat = efterkontroll.gissade_adresser("Svea Elresurser AB", ["info@sveahus.se", "x@gmail.com"])
    assert gissat[0] == ("https://sveahus.se", efterkontroll.DOMAN)
    assert ("https://sveaelresurser.se", efterkontroll.DOMAN) in gissat
    assert ("https://elresurser.se", efterkontroll.NAMN) in gissat
    # .com, .nu och bindestreck: namnet och orten (granskningen 2026-12-05).
    assert ("https://elresurser.com", efterkontroll.NAMN_ORT) in gissat
    assert ("https://sveaelresurser.nu", efterkontroll.NAMN_ORT) in gissat
    assert ("https://svea-elresurser.se", efterkontroll.NAMN_ORT) in gissat
    assert not any("gmail" in u for u, _ in gissat)
    assert len(efterkontroll.gissade_adresser("Stora Norrlands Bygg och Fastighetsförvaltning AB", [])) <= 15
    assert efterkontroll.namnled("AB Ståltornet") == ["staltornet"]


def test_orgnr_pa_sidan():
    assert efterkontroll.orgnr_pa_sidan("Org.nr 559900-0707", "5599000707")
    assert efterkontroll.orgnr_pa_sidan("Orgnr: 5599000707.", "559900-0707")
    assert not efterkontroll.orgnr_pa_sidan("Tel 559900-0708", "559900-0707")
