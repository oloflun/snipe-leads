"""P12, Kaspr: infrastrukturen byggs, källan slås inte på (docs/plan-buddy/p12.md).

Det som prövas här, utan ett enda anrop mot Kaspr eller LinkedIn:

* anropet följer Kasprs dokumentation (fälten i docs/plan-buddy/p12.md) och ber bara om
  jobbadressen;
* svaret läses så att bara en jobbadress på bolagets domän blir kvar: aldrig
  `personalEmails`, aldrig telefon;
* brytaren per kund är av som standard, kunden kan inte slå på den genom sina
  inställningar, och den kräver också nyckeln och att policyn nämner leverantören;
* bolagets egen sajt har företräde: ett lead med kontakt frågas aldrig;
* kontaktens källa, datum och profil sparas på prospektet, och foten säger källan.
"""

from __future__ import annotations

import ast
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.leads.sources import kaspr
from app.storage.memory import MemoryStorage

APP = Path(__file__).resolve().parents[2] / "app"
NU = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
PROFIL = "https://www.linkedin.com/in/kim-exempel"

#: Dokumentationens exempelsvar i form (Stoplight, POST /profile/linkedin, v2), med våra påhittade värden.
SVAR = {
    "profile": {
        "id": "kim-exempel",
        "name": "Kim Exempel",
        "firstName": "Kim",
        "lastName": "Exempel",
        "professionalEmails": ["kim@annat-bolag.test", "kim.exempel@exempelbolaget.test"],
        "starryProfessionalEmail": "kim.exempel@exempelbolaget.test",
        "personalEmails": ["kim.privat@gmail.com"],
        "starryPersonalEmail": "kim.privat@gmail.com",
        "phones": ["+46701740601"],
        "starryPhone": "+46701740601",
        "title": "VD",
        "companyName": "Exempelbolaget AB",
        "company": {"domains": ["exempelbolaget.test"]},
    }
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- Anropet ----------------------------------------------------------------


def test_anropet_foljer_dokumentationen_och_ber_bara_om_jobbadressen():
    url, huvuden, kropp = kaspr.anrop(PROFIL, "Kim Exempel", nyckel="hemlig")
    assert url == "https://api.developers.kaspr.io/profile/linkedin"
    assert huvuden == {
        "authorization": "Bearer hemlig",
        "accept-version": "v2.0",
        "Content-Type": "application/json",
    }
    assert kropp == {
        "id": PROFIL,
        "name": "Kim Exempel",
        "dataToGet": ["workEmail"],
        "requiredData": ["workEmail"],
    }


@pytest.mark.parametrize(
    "adress",
    [
        "https://www.linkedin.com/sales/lead/ACwAA,NAME_SEARCH",  # Sales Navigator tas inte av API:t
        "https://www.linkedin.com/company/exempelbolaget",  # ett bolag, ingen person
        "https://exempel.test/in/kim",
        "javascript:alert(1)",
        "",
    ],
)
def test_bara_en_personprofil_pa_linkedin_ar_ett_giltigt_id(adress):
    assert not kaspr.giltig_profil(adress)
    with pytest.raises(ValueError):
        kaspr.anrop(adress, "Kim Exempel", nyckel="hemlig")


def test_en_personprofil_ar_giltig():
    assert kaspr.giltig_profil(PROFIL)
    assert kaspr.giltig_profil("https://linkedin.com/in/kim-exempel/")
    assert kaspr.giltig_profil("https://se.linkedin.com/in/kim-exempel")


# -- Svaret -----------------------------------------------------------------


def test_svaret_ger_bara_en_jobbadress_pa_bolagets_doman():
    kontakt = kaspr.tolka(SVAR, webb="https://www.exempelbolaget.test")
    assert kontakt == kaspr.Kontakt(namn="Kim Exempel", roll="VD", epost="kim.exempel@exempelbolaget.test")


def test_svaret_ger_aldrig_en_privat_adress_eller_telefon():
    bara_privat = {"profile": {**SVAR["profile"], "professionalEmails": [], "starryProfessionalEmail": None}}
    assert kaspr.tolka(bara_privat, webb="https://www.exempelbolaget.test") is None
    # En "jobbadress" på en allmän e-postdomän är ingen jobbadress.
    gmail = {"profile": {**SVAR["profile"], "professionalEmails": ["kim@gmail.com"], "starryProfessionalEmail": "kim@gmail.com"}}
    assert kaspr.tolka(gmail, webb="https://www.exempelbolaget.test") is None
    # En jobbadress på ett annat bolags domän är inte kontaktens hos det här bolaget.
    annat = {"profile": {**SVAR["profile"], "professionalEmails": ["kim@annat-bolag.test"], "starryProfessionalEmail": None}}
    assert kaspr.tolka(annat, webb="https://www.exempelbolaget.test") is None
    # Varken numret eller den privata adressen finns i det som lämnas.
    kontakt = kaspr.tolka(SVAR, webb="https://www.exempelbolaget.test")
    assert "gmail" not in repr(kontakt) and "4670" not in repr(kontakt)


@pytest.mark.parametrize("svar", [None, {}, {"profile": None}, {"profile": {"professionalEmails": "inte en lista"}}, [], "text"])
def test_ett_svar_i_okand_form_ger_ingen_kontakt(svar):
    assert kaspr.tolka(svar, webb="https://www.exempelbolaget.test") is None


def test_utan_webbplats_godtas_ingen_adress():
    """Bolagets webbplats avgör vad som är bolagets domän. Utan den går en jobbadress
    inte att knyta till bolaget, och då används den inte."""
    assert kaspr.tolka(SVAR, webb=None) is None


# -- Brytaren och kraven ----------------------------------------------------


@pytest.mark.anyio
async def test_brytaren_ar_av_som_standard_och_kraver_nyckel_och_policy(monkeypatch):
    storage = MemoryStorage()
    tid = (await storage.list_tenants())[0]["id"]
    monkeypatch.delenv("KASPR_API_KEY", raising=False)
    assert await kaspr.saknas(storage, tid) == ["brytare", "nyckel", "policy"]
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.BRYTARE, varde=True)
    assert await kaspr.saknas(storage, tid) == ["nyckel", "policy"]
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    assert await kaspr.saknas(storage, tid) == ["policy"]
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.POLICYKRAV, varde=True)
    assert await kaspr.saknas(storage, tid) == []
    # Ett värde som inte är exakt True slår inte på något.
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.BRYTARE, varde="true")
    assert await kaspr.saknas(storage, tid) == ["brytare"]


