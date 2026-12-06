"""Mottagningen av svar på svarsdomänen (P2 steg 6, app/email_pipeline/svarsmottagning.py).

Ett svar knyts till kund och tråd genom koden i svarsadressen, aldrig genom
innehållet. Alla mejl här är påhittade och ingen brevlåda rörs: hämtningen
(`imap.fetch_new`) och markeringen byts ut i testerna som gäller varvet.
"""

from __future__ import annotations

import email as stdmejl
import uuid

import pytest

from app.config import get_settings
from app.email_pipeline import processor, svarsmottagning
from app.email_pipeline.connectors import imap
from app.email_pipeline.models import InboundEmail
from app.storage.base import ny_svarskod
from app.storage.memory import MemoryStorage

A = "00000000-0000-4000-a000-00000005a001"
B = "00000000-0000-4000-a000-00000005a002"
HJALP = "00000000-0000-4000-a000-00000005a009"
DOMAN = "utskick.test"
SVARSDOMAN = f"svar.{DOMAN}"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _mottagningen_pa(monkeypatch):
    for namn, varde in (
        ("SNAJP_AVSANDARDOMAN", DOMAN), ("SNAJP_SVAR_IMAP_HOST", "imap.svar.test"),
        ("SNAJP_SVAR_IMAP_USER", "svar"), ("SNAJP_SVAR_IMAP_PASSWORD", "x"), ("INBOX_POLL_SECONDS", "60"),
    ):
        monkeypatch.setenv(namn, varde)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _Sandare:
    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, *, to, subject, body, reply_to=None, headers=None):
        self.sent.append({"to": to, "subject": subject, "body": body, "reply_to": reply_to, "headers": headers})


@pytest.fixture
def hanterade(monkeypatch):
    """Anropen till inkorgens leadshantering. Testsviten kör i simulering, där
    svarshanteringen (modellen) aldrig anropas: här räcker att se vilken kund
    och tråd svaret lämnades till."""
    anrop: list[dict] = []
    riktig = processor._hantera_lead

    async def spion(storage, tenant_id, email, utfall):
        anrop.append({"tenant_id": tenant_id, "email_id": email["id"], **utfall})
        return await riktig(storage, tenant_id, email, utfall)

    monkeypatch.setattr(processor, "_hantera_lead", spion)
    return anrop


async def _kund(storage: MemoryStorage, kund: str, slug: str, bolag: str, kontakt: str, *, vidare: str | None = None):
    """En kund med Snajp-adress, ett prospekt och en tråd med svarskod."""
    storage.tenants[kund] = {"id": kund, "slug": slug, "name": slug, "active": True, "mejlval": "snajp_adress"}
    rad = await storage.spara_avsandare(kund, {
        "adress": f"{slug}@{DOMAN}", "slag": "snajp", "svarslage": "via_snajp", "vidare_till": vidare,
    })
    await storage.satt_standardavsandare(kund, rad["id"])
    prospekt = await storage.create_prospect(kund, company_name=bolag, contact_email=kontakt)
    trad = await storage.ensure_outreach_thread(kund, prospect_id=prospekt["id"])
    kod = await storage.sakra_svarskod(kund, trad["id"])
    return {"prospekt": prospekt["id"], "trad": trad["id"], "kod": kod}


async def _tva_kunder(storage: MemoryStorage):
    a = await _kund(storage, A, "exempelbolaget", "Verkstaden Exempel AB", "vd@verkstaden.test", vidare="agare@exempel.test")
    b = await _kund(storage, B, "andra-bolaget", "Bageriet Exempel AB", "vd@bageriet.test", vidare="agare@andra.test")
    return a, b


