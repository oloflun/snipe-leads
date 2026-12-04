"""Kalenderkopplingen mot den påhittade leverantören (planen 2026-12-04, del F steg 3 till 6 och 9).

Flödet (tillståndet går inte att återanvända, fel användare nekas, ett gammalt
tillstånd nekas), förnyelsen under lås med byte av förnyelsenyckel, läget
behöver kopplas om med notis, frånkopplingen, testläget och kundbesöket, och
att inget nyckelvärde loggas eller lämnar API:t."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from unittest.mock import AsyncMock

import pytest

from app.integrationer import hemligheter
from app.kalender import flode, koppling
from app.kalender.leverantor import AvvisadNyckel

from .conftest import ny_kund

pytestmark = pytest.mark.anyio


def _kod_och_tillstand(adress: str) -> tuple[str, str]:
    fraga = parse_qs(urlparse(adress).query)
    return fraga["code"][0], fraga["state"][0]


async def _koppla(storage, kund, user_id: str) -> dict:
    adress = await flode.starta(storage, kund.id, user_id=user_id, namn="pahittad")
    kod, tillstand = _kod_och_tillstand(adress)
    return await flode.aterkomst(storage, kund.id, user_id=user_id, namn="pahittad", kod=kod, tillstand=tillstand)


async def test_flodet_kopplar_och_sparar_nycklarna_krypterade(storage, kund, pahittad):
    anna = kund.anvandare[0]["user_id"]
    adress = await flode.starta(storage, kund.id, user_id=anna, namn="pahittad")
    # Adressen går till återanropet i webben, med PKCE: verifieraren lämnar aldrig backenden.
    assert adress.startswith("https://app.exempel.test/api/kalender/aterkomst/pahittad?")
    kod, tillstand = _kod_och_tillstand(adress)
    rad_i_lagret = next(iter(storage.kalender_tillstand.values()))
    assert rad_i_lagret["verifierare"] != hemligheter.dekryptera(rad_i_lagret["verifierare"])["v"]

    sparad = await flode.aterkomst(storage, kund.id, user_id=anna, namn="pahittad", kod=kod, tillstand=tillstand)
    assert sparad["lage"] == "aktiv" and sparad["konto_epost"] == "exempel@kalender.test"
    assert "nycklar" not in sparad
    rad = storage.kalenderkopplingar[0]
    nycklar = hemligheter.dekryptera(rad["nycklar"])
    assert nycklar["atkomst"] in pahittad.atkomst and nycklar["fornyelse"] in pahittad.fornyelser
    assert nycklar["atkomst"] not in rad["nycklar"]
    # Tillståndet är förbrukat.
    assert storage.kalender_tillstand == {}


async def test_tillstandet_gar_inte_att_anvanda_tva_ganger(storage, kund):
    anna = kund.anvandare[0]["user_id"]
    adress = await flode.starta(storage, kund.id, user_id=anna, namn="pahittad")
    kod, tillstand = _kod_och_tillstand(adress)
    await flode.aterkomst(storage, kund.id, user_id=anna, namn="pahittad", kod=kod, tillstand=tillstand)
    with pytest.raises(flode.Tillstandsfel) as fel:
        await flode.aterkomst(storage, kund.id, user_id=anna, namn="pahittad", kod=kod, tillstand=tillstand)
    assert fel.value.kod == "tillstandet_ar_anvant"


async def test_fel_anvandare_nekas_och_ratt_anvandare_kan_slutfora(storage, kund):
    anna, bo = kund.anvandare[0]["user_id"], kund.anvandare[1]["user_id"]
    adress = await flode.starta(storage, kund.id, user_id=anna, namn="pahittad")
    kod, tillstand = _kod_och_tillstand(adress)
    with pytest.raises(flode.Tillstandsfel) as fel:
        await flode.aterkomst(storage, kund.id, user_id=bo, namn="pahittad", kod=kod, tillstand=tillstand)
    assert fel.value.kod == "fel_anvandare"
    assert storage.kalenderkopplingar == []
    # Bo kunde inte förbruka Annas tillstånd.
    await flode.aterkomst(storage, kund.id, user_id=anna, namn="pahittad", kod=kod, tillstand=tillstand)
    assert [k["user_id"] for k in storage.kalenderkopplingar] == [anna]


async def test_annan_kund_och_andrat_tillstand_nekas(app, storage, kund):
    annan = await ny_kund(app, "annan-kund")
    anna = kund.anvandare[0]["user_id"]
    adress = await flode.starta(storage, kund.id, user_id=anna, namn="pahittad")
    kod, tillstand = _kod_och_tillstand(adress)
    with pytest.raises(flode.Tillstandsfel):
        await flode.aterkomst(storage, annan.id, user_id=anna, namn="pahittad", kod=kod, tillstand=tillstand)
    nonce, giltig, signatur = tillstand.split(".")
    forlangt = f"{nonce}.{int(giltig) + 3600}.{signatur}"
    with pytest.raises(flode.Tillstandsfel) as fel:
        await flode.aterkomst(storage, kund.id, user_id=anna, namn="pahittad", kod=kod, tillstand=forlangt)
    assert fel.value.kod == "fel_anvandare"


async def test_ett_gammalt_tillstand_nekas(storage, kund):
    anna = kund.anvandare[0]["user_id"]
    nu = datetime.now(timezone.utc)
    adress = await flode.starta(storage, kund.id, user_id=anna, namn="pahittad", nu=nu)
    kod, tillstand = _kod_och_tillstand(adress)
    with pytest.raises(flode.Tillstandsfel) as fel:
        await flode.aterkomst(storage, kund.id, user_id=anna, namn="pahittad", kod=kod, tillstand=tillstand,
                              nu=nu + timedelta(minutes=11))
    assert fel.value.kod == "tillstandet_har_gatt_ut"


async def test_den_som_inte_hor_till_kunden_kopplar_inget(storage, kund):
    with pytest.raises(koppling.Kopplingsfel) as fel:
        await flode.starta(storage, kund.id, user_id="00000000-0000-4000-8000-000000000001", namn="pahittad")
    assert fel.value.kod == "inte_medlem"


async def test_fornyelsen_byter_nyckel_under_las(storage, kund, pahittad):
    anna = kund.anvandare[0]["user_id"]
    await _koppla(storage, kund, anna)
    rad = storage.kalenderkopplingar[0]
    gammal = hemligheter.dekryptera(rad["nycklar"])
    pahittad.lat_atkomsten_ga_ut()
    rad["atkomst_giltig_till"] = datetime.now(timezone.utc) - timedelta(seconds=1)

    # Två samtidiga användningar: en förnyelse, och båda får samma nya nyckel.
    a, b = await asyncio.gather(
        koppling.atkomst(storage, kund.id, dict(rad)), koppling.atkomst(storage, kund.id, dict(rad))
    )
    assert a == b and a != gammal["atkomst"]
    assert pahittad.antal_fornyelser == 1
    ny = hemligheter.dekryptera(storage.kalenderkopplingar[0]["nycklar"])
    # Rotationen: den nya förnyelsenyckeln sparades, den gamla gäller inte längre.
    assert ny["fornyelse"] != gammal["fornyelse"] and ny["fornyelse"] in pahittad.fornyelser
    assert gammal["fornyelse"] not in pahittad.fornyelser
    assert storage.kalenderkopplingar[0]["fornyas_till"] is None


async def test_en_annan_process_som_haller_laset_vantas_ut(storage, kund, pahittad, monkeypatch):
    anna = kund.anvandare[0]["user_id"]
    await _koppla(storage, kund, anna)
    rad = storage.kalenderkopplingar[0]
    rad["atkomst_giltig_till"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    # En annan process har låset och förnyar: när låset väl släpps står en färsk nyckel där.
    rad["fornyas_till"] = datetime.now(timezone.utc) + timedelta(seconds=30)
    async def annan_process_klar(*_a, **_k):
        rad["atkomst_giltig_till"] = datetime.now(timezone.utc) + timedelta(hours=1)
        return None

    monkeypatch.setattr(koppling, "_vanta", annan_process_klar)
    nyckel = await koppling.atkomst(storage, kund.id, dict(rad))
    assert nyckel == hemligheter.dekryptera(rad["nycklar"])["atkomst"]
    assert pahittad.antal_fornyelser == 0


async def test_avvisade_nycklar_ger_behover_kopplas_om_och_en_notis(storage, kund, pahittad, monkeypatch):
    anna = kund.anvandare[0]
    await _koppla(storage, kund, anna["user_id"])
    pahittad.avvisa_allt()
    rad = storage.kalenderkopplingar[0]
    rad["atkomst_giltig_till"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    sandare = AsyncMock()
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: type("P", (), {"send": sandare})())

    with pytest.raises(AvvisadNyckel):
        await koppling.atkomst(storage, kund.id, dict(rad))
    rad = storage.kalenderkopplingar[0]
    assert rad["lage"] == "behover_kopplas_om" and rad["nycklar"] is None
    assert rad["senaste_fel"] == koppling.FEL_AVVISADE
    # Notisen går till just den användaren, och bara en gång.
    assert sandare.await_count == 1 and sandare.await_args.kwargs["to"] == anna["email"]
    assert [n["handelse"] for n in storage.notis_utskick] == ["kalender"]
    with pytest.raises(koppling.Kopplingsfel):
        await koppling.atkomst(storage, kund.id, dict(rad))
    # En omkoppling gör den aktiv igen, med samma rad.
    await _koppla(storage, kund, anna["user_id"])
    assert len(storage.kalenderkopplingar) == 1 and storage.kalenderkopplingar[0]["lage"] == "aktiv"


async def test_franskopplingen_aterkallar_och_raderar(storage, kund, pahittad):
    anna, bo = kund.anvandare[0]["user_id"], kund.anvandare[1]["user_id"]
    sparad = await _koppla(storage, kund, anna)
    fornyelse = hemligheter.dekryptera(storage.kalenderkopplingar[0]["nycklar"])["fornyelse"]
    with pytest.raises(koppling.Kopplingsfel):
        await koppling.koppla_fran(storage, kund.id, user_id=bo, koppling_id=sparad["id"])
    svar = await koppling.koppla_fran(storage, kund.id, user_id=anna, koppling_id=sparad["id"])
    assert svar["frankopplad"] and svar["aterkallad"]
    assert pahittad.aterkallade == [fornyelse]
    assert storage.kalenderkopplingar == []


async def test_den_som_lamnat_kunden_forlorar_kopplingen(storage, kund):
    anna = kund.anvandare[0]["user_id"]
    await _koppla(storage, kund, anna)
    storage.notismottagare[kund.id] = kund.anvandare[1:]
    assert await koppling.aktiv_for(storage, kund.id, anna) is None
    assert storage.kalenderkopplingar == []


async def test_upptagen_tid_ar_bara_intervall(storage, kund, pahittad):
    anna = kund.anvandare[0]["user_id"]
    await _koppla(storage, kund, anna)
    nu = datetime.now(timezone.utc)
    tider = await koppling.upptagen_tid(storage, kund.id, anna, nu, nu + timedelta(days=3))
    assert tider and all(set(vars(t)) == {"start", "slut"} for t in tider)
    assert await koppling.upptagen_tid(storage, kund.id, kund.anvandare[1]["user_id"], nu, nu + timedelta(days=1)) is None


async def test_inget_nyckelvarde_loggas_eller_lamnar_api_t(app, storage, kund, pahittad, caplog):
    caplog.set_level(logging.DEBUG)
    anna = kund.anvandare[0]["user_id"]
    async with kund.klient(anna) as klient:
        start = await klient.post("/api/kalender/kopplingar/pahittad/start")
        assert start.status_code == 200, start.text
        kod, tillstand = _kod_och_tillstand(start.json()["adress"])
        svar = await klient.post("/api/kalender/kopplingar/aterkomst",
                                 json={"leverantor": "pahittad", "kod": kod, "tillstand": tillstand})
        assert svar.status_code == 200, svar.text
        rad = storage.kalenderkopplingar[0]
        rad["atkomst_giltig_till"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        await koppling.atkomst(storage, kund.id, dict(rad))
        lista = await klient.get("/api/kalender/kopplingar")
        borta = await klient.delete(f"/api/kalender/kopplingar/{svar.json()['koppling']['id']}")
    assert borta.status_code == 200
    hemligt = set(pahittad.atkomst) | set(pahittad.fornyelser) | set(pahittad.aterkallade)
    hemligt |= {t["verifierare"] for t in storage.kalender_tillstand.values()}
    assert hemligt
    loggat = "\n".join(r.getMessage() for r in caplog.records)
    for varde in hemligt:
        assert varde not in loggat
        assert varde not in svar.text and varde not in lista.text
    assert "nycklar" not in lista.json()["kopplingar"][0]


async def test_vagarna_kraver_anvandaren(kund):
    async with kund.klient(None) as klient:
        assert (await klient.get("/api/kalender/kopplingar")).status_code == 401
        assert (await klient.post("/api/kalender/kopplingar/pahittad/start")).status_code == 401


async def test_testkunden_kopplar_ingenting(app, storage):
    testkund = await ny_kund(app, "testkund-kalender")
    anna = testkund.anvandare[0]["user_id"]
    async with testkund.klient(anna) as klient:
        lista = await klient.get("/api/kalender/kopplingar")
        start = await klient.post("/api/kalender/kopplingar/pahittad/start")
        aterkomst = await klient.post("/api/kalender/kopplingar/aterkomst",
                                      json={"leverantor": "pahittad", "kod": "x", "tillstand": "a.1.b"})
    assert lista.status_code == 200 and lista.json()["testlage"] is True
    assert start.status_code == 403 and start.json()["detail"]["kod"] == "testlage"
    assert aterkomst.status_code == 403
    assert storage.kalender_tillstand == {} and storage.kalenderkopplingar == []


async def test_kundbesoket_kopplar_ingenting(kund, storage):
    anna = kund.anvandare[0]["user_id"]
    async with kund.klient(anna) as klient:
        start = await klient.post("/api/kalender/kopplingar/pahittad/start?is_test=true")
    assert start.status_code == 403 and start.json()["detail"]["kod"] == "kundbesok"
    assert storage.kalender_tillstand == {}


async def test_en_kalender_per_anvandare(storage, kund, monkeypatch):
    anna = kund.anvandare[0]["user_id"]
    await _koppla(storage, kund, anna)
    storage.kalenderkopplingar[0]["leverantor"] = "microsoft"
    with pytest.raises(koppling.Kopplingsfel) as fel:
        await flode.starta(storage, kund.id, user_id=anna, namn="pahittad")
    assert fel.value.kod == "annan_kalender_kopplad"