@pytest.mark.anyio
async def test_kunden_kan_inte_sla_pa_brytaren_genom_sina_installningar():
    storage = MemoryStorage()
    tid = (await storage.list_tenants())[0]["id"]
    await storage.set_agent_settings(
        tid, agent_type="leads", settings={kaspr.BRYTARE: True, kaspr.POLICYKRAV: True, "automation": {}}
    )
    sparat = await storage.get_agent_settings(tid, agent_type="leads")
    assert kaspr.BRYTARE not in sparat and kaspr.POLICYKRAV not in sparat


def test_ingen_kod_slar_pa_brytaren_i_den_har_omgangen():
    """Brytaren finns men går inte att slå på i gränssnittet (instruktionen, tillägg C).
    Ingen väg i appen skriver nycklarna; det enda sättet är en människa med databasen."""
    traffar = []
    for fil in APP.rglob("*.py"):
        text = fil.read_text(encoding="utf-8")
        for m in re.finditer(r"satt_agent_installning\(([^)]*)\)", text, re.S):
            if "BRYTARE" in m.group(1) or "POLICYKRAV" in m.group(1) or "kaspr" in m.group(1).lower():
                traffar.append(fil.relative_to(APP).as_posix())
    assert traffar == []
    from app.storage.base import RIKTADE_INSTALLNINGAR

    assert kaspr.BRYTARE in RIKTADE_INSTALLNINGAR and kaspr.POLICYKRAV in RIKTADE_INSTALLNINGAR