def _mejl(till: list[str], *, fran: str = "vd@verkstaden.test", amne: str = "Sv: En idé", text: str = "Hej, låter bra.",
          mid: str | None = None, styrkt: bool = True) -> InboundEmail:
    """`styrkt`: mottagarservern har godkänt DMARC för From-domänen (överst i
    Authentication-Results), som för ett riktigt prospekts svar."""
    doman = fran.rsplit("@", 1)[-1]
    return InboundEmail(
        provider="imap", provider_message_id=mid or f"<{uuid.uuid4().hex[:12]}@prospekt.test>",
        from_email=fran, from_name="Vera Exempel", subject=amne, body_text=text, till=till, imap_uid="7",
        autentisering=[f"mx.svar.test; dkim=pass header.i=@{doman}; dmarc=pass (p=NONE) header.from={doman}"] if styrkt else [],
    )


def _mejlen(storage: MemoryStorage, kund: str) -> list[dict]:
    return [e for e in storage.emails.values() if e["tenant_id"] == kund]


# -- Koden avgör ----------------------------------------------------------------


@pytest.mark.anyio
async def test_svar_pa_koden_hamnar_i_ratt_trad_hos_ratt_kund(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, b = await _tva_kunder(storage)

    utfall = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=sandare)

    assert utfall["slag"] == "svar" and utfall["tenant_id"] == A and utfall["thread_id"] == a["trad"]
    (rad,) = _mejlen(storage, A)
    assert rad["status"] == "lead" and rad["klass"] == "lead" and rad["klass_kalla"] == "regel"
    assert _mejlen(storage, B) == []
    assert hanterade == [{
        "tenant_id": A, "email_id": rad["id"], "klass": "lead", "prospect_id": a["prospekt"], "thread_id": a["trad"],
    }]


@pytest.mark.anyio
async def test_innehallet_avgor_aldrig_kunden(hanterade):
    """Mejlet ser ut att höra till B (avsändaren är B:s kontakt, ämne och text
    nämner B:s bolag och B:s kod) men är ställt till A:s kod. Det hamnar hos A."""
    storage, sandare = MemoryStorage(), _Sandare()
    a, b = await _tva_kunder(storage)

    mejl = _mejl(
        [f"{a['kod']}@{SVARSDOMAN}"], fran="vd@bageriet.test", amne="Sv: Bageriet Exempel AB",
        text=f"Svar till andra-bolaget@{DOMAN}, kod {b['kod']}@{SVARSDOMAN}.",
    )
    utfall = await svarsmottagning.ta_emot(storage, mejl, provider=sandare)

    assert utfall["tenant_id"] == A and utfall["thread_id"] == a["trad"]
    assert len(_mejlen(storage, A)) == 1 and _mejlen(storage, B) == []
    assert [h["tenant_id"] for h in hanterade] == [A]
    assert [s["to"] for s in sandare.sent] == ["agare@exempel.test"], "Kopian går till A:s adress, aldrig till B:s."


