"""Iris bokar själv på nivån Till bokat möte (planen 2026-12-04, del G1).

Regeln (autonomy.motesutskick_action) och hindren (leads/motesautomatik.py)
mot riktiga kodvägar i MemoryStorage. Klassningen och modellen är ersatta som
i test_moten.py; värdens kalender är ersatt av en kopplad (eller ingen), så att
inget går mot Microsoft eller Google.

En spärr per test: med brytaren på och kopplad kalender ska varje hinder ge
ett utkast för granskning och en notis, aldrig ett utskick."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest

from app.config import get_settings
from app.leads import autonomy, motesautomatik, moten
from app.leads.scheduler import process_due_item
from app.leads.send_guard import KOLA_OM, SKICKA, GuardBeslut
from app.storage.memory import MemoryStorage
from tests.leads.test_moten import MOTTAGET, STHLM, UTSKICK, _klass, _seed_tenant, _svar, _tradd_med_skickat
from tests.leads.test_svar import TENANT

pytestmark = pytest.mark.anyio

ADRESS = "info@nordiskaverktyg.se"
VARDENS = ("00000000-0000-4000-8000-0000000000f1", {"id": "k1", "leverantor": "pahittad", "lage": "aktiv"})


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _schemalaggaren_pa(monkeypatch):
    """Utan schemaläggare går allt till granskning oavsett (leads_tools)."""
    monkeypatch.setenv("SEND_QUEUE_POLL_SECONDS", "60")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _arbetsyta(*, autonomi: str = "meeting", brytare: bool | None = True, **mer) -> tuple[MemoryStorage, str]:
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    moteval = {} if brytare is None else {"iris_bokar_sjalv": brytare}
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"autonomy": autonomi, "moten": moteval, **mer})
    return storage, thread_id


async def _svara(storage, thread_id, body, steg, *, kalender=VARDENS, mottaget=MOTTAGET):
    with patch("app.kalender.utskick.vardens_koppling", new=AsyncMock(return_value=kalender)), patch(
        "app.kalender.utskick.vardens_upptagna", new=AsyncMock(return_value=[])
    ):
        resultat, _ = await _svar(storage, thread_id, body, steg, mottaget=mottaget)
    return resultat


def _post(storage, thread_id) -> dict:
    return next(
        q for q in storage.send_queue[TENANT]
        if q["thread_id"] == thread_id and q["status"] in ("queued", "awaiting_review")
    )


def _utkastnotis(storage, thread_id) -> dict:
    return [h for h in storage.lead_handelser if h["thread_id"] == thread_id and h["typ"] == "utkast"][-1]


async def _granskas(storage, thread_id, resultat, hinder: str) -> None:
    """Hindret gör utkastet till ett utkast för granskning, med en notis."""
    assert resultat["queued"] is True, resultat
    assert _post(storage, thread_id)["status"] == "awaiting_review"
    assert resultat["motesautomatik"]["skickas"] is False
    assert any(h == hinder or h.startswith(f"{hinder}") for h in resultat["motesautomatik"]["hinder"]), resultat["motesautomatik"]
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "utan_granskning" not in (utkast.get("mote_data") or {})
    notis = _utkastnotis(storage, thread_id)
    assert notis["notis"] is True and notis["last_at"] is None
    assert hinder in " ".join(notis["detalj"]["motesautomatik_hinder"])


# -- Standarden: avstängd -----------------------------------------------------------


def test_brytaren_ar_av_som_standard_och_regeln_ar_fail_closed():
    assert moten.normalisera(None)["iris_bokar_sjalv"] is False
    assert moten.normalisera({"iris_bokar_sjalv": "true"})["iris_bokar_sjalv"] is False
    assert "iris_bokar_sjalv" not in moten.for_kunden(moten.normalisera({"iris_bokar_sjalv": True}))
    for brytare in (False, None, "ja", 1):
        beslut = autonomy.motesutskick_action("meeting", brytare=brytare, kalender_kopplad=True, slag="forslag")
        assert not beslut.skickas and "brytare_av" in beslut.skal
    assert autonomy.motesutskick_action("meeting", brytare=True, kalender_kopplad=True, slag="forslag").skickas
    for niva in ("draft", "first_contact", "auto_send", "okand"):
        assert not autonomy.motesutskick_action(niva, brytare=True, kalender_kopplad=True, slag="forslag").skickas
    assert not autonomy.motesutskick_action("meeting", brytare=True, kalender_kopplad=True, slag=None).skickas
    assert not autonomy.motesutskick_action(
        "meeting", brytare=True, kalender_kopplad=True, slag="forslag", hinder=["fraga"]
    ).skickas


def test_kundens_schema_kan_inte_satta_brytaren():
    from pydantic import ValidationError

    from app.api.schemas import MotesInstallningarRequest

    with pytest.raises(ValidationError):
        MotesInstallningarRequest(iris_bokar_sjalv=True)


async def test_nivan_meeting_utan_brytaren_skickar_inget_svar_sjalv():
    """Standarden: nivån Till bokat möte utan brytaren. Svaret granskas som
    före G1, också med kopplad kalender och schemaläggaren på."""
    storage, thread_id = await _arbetsyta(brytare=None)
    resultat = await _svara(storage, thread_id, "Ja, det låter intressant.", _klass({"tider": []}))
    assert resultat["queued"] is True
    assert _post(storage, thread_id)["status"] == "awaiting_review"
    assert "motesautomatik" not in resultat
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "utan_granskning" not in utkast["mote_data"]
    assert "motesautomatik_hinder" not in _utkastnotis(storage, thread_id)["detalj"]


async def test_utan_kopplad_kalender_faller_nivan_tillbaka_pa_utkast():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Ja, det låter intressant.", _klass({"tider": []}), kalender=None)
    assert _post(storage, thread_id)["status"] == "awaiting_review"
    assert "motesautomatik" not in resultat


# -- Med brytaren på och kopplad kalender ----------------------------------------------


async def test_forslag_gar_utan_granskning_till_tradens_mottagare_och_loggas():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Ja, det låter intressant.", _klass({"tider": []}))
    assert resultat["motesautomatik"] == {"skickas": True, "slag": "forslag", "hinder": []}
    post = _post(storage, thread_id)
    assert post["status"] == "queued"
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert utkast["mote_data"]["utan_granskning"] == "forslag"
    assert 2 <= len(utkast["mote_data"]["forslag"]) <= 3
    assert _utkastnotis(storage, thread_id)["detalj"]["utan_granskning"] == "forslag"
    assert resultat["handoff"] is False

    class Provider:
        levererar = False

        def __init__(self):
            self.sent = []

        async def send(self, *, to, subject, body, headers=None, bilagor=None):
            self.sent.append({"to": to, "body": body})

    provider = Provider()
    with patch("app.kalender.utskick.vardens_koppling", new=AsyncMock(return_value=VARDENS)), patch(
        "app.leads.scheduler._kor_send_guard", new=AsyncMock(return_value=GuardBeslut(SKICKA, None, "ok"))
    ):
        utfall = await process_due_item(storage, TENANT, {"id": post["id"], "thread_id": thread_id}, provider, now=UTSKICK)
    assert utfall == "sent"
    # Mottagaren är trådens, aldrig en adress modellen läst ut.
    assert [s["to"] for s in provider.sent] == [ADRESS]
    skickat = [h for h in storage.lead_handelser if h["thread_id"] == thread_id and h["typ"] == "skickat"]
    assert skickat and skickat[-1]["detalj"]["utan_granskning"] == "forslag"


async def test_bekraftelse_av_prospektets_tid_gar_med_inbjudan_och_formen_satts():
    storage, thread_id = await _arbetsyta()
    body = "Hej! Imorgon förmiddag funkar mellan 09:30 - 12:00."
    resultat = await _svara(storage, thread_id, body, _klass({
        "tider": [{"uttryck": "Imorgon förmiddag funkar mellan 09:30 - 12:00", "start": "2026-12-08T09:30",
                   "slut": "2026-12-08T12:00", "slag": "fonster"}],
    }))
    assert resultat["motesautomatik"]["skickas"] is True, resultat["motesautomatik"]
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert utkast["mote_data"]["utan_granskning"] == "bekraftelse"
    assert utkast["mote_data"]["inbjudan"] == "kalender"
    assert (await storage.aktivt_mote(TENANT, thread_id))["form"] == "teams"


async def test_avbokningen_bekraftas_bara_med_brytaren():
    for brytare, vantat in ((True, "avbokning"), (None, None)):
        storage, thread_id = await _arbetsyta(brytare=brytare)
        thread = await storage.get_outreach_thread(TENANT, thread_id)
        with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
            await moten.bekrafta_manuellt(storage, TENANT, thread=thread, start=MOTTAGET + timedelta(days=2, hours=4))
        resultat = await _svara(storage, thread_id, "Vi måste tyvärr ställa in mötet.", _klass(
            {"tider": [], "avbokning": True}, klass="aterkom",
        ))
        utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
        if vantat is None:
            assert utkast is None, "Utan brytaren skrivs inget utkast, som före G1."
            continue
        assert resultat["motesautomatik"]["skickas"] is True, resultat["motesautomatik"]
        assert utkast["mote_data"] == {"mote_id": utkast["mote_data"]["mote_id"], "avbokning": True,
                                       "utan_granskning": "avbokning"}
        assert "är inställt" in utkast["body"]


# -- En spärr per test: utkast och notis ------------------------------------------------


async def test_sparr_fraga_i_svaret():
    storage, thread_id = await _arbetsyta()
    steg = _klass({"tider": []})
    steg["sa:call-summary"]["fraga_karna"] = "Hur funkar integrationen?"
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Ja! Hur funkar integrationen?", steg), "fraga")


async def test_sparr_invandning_i_svaret():
    storage, thread_id = await _arbetsyta()
    steg = _klass({"tider": []})
    steg["sa:call-summary"]["invandning_karna"] = "Vi har redan ett system."
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Gärna, fast vi har redan ett system.", steg), "invandning")


async def test_sparr_pris_och_overlamningsvalet():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Gärna ett möte. Vad kostar det?", _klass({"tider": []}))
    await _granskas(storage, thread_id, resultat, "pris")
    assert "overlamningsval" in resultat["motesautomatik"]["hinder"]


async def test_sparr_avtal_och_juridik():
    storage, thread_id = await _arbetsyta()
    steg = _klass({"tider": []})
    steg["sa:call-summary"]["tar_upp_juridik"] = True
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Gärna, skicka avtalet först.", steg), "juridik")


async def test_sparr_extra_deltagare():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Ja, ta med kalle@annan.se.", _klass(
        {"tider": [], "extra_deltagare": ["kalle@annan.se"]}
    ))
    await _granskas(storage, thread_id, resultat, "extra_deltagare")


async def test_sparr_overlamningsval_negativt_svar_vid_avbokning():
    storage, thread_id = await _arbetsyta()
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
        await moten.bekrafta_manuellt(storage, TENANT, thread=thread, start=MOTTAGET + timedelta(days=2, hours=4))
    resultat = await _svara(storage, thread_id, "Nej tack, vi ställer in mötet.", _klass(
        {"tider": [], "avbokning": True}, klass="negativt",
    ))
    await _granskas(storage, thread_id, resultat, "overlamningsval")


async def test_sparr_tid_som_koden_inte_godtar():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Onsdag kl 14 passar.", _klass({
        "tider": [{"uttryck": "Onsdag kl 14", "start": "2026-12-09T15:00", "slag": "exakt"}],
    }))
    await _granskas(storage, thread_id, resultat, "tid_ej_godtagen")


async def test_sparr_tid_utanfor_motestiderna():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Onsdag kl 17 passar.", _klass({
        "tider": [{"uttryck": "Onsdag kl 17", "start": "2026-12-09T17:00", "slag": "exakt"}],
    }))
    await _granskas(storage, thread_id, resultat, "utanfor_motestiderna")


async def test_sparr_tid_tidigare_an_nasta_arbetsdag():
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Idag kl 15 passar.", _klass({
        "tider": [{"uttryck": "Idag kl 15", "start": "2026-12-07T15:00", "slag": "exakt"}],
    }))
    await _granskas(storage, thread_id, resultat, "for_snart")


async def test_sparr_mer_an_en_inledande_mening():
    storage, thread_id = await _arbetsyta()
    steg = _klass({"tider": []})
    steg["snajp:humanizer-svenska"]["forslag"] = [{"text": "Tack, vad roligt. Vi ser verkligen fram emot det."}]
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Ja gärna.", steg), "fler_meningar")


async def test_sparr_tid_i_inledningen_faller_utkastet():
    """En tid som kodens tolk känner igen fäller utkastet helt (del E), också
    med brytaren: ingenting köas, en människa svarar."""
    storage, thread_id = await _arbetsyta()
    steg = _klass({"tider": []})
    steg["snajp:humanizer-svenska"]["forslag"] = [{"text": "Tack, vi ses på onsdag kl 14."}]
    resultat = await _svara(storage, thread_id, "Ja gärna.", steg)
    assert resultat["queued"] is False and resultat["grounding"]["ok"] is False
    assert resultat["motesautomatik"] == {"skickas": False, "slag": "forslag", "hinder": ["stoppat"]}
    assert await storage.get_pending_outreach_message(TENANT, thread_id) is None


def test_sparr_tidsord_i_inledningen():
    """Siffror och ord för tid som tolken inte gör en tid av går till
    granskning; ämnesraden prövas också."""
    for amne, text in (
        ("Re: Möte", "Tack, vi hörs i eftermiddag."),
        ("Re: Möte", "Tack, en fredag passar oss alltid bra."),
        ("Re: Möte den 9", "Tack, vad roligt."),
    ):
        assert motesautomatik.hinder_i_texten(amne, text, slag="forslag", mote=None, mote_data={}) == [
            "tid_i_inledningen"
        ], (amne, text)
    assert motesautomatik.hinder_i_texten("Re: Snabb fråga", "Hej Anna,\n\nTack, vad roligt.\n\nVänliga hälsningar\nSara",
                                          slag="forslag", mote=None, mote_data={}) == []


async def test_sparr_pastadd_handling_som_motesposten_inte_bar():
    storage, thread_id = await _arbetsyta()
    steg = _klass({"tider": []})
    steg["snajp:humanizer-svenska"]["forslag"] = [{"text": "Tack, jag har bifogat vår offert."}]
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Ja gärna.", steg), "handling_utan_stod")


def test_handling_som_motesposten_bar_godtas():
    mote = {"lage": "forhandlas"}
    data = {"inbjudan": "kalender", "bekrafta": {}}
    assert motesautomatik.handlingar_utan_stod(
        "Toppen, jag har skickat en inbjudan.", slag="bekraftelse", mote=mote, mote_data=data
    ) == []
    assert motesautomatik.handlingar_utan_stod(
        "Toppen, jag har skickat en inbjudan.", slag="forslag", mote=mote, mote_data={}
    )
    assert motesautomatik.handlingar_utan_stod(
        "Jag har ställt in mötet.", slag="avbokning", mote={"lage": "avbokad"}, mote_data={}
    ) == []


async def test_sparr_fler_an_tre_automatiska_mejl_i_traden():
    storage, thread_id = await _arbetsyta()
    prospekt = (await storage.list_prospects(TENANT))[0]
    for _ in range(autonomy.TAK_AUTOMATISKA_MEJL):
        await storage.logga_handelse(
            TENANT, prospect_id=prospekt["id"], thread_id=thread_id, typ="utkast",
            detalj={"utan_granskning": "forslag"}, notis=True,
        )
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Ja gärna.", _klass({"tider": []})), "tak_per_trad")


async def test_taket_borjar_om_nar_en_manniska_sett_traden():
    storage, thread_id = await _arbetsyta()
    prospekt = (await storage.list_prospects(TENANT))[0]
    for _ in range(autonomy.TAK_AUTOMATISKA_MEJL):
        await storage.logga_handelse(
            TENANT, prospect_id=prospekt["id"], thread_id=thread_id, typ="utkast",
            detalj={"utan_granskning": "forslag"}, notis=True,
        )
    assert await motesautomatik.antal_automatiska(storage, TENANT, thread_id) == 3
    await storage.markera_notiser_lasta(TENANT, thread_id=thread_id)
    assert await motesautomatik.antal_automatiska(storage, TENANT, thread_id) == 0


async def test_sparr_kontakta_inte_och_avregistrering():
    storage, thread_id = await _arbetsyta()
    await storage.add_suppression(TENANT, email=ADRESS, reason="Kontakta inte")
    await _granskas(storage, thread_id, await _svara(storage, thread_id, "Ja gärna.", _klass({"tider": []})), "sparr:3_suppression")


async def test_sparr_begransad_behandling():
    storage, thread_id = await _arbetsyta()
    storage.behandlingsbegransningar.append({"email": ADRESS, "havd_at": None})
    await _granskas(
        storage, thread_id, await _svara(storage, thread_id, "Ja gärna.", _klass({"tider": []})),
        "sparr:begransad_behandling",
    )


async def test_sparr_testlaget():
    storage, thread_id = await _arbetsyta()
    with patch("app.testlage.ar_testlage", new=AsyncMock(return_value=True)):
        resultat = await _svara(storage, thread_id, "Ja gärna.", _klass({"tider": []}))
    await _granskas(storage, thread_id, resultat, "sparr:testlage")


async def test_sparr_spegelmarkoren():
    storage, thread_id = await _arbetsyta()
    with patch.object(storage, "spegel_info", new=AsyncMock(return_value={"lage": "envags"})):
        resultat = await _svara(storage, thread_id, "Ja gärna.", _klass({"tider": []}))
    await _granskas(storage, thread_id, resultat, "sparr:spegel")


async def _koat_automatiskt(storage, thread_id) -> dict:
    await _svara(storage, thread_id, "Ja, det låter intressant.", _klass({"tider": []}))
    post = _post(storage, thread_id)
    assert post["status"] == "queued"
    return post


class _Tyst:
    levererar = False

    def __init__(self):
        self.sent = []

    async def send(self, **kw):
        self.sent.append(kw)


async def test_sparr_kredittak_och_takt_vid_utskicket():
    """Sändtaket (regel 5) prövas bara vid utskicket: Iris egen
    möteslogistik väntar inte ut taket utan blir ett utkast med notis."""
    storage, thread_id = await _arbetsyta()
    post = await _koat_automatiskt(storage, thread_id)
    provider = _Tyst()
    with patch("app.kalender.utskick.vardens_koppling", new=AsyncMock(return_value=VARDENS)), patch(
        "app.leads.scheduler._kor_send_guard",
        new=AsyncMock(return_value=GuardBeslut(KOLA_OM, "5_volymtak", "Dagens tak är nått.")),
    ):
        utfall = await process_due_item(storage, TENANT, {"id": post["id"], "thread_id": thread_id}, provider, now=UTSKICK)
    assert utfall == "awaiting_review" and provider.sent == []
    assert _post(storage, thread_id)["status"] == "awaiting_review"
    over = [h for h in storage.lead_handelser if h["thread_id"] == thread_id and h["typ"] == "overlamnat"][-1]
    assert over["notis"] is True and "motesautomatik" in over["detalj"]["eskalerat"]


async def test_brytaren_avslagen_medan_utkastet_lag_i_kon_stoppar_utskicket():
    storage, thread_id = await _arbetsyta()
    post = await _koat_automatiskt(storage, thread_id)
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"autonomy": "meeting", "moten": {}})
    provider = _Tyst()
    with patch("app.kalender.utskick.vardens_koppling", new=AsyncMock(return_value=VARDENS)):
        utfall = await process_due_item(storage, TENANT, {"id": post["id"], "thread_id": thread_id}, provider, now=UTSKICK)
    assert utfall == "awaiting_review" and provider.sent == []
    assert "brytare_av" in _post(storage, thread_id)["gate_checks"]["motesautomatik"]


async def test_schemalaggaren_avstangd_gar_allt_till_granskning(monkeypatch):
    monkeypatch.setenv("SEND_QUEUE_POLL_SECONDS", "0")
    get_settings.cache_clear()
    storage, thread_id = await _arbetsyta()
    resultat = await _svara(storage, thread_id, "Ja gärna.", _klass({"tider": []}))
    assert _post(storage, thread_id)["status"] == "awaiting_review"
    assert resultat["motesautomatik"]["skickas"] is False


def test_nivatexten_sager_vad_som_galler():
    fore = autonomy.describe("meeting")
    assert fore.endswith("Svar i ett samtal väntar fortfarande på dig.")
    assert autonomy.describe("meeting", motesbrytare=False, kalender_kopplad=True) == fore
    pa = autonomy.describe("meeting", motesbrytare=True, kalender_kopplad=True)
    assert "Mötets logistik skickar agenten också själv" in pa
    utan = autonomy.describe("meeting", motesbrytare=True, kalender_kopplad=False)
    assert "inte kopplad" in utan


def test_tiderna_provas_mot_motestiderna_och_nasta_arbetsdag():
    inst = moten.normalisera(None)
    fredag = MOTTAGET.replace(day=11, hour=16, minute=0)
    assert moten.nasta_arbetsdag(fredag, inst).date().isoformat() == "2026-12-14"
    onsdag = MOTTAGET.replace(day=9, hour=10, minute=0).astimezone(STHLM)
    assert motesautomatik.hinder_for_tid(onsdag, onsdag + timedelta(minutes=30), mottaget=MOTTAGET, installningar=inst) == []
    lordag = onsdag.replace(day=12)
    assert "utanfor_motestiderna" in motesautomatik.hinder_for_tid(
        lordag, lordag + timedelta(minutes=30), mottaget=MOTTAGET, installningar=inst
    )