def test_modulen_anropar_bara_kaspr_och_aldrig_linkedin():
    """Inga LinkedIn-anrop: profiladressen är bara ett värde som skickas till Kaspr."""
    kalla = (APP / "leads" / "sources" / "kaspr.py").read_text(encoding="utf-8")
    trad = ast.parse(kalla)
    strangar = [n.value for n in ast.walk(trad) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    adresser = {s for s in strangar if re.match(r"https?://", s)}
    assert adresser == {"https://api.developers.kaspr.io"}
    # Koden (inte dokumentationen, som nämner ScrapeGraph för att säga att den inte används).
    moduler = [a.name for n in ast.walk(trad) if isinstance(n, ast.Import) for a in n.names]
    moduler += [n.module or "" for n in ast.walk(trad) if isinstance(n, ast.ImportFrom)]
    namn = [n.id for n in ast.walk(trad) if isinstance(n, ast.Name)] + [n.attr for n in ast.walk(trad) if isinstance(n, ast.Attribute)]
    assert not [m for m in moduler + namn if "scrapegraph" in m.lower() or "linkedin" in m.lower()]
    assert not [m for m in moduler if m.split(".")[-1] in ("discovery_scrape", "scrape", "playwright")]


# -- Berikningen -------------------------------------------------------------


class Klient:
    """Nätet, stubbat: inget anrop lämnar testet."""

    def __init__(self, status: int = 200, svar=SVAR):
        self.anrop: list[tuple] = []
        self.status, self.svar = status, svar

    async def __call__(self, url, huvuden, kropp):
        self.anrop.append((url, huvuden, kropp))
        return self.status, self.svar


async def _kund_med_lead(storage, *, kontakt: str | None = None, pa: bool = True):
    tid = (await storage.list_tenants())[0]["id"]
    if pa:
        await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.BRYTARE, varde=True)
        await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.POLICYKRAV, varde=True)
    p = await storage.create_prospect(tid, company_name="Exempelbolaget AB", contact_email=kontakt)
    await storage.update_prospect(tid, p["id"], website="https://www.exempelbolaget.test")
    return tid, p["id"]


@pytest.mark.anyio
async def test_berikningen_sparar_kallan_datumet_och_profilen(monkeypatch):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage)
    klient = Klient()
    ut = await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU)
    assert ut is not None and len(klient.anrop) == 1
    p = await storage.get_prospect(tid, pid)
    assert p["contact_email"] == "kim.exempel@exempelbolaget.test"
    assert p["contact_name"] == "Kim Exempel" and p["contact_role"] == "VD"
    assert p["kontakt_kalla"] == "kaspr" and p["kontakt_profil_url"] == PROFIL
    assert p["kontakt_hamtad_at"] == NU


@pytest.mark.anyio
async def test_bolagets_sajt_har_foretrade_och_ingen_fraga_stalls(monkeypatch):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage, kontakt="info@exempelbolaget.test")
    klient = Klient()
    assert await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU) is None
    assert klient.anrop == []
    p = await storage.get_prospect(tid, pid)
    assert p["contact_email"] == "info@exempelbolaget.test" and not p.get("kontakt_kalla")


@pytest.mark.anyio
async def test_med_brytaren_av_stalls_ingen_fraga(monkeypatch):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage, pa=False)
    klient = Klient()
    assert await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU) is None
    assert klient.anrop == []


@pytest.mark.anyio
@pytest.mark.parametrize("status,svar", [(402, {"message": "No credits left"}), (429, {"message": "Too many requests"}), (404, None), (200, {"profile": {"professionalEmails": []}})])
async def test_ett_svar_utan_jobbadress_andrar_inget(monkeypatch, status, svar):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage)
    klient = Klient(status, svar)
    assert await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU) is None
    assert len(klient.anrop) == 1
    p = await storage.get_prospect(tid, pid)
    assert not p.get("contact_email") and not p.get("kontakt_kalla")


# -- Foten ------------------------------------------------------------------


def test_foten_sager_kaspr_och_klarar_sandspärren():
    from app.leads.send_guard import SKICKA, Avsandare, Leveransutfall, TenantHistorik, Utskick, check_send_guard
    from app.leads.utskicksfot import avregistreringslank, bygg_fot, fotkalla

    assert fotkalla(None) == "offentliga företagsuppgifter"
    assert fotkalla("kaspr").startswith("Kaspr, en leverantör av yrkesmässiga kontaktuppgifter")
    fot = bygg_fot(
        foretagsnamn="Exempelbolaget AB",
        orgnr="556000-0000",
        postadress="Exempelgatan 1, 111 11 Stockholm",
        lank=avregistreringslank("https://snajp.se", "a" * 32),
        policy_url="https://exempelbolaget.test/integritet",
        kalla=fotkalla("kaspr"),
    )
    assert "hämtad ur Kaspr, en leverantör av yrkesmässiga kontaktuppgifter, och vi vill ta en första affärskontakt" in fot
    beslut = check_send_guard(
        avsandare=Avsandare(foretagsnamn="Exempelbolaget AB", orgnr="556000-0000", postadress="Exempelgatan 1, 111 11 Stockholm"),
        utskick=Utskick(
            mottagare="kim.exempel@kund.test",
            amne="En fråga",
            brodtext="Hej,\n\nEtt kort erbjudande.\n\n" + fot,
            foretagsnyckel="kund.test",
            personlig_adress=True,
        ),
        historik=TenantHistorik(
            skickade_totalt=50, skickade_idag=0, tenant_alder_dagar=400, storsta_dagsvolym=100,
            leverans=Leveransutfall(skickade=0, studsade=0, klagomal=0), senaste_kontakt_med_foretaget=None,
            suppressions=frozenset(), tidigare_kontaktade=frozenset(), egna_kunder=frozenset(),
        ),
        nu=datetime(2026, 8, 25, 8, 0, tzinfo=timezone.utc),
    )
    assert beslut.atgard == SKICKA, beslut.skal


