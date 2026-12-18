"""Struktur B: det korta utskicket (Sebbe 2026-11-05, app/leads/utkaststruktur.py).

Sebbes krav, som rutin för varje B-utskick:

1. Utgår från förebilderna, för Iris och för Supportagenten.
2. Samma signatur, logga, disclaimer (lagstadgad fot), typsnitt och färg som
   A: B köas genom exakt samma väg, och svansen efter brödtexten är
   byte-identisk med A:s för samma kund och mottagare.
3. Lika anpassat till mottagaren: researchen och tilltalet följer med.
4. Samma administrativa funktioner: granskningskön, Skapa om utkast (som
   behåller B), godkänn och skicka.
5. A är oförändrad.
"""

import json
from unittest.mock import patch

import pytest

from app.agent.leads_research_v2 import run_outreach_draft_v2
from app.api.schemas import LeadsBatchRequest
from app.leads import erbjudanden, utkaststruktur
from app.leads import stilkontroll as stil
from app.leads.signatur import bygg_html, dela_utkast, normalisera
from app.storage.memory import MemoryStorage


@pytest.fixture(autouse=True)
def _inte_snajps_egen_form(monkeypatch):
    """A prövas här som för en kund. Snajps egna utskick i A har Snajps egen
    form sedan 2026-12-18 (tests/leads/test_snajpform.py)."""
    from app.leads import utkaststruktur

    async def _nej(*_a, **_k):
        return False

    monkeypatch.setattr(utkaststruktur, "ar_snajps", _nej)

TENANT = "tenant-a"
SIG = {
    "namn": "Sebastian Bergman",
    "titel": "Snajp Support | AI för leads och kundtjänst",
    "telefon": "+46 70 360 05 64",
    "epost": "snajpsupport@gmail.com",
    "ort": "Umeå & Göteborg",
    "webb": "www.snajp.se",
    "bolag": "Snajp AB",
    "logotyp_url": "https://web.example/epost/snajp-logga.png",
}
IRIS = "Iris, leadsagenten"
SUPPORT = "Supportagenten"
UTFALL_IRIS = "40–50 nya företag i veckan som passar er, med ett färdigt första mejl till varje"


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- valet -------------------------------------------------------------------


@pytest.mark.parametrize(("varde", "vantat"), [(None, "a"), ("", "a"), ("A", "a"), ("x", "a"), ("b", "b"), ("B", "b")])
def test_okant_varde_ar_a(varde, vantat):
    assert utkaststruktur.normalisera(varde) == vantat


def test_batchen_tar_emot_strukturen_och_produkten_ar_standard():
    """Sedan planen P6 avgör produkten upplägget när Kör Iris inte väljer
    (None, upplagg.for_trad). En kund utan produktrad får A som förut."""
    assert LeadsBatchRequest().struktur is None
    assert LeadsBatchRequest(struktur="b").struktur == "b"
    with pytest.raises(ValueError):
        LeadsBatchRequest(struktur="c")


def test_processa_om_utan_val_behaller_forra_strukturen():
    """Skapa om utkast utan val = None, som jobbet läser som leadets förra
    struktur (utkaststruktur.tidigare); ett uttryckligt val gäller."""
    from app.api.schemas import ProcessaOmRequest

    assert ProcessaOmRequest(prospect_ids=["x"], scope="utkast").struktur is None
    assert ProcessaOmRequest(prospect_ids=["x"], scope="utkast", struktur="b").struktur == "b"


def test_varianterna_ar_deterministiska_och_ungefar_rätt_andel():
    erb = [utkaststruktur.med_erbjudande(TENANT, f"p-{i}") for i in range(900)]
    ing = [utkaststruktur.med_ingang(TENANT, f"p-{i}") for i in range(900)]
    assert 0.25 < sum(erb) / 900 < 0.42
    # Sedan 2026-12-18 (Sebbe) bär varje B-mejl stycket om dem och om agenten
    # före frågan; förut en tredjedel var (bara frågan, en rad om dem, piloten).
    assert all(ing)
    assert utkaststruktur.med_erbjudande(TENANT, "p-1") == utkaststruktur.med_erbjudande(TENANT, "p-1")


# -- förebilderna ---------------------------------------------------------------


