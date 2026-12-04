"""Microsofts och Googles genomförande mot påhittade svar (httpx.MockTransport).

Inget anrop lämnar processen. Testerna visar att anropen ber om rätt saker
(PKCE, snävaste urvalet, inga ämnen), att avvisade nycklar känns igen, och att
en nyckel aldrig hamnar i en adress."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.config import get_settings
from app.kalender.google import Google
from app.kalender.leverantor import AvvisadNyckel, Motesbeskrivning
from app.kalender.microsoft import Microsoft

pytestmark = pytest.mark.anyio

NU = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _klienter(monkeypatch):
    monkeypatch.setenv("KALENDER_MICROSOFT_KLIENT_ID", "ms-klient")
    monkeypatch.setenv("KALENDER_MICROSOFT_KLIENTHEMLIGHET", "ms-hemlighet-123")
    monkeypatch.setenv("KALENDER_GOOGLE_KLIENT_ID", "g-klient")
    monkeypatch.setenv("KALENDER_GOOGLE_KLIENTHEMLIGHET", "g-hemlighet-123")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _transport(svar):
    anrop: list[httpx.Request] = []

    def hantera(request: httpx.Request) -> httpx.Response:
        anrop.append(request)
        return svar(request)

    return httpx.MockTransport(hantera), anrop


def _form(request: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


async def test_microsoft_byter_kod_med_pkce_och_laser_kontot_ur_kalenderns_agare():
    def svar(r: httpx.Request) -> httpx.Response:
        if r.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "a-1", "refresh_token": "f-1", "expires_in": 3600,
                                             "scope": "Calendars.ReadWrite offline_access"})
        assert r.url.path.endswith("/me/calendar") and r.url.params["$select"] == "owner"
        return httpx.Response(200, json={"owner": {"name": "Anna", "address": "anna@bolaget.se"}})

    ms = Microsoft()
    ms.transport, anrop = _transport(svar)
    adress = ms.auktoriseringsadress(tillstand="t", kodutmaning="u", omdirigering="https://app/x")
    fraga = parse_qs(urlparse(adress).query)
    assert fraga["scope"] == ["Calendars.ReadWrite offline_access"] and fraga["code_challenge_method"] == ["S256"]
    nycklar = await ms.byt_kod(kod="k", verifierare="v", omdirigering="https://app/x")
    form = _form(anrop[0])
    assert form["code_verifier"] == "v" and form["client_secret"] == "ms-hemlighet-123"
    assert nycklar.konto_epost == "anna@bolaget.se" and nycklar.fornyelse == "f-1"
    assert "a-1" not in repr(nycklar) and "f-1" not in repr(nycklar)


async def test_microsoft_avvisad_forny_kanns_igen():
    ms = Microsoft()
    ms.transport, _ = _transport(lambda r: httpx.Response(400, json={"error": "invalid_grant", "error_description": "f-1"}))
    with pytest.raises(AvvisadNyckel) as fel:
        await ms.fornya("f-1")
    assert "f-1" not in str(fel.value)


async def test_microsoft_upptagen_ber_aldrig_om_amnen_och_lamnar_bara_intervall():
    def svar(r: httpx.Request) -> httpx.Response:
        assert r.url.params["$select"] == "start,end,showAs,isCancelled"
        return httpx.Response(200, json={"value": [
            {"start": {"dateTime": "2026-12-08T09:00:00.0000000"}, "end": {"dateTime": "2026-12-08T10:00:00.0000000"},
             "showAs": "busy", "subject": "Hemligt"},
            {"start": {"dateTime": "2026-12-08T12:00:00"}, "end": {"dateTime": "2026-12-08T13:00:00"}, "showAs": "free"},
        ]})

    ms = Microsoft()
    ms.transport, _ = _transport(svar)
    tider = await ms.upptagen("a-1", NU, NU + timedelta(days=2))
    assert [(t.start.hour, t.slut.hour) for t in tider] == [(9, 10)]
    assert not hasattr(tider[0], "amne")


async def test_microsoft_skapar_teamsmote_med_deltagaren_och_ett_stabilt_id():
    def svar(r: httpx.Request) -> httpx.Response:
        kropp = json.loads(r.content)
        assert kropp["isOnlineMeeting"] is True and kropp["onlineMeetingProvider"] == "teamsForBusiness"
        assert kropp["transactionId"] == "mote-1"
        return httpx.Response(201, json={
            "id": "e1", "start": kropp["start"], "end": kropp["end"], "isCancelled": False,
            "attendees": [{"emailAddress": {"address": "vd@lead.se"}, "status": {"response": "none"}}],
            "onlineMeeting": {"joinUrl": "https://teams.example/j"},
        })

    ms = Microsoft()
    ms.transport, _ = _transport(svar)
    h = await ms.skapa_handelse("a-1", Motesbeskrivning(
        nyckel="mote-1", rubrik="Möte", start=NU, slut=NU + timedelta(minutes=30), tidszon="Europe/Stockholm",
        deltagare_epost="vd@lead.se", deltagare_namn="Vera", beskrivning="", form="teams"))
    assert h.extern_id == "e1" and h.lank == "https://teams.example/j" and h.deltagarsvar == "vantar"


async def test_google_ber_om_upptagen_tid_och_aterkallar_med_nyckeln_i_kroppen():
    def svar(r: httpx.Request) -> httpx.Response:
        if r.url.path.endswith("/freeBusy"):
            return httpx.Response(200, json={"calendars": {"primary": {"busy": [
                {"start": "2026-12-08T09:00:00Z", "end": "2026-12-08T10:00:00Z"}]}}})
        assert r.url.path.endswith("/revoke") and "token" not in str(r.url)
        assert _form(r) == {"token": "f-1"}
        return httpx.Response(200)

    g = Google()
    g.transport, anrop = _transport(svar)
    tider = await g.upptagen("a-1", NU, NU + timedelta(days=2))
    assert len(tider) == 1 and tider[0].start.hour == 9
    assert await g.aterkalla("f-1") is True
    assert all("f-1" not in str(a.url) for a in anrop)


async def test_google_skapar_meetmote_och_meddelar_deltagaren():
    def svar(r: httpx.Request) -> httpx.Response:
        assert r.url.params["sendUpdates"] == "all" and r.url.params["conferenceDataVersion"] == "1"
        kropp = json.loads(r.content)
        assert kropp["conferenceData"]["createRequest"]["conferenceSolutionKey"]["type"] == "hangoutsMeet"
        assert set(kropp["id"]) <= set("abcdefghijklmnopqrstuv0123456789")
        return httpx.Response(200, json={"id": kropp["id"], "status": "confirmed", "start": kropp["start"],
                                         "end": kropp["end"], "attendees": [{"email": "vd@lead.se", "responseStatus": "needsAction"}]})

    g = Google()
    g.transport, _ = _transport(svar)
    h = await g.skapa_handelse("a-1", Motesbeskrivning(
        nyckel="0f8fad5b-d9cb-469f-a165-70867728950e", rubrik="Möte", start=NU, slut=NU + timedelta(minutes=30),
        tidszon="Europe/Stockholm", deltagare_epost="vd@lead.se", deltagare_namn=None, beskrivning="", form="meet"))
    assert h.deltagarsvar == "vantar" and not h.borttagen
