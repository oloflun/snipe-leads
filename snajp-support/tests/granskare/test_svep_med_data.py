"""Varje läsande väg svarar granskaren utan serverfel, mot en kund MED data (K1).

Lagret vägrar varje skrivning under granskarens session (`app/storage/lasskydd.py`). En
läsning som ändå försöker skriva skulle då svara granskaren med ett fel som kunden inte
ser. Provet sår en kund med körningar, listor, utkast, inkorgar, kö, ärenden och CRM, löser
in en granskarsession för den, och går igenom varje GET i appen som prövar nyckeln, med
kundens riktiga id:n i adressen. Det fäller:

- ett svar 500 eller högre,
- en läsning där lagret nekade en skrivning, också när vägen fångade felet och svarade
  ändå (då ser granskaren något annat än kunden),
- en läsning som ändrade lagret förbi dess metoder.

Samma vägar med kundens egen nyckel får inte heller svara 500, så att ett fel i en väg
som inte har med granskaren att göra inte läses som låsets.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.granskare import session as gs
from app.main import app
from app.storage import lasskydd

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"
ETT_ID = "00000000-0000-4000-8000-000000000001"
SLUG = "granskdata"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


#: Appens bakgrundsjobb skriver i lagret medan provet går och hör inte till begäran. De
#: står still under provet, så att en ändring i lagret är begärans egen.
BAKGRUNDSJOBB = ("INBOX_POLL_SECONDS", "SEND_QUEUE_POLL_SECONDS", "GODKANDA_UTSKICK_SEKUNDER",
                 "LEADS_STADNING_SEKUNDER", "TRIAL_PAMINNELSE_SEKUNDER", "KONTOMEJL_PAMINNELSE_SEKUNDER")


@pytest.fixture
def pa(monkeypatch):
    for namn in BAKGRUNDSJOBB:
        monkeypatch.setenv(namn, "0")
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


def _lasande_vagar() -> list[str]:
    """Varje GET i appen som har nyckelprövningen i sitt beroendeträd, som mallar."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "invariants"))
    import test_inv_gransk_001 as inv  # noqa: PLC0415

    grindar = inv._nyckelgrindar()
    ut = set()
    for route in inv._alla_routes():
        if "GET" not in route.methods or not grindar & set(inv._beroenden(route.dependant)):
            continue
        if route.path.startswith("/api/admin") or route.path.startswith("/api/granskare"):
            continue
        ut.add(route.path)
    return sorted(ut)


def _fyll(mall: str, ider: dict[str, str]) -> str:
    return re.sub(r"\{([^}/:]+)(:[^}]+)?\}", lambda m: ider.get(m.group(1), ETT_ID), mall)


async def _forsta_id(c: AsyncClient, nyckel: dict, vag: str, *falt: str) -> str | None:
    svar = await c.get(vag, headers=nyckel)
    if svar.status_code != 200:
        return None
    data = svar.json()
    for f in falt:
        if isinstance(data, dict):
            data = data.get(f)
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return str(data[0].get("id") or "") or None
    return None