def test_blocket_bar_forebilderna_for_ratt_agent():
    iris = utkaststruktur.block(produkt=IRIS, nytta="hittar kunder", utfall=UTFALL_IRIS, villkor=None, ingang=False)
    sup = utkaststruktur.block(produkt=SUPPORT, nytta="svarar", utfall="", villkor=None, ingang=True)
    # Förebilderna står med styckebrytningen som " / " i blocket.
    def rad(e: str) -> str:
        return e.replace("\n\n", " / ")

    assert all(rad(e) in iris for e in utkaststruktur.FOREBILDER["leads"])
    assert not any(rad(e) in iris for e in utkaststruktur.FOREBILDER["support"])
    assert all(rad(e) in sup for e in utkaststruktur.FOREBILDER["support"])
    assert UTFALL_IRIS in iris
    # Utan kort utfall bygger frågan på nyttan.
    assert "svarar" in sup
    # Utan erbjudande: inget villkorsblock, och uttryckligen ingen pilot.
    assert "Villkor för erbjudandet" not in iris and "ingen pilot" in iris
    # En annan kunds produkt får formreglerna men inga Snajp-förebilder.
    annan = utkaststruktur.block(produkt="Takläggning", nytta="tak", utfall="", villkor=None, ingang=False)
    assert "Förebilder" not in annan and "Mejlets struktur: B" in annan


def test_ingangen_finns_alltid_ocksa_med_erbjudandet():
    """Förut (2026-11-05) kombinerades ingången och erbjudandet aldrig, för
    att hålla B under 60 ord. Sedan 2026-12-18 (Sebbe) presenterar varje
    B-mejl agenten före frågan, med eller utan piloten, inom 90 ord."""
    for i in range(600):
        assert utkaststruktur.med_ingang(TENANT, f"p-{i}")


@pytest.mark.parametrize(
    ("villkor", "vantat"),
    [
        (
            "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris i tre månader, med alla funktioner. "
            "Du får upp till 50 % rabatt om du stannar efteråt. Handling: den som vill testa själv kan titta på "
            "demon på snajp.se/demo.",
            "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris i tre månader, med alla funktioner.",
        ),
        ("Fem leads gratis. Handling: svara på mejlet.", "Fem leads gratis."),
        ("Handling: svara.", ""),
        (None, ""),
    ],
)
def test_b_far_bara_villkorens_forsta_mening_utan_handling(villkor, vantat):
    assert utkaststruktur.kort_villkor(villkor) == vantat


def test_med_erbjudandet_star_villkoren_i_blocket():
    blocket = utkaststruktur.block(produkt=IRIS, nytta="x", utfall="", villkor="Pilot i tre månader.", ingang=False)
    assert "### Villkor för erbjudandet\nPilot i tre månader." in blocket
    assert "ingen pilot" not in blocket


@pytest.mark.parametrize(
    ("produkt", "brodtext"),
    [(IRIS, e) for e in utkaststruktur.FOREBILDER["leads"]]
    + [(SUPPORT, e) for e in utkaststruktur.FOREBILDER["support"]],
)
def test_forebilderna_passerar_b_grinden(produkt, brodtext):
    """Förebilderna är nivån: grinden får inte fälla dem, annars skrivs varje
    B-mejl om bort från dem."""
    mejl = f"Hej,\n\n{brodtext}"
    # Förebilden med piloten prövas mot villkoren, som mejlen med erbjudandet.
    villkor = "Just nu tar vi in 20 företag i en kostnadsfri pilot." if "pilot" in brodtext else None
    fynd = stil.kontrollera(mejl, struktur="b").anmarkningar + stil.erbjudande_fynd(
        mejl, villkor=villkor, produkt=produkt
    )
    assert [a.kod for a in fynd] == []


def test_b_slutar_med_fragan_och_a_gor_det_aldrig():
    fraga = "Hej,\n\nOm vår agent Iris kunde ta fram nya företag åt er, skulle det vara till nytta?"
    inbjudan = "Hej,\n\nVår agent Iris tar fram nya företag åt er. Titta gärna på demon."
    assert "slutar_med_fraga" in [a.kod for a in stil.kontrollera(fraga).anmarkningar]
    assert "slutar_med_fraga" not in [a.kod for a in stil.kontrollera(fraga, struktur="b").anmarkningar]
    assert "b_utan_fraga" in [a.kod for a in stil.kontrollera(inbjudan, struktur="b").anmarkningar]


