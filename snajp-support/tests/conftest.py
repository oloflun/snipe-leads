"""Testsviten ska vara HERMETISK.

Innan riktiga nycklar fanns i snajp-support/.env passerade sviten av ren tur:
`is_simulation()` var sann, så inget test kunde råka nå ett riktigt API. Så
fort DEEPSEEK_API_KEY sattes började 17 tester göra skarpa nätverksanrop och
falla — testresultatet berodde alltså på om utvecklaren råkade ha nycklar.

Här tvingas simuleringsläge för ALLA tester. Ett test som medvetet vill köra
mot en riktig nyckel får sätta den själv (se t.ex.
tests/agent/test_support_agent_wiring.py, som sätter en fejkad nyckel och
mockar LLM-klienten — den gör fortfarande inga nätverksanrop).
"""

import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def _force_simulation_mode(monkeypatch):
    # Tomma värden override:ar .env-filen (env-variabler har högre prioritet
    # i pydantic-settings). Det gör is_simulation() sann och håller varje
    # oavsiktlig live-väg stängd.
    #
    # DATABASE_URL hörde inte till listan från början, och exakt det som
    # docstringen varnar för hände igen: så fort den sattes i .env körde hela
    # sviten mot den RIKTIGA databasen. Testerna skapade skräptenants i
    # produktion, skrev över en befintlig tenants namn (create_tenant gör
    # `on conflict (slug) do update set name`) och tog 6,5 minuter i stället
    # för 5 sekunder. Utan den här raden är sviten inte hermetisk — den är
    # destruktiv.
    for name in (
        "DEEPSEEK_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "EMBEDDING_API_KEY",
        "SCRAPEGRAPHAI_API_KEY",
        "DATABASE_URL",
        "REDIS_URL",
        # IMAP hörde inte till listan, och samma sak hände en tredje gång: med
        # riktiga värden i .env öppnade ett test av /api/inbox/sync en SKARP
        # IMAP-anslutning mot en riktig brevlåda. Loggen visade
        # "[AUTHENTICATIONFAILED] Invalid credentials" — alltså ett verkligt
        # inloggningsförsök mot en extern server, från en testsvit som ska vara
        # hermetisk. Ett test som vill pröva IMAP sätter värdena själv.
        "IMAP_HOST",
        "IMAP_USER",
        "IMAP_PASSWORD",
        # Discovery-federationens källor (JobTech, nyhets-RSS) gör riktiga
        # HTTP-anrop. Tom sträng = standardkallor() returnerar inga källor
        # alls (osatt = alla) — ett test som vill pröva federationen mockar
        # källorna eller sätter variabeln själv, se
        # tests/leads/test_sources_federation.py. Fjärde gången samma läxa.
        "LEADS_KALLOR",
        # Platshållarkontrollen i discovery (leads/platshallare.py) hämtar
        # varje träffs startsida. Tom sträng = avstängd; test_platshallare.py
        # sätter den själv och mockar hämtningen. Femte gången.
        "LEADS_PLATSHALLARKONTROLL",
        # Iris-profilen (2026-09-30): webbsignalerna hämtar varje kandidats
        # startsida, och Jev anropar TypeSafe. Sjätte gången — båda av här.
        "LEADS_WEBBSIGNAL",
        # Registerkällan (merinfo via ScrapeGraphAI, 2026-10-01): sjunde gången.
        "LEADS_MERINFO",
        # Registrets hämtare (allabolag eller merinfo, 2026-10-15). Tom =
        # följer LEADS_MERINFO; ett test som vill pröva allabolag sätter den.
        "LEADS_REGISTER",
        # Gratis-först-hämtningen (app/leads/sidhamtning.py, 2026-10-05) gör
        # en riktig httpx-förfrågan före ScrapeGraph. Tom = ScrapeGraph först
        # som förut, med direkthämtningen som reserv. Åttonde gången.
        "LEADS_DIREKTHAMTNING",
        # Webbrevisionen (app/leads/webbrevision.py) anropar PageSpeed och
        # bildmodellen för varje researchad sajt. Tom = av. Nionde gången.
        "LEADS_WEBBREVISION",
        # Webbpoolen (app/leads/webbpool.py, 2026-10-08) bedömer varje
        # körnings sajter efter körningen. Tom = av. Elfte gången.
        "WEBBPOOL",
        # Efterkontrollen (app/leads/efterkontroll.py, P8 2026-12-04) gissar
        # domäner, söker och läser sajter med JavaScript för ring- och ej
        # kvalificerade bolag. Tom = av; dess tester sätter "1" och ett
        # påhittat nät.
        "LEADS_EFTERKONTROLL",
        # Händelser per bolag (app/leads/sources/handelser.py, P9): platsannonser,
        # pressflöden och en grundad sökning per prospekt. Tom = av.
        "LEADS_HANDELSER",
        # Nyhetssökningen i händelserna (granskningen M2): av tills den mätts.
        "LEADS_HANDELSER_NYHETSSOK",
        # Apify (sources/apify.py, P9): nyckeln tom, så att brytaren aldrig når
        # nätet ens om en kund i en fixture har den på.
        "APIFY_API_TOKEN",
        "TYPESAFE_API_KEY",
        "IRIS_JEV",
        # Vertex-kontot: med JSON-nyckeln i .env tar bolagssökningen
        # (discovery._gemini_med_sokning) Vertex-grenen även när GEMINI_API_KEY
        # är tom, och ett omockat test hade gjort ett riktigt sökanrop. Tionde
        # gången.
        "GOOGLE_SERVICE_ACCOUNT_JSON",
        # Kalenderkopplingen (planen 2026-12-04, del F): med klienterna i .env
        # hade ett test kunnat nå Microsoft eller Google. Testerna använder den
        # påhittade leverantören (KALENDER_PAHITTAD sätts av dem själva).
        "KALENDER_MICROSOFT_KLIENT_ID",
        "KALENDER_MICROSOFT_KLIENTHEMLIGHET",
        "KALENDER_GOOGLE_KLIENT_ID",
        "KALENDER_GOOGLE_KLIENTHEMLIGHET",
        "KALENDER_PAHITTAD",
        # Inkorgens inloggning hos Google och Microsoft (inkorg_oauth): samma
        # skäl. Testerna sätter påhittade klienter själva.
        "INKORG_GOOGLE_KLIENT_ID",
        "INKORG_GOOGLE_KLIENTHEMLIGHET",
        "INKORG_MICROSOFT_KLIENT_ID",
        "INKORG_MICROSOFT_KLIENTHEMLIGHET",
        # Svarsmottagningen (P2): brevlådans uppgifter i .env hade kunnat nå en
        # riktig brevlåda. Testerna om mottagningen sätter påhittade värden.
        "SNAJP_SVARSDOMAN",
        "SNAJP_SVAR_IMAP_HOST",
        "SNAJP_SVAR_IMAP_USER",
        "SNAJP_SVAR_IMAP_PASSWORD",
    ):
        monkeypatch.setenv(name, "")
    _kunden_har_en_avsandare(monkeypatch)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