async def _sa(c: AsyncClient) -> tuple[dict, str, dict[str, str]]:
    """En kund med data i varje del, och kundens id:n per parameter i adresserna."""
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": SLUG, "slug": SLUG, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    nyckel = {"X-API-Key": svar.json()["api_key"]}
    lager = app.state.storage
    tid = next(t["id"] for t in await lager.list_tenants() if t.get("slug") == SLUG)
    lager.tenants[tid]["products"] = ["support", "leads", "leadlists", "crm", "bookkeeping"]
    # CRM-tillägget på kundens arbetsyta, som minnet bär det (app/crm/tillgang.py).
    from app.crm import tillgang

    lager.__dict__.setdefault("_crm_tillgang", {})[str(tid)] = {"addons": ["crm"], "trial_slut": None}
    tillgang.nollstall()
    nu = datetime.now(timezone.utc)
    ider: dict[str, str] = {}

    # Kunskapsbasen och supporten: artikel, kund, ärende, inkorg, mejl, klassning, utkast.
    svar = await c.post("/api/kb", headers=nyckel, json={"articles": [
        {"title": "Leveranstider", "content": "Vi levererar inom tre arbetsdagar.", "category": "ovrigt"}]})
    assert svar.status_code == 201, svar.text
    kund = await lager.find_or_create_customer(tid, email="kund@exempel.test", phone=None, name="Kund Prov")
    ider["customer_id"] = kund["id"]
    arende = await lager.create_ticket(tid, customer_id=kund["id"], subject="Leverans", category="ovrigt",
                                       channel="email")
    ider["ticket_id"] = arende["id"]
    inkorg = await lager.upsert_mailbox(tid, provider="mock", address="support@exempel.test")
    mejl = await lager.save_email(tid, provider="mock", provider_message_id="prov-1", from_email="kund@exempel.test",
                                  from_name="Kund Prov", subject="Var är paketet?", body_text="Hej, var är paketet?",
                                  mailbox_id=inkorg["id"])
    ider["email_id"] = mejl["id"]
    await lager.save_classification(tid, email_id=mejl["id"], category="ovrigt", priority="normal", sentiment=0.0,
                                    confidence=0.9, escalate=False, escalation_reason=None, reasoning="Prov.",
                                    kb_sources=[], model="prov")
    await lager.create_draft(tid, email_id=mejl["id"], ticket_id=arende["id"], content="Hej! Paketet kommer i morgon.",
                             status="pending", auto=False, confidence=0.9)

    # Leads: produkt, upplägg, prospekt, tråd, köade utkast, uppgift, anteckning, möte.
    produkt = await lager.skapa_produkt(tid, namn="Provprodukt", nytta="Sparar tid.")
    ider["produkt_id"] = produkt["id"]
    upplagg = await lager.skapa_upplagg(tid, produkt_id=produkt["id"], namn="Provupplägg")
    ider["upplagg_id"] = upplagg["id"]
    prospekt = await lager.create_prospect(tid, company_name="Provbolaget AB", contact_name="Pia Prov",
                                           contact_email="pia@provbolaget.test")
    ider["prospect_id"] = prospekt["id"]
    trad = await lager.ensure_outreach_thread(tid, prospect_id=prospekt["id"])
    ider["thread_id"] = trad["id"]
    for status in ("queued", "blocked"):
        await lager.queue_outreach_message(tid, thread_id=trad["id"], body="Hej Pia,\n\nEtt utkast.",
                                           subject="Ett förslag", humanizer_variant="a",
                                           scheduled_at=nu + timedelta(hours=1), status=status)
    await lager.add_lead_task(tid, prospect_id=prospekt["id"], titel="Ring Pia", forfaller=None)
    await lager.add_lead_note(tid, prospect_id=prospekt["id"], text="Intresserad.")
    await lager.skapa_mote(tid, prospect_id=prospekt["id"], thread_id=trad["id"])

    # Körningar: en klar och en som hänger (läsningen städar hängande jobb när kunden läser).
    for jobb, status in ((ETT_ID.replace("0001", "0b01"), "completed"), (ETT_ID.replace("0001", "0b02"), "processing")):
        await lager.set_leads_job_status(tid, job_id=jobb, status=status, scope="batch",
                                         korning={"antal": 5, "titel": "Provkörning"})
    ider["job_id"] = ETT_ID.replace("0001", "0b01")
    await lager.log_agent_run(tid, agent_type="leads", pack_version="prov", skills_used=[], input_text="Prov.",
                              output_text="Prov.", step_log=[], tokens_in=1, tokens_out=1, latency_ms=1,
                              prospect_id=prospekt["id"])

    # Listor: en med rader och ett utkastförlopp som står som pågående.
    lista = await lager.create_lead_list(tid, titel="Provlista", icp={}, antal=5)
    ider["list_id"] = lista["id"]
    await lager.add_lead_list_item(tid, list_id=lista["id"], foretag="Listbolaget AB", orgnr="5560000000")
    await lager.satt_listprocessering(tid, lista["id"], {"typ": "utkast", "status": "pagar", "job_id": ETT_ID})

    # CRM genom kundens egen väg, så att raderna har den form vägarna läser.
    for vag, kropp in (("/api/crm/v1/companies", {"name": "CRM-bolaget AB"}),
                       ("/api/crm/v1/people", {"first_name": "Per", "last_name": "Prov"}),
                       ("/api/crm/v1/deals", {"name": "Provaffär"}),
                       ("/api/crm/v1/notes", {"body": "En anteckning."}),
                       ("/api/crm/v1/tasks", {"title": "En uppgift."})):
        await c.post(vag, headers=nyckel, json=kropp)
    for param, vag in (("company_id", "/api/crm/v1/companies"), ("person_id", "/api/crm/v1/people"),
                       ("deal_id", "/api/crm/v1/deals"), ("note_id", "/api/crm/v1/notes"),
                       ("task_id", "/api/crm/v1/tasks")):
        hittat = await _forsta_id(c, nyckel, vag, "data")
        if hittat:
            ider[param] = hittat
    kampanj = await _forsta_id(c, nyckel, "/api/leads/kampanjer", "kampanjer")
    if kampanj:
        ider["kampanj_id"] = kampanj
    return nyckel, tid, ider