def test_b_har_eget_ordtak():
    lang = "Hej,\n\n" + "Vår agent Iris hjälper er. " * 20 + "Skulle det vara till nytta?"
    assert "for_langt" in [a.kod for a in stil.kontrollera(lang, struktur="b").anmarkningar]


def test_b_mejlens_gemensamma_fraga_falls_inte_mot_varandra():
    ett = "Hej,\n\nOm vår agent Iris kunde ta fram 40–50 nya företag i veckan som passar er, skulle det hjälpa?"
    tva = "Hej,\n\nOm vår agent Iris kunde ta fram 40–50 nya byggföretag i veckan som passar er, skulle det vara användbart?"
    assert stil.mot_andra(tva, [ett], struktur="b") == []
    # Ordagrant samma ingång fälls fortfarande.
    assert [a.kod for a in stil.mot_andra(ett, [ett], struktur="b")] == ["samma_ingang"]


# -- kundens korta utfall -------------------------------------------------------


def test_kort_utfall_normaliseras_och_kravs_galla_en_produkt():
    val = erbjudanden.validera([], {}, [IRIS, SUPPORT], kort_utfall={"iris, leadsagenten": f"  {UTFALL_IRIS} "})
    assert erbjudanden.kort_utfall_for(val, IRIS) == UTFALL_IRIS
    assert erbjudanden.kort_utfall_for(val, SUPPORT) == ""
    assert "kort_utfall" not in erbjudanden.normalisera({})
    with pytest.raises(ValueError, match="korta utfallet"):
        erbjudanden.validera([], {}, [IRIS], kort_utfall={"Okänd": "x"})


# -- hela kedjan: B går samma väg som A -------------------------------------------

#: Den nya formen (Sebbe 2026-12-18): ett stycke om dem och om agenten, sedan frågan.
B_SVAR = (
    "Hej,\n\nNär ni bygger åt bostadsrättsföreningarna kan det ta mycket tid från försäljningen. Vi på Snajp har en AI-agent, Iris, som tar fram nya "
    "företagskunder åt er och skriver första mejlet till dem.\n\nOm Iris kunde ta fram 40–50 "
    "bostadsrättsföreningar i veckan som behöver er, skulle det vara till nytta?"
)
B_AMNE = "Fler bostadsrättsföreningar att bygga åt"


async def _forbered(storage: MemoryStorage) -> tuple[str, str]:
    from tests.agent.test_leads_v2_wiring import _prepare_outreach

    thread_id = await _prepare_outreach(storage)
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    storage.tenants[TENANT] = {
        **(storage.tenants.get(TENANT) or {}),
        "id": TENANT,
        # Snajp själv: snajp_produkt_hos_kund (2026-11-24) gäller bara andra kunder.
        "slug": "snajp",
        "name": "Snajp",
        "company_name": "Snajp AB",
        "orgnr": "559000-0000",
        "postal_address": "Storgatan 1, 903 26 Umeå",
        "policy_url": "https://snajp.test/integritet",
    }
    await storage.set_agent_settings(
        TENANT,
        agent_type="leads",
        settings={
            "signatur": dict(SIG),
            "produkter": [{"namn": IRIS, "nytta": "hittar och kvalificerar nya företagskunder"}],
            "erbjudanden": {
                "aktiva": [{"nyckel": "pilot", "vikt": 1}],
                "villkor": {"pilot": {IRIS: "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris."}},
                "amnen": {IRIS: ["Effektivisering av prospektering"]},
                "kort_utfall": {IRIS: UTFALL_IRIS},
            },
        },
    )
    return thread_id, str(thread["prospect_id"])