#: Testsvitens avsändardomän. Påhittad: den riktiga läses ur miljön och står
#: aldrig i koden (INV-AVS-001).
TESTDOMAN = "utskick.test"


def _kunden_har_en_avsandare(monkeypatch) -> None:
    """Sedan P2 (2026-12-05) går inget kundutskick utan gjort mejlval och en
    avsändare. Hundratals tester handlar om annat (spärrar, takt, möten) och
    sätter upp en kund utan att tänka på mejlvägen. De får här det en kund i
    produktion har efter valet: en avsändardomän i miljön, ett gjort mejlval
    (Snajp-adress) och en adress dit svaren går.

    Regeln själv prövas inte genom den här genvägen. Ett test som handlar om
    mejlvalet sätter `mejlval` på kunden uttryckligen (också `None`), och ett
    test som handlar om avsändardomänen sätter eller tömmer miljövariabeln:
    båda går före det som står här."""
    from app.leads import avsandare
    from app.storage.memory import MemoryStorage

    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", TESTDOMAN)
    monkeypatch.setenv("SNAJP_ADRESS_DAGSTAK", "100000")
    riktig_kund = MemoryStorage.get_tenant
    riktig_snajpadress = avsandare.sakra_snajp_adress

    async def kund_med_val(self, tenant_id):
        kund = await riktig_kund(self, tenant_id)
        ra = self.tenants.get(tenant_id)
        if ra is None:
            # Minnet släpper igenom en kund utan rad (Postgres gör det inte:
            # främmande nyckel). Mejlvalet läses då som gjort, för annars
            # stoppas varje test som aldrig skapade kundraden.
            return kund
        if "mejlval" not in ra:
            kund["mejlval"] = "snajp_adress"
        return kund

    async def snajpadress_med_svarsvag(storage, tenant_id, *, tenant=None):
        """Snajp-adressen kräver en svarsväg. Kunder som fått valet av
        genvägen ovan får också adressen dit svaren går."""
        rad = await riktig_snajpadress(storage, tenant_id, tenant=tenant)
        ra = getattr(storage, "tenants", {}).get(tenant_id)
        if rad and not rad.get("vidare_till") and (ra is None or "mejlval" not in ra):
            rad = await storage.andra_avsandare(tenant_id, rad["id"], {"vidare_till": f"svar@{TESTDOMAN}"})
        return rad

    riktig_kundrad = avsandare._kund

    async def kundrad(storage, tenant_id):
        kund = await riktig_kundrad(storage, tenant_id)
        if not kund and isinstance(storage, MemoryStorage) and tenant_id not in storage.tenants:
            return {"id": tenant_id, "slug": None, "mejlval": "snajp_adress"}
        return kund

    monkeypatch.setattr(avsandare, "_kund", kundrad)
    monkeypatch.setattr(MemoryStorage, "get_tenant", kund_med_val)
    monkeypatch.setattr(avsandare, "sakra_snajp_adress", snajpadress_med_svarsvag)


