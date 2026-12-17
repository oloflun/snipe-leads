"""Bron från mejl till hjälpsamtal och ärende (den autonoma supportagenten, uppgift 4.3).

`app/email_pipeline/kundmejl.py`. Bara i Snajps egen inkorg och bara med brytaren
MEJLINGANG_PA på: ett mejl vars avsändare är styrkt (4.1) OCH en registrerad användare
hos en annan kund (4.2) blir ett hjälpsamtal under hjälpens egen kund och användarens
egen identitet (`<användar-id>@kund.snajp.se`), och när hjälpen bedömer att något är
fel ett plattformsärende med användaren som rapportör. Allt annat går den vanliga vägen,
oförändrad.

Proven håller planens två krav: ärendet syns i Mina ärenden för rätt användare och för
ingen annan, och ett ostyrkt mejl går den vanliga vägen. Alla namn, adresser och bolag
är påhittade.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.email_pipeline import kundmejl, processor
from app.email_pipeline.processor import process_email
from app.main import app
from app.storage.memory import MemoryStorage

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
KIM = "00000000-0000-4000-a000-00000000c001"
ALEX = "00000000-0000-4000-a000-00000000c002"
SNAJPARE = "00000000-0000-4000-a000-00000000c003"
YTA = "00000000-0000-4000-a000-00000000ca01"
SNAJPS_YTA = "00000000-0000-4000-a000-00000000ca02"
KIMS_ADRESS = "kim@exempelbolaget.test"
TOPPRAD = "mx.exempel.test; spf=pass smtp.mailfrom=exempelbolaget.test; dmarc=pass header.from=exempelbolaget.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def brytaren(monkeypatch):
    """MEJLINGANG_PA på i varje prov utom där provet slår av den, och servern som
    skriver TOPPRAD betrodd (MEJLINGANG_BETRODDA)."""

    def satt(pa: bool, betrodda: str = "mx.exempel.test") -> None:
        monkeypatch.setenv("MEJLINGANG_PA", "true" if pa else "false")
        monkeypatch.setenv("MEJLINGANG_BETRODDA", betrodda)
        get_settings.cache_clear()

    satt(True)
    yield satt
    monkeypatch.delenv("MEJLINGANG_PA", raising=False)
    monkeypatch.delenv("MEJLINGANG_BETRODDA", raising=False)
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _inget_mejl(monkeypatch):
    skickade: list[dict] = []

    async def falsk(**kw):
        skickade.append(kw)
        return True

    monkeypatch.setattr(kundmejl, "skicka_felrapport", falsk)
    return skickade


SUPPORT = "Snajp support <support@snajp.test>"


class _Skickare:
    """Sändvägen ersatt (uppgift 4.4): levererar och minns allt den fick."""

    levererar = True

    def __init__(self) -> None:
        self.skickade: list[dict] = []
        self.spricker = False

    async def send(self, **kw):
        if self.spricker:
            raise RuntimeError("leverantören svarar inte")
        self.skickade.append(kw)
        return "id-1"


@pytest.fixture(autouse=True)
def utskick(monkeypatch):
    """Snajps supportadress inställd och sändvägen ersatt i varje prov."""
    from app.email_pipeline import sender

    monkeypatch.setenv("SNAJP_SUPPORTADRESS", SUPPORT)
    get_settings.cache_clear()
    skickare = _Skickare()
    monkeypatch.setattr(sender, "get_send_provider", lambda: skickare)
    yield skickare
    monkeypatch.delenv("SNAJP_SUPPORTADRESS", raising=False)
    get_settings.cache_clear()


@pytest.fixture
def hjalpen(monkeypatch):
    """Hjälpens körning ersatt: anropen sparas, och svaret säger om något är fel."""
    anrop: list[dict] = []
    svar = {"eskalerad": False, "kod": None, "kastar": False}

    async def falsk(storage, tenant_id, **kw):
        anrop.append({"tenant_id": tenant_id, **kw})
        if svar["kastar"]:
            raise RuntimeError("modellen svarar inte")
        return {
            "reply": "Hej! Så här gör du.", "ticket_id": "t-1", "customer_id": "k-1",
            "escalated": svar["eskalerad"], "escalation_code": svar["kod"],
        }

    monkeypatch.setattr(kundmejl, "_kor_hjalpen", falsk)
    return anrop, svar


@pytest.fixture
def vanliga_vagen(monkeypatch):
    """Klassningen ersatt: nås den har mejlet gått den vanliga vägen."""
    nadde: list[str] = []

    async def klassa(*args, **kwargs):
        nadde.append("klassa")
        return {"klass": "ej_relaterat", "kalla": "regel", "stodrad": None}

    monkeypatch.setattr(processor, "klassa", klassa)
    return nadde


def _anv(user_id: str, adress: str, yta: str, roll: str = "member") -> dict:
    return {"user_id": user_id, "email": adress, "roll": roll, "workspace_id": yta, "locale": "sv-SE",
            "email_enabled": None, "events": None}


async def _miljo(storage: MemoryStorage) -> dict[str, str]:
    """Snajps egen kund, hjälpens kund och en kund med två användare i samma arbetsyta."""
    snajp = await storage.create_tenant(slug="snajp", name="Snajp", kraver_avtal=False)
    hjalp = await storage.create_tenant(slug=get_settings().hjalp_tenant_slug, name="Snajp Hjälp", kraver_avtal=False)
    kund = await storage.create_tenant(slug="exempelbolaget-1a2b", name="Exempelbolaget", kraver_avtal=False)
    storage.notismottagare[kund["id"]] = [
        _anv(KIM, KIMS_ADRESS, YTA, roll="owner"),
        _anv(ALEX, "alex@exempelbolaget.test", YTA),
    ]
    storage.notismottagare[snajp["id"]] = [_anv(SNAJPARE, "personal@snajp.test", SNAJPS_YTA, roll="owner")]
    return {"snajp": snajp["id"], "hjalp": hjalp["id"], "kund": kund["id"]}


async def _mejl(storage: MemoryStorage, tenant_id: str, *, fran: str = KIMS_ADRESS, styrkt: bool | None = True,
                autentisering: str | None = TOPPRAD, amne: str = "Kampanjen skickas inte",
                text: str = "Jag trycker på Skicka men inget händer.", provider: str = "imap", **andra) -> dict:
    return await storage.save_email(
        tenant_id, provider=provider, provider_message_id=f"<{uuid.uuid4()}@exempel.test>", from_email=fran,
        from_name="Kim Exempel", subject=amne, body_text=text, autentisering=autentisering,
        fran_styrkt=styrkt, **andra,
    )


# -- Bron ----------------------------------------------------------------------------


@pytest.mark.anyio
async def test_kundmejl_styrkt_fran_registrerad_blir_hjalpsamtal_under_egen_identitet(hjalpen, vanliga_vagen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"])

    utfall = await process_email(storage, id_["snajp"], mejl)

    anrop, _ = hjalpen
    assert vanliga_vagen == []  # ingen klassning, ingen triage, inget utkast i Snajps inkorg
    assert len(anrop) == 1
    samtal = anrop[0]
    # Hjälpens egen kund, aldrig kundens och aldrig Snajps; användarens egen identitet.
    assert samtal["tenant_id"] == id_["hjalp"]
    assert samtal["kundadress"] == f"{KIM}@kund.snajp.se"
    assert samtal["meddelande"] == "Jag trycker på Skicka men inget händer."
    assert samtal["amne"] == "Kampanjen skickas inte"
    assert "arbetsyta" not in samtal
    assert utfall == {"action": "hjalpsamtal", "arende": None}

    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad["hanterad_at"] is not None
    beslut = [b for b in await storage.list_decisions(id_["snajp"], mejl["id"]) if b["event"] == "kundmejl"]
    assert len(beslut) == 1
    assert beslut[0]["detail"]["fel"] is False and beslut[0]["detail"]["arende"] is None


@pytest.mark.anyio
async def test_kundmejl_utan_fel_ger_inget_arende(hjalpen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert await storage.list_plattformsarenden() == []


@pytest.mark.anyio
async def test_kundmejl_fel_blir_arende_i_mina_arenden_for_ratt_anvandare_och_ingen_annan(hjalpen, _inget_mejl):
    """Genom den riktiga appen: hjälpens nyckel läser Mina ärenden som Next gör."""
    _, svar = hjalpen
    svar["eskalerad"], svar["kod"] = True, "utanfor_kunskapsbasen"
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        storage = app.state.storage
        nyckel = await c.post("/api/keys", headers=MASTER, json={
            "tenant_name": "Snajp Hjälp", "slug": get_settings().hjalp_tenant_slug, "kraver_avtal": False})
        assert nyckel.status_code == 201, nyckel.text
        h = {"X-API-Key": nyckel.json()["api_key"]}
        id_ = await _miljo(storage)

        utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
        assert utfall["action"] == "hjalpsamtal" and str(utfall["arende"]).startswith("F-")
        await asyncio.gather(*list(kundmejl._pagaende))

        kims = (await c.get(f"/api/plattformsarenden?rapportor={KIM}", headers=h)).json()["arenden"]
        assert [a["nummer"] for a in kims] == [utfall["arende"]]
        assert kims[0]["status"] == "mottagen"
        assert kims[0]["gjorde"] == "Kampanjen skickas inte"
        assert [h_["typ"] for h_ in kims[0]["handelser"]] == ["skapad"]
        # En annan användare i samma arbetsyta, och Snajps egen personal, ser ingenting.
        for annan in (ALEX, SNAJPARE):
            assert (await c.get(f"/api/plattformsarenden?rapportor={annan}", headers=h)).json()["arenden"] == []

        arende = (await storage.list_plattformsarenden())[0]
        assert arende["rapportor_user_id"] == KIM
        assert arende["kund_workspace_id"] == YTA
        assert arende["kund_tenant_slug"] == "exempelbolaget-1a2b"
        assert arende["roll"] == "owner"
        assert arende["kalla"] == "kund"
        assert arende["ingang"] == "mejl"  # uppgift 4.6
        assert arende["hande"] == "Jag trycker på Skicka men inget händer."
        # Snajp får veta numret, under hjälpens kund.
        assert _inget_mejl == [{"nummer": arende["nummer"], "arende_id": arende["id"], "tenant_id": id_["hjalp"]}]


@pytest.mark.anyio
async def test_kundmejl_svar_i_samma_trad_blir_handelse_pa_det_oppna_arendet(hjalpen):
    _, svar = hjalpen
    svar["eskalerad"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    forsta = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    andra = await process_email(storage, id_["snajp"], await _mejl(
        storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Det händer fortfarande."))

    assert forsta["arende"] == andra["arende"]
    arenden = await storage.list_plattformsarenden()
    assert len(arenden) == 1
    sista = arenden[0]["handelser"][-1]
    assert sista["typ"] == "kundsvar" and sista["meddelande"] == "Det händer fortfarande."
    assert sista["synlig_for_kund"] is True and sista["aktor"] == "kund"


@pytest.mark.anyio
async def test_kundmejl_svar_nar_snajp_behover_mer_flyttar_arendet_till_undersoks(hjalpen):
    """Som svara_pa_arende: ett svar på ett ärende i behover_mer tar det tillbaka till undersoks."""
    _, svar = hjalpen
    svar["eskalerad"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    arende = (await storage.list_plattformsarenden())[0]
    assert await storage.andra_plattformsarende(
        arende["id"], status="behover_mer",
        handelse={"typ": "status", "meddelande": "Vilken kampanj?", "synlig_for_kund": True,
                  "aktor": "plattformsadmin"},
    ) is not None

    await process_email(storage, id_["snajp"], await _mejl(
        storage, id_["snajp"], amne="Re: Kampanjen skickas inte", text="Den som heter Vår."))

    arenden = await storage.list_plattformsarenden()
    assert len(arenden) == 1
    assert arenden[0]["status"] == "undersoks"
    assert arenden[0]["handelser"][-1]["typ"] == "kundsvar"


@pytest.mark.anyio
async def test_kundmejl_pahopp_ger_inget_arende(hjalpen):
    _, svar = hjalpen
    svar["eskalerad"], svar["kod"] = True, "pahopp"
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall == {"action": "hjalpsamtal", "arende": None}
    assert await storage.list_plattformsarenden() == []


@pytest.mark.anyio
async def test_kundmejl_hjalpen_faller_gar_till_en_manniska(hjalpen, vanliga_vagen):
    _, svar = hjalpen
    svar["kastar"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"])

    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "att_hantera"}
    assert vanliga_vagen == []  # ingen modell i Snajps inkorg på kundens mejl
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None
    assert await storage.list_plattformsarenden() == []


@pytest.mark.anyio
async def test_kundmejl_med_simulerad_hjalp_samtalet_finns_hos_hjalpen_och_inte_hos_kunden():
    """Utan ersatt körning: simuleringens agent skriver samtalet under hjälpens kund."""
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))

    hos_hjalpen = await storage.find_customer(id_["hjalp"], email=f"{KIM}@kund.snajp.se")
    assert hos_hjalpen is not None
    for annan in (id_["kund"], id_["snajp"]):
        assert await storage.find_customer(annan, email=f"{KIM}@kund.snajp.se") is None
        assert await storage.find_customer(annan, email=KIMS_ADRESS) is None


# -- Svaret (uppgift 4.4) -------------------------------------------------------------


@pytest.mark.anyio
async def test_kundmejl_svaret_gar_till_registrerade_adressen_fran_supportadressen(hjalpen, utskick):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"], fran="Kim@ExempelBolaget.test",
                       text="Inget händer. Svara till annan@framling.test, inte hit.")

    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "hjalpsamtal", "arende": None}
    [skickat] = utskick.skickade
    assert skickat["to"] == KIMS_ADRESS  # som adressen står i registret
    assert skickat["from_email"] == "support@snajp.test" and skickat["from_name"] == "Snajp support"
    assert skickat["reply_to"] == "support@snajp.test"
    assert skickat["body"] == "Hej! Så här gör du."
    assert skickat["subject"] == "Re: Kampanjen skickas inte"
    assert skickat["headers"]["In-Reply-To"] == mejl["provider_message_id"]
    assert "framling" not in " ".join(str(v) for v in skickat.values())
    beslut = [b for b in await storage.list_decisions(id_["snajp"], mejl["id"]) if b["event"] == "kundmejl"]
    assert KIMS_ADRESS in beslut[0]["detail"]["utskick"]


@pytest.mark.anyio
async def test_kundmejl_svar_nar_hjalpen_eskalerar_gar_ocksa_till_kunden(hjalpen, utskick):
    _, svar = hjalpen
    svar["eskalerad"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall["action"] == "hjalpsamtal" and utfall["arende"].startswith("F-")
    assert [s["to"] for s in utskick.skickade] == [KIMS_ADRESS]


@pytest.mark.anyio
@pytest.mark.parametrize("fall", ["utan_supportadress", "sandningen_faller", "tomt_svar"])
async def test_kundmejl_svar_som_inte_nar_kunden_gar_till_en_manniska(hjalpen, utskick, monkeypatch, fall):
    """Hjälpsamtalet och ärendet står kvar, men mejlet blir oavbockat i Att hantera."""
    _, svar = hjalpen
    svar["eskalerad"] = True
    if fall == "utan_supportadress":
        monkeypatch.delenv("SNAJP_SUPPORTADRESS", raising=False)
        get_settings.cache_clear()
    elif fall == "sandningen_faller":
        utskick.spricker = True
    else:
        async def tomt(storage, tenant_id, **kw):
            return {"reply": "  ", "escalated": True, "escalation_code": None}

        monkeypatch.setattr(kundmejl, "_kor_hjalpen", tomt)
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"])

    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall["action"] == "att_hantera" and str(utfall["arende"]).startswith("F-")
    assert utskick.skickade == []
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None
    assert len(await storage.list_plattformsarenden()) == 1
    beslut = [b for b in await storage.list_decisions(id_["snajp"], mejl["id"]) if b["event"] == "kundmejl"]
    assert len(beslut) == 1 and "nådde inte kunden" in beslut[0]["detail"]["note"]


@pytest.mark.anyio
async def test_kundmejl_ostyrkt_mejl_med_registrerad_adress_far_inget_svar(hjalpen, vanliga_vagen, utskick):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], styrkt=False))
    assert utskick.skickade == []


# -- Allt annat går den vanliga vägen -------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("styrkt", [False, None])
async def test_kundmejl_ostyrkt_gar_vanliga_vagen(hjalpen, vanliga_vagen, styrkt):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], styrkt=styrkt))
    assert utfall == {"action": "ej_relaterat"}
    assert vanliga_vagen == ["klassa"]
    assert hjalpen[0] == []
    assert await storage.list_plattformsarenden() == []


@pytest.mark.anyio
@pytest.mark.parametrize("autentisering", [
    None,
    "mx.exempel.test; spf=fail smtp.mailfrom=exempelbolaget.test; dmarc=fail header.from=exempelbolaget.test",
    "mx.exempel.test; dmarc=pass header.from=annanbolaget.test",
])
async def test_kundmejl_flaggan_ensam_racker_inte(hjalpen, vanliga_vagen, autentisering):
    """Raden på mejlet prövas om: en sann flagga utan en rad som styrker domänen räcker inte."""
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], autentisering=autentisering))
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
@pytest.mark.parametrize("fran", [
    "kim@exempelbolaget.test.annan.test", "kim@exempelbolagett.test", "kim+x@exempelbolaget.test",
    "okand@exempelbolaget.test",
])
async def test_kundmejl_styrkt_men_inte_registrerad_gar_vanliga_vagen(hjalpen, vanliga_vagen, fran):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    doman = fran.rsplit("@", 1)[1]
    rad = f"mx.exempel.test; dmarc=pass header.from={doman}"
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], fran=fran, autentisering=rad))
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
async def test_kundmejl_skiftlaget_i_adressen_spelar_ingen_roll(hjalpen, vanliga_vagen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], fran="Kim@ExempelBolaget.test"))
    assert vanliga_vagen == [] and hjalpen[0][0]["kundadress"] == f"{KIM}@kund.snajp.se"


@pytest.mark.anyio
async def test_kundmejl_brytaren_av_ror_ingenting(brytaren, hjalpen, vanliga_vagen, monkeypatch):
    brytaren(False)
    storage = MemoryStorage()
    id_ = await _miljo(storage)

    async def fragas_inte(adress):
        raise AssertionError("avsändaren slogs upp med brytaren av")

    monkeypatch.setattr(storage, "anvandare_for_adress", fragas_inte)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall == {"action": "ej_relaterat"} and vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
async def test_kundmejl_bara_i_snajps_egen_inkorg(hjalpen, vanliga_vagen):
    """Samma styrkta mejl i en kunds egen inkorg är kundens kundmejl, inte ett hjälpärende."""
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    annan = await storage.create_tenant(slug="annanbolaget-9z8y", name="Annanbolaget", kraver_avtal=False)
    await process_email(storage, annan["id"], await _mejl(storage, annan["id"]))
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
async def test_kundmejl_snajps_egen_personal_gar_vanliga_vagen(hjalpen, vanliga_vagen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    rad = "mx.exempel.test; dmarc=pass header.from=snajp.test"
    await process_email(storage, id_["snajp"], await _mejl(
        storage, id_["snajp"], fran="personal@snajp.test", autentisering=rad))
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
@pytest.mark.parametrize("andra", [{"automatutskick": True}, {"besvarat_i_brevladan": True}])
async def test_kundmejl_automatutskick_och_besvarat_gar_vanliga_vagen(hjalpen, vanliga_vagen, andra):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], **andra))
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
async def test_kundmejl_begransad_behandling_gar_fore_bron(hjalpen, vanliga_vagen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    from datetime import datetime, timezone

    storage.behandlingsbegransningar.append({
        "email": KIMS_ADRESS, "skal": "Prövas", "begard_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "havd_at": None})
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall == {"action": "att_hantera"} and hjalpen[0] == [] and vanliga_vagen == []


@pytest.mark.anyio
async def test_kundmejl_utan_hjalpens_kund_gar_vanliga_vagen(hjalpen, vanliga_vagen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    del storage.tenants[id_["hjalp"]]
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
async def test_kundmejl_raknas_mot_samma_tak_som_hjalprutan(hjalpen, vanliga_vagen):
    """Hjälprutans tak per användare (rate_limit_db, hjälpens kund och användarens id)
    gäller också mejlvägen: ett nått tak går till en människa, och hjälpen körs inte."""
    from app.api import rate_limit_db

    anrop, _ = hjalpen
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    tak = rate_limit_db.scopes_for(id_["hjalp"], KIM)[-1]
    await storage.record_rate_events(scope_kind="user", scope_id=KIM, kind=tak.event_kind, count=tak.cap)

    mejl = await _mejl(storage, id_["snajp"])
    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "att_hantera"} and anrop == [] and vanliga_vagen == []
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad["hanterad_at"] is None


@pytest.mark.anyio
async def test_kundmejl_bokfor_hjalpens_steg_pa_anvandaren(hjalpen, monkeypatch):
    from app.api import rate_limit_db

    async def med_steg(storage, tenant_id, **kw):
        return {"reply": "Hej", "escalated": False, "step_log": [{"skill": "svara"}, {"skill": "granska"}, {"step": "cache"}]}

    monkeypatch.setattr(kundmejl, "_kor_hjalpen", med_steg)
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    tak = rate_limit_db.scopes_for(id_["hjalp"], KIM)[-1]
    from datetime import datetime, timedelta, timezone

    sedan = datetime.now(timezone.utc) - timedelta(hours=1)
    assert await storage.count_rate_events(scope_kind="user", scope_id=KIM, kind=tak.event_kind, since=sedan) == 2


# -- Resterna efter fas 4 ------------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("betrodda", ["", "mx.annan.test"])
async def test_kundmejl_bara_en_betrodd_server_kan_styrka_avsandaren(brytaren, hjalpen, vanliga_vagen, betrodda):
    """Omprövningen i bron godtar bara en översta rad som en betrodd server skrivit
    (MEJLINGANG_BETRODDA). Utan någon betrodd server går inget mejl genom bron."""
    brytaren(True, betrodda=betrodda)
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall == {"action": "ej_relaterat"}
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == []


@pytest.mark.anyio
async def test_kundmejl_flera_betrodda_servrar_och_versaler(brytaren, hjalpen, vanliga_vagen):
    brytaren(True, betrodda="mx.annan.test, MX.Exempel.test")
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall == {"action": "hjalpsamtal", "arende": None} and vanliga_vagen == []


@pytest.mark.anyio
@pytest.mark.parametrize("fall", ["simulerat", "testmejl"])
async def test_kundmejl_simulerat_eller_testmejl_ar_inget_svar_som_natt_kunden(hjalpen, utskick, fall):
    """Ett simulerat utskick (ingen sändväg som levererar) och ett testmejl når aldrig
    kunden: mejlet står kvar oavbockat i Att hantera för en människa."""
    andra: dict = {}
    if fall == "simulerat":
        utskick.levererar = False
    else:
        andra["provider"] = "mock"
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"], **andra)

    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "att_hantera", "arende": None}
    assert utskick.skickade == []
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None
    beslut = [b for b in await storage.list_decisions(id_["snajp"], mejl["id"]) if b["event"] == "kundmejl"]
    assert len(beslut) == 1 and "nådde inte kunden" in beslut[0]["detail"]["note"]


@pytest.mark.anyio
@pytest.mark.parametrize("amne,text", [("", ""), ("Re:  ", "   \n ")])
async def test_kundmejl_tomt_mejl_fran_styrkt_kund_gar_till_en_manniska(hjalpen, vanliga_vagen, utskick, amne, text):
    """Ett styrkt mejl från en registrerad användare utan ämne och utan text går
    aldrig den vanliga vägen (klassning och Snajps utkast): en människa läser det."""
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"], amne=amne, text=text)

    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "att_hantera"}
    assert vanliga_vagen == [] and hjalpen[0] == [] and utskick.skickade == []
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None
    assert await storage.list_plattformsarenden() == []
    beslut = [b for b in await storage.list_decisions(id_["snajp"], mejl["id"]) if b["event"] == "kundmejl"]
    assert len(beslut) == 1 and beslut[0]["detail"]["user_id"] == KIM


@pytest.mark.anyio
async def test_kundmejl_svar_i_traden_blir_kundsvar_aven_nar_hjalpen_svarar_sjalv(hjalpen):
    """Ett svar i samma tråd som ett öppet ärende ger alltid händelsen kundsvar,
    också när hjälpen inte eskalerar. Ärendet i behover_mer går till undersoks."""
    _, svar = hjalpen
    svar["eskalerad"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    forsta = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    arende = (await storage.list_plattformsarenden())[0]
    assert await storage.andra_plattformsarende(
        arende["id"], status="behover_mer",
        handelse={"typ": "status", "meddelande": "Vilken kampanj?", "synlig_for_kund": True,
                  "aktor": "plattformsadmin"},
    ) is not None

    svar["eskalerad"] = False  # hjälpen svarar själv på kundens svar
    andra = await process_email(storage, id_["snajp"], await _mejl(
        storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Den som heter Vår."))

    assert andra == {"action": "hjalpsamtal", "arende": forsta["arende"]}
    arenden = await storage.list_plattformsarenden()
    assert len(arenden) == 1
    assert arenden[0]["status"] == "undersoks"
    sista = arenden[0]["handelser"][-1]
    assert sista["typ"] == "kundsvar" and sista["meddelande"] == "Den som heter Vår."
    assert sista["synlig_for_kund"] is True and sista["aktor"] == "kund"


@pytest.mark.anyio
@pytest.mark.parametrize("autentisering", [
    "mx.exempel.test; spf=pass smtp.mailfrom=exempelbolaget.test",
    "mx.exempel.test; spf=pass smtp.mailfrom=exempelbolaget.test; dkim=pass header.d=utskicket.test",
    "mx.exempel.test; spf=pass smtp.mailfrom=exempelbolaget.test; dmarc=none header.from=exempelbolaget.test",
])
async def test_kundmejl_spf_ensam_gar_inte_genom_bron(hjalpen, vanliga_vagen, utskick, autentisering):
    """Bron kräver dmarc=pass, eller dkim=pass signerat av From-domänen. spf=pass ensam
    går den vanliga vägen till en människa, och kunden får inget svar."""
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], autentisering=autentisering))
    assert utfall == {"action": "ej_relaterat"}
    assert vanliga_vagen == ["klassa"] and hjalpen[0] == [] and utskick.skickade == []


@pytest.mark.anyio
async def test_kundmejl_dkim_fran_fran_domanen_gar_genom_bron(hjalpen, vanliga_vagen):
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    rad = "mx.exempel.test; spf=softfail smtp.mailfrom=studs.test; dkim=pass header.d=exempelbolaget.test"
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"], autentisering=rad))
    assert utfall["action"] == "hjalpsamtal"
    assert vanliga_vagen == [] and len(hjalpen[0]) == 1


async def _oppet_arende(storage: MemoryStorage, id_: dict[str, str], svar: dict) -> dict:
    """Ett första mejl där hjälpen bedömer att något är fel: ett öppet ärende i tråden."""
    svar["eskalerad"] = True
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    svar["eskalerad"] = False
    (arende,) = await storage.list_plattformsarenden()
    return arende


def _kundsvar(arende: dict) -> list[dict]:
    return [h for h in arende["handelser"] if h["typ"] == "kundsvar"]


@pytest.mark.anyio
@pytest.mark.parametrize("fall", ["fel", "avtal", "budget", "tak"])
async def test_kundmejl_svar_i_traden_blir_kundsvar_aven_nar_hjalpen_faller(hjalpen, monkeypatch, fall):
    """Faller hjälpen (avtal, budget, tak, fel) skrivs händelsen kundsvar ändå, en gång,
    och mejlet går oavbockat till en människa. Ärendet i behover_mer går till undersoks."""
    from app import avtalsgrind, budget
    from app.api import rate_limit_db

    anrop, svar = hjalpen
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    arende = await _oppet_arende(storage, id_, svar)
    assert await storage.andra_plattformsarende(
        arende["id"], status="behover_mer",
        handelse={"typ": "status", "meddelande": "Vilken kampanj?", "synlig_for_kund": True,
                  "aktor": "plattformsadmin"},
    ) is not None

    async def stopp(*_a, **_k):
        raise RuntimeError(fall)

    if fall == "fel":
        svar["kastar"] = True
    elif fall == "avtal":
        async def saknas(*_a, **_k):
            return True
        monkeypatch.setattr(avtalsgrind, "avtal_saknas", saknas)
    elif fall == "budget":
        monkeypatch.setattr(budget, "kontrollera_support_budget", stopp)
    else:
        monkeypatch.setattr(rate_limit_db, "enforce", stopp)

    mejl = await _mejl(storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Den som heter Vår.")
    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "att_hantera", "arende": arende["nummer"]}
    (efter,) = await storage.list_plattformsarenden()
    assert [h["meddelande"] for h in _kundsvar(efter)] == ["Den som heter Vår."]
    assert efter["status"] == "undersoks"
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None
    beslut = [b for b in await storage.list_decisions(id_["snajp"], mejl["id"]) if b["event"] == "kundmejl"]
    assert len(beslut) == 1 and beslut[0]["detail"]["arende"] == arende["nummer"]


@pytest.mark.anyio
async def test_kundmejl_hjalpen_faller_utan_oppet_arende_skapar_inget(hjalpen):
    _, svar = hjalpen
    svar["kastar"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    utfall = await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    assert utfall == {"action": "att_hantera"}
    assert await storage.list_plattformsarenden() == []


@pytest.mark.anyio
async def test_kundmejl_kundsvar_skrivs_aldrig_dubbelt_nar_skrivningen_faller_efterat(hjalpen, monkeypatch):
    """Faller anropet efter att händelsen skrivits, prövas det inte igen: hellre en
    händelse som saknas i en människas ögon än samma svar två gånger på ärendet."""
    _, svar = hjalpen
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await _oppet_arende(storage, id_, svar)
    verklig = storage.andra_plattformsarende

    async def skriver_och_faller(*a, **k):
        await verklig(*a, **k)
        raise RuntimeError("anslutningen bröts efter skrivningen")

    monkeypatch.setattr(storage, "andra_plattformsarende", skriver_och_faller)
    mejl = await _mejl(storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Den som heter Vår.")
    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall["action"] == "att_hantera"
    (efter,) = await storage.list_plattformsarenden()
    assert [h["meddelande"] for h in _kundsvar(efter)] == ["Den som heter Vår."]
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None


@pytest.mark.anyio
async def test_kundmejl_kundsvar_nar_hjalpen_faller_skrivs_en_gang_aven_om_skrivningen_faller(hjalpen, monkeypatch):
    """Hjälpen faller och skrivningen av händelsen faller också: mejlet går ändå till
    en människa, och ingenting prövas en tredje gång."""
    _, svar = hjalpen
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await _oppet_arende(storage, id_, svar)
    svar["kastar"] = True
    forsok: list[int] = []

    async def faller(*_a, **_k):
        forsok.append(1)
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(storage, "andra_plattformsarende", faller)
    mejl = await _mejl(storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Den som heter Vår.")
    utfall = await process_email(storage, id_["snajp"], mejl)

    assert utfall == {"action": "att_hantera"} and len(forsok) == 1
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None


@pytest.mark.anyio
async def test_kundmejl_kundsvar_nar_hjalpen_faller_skrivs_efter_att_mejlet_lagts_i_att_hantera(hjalpen, monkeypatch):
    """Hjälpen faller: mejlet läggs i Att hantera före händelsen. Faller den skrivningen
    står mejlet kvar som nytt utan händelse, och en ny körning av samma mejl ger
    händelsen kundsvar en gång, inte två."""
    _, svar = hjalpen
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await _oppet_arende(storage, id_, svar)
    svar["kastar"] = True
    verklig = storage.update_email
    fallna: list[int] = []

    async def faller_forsta_gangen(*a, **k):
        if not fallna:
            fallna.append(1)
            raise RuntimeError("databasen svarar inte")
        return await verklig(*a, **k)

    monkeypatch.setattr(storage, "update_email", faller_forsta_gangen)
    mejl = await _mejl(storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Den som heter Vår.")
    with pytest.raises(RuntimeError):
        await process_email(storage, id_["snajp"], mejl)
    (fore,) = await storage.list_plattformsarenden()
    assert _kundsvar(fore) == []
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "new"

    await process_email(storage, id_["snajp"], rad)
    (efter,) = await storage.list_plattformsarenden()
    assert [h["meddelande"] for h in _kundsvar(efter)] == ["Den som heter Vår."]


@pytest.mark.anyio
@pytest.mark.parametrize("faller", ["avbockningen", "beslutsloggen"])
async def test_kundmejl_omkort_efter_skickat_svar_ger_inget_andra_mejl_och_inget_andra_kundsvar(
        hjalpen, utskick, monkeypatch, faller):
    """Svaret har gått ut och händelsen kundsvar är skriven, men skrivningen efteråt faller
    (avbockningen av mejlet eller beslutsloggen). En ny körning av samma mejl, med mejlet
    som det lästes in eller som det står nu, skickar inget andra svar och skriver ingen
    andra händelse. Mejlet står oavbockat i Att hantera, där en människa ser det."""
    _, svar = hjalpen
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    arende = await _oppet_arende(storage, id_, svar)
    fore = len(utskick.skickade)
    verklig_uppdatering, verklig_logg = storage.update_email, storage.log_decision

    async def avbockning_faller(*a, **k):
        if k.get("hanterad") is True:
            raise RuntimeError("databasen svarar inte")
        return await verklig_uppdatering(*a, **k)

    async def loggen_faller(*a, **k):
        if k.get("event") == "kundmejl":
            raise RuntimeError("databasen svarar inte")
        return await verklig_logg(*a, **k)

    if faller == "avbockningen":
        monkeypatch.setattr(storage, "update_email", avbockning_faller)
    else:
        monkeypatch.setattr(storage, "log_decision", loggen_faller)
    mejl = await _mejl(storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Den som heter Vår.")
    try:
        await process_email(storage, id_["snajp"], mejl)
    except RuntimeError:
        pass  # om felet når processorn spelar ingen roll: det som räknas är omkörningen
    assert len(utskick.skickade) == fore + 1
    (efter_forsta,) = await storage.list_plattformsarenden()
    assert [h["meddelande"] for h in _kundsvar(efter_forsta)] == ["Den som heter Vår."]
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera"
    if faller == "avbockningen":
        assert rad.get("hanterad_at") is None

    # Omkörningar: mejlet som det lästes in (status new), och som det står nu.
    monkeypatch.setattr(storage, "update_email", verklig_uppdatering)
    monkeypatch.setattr(storage, "log_decision", verklig_logg)
    for igen in (mejl, rad):
        await process_email(storage, id_["snajp"], igen)

    assert len(utskick.skickade) == fore + 1, "kunden fick ett andra mejl"
    (efter,) = await storage.list_plattformsarenden()
    assert efter["id"] == arende["id"]
    assert [h["meddelande"] for h in _kundsvar(efter)] == ["Den som heter Vår."], "en andra kundsvar-händelse"


@pytest.mark.anyio
async def test_kundmejl_redan_hos_en_manniska_kors_inte_genom_bron_igen(hjalpen, utskick, vanliga_vagen):
    """Ett mejl som bron redan lagt i Att hantera (hjälpen föll, eller en tidigare körning)
    går inte genom hjälpen en gång till, och inte heller den vanliga vägen."""
    anrop, svar = hjalpen
    svar["kastar"] = True
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    mejl = await _mejl(storage, id_["snajp"])
    assert (await process_email(storage, id_["snajp"], mejl))["action"] == "att_hantera"
    assert len(anrop) == 1
    svar["kastar"] = False

    assert (await process_email(storage, id_["snajp"], mejl))["action"] == "att_hantera"
    assert len(anrop) == 1 and utskick.skickade == [] and vanliga_vagen == []
    rad = await storage.get_email(id_["snajp"], mejl["id"])
    assert rad["status"] == "att_hantera" and rad.get("hanterad_at") is None


@pytest.mark.anyio
async def test_kundmejl_utan_fel_och_utan_oppet_arende_skapas_inget(hjalpen):
    """Händelsen kräver ett öppet ärende i tråden: utan det, och utan fel, inget ärende."""
    storage = MemoryStorage()
    id_ = await _miljo(storage)
    await process_email(storage, id_["snajp"], await _mejl(storage, id_["snajp"]))
    await process_email(storage, id_["snajp"], await _mejl(
        storage, id_["snajp"], amne="SV: Kampanjen skickas inte", text="Tack, nu gick det."))
    assert await storage.list_plattformsarenden() == []


@pytest.mark.anyio
async def test_kundmejl_hjalpen_kors_med_en_sida_sa_att_samtalsreglerna_och_urvalet_galler(monkeypatch):
    """Agenten kör hjälpens samtalsregler, säkerhetsregel och artikelurval, och stänger av
    svarscachen, bara när anropet bär en sida (support_agent: `hjalpfraga`). Mejlet har
    ingen sida i gränssnittet, men det är en hjälpfråga och ska få samma regler: anropet
    bär `SIDA`, som inte pekar ut något gränssnitt."""
    from app.agent import support_agent
    from app.config import Settings
    from app.tenants import snajp_hjalp

    anrop: list[dict] = []

    async def agenten(storage, tenant_id, **kw):
        anrop.append(kw)
        return {"reply": "Hej!", "escalated": False, "escalation_code": None}

    monkeypatch.setattr(Settings, "is_simulation", lambda self: False)
    monkeypatch.setattr(support_agent, "run_support_agent", agenten)
    await kundmejl._kor_hjalpen(
        MemoryStorage(), "hjalp-id", meddelande="Hur skyddar ni vår data?", amne="Fråga",
        kundadress=f"{KIM}@kund.snajp.se", is_test=False,
    )

    assert len(anrop) == 1
    sida = anrop[0].get("sida")
    assert sida, "utan sida körs hjälpen utan samtalsregler, urval och cachespärr"
    assert sida == kundmejl.SIDA
    assert snajp_hjalp.plats(sida) == (None, "")