async def _session(slug: str) -> str:
    lager = app.state.storage
    arende = await lager.skapa_plattformsarende({
        "rapportor_user_id": ETT_ID, "rapportor_namn": "Prov", "kund_workspace_id": ARBETSYTA,
        "kund_tenant_slug": slug, "vy": "egen", "roll": "owner", "sida": "/dashboard",
        "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
    })
    biljett = await gs.utfarda_biljett(lager, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    return (await gs.losa_in(lager, biljett))["session"]


async def test_varje_lasande_vag_svarar_granskaren_utan_fel_mot_en_kund_med_data(pa, monkeypatch):
    nekade: list[str] = []
    riktig = lasskydd.SkrivningNekad.__init__

    def _rakna(self, metod: str = "") -> None:
        nekade.append(metod)
        riktig(self, metod)

    monkeypatch.setattr(lasskydd.SkrivningNekad, "__init__", _rakna)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as c:
            kundens, _, ider = await _sa(c)
            for param in ("prospect_id", "thread_id", "job_id", "list_id", "email_id", "ticket_id"):
                assert param in ider, param
            session = {"X-API-Key": await _session(SLUG)}
            vagar = _lasande_vagar()
            assert len(vagar) >= 100
            lager = app.state.storage
            fel: list[str] = []
            serverfel: list[tuple[str, int]] = []
            # Granskaren först: en läsning som kunden gjort före hade redan skrivit det den
            # skriver (ett salt, en städning), och granskarens hade då inte behövt.
            for mall in vagar:
                vag = _fyll(mall, ider)
                nekade.clear()
                fore = lasskydd._tillstand(lager)
                svar = await c.get(vag, headers=session)
                if svar.status_code >= 500:
                    serverfel.append((mall, svar.status_code))
                if nekade:
                    fel.append(f"GET {mall}: lagret nekade {sorted(set(nekade))}")
                elif not lasskydd.lika(fore, vars(lager)):
                    andrat = sorted(k for k in set(fore) | set(vars(lager))
                                    if not lasskydd.lika(fore.get(k), vars(lager).get(k)))
                    fel.append(f"GET {mall}: lagret ändrades {andrat}")
            # Ett serverfel som kunden också får hör inte till låset.
            for mall, status in serverfel:
                kund_svar = await c.get(_fyll(mall, ider), headers=kundens)
                if kund_svar.status_code < 500:
                    fel.append(f"GET {mall}: {status} (kunden {kund_svar.status_code})")
    assert not fel, "Läsningar som inte går rent med granskarens session:\n" + "\n".join(fel)