async def _skriv(storage, thread_id: str, llm, struktur: str) -> dict:
    with patch("app.agent.step_runner.get_llm_client", return_value=llm):
        return await run_outreach_draft_v2(
            storage,
            TENANT,
            thread_id=thread_id,
            prospect_email="info@vindshembygg.se",
            tenant_name="Snajp",
            company_name="Vindshem Bygg AB",
            offer_summary=f"{IRIS}: hittar och kvalificerar nya företagskunder",
            context_pack="## Kontextpaket\nICP: byggbolag.",
            brief="",
            research_summary=json.dumps(
                {"vald_produkt": {"namn": IRIS, "nytta": "hittar kunder"}, "citat": ["Vi bygger åt bostadsrättsföreningar"]}
            ),
            research_evidence=("Vi bygger åt bostadsrättsföreningar",),
            is_test=True,
            struktur=struktur,
        )


@pytest.fixture
def miljo(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-not-a-real-credential-000000")
    get_settings.cache_clear()
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    yield
    get_settings.cache_clear()


B_SVAR_PILOT = (
    "Hej,\n\nNär ni bygger åt bostadsrättsföreningarna kan det ta mycket tid från försäljningen. Vi på Snajp har en AI-agent, Iris, som hittar nya "
    "företagskunder åt er. Just nu tar vi in 20 företag i en kostnadsfri pilot.\n\nOm Iris kunde ta fram "
    "40–50 bostadsrättsföreningar i veckan som behöver er, vore det intressant?"
)


def _b_llm(prospekt: str):
    """Modellens svar följer mejlets variant, som en riktig modell gör när
    blocket säger det: med erbjudandet i ungefär vart tredje B-mejl."""
    from tests.agent.test_leads_v2_wiring import _FakeLLM

    svar = B_SVAR_PILOT if utkaststruktur.med_erbjudande(TENANT, prospekt) else B_SVAR
    return _FakeLLM(
        {
            "sa:draft-outreach": {"subject": B_AMNE, "body": svar},
            "snajp:humanizer-svenska": {"final_subject": B_AMNE, "final_body": svar},
        }
    )


@pytest.fixture(params=[False, True], ids=["utan_erbjudande", "med_erbjudande"])
def variant(request, monkeypatch):
    """Båda B-varianterna i varje körning, inte bara den slumpade prospekt-id:t ger."""
    monkeypatch.setattr(utkaststruktur, "med_erbjudande", lambda *_a: request.param)
    return request.param


@pytest.mark.anyio
async def test_b_koas_med_samma_signatur_logga_och_fot_som_a(miljo, variant):
    from tests.agent.test_leads_v2_wiring import _FakeLLM

    storage_a, storage_b = MemoryStorage(), MemoryStorage()
    trad_a, _ = await _forbered(storage_a)
    trad_b, prospekt_b = await _forbered(storage_b)

    a = await _skriv(storage_a, trad_a, _FakeLLM(), "a")
    llm_b = _b_llm(prospekt_b)
    b = await _skriv(storage_b, trad_b, llm_b, "b")
    assert a["queued"] and b["queued"], (a.get("escalation_reason"), b.get("escalation_reason"))

    kropp_a = storage_a.outreach_messages[TENANT][0]["body"]
    kropp_b = storage_b.outreach_messages[TENANT][0]["body"]
    brod_a, svans_a = dela_utkast(kropp_a, SIG)
    brod_b, svans_b = dela_utkast(kropp_b, SIG)
    # Signaturen och disclaimern: byte-identiska, bara avregistreringstoken
    # är per lagring (samma mottagare, olika MemoryStorage).
    import re

    def utan_token(s: str) -> str:
        return re.sub(r"/(?:a|avregistrera)/[\w-]+", "/a/X", s)

    assert utan_token(svans_a) == utan_token(svans_b)
    assert "Sebastian Bergman" in svans_b and "Snajp AB" in svans_b and "559000-0000" in svans_b
    assert "snajp.test" in svans_b
    # Brödtexten är B: frågan sist.
    # Hälsningsfrasen före signaturen läggs på i kod, som i A.
    fraga = brod_b.rstrip().removesuffix("Vänliga hälsningar,").rstrip()
    assert fraga.endswith("?") and "Iris" in fraga
    assert brod_a != brod_b

    # Typsnitt, färg och loggan: samma HTML-rendering för båda.
    sig = normalisera(SIG)
    html_a, html_b = bygg_html(kropp_a, sig), bygg_html(kropp_b, sig)
    assert SIG["logotyp_url"] in html_b
    stil_a = re.findall(r'style="[^"]*"', html_a)
    stil_b = re.findall(r'style="[^"]*"', html_b)
    assert set(stil_b) <= set(stil_a) | set(stil_b) and stil_b, "B saknar stilsättning"
    assert sorted(set(stil_a)) == sorted(set(stil_b))


@pytest.mark.anyio
async def test_b_prompten_bar_strukturen_forebilderna_och_mottagarens_research(miljo, variant):
    storage = MemoryStorage()
    trad, prospekt = await _forbered(storage)
    llm = _b_llm(prospekt)
    resultat = await _skriv(storage, trad, llm, "b")
    assert resultat["queued"]
    utkast = [m for s, m in zip(llm.calls, llm.user_messages) if s == "sa:draft-outreach"]
    assert utkast, llm.calls
    forsta = utkast[0]
    assert "Mejlets struktur: B" in forsta
    assert utkaststruktur.FOREBILDER["leads"][0].replace("\n\n", " / ") in forsta
    assert UTFALL_IRIS in forsta
    # Anpassat till mottagaren: researchen och tilltalet följer med som i A.
    assert "bostadsrättsföreningar" in forsta and "Tilltal i det här mejlet" in forsta
    # A:s form och ingångsform står inte i B.
    assert "### Mejlets form (" not in forsta
    assert "## Ingångens form i det här mejlet\n" not in forsta
    # Erbjudandet (piloten) bara i varianten med det.
    assert ("### Villkor för erbjudandet" in forsta) is variant
    # Personaliseringen av ingången (A:s extra anrop) körs inte, och ett
    # mejl på förebildernas nivå skrivs inte om: ett utkast + en humanizer.
    assert llm.calls.count("sa:draft-outreach") == 1


@pytest.mark.anyio
async def test_a_ar_oforandrad_utan_strukturval(miljo):
    from tests.agent.test_leads_v2_wiring import _FakeLLM

    storage = MemoryStorage()
    trad, _ = await _forbered(storage)
    llm = _FakeLLM()
    await _skriv(storage, trad, llm, "a")
    forsta = next(m for s, m in zip(llm.calls, llm.user_messages) if s == "sa:draft-outreach")
    assert "Mejlets struktur: B" not in forsta and "Förebilder" not in forsta


@pytest.mark.anyio
async def test_skapa_om_utkast_behaller_strukturen(miljo):
    storage = MemoryStorage()
    trad, prospekt = await _forbered(storage)
    assert await utkaststruktur.tidigare(storage, TENANT, prospekt) == "a"
    await _skriv(storage, trad, _b_llm(prospekt), "b")
    assert await utkaststruktur.tidigare(storage, TENANT, prospekt) == "b"


@pytest.mark.anyio
async def test_b_koposten_flaggas_inte_for_sin_fraga(miljo):
    """Köningens stilkontroll prövar B mot B:s regler: annars tvingades varje
    B-mejl till granskning med "slutar med en fråga"."""
    storage = MemoryStorage()
    trad, prospekt = await _forbered(storage)
    await _skriv(storage, trad, _b_llm(prospekt), "b")
    post = storage.send_queue[TENANT][0]
    assert "slutar med en fråga" not in json.dumps(post, ensure_ascii=False, default=str)


# -- Samma knappar och funktioner för B som för A (Sebbe 2026-11-05, andra varvet) --


def test_automationens_struktur_normaliseras_och_produkten_ar_standard():
    """Sedan planen P6 är standard "produkt": produktens standardupplägg eller
    dess test. Ett sparat a eller b gäller som förut."""
    from app.leads import automation

    assert automation.normalisera(None)["struktur"] == "produkt"
    assert automation.normalisera({"struktur": "b"})["struktur"] == "b"
    assert automation.normalisera({"struktur": "a"})["struktur"] == "a"
    assert automation.normalisera({"struktur": "x"})["struktur"] == "produkt"


@pytest.mark.anyio
async def test_autopiloten_kor_i_kundens_struktur(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.jobs.store import MemoryJobStore
    from app.leads import autopilot

    storage = MemoryStorage()
    tenant = (await storage.list_tenants())[0]
    await storage.set_agent_settings(
        tenant["id"], agent_type="leads",
        settings={"automation": {"autopilot": {"pa": True, "leads_per_dag": 5}, "struktur": "b"}},
    )
    koade: list[dict] = []

    class Strom:
        async def enqueue(self, post):
            koade.append(post)

    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    app_state = SimpleNamespace(storage=storage, jobs=MemoryJobStore(), leadsstrom=Strom())
    await autopilot.svep(app_state, nu=datetime(2026, 10, 13, 7, 0, tzinfo=timezone.utc))
    assert koade and koade[0]["struktur"] == "b"


def test_automationens_api_tar_emot_strukturen():
    from app.api.schemas import AutomationRequest, OutreachDraftRequest

    assert AutomationRequest(struktur="b").struktur == "b"
    with pytest.raises(ValueError):
        AutomationRequest(struktur="c")
    bas = {"prospect_id": "x", "prospect_email": "info@x.se", "company_name": "Bolaget", "offer_summary": "o", "brief": "b"}
    assert OutreachDraftRequest(**bas).struktur is None
    assert OutreachDraftRequest(**bas, struktur="b").struktur == "b"


@pytest.mark.anyio
async def test_skapa_utkast_pa_bolaget_valjer_struktur_eller_behaller_leadets(miljo, monkeypatch):
    """Bolagssidans, registrets och Iris bolagslistas "Skapa utkast"
    (POST /leads/outreach/draft): valet följer med; utan val leadets förra."""
    from types import SimpleNamespace

    from app.api import leads as leads_api
    from app.jobs.store import MemoryJobStore

    storage = MemoryStorage()
    trad, prospekt = await _forbered(storage)
    sedda: list[str] = []

    async def _utkast(*_a, **k):
        sedda.append(k.get("struktur"))
        return {"queued": True}

    monkeypatch.setattr(leads_api, "_valj_leads_kedja", lambda: (None, _utkast))
    app_state = SimpleNamespace(storage=storage, jobs=MemoryJobStore(), leadsstrom=None)

    async def kor(struktur):
        job = await app_state.jobs.create(tenant_id=TENANT, status="queued")
        await leads_api._run_draft_job(app_state, {
            "job_id": job, "tenant_id": TENANT, "tenant_name": "Snajp", "thread_id": trad,
            "prospect_email": "info@x.se", "company_name": "X", "offer_summary": "o", "brief": "b",
            "research_summary": "", "research_evidence": [], "struktur": struktur,
        })

    await kor("b")
    # Inget tidigare utkast i spåret: inget uttryckligt val, och utkastkedjan
    # frågar produkten (upplagg.for_trad), som ger A för en kund utan produktrad.
    await kor(None)
    await _skriv(storage, trad, _b_llm(prospekt), "b")
    await kor(None)  # nu finns ett B-utkast: B behålls
    assert sedda == ["b", None, "b"]


def test_ar_b_kanner_igen_b_mejlen_som_granskningsverktyget_provar():
    assert utkaststruktur.ar_b(f"Hej,\n\n{utkaststruktur.FOREBILDER['leads'][0]}\n\nVänliga hälsningar,")
    assert not utkaststruktur.ar_b("Hej,\n\nVår agent Iris hittar kunder. Titta gärna på demon.")


@pytest.mark.anyio
async def test_flytta_och_prova_mot_iris_kor_i_automationens_struktur(monkeypatch):
    from types import SimpleNamespace

    from app.api import leads as leads_api
    from app.jobs.store import MemoryJobStore

    storage = MemoryStorage()
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"automation": {"struktur": "b"}})
    sedda: list = []

    async def _spion(*_a, **k):
        sedda.append(k.get("struktur"))
        return []

    monkeypatch.setattr(leads_api, "_lagg_prospektjobb", _spion)
    app_state = SimpleNamespace(storage=storage, jobs=MemoryJobStore(), leadsstrom=None)
    batch_id, _ = await leads_api._starta_listkorning(
        app_state, {"tenant_id": TENANT, "tenant_name": "Snajp"}, {"id": "lista-1", "titel": "L", "kalla": "lista"},
        [{"id": "p-1", "company_name": "Bolaget"}], scope="research_and_draft", is_test=True,
    )
    assert sedda == ["b"]
    k = ((await app_state.jobs.get(batch_id)) or {}).get("result", {}).get("korning") or {}
    rad = await storage.get_leads_korning(TENANT, batch_id)
    assert (rad or {}).get("korning", k).get("struktur") == "b"


