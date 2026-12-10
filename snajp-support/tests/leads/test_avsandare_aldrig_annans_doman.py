"""En kopplad inkorg blir aldrig From med en annan kunds Snajp-adress eller
plattformens adress (granskningen av P2 2026-12-05, fynd 1).

`POST /api/inbox/mailboxes` provar inloggningen mot den IMAP-värd anropet
anger, så den som har en egen IMAP-server kan koppla "en inkorg" med vilken
adress som helst. Före rättningen släppte `avsandare.skickar_fran` en
inkorgsrad som From så fort adressens domän var avsändardomänen eller
plattformens domän, och de domänerna godkändes för varje kund. Kund A kunde
då skicka leadsmejl från kund B:s Snajp-adress eller från plattformens egen
adress.

Regeln nu: en inkorgsadress (och en rad av slaget egen) blir From bara när
dess domän är kundens egen verifierade sändningsdomän. Avsändardomänen,
svarsdomänen och plattformens domän är aldrig en kunds egen, och kopplingen
av en inkorg på dem nekas med 422 och felkoden `reserverad_doman`.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import inbox as inbox_api
from app.config import get_settings
from app.leads import avsandare, scheduler
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

pytestmark = pytest.mark.anyio
B = "tenant-b"
PLATTFORMEN = "hej@plattform.test"
#: Kund A:s Snajp-adress. Den bär företagsnamnet (`company_name`, seedens
#: "Testbolaget AB") sedan af0d4b0c 2026-12-07, inte slugen; fotens
#: avsändargrind kräver samma företagsnamn, så seeden byts inte.
KUND_A = "testbolaget@utskick.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _Sandare:
    levererar = False

    def __init__(self) -> None:
        self.skickat: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, **mer):
        self.skickat.append({"to": to, "from_email": from_email, "reply_to": reply_to})
        return "lev_1"


async def _kund_a_med_inkorg(monkeypatch, adress: str):
    """Kund A har valt inkorg, och en inkorg med `adress` står som aktiv (så som
    den hade stått om kopplingen släppt igenom den). Kund B har sin Snajp-adress."""
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    get_settings.cache_clear()
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update({"slug": "kund-a", "name": "Kund A", "active": True, "kraver_avtal": False, "mejlval": "inkorg"})
    storage.tenants[B] = {"id": B, "slug": "kund-b", "name": "Kund B", "active": True, "mejlval": "snajp_adress"}
    assert (await avsandare.sakra_snajp_adress(storage, B))["adress"] == "kund-b@utskick.test"
    await storage.upsert_mailbox(TENANT, provider="imap", address=adress, syfte="leads")
    return storage, {"id": item_id, "thread_id": thread_id}


@pytest.mark.parametrize(
    "adress",
    ["kund-b@utskick.test", PLATTFORMEN, "vemsomhelst@svar.utskick.test"],
    ids=["annan-kunds-snajpadress", "plattformens-adress", "svarsdomanen"],
)
async def test_en_inkorg_pa_en_reserverad_doman_blir_aldrig_from(monkeypatch, adress):
    storage, post = await _kund_a_med_inkorg(monkeypatch, adress)
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.fran_adress != adress, f"valj ger kund A From {val.fran_adress} (slag {val.slag})"
    assert val.fran_adress == KUND_A
    # Inkorgen på en reserverad domän blir inte heller svarsadress (andra
    # rättningsrundan 2026-12-06): svaren hade gått till kund B eller till
    # plattformen. Utan annan svarsväg stoppas utskicket med kravet.
    assert val.svar_till != adress and val.hinder == avsandare.HINDER_SVARSVAG
    sandare = _Sandare()
    await scheduler.process_due_item(storage, TENANT, post, sandare, now=WITHIN_WINDOW_UTC)
    assert sandare.skickat == []


@pytest.mark.parametrize("adress", ["kund-b@utskick.test", PLATTFORMEN], ids=["annan-kunds-snajpadress", "plattformens-adress"])
async def test_med_vidare_adress_gar_mejlet_fran_snajpadressen_med_svaren_dit(monkeypatch, adress):
    storage, post = await _kund_a_med_inkorg(monkeypatch, adress)
    await avsandare.sakra_snajp_adress(storage, TENANT)
    for rad in await avsandare.synka(storage, TENANT):
        await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@kund-a.test"})
    sandare = _Sandare()
    utfall = await scheduler.process_due_item(storage, TENANT, post, sandare, now=WITHIN_WINDOW_UTC)
    assert [(m["from_email"], m["reply_to"]) for m in sandare.skickat] == [(KUND_A, "vd@kund-a.test")], (utfall, storage.send_queue[TENANT][-1].get("gate_checks"))


async def test_en_inkorg_pa_kundens_verifierade_doman_ar_from(monkeypatch):
    """Kontrollen: kundens egen verifierade domän är den enda som släpper inkorgen som From."""
    storage, post = await _kund_a_med_inkorg(monkeypatch, "salj@kund-a.test")
    storage.__dict__.setdefault("_sending_domains", {})[TENANT] = {
        "tenant_id": TENANT, "resend_domain_id": "d1", "sending_domain": "kund-a.test", "from_local_part": "hej",
        "from_name": "Kund A", "reply_to": "salj@kund-a.test", "status": "verified", "dns_records": [],
    }
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.fran_adress == "salj@kund-a.test" and val.slag == "inkorg"


async def test_kundens_verifierade_doman_galler_inte_nar_den_ar_plattformens(monkeypatch):
    """En sändningsdomän som är plattformens egen (eller avsändardomänen) räknas aldrig som kundens."""
    storage, post = await _kund_a_med_inkorg(monkeypatch, PLATTFORMEN)
    storage.__dict__.setdefault("_sending_domains", {})[TENANT] = {
        "tenant_id": TENANT, "resend_domain_id": "d1", "sending_domain": "plattform.test", "from_local_part": "hej",
        "from_name": "Kund A", "reply_to": "", "status": "verified", "dns_records": [],
    }
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.fran_adress == KUND_A
    assert all(r["skickar_fran"] != PLATTFORMEN for r in (await avsandare.oversikt(storage, TENANT))["avsandare"])


@pytest.mark.parametrize("stulen", ["kund-b@utskick.test", PLATTFORMEN, "abc@svar.utskick.test", "Hej@Plattform.Test"])
async def test_kopplingen_nekar_en_adress_pa_en_reserverad_doman(monkeypatch, stulen):
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    get_settings.cache_clear()
    storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-a", name="Kund A AB", kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    provade: list[str] = []

    async def slapper_in(host, adress, losenord):
        provade.append(adress)
        return None

    monkeypatch.setattr(inbox_api.imap_connector, "prova_inloggning", slapper_in)
    app = FastAPI()
    app.include_router(inbox_api.router)
    app.state.storage = storage
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel}) as k:
        svar = await k.post("/api/inbox/mailboxes", json={
            "address": stulen, "app_losenord": "vadsomhelst", "imap_host": "imap.angripare.test", "syfte": "leads",
        })
    assert svar.status_code == 422, svar.text
    detalj = svar.json()["detail"]
    assert detalj["code"] == "reserverad_doman" and detalj["meddelande"] and detalj["message"]
    # Nekat före inloggningen: ingenting provas och ingenting sparas.
    assert provade == [] and await storage.list_mailboxes(tenant["id"]) == []


# -- Andra rättningsrundan (2026-12-06): punkt sist, versaler och IDNA ----------------------------------
#
# Punkt sist är samma domän i DNS. `_domandel` tog domänen som den stod, så
# `kund-b@utskick.test.` gick förbi kontrollen och kopplades (granskarens prov2
# test_01). Samma normalisering gäller nu varje kontroll av inkorg, avsändare,
# svarsadress och vidare-adress: `avsandare.normalisera_adress`.


@pytest.mark.parametrize(
    ("varde", "vantat"),
    [
        ("kund-b@utskick.test.", "kund-b@utskick.test"),
        ("  Hej@Plattform.TEST.. ", "hej@plattform.test"),
        ("info@Åkeri.se", "info@xn--keri-poa.se"),
        ("info@xn--keri-poa.se.", "info@xn--keri-poa.se"),
        ("utan-snabel-a", None),
        ("a@", None),
        ("@b.se", None),
    ],
)
def test_samma_normalisering_av_varje_adress(varde, vantat):
    assert avsandare.normalisera_adress(varde) == vantat


@pytest.mark.parametrize("adress", ["kund-b@utskick.test.", "hej@plattform.test.", "HEJ@PLATTFORM.TEST.", "abc@svar.utskick.test."])
def test_en_reserverad_doman_med_punkt_sist_ar_reserverad(monkeypatch, adress):
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    get_settings.cache_clear()
    assert avsandare.ar_reserverad(adress)


@pytest.mark.parametrize("stulen", ["kund-b@utskick.test.", "hej@plattform.test.", "Hej@Plattform.Test."])
async def test_kopplingen_nekar_en_reserverad_adress_med_punkt_sist(monkeypatch, stulen):
    await test_kopplingen_nekar_en_adress_pa_en_reserverad_doman(monkeypatch, stulen)


@pytest.mark.parametrize("adress", ["kund-b@utskick.test.", "hej@plattform.test."])
async def test_en_inkorg_med_punkt_sist_blir_varken_from_eller_svarsadress(monkeypatch, adress):
    """En inkorg som redan står aktiv (kopplad före rättningen) blir varken
    From eller svarsadress: svaren hade gått till kund B eller plattformen."""
    storage, post = await _kund_a_med_inkorg(monkeypatch, adress)
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.fran_adress == KUND_A
    assert avsandare.normalisera_adress(val.svar_till or "") != avsandare.normalisera_adress(adress)
    assert not avsandare.ar_reserverad(val.svar_till or "")