@pytest.fixture(autouse=True)
def _scrapegraph_kredit_noll():
    """Kreditpausen i sidhamtning (2026-10-15) gäller hela processen: ett test
    som simulerar "Insufficient credits" får inte pausa nästa tests anrop."""
    from app.leads import sidhamtning

    sidhamtning._KREDIT_SLUT_TILL[0] = 0.0
    yield
    sidhamtning._KREDIT_SLUT_TILL[0] = 0.0


@pytest.fixture(autouse=True)
def _efterkontrollen_nollstalld():
    """Efterkontrollens sökpaus, dygnsbudget och dagliga spärr gäller hela
    processen (app/leads/efterkontroll.py): ett test får inte ärva ett annat
    tests stängda sökning eller förbrukade dygn."""
    from app.leads import efterkontroll

    def nolla() -> None:
        efterkontroll._SOK_STANGD_TILL[0] = 0.0
        efterkontroll._SENAST_DAG[0] = None
        efterkontroll._DYGNETS_BUDGET.clear()
        efterkontroll._KORNINGARS_BUDGET.clear()
        efterkontroll._DAGLIGT[0] = None

    nolla()
    yield
    nolla()


@pytest.fixture(autouse=True)
def _dubbelstartsvakten_nollstalld():
    """Vakten mot dubbla starter (app/api/dubbelstart.py) minns en likadan
    beställning i en halv minut, per process. Två tester som startar samma
    körning hade annars fått varandras svar."""
    from app.api import dubbelstart
    from app.jobs import bakgrund

    dubbelstart.nollstall()
    bakgrund.nollstall()
    yield
    dubbelstart.nollstall()
    bakgrund.nollstall()


@pytest.fixture(autouse=True)
def _hermetisk_irisprofil(monkeypatch):
    """Profilkompileringen (app/leads/profil.py) anropar LLM:en direkt, och
    tester som sätter en fejkad nyckel för att nå live-vägen hade annars gjort
    ett skarpt anrop. Ett test som vill pröva kompileringen patchar
    `_anropa_modell` själv — den patchen läggs efter den här och vinner."""

    async def _ingen_modell(*_a, **_k):
        raise RuntimeError("Ingen LLM i testsviten")

    monkeypatch.setattr("app.leads.profil._anropa_modell", _ingen_modell)


@pytest.fixture(autouse=True)
def _ingen_riktig_dns(monkeypatch):
    """Hämtvakten och nätvakten slår upp värdnamn innan de släpper en
    förfrågan (app/leads/hamtvakt.py, app/integrationer/natvakt.py). Testsviten
    ska inte bero på DNS: varje namn svarar här med en publik adress. Tester
    som prövar själva spärren sätter en egen uppslagning ovanpå."""
    from app.integrationer import natvakt

    async def _publik(vard: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    monkeypatch.setattr(natvakt, "upplos", _publik)
