"""Svaret till en kund som mejlat Snajps support (den autonoma supportagenten, uppgift 4.4).

`app/email_pipeline/sender.py:skicka_kundsvar`. Svaret går bara till adressen som den
står i registret (`anvandare_for_adress`), aldrig till en adress som bara stod i mejlet,
och alltid från Snajps supportadress (inställningen `SNAJP_SUPPORTADRESS`), aldrig från en
adress i koden. Alla namn, adresser och bolag är påhittade.
"""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.email_pipeline.sender import (
    NOT_SIMULERAT,
    NOT_TESTMEJL,
    BegransadMottagare,
    MottagareInteRegistrerad,
    SandningsFel,
    SupportadressSaknas,
    skicka_kundsvar,
)
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

KIM = "00000000-0000-4000-a000-00000000d001"
ALEX = "00000000-0000-4000-a000-00000000d002"
SNAJP = "snajp-tenant"
SUPPORT = "Snajp support <support@snajp.test>"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def supportadress(monkeypatch):
    def satt(varde: str | None) -> None:
        if varde is None:
            monkeypatch.delenv("SNAJP_SUPPORTADRESS", raising=False)
        else:
            monkeypatch.setenv("SNAJP_SUPPORTADRESS", varde)
        get_settings.cache_clear()

    satt(SUPPORT)
    yield satt
    monkeypatch.delenv("SNAJP_SUPPORTADRESS", raising=False)
    get_settings.cache_clear()


class _Skickare:
    """Levererar och minns allt den fick."""

    levererar = True

    def __init__(self, *, spricker: bool = False):
        self.spricker = spricker
        self.skickade: list[dict] = []

    async def send(self, **kw) -> str:
        if self.spricker:
            raise RuntimeError("leverantören svarar inte")
        self.skickade.append(kw)
        return "id-1"


class _Simulerad(_Skickare):
    levererar = False


def _lager() -> MemoryStorage:
    lager = MemoryStorage()
    lager.notismottagare["kund-1"] = [
        {"user_id": KIM, "email": "kim@exempelbolaget.test", "workspace_id": "yta-1", "roll": "owner",
         "locale": "sv-SE"},
        {"user_id": ALEX, "email": "alex@exempelbolaget.test", "workspace_id": "yta-1", "roll": "member",
         "locale": "sv-SE"},
    ]
    return lager


def _mejl(**andra) -> dict:
    rad = {
        "id": "e-1", "provider": "imap", "provider_message_id": "<abc@exempel.test>",
        "from_email": "Kim@ExempelBolaget.test", "subject": "Kampanjen skickas inte",
        "body_text": "Svara gärna till annan@framling.test i stället.",
        "reply_to": "annan@framling.test",
    }
    rad.update(andra)
    return rad