@pytest.mark.anyio
async def test_koden_lases_i_adressen_oavsett_skiftlage_och_bland_flera_mottagare(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, b = await _tva_kunder(storage)
    mejl = _mejl(["Kollega@Verkstaden.test", f"{b['kod'].upper()}@{SVARSDOMAN.upper()}"])
    utfall = await svarsmottagning.ta_emot(storage, mejl, provider=sandare)
    assert utfall["slag"] == "svar" and utfall["tenant_id"] == B and utfall["thread_id"] == b["trad"]
    assert _mejlen(storage, A) == []


@pytest.mark.anyio
async def test_en_kod_i_texten_eller_pa_en_annan_doman_galler_inte(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    for till in ([f"{a['kod']}@annan.test"], ["postlada@annan.test"]):
        utfall = await svarsmottagning.ta_emot(
            storage, _mejl(till, text=f"Till {a['kod']}@{SVARSDOMAN}"), provider=sandare,
        )
        assert utfall["slag"] == "okand"
    assert storage.emails == {} and hanterade == [] and sandare.sent == []


@pytest.mark.anyio
async def test_samma_mejl_tas_emot_en_gang(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    mejl = _mejl([f"{a['kod']}@{SVARSDOMAN}"], mid="<samma@prospekt.test>")
    assert (await svarsmottagning.ta_emot(storage, mejl, provider=sandare))["slag"] == "svar"
    igen = _mejl([f"{a['kod']}@{SVARSDOMAN}"], mid="<samma@prospekt.test>")
    assert (await svarsmottagning.ta_emot(storage, igen, provider=sandare))["slag"] == "dublett"
    assert len(_mejlen(storage, A)) == 1 and len(hanterade) == 1 and len(sandare.sent) == 1


# -- Vidaresändningen -----------------------------------------------------------


@pytest.mark.anyio
async def test_kopian_gar_till_vidareadressen_och_kanns_igen_som_snajps(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    utfall = await svarsmottagning.ta_emot(
        storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"], amne="Sv: En idé", text="Hej, ring mig på måndag."), provider=sandare,
    )
    assert utfall["vidare"] is True
    (kopia,) = sandare.sent
    assert kopia["to"] == "agare@exempel.test"
    assert kopia["reply_to"] == "vd@verkstaden.test", "Kunden svarar prospektet direkt."
    assert "Sv: En idé" in kopia["subject"] and "Hej, ring mig på måndag." in kopia["body"]
    assert "vd@verkstaden.test" in kopia["body"]
    # Hamnar kopian i en inkorg som Snajp läser blir den varken ett ärende
    # eller ett nytt svar: samma märkning som notiserna.
    assert processor.ar_snajp_notis(kopia["subject"], kopia["body"]) is True
    assert kopia["headers"]["Auto-Submitted"] == "auto-generated"


@pytest.mark.anyio
async def test_utan_vidareadress_sparas_svaret_utan_kopia(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a = await _kund(storage, A, "exempelbolaget", "Verkstaden Exempel AB", "vd@verkstaden.test")
    utfall = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=sandare)
    assert utfall["slag"] == "svar" and utfall["vidare"] is False
    assert sandare.sent == [] and len(_mejlen(storage, A)) == 1


@pytest.mark.anyio
async def test_spegeln_skickar_ingen_kopia(hanterade, monkeypatch):
    """Development speglar produktionen: adresserna där är riktiga kunders."""
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)

    async def spegel(self):
        return {"kalla": "main"}

    monkeypatch.setattr(MemoryStorage, "spegel_info", spegel)
    utfall = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=sandare)
    assert utfall["slag"] == "svar" and utfall["vidare"] is False and sandare.sent == []


@pytest.mark.anyio
async def test_ett_fel_i_vidaresandningen_tappar_inte_svaret(hanterade):
    class _Trasig:
        async def send(self, **_):
            raise RuntimeError("sändaren svarar inte")

    storage = MemoryStorage()
    a, _ = await _tva_kunder(storage)
    utfall = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=_Trasig())
    assert utfall["slag"] == "svar" and utfall["vidare"] is False
    assert len(_mejlen(storage, A)) == 1 and len(hanterade) == 1


@pytest.mark.anyio
async def test_mejl_till_snajpadressen_utan_kod_gar_vidare_till_kunden(hanterade):
    """Någon skriver till kundens Snajp-adress i stället för att svara. Adressen
    pekar ut kunden; mejlet går vidare dit och sparas inte i någon tråd."""
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    # Avsändaren är en adress kund B har mejlat (orkestratörens beslut 2026-12-05).
    utfall = await svarsmottagning.ta_emot(
        storage, _mejl([f"andra-bolaget@{DOMAN}"], fran="vd@bageriet.test", text="Hej igen."), provider=sandare
    )
    assert utfall == {"slag": "vidare", "tenant_id": B, "thread_id": None, "vidare": True}
    assert [s["to"] for s in sandare.sent] == ["agare@andra.test"]
    assert storage.emails == {} and hanterade == []


@pytest.mark.anyio
async def test_snajpadress_utan_vag_till_kunden_loggas_utan_text(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    await _kund(storage, A, "exempelbolaget", "Verkstaden Exempel AB", "vd@verkstaden.test")
    utfall = await svarsmottagning.ta_emot(
        storage, _mejl([f"exempelbolaget@{DOMAN}"], text="Hemlig text."), provider=sandare,
    )
    assert utfall["slag"] == "ingen_vag" and utfall["tenant_id"] == A and sandare.sent == []
    (handelse,) = [h for h in storage.platform_events if h["source"] == "svarsmottagning"]
    assert handelse["tenant_id"] == A
    assert "Hemlig text." not in str(handelse) and "verkstaden.test" not in str(handelse)


# -- Okänd kod ------------------------------------------------------------------


async def _hjalpen(storage: MemoryStorage) -> str:
    storage.tenants[HJALP] = {"id": HJALP, "slug": get_settings().hjalp_tenant_slug, "name": "Snajp hjälp", "active": True}
    ws = str(uuid.uuid4())
    storage.__dict__.setdefault("_crm_arbetsytor", {})[HJALP] = ws
    return ws


async def _arenden(storage: MemoryStorage) -> list[dict]:
    return await storage.list_plattformsarenden(rapportor_user_id=svarsmottagning.SYSTEMRAPPORTOR)


@pytest.mark.anyio
async def test_okand_kod_blir_ett_plattformsarende_utan_mejlets_innehall(hanterade, monkeypatch):
    monkeypatch.setattr(svarsmottagning, "_mejla_om_arende", _ingenting)
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    ws = await _hjalpen(storage)
    okand = ny_svarskod()

    utfall = await svarsmottagning.ta_emot(
        storage, _mejl([f"{okand}@{SVARSDOMAN}"], fran="okand@avsandare.test", amne="Hemligt ämne", text="Hemlig text."),
        provider=sandare,
    )

    assert utfall["slag"] == "okand" and utfall["tenant_id"] is None
    assert storage.emails == {} and hanterade == [] and sandare.sent == []
    (arende,) = await _arenden(storage)
    assert arende["kund_workspace_id"] == ws and arende["kund_tenant_slug"] == get_settings().hjalp_tenant_slug
    hela = str(await storage.hamta_plattformsarende(arende["id"]))
    for hemligt in ("Hemligt ämne", "Hemlig text.", "okand@avsandare.test", okand):
        assert hemligt not in hela


@pytest.mark.anyio
async def test_okanda_koder_samma_dygn_delar_arende(hanterade, monkeypatch):
    monkeypatch.setattr(svarsmottagning, "_mejla_om_arende", _ingenting)
    storage, sandare = MemoryStorage(), _Sandare()
    await _hjalpen(storage)
    for _ in range(3):
        await svarsmottagning.ta_emot(storage, _mejl([f"{ny_svarskod()}@{SVARSDOMAN}"]), provider=sandare)
    assert len(await _arenden(storage)) == 1


@pytest.mark.anyio
async def test_okand_kod_utan_hjalpens_kund_loggas_som_plattformshandelse(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    utfall = await svarsmottagning.ta_emot(
        storage, _mejl([f"{ny_svarskod()}@{SVARSDOMAN}"], text="Hemlig text."), provider=sandare,
    )
    assert utfall["slag"] == "okand"
    (handelse,) = [h for h in storage.platform_events if h["source"] == "svarsmottagning"]
    assert handelse["tenant_id"] is None and "Hemlig text." not in str(handelse)


async def _ingenting(*_, **__):
    return None


# -- Varvet mot brevlådan --------------------------------------------------------


@pytest.mark.anyio
async def test_varvet_ar_av_utan_brevladans_uppgifter(monkeypatch):
    monkeypatch.delenv("SNAJP_SVAR_IMAP_PASSWORD")
    get_settings.cache_clear()

    async def far_inte_anropas(*_, **__):
        raise AssertionError("Brevlådan får inte läsas när mottagningen är av.")

    monkeypatch.setattr(imap, "fetch_new", far_inte_anropas)
    assert await svarsmottagning.hamta(MemoryStorage()) == {"pa": False}


async def _inget_fel(*_a, **_k):
    return None


async def _inget_gallrat(*_a, **_k):
    return 0, None


@pytest.mark.anyio
async def test_varvet_markerar_bara_det_som_togs_emot(hanterade, monkeypatch):
    storage, sandare = MemoryStorage(), _Sandare()
    a, b = await _tva_kunder(storage)
    bra = _mejl([f"{a['kod']}@{SVARSDOMAN}"])
    bra.imap_uid = "11"
    trasigt = _mejl([f"{b['kod']}@{SVARSDOMAN}"])
    trasigt.imap_uid = "12"
    okant = _mejl(["vem@annan.test"])
    okant.imap_uid = "13"
    hamtat: list[tuple] = []
    markerade: list[list[str]] = []

    async def hamta_nya(host, user, password="", folder="INBOX", **kw):
        hamtat.append((host, user, folder, kw.get("efter_uid")))
        return [bra, trasigt, okant], None

    async def markera(host, user, password="", folder="INBOX", uids=None, **_):
        markerade.append(list(uids or []))
        return None

    riktig = svarsmottagning.ta_emot

    async def ta_emot(storage_, mejl, **kw):
        if mejl is trasigt:
            raise RuntimeError("databasen svarar inte")
        return await riktig(storage_, mejl, **kw)

    monkeypatch.setattr(imap, "fetch_new", hamta_nya)
    monkeypatch.setattr(imap, "mark_seen", markera)
    monkeypatch.setattr(svarsmottagning, "ta_emot", ta_emot)
    # Raderingen och gallringen prövas i tests/test_svarsbrevladan_gallring.py.
    monkeypatch.setattr(imap, "radera", _inget_fel)
    monkeypatch.setattr(imap, "gallra", _inget_gallrat)

    utfall = await svarsmottagning.hamta(storage, provider=sandare)

    assert hamtat == [("imap.svar.test", "svar", "INBOX", None)]
    assert markerade == [["11", "13"]], "Mejlet som föll står kvar oläst och hämtas igen."
    assert utfall["pa"] is True and utfall["hamtade"] == 3 and utfall["svar"] == 1 and utfall["okanda"] == 1
    assert utfall["fel"] == 1


@pytest.mark.anyio
async def test_varvet_lamnar_hamtningens_fel(monkeypatch):
    async def hamta_nya(*_, **__):
        return [], "IMAP-fel"

    monkeypatch.setattr(imap, "fetch_new", hamta_nya)
    utfall = await svarsmottagning.hamta(MemoryStorage())
    assert utfall["pa"] is True and utfall["error"] == "IMAP-fel" and utfall["hamtade"] == 0


# -- Mottagarna ur mejlets huvuden ----------------------------------------------


def test_mottagarna_lases_ur_alla_huvuden_som_bar_dem():
    ra = (
        "From: Vera <vd@verkstaden.test>\r\n"
        "To: \"Exempel\" <ABCDEFGHIJKLMNOP@svar.utskick.test>, kollega@verkstaden.test\r\n"
        "Cc: En Till <cc@verkstaden.test>\r\n"
        "Delivered-To: allt@svar.utskick.test\r\n"
        "X-Original-To: abcdefghijklmnop@svar.utskick.test\r\n"
        "Subject: Sv\r\n\r\nHej"
    )
    assert imap.mottagaradresser(stdmejl.message_from_string(ra)) == [
        "abcdefghijklmnop@svar.utskick.test", "kollega@verkstaden.test", "cc@verkstaden.test", "allt@svar.utskick.test",
    ]
