"""De proaktiva kontrollerna (app/jobs/proaktiva.py, planen 2026-12-13 uppgift 2.8).

Det som under veckan stod i systemet innan någon sa till: godkända mejl vars tid passerat
med mer än en timme, köade mejl som står med samma spärrskäl, sista utskick äldre än
senaste release medan kön växer, en autopilot som är vald men inte har kört, en tjänst
som står som kraschad, och antalet använda konton mot Googles tak. Över alla kunder och
Snajp. Varje träff blir ett systemärende som går genom sorteringen (2.4).

Planens två prov: samma fel två rundor i rad ger ett ärende, inte två. En träff som är
miljö eller kundens åtgärd når aldrig den kodande agenten.

Minneslagringen och påhittade motparter: inget talar med Railway, Google eller en modell.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.config import Settings
from app.granskare import miljolage
from app.jobs import proaktiva as p
from app.leads import stoppat_utskick
from app.storage.memory import MemoryStorage

ROT = Path(__file__).resolve().parents[3]
NU = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)  # en tisdag, 11:00 i Stockholm
RELEASE = NU - timedelta(days=2)
PA = SimpleNamespace(proaktiva_pa=True, granskare_pa=True, proaktiva_sekunder=3600,
                     ka_railway_projekt="", ka_railway_nyckel="")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def rent(monkeypatch):
    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)
    monkeypatch.delenv("LEADS_AUTOPILOT", raising=False)
    p.nollstall()
    yield
    p.nollstall()


def tid(nr: int) -> str:
    return f"00000000-0000-4000-8000-0000000005{nr:02d}"


def kund(s: MemoryStorage, nr: int, slug: str | None = None) -> str:
    t = tid(nr)
    s.tenants[t] = {"id": t, "slug": slug or f"provkund-{nr}", "name": f"Provbolag {nr} AB", "active": True}
    return t


def ko(s: MemoryStorage, tenant: str, *, status="queued", planerad=NU, gate=None, behandlad=None,
       trad=None) -> None:
    lista = s.send_queue.setdefault(tenant, [])
    lista.append({"id": f"k{len(lista)}-{tenant[-2:]}", "tenant_id": tenant, "status": status,
                  "scheduled_at": planerad, "created_at": planerad, "behandlad_at": behandlad,
                  "gate_checks": dict(gate or {}), "thread_id": trad})


async def kor(s, settings=PA, nu=NU, release=RELEASE, tjanster=None):
    async def las_tjanster():
        return tjanster

    return await p.kor(s, settings=settings, nu=nu, release=release, las_tjanster=las_tjanster)


async def proaktiva(s) -> list[dict]:
    return [a for a in await s.list_plattformsarenden(limit=200, kalla="system")
            if a["rapportor_user_id"] == p.PROAKTIV_RAPPORTOR]


def kontroll(arenden: list[dict], namn: str) -> list[dict]:
    return [a for a in arenden if (a.get("lage") or {}).get("kontroll") == namn]


# -- Brytaren och registreringen ---------------------------------------------------------


def test_brytaren_ar_av_som_standard():
    s = Settings()
    assert s.proaktiva_pa is False and s.proaktiva_sekunder == 3600


def test_brytaren_lases_som_webben():
    assert Settings(proaktiva_pa="1").proaktiva_pa is True
    assert Settings(proaktiva_pa="ja").proaktiva_pa is False


@pytest.mark.anyio
async def test_med_brytaren_av_startas_inget_jobb():
    state = SimpleNamespace(storage=MemoryStorage())
    assert p.starta_proaktiva(state, Settings()) is None
    assert p.starta_proaktiva(state, SimpleNamespace(**{**vars(PA), "proaktiva_pa": False})) is None
    # Fasens brytare gäller också: utan granskaren inga proaktiva ärenden.
    assert p.starta_proaktiva(state, SimpleNamespace(**{**vars(PA), "granskare_pa": False})) is None
    assert p.starta_proaktiva(state, SimpleNamespace(**{**vars(PA), "proaktiva_sekunder": 0})) is None


@pytest.mark.anyio
async def test_med_bada_brytarna_pa_startas_jobbet():
    state = SimpleNamespace(storage=MemoryStorage())
    uppgift = p.starta_proaktiva(state, PA)
    try:
        assert isinstance(uppgift, asyncio.Task)
        await asyncio.sleep(0)  # uppgiften hinner starta innan den avbryts
    finally:
        uppgift.cancel()
        await asyncio.gather(uppgift, return_exceptions=True)


def test_uppstarten_registrerar_jobbet_bakom_brytaren():
    main = (ROT / "snajp-support" / "app" / "main.py").read_text(encoding="utf-8")
    assert "starta_proaktiva(app.state, settings)" in main
    assert "proaktiva_task" in main.split("uppgifter = [", 1)[1].split("]", 1)[0], "jobbet ska vänta in nedstängningen"


@pytest.mark.anyio
async def test_med_brytaren_av_gor_rundan_ingenting():
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=3), gate={"approved_by": "human"})
    for av in (Settings(), SimpleNamespace(**{**vars(PA), "proaktiva_pa": False}),
               SimpleNamespace(**{**vars(PA), "granskare_pa": False})):
        assert await kor(s, settings=av, tjanster={"api": "CRASHED"}) == []
    assert await proaktiva(s) == []


# -- 1. Godkända mejl vars tid passerat med mer än en timme ------------------------------


@pytest.mark.anyio
async def test_godkanda_mejl_mer_an_en_timme_sena_ger_ett_arende():
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate={"approved_by": "human"})
    ko(s, t, planerad=NU - timedelta(hours=5), gate={"approved_by": "human"})
    await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["kalla"] == "system" and a["kund_tenant_slug"] == "provkund-1"
    assert a["lage"]["forsenade"] == 2
    assert "miljo" in a["lage"]["spar"] and a["lage"]["manniska"] is True


@pytest.mark.anyio
async def test_godkanda_mejl_inom_timmen_och_ogodkanda_ger_inget():
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(minutes=50), gate={"approved_by": "human"})
    ko(s, t, planerad=NU - timedelta(hours=3), gate={})  # inte godkänt av en människa
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.parametrize("nu", [
    datetime(2026, 12, 15, 19, 0, tzinfo=timezone.utc),  # tisdag 20:00, fönstret stängt
    datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),  # lördag 11:00
    datetime(2026, 12, 15, 7, 30, tzinfo=timezone.utc),  # tisdag 08:30, fönstret öppet en halvtimme
])
@pytest.mark.anyio
async def test_godkanda_mejl_som_vantar_pa_sandfonstret_ar_inget_fel(nu):
    """Ett mejl som godkänts efter stängning står i kön med flit till nästa fönster."""
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=nu - timedelta(hours=3), gate={"approved_by": "human"})
    await kor(s, nu=nu)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_utskick_som_vantar_pa_sandfonstret_star_inte():
    """Autopilotens utkast fyller kön före klockan åtta: kön växer, men inget får gå än."""
    s = MemoryStorage()
    t = kund(s, 1)
    morgon = datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)  # tisdag 06:00
    ko(s, t, status="sent", planerad=morgon - timedelta(days=3), behandlad=morgon - timedelta(days=3))
    ko(s, t, planerad=morgon + timedelta(hours=3))
    await kor(s, nu=morgon, release=morgon - timedelta(hours=10))
    ko(s, t, planerad=morgon + timedelta(hours=3))
    await kor(s, nu=morgon + timedelta(hours=1), release=morgon - timedelta(hours=10))
    assert kontroll(await proaktiva(s), "utskick_star") == []


@pytest.mark.anyio
async def test_snajp_kontrolleras_som_en_kund_bland_andra():
    """Gäller en kund gäller alla, även Snajp (krav 6, Ä7)."""
    s = MemoryStorage()
    t = kund(s, 1, slug="snajp")
    ko(s, t, planerad=NU - timedelta(hours=2), gate={"approved_by": "human"})
    await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["kund_tenant_slug"] == "snajp"


# -- Samma fel två rundor i rad ger ett ärende, inte två ---------------------------------


@pytest.mark.anyio
async def test_samma_fel_tva_rundor_i_rad_ger_ett_arende_inte_tva():
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate={"approved_by": "human"})
    await kor(s, tjanster={"web": "CRASHED"})
    await kor(s, tjanster={"web": "CRASHED"})
    await kor(s, nu=NU + timedelta(hours=1), tjanster={"web": "CRASHED"})
    arenden = await proaktiva(s)
    assert len(kontroll(arenden, "godkanda_sena")) == 1
    assert len(kontroll(arenden, "tjanst_kraschad")) == 1
    assert len(arenden) == 2


@pytest.mark.anyio
async def test_ett_fel_som_star_kvar_ett_nytt_dygn_far_en_handelse_inte_ett_nytt_arende():
    s = MemoryStorage()
    await kor(s, tjanster={"web": "CRASHED"})
    await kor(s, nu=NU + timedelta(hours=2), tjanster={"web": "CRASHED"})
    await kor(s, nu=NU + timedelta(days=1), tjanster={"web": "CRASHED"})
    await kor(s, nu=NU + timedelta(days=1, hours=1), tjanster={"web": "CRASHED"})
    [a] = await proaktiva(s)
    hel = await s.hamta_plattformsarende(a["id"])
    igen = [h for h in hel["handelser"] if h["typ"] == p.HANDELSE and "igen" in (h["meddelande"] or "")]
    assert len(igen) == 1
    assert all(h["synlig_for_kund"] is False for h in hel["handelser"])


@pytest.mark.anyio
async def test_ett_stangt_arende_ger_ett_nytt_nasta_gang_felet_syns():
    s = MemoryStorage()
    await kor(s, tjanster={"web": "CRASHED"})
    [a] = await proaktiva(s)
    await s.andra_plattformsarende(a["id"], status="stangd", handelse={"typ": "status", "aktor": "admin"})
    await kor(s, nu=NU + timedelta(hours=1), tjanster={"web": "CRASHED"})
    assert len([x for x in await proaktiva(s) if x["status"] != "stangd"]) == 1


# -- 2. Köade mejl som står med samma spärrskäl ------------------------------------------


POLICY = {"send_guard_regel": "2_avregistrering", "send_guard_orsak": "policylank"}


@pytest.mark.anyio
async def test_samma_sparrskal_hos_tva_kunder_ger_ett_arende_i_sparet_data():
    """Ä4: en spärr som infördes efter starten och inte fylldes i bakåt."""
    s = MemoryStorage()
    for nr in (1, 2):
        ko(s, kund(s, nr), gate=POLICY)
    await kor(s)
    await kor(s)
    [a] = kontroll(await proaktiva(s), "samma_sparr")
    assert a["lage"]["ko_sparrar"] == ["policylank"] and a["lage"]["delas_av"] == 2
    assert a["lage"]["sparr_utan_ifyllnad"] is True
    assert {"kundens_atgard", "data"} <= set(a["lage"]["spar"]) and a["lage"]["skal"] == "spar_data"
    assert a["kund_tenant_slug"] == p.PROAKTIVA_SLUG
    text = json.dumps(a, default=str)
    assert "Provbolag" not in text and "provkund-" not in text


@pytest.mark.anyio
async def test_en_kund_med_ett_sparrskal_ligger_kvar_i_det_stoppade_utskickets_arende():
    s = MemoryStorage()
    ko(s, kund(s, 1), gate=POLICY)
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []


@pytest.mark.anyio
async def test_det_stoppade_utskickets_oppna_arenden_raknas_med():
    """Det stoppat_utskick.py redan räknar: ett öppet ärende för kravet hos en annan kund
    räknas som samma spärrskäl, också när den kundens kö är tom just nu."""
    s = MemoryStorage()
    ko(s, kund(s, 1), gate=POLICY)
    kund(s, 2)
    falt = {
        "rapportor_user_id": stoppat_utskick.STOPPRAPPORTOR, "rapportor_namn": stoppat_utskick.STOPPRAPPORTOR_NAMN,
        "kund_workspace_id": "00000000-0000-4000-8000-000000000702", "kund_tenant_slug": "provkund-2",
        "vy": stoppat_utskick.VY, "roll": "system", "sida": "/dashboard/installningar/foretaget",
        "gjorde": "Utskicken stoppas av kravet policylank.", "hande": "Räknas.", "vantade": "",
    }
    await s.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
    await kor(s)
    [a] = kontroll(await proaktiva(s), "samma_sparr")
    assert a["lage"]["delas_av"] == 2


@pytest.mark.anyio
async def test_testlaget_ar_inget_sparrskal_som_star():
    s = MemoryStorage()
    for nr in (1, 2):
        ko(s, kund(s, nr), gate={"send_guard_regel": "testlage"})
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []


# -- 3. Sista utskick äldre än senaste release medan kön växer ---------------------------


@pytest.mark.anyio
async def test_utskick_som_star_sedan_releasen_medan_kon_vaxer():
    """Ä7: Snajps egna utskick stod stilla i sex dagar efter en release."""
    s = MemoryStorage()
    t = kund(s, 1, slug="snajp")
    ko(s, t, status="sent", planerad=RELEASE - timedelta(days=1), behandlad=RELEASE - timedelta(days=1))
    ko(s, t, planerad=NU + timedelta(hours=5))
    await kor(s)
    assert kontroll(await proaktiva(s), "utskick_star") == []  # en runda: ingen tillväxt än
    ko(s, t, planerad=NU + timedelta(hours=6))
    await kor(s, nu=NU + timedelta(minutes=30))
    [a] = kontroll(await proaktiva(s), "utskick_star")
    assert a["lage"]["utskick_star"] is True and "miljo" in a["lage"]["spar"]


@pytest.mark.anyio
async def test_utskick_efter_releasen_star_inte():
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, status="sent", planerad=RELEASE + timedelta(hours=1), behandlad=RELEASE + timedelta(hours=1))
    ko(s, t, planerad=NU + timedelta(hours=5))
    await kor(s)
    ko(s, t, planerad=NU + timedelta(hours=6))
    await kor(s, nu=NU + timedelta(minutes=30))
    assert kontroll(await proaktiva(s), "utskick_star") == []


# -- 4. En autopilot som är vald men inte har kört ---------------------------------------


@pytest.mark.anyio
async def test_vald_autopilot_som_inte_kor_for_att_miljons_las_ar_av():
    """Ä5: autopiloten var vald men startade aldrig."""
    s = MemoryStorage()
    t = kund(s, 1)
    s.agent_settings[(t, "leads")] = {"automation": {"autopilot": {"pa": True}}}
    await kor(s)
    [a] = kontroll(await proaktiva(s), "autopilot")
    # Miljöns lås (LEADS_AUTOPILOT) är av i provet.
    assert a["lage"]["autopilot"] == "vald" and a["lage"]["autopilot_hinder"] == "avstangd"
    assert a["lage"]["las"] == {"LEADS_AUTOPILOT": "av"} and "miljo" in a["lage"]["spar"]
    assert a["lage"]["manniska"] is True and a["lage"]["kodande_agent"] is False


@pytest.mark.anyio
async def test_autopilot_som_inte_ar_vald_ger_inget():
    s = MemoryStorage()
    kund(s, 1)
    await kor(s)
    assert kontroll(await proaktiva(s), "autopilot") == []


def test_autopilotens_utfall_som_ar_hinder():
    """Helg, före starttimmen, en körning som pågår och uppföljningarna är inga hinder."""
    for utfall in ("av", "helg", "vantar", "startad", "pagar", "uppfoljningar"):
        assert p.autopilotens_hinder(utfall, NU) is None
    for utfall in ("avstangd", "testlage", "dagstak"):
        assert p.autopilotens_hinder(utfall, NU) == utfall
    tidigt = datetime(2026, 12, 15, 5, 30, tzinfo=timezone.utc)  # 06:30 i Stockholm
    assert p.autopilotens_hinder("strax", tidigt) is None
    assert p.autopilotens_hinder("strax", NU) == "strax"


# -- 5. En tjänst som står som kraschad ---------------------------------------------------


@pytest.mark.anyio
async def test_en_kraschad_tjanst_ger_ett_arende_per_tjanst():
    s = MemoryStorage()
    await kor(s, tjanster={"api": "SUCCESS", "web": "CRASHED", "granskare": "CRASHED"})
    arenden = kontroll(await proaktiva(s), "tjanst_kraschad")
    assert sorted(a["lage"]["tjanst"] for a in arenden) == ["granskare", "web"]
    assert all("miljo" in a["lage"]["spar"] and a["lage"]["tjanst_kraschad"] is True for a in arenden)


@pytest.mark.anyio
async def test_tjanster_som_inte_gick_att_lasa_ar_inget_fynd():
    s = MemoryStorage()
    logg = await kor(s, tjanster=None)
    assert kontroll(await proaktiva(s), "tjanst_kraschad") == []
    assert any("kunde inte läsas" in rad and "tjanster" in rad for rad in logg)


@pytest.mark.anyio
async def test_tjanstens_namn_ar_en_kod():
    s = MemoryStorage()
    await kor(s, tjanster={"en tjänst med <text>": "CRASHED"})
    [a] = kontroll(await proaktiva(s), "tjanst_kraschad")
    assert a["lage"]["tjanst"] == "okand"


@pytest.mark.anyio
async def test_railways_lasning_bar_bara_miljons_tjanster(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "miljo-1")
    anrop: list[dict] = []

    def svara(request: httpx.Request) -> httpx.Response:
        kropp = json.loads(request.content)
        if "projectToken" in kropp["query"]:
            # Frågan som avgör nyckelns sort: en nyckel för arbetsytan är ingen projektnyckel.
            return httpx.Response(200, json={"errors": [{"message": "Not Authorized"}], "data": None})
        anrop.append({"rubrik": request.headers.get("Authorization"), "kropp": kropp,
                      "ua": request.headers.get("User-Agent")})
        instans = lambda miljo, status: {"node": {"environmentId": miljo, "latestDeployment": {"status": status}}}  # noqa: E731
        return httpx.Response(200, json={"data": {"project": {"services": {"edges": [
            {"node": {"name": "api", "serviceInstances": {"edges": [instans("miljo-1", "SUCCESS"),
                                                                    instans("miljo-2", "CRASHED")]}}},
            {"node": {"name": "web", "serviceInstances": {"edges": [instans("miljo-1", "CRASHED")]}}},
        ]}}}})

    settings = SimpleNamespace(ka_railway_projekt="projekt-1", ka_railway_nyckel="nyckel-1")
    tjanster = await p.las_tjanster_hos_railway(settings, transport=httpx.MockTransport(svara))
    assert tjanster == {"api": "SUCCESS", "web": "CRASHED"}
    [a] = anrop
    assert a["rubrik"] == "Bearer nyckel-1" and a["kropp"]["variables"] == {"p": "projekt-1"}
    # Cloudflare framför Railway nekar en klients förvalda User-Agent (scripts/railway.py).
    assert a["ua"] == "snajp-railway-client/1.0"
    assert a["kropp"]["query"].lstrip().startswith("query")  # bara en läsning


@pytest.mark.anyio
async def test_utan_nyckel_eller_miljo_lases_inga_tjanster(monkeypatch):
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    assert await p.las_tjanster_hos_railway(SimpleNamespace(ka_railway_projekt="p", ka_railway_nyckel="n")) is None
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "miljo-1")
    assert await p.las_tjanster_hos_railway(SimpleNamespace(ka_railway_projekt="", ka_railway_nyckel="")) is None


# -- 6. Antalet använda konton mot Googles tak -------------------------------------------


async def _google_konton(s: MemoryStorage, antal: int, monkeypatch) -> None:
    from app.email_pipeline import inkorg_oauth

    for nr in range(antal):
        t = kund(s, nr % 40 + 1)
        await s.upsert_mailbox(t, provider="gmail", address=f"konto{nr}@exempel.se", secret_enc="x")
    monkeypatch.setattr(inkorg_oauth, "leverantor_for", lambda rad: "google")


@pytest.mark.anyio
async def test_googles_tak_bevakas_innan_det_nas(monkeypatch):
    s = MemoryStorage()
    await _google_konton(s, p.GOOGLE_VARNING, monkeypatch)
    await kor(s)
    [a] = kontroll(await proaktiva(s), "google_tak")
    assert a["lage"]["google_konton"] == p.GOOGLE_VARNING and a["lage"]["google_tak"] == p.GOOGLE_TAK == 100
    assert "miljo" in a["lage"]["spar"]
    assert "konto0@" not in json.dumps(a, default=str)


@pytest.mark.anyio
async def test_under_varningen_ger_googles_tak_inget(monkeypatch):
    s = MemoryStorage()
    await _google_konton(s, p.GOOGLE_VARNING - 1, monkeypatch)
    await kor(s)
    assert kontroll(await proaktiva(s), "google_tak") == []


# -- En träff som är miljö eller kundens åtgärd når aldrig den kodande agenten ----------


@pytest.mark.anyio
async def test_en_traff_som_ar_miljo_eller_kundens_atgard_nar_aldrig_den_kodande_agenten():
    from .test_spar_dirigent import PA as DIRIGENT_PA, Prov

    prov = Prov()
    s = prov.s
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate={"approved_by": "human"})
    for nr in (2, 3):
        ko(s, kund(s, nr), gate=POLICY)
    await kor(s, tjanster={"web": "CRASHED"})
    arenden = await proaktiva(s)
    assert {a["lage"]["kontroll"] for a in arenden} >= {"godkanda_sena", "samma_sparr", "tjanst_kraschad"}
    for a in arenden:
        assert a["lage"]["kodande_agent"] is False
        assert set(a["lage"]["spar"]) & {"miljo", "kundens_atgard"}
        assert "rattning" not in a["lage"]["spar"]

    # Dirigenten med granskaren på tar aldrig ett systemärende.
    await prov.kor(settings=DIRIGENT_PA)
    await prov.kor(settings=DIRIGENT_PA)
    assert prov.kodningar() == []
    assert await s.list_ka_varv(arende_ids=[a["id"] for a in arenden]) == []


@pytest.mark.parametrize("kategori", ["miljo", "kundens_atgard"])
def test_sorteringen_lamnar_aldrig_kontrollens_traff_till_den_kodande_agenten(kategori):
    for lage in ({}, {"utskick_star": True}, {"ko_sparrar": ["policylank"]}, {"delas_av": 3},
                 {"las": {"LEADS_AUTOPILOT": "av"}}, {"tjanst_kraschad": True}):
        traff = p.Traff(kontroll="godkanda_sena", nyckel="", kategori=kategori, lage=lage,
                        tenant_id=None, slug=None, sida="/dashboard/leads")
        assert p.sortera(traff).kodande_agent is False


# -- Läsningar som faller, och spegeln ----------------------------------------------------


@pytest.mark.anyio
async def test_en_kund_som_inte_gar_att_lasa_faller_inte_rundan(monkeypatch):
    s = MemoryStorage()
    t1, t2 = kund(s, 1), kund(s, 2)
    ko(s, t2, planerad=NU - timedelta(hours=2), gate={"approved_by": "human"})
    original = s.list_due_send_queue

    async def faller(tenant_id, nu):
        if tenant_id == t1:
            raise RuntimeError("läsningen föll")
        return await original(tenant_id, nu)

    monkeypatch.setattr(s, "list_due_send_queue", faller)
    logg = await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["kund_tenant_slug"] == "provkund-2"
    assert any("kunde inte läsas: godkända mejl (provkund-1)" in rad for rad in logg)


@pytest.mark.anyio
async def test_i_en_spegel_lases_inte_kundernas_utskick(monkeypatch):
    """Spegelns kö och lås är inte kundens: läget läses i den miljö kunden använder (2.5)."""
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate={"approved_by": "human"})

    async def spegel():
        return {"spegel": True}

    monkeypatch.setattr(s, "spegel_info", spegel)
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


# -- K7: kontrollernas rester ------------------------------------------------------------
# 1. Kontroll 2 räknar bara köade mejl vars krav fortfarande är ouppfyllt.
# 2. Ett fel som gäller hela miljön ger ett ärende med antalet kunder, inte ett per kund.
# 3. Kontroll 1 slår inte till när mejlen väntar med flit: takten, dagstaket, kallmejlens fönster.


GODKANT = {"approved_by": "human"}


def skickat(s: MemoryStorage, tenant: str, nar: datetime, antal: int = 1) -> None:
    """Utgående mejl som gått ut (det `count_sent_outreach` räknar)."""
    lista = s.outreach_messages.setdefault(tenant, [])
    for _ in range(antal):
        lista.append({"id": f"m{len(lista)}-{tenant[-2:]}", "direction": "outbound", "sent_at": nar})


@pytest.mark.anyio
async def test_stoppade_utkast_som_vantar_pa_en_manniska_ar_inget_sparrskal_som_star():
    """Ett stoppat utkast (status blocked) väntar på en människas nya ja, inte på kravet."""
    s = MemoryStorage()
    for nr in (1, 2):
        ko(s, kund(s, nr), status="blocked", gate=POLICY)
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []


@pytest.mark.anyio
async def test_ett_krav_som_kunden_redan_uppfyllt_raknas_inte():
    """Köpostens spärrskäl är från förra försöket: har kunden fyllt i länken sedan dess
    står inget krav kvar, och posten går ut nästa gång."""
    s = MemoryStorage()
    for nr in (1, 2):
        t = kund(s, nr)
        s.tenants[t]["policy_url"] = f"https://provbolag{nr}.exempel.se/integritet"
        ko(s, t, gate=POLICY)
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []


@pytest.mark.anyio
async def test_samma_ouppfyllda_krav_hos_tva_kunder_men_ett_uppfyllt_ger_inget():
    s = MemoryStorage()
    t1, t2 = kund(s, 1), kund(s, 2)
    s.tenants[t1]["policy_url"] = "https://provbolag1.exempel.se/integritet"
    ko(s, t1, gate=POLICY)
    ko(s, t2, gate=POLICY)
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []


@pytest.mark.anyio
async def test_det_stoppade_utskickets_arende_for_ett_uppfyllt_krav_raknas_inte():
    s = MemoryStorage()
    ko(s, kund(s, 1), gate=POLICY)
    t2 = kund(s, 2)
    s.tenants[t2]["policy_url"] = "https://provbolag2.exempel.se/integritet"
    falt = {
        "rapportor_user_id": stoppat_utskick.STOPPRAPPORTOR, "rapportor_namn": stoppat_utskick.STOPPRAPPORTOR_NAMN,
        "kund_workspace_id": "00000000-0000-4000-8000-000000000702", "kund_tenant_slug": "provkund-2",
        "vy": stoppat_utskick.VY, "roll": "system", "sida": "/dashboard/installningar/foretaget",
        "gjorde": "Utskicken stoppas av kravet policylank.", "hande": "Räknas.", "vantade": "",
    }
    await s.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []


@pytest.mark.anyio
async def test_autopiloten_avstangd_i_miljon_ger_ett_arende_med_antalet_kunder():
    s = MemoryStorage()
    for nr in (1, 2, 3):
        t = kund(s, nr)
        s.agent_settings[(t, "leads")] = {"automation": {"autopilot": {"pa": True}}}
    await kor(s)
    await kor(s, nu=NU + timedelta(hours=1))
    [a] = kontroll(await proaktiva(s), "autopilot")
    assert a["lage"]["autopilot_hinder"] == "avstangd" and a["lage"]["delas_av"] == 3
    assert a["kund_tenant_slug"] == p.PROAKTIVA_SLUG and a["kund_workspace_id"] == p.PROAKTIVA_ARBETSYTA
    assert "miljo" in a["lage"]["spar"] and a["lage"]["kodande_agent"] is False
    assert "provkund-" not in json.dumps(a, default=str)


@pytest.mark.anyio
async def test_autopilotens_testlage_ar_fortfarande_kundens_eget(monkeypatch):
    """Kundens åtgärd gäller kunden: testläget hos två kunder blir inte ett miljöärende."""
    from app.leads import autopilot

    s = MemoryStorage()
    egna = {kund(s, nr) for nr in (1, 2)}

    async def lage(storage, tenant_id, *, nu=None, slug=None):
        return {"pa": True, "utfall": "testlage"} if tenant_id in egna else {"pa": False, "utfall": "av"}

    monkeypatch.setattr(autopilot, "lage", lage)
    await kor(s)
    arenden = kontroll(await proaktiva(s), "autopilot")
    assert sorted(a["kund_tenant_slug"] for a in arenden) == ["provkund-1", "provkund-2"]
    assert all("kundens_atgard" in a["lage"]["spar"] or a["lage"]["autopilot_hinder"] == "testlage" for a in arenden)


@pytest.mark.anyio
async def test_utskicken_som_star_for_flera_kunder_ger_ett_arende_med_antalet_kunder():
    s = MemoryStorage()
    kunder = [kund(s, nr) for nr in (1, 2)]
    for t in kunder:
        ko(s, t, status="sent", planerad=RELEASE - timedelta(days=1), behandlad=RELEASE - timedelta(days=1))
        ko(s, t, planerad=NU + timedelta(hours=5))
    await kor(s)
    for t in kunder:
        ko(s, t, planerad=NU + timedelta(hours=6))
    await kor(s, nu=NU + timedelta(minutes=30))
    [a] = kontroll(await proaktiva(s), "utskick_star")
    assert a["lage"]["delas_av"] == 2 and a["lage"]["utskick_star"] is True
    assert a["kund_tenant_slug"] == p.PROAKTIVA_SLUG and "miljo" in a["lage"]["spar"]


@pytest.mark.anyio
async def test_godkanda_mejl_som_star_hos_flera_kunder_ger_ett_arende_med_antalet_kunder():
    s = MemoryStorage()
    for nr in (1, 2, 3):
        ko(s, kund(s, nr), planerad=NU - timedelta(hours=2), gate=GODKANT)
    await kor(s)
    await kor(s, nu=NU + timedelta(minutes=30))
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["lage"]["delas_av"] == 3 and a["lage"]["forsenade"] == 3
    assert a["kund_tenant_slug"] == p.PROAKTIVA_SLUG


@pytest.mark.anyio
async def test_en_kraschad_tjanst_bar_antalet_kunder():
    s = MemoryStorage()
    for nr in (1, 2, 3, 4):
        kund(s, nr)
    await kor(s, tjanster={"web": "CRASHED"})
    [a] = kontroll(await proaktiva(s), "tjanst_kraschad")
    # Alla kunder i miljön, också de minneslagret har från början.
    assert a["lage"]["delas_av"] == len(await s.list_tenants()) >= 4 and a["kund_tenant_slug"] == p.PROAKTIVA_SLUG


@pytest.mark.anyio
async def test_godkanda_mejl_som_vantar_pa_takten_ar_inget_fel():
    """Kön rör sig: kunden har skickat inom timmen, och resten går ett i taget."""
    s = MemoryStorage()
    t = kund(s, 1)
    for _ in range(5):
        ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    skickat(s, t, NU - timedelta(minutes=2))
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_godkanda_mejl_som_vantar_pa_dagstaket_ar_inget_fel():
    """Kunden har nått dagens tak (regel 5c): resten går i morgon, med flit."""
    from app.leads import send_guard

    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    skickat(s, t, NU - timedelta(hours=2, minutes=30), antal=send_guard.UPPVARMNING_TAK_PER_DAG)
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_godkanda_mejl_som_vantar_pa_snajpadressernas_dagstak_ar_inget_fel(monkeypatch):
    from app.leads import scheduler, send_guard

    async def taket(storage, tenant_id, trad_id=None, *, now=None, reservera=False):
        return send_guard.GuardBeslut(send_guard.KOLA_OM, "snajpadress_dagstak", scheduler.SNAJPADRESS_TAK_SKAL), None

    monkeypatch.setattr(scheduler, "avsandarens_sparr", taket)
    s = MemoryStorage()
    ko(s, kund(s, 1), planerad=NU - timedelta(hours=2), gate=GODKANT)
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


SEN_EFTERMIDDAG = datetime(2026, 12, 15, 15, 30, tzinfo=timezone.utc)  # tisdag 16:30 i Stockholm


@pytest.mark.anyio
async def test_kallmejl_efter_klockan_16_vantar_pa_kallmejlens_fonster():
    """Kallmejlen stänger 16, svaren i en tråd där leadet svarat går till 17."""
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=SEN_EFTERMIDDAG - timedelta(hours=3), gate=GODKANT)
    await kor(s, nu=SEN_EFTERMIDDAG)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_ett_svar_i_en_trad_efter_klockan_16_som_star_ar_ett_fel():
    s = MemoryStorage()
    t = kund(s, 1)
    s.outreach_threads.setdefault(t, {})["trad-1"] = {"id": "trad-1",
                                                      "last_inbound_at": SEN_EFTERMIDDAG - timedelta(days=1)}
    ko(s, t, planerad=SEN_EFTERMIDDAG - timedelta(hours=3), gate=GODKANT)
    ko(s, t, planerad=SEN_EFTERMIDDAG - timedelta(hours=3), gate=GODKANT, trad="trad-1")
    await kor(s, nu=SEN_EFTERMIDDAG)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["lage"]["forsenade"] == 1


@pytest.mark.anyio
async def test_godkanda_mejl_som_star_trots_att_inget_haller_dem_ar_fortfarande_ett_fel():
    """Inget skickat på en timme, under taket och i kallmejlens fönster: kön står."""
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    skickat(s, t, NU - timedelta(hours=3))
    await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["lage"]["forsenade"] == 1


@pytest.mark.anyio
async def test_utanfor_fonstret_lases_inte_de_forfallna_posterna(monkeypatch):
    """Posterna kommer hela ur kön: utanför sändfönstret väntar de med flit och läses inte."""
    s = MemoryStorage()
    ko(s, kund(s, 1), planerad=NU - timedelta(hours=2), gate=GODKANT)
    lasta: list[str] = []
    original = s.list_due_send_queue

    async def raknad(tenant_id, nu):
        lasta.append(tenant_id)
        return await original(tenant_id, nu)

    monkeypatch.setattr(s, "list_due_send_queue", raknad)
    await kor(s, nu=SEN_EFTERMIDDAG + timedelta(hours=3))  # tisdag 19:30 i Stockholm
    assert lasta == [] and kontroll(await proaktiva(s), "godkanda_sena") == []


# -- K7, dirigentens beslut 2026-12-14 ---------------------------------------------------
# 1. En post som det stoppade utskicket redan anmäler (mejlvalet, avsändaren som saknas,
#    sändarens paus efter sändfel) räknas inte som sen i kontroll 1.
# 2. Ett miljöärende för godkanda_sena och utskick_star kräver två kunder utan eget skäl
#    (leveransstopp, ett öppet ärende om stoppat utskick). Kunder med eget skäl får sitt eget.
# 3. Ett miljöärende pekar ut från kundens öppna ärende för samma fel, och inget stängs.
# 4. Kontroll 2 räknar inte en kund vars enda stoppade post är ett utkast som står blocked.
# 5. Leveransstoppet prövas före takten: att kunden nyss skickat döljer det inte.


MEJLVAL = {**GODKANT, "send_guard_regel": "mejlval"}
AVSANDARE = {**GODKANT, "send_guard_regel": "avsandare", "send_guard_orsak": "saknas"}


def _stopp(monkeypatch, stoppade) -> None:
    """Leveransstopp (regel 5e) hos kunderna i `stoppade`, ingen spärr hos de andra."""
    from app.leads import scheduler, send_guard

    async def historik(storage, tenant_id, *, now):
        return SimpleNamespace(tenant=tenant_id)

    def grind(h):
        if h.tenant in stoppade:
            return send_guard.GuardBeslut(send_guard.KOLA_OM, "5_leveransstopp", "Utskicken är pausade.")
        return None

    monkeypatch.setattr(scheduler, "kundens_historik", historik)
    monkeypatch.setattr(send_guard, "kundens_volymgrind", grind)


async def _stoppets_arende(s: MemoryStorage, slug: str, krav: str = "policylank") -> dict:
    falt = {
        "rapportor_user_id": stoppat_utskick.STOPPRAPPORTOR, "rapportor_namn": stoppat_utskick.STOPPRAPPORTOR_NAMN,
        "kund_workspace_id": "00000000-0000-4000-8000-000000000799", "kund_tenant_slug": slug,
        "vy": stoppat_utskick.VY, "roll": "system", "sida": "/dashboard/installningar/foretaget",
        "gjorde": f"Utskicken stoppas av kravet {krav}.", "hande": "Räknas.", "vantade": "",
    }
    return await s.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)


@pytest.mark.parametrize("gate", [MEJLVAL, AVSANDARE], ids=["mejlval", "avsandare_saknas"])
@pytest.mark.anyio
async def test_en_post_som_det_stoppade_utskicket_anmaler_ar_inte_sen(gate):
    s = MemoryStorage()
    ko(s, kund(s, 1), planerad=NU - timedelta(hours=2), gate=gate)
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_en_post_i_sandarens_paus_ar_inte_sen():
    s = MemoryStorage()
    paus = {**GODKANT, "sandfel_antal": 3, "sandfel_senast": (NU - timedelta(minutes=2)).isoformat()}
    ko(s, kund(s, 1), planerad=NU - timedelta(hours=2), gate=paus)
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_en_post_vars_paus_lopt_ut_for_lange_sedan_ar_sen():
    """Pausen gäller bara medan den pågår, med samma timme som kontrollen ger tiden. En post
    vars paus löpte ut för länge sedan och som ingen prövat om står, och det anmäler inget annat."""
    s = MemoryStorage()
    gammal = {**GODKANT, "sandfel_antal": 3, "sandfel_senast": (NU - timedelta(hours=3)).isoformat()}
    ko(s, kund(s, 1), planerad=NU - timedelta(hours=4), gate=gammal)
    await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["lage"]["forsenade"] == 1


@pytest.mark.anyio
async def test_bara_de_poster_som_inget_anmaler_raknas_som_sena():
    s = MemoryStorage()
    t = kund(s, 1)
    ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    ko(s, t, planerad=NU - timedelta(hours=2), gate=MEJLVAL)
    await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["lage"]["forsenade"] == 1


@pytest.mark.anyio
async def test_leveransstoppet_doljs_inte_av_att_kunden_nyss_skickat(monkeypatch):
    s = MemoryStorage()
    t = kund(s, 1)
    _stopp(monkeypatch, {t})
    ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    skickat(s, t, NU - timedelta(minutes=5))
    await kor(s)
    [a] = kontroll(await proaktiva(s), "godkanda_sena")
    assert a["kund_tenant_slug"] == "provkund-1" and a["lage"]["eget_skal"] == "leveransstopp"


@pytest.mark.anyio
async def test_takten_galler_fortfarande_utan_leveransstopp(monkeypatch):
    s = MemoryStorage()
    t = kund(s, 1)
    _stopp(monkeypatch, set())
    ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    skickat(s, t, NU - timedelta(minutes=5))
    await kor(s)
    assert kontroll(await proaktiva(s), "godkanda_sena") == []


@pytest.mark.anyio
async def test_kunder_med_leveransstopp_far_egna_arenden_inte_ett_miljoarende(monkeypatch):
    s = MemoryStorage()
    kunder = [kund(s, nr) for nr in (1, 2, 3)]
    _stopp(monkeypatch, set(kunder[:2]))
    for t in kunder:
        ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    await kor(s)
    arenden = kontroll(await proaktiva(s), "godkanda_sena")
    assert sorted(a["kund_tenant_slug"] for a in arenden) == ["provkund-1", "provkund-2", "provkund-3"]
    assert sorted(a["lage"].get("eget_skal") or "" for a in arenden) == ["", "leveransstopp", "leveransstopp"]
    assert all("delas_av" not in a["lage"] for a in arenden)


@pytest.mark.anyio
async def test_tva_kunder_utan_eget_skal_ger_miljoarendet_och_kunden_med_skal_sitt_eget():
    s = MemoryStorage()
    kunder = [kund(s, nr) for nr in (1, 2, 3)]
    await _stoppets_arende(s, "provkund-3")
    for t in kunder:
        ko(s, t, planerad=NU - timedelta(hours=2), gate=GODKANT)
    await kor(s)
    arenden = kontroll(await proaktiva(s), "godkanda_sena")
    [miljon] = [a for a in arenden if a["kund_tenant_slug"] == p.PROAKTIVA_SLUG]
    assert miljon["lage"]["delas_av"] == 2 and miljon["lage"]["forsenade"] == 2
    [egen] = [a for a in arenden if a["kund_tenant_slug"] != p.PROAKTIVA_SLUG]
    assert egen["kund_tenant_slug"] == "provkund-3" and egen["lage"]["eget_skal"] == "stoppat_utskick"


@pytest.mark.anyio
async def test_utskicken_som_star_hos_en_kund_med_leveransstopp_ar_kundens_eget(monkeypatch):
    s = MemoryStorage()
    kunder = [kund(s, nr) for nr in (1, 2)]
    _stopp(monkeypatch, {kunder[0]})
    for t in kunder:
        ko(s, t, status="sent", planerad=RELEASE - timedelta(days=1), behandlad=RELEASE - timedelta(days=1))
        ko(s, t, planerad=NU + timedelta(hours=5))
    await kor(s)
    for t in kunder:
        ko(s, t, planerad=NU + timedelta(hours=6))
    await kor(s, nu=NU + timedelta(minutes=30))
    arenden = kontroll(await proaktiva(s), "utskick_star")
    assert sorted(a["kund_tenant_slug"] for a in arenden) == ["provkund-1", "provkund-2"]
    [stoppad] = [a for a in arenden if a["kund_tenant_slug"] == "provkund-1"]
    assert stoppad["lage"]["eget_skal"] == "leveransstopp"


@pytest.mark.anyio
async def test_kundens_oppna_arende_pekar_pa_miljoarendet_och_star_kvar():
    s = MemoryStorage()
    t1 = kund(s, 1)
    ko(s, t1, planerad=NU - timedelta(hours=2), gate=GODKANT)
    await kor(s)
    [eget] = kontroll(await proaktiva(s), "godkanda_sena")
    for nr in (2, 3):
        ko(s, kund(s, nr), planerad=NU - timedelta(hours=2), gate=GODKANT)
    await kor(s, nu=NU + timedelta(minutes=30))
    await kor(s, nu=NU + timedelta(minutes=60))
    arenden = kontroll(await proaktiva(s), "godkanda_sena")
    [miljon] = [a for a in arenden if a["kund_tenant_slug"] == p.PROAKTIVA_SLUG]
    assert miljon["lage"]["delas_av"] == 3
    hel = await s.hamta_plattformsarende(eget["id"])
    assert hel["status"] == eget["status"]  # inget stängs av sig självt
    pekare = [h for h in hel["handelser"] if h["typ"] == p.HANDELSE and miljon["nummer"] in (h["meddelande"] or "")]
    assert len(pekare) == 1 and pekare[0]["synlig_for_kund"] is False
    # Miljöärendet bär inga kunders namn.
    assert "provkund-" not in json.dumps(miljon, default=str)


@pytest.mark.anyio
async def test_en_kund_vars_enda_stoppade_post_ar_ett_blockerat_utkast_raknas_inte():
    s = MemoryStorage()
    ko(s, kund(s, 1), gate=POLICY)
    ko(s, kund(s, 2), status="blocked", gate=POLICY)
    await _stoppets_arende(s, "provkund-2")
    await kor(s)
    assert kontroll(await proaktiva(s), "samma_sparr") == []