@pytest.fixture
def fotmiljo(monkeypatch):
    """Avregistreringslänkens bas, som foten kräver. Kundens uppgifter sätts av _kund."""
    monkeypatch.setenv("PUBLIK_BAS_URL", "https://snajp.se")
    from app.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _kund(storage: MemoryStorage) -> str:
    """Testets eget underlag för en fot (granskningen 2026-12-06: testet hoppade
    annars över sig självt om demokunden saknade det)."""
    tid = (await storage.list_tenants())[0]["id"]
    storage.tenants[tid].update(
        name="Exempelbolaget AB", company_name="Exempelbolaget AB", orgnr="556000-0000",
        postal_address="Exempelgatan 1, 111 11 Stockholm",
    )
    return tid


@pytest.mark.anyio
async def test_den_lagstadgade_foten_laser_leadets_kalla(fotmiljo):
    from app.agent.leads_tools import lagstadgad_fot

    storage = MemoryStorage()
    tid = await _kund(storage)
    utan = await lagstadgad_fot(storage, tid, "kim.exempel@kund.test", "Hej,\n\nText.")
    med = await lagstadgad_fot(storage, tid, "kim.exempel@kund.test", "Hej,\n\nText.", kontakt_kalla="kaspr")
    # Avregistreringsraden i spår A:s form efter P3 (sammanslagningen buddy/samlat).
    from app.leads.utskicksfot import AVREGISTRERA

    assert AVREGISTRERA in utan and AVREGISTRERA in med
    assert "Kaspr" not in utan and "Kaspr, en leverantör av yrkesmässiga kontaktuppgifter" in med


@pytest.mark.anyio
async def test_en_kontakt_fran_kaspr_far_alltid_kallmeningen(fotmiljo):
    """Granskningen K2: den korta foten till en funktionsadress hoppar över
    källmeningen. En adress från Kaspr ska alltid säga varifrån den kom."""
    from app.agent.leads_tools import lagstadgad_fot

    storage = MemoryStorage()
    tid = await _kund(storage)
    kort = await lagstadgad_fot(storage, tid, "info@kund.test", "Hej,\n\nText.")
    assert "hämtad ur" not in kort  # bolagets egen adress: den korta foten, som förut
    fot = await lagstadgad_fot(storage, tid, "info@kund.test", "Hej,\n\nText.", kontakt_kalla="kaspr")
    assert "hämtad ur Kaspr, en leverantör av yrkesmässiga kontaktuppgifter" in fot


async def _kaspr_trad(storage: MemoryStorage, tid: str, *, kalla: str | None = "kaspr") -> tuple[dict, dict]:
    p = await storage.create_prospect(tid, company_name="Kundbolaget AB", contact_email="kim.exempel@kund.test")
    if kalla:
        await storage.update_prospect(tid, p["id"], kontakt_kalla=kalla, kontakt_hamtad_at=NU, kontakt_profil_url=PROFIL)
    trad = await storage.ensure_outreach_thread(tid, prospect_id=p["id"])
    return p, trad


