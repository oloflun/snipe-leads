"""Foten syns överallt som mottagaren ser den (Anton 2026-12-11).

Henrik på Buddy kopierade foten ur utkastvyn: rå text med nakna adresser och
"Klicka här: https://…", lika stor som brödtexten. Mottagaren ser den
finstilt med länktext, men bara när mejlet bar en signatur. Nu gäller:

- HTML-delen sätter alltid foten finstilt, också utan signatur,
- varje utskick bär HTML-delen, också utan signatur,
- signaturens vy och testmejl bär kundens fot med provlänken.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.agent.leads_tools import provfot
from app.config import get_settings
from app.leads.scheduler import skicka_godkant
from app.leads.signatur import bygg_html
from app.leads.utskicksfot import bygg_fot
from app.main import app
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
KIM = str(uuid.uuid4())

FOT = bygg_fot(
    foretagsnamn="Exempelbolaget AB",
    orgnr="556000-0000",
    postadress="Storgatan 1, 111 22 Stockholm",
    lank="https://snajp.se/a/abcdefghijklmnop",
    policy_url="https://exempelbolaget.se/integritet",
    jag=True,
)
MEJL = f"Hej Anna,\n\nPassar ett kort samtal?\n\nVänliga hälsningar,\n\n{FOT}"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _finstilt(html: str) -> str:
    """Fotens block i HTML-delen."""
    start = html.index('<div style="margin-top:2em;color:#8a8a8a;font-size:11px;')
    return html[start:]


def test_foten_ar_finstilt_med_lanktext_ocksa_utan_signatur():
    html = bygg_html(MEJL, None)
    fot = _finstilt(html)
    # Hela frågan är länken; varken "Klicka här" eller en naken adress syns.
    assert '<a href="https://snajp.se/a/abcdefghijklmnop" style="color:#8a8a8a;">Vill du inte få fler mejl från mig</a>' in fot
    assert "Klicka här" not in html
    assert ">https://" not in html and ": https://" not in html
    assert '<a href="https://exempelbolaget.se/integritet"' in fot
    # Brödtexten står kvar i full storlek, före foten.
    assert html.index("Passar ett kort samtal?") < html.index("font-size:11px")
    assert "--" not in fot


def test_foten_ar_finstilt_nar_signaturblocket_inte_star_i_texten():
    # En signatur utan logotyp vars block inte står i texten: förut gick hela
    # mejlet, foten med, som vanliga stycken.
    html = bygg_html(MEJL, {"namn": "Kim Karlsson", "titel": "Säljare"})
    assert "Vill du inte få fler mejl från mig</a>" in _finstilt(html)
    assert "Klicka här" not in html


def test_ett_mejl_utan_fot_ar_bara_texten():
    html = bygg_html("Hej!\n\nEn text utan fot.", None)
    assert "En text utan fot." in html and "font-size:11px" not in html


class _Sandare:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, *, to, subject, body, html=None, **_):
        self.sent.append({"to": to, "body": body, "html": html})


@pytest.mark.anyio
async def test_utskicket_bar_html_delen_ocksa_utan_signatur():
    storage, provider = MemoryStorage(), _Sandare()
    item_id, _, _ = _seed(storage, autonomy="draft", scheduled_at=WITHIN_WINDOW_UTC)
    storage.outreach_messages[TENANT] = [m for m in storage.outreach_messages[TENANT] if m["thread_id"] != "historik"]
    storage.send_queue[TENANT][-1]["status"] = "awaiting_review"
    assert not storage.agent_settings.get((TENANT, "leads"), {}).get("signatur")

    utfall, skal = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)

    assert utfall == "sent", skal
    [mejl] = provider.sent
    # Förut gick ett mejl utan signatur som ren text, med foten i full storlek.
    assert mejl["html"], "ett mejl utan signatur ska också bära HTML-delen"
    assert mejl["html"].startswith("<!doctype html>") and "<p style=" in mejl["html"]
    # Textdelen är orörd: det är den guarden läser.
    assert mejl["body"] in [m["body"] for m in storage.outreach_messages[TENANT]]


@pytest.mark.anyio
async def test_provfoten_ar_kundens_fot_med_provlanken(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    storage = MemoryStorage()
    storage.tenants[TENANT] = {
        "id": TENANT, "name": "Exempelbolaget", "company_name": "Exempelbolaget AB", "orgnr": "556000-0000",
        "postal_address": "Storgatan 1, 111 22 Stockholm", "policy_url": "https://exempelbolaget.se/integritet",
    }
    storage.agent_settings[(TENANT, "leads")] = {"fot_avsandare": "jag"}

    fot = await provfot(storage, TENANT)
    assert fot.startswith("--\nExempelbolaget AB, org.nr 556000-0000\nStorgatan 1, 111 22 Stockholm\n")
    assert "https://exempelbolaget.se/integritet" in fot
    assert fot.endswith("Vill du inte få fler mejl från mig? Klicka här: https://snajp.se/a/prov")
    assert (await provfot(storage, TENANT, sprak="en")).endswith("from me? Click here: https://snajp.se/a/prov?l=en")
    # Till en funktionsadress: den korta foten, utan stycket om personuppgifter.
    assert "personuppgiftsansvarig" not in await provfot(storage, TENANT, personlig=False)

    # Utan företagsnamn eller publik adress finns ingen fot att visa.
    storage.tenants[TENANT] = {"id": TENANT}
    assert await provfot(storage, TENANT) == ""


class _Levererande:
    levererar = True

    def __init__(self) -> None:
        self.skickat: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, tags=None, headers=None):
        self.skickat.append({"to": to, "body": body, "html": html})


@pytest.mark.anyio
async def test_signaturens_vy_och_testmejl_bar_foten(monkeypatch):
    from app.leads import scheduler

    async def _identitet(storage, tenant_id, thread):
        return {"from_email": "hej@exempelbolaget.se", "from_name": "Exempelbolaget"}

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    monkeypatch.setattr(scheduler, "_avsandaridentitet", _identitet)
    provider = _Levererande()
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Fot {uuid.uuid4().hex[:6]}"})
            assert svar.status_code == 201, svar.text
            kund, tenant_id = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            app.state.storage.medlemmar[tenant_id] = {KIM}
            namn = (await app.state.storage.get_tenant(tenant_id))["name"]

            vy = await client.get("/api/leads/signaturer", headers=kund)
            assert vy.status_code == 200, vy.text
            fot = vy.json()["fot"]
            assert fot["sv"].startswith(f"--\n{namn}") and fot["sv"].endswith("Klicka här: https://snajp.se/a/prov")
            assert fot["en"].endswith("Click here: https://snajp.se/a/prov?l=en")

            kim = {**kund, "X-Snajp-User": KIM, "X-Snajp-Roll": "saljare", "X-Snajp-Egen-Adress": "kim@exempel.se"}
            prov = await client.post("/api/leads/signaturer/prov", headers=kim, json={"html": "<div><b>Kim Karlsson</b></div>", "galler": "alla"})
            assert prov.status_code == 200, prov.text
            [mejl] = provider.skickat
            # Signaturen, sedan foten med provlänken: ingen avregistreras av ett klick i testmejlet.
            assert mejl["body"].index("Kim Karlsson") < mejl["body"].index(f"--\n{namn}")
            assert mejl["body"].rstrip().endswith("https://snajp.se/a/prov")
            assert '<a href="https://snajp.se/a/prov" style="color:#8a8a8a;">Vill du inte få fler mejl från oss</a>' in mejl["html"]
            assert "<b>Kim Karlsson</b>" in mejl["html"] and "Klicka här" not in mejl["html"]


# --- Den minimala foten (Anton 2026-12-11, Buddys önskan) -------------------------------


def _minimal(**over) -> str:
    return bygg_fot(**{
        "foretagsnamn": "Exempelbolaget AB", "orgnr": "556000-0000", "postadress": "Storgatan 1, 111 22 Stockholm",
        "lank": "https://snajp.se/a/abcdefghijklmnop", "policy_url": "https://exempelbolaget.se/integritet",
        "kontakt_epost": "hej@exempelbolaget.se", "jag": True, "minimal": True, **over,
    })


def test_den_minimala_foten_ar_bolaget_policyn_och_avregistreringen():
    assert _minimal().split(chr(10)) == [
        "--",
        "Exempelbolaget AB, org.nr 556000-0000",
        "Så behandlar Exempelbolaget AB personuppgifter: https://exempelbolaget.se/integritet",
        "Vill du inte få fler mejl från mig? Klicka här: https://snajp.se/a/abcdefghijklmnop",
    ]
    # Samma fot till en funktionsadress.
    assert _minimal(personlig=False) == _minimal()
    # I mejlet: tre finstilta rader, två av dem länkar.
    html = bygg_html("Hej!" + chr(10) * 2 + _minimal(), None)
    assert "Storgatan" not in html and "personuppgiftsansvarig" not in html
    assert ">Så behandlar Exempelbolaget AB personuppgifter</a>" in html
    assert ">Vill du inte få fler mejl från mig</a>" in html


def test_utan_policylank_galler_den_vanliga_foten():
    # Policyn bär upplysningarna; utan länken hade ett mejl till en namngiven
    # person gått ut helt utan dem.
    fot = _minimal(policy_url="")
    assert "personuppgiftsansvarig" in fot and "Storgatan 1" in fot


def test_regel_4_godtar_policylanken_bara_hos_kunden_som_valt_det():
    from datetime import datetime, timezone

    from app.leads.send_guard import Avsandare, TenantHistorik, Utskick, _regel_2_avregistrering, _regel_4_personuppgiftsflagga

    def prova(*, minimal_fot: bool, text: str):
        kw = {
            "avsandare": Avsandare(foretagsnamn="Exempelbolaget AB", orgnr="556000-0000", postadress="", minimal_fot=minimal_fot),
            "utskick": Utskick(mottagare="anna.andersson@bolaget.se", amne="Hej", brodtext=text, foretagsnyckel="x", personlig_adress=True),
            "historik": None, "nu": datetime(2026, 12, 11, 9, tzinfo=timezone.utc),
        }
        return _regel_2_avregistrering(**kw) or _regel_4_personuppgiftsflagga(**kw)

    assert TenantHistorik  # importen prövar att modulen står kvar som den var
    mejl = "Hej Anna!" + chr(10) * 2 + _minimal()
    assert prova(minimal_fot=True, text=mejl) is None
    # Samma text hos en kund utan valet stoppas, som förut.
    stoppad = prova(minimal_fot=False, text=mejl)
    assert stoppad is not None and stoppad.regel == "4_personuppgiftsflagga"
    # Valet släpper aldrig ett mejl utan policylänken.
    utan = "Hej Anna!" + chr(10) * 2 + "--" + chr(10) + "Exempelbolaget AB" + chr(10) + "Klicka här: https://snajp.se/a/abcdefghijklmnop"
    assert prova(minimal_fot=True, text=utan) is not None


@pytest.mark.anyio
async def test_utkastets_fot_foljer_kundens_val_men_kaspr_kontakten_far_kallan(monkeypatch):
    from app.agent.leads_tools import lagstadgad_fot

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    storage = MemoryStorage()
    storage.tenants[TENANT] = {
        "id": TENANT, "name": "Exempelbolaget", "company_name": "Exempelbolaget AB", "orgnr": "556000-0000",
        "postal_address": "Storgatan 1, 111 22 Stockholm", "policy_url": "https://exempelbolaget.se/integritet",
    }
    storage.agent_settings[(TENANT, "leads")] = {"fot_form": "minimal"}

    text = await lagstadgad_fot(storage, TENANT, "anna.andersson@bolaget.se", "Hej Anna!")
    fot = text[text.index("--"):].split(chr(10))
    assert len(fot) == 4 and fot[1] == "Exempelbolaget AB, org.nr 556000-0000"
    assert fot[2].endswith("https://exempelbolaget.se/integritet") and "/a/" in fot[3]
    assert (await provfot(storage, TENANT)).count(chr(10)) == 3

    # Kasprs villkor kräver att källan sägs i mejlet: den kontakten får hela stycket.
    kaspr = await lagstadgad_fot(storage, TENANT, "anna.andersson@bolaget.se", "Hej Anna!", kontakt_kalla="kaspr")
    assert "personuppgiftsansvarig" in kaspr and "Kaspr" in kaspr