# -- Volymprovet 2026-11-05 (30 B-mejl i development) --------------------------


def test_b_ingang_som_staller_krav_falls():
    krav = (
        "Hej,\n\nAtt sälja symaskiner kräver att ni kontinuerligt hittar nya kunder. "
        "Om vår agent Iris kunde ta fram 40–50 syföreningar i veckan, skulle det vara till nytta?"
    )
    bra = (
        "Hej,\n\nNi säljer symaskiner i butik och online. "
        "Om vår agent Iris kunde ta fram 40–50 syföreningar i veckan, skulle det vara till nytta?"
    )
    assert "b_kravande_ingang" in [a.kod for a in stil.kontrollera(krav, struktur="b").anmarkningar]
    assert "b_kravande_ingang" not in [a.kod for a in stil.kontrollera(bra, struktur="b").anmarkningar]
    # Bara frågan (ingen ingång) prövas inte: frågan får säga vad som helst.
    fraga = "Hej,\n\nOm Iris kunde ta fram bolag som behöver er, skulle det vara till nytta?"
    assert "b_kravande_ingang" not in [a.kod for a in stil.kontrollera(fraga, struktur="b").anmarkningar]


def test_pilotmeningen_ar_ingen_ingang_att_variera_i_b():
    pilot = "Vår agent Iris finns just nu i en kostnadsfri pilot för 20 företag i tre månader, med alla funktioner."
    ett = f"Hej,\n\n{pilot}\n\nOm Iris kunde ta fram 40–50 golfklubbar i veckan, vore det intressant för er?"
    tva = f"Hej,\n\n{pilot}\n\nOm Iris kunde ta fram 40–50 bilhandlare i veckan, vore det intressant för er?"
    assert stil.mot_andra(tva, [ett], struktur="b") == []