@pytest.mark.anyio
async def test_koningen_ger_foten_leadets_kalla(fotmiljo):
    """Köningens väg (_med_lagstadgad_fot): källan läses via tråden när den inte
    skickas in, och den som skickas in används utan en ny läsning."""
    from app.agent.leads_context import OutreachContext
    from app.agent.leads_tools import _med_lagstadgad_fot

    storage = MemoryStorage()
    tid = await _kund(storage)
    _, trad = await _kaspr_trad(storage, tid)
    ctx = OutreachContext(storage=storage, tenant_id=tid, thread_id=str(trad["id"]), prospect_email="kim.exempel@kund.test")
    assert "hämtad ur Kaspr" in await _med_lagstadgad_fot(ctx, "Hej,\n\nText.")

    async def las_inte(*_a, **_k):
        raise AssertionError("källan skickades in och ska inte läsas igen")

    storage.get_outreach_thread = las_inte  # type: ignore[method-assign]
    assert "hämtad ur Kaspr" in await _med_lagstadgad_fot(ctx, "Hej,\n\nText.", kontakt_kalla="kaspr")
    vanlig = await _med_lagstadgad_fot(ctx, "Hej,\n\nText.", kontakt_kalla=None)
    assert "hämtad ur offentliga företagsuppgifter" in vanlig and "Kaspr" not in vanlig


@pytest.mark.anyio
@pytest.mark.parametrize(("kalla", "vantat"), [("kaspr", "hämtad ur Kaspr"), (None, "hämtad ur offentliga företagsuppgifter")])
async def test_godkannandet_bygger_foten_med_leadets_kalla(fotmiljo, kalla, vantat):
    """_fot_vid_godkannande byter foten mot den aktuella, med prospektets källa."""
    from app.leads.scheduler import _fot_vid_godkannande

    storage = MemoryStorage()
    tid = await _kund(storage)
    _, trad = await _kaspr_trad(storage, tid, kalla=kalla)
    meddelande_id = "m-kaspr-1"
    storage.outreach_messages.setdefault(tid, []).append(
        {"id": meddelande_id, "thread_id": str(trad["id"]), "direction": "outbound", "sent_at": None,
         "body": "Hej Kim,\n\nEn idé.", "subject": "En idé"}
    )
    await _fot_vid_godkannande(storage, tid, {"id": "k1", "thread_id": str(trad["id"])})
    body = next(m for m in storage.outreach_messages[tid] if m["id"] == meddelande_id)["body"]
    assert vantat in body
    if kalla is None:
        assert "Kaspr" not in body


# -- Bara personliga jobbadresser (granskningen K3) ---------------------------


@pytest.mark.parametrize(
    "adress",
    ["info@exempelbolaget.test", "kontakt@exempelbolaget.test", "hr@exempelbolaget.test",
     "faktura@exempelbolaget.test", "noreply@exempelbolaget.test", "jobb@exempelbolaget.test"],
)
def test_tolka_godtar_ingen_funktions_hr_eller_robotadress(adress):
    svar = {"profile": {"name": "Kim Exempel", "starryProfessionalEmail": adress}}
    assert kaspr.tolka(svar, webb="https://www.exempelbolaget.test") is None


def test_tolka_tar_nasta_adress_nar_den_forsta_ar_en_funktionsadress():
    svar = {"profile": {"name": "Kim Exempel", "starryProfessionalEmail": "info@exempelbolaget.test",
                        "professionalEmails": ["kim.exempel@exempelbolaget.test"]}}
    k = kaspr.tolka(svar, webb="https://www.exempelbolaget.test")
    assert k is not None and k.epost == "kim.exempel@exempelbolaget.test"


@pytest.mark.parametrize(
    ("webb", "doman"),
    [
        ("https://www.facebook.com/bolaget", "facebook.com"),
        ("https://www.hitta.se/bolaget", "hitta.se"),
        ("https://www.linkedin.com/company/bolaget", "linkedin.com"),
        # Webbhotellens underdomäner: ar_arbetsmejl godtar en adress på överdomänen.
        ("https://bolaget.wixsite.com/start", "wixsite.com"),
        ("https://bolaget.business.site", "business.site"),
    ],
)
def test_en_katalog_eller_plattform_ar_inte_bolagets_doman(webb, doman):
    svar = {"profile": {"name": "Kim", "starryProfessionalEmail": f"kim@{doman}"}}
    assert kaspr.tolka(svar, webb=webb) is None


# -- Källan följer adressen (granskningen K5) ---------------------------------