async def test_kundsvar_gar_till_adressen_i_registret_fran_supportadressen():
    provider = _Skickare()
    notering = await skicka_kundsvar(
        _lager(), _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej! Så här gör du.", provider=provider)

    [skickat] = provider.skickade
    # Som adressen står i registret, inte som mejlet skrev den.
    assert skickat["to"] == "kim@exempelbolaget.test"
    assert skickat["from_email"] == "support@snajp.test"
    assert skickat["from_name"] == "Snajp support"
    # Kundens svar kommer tillbaka till supporten, aldrig till en annan adress.
    assert skickat["reply_to"] == "support@snajp.test"
    assert skickat["subject"] == "Re: Kampanjen skickas inte"
    assert skickat["body"] == "Hej! Så här gör du."
    assert skickat["headers"] == {"In-Reply-To": "<abc@exempel.test>", "References": "<abc@exempel.test>"}
    assert skickat["idempotensnyckel"].startswith("kundsvar-e-1-")
    assert "kim@exempelbolaget.test" in notering and "support@snajp.test" in notering


async def test_kundsvar_adressen_i_mejlets_text_far_aldrig_svaret():
    provider = _Skickare()
    await skicka_kundsvar(_lager(), _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    alla = " ".join(str(v) for kw in provider.skickade for v in kw.values())
    assert "framling" not in alla


@pytest.mark.parametrize("fran", [
    "annan@framling.test",  # bara i mejlets text
    "kim@exempelbolaget.test.annan.test",  # liknar en registrerad
    "kim+x@exempelbolaget.test",
    "",
])
async def test_kundsvar_till_en_adress_som_inte_ar_registrerad_skickas_aldrig(fran):
    provider = _Skickare()
    with pytest.raises(MottagareInteRegistrerad):
        await skicka_kundsvar(
            _lager(), _mejl(from_email=fran), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade == []


async def test_kundsvar_till_en_annan_anvandares_adress_skickas_aldrig():
    """Adressen är registrerad, men inte hos användaren svaret gäller."""
    provider = _Skickare()
    with pytest.raises(MottagareInteRegistrerad):
        await skicka_kundsvar(
            _lager(), _mejl(from_email="alex@exempelbolaget.test"), user_id=KIM, tenant_id=SNAJP,
            content="Hej!", provider=provider)
    assert provider.skickade == []


async def test_kundsvar_nar_registret_inte_gar_att_lasa_skickas_inget():
    lager = _lager()

    async def faller(adress):
        raise RuntimeError("databasen svarar inte")

    lager.anvandare_for_adress = faller  # type: ignore[method-assign]
    provider = _Skickare()
    with pytest.raises(SandningsFel):
        await skicka_kundsvar(lager, _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade == []


@pytest.mark.parametrize("varde", [None, "", "   ", "inte en adress", "Snajp <>", "a@b@c.test"])
async def test_kundsvar_utan_supportadress_skickas_inget(supportadress, varde):
    """Avsändaren är en inställning: utan den finns ingen adress att skicka från, och inget
    faller tillbaka på en annan avsändare."""
    supportadress(varde)
    provider = _Skickare()
    with pytest.raises(SupportadressSaknas):
        await skicka_kundsvar(_lager(), _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade == []


async def test_kundsvar_bara_adressen_i_installningen_racker(supportadress):
    supportadress("support@snajp.test")
    provider = _Skickare()
    await skicka_kundsvar(_lager(), _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade[0]["from_email"] == "support@snajp.test"
    assert provider.skickade[0]["from_name"] == ""


async def test_kundsvar_testmejl_skickas_aldrig():
    provider = _Skickare()
    notering = await skicka_kundsvar(
        _lager(), _mejl(provider="mock"), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert notering == NOT_TESTMEJL and provider.skickade == []


async def test_kundsvar_utan_sandvag_ar_simulerat():
    provider = _Simulerad()
    notering = await skicka_kundsvar(
        _lager(), _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert notering == NOT_SIMULERAT and provider.skickade == []


async def test_kundsvar_begransad_behandling_skickar_inget():
    lager = _lager()
    lager.behandlingsbegransningar.append({"email": "KIM@exempelbolaget.test", "havd_at": None})
    provider = _Skickare()
    with pytest.raises(BegransadMottagare):
        await skicka_kundsvar(lager, _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade == []


async def test_kundsvar_misslyckad_sandning_kastar():
    provider = _Skickare(spricker=True)
    with pytest.raises(SandningsFel):
        await skicka_kundsvar(_lager(), _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)


@pytest.mark.parametrize("lage", ["envags", "tvavags"])
async def test_kundsvar_i_en_spegel_av_produktionen_skickas_inget(lage):
    """Development speglar produktionen och bär mains riktiga användare. Bron kan nås där (en
    inkorg kopplad i development, Hämta eller en omkörning), men svaret går aldrig ut därifrån:
    bron står kvar hos en människa, oavbockad, och utskicket provas i main."""
    lager = _lager()

    async def spegel():
        return {"lage": lage}

    lager.spegel_info = spegel  # type: ignore[method-assign]
    provider = _Skickare()
    with pytest.raises(SandningsFel):
        await skicka_kundsvar(lager, _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade == []


async def test_kundsvar_nar_spegelmarkoren_inte_gar_att_lasa_skickas_inget():
    lager = _lager()

    async def faller():
        raise RuntimeError("databasen svarar inte")

    lager.spegel_info = faller  # type: ignore[method-assign]
    provider = _Skickare()
    with pytest.raises(SandningsFel):
        await skicka_kundsvar(lager, _mejl(), user_id=KIM, tenant_id=SNAJP, content="Hej!", provider=provider)
    assert provider.skickade == []