def test_fragan_ska_bara_en_detalj_om_dem_och_inte_bolagsnamnet():
    blocket = utkaststruktur.block(produkt=IRIS, nytta="x", utfall=UTFALL_IRIS, villkor=None, ingang=False)
    assert "konkret detalj om just dem" in blocket
    assert "Skriv inte bolagsnamnet i frågan" in blocket


@pytest.mark.parametrize(
    ("mejl", "ordagrant"),
    [
        ("Hej,\n\nOm vår agent Iris kunde ta fram 40–50 nya företagskunder i veckan, med ett färdigt första mejl "
         "till varje, skulle det vara till nytta för er?", True),
        ("Hej,\n\nOm vår agent Iris kunde ta fram 40–50 nya hotell och restauranger i veckan, med ett färdigt "
         "första mejl till varje, skulle det vara till nytta för er?", False),
    ],
)
def test_utfallet_ordagrant_ar_en_oanpassad_fraga(mejl, ordagrant):
    utfall = "40–50 nya företagskunder i veckan, med ett färdigt första mejl till varje"
    assert utkaststruktur.utfall_ordagrant(mejl, utfall) is ordagrant
    assert utkaststruktur.utfall_ordagrant(mejl, "") is False


def test_forebilderna_ar_oversatta_till_mottagaren():
    """Förebilderna visar den anpassade frågan: ingen återger Snajps utfall ordagrant."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    import snajp_malgrupp as sm

    for slag, produkt in (("leads", sm.IRIS), ("support", sm.SUPPORT)):
        for e in utkaststruktur.FOREBILDER[slag]:
            assert not utkaststruktur.utfall_ordagrant(e, sm.KORT_UTFALL[produkt]), e


def test_kedjans_grind_ber_om_oversattning_av_ordagrant_utfall():
    from app.agent.leads_research_v2 import _stilfynd

    utfall = "40–50 nya företagskunder i veckan, med ett färdigt första mejl till varje"
    ordagrant = {"subject": "Nya kunder", "body": f"Hej,\n\nOm vår agent Iris kunde ta fram {utfall}, skulle det vara till nytta för er?"}
    oversatt = {"subject": "Nya kunder", "body": "Hej,\n\nOm vår agent Iris kunde ta fram 40–50 nya hotell i veckan, med ett färdigt första mejl till varje, skulle det vara till nytta för er?"}
    def fynd(d):
        return _stilfynd(d, villkor=None, produkt=IRIS, andra=[], struktur="b", kort_utfall=utfall, amne_i_kod=True)
    assert any("ordagrant" in f for f in fynd(ordagrant))
    assert not any("ordagrant" in f for f in fynd(oversatt))
    # A berörs inte.
    assert not any("ordagrant" in f for f in _stilfynd(ordagrant, villkor=None, produkt=IRIS, andra=[], kort_utfall=utfall, amne_i_kod=True))


def test_du_i_ett_bolagsnamn_blir_inte_ni():
    """Volymprov tre: "Magazin du Nord" blev "Magazin ni Nord" (tilltala_med_ni,
    gäller A och B)."""
    from app.leads.outreach_playbook import tilltala_med_ni

    ut = tilltala_med_ni("Hej,\n\nSkulle det vara till nytta för Magazin du Nord i Umeå? Vill du veta mer? Hör av dig.")
    assert "Magazin du Nord" in ut and "Vill ni veta" in ut and "Hör av er" in ut


def test_en_anpassad_fraga_pa_37_ord_ar_inte_for_lang_i_b():
    fraga = (
        "Hej,\n\nOm vår agent Iris kunde ta fram 40–50 nya byggföretag i veckan i Umeå som behöver era "
        "tjänster inom bygg och betong, med ett färdigt första mejl till varje, skulle det vara till nytta för er?"
    )
    assert "lang_mening" not in [a.kod for a in stil.kontrollera(fraga, struktur="b").anmarkningar]


@pytest.mark.parametrize(
    ("mejl", "vantat"),
    [
        ("Om Iris kunde ta fram 40–50 nya byggprojekt i Umeå i veckan, skulle det vara till nytta?", "byggprojekt"),
        ("Om Iris kunde ta fram 40–50 nya konsultuppdrag i veckan, skulle det vara till nytta?", "konsultuppdrag"),
        ("Om Iris kunde ta fram 40–50 nya kunder som söker hudvård, skulle det vara till nytta?", "kunder"),
        ("Om Iris kunde ta fram 40–50 nya byggföretag i Umeå, skulle det vara till nytta?", None),
        ("Om Iris kunde ta fram 40–50 nya företagskunder i veckan, skulle det vara till nytta?", None),
    ],
)
def test_iris_fragan_lovar_bara_foretag(mejl, vantat):
    assert utkaststruktur.fel_sak_i_fragan(mejl, IRIS) == vantat
    assert utkaststruktur.fel_sak_i_fragan(mejl, SUPPORT) is None


def test_forebilderna_lovar_bara_foretag():
    for e in utkaststruktur.FOREBILDER["leads"]:
        assert utkaststruktur.fel_sak_i_fragan(e, IRIS) is None, e


@pytest.mark.anyio
async def test_b_med_amnesrad_i_gemener_gar_till_granskning_med_skal(miljo):
    """Development 2026-12-18: "service på portar och dörrar" köades utan skäl
    när B valts uttryckligen, för köningens ämneskontroll hoppade över varje
    utkast med ett upplägg. Bara kundens egna upplägg undantas."""
    from tests.agent.test_leads_v2_wiring import _FakeLLM

    storage = MemoryStorage()
    trad, prospekt = await _forbered(storage)
    amne = "fler bostadsrättsföreningar att bygga åt"
    svar = B_SVAR_PILOT if utkaststruktur.med_erbjudande(TENANT, prospekt) else B_SVAR
    llm = _FakeLLM({
        "sa:draft-outreach": {"subject": amne, "body": svar},
        "snajp:humanizer-svenska": {"final_subject": amne, "final_body": svar},
    })
    await _skriv(storage, trad, llm, "b")
    post = storage.send_queue[TENANT][0]
    assert post["status"] == "awaiting_review"
    assert "gemen först" in json.dumps(post, ensure_ascii=False, default=str)