@pytest.mark.anyio
async def test_kallan_nollas_nar_kontaktadressen_byts():
    """Kundens PATCH, _uppgradera_kontakt och listans adressbyte går alla genom
    update_prospect(contact_email=...). En ny adress utan ny källa är inte Kasprs."""
    storage = MemoryStorage()
    tid = (await storage.list_tenants())[0]["id"]
    p = await storage.create_prospect(tid, company_name="Exempelbolaget AB")
    await storage.update_prospect(
        tid, p["id"], contact_email="kim.exempel@exempelbolaget.test", kontakt_kalla="kaspr",
        kontakt_hamtad_at=NU, kontakt_profil_url=PROFIL,
    )
    # Samma adress igen (en omsökning som hittar samma): källan står kvar.
    await storage.update_prospect(tid, p["id"], contact_email="Kim.Exempel@exempelbolaget.test".lower())
    assert (await storage.get_prospect(tid, p["id"]))["kontakt_kalla"] == "kaspr"
    # Annat fält: källan står kvar.
    await storage.update_prospect(tid, p["id"], status="contacted")
    assert (await storage.get_prospect(tid, p["id"]))["kontakt_kalla"] == "kaspr"
    # Ny adress: källa, tid och profil nollas.
    await storage.update_prospect(tid, p["id"], contact_email="info@exempelbolaget.test")
    rad = await storage.get_prospect(tid, p["id"])
    assert rad["contact_email"] == "info@exempelbolaget.test"
    assert (rad.get("kontakt_kalla"), rad.get("kontakt_hamtad_at"), rad.get("kontakt_profil_url")) == (None, None, None)
    # Ny adress MED ny källa (berika): källan sätts.
    await storage.update_prospect(tid, p["id"], contact_email="ny.person@exempelbolaget.test", kontakt_kalla="kaspr", kontakt_hamtad_at=NU, kontakt_profil_url=PROFIL)
    assert (await storage.get_prospect(tid, p["id"]))["kontakt_kalla"] == "kaspr"


def test_postgres_nollar_kallan_i_samma_sats():
    """Postgres: nollningen står i samma SET som adressen, jämförd mot radens gamla
    adress (SET läser radens värden före uppdateringen), och tål att 203 inte är körd."""
    src = (APP / "storage" / "postgres.py").read_text(encoding="utf-8")
    start = src.index("    async def update_prospect(")
    kropp = src[start : src.index("\n    async def ", start + 10)]
    assert '= case when contact_email is distinct from {ny_adress} then null else {falt} end' in kropp
    assert '("kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url")' in kropp
    assert '"contact_email" in fields and "kontakt_kalla" not in fields' in kropp
    assert "UndefinedColumnError" in kropp


# -- Kontrollerna före frågan (granskningen, småsak) --------------------------
#
# Varje fråga kostar en kredit. Ett testlead, en kund i testläge, en enskild firma
# och ett spärrat lead frågas aldrig; en adress på spärrlistan sparas inte.


@pytest.mark.anyio
@pytest.mark.parametrize("fall", ["test", "example", "enskild", "spärrad"])
async def test_berika_fragar_inte_for_ett_lead_som_inte_far_kontaktas(monkeypatch, fall):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage)
    if fall in ("test", "example"):
        await storage.update_prospect(tid, pid, origin=fall)
    elif fall == "enskild":
        await storage.update_prospect(tid, pid, orgnr="7501011234")  # personnummer: enskild firma
    else:
        await storage.update_prospect(tid, pid, status="suppressed")
    klient = Klient()
    assert await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU) is None
    assert klient.anrop == []


@pytest.mark.anyio
async def test_berika_fragar_inte_hos_en_kund_i_testlage(monkeypatch):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage)

    async def i_testlage(*_a, **_k):
        return True

    from app import testlage

    monkeypatch.setattr(testlage, "ar_testlage", i_testlage)
    klient = Klient()
    assert await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU) is None
    assert klient.anrop == []


@pytest.mark.anyio
async def test_en_sparrad_adress_ur_svaret_sparas_inte(monkeypatch):
    monkeypatch.setenv("KASPR_API_KEY", "hemlig")
    storage = MemoryStorage()
    tid, pid = await _kund_med_lead(storage)
    await storage.add_suppression(tid, email="kim.exempel@exempelbolaget.test", reason="unsubscribe")
    klient = Klient()
    assert await kaspr.berika(storage, tid, pid, profil_url=PROFIL, namn="Kim Exempel", klient=klient, nu=NU) is None
    p = await storage.get_prospect(tid, pid)
    assert not p.get("contact_email") and not p.get("kontakt_kalla")
