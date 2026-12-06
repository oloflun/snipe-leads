"""P4 steg 1: ett stoppat utskick vars skäl beror på kundens uppgifter når Snajp.

Ett plattformsärende per kund, krav och svenskt dygn (`app/leads/stoppat_utskick.py`).
Fler stopp samma dygn räknar upp det öppna ärendet med en intern händelse.
Ärendet bär kravet och sidan där kunden åtgärdar det, aldrig mottagaren, ämnet,
mejltexten eller leadet. Kunden ser det inte bland sina egna ärenden.

Mot MemoryStorage och en påhittad sändare. Inget riktigt utskick.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.leads import scheduler, stoppat_utskick
from tests.leads.test_mejlval_sparr import _uppsattning
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC

pytestmark = pytest.mark.anyio

WS = "11111111-2222-4333-8444-555555555555"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _med_arbetsyta(monkeypatch, **k):
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch, **k)
    await klient.aclose()
    storage.__dict__.setdefault("_crm_arbetsytor", {})[TENANT] = WS
    return storage, provider, item_id, thread_id


async def _arenden(storage) -> list[dict]:
    return await storage.list_plattformsarenden(rapportor_user_id=stoppat_utskick.STOPPRAPPORTOR)


async def test_ett_stopp_med_krav_blir_ett_arende_utan_mottagare_eller_text(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    meddelande = await storage.get_pending_outreach_message(TENANT, thread_id)

    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert utfall == "requeued" and provider.sent == []
    arenden = await _arenden(storage)
    assert len(arenden) == 1
    arende = await storage.hamta_plattformsarende(arenden[0]["id"])
    assert arende["kund_workspace_id"] == WS and arende["kund_tenant_slug"] == "kund-ab12cd34"
    assert arende["vy"] == stoppat_utskick.VY and arende["kalla"] == "system"
    assert "mejlval" in arende["gjorde"] and arende["sida"] == "/dashboard/installningar/mejl"
    hela = str(arende)
    for hemligt in (trad.get("prospect_email"), meddelande.get("subject"), meddelande.get("body"), thread_id, item_id):
        if hemligt:
            assert str(hemligt) not in hela, hemligt


async def test_samma_kopost_raknar_inte_upp_arendet_varje_varv(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")
    post = {"id": item_id, "thread_id": thread_id}
    for minut in range(5):
        await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC + timedelta(minutes=minut))
    arenden = await _arenden(storage)
    assert len(arenden) == 1
    arende = await storage.hamta_plattformsarende(arenden[0]["id"])
    assert [h["typ"] for h in arende["handelser"]] == ["skapad"]
    assert storage.send_queue[TENANT][-1]["gate_checks"]["stopp_anmalt"].endswith(":mejlval")


async def test_nasta_dygn_raknar_upp_samma_arende(monkeypatch):
    """Granskningen 2026-12-06 (M2, A3): ett öppet ärende per kund och krav, inte ett
    per dygn. Nästa dygn räknas dygnet upp, med en händelse för det nya dygnet."""
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")
    post = {"id": item_id, "thread_id": thread_id}
    await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC)
    await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC + timedelta(days=1))
    [arende] = await _arenden(storage)
    assert arende["lage"]["stopp_dygn"] == 2 and arende["lage"]["stopp_antal"] == 2
    assert [h["typ"] for h in arende["handelser"]] == ["skapad", "stoppat_utskick"]


async def test_andra_stoppet_samma_dygn_raknas_utan_ny_handelse(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC + timedelta(hours=1))
    arenden = await _arenden(storage)
    assert len(arenden) == 1
    arende = await storage.hamta_plattformsarende(arenden[0]["id"])
    assert [h["typ"] for h in arende["handelser"]] == ["skapad"]
    assert arende["lage"]["stopp_antal"] == 2 and arende["lage"]["stopp_dygn"] == 1
    assert all(h["synlig_for_kund"] is False for h in arende["handelser"])


async def test_ett_arende_over_manga_dygn_med_hogst_en_handelse_per_dygn(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    for dag in range(10):
        for timme in range(3):
            await stoppat_utskick.anmal(
                storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC + timedelta(days=dag, hours=timme)
            )
    [arende] = await _arenden(storage)
    assert arende["lage"]["stopp_antal"] == 30 and arende["lage"]["stopp_dygn"] == 10
    assert arende["lage"]["stopp_forst"] == "2026-08-12" and arende["lage"]["stopp_senast"] == "2026-08-21"
    assert [h["typ"] for h in arende["handelser"]] == ["skapad"] + ["stoppat_utskick"] * 9
    assert "mejlval" in arende["gjorde"] and "2026" not in arende["gjorde"]


async def test_varje_nekat_klick_raknas_men_blir_ingen_egen_handelse(monkeypatch):
    """S3: Godkänn och skicka anmäler vid varje nekat klick. Klicken räknas i ärendet,
    men händelserna är högst en per dygn, så adminlistan växer inte med klicken."""
    storage, provider, item_id, _ = await _med_arbetsyta(monkeypatch)
    for _ in range(60):
        await scheduler.skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    [a] = await _arenden(storage)
    arende = await storage.hamta_plattformsarende(a["id"])
    assert [h["typ"] for h in arende["handelser"]] == ["skapad"]
    assert arende["lage"]["stopp_antal"] == 60


async def test_samtidiga_stopp_ger_ett_arende(monkeypatch):
    """Kapplöpningen (sändaren och ett klick samtidigt) gav två ärenden."""
    import asyncio

    storage, _p, _i, _t = await _med_arbetsyta(monkeypatch)
    riktig = storage.hitta_oppet_plattformsarende

    async def _langsam(**k):
        svar = await riktig(**k)
        await asyncio.sleep(0.01)
        return svar

    monkeypatch.setattr(storage, "hitta_oppet_plattformsarende", _langsam)
    await asyncio.gather(*(stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC) for _ in range(3)))
    [arende] = await _arenden(storage)
    assert arende["lage"]["stopp_antal"] == 3


async def test_ett_arende_som_ar_ute_i_main_raknas_inte_upp(monkeypatch):
    """`hitta_oppet_plattformsarende` räknar i_main och kund_godkand som öppna. Ett
    stoppat utskick i de lägena visas som avslutat: ett nytt stopp blir ett nytt ärende."""
    storage, _p, _i, _t = await _med_arbetsyta(monkeypatch)
    forsta = await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    await storage.andra_plattformsarende(
        forsta["id"], status="i_main", handelse={"typ": "status", "aktor": "plattformsadmin", "synlig_for_kund": False}
    )
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    assert len(await _arenden(storage)) == 2
    assert (await storage.hamta_plattformsarende(forsta["id"]))["lage"]["stopp_antal"] == 1


async def test_anteckningarna_avkodas_som_postgres_ger_dem(monkeypatch):
    """`_anmal_stopp` läste gate_checks rått; Postgres ger jsonb som text."""
    import json

    storage, _p, _i, _t = await _med_arbetsyta(monkeypatch)
    marke = stoppat_utskick.markning(WITHIN_WINDOW_UTC, "mejlval")
    post = {"id": "x", "gate_checks": json.dumps({"stopp_anmalt": marke})}
    assert await scheduler._anmal_stopp(storage, TENANT, post, "mejlval", None, WITHIN_WINDOW_UTC) == {"stopp_anmalt": marke}
    assert await _arenden(storage) == []  # samma post, samma dygn: inte anmält igen


async def test_arendet_stangs_nar_beredskapen_lases_och_kravet_ar_uppfyllt(monkeypatch):
    """A3: ärendet stängs av sig självt när beredskapen säger att kravet är uppfyllt."""
    from app.leads.beredskap import utskicksberedskap

    storage, _p, _i, _t = await _med_arbetsyta(monkeypatch)
    arende = await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    await utskicksberedskap(storage, TENANT)
    assert (await storage.hamta_plattformsarende(arende["id"]))["status"] != "stangd"  # valet är inte gjort

    storage.tenants[TENANT]["mejlval"] = "snajp_adress"
    await utskicksberedskap(storage, TENANT)
    stangt = await storage.hamta_plattformsarende(arende["id"])
    assert stangt["status"] == "stangd"
    sista = stangt["handelser"][-1]
    assert sista["aktor"] == "system" and sista["synlig_for_kund"] is False and "uppfyllt" in sista["meddelande"]
    # Ett nytt stopp efter det blir ett nytt ärende.
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC + timedelta(days=1))
    assert len(await _arenden(storage)) == 2


async def test_arendet_stangs_nar_ett_utskick_gar_ut(monkeypatch):
    """Nästa varv: kunden har åtgärdat kravet, och sändarens nästa utskick stänger ärendet."""
    from app.storage.memory import MemoryStorage
    from tests.leads.test_scheduler import _FakeSendProvider, _seed

    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT]["slug"] = "kund-ab12cd34"
    storage.__dict__.setdefault("_crm_arbetsytor", {})[TENANT] = WS
    arende = await stoppat_utskick.anmal(storage, TENANT, "1_avsandaridentifikation", "foretagsnamn", now=WITHIN_WINDOW_UTC)
    assert arende is not None
    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, _FakeSendProvider(), now=WITHIN_WINDOW_UTC
    )
    assert utfall == "sent"
    assert (await storage.hamta_plattformsarende(arende["id"]))["status"] == "stangd"


async def test_adminvyn_bar_raknarna_och_kravets_rubrik_ur_beredskapen(monkeypatch):
    """Småsaken om kravnamnen: rubriken kommer ur beredskap.KRAV, inte ur en kopia i ytan.
    Räknarna står i `stopp`, och `lage` (kundens lägesbild) är tom för ett stoppat utskick."""
    from app.api.plattformsarenden import adminvy
    from app.leads.beredskap import KRAV

    storage, _p, _i, _t = await _med_arbetsyta(monkeypatch)
    arende = await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    vy = adminvy(await storage.hamta_plattformsarende(arende["id"]))
    assert vy["stopp"] == {
        "krav": "mejlval", "rubrik": {"sv": KRAV["mejlval"].rubrik[0], "en": KRAV["mejlval"].rubrik[1]},
        "antal": 1, "dygn": 1, "forst": "2026-08-12", "senast": "2026-08-12",
    }
    assert vy["lage"] is None


async def test_kundens_felrapport_syns_och_tas_trots_manga_stoppade_utskick(monkeypatch):
    """M2: adminlistan och den kodande agentens runda läser kundernas felrapporter för sig.
    Förut läste båda de 200 senaste ärendena, och stoppade utskick trängde ut rapporten."""
    from httpx import ASGITransport, AsyncClient

    from app.api.schemas import PlattformsarendeRequest
    from app.config import get_settings
    from app.main import app
    from tests.ka.test_dirigent import FALT, Prov

    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with app.router.lifespan_context(app):
        s = app.state.storage
        rapport = await s.skapa_plattformsarende(dict(FALT), aktor="kund")
        for i in range(230):
            falt = PlattformsarendeRequest(
                rapportor_user_id=stoppat_utskick.STOPPRAPPORTOR, rapportor_namn=stoppat_utskick.STOPPRAPPORTOR_NAMN,
                kund_workspace_id=WS, kund_tenant_slug=f"kund-{i:04d}", vy=stoppat_utskick.VY, roll="system",
                sida="/dashboard/installningar/mejl", gjorde="Utskicken stoppas av kravet mejlval.",
                hande="Ett utskick hos kunden stoppades.",
            ).model_dump()
            await s.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
            svar = await c.get("/api/admin/plattformsarenden", headers=master)
    assert svar.status_code == 200, svar.text
    ider = [a["id"] for a in svar.json()["arenden"]]
    assert rapport["id"] in ider
    assert sum(1 for a in svar.json()["arenden"] if a["stoppat_utskick"]) >= 200

    # Den kodande agentens runda tar rapporten trots 230 nyare stoppade utskick.
    p = Prov()
    tagen = await p.s.skapa_plattformsarende(dict(FALT), aktor="kund")
    for i in range(230):
        await p.s.skapa_plattformsarende(
            {**FALT, "rapportor_user_id": stoppat_utskick.STOPPRAPPORTOR, "kund_tenant_slug": f"kund-{i:04d}",
             "vy": stoppat_utskick.VY, "roll": "system", "gjorde": "Utskicken stoppas av kravet mejlval."},
            aktor="system", synlig_for_kund=False,
        )
    await p.kor()
    assert await p.varv(tagen["id"]), "dirigenten tog inte kundens rapport"


async def test_ett_annat_krav_ger_ett_eget_arende(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    await stoppat_utskick.anmal(storage, TENANT, "2_avregistrering", "policylank", now=WITHIN_WINDOW_UTC)
    assert len(await _arenden(storage)) == 2


@pytest.mark.parametrize(("regel", "orsak"), [("3_suppression", None), ("5_volymtak", None), ("takt", None), ("okand", "x")])
async def test_ett_stopp_utan_krav_blir_inget_arende(monkeypatch, regel, orsak):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    assert await stoppat_utskick.anmal(storage, TENANT, regel, orsak, now=WITHIN_WINDOW_UTC) is None
    assert await _arenden(storage) == []


async def test_godkann_och_skicka_som_stoppas_anmaler_ocksa(monkeypatch):
    from app.leads.scheduler import skicka_godkant

    storage, provider, item_id, _trad = await _med_arbetsyta(monkeypatch)
    svar = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert svar[0] == "blocked" and provider.sent == []
    assert len(await _arenden(storage)) == 1


async def test_utan_arbetsyta_loggas_en_plattformshandelse_och_inget_kastas(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    storage._crm_arbetsytor.pop(TENANT)
    handelser: list[str] = []

    async def _logga(**k):
        handelser.append(k["message"])

    monkeypatch.setattr(storage, "log_platform_event", _logga)
    assert await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC) is None
    assert await _arenden(storage) == [] and handelser and "mejlval" in handelser[0]


async def test_lagringen_som_faller_faller_aldrig_sandaren(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")

    async def _trasig(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(storage, "hitta_oppet_plattformsarende", _trasig)
    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )
    assert utfall == "requeued"


async def test_kunden_ser_inte_arendet_bland_sina_egna(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    # Kundens lista är rapportörens egna ärenden (api/plattformsarenden.py:lista_arenden).
    assert await storage.list_plattformsarenden(rapportor_user_id=WS) == []
    from app.api.plattformsarenden import adminvy

    arende = await storage.hamta_plattformsarende((await _arenden(storage))[0]["id"])
    assert adminvy(arende)["stoppat_utskick"] is True and adminvy(arende)["demoforfragan"] is False


async def test_adminen_stanger_ett_stoppat_utskick_utan_meddelande_till_kund():
    """Kunden ser inte ärendet, så inget meddelande krävs och händelsen är intern
    (som en demoförfrågan, admin_plattformsarenden.byt_status)."""
    from httpx import ASGITransport, AsyncClient

    from app.api.schemas import PlattformsarendeRequest
    from app.config import get_settings
    from app.main import app

    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with app.router.lifespan_context(app):
        falt = PlattformsarendeRequest(
            rapportor_user_id=stoppat_utskick.STOPPRAPPORTOR, rapportor_namn=stoppat_utskick.STOPPRAPPORTOR_NAMN,
            kund_workspace_id=WS, kund_tenant_slug="kund-ab12cd34", vy=stoppat_utskick.VY, roll="system",
            sida="/dashboard/installningar/mejl", gjorde="Utskicken stoppas av kravet mejlval (2026-12-06).",
            hande="Ett utskick hos kunden stoppades.",
        ).model_dump()
        arende = await app.state.storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
            svar = await c.post(f"/api/admin/plattformsarenden/{arende['id']}/status", json={"status": "stangd"}, headers=master)
    assert svar.status_code == 200, svar.text
    kropp = svar.json()
    assert kropp["status"] == "stangd" and kropp["stoppat_utskick"] is True
    sista = kropp["handelser"][-1]
    assert sista["synlig_for_kund"] is False and "Kunden ser inte ärendet" in sista["meddelande"]


# --- Testläget (granskningen 2026-12-06, S1) ---------------------------------
# BESLUT.md: "Alla krav i SPARR_KRAV blir ärenden, också testläget". Sändarens
# testlägesgren, Godkänn och skicka och API:ts utskicksvägar höll utskicket utan
# att anmäla det.


async def test_testlaget_blir_ett_arende_i_sandaren(monkeypatch):
    from app import testlage

    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")

    async def _hall(*a, **k):
        return (testlage.REGEL, testlage.SKAL, testlage.SKAL_EN)

    monkeypatch.setattr(testlage, "halls_vid_sandning", _hall)
    post = {"id": item_id, "thread_id": thread_id}
    for minut in range(3):
        utfall = await scheduler.process_due_item(
            storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC + timedelta(minutes=minut)
        )
        assert utfall == "awaiting_review" and provider.sent == []
    [arende] = await _arenden(storage)
    assert "testlage" in arende["gjorde"] and arende["lage"]["stopp_antal"] == 1
    assert storage.send_queue[TENANT][-1]["gate_checks"]["stopp_anmalt"].endswith(":testlage")


async def test_utkast_skrivet_fore_lyftet_blir_inget_arende(monkeypatch):
    """Ett utkast från testläget som håller efter lyftet väntar på ett nytt ja, inget
    kundkrav: det står inte i SPARR_KRAV och blir inget ärende."""
    from app import testlage

    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")

    async def _hall(*a, **k):
        return (testlage.REGEL_FORE_LYFT, testlage.SKAL_FORE_LYFT, testlage.SKAL_FORE_LYFT_EN)

    monkeypatch.setattr(testlage, "halls_vid_sandning", _hall)
    await scheduler.process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)
    assert await _arenden(storage) == []


async def test_godkann_och_skicka_i_testlage_blir_ett_arende(monkeypatch):
    from fastapi import HTTPException

    from app import testlage

    storage, provider, item_id, _ = await _med_arbetsyta(monkeypatch)

    async def _ar(*a, **k):
        return True

    monkeypatch.setattr(testlage, "ar_testlage", _ar)
    with pytest.raises(HTTPException) as fel:
        await scheduler.skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert fel.value.status_code == 403
    [arende] = await _arenden(storage)
    assert "testlage" in arende["gjorde"]


async def test_utskicksvagens_sparr_i_testlage_anmaler_och_svarar_403(monkeypatch):
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app import testlage

    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)

    async def _ar(*a, **k):
        return True

    monkeypatch.setattr(testlage, "ar_testlage", _ar)
    begaran = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(storage=storage)))
    with pytest.raises(HTTPException) as fel:
        await testlage.sparr_utskick(begaran, {"tenant_id": TENANT, "tenant_slug": "testkund-ab12cd34"})
    assert fel.value.status_code == 403
    [arende] = await _arenden(storage)
    assert "testlage" in arende["gjorde"]


async def test_utskicksvagens_sparr_gor_inget_utanfor_testlaget(monkeypatch):
    from types import SimpleNamespace

    from app import testlage

    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    begaran = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(storage=storage)))
    await testlage.sparr_utskick(begaran, {"tenant_id": TENANT, "tenant_slug": "kund-ab12cd34"})
    assert await _arenden(storage) == []


def test_varje_utskicksvag_i_api_anmaler_testlaget():
    """Vägarna som skickar till ett lead bär `sparr_utskick`, inte den tysta `sparr`."""
    import re
    from pathlib import Path

    rot = Path(__file__).resolve().parents[2] / "app" / "api"
    vagar = {
        "leads.py": ("/utkast/skicka", "/utkast/skicka-jobb", "/approve", "/skicka-nu"),
        "leads_kampanjer.py": ("/skicka", "/skicka-jobb"),
        "leads_konversationer.py": ("/utkast/skicka",),
    }
    for fil, slut in vagar.items():
        text = (rot / fil).read_text(encoding="utf-8")
        for rad in re.findall(r"@router\.post\(([^\n]*)\)", text):
            vag = rad.split(",")[0].strip("\"'")
            if any(vag.endswith(s) for s in slut):
                assert "testlage.sparr_utskick" in rad, (fil, vag)


# --- Köläggningen och utskicken i mängd (granskningen 2026-12-06, S2) ---------
# En kund på autopilot utan mejlval fastnar i köläggningen, och körningens och
# kampanjens utskick svarar 409 `krav`: ingen av vägarna nådde sändaren, så
# stoppet nådde aldrig Snajp.


async def test_kolaggningens_stopp_blir_ett_arende(monkeypatch):
    from app.agent.leads_tools import OutreachContext, _queue_outreach_draft_impl
    from app.config import get_settings
    from app.storage.memory import MemoryStorage

    monkeypatch.setattr(get_settings(), "send_queue_poll_seconds", 60)
    storage = MemoryStorage()
    storage.tenants[TENANT] = {"id": TENANT, "slug": "kund-ab12cd34", "name": "Testbolaget AB", "mejlval": None}
    storage.__dict__.setdefault("_crm_arbetsytor", {})[TENANT] = WS
    storage.agent_settings[(TENANT, "leads")] = {"autonomy": "auto_send"}
    prospekt = await storage.create_prospect(TENANT, company_name="Exempelbolaget AB", contact_email="info@example.se")
    trad = await storage.ensure_outreach_thread(TENANT, prospect_id=prospekt["id"])
    ctx = OutreachContext(storage=storage, tenant_id=TENANT, thread_id=trad["id"], prospect_email="info@example.se")
    await _queue_outreach_draft_impl(
        ctx, subject="En idé till er", body="Hej! Vi hjälper er spara tid.", language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )
    assert storage.send_queue[TENANT][-1]["status"] == "awaiting_review"
    [arende] = await _arenden(storage)
    assert "mejlval" in arende["gjorde"]
    assert "info@example.se" not in str(await storage.hamta_plattformsarende(arende["id"]))


async def test_utskick_i_mangd_som_stoppas_av_ett_krav_blir_ett_arende(monkeypatch):
    storage, _provider, klient, _item, _trad = await _uppsattning(monkeypatch)
    storage.__dict__.setdefault("_crm_arbetsytor", {})[TENANT] = WS
    async with klient as k:
        for vag in (
            "/api/leads/korningar/batch-1/utkast/skicka",
            "/api/leads/kampanjer/11111111-1111-4111-8111-111111111111/skicka",
        ):
            svar = await k.post(vag)
            assert svar.status_code == 409 and svar.json()["detail"]["krav"]["nyckel"] == "mejlval", svar.text
    [arende] = await _arenden(storage)
    assert "mejlval" in arende["gjorde"] and arende["lage"]["stopp_antal"] == 2
