"""Pydantic-scheman för API:t."""

from typing import Annotated, Literal

from datetime import date, datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Attachment(BaseModel):
    data_url: str = Field(..., description="Bild som data-URL (data:image/...;base64,...)")


#: Hjälpens lägesbild (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J1).
#: Samma listor som lib/snajp/hjalplage.ts; tests/test_hjalp_lage.py fäller när de
#: glider isär. Bara värden ur listorna och sant eller falskt: inget namn, ingen
#: adress, inget id. Raderna agenten läser byggs ur fasta tabeller i
#: app/tenants/snajp_hjalp.py (lageblock).
LAGE_SIDVAL: dict[str, tuple[str, ...]] = {
    "flik": (
        "profil", "saljer", "automation", "overlamning", "utskick", "onskemal", "regler", "artiklar", "forslag",
        "oversikt", "personer", "affarer", "moten", "mejl", "historik", "filer", "kalla", "leads", "bortvalda",
        "agentprofil", "uppgifter", "underlag", "flytt", "korningar", "handelser", "testkorningar", "kostnad",
    ),
    "vy": (
        "kampanjer", "erbjudanden", "alla", "inkommande", "att_gora", "listor", "saljlista", "kunder", "vantar",
        "nasta", "skickade", "granska", "snart", "skickat", "historik", "domar", "oversikt", "leads", "bortvalda",
    ),
    "steg": ("alla", "utkast", "svarat", "mote", "aterkom", "ej_intresserad", "kontakta_inte"),
    "lager": ("alla", "support", "leads"),
    "lista": ("aterkoppling", "ring"),
    "niva": ("error", "warning", "info"),
    "urval": ("alla", "granska", "klara"),
}
LAGE_PANELER: tuple[str, ...] = (
    "lead", "bolag", "person", "affar", "uppgift", "trad", "mejl", "utkast", "korning", "samtal", "arende",
    "kampanj", "erbjudande", "artikel", "forslag", "kanal", "integration", "webhook", "kvitto", "kund", "felrapport",
)
LAGE_PRODUKTER: tuple[str, ...] = ("leads", "support", "bookkeeping")
#: lib/addons.ts: addonKeys.
LAGE_TILLAGG: tuple[str, ...] = (
    "inbox", "vision", "kb_autoingest", "multilang", "own_domain", "reports", "leadlists", "crm", "webblank",
)
LAGE_ROLLER: tuple[str, ...] = ("agare", "medlem", "lasare", "plattformsadmin")
LAGE_VYER: tuple[str, ...] = ("kund", "demo", "besok")
LAGE_SPRAK: tuple[str, ...] = ("sv", "en")


class HjalpSidval(BaseModel):
    """Det som är valt på sidan: en parameter, ett värde ur listan. Okända fält förbjudna."""

    model_config = {"extra": "forbid"}

    flik: Literal[LAGE_SIDVAL["flik"]] | None = None  # type: ignore[valid-type]
    vy: Literal[LAGE_SIDVAL["vy"]] | None = None  # type: ignore[valid-type]
    steg: Literal[LAGE_SIDVAL["steg"]] | None = None  # type: ignore[valid-type]
    lager: Literal[LAGE_SIDVAL["lager"]] | None = None  # type: ignore[valid-type]
    lista: Literal[LAGE_SIDVAL["lista"]] | None = None  # type: ignore[valid-type]
    niva: Literal[LAGE_SIDVAL["niva"]] | None = None  # type: ignore[valid-type]
    urval: Literal[LAGE_SIDVAL["urval"]] | None = None  # type: ignore[valid-type]


class HjalpLage(BaseModel):
    """Hjälpens lägesbild, byggd av Next-servern ur sessionen (lib/snajp/hjalp.ts: hjalpLage).

    Bara uppräkningar och sant eller falskt, och okända fält förbjudna: ett fält
    som någon lägger till i Next utan att lägga det här fäller modellen i stället
    för att tyst nå agenten. Längdtaken håller listorna till det listorna rymmer."""

    model_config = {"extra": "forbid"}

    produkter: list[Literal[LAGE_PRODUKTER]] = Field(default_factory=list, max_length=len(LAGE_PRODUKTER))  # type: ignore[valid-type]
    tillagg: list[Literal[LAGE_TILLAGG]] = Field(default_factory=list, max_length=len(LAGE_TILLAGG))  # type: ignore[valid-type]
    roll: Literal[LAGE_ROLLER] = "medlem"  # type: ignore[valid-type]
    testkonto: bool = False
    vy: Literal[LAGE_VYER] = "kund"  # type: ignore[valid-type]
    sprak: Literal[LAGE_SPRAK] = "sv"  # type: ignore[valid-type]
    sidan: HjalpSidval = Field(default_factory=HjalpSidval)
    paneler: list[Literal[LAGE_PANELER]] = Field(default_factory=list, max_length=len(LAGE_PANELER))  # type: ignore[valid-type]


def _lage_eller_inget(varde: object, handler) -> HjalpLage | None:
    """En lägesbild som inte håller blir ingen lägesbild, aldrig ett 422.

    Fältet är frivilligt, och frågan eller felrapporten ska gå fram också när
    Next skickar något modellen inte känner (en ny flik före backenden). Då
    vet agenten mindre, men ingenting ur ett okänt fält når den."""
    from pydantic import ValidationError

    if varde is None:
        return None
    try:
        return handler(varde)
    except ValidationError:
        return None


class ChatRequest(BaseModel):
    #: Ett nytt fält här ska klassas i lib/snajp/anonymChatt.ts: får en besökare
    #: i den publika chatten sätta det, eller tar den anonyma vägen bort det?
    #: tests/invariants/test_inv_sec_010.py fäller ett fält som ingen har klassat.
    message: str = Field(..., min_length=1, max_length=8000)
    # Längdtaken nedan kom 2026-12-01: fälten går vidare till agentens kontext,
    # och utan tak kunde den anonyma chatten fylla dem med vad som helst.
    subject: str = Field(default="", max_length=500)
    channel: str = Field(default="web", max_length=40)
    customer_email: str | None = Field(default=None, max_length=320)
    customer_name: str | None = Field(default=None, max_length=200)
    attachments: list[Attachment] = []
    #: Klientens eget id för JUST DET HÄR meddelandet (ett UUID per skickat
    #: meddelande, samma vid omförsök). Samma id från samma chattsession ger
    #: samma jobb tillbaka i stället för ett nytt: ett omförsök efter ett
    #: nätverksfel får därmed aldrig agenten att svara två gånger eller skapa
    #: två ärenden. Frivilligt; utan det är varje anrop ett nytt jobb, som förut.
    klient_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,64}$")
    #: Fas 2.5 (snipe-vxq): supportkörningar kunde inte märkas som test alls —
    #: adminytans Testkörningar-flik LOVADE märkningen i sin egen beskrivning
    #: medan fältet saknades här, så varje admintest räknades som kundvolym.
    #: Samma fält och samma innebörd som LeadsBatchRequest.is_test.
    #: Sätts bara av inloggade vägar (testchatten, admins kundbesök). Den publika
    #: chat-routen i Next tar bort fältet (lib/snajp/anonymChatt.ts, 2026-12-01):
    #: en testmärkt körning räknas inte som kundvolym och får kundens rättningar
    #: i prompten, och det ska en besökare inte kunna välja.
    is_test: bool = False
    #: 2026-10-05: arbetsytans hjälpchatt får ett sifferblock med tenantens
    #: egna nyckeltal (app/agent/arbetsyta_siffror.py). Flaggan sätts BARA av
    #: den autentiserade testchatt-routen i Next och STRIPPAS av den publika
    #: chat-routen — en slutkund ska aldrig kunna fråga ut företagets siffror.
    arbetsyta: bool = False
    #: 2026-11-30: sidan kunden står på när hen frågar i Hjälp och fel
    #: (docs/PLAN-HJALPRUTAN-2026-11-25.md del 2). Bara hjälpens egen kund
    #: läser den (app/tenants/snajp_hjalp.py: `plats`), och bara för att slå
    #: upp gränssnittet och sidans namn i en fast tabell. Sökvägen själv når
    #: aldrig prompten.
    sida: str = ""
    #: 2026-12-04: hjälpens lägesbild (HjalpLage ovan, planen del J1). Sätts bara
    #: av hjälpens egen väg i Next, och den anonyma vägen tar bort den
    #: (lib/snajp/anonymChatt.ts). Bara hjälpens kund läser den
    #: (app/tenants/snajp_hjalp.py: lageblock).
    lage: HjalpLage | None = None

    #: 2026-12-04: kundens signerade tal (app/hjalp_lagesbild.py, planen del K). Hämtas av
    #: rutan på kundens egen väg och lämnas orört vidare av hjälpens väg. Prövas först i
    #: agenten (signatur, ålder, användare); här bara att det är ett objekt av rimlig
    #: storlek, eftersom signaturen gäller exakt det som skickades. Den anonyma vägen tar
    #: bort fältet (lib/snajp/anonymChatt.ts).
    lagesbild: dict | None = None

    @field_validator("lage", mode="wrap")
    @classmethod
    def _lagesbilden_faller_aldrig_chatten(cls, varde: object, handler) -> HjalpLage | None:
        return _lage_eller_inget(varde, handler)

    @field_validator("lagesbild", mode="before")
    @classmethod
    def _talen_faller_aldrig_chatten(cls, varde: object) -> dict | None:
        """Ett kuvert som inte är ett objekt eller är för stort blir inget, aldrig ett 422."""
        import json

        from ..hjalp_lagesbild import KUVERT_MAX_TECKEN

        if not isinstance(varde, dict):
            return None
        try:
            return varde if len(json.dumps(varde, ensure_ascii=False)) <= KUVERT_MAX_TECKEN else None
        except (TypeError, ValueError):
            return None

    @field_validator("sida", mode="before")
    @classmethod
    def _sidan_faller_aldrig_chatten(cls, varde: object) -> str:
        """Något annat än en kort sträng blir ingen sida, inte ett 422.

        Fältet är frivilligt och läses av en enda kund. En klient som skickar
        skräp där ska få sitt svar ändå, som före fältet fanns. Taket är
        Next-serverns (`renSida`, 300 tecken)."""
        return varde if isinstance(varde, str) and len(varde) <= 300 else ""


class TriageEmail(BaseModel):
    sender: str = Field(..., alias="from")
    subject: str = ""
    body: str = Field(..., min_length=1, max_length=8000)

    model_config = {"populate_by_name": True}


class TriageRequest(BaseModel):
    emails: list[TriageEmail] = Field(..., min_length=1, max_length=20)


class CreateKeyRequest(BaseModel):
    tenant_name: str = Field(..., min_length=2, max_length=80)
    slug: str | None = Field(default=None, min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    #: Avtalsgrinden för en NY tenant. Utelämnad = databasens standard (true
    #: sedan migration 118, INV-AVTAL-001). false bara för test-, demo- och
    #: interna tenants vars data inte är en kunds personuppgifter. Påverkar
    #: aldrig en tenant som redan finns.
    kraver_avtal: bool | None = None
    #: Nordlys Handels exempelbas i en testarbetsyta (`testkund-*`). Bara när
    #: anroparen ber om det: en kund med egen webbplats får sin bas ur
    #: skanningen, inte ett annat bolags artiklar (kunddemon 2026-11-24).
    exempel_kb: bool = False


class KbArticle(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    content: str = Field(..., min_length=10, max_length=8000)
    category: str = "ovrigt"
    #: Migration 117: var artikeln kommer ifrån (webbskanningens `source_url`
    #: tappades förut vid sparandet) och hur länge den gäller. Efter
    #: `giltig_till` lämnar sökningen inte längre ut artikeln till agenten,
    #: men portalens lista visar den så att kunden kan byta ut den.
    source_url: str | None = Field(default=None, max_length=2048)
    giltig_till: date | None = None
    #: Säljfakta (migration 191, P7): vilket av de sex slagen artikeln är och
    #: vilken av kundens produkter den gäller (utelämnad = hela företaget).
    #: Bara för kategorin "salj". Det är "Skriv själv" i luckorna.
    slag: str | None = Field(default=None, max_length=20)
    produkt: str | None = Field(default=None, max_length=80)

    @field_validator("slag")
    @classmethod
    def _kant_slag(cls, varde: str | None) -> str | None:
        from ..config import SALJSLAG

        varde = (varde or "").strip() or None
        if varde is not None and varde not in SALJSLAG:
            raise ValueError("okänt slag för ett säljfaktum")
        return varde

    @field_validator("produkt")
    @classmethod
    def _ren_produkt(cls, varde: str | None) -> str | None:
        return " ".join((varde or "").split()) or None

    @model_validator(mode="after")
    def _slag_bara_for_salj(self) -> "KbArticle":
        from ..config import KB_SALJ

        if (self.slag or self.produkt) and self.category != KB_SALJ:
            raise ValueError("slag och produkt gäller bara artiklar i kategorin salj")
        return self

    @field_validator("category")
    @classmethod
    def _kand_kategori(cls, varde: str) -> str:
        # Databasen har ett CHECK-villkor på kategorin
        # (ss_knowledge_base_category_check). Utan kontrollen här blev en okänd
        # kategori ett serverfel i stället för ett besked till anroparen, och
        # minneslagret i testerna släppte igenom den (funnet 2026-11-25, när
        # databastesterna kördes mot en riktig Postgres).
        from ..config import KB_CATEGORIES

        varde = (varde or "").strip() or "ovrigt"
        if varde not in KB_CATEGORIES:
            raise ValueError("okänd kategori för kunskapsbasen")
        return varde

    @field_validator("source_url")
    @classmethod
    def _bara_http(cls, varde: str | None) -> str | None:
        if varde is None:
            return None
        varde = varde.strip()
        if not varde:
            return None
        delar = urlparse(varde)
        if delar.scheme.lower() not in ("http", "https") or not delar.netloc or any(
            tecken.isspace() for tecken in varde
        ):
            raise ValueError("source_url måste vara en http- eller https-adress")
        return varde


class ContextDocRequest(BaseModel):
    """Leads Fas A (Del F): produktmarknadsföring, kundresearch, uppladdat
    material, eller retentionsplaybook. `content` är redan extraherad text —
    fil-till-text-parsning (PDF/DOCX) sker inte här, se app/api/leads.py."""

    kind: str = Field(..., pattern=r"^(product_marketing|customer_research|upload|retention_playbook)$")
    content: str = Field(..., min_length=1, max_length=50000)
    source: str = ""


class OnboardingChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)


class ProspectRequest(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    contact_name: str | None = None
    contact_email: str | None = None


class ProduktRequest(BaseModel):
    """En av kundens produkter. Kundskriven text: hamnar i användarposition."""

    model_config = {"extra": "forbid"}

    namn: str = Field(min_length=1, max_length=80)
    nytta: str = Field(default="", max_length=400)


class SegmentRequest(BaseModel):
    """Ett målsegment: ett sökbart branschord och varför det passar."""

    model_config = {"extra": "forbid"}

    bransch: str = Field(min_length=1, max_length=80)
    varfor: str = Field(default="", max_length=240)


class LeadsConfigRequest(BaseModel):
    """Båda fälten är valfria: UI:t har två separata formulär, och en PUT från
    det ena får inte nolla det andra."""

    # `auto_send` finns med i mönstret men släpps inte igenom av routen utan
    # att kan_aktivera_auto_send() godkänt. Att avvisa den redan här hade gett
    # ett pydantic-fel utan förklaring; kunden ska få veta VAD som saknas.
    autonomy: str | None = Field(
        default=None, pattern=r"^(draft|first_contact|meeting|auto_send)$"
    )
    icp: dict | None = None
    eskalering: "EskaleringRequest | None" = None
    automation: "AutomationRequest | None" = None
    crm_synk: "CrmSynkRequest | None" = None
    signatur: "SignaturRequest | None" = None
    #: Kundens produkter: Iris väljer EN per bolag (leads_research_v2).
    produkter: "list[ProduktRequest] | None" = Field(default=None, max_length=8)
    #: Rangordnade målsegment, bäst först (leads/profil.py).
    segment: "list[SegmentRequest] | None" = Field(default=None, max_length=6)
    #: True bara när kunden själv säljer till offentlig sektor eller skolor.
    offentlig_sektor: bool | None = None
    #: False när bolag utan webbplats duger (leads/profil.kundval, Sebbe 2026-10-30).
    webbplats_kravs: bool | None = None
    #: Behovskravet som avgör produktmatchningen (kp); "" tar bort det.
    behov: str | None = Field(default=None, max_length=240)
    #: Målgruppsgrinden (leads/malgruppsgrind.py, Sebbe 2026-12-15): {aktiv,
    #: anstallda_max, koncern_max_bolag, utlandsk_moder}. {"aktiv": false} stänger av.
    malgruppsgrind: "MalgruppsgrindRequest | None" = None
    #: Signaler ur bokslut och registerhändelser i researchen (leads/nyckeltal.py).
    nyckeltalssignaler: bool | None = None
    #: Mötesinställningarna (planen 2026-12-04, del E): tidszon, längd,
    #: mötestider och förvald form. Normaliseras i app/leads/moten.py.
    moten: "MotesInstallningarRequest | None" = None
    #: Tonen i Iris svar och uppföljningar (app/leads/svarston.py).
    svarston: "SvarstonRequest | None" = None


class MalgruppsgrindRequest(BaseModel):
    model_config = {"extra": "forbid"}

    aktiv: bool
    anstallda_max: int | None = Field(default=None, ge=1, le=100000)
    koncern_max_bolag: int | None = Field(default=None, ge=1, le=10000)
    utlandsk_moder: bool | None = None


class SvarstonRequest(BaseModel):
    """Fältvis: ett val i taget, resten står kvar."""

    model_config = {"extra": "forbid"}

    ton: Literal["avslappnad", "neutral", "formell"] | None = None
    tilltal: Literal["spegla", "du", "ni"] | None = None
    avslutning: Literal["halsningar", "mvh", "vanliga_halsningar"] | None = None


class MotesInstallningarRequest(BaseModel):
    model_config = {"extra": "forbid"}

    tidszon: str | None = Field(default=None, max_length=64)
    langd_minuter: int | None = Field(default=None, ge=15, le=90)
    dagar: list[int] | None = Field(default=None, max_length=7)
    fran: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    till: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    form: str | None = Field(default=None, pattern=r"^(teams|meet|telefon|besok|lank)$")
    #: Den som håller mötena (del F). Tom sträng = arbetsytans ägare.
    vard_user_id: str | None = Field(
        default=None, pattern=r"^$|^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    )


class ErbjudandeArmRequest(BaseModel):
    model_config = {"extra": "forbid"}

    nyckel: str = Field(max_length=40)
    vikt: int = Field(default=1, ge=0, le=10)


class EgetErbjudandeRequest(BaseModel):
    model_config = {"extra": "forbid"}

    namn: str = Field(min_length=1, max_length=60)
    form: Literal["rak", "fraga"] = "rak"


class ErbjudandenRequest(BaseModel):
    """PUT /api/leads/erbjudanden (app/leads/erbjudanden.py). Båda fälten
    valfria: ett utelämnat fält behåller det sparade. Nycklarna och kravet på
    villkor för ett aktivt erbjudande prövas mot katalogen i routen."""

    model_config = {"extra": "forbid"}

    aktiva: list[ErbjudandeArmRequest] | None = Field(default=None, max_length=10)
    #: Per erbjudande: en text för alla produkter, eller {produktnamn: text}.
    villkor: dict[str, str | dict[str, str]] | None = None
    #: Kundens egna erbjudanden (2026-10-25): {nyckel: {namn, form}}.
    egna: dict[str, EgetErbjudandeRequest] | None = Field(default=None, max_length=10)
    #: Ämnesrader per produkt (2026-10-29): {produktnamn: [rad, …]}. Koden
    #: väljer en per mejl; utan lista skriver modellen ämnesraden.
    amnen: dict[str, list[str]] | None = Field(default=None, max_length=8)
    #: Struktur B:s korta utfall per produkt (2026-11-05): {produktnamn: text}.
    #: Frågan i B bygger på det; utan text på produktens nytta.
    kort_utfall: dict[str, str] | None = Field(default=None, max_length=8)
    #: Demolänken i varje utkast (2026-11-15, app/leads/demolank.py): en URL
    #: för alla produkter eller {produktnamn: URL}; "" tar bort den.
    demo: str | dict[str, str] | None = None
    #: Länken till kundens egen webbplats (2026-12-03, tillägget webblank,
    #: app/leads/webblank.py): samma form som demo. Kräver tillägget.
    webbplats: str | dict[str, str] | None = None

    @model_validator(mode="after")
    def _villkorslangd(self) -> "ErbjudandenRequest":
        from ..leads.erbjudanden import VILLKOR_MAX

        for nyckel, varde in (self.villkor or {}).items():
            texter = varde.values() if isinstance(varde, dict) else [varde]
            if any(len(text) > VILLKOR_MAX for text in texter):
                raise ValueError(f"Villkoren för {nyckel} är längre än {VILLKOR_MAX} tecken.")
        from ..leads.erbjudanden import AMNE_MAX, AMNEN_MAX

        for produkt, rader in (self.amnen or {}).items():
            if len(rader) > AMNEN_MAX or any(len(r) > AMNE_MAX for r in rader):
                raise ValueError(f"Högst {AMNEN_MAX} ämnesrader om högst {AMNE_MAX} tecken för {produkt}.")
        from ..leads.erbjudanden import KORT_UTFALL_MAX

        for produkt, text in (self.kort_utfall or {}).items():
            if len(text) > KORT_UTFALL_MAX:
                raise ValueError(f"Det korta utfallet för {produkt} är längre än {KORT_UTFALL_MAX} tecken.")
        return self


class SignaturRequest(BaseModel):
    """Mejlsignaturen i Iris utgående leads-mejl (app/leads/signatur.py).

    `extra: forbid` av samma skäl som ICP-valideringen: ett okänt fält som
    smyger in i settings-json ska avvisas här, inte sparas och tolkas senare.
    Normaliseringen (strippning, radsanering, https-kravet på logotypen) bor
    i signatur.normalisera — EN plats, inte en pydantic-kopia som driver isär.
    """

    model_config = {"extra": "forbid"}

    aktiv: bool = True
    namn: str = Field(..., min_length=1, max_length=200)
    titel: str | None = Field(default=None, max_length=200)
    #: Raden under titeln, t.ex. "Snajp | AI för leads och kundtjänst".
    verksamhet: str | None = Field(default=None, max_length=200)
    telefon: str | None = Field(default=None, max_length=200)
    epost: str | None = Field(default=None, max_length=200)
    ort: str | None = Field(default=None, max_length=200)
    webb: str | None = Field(default=None, max_length=200)
    bolag: str | None = Field(default=None, max_length=200)
    logotyp_url: str | None = Field(default=None, max_length=500)


class EskaleringRequest(BaseModel):
    """Eskaleringsreglerna (app/leads/eskalering.py). Varje fält är valfritt:
    en växel i UI:t skickar bara sitt eget fält, och resten står kvar."""

    model_config = {"extra": "forbid"}

    osaker_kvalificering: bool | None = None
    kvalificeringstroskel: int | None = Field(default=None, ge=0, le=100)
    prisfragor: bool | None = None
    negativt_svar: bool | None = None
    juridik: bool | None = None


class AutomationTypRequest(BaseModel):
    """En lead-typs regler (app/leads/automation.py). Fältvis: en växel
    skickar bara sitt eget fält."""

    model_config = {"extra": "forbid"}

    utkast_auto: bool | None = None
    #: 0 = ingen uppföljning alls.
    uppfoljning_dagar: int | None = Field(default=None, ge=0, le=60)


class AutomationPerTypRequest(BaseModel):
    model_config = {"extra": "forbid"}

    iris: AutomationTypRequest | None = None
    lista: AutomationTypRequest | None = None
    import_: AutomationTypRequest | None = Field(default=None, alias="import")
    inkorg: AutomationTypRequest | None = None


class AutopilotRequest(BaseModel):
    """Iris autopilot (app/leads/autopilot.py): en körning per vardag."""

    model_config = {"extra": "forbid"}

    pa: bool | None = None
    leads_per_dag: int | None = Field(default=None, ge=1, le=50)


class AutomationRequest(BaseModel):
    """Automationsreglerna per lead-typ. Sammanslås fältvis per typ i
    PUT /api/leads/config — resten står kvar."""

    model_config = {"extra": "forbid"}

    per_typ: AutomationPerTypRequest | None = None
    jev_bortval: bool | None = None
    autopilot: AutopilotRequest | None = None
    #: Utkastens struktur i automatiska körningar (autopiloten, Flytta och
    #: Pröva mot Iris). Kör Iris väljer sin egen. "produkt" = produktens
    #: standardupplägg eller dess test (planen P6).
    struktur: Literal["a", "b", "produkt"] | None = None
    #: Uppföljningar efter det första mejlet. 0 = inga.
    max_uppfoljningar: int | None = Field(default=None, ge=0, le=4)


class CrmSynkRequest(BaseModel):
    """Envägssynk ut (app/leads/crm_synk.py). `leverantor` None stänger av.
    Integrationen ska bära hemligheten `api_key`."""

    model_config = {"extra": "forbid"}

    leverantor: Literal["hubspot", "pipedrive"] | None = None
    integration_id: str | None = Field(default=None, max_length=64)


LeadsConfigRequest.model_rebuild()


# -- Support-agentens regler per kund (bd snipe-1fl) ------------------------


class SupportEskaleringRequest(BaseModel):
    """Eskaleringsreglerna (app/agent/support_regler.py). Varje fält är
    valfritt: ett formulär skickar bara det det rör, och resten står kvar."""

    model_config = {"extra": "forbid"}

    max_misslyckade: int | None = Field(default=None, ge=0, le=5)
    sentimentgrans: int | None = Field(default=None, ge=0, le=100)
    utanfor_amnet: Literal["erbjud", "eskalera"] | None = None
    frustration_raknas: bool | None = None


class SupportConfigRequest(BaseModel):
    """PUT /api/support/config. Okända fält avvisas (extra=forbid) — samma
    skydd som ICP:n: en insmugglad `system_prompt` ska ge 422, inte sparas."""

    model_config = {"extra": "forbid"}

    eskalering: SupportEskaleringRequest | None = None
    tonlage: Literal["standard", "formell", "personlig", "kortfattad"] | None = None
    faktakontroll: Literal["tillatande", "forsiktig", "strikt", "ordagrant"] | None = None
    #: Kundskriven text. Taket verkställs här OCH i support_regler.normalisera.
    amnesomrade: str | None = Field(default=None, max_length=600)
    #: Svarsspråk (bd snipe-xtr): kundens språk eller alltid svenska.
    sprak: Literal["kundens", "svenska"] | None = None


class MedarbetarsvarRequest(BaseModel):
    """POST /api/chattar/{customer_id}/svar."""

    text: str = Field(..., min_length=1, max_length=4000)


class SamtalRequest(BaseModel):
    """POST /api/chat/samtal — chattfönstrets hämtning av samtalet.

    POST och inte GET med flit: identifieraren ska inte hamna i en URL, en
    åtkomstlogg eller en Referer."""

    customer_email: str = Field(..., min_length=3, max_length=200)
    #: ISO-tidpunkt; bara rader skapade efter den returneras. Tom = hela samtalet.
    efter: str | None = Field(default=None, max_length=64)


def _strukturval(varde: object) -> str | None:
    """Utkastets upplägg i en beställning (planen P6): "a", "b" eller ett
    uppläggs id. None och "produkt" betyder att produkten avgör."""
    if varde is None:
        return None
    if not isinstance(varde, str):
        raise ValueError("struktur ska vara a, b eller ett uppläggs id")
    text = varde.strip().casefold()
    if text in ("", "produkt"):
        return None
    if text in ("a", "b"):
        return text
    import uuid

    try:
        return str(uuid.UUID(text))
    except ValueError as fel:
        raise ValueError("struktur ska vara a, b eller ett uppläggs id") from fel


def _uuid_eller_none(varde: object) -> str | None:
    if varde is None or varde == "":
        return None
    import uuid

    try:
        return str(uuid.UUID(str(varde)))
    except ValueError as fel:
        raise ValueError("ogiltigt id") from fel


class LeadsRunOverrides(BaseModel):
    """Styrning som gäller EN körning, aldrig arbetsytans sparade ICP.

    Skälet till att detta inte är inställningar: den som ska köra en gång mot
    en särskild nisch vill inte ändra sin målgrupp, köra, och sedan komma ihåg
    att ändra tillbaka. Glöms återställningen bearbetas nästa körning fel
    målgrupp utan att någon ser det — och felet upptäcks först i utskicken.

    Tomma fält betyder "använd den globala inställningen". Ett tomt värde är
    alltså inte samma sak som "inga branscher".
    """

    # Speglar `LIST_FIELDS` i app/leads/icp.py, ALLA sex. Fyra av dem saknades
    # tidigare, och följden var att en provkörning mot en särskild nisch inte
    # gick att styra: rollerna, signalerna som krävs och de diskvalificerande
    # kom alltid från arbetsytans sparade ICP. Just de tre ÄR nischen — geografi
    # och bransch är bara var man letar.
    industries: list[str] | None = None
    exclude_industries: list[str] | None = None
    geography: list[str] | None = None
    roles: list[str] | None = None
    must_have: list[str] | None = None
    deal_breakers: list[str] | None = None
    anstallda_min: int | None = Field(default=None, ge=0)
    anstallda_max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _spannet_maste_ga_ihop(self) -> "LeadsRunOverrides":
        lo, hi = self.anstallda_min, self.anstallda_max
        if lo is not None and hi is not None and lo > hi:
            raise ValueError(
                f"Minsta antal anställda ({lo}) är större än största ({hi}). "
                "Ett spann som utesluter allt ger noll prospekt utan att säga varför."
            )
        return self

    def har_nagot(self) -> bool:
        # model_fields_set och inte en handskriven lista: listan glömdes bort
        # när fälten utökades, och en override som inte räknas här skickas
        # aldrig vidare — den försvinner tyst i stället för att styra körningen.
        return any(getattr(self, namn) is not None for namn in type(self).model_fields)


class ExempelbolagRequest(BaseModel):
    """Påhittade bolag som passar ICP:t, för en arbetsyta utan prospekt.

    Taket är lågt med flit: exempelbolag är en väg in i produkten, inte en
    lista att arbeta ur. Vill kunden ha femtio bolag ska de komma från en
    körning mot riktiga källor.
    """

    limit: int = Field(default=3, ge=1, le=10)
    #: Samma överskrivningar som körningen. Ett formulär som beskriver en
    #: målgrupp och skapar bolag ur en annan är värre än inga bolag alls.
    overrides: LeadsRunOverrides | None = None
    #: Frö för urvalet. Tomt = nytt slumpat per anrop, vilket är vad knappen
    #: "Uppdatera" behöver. Ett angivet frö ger samma lista igen och finns för
    #: att ett utfall ska gå att återskapa när någon undrar över det.
    fro: str | None = Field(default=None, max_length=64)


class LeadsBatchRequest(BaseModel):
    #: `sok` (2026-09-02) är snabbsökningens scope: EN Gemini-sökning som
    #: hittar bolag med kontaktväg och stannar där — inga researchjobb, inga
    #: utkast. Byggd för leads-panelen ("Sök Leads"), där hela poängen är att
    #: få en lista på en minut till kostnaden av ett enda anrop.
    scope: str = Field(default="research", pattern=r"^(sok|research|research_and_draft)$")
    # Taket är ekonomiskt, inte tekniskt: varje prospekt är upp till nio
    # LLM-anrop i research (tre om grinden efter ICP-kvalificeringen fäller).
    # Höjt 50 → 200 (Sebbe 2026-10-18); budgetgrinden (app/leads/budget.py)
    # och körningens kredittak (korning.korningstak) skalar med beställningen
    # och är det som faktiskt bromsar en skenande körning.
    limit: int = Field(default=10, ge=1, le=200)

    #: Överskrivningar för just den här körningen. Se LeadsRunOverrides.
    overrides: LeadsRunOverrides | None = None

    #: Testkörning: räknas som körning men märks så att den går att skilja från
    #: kundtrafik i portföljvyn. Utan flaggan blir en provkörning omöjlig att
    #: skilja från riktig volym, och hälsobedömningen ljuger.
    is_test: bool = False

    #: Bolag kunden själv vill träffa — en funktion, inte kedjan. Tom lista
    #: betyder att agenten ska HITTA bolag som matchar ICP:t. Namnen här blir
    #: prospekt i DEN här körningen; gamla rader i registret blandas inte in.
    company_names: list[str] = Field(default_factory=list, max_length=50)

    #: Utkastens struktur i körningen (Sebbe 2026-11-05, app/leads/utkaststruktur.py):
    #: "a" dagens mejl, "b" det korta mejlet som slutar med en fråga. Väljs
    #: vid Kör Iris och gäller körningens nya leads. Sedan planen P6 också ett
    #: uppläggs id, och utelämnad = produkten avgör (dess test eller standard).
    struktur: str | None = None
    #: Produkten körningen gäller (planen P6). Utelämnad = Iris väljer produkt
    #: per bolag, som förut.
    produkt_id: str | None = None

    _struktur_ok = field_validator("struktur", mode="before")(_strukturval)
    _produkt_ok = field_validator("produkt_id", mode="before")(_uuid_eller_none)


class ProspectPatchRequest(BaseModel):
    status: str | None = None
    icp_fit: float | None = Field(default=None, ge=0, le=1)
    qualified: bool | None = None
    disqualifiers: list[str] | None = None
    orgnr: str | None = Field(default=None, max_length=20)
    website: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=200)


class ProvmejlRequest(BaseModel):
    """Provmejl (app/leads/provmejl.py): ett utkast ELLER ett skickat mejl."""

    till: str = Field(..., min_length=3, max_length=320)
    queue_item_id: str | None = Field(default=None, max_length=64)
    message_id: str | None = Field(default=None, max_length=64)


class BefordraRequest(BaseModel):
    """Ifyllnad vid flytta-över. Tom kropp = validera det som redan ligger."""

    orgnr: str | None = Field(default=None, max_length=20)
    website: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=200)


class ProspectSourceRequest(BaseModel):
    source_url: str = Field(..., min_length=4, max_length=2000)
    source_type: str = Field(
        default="company_website",
        pattern=r"^(company_website|public_news|business_register|job_signal|manual_note|enrichment_adapter|linkedin|other)$",
    )
    lawful_basis: str = Field(..., min_length=3, max_length=500)


class ResearchStepRequest(BaseModel):
    prospect_id: str
    brief: str = Field(..., min_length=1, max_length=2000)


class OutreachDraftRequest(BaseModel):
    # Endera: en befintlig tråd, eller ett prospekt att skapa/återanvända
    # tråden för. Före 2026-08-26 KRÄVDES thread_id — men ingen kodväg skapade
    # någonsin en tråd, så fältet gick inte att fylla i utan hand-SQL:
    # utkastvägen var obrytbar i produktion och ingen märkte det, eftersom
    # MemoryStorage saknar FK-kontrollen som hade avslöjat den döda referensen.
    thread_id: str | None = None
    prospect_id: str | None = None
    prospect_email: str
    company_name: str = Field(..., min_length=1, max_length=200)
    offer_summary: str = Field(..., min_length=1, max_length=2000)
    brief: str = Field(..., min_length=1, max_length=2000)
    # Fas B:s underlag, vidarebefordrat av anroparen. Utan det har
    # grundningsgrinden ingenting att mäta utkastets påståenden mot — och det
    # var precis därför den påhittade "30 procent"-siffran var ofalsifierbar
    # (fältet research_summary fanns i signaturen men skickades aldrig).
    research_summary: str = Field(default="", max_length=8000)
    research_evidence: list[str] = Field(default_factory=list, max_length=60)
    #: Utkastets struktur (A/B, app/leads/utkaststruktur.py), vald vid knappen.
    #: Utelämnad = leadets förra utkasts upplägg, annars produktens. Också
    #: ett uppläggs id (planen P6).
    struktur: str | None = None

    _struktur_ok = field_validator("struktur", mode="before")(_strukturval)


class ProcessaOmRequest(BaseModel):
    """Kör om research (och ev. utkast) för REDAN SPARADE prospekt.

    Skapar inga nya rader. Används när en körning hittade bolagen men dog
    innan kontakt/utkast — 'Processa om' i registret.
    """

    # Inget tak (Anton 2026-10-12): en liståtgärd gäller alla markerade,
    # oavsett hur många. Budgetvakten och jobbkön sätter gränsen, inte schemat.
    prospect_ids: list[str] = Field(..., min_length=1)
    #: 'utkast' (2026-10-17): bara ett nytt utkast, skrivet ur leadets sparade
    #: research (app/leads/sparad_research.py). Ingen sidhämtning, ingen ny
    #: bedömning; leadets väntande utkast ersätts som med `ersatt`.
    scope: str = Field(default="research_and_draft", pattern=r"^(research|research_and_draft|utkast)$")
    is_test: bool = False
    #: Skapa om utkast: leadets väntande utkast ersätts. Köposterna ställs in
    #: och de osända utkasten kasseras FÖRE omskrivningen, så att det gamla
    #: aldrig kan godkännas eller gå ut efter det nya.
    ersatt: bool = False
    #: Utkastens struktur (A/B, app/leads/utkaststruktur.py). Utelämnad =
    #: leadets förra utkasts upplägg, så att Skapa om utkast behåller B.
    #: Också ett uppläggs id (planen P6).
    struktur: str | None = None

    #: Autopiloten följer upp tråden även efter omskrivningen. Standard är att
    #: en uppföljning som skapas om räknas som kundens egen, och då lämnar
    #: autopiloten tråden (Anton 2026-11-30). Till för att skriva om en hel kö
    #: utan att stänga av dess nästa uppföljningar.
    behall_autopilot: bool = False

    _struktur_ok = field_validator("struktur", mode="before")(_strukturval)


class LeadsListaRequest(BaseModel):
    """Beställning av en leadslista (tillägget 'leadlists', migration 060).

    Volymkörning utan utkast och utan sändning: discovery-federationen
    (JobTech, nyhets-RSS, Gemini-utfyllnad) bygger en granskningsbar tabell.
    Taket 200 speglar check-villkoret i migration 060; budgetgrinden
    (app/leads/budget.py) står dessutom framför endpointen.
    """

    titel: str = Field(..., min_length=1, max_length=200)
    antal: int = Field(default=25, ge=1, le=200)
    is_test: bool = False
    overrides: LeadsRunOverrides | None = None
    #: 'saljlista' (migration 105): körningens färdiga rader med full
    #: kontaktinformation läggs direkt i arbetsytans säljlista, och listan
    #: själv visas aldrig under "Dina listor". 'lista' är den vanliga listan.
    mal: Literal["lista", "saljlista"] = "lista"


class KombineraListorRequest(BaseModel):
    """Kombinera flera färdiga leadslistor till en skräddarsydd (migration 082,
    Antons beställning 2026-10-02): flera branscher i samma region, samma
    bransch i flera regioner, filtrerat på kontaktväg. Raderna kopieras och
    dedupliceras på orgnr (annars bolagsnamn); källistorna rörs inte."""

    titel: str = Field(..., min_length=1, max_length=200)
    list_ids: list[str] = Field(..., min_length=2, max_length=10)
    #: alla = varje rad; telefon = rader med telefon; mejl = rader med mejl;
    #: bada = rader med både telefon och mejl.
    kontaktfilter: Literal["alla", "telefon", "mejl", "bada"] = "alla"


class SchemalaggRequest(BaseModel):
    """Ny utskickstid för markerade godkända utkast (Anton 2026-10-10)."""

    ids: list[str] = Field(min_length=1)
    tid: datetime


class TillbakaTillIrisRequest(BaseModel):
    """Markerade utkast ur sändlistan tillbaka till Iris (Anton 2026-10-10).
    Inget tak och ingen automatisk omskrivning (Anton 2026-10-12): utkasten
    avbryts och leadsen står som nya hos Iris; vad som händer sedan väljer
    användaren själv där."""

    ids: list[str] = Field(min_length=1)


class TillIrisRequest(BaseModel):
    """Flytta listrader till Iris (Antons beställning 2026-10-02): raderna blir
    prospekt (dedup på bolagsnamn) och en riktig körning köas med research per
    bolag, så varje utkast är anpassat till bolagets läge — aldrig en mall ur
    radens metadata. Körningen syns i Iris › Körningar."""

    item_ids: list[str] | None = None
    #: None = automationsreglerna avgör (utkast_auto för listans typ).
    scope: Literal["research", "research_and_draft"] | None = None
    is_test: bool = False


class AgentFeedbackRequest(BaseModel):
    """Kundens dom över en agentkörning. corrected_output är människans egen
    formulering av vad svaret BORDE ha varit — den starkaste signalen in i
    lärandeflödet."""

    run_id: str
    verdict: str = Field(..., pattern="^(good|bad|needs_review)$")
    comment: str | None = Field(default=None, max_length=4000)
    corrected_output: str | None = Field(default=None, max_length=20_000)


class GodkannForslagRequest(BaseModel):
    """Människans egen text till artikeln, i stället för agentens förslag."""

    content: str | None = Field(default=None, max_length=8000)


class ProspektsvarRequest(BaseModel):
    """Ett inkommande prospektsvar. Endera tråden eller prospektet pekas ut —
    prospekt utan tråd får en (svar på ett mejl skickat utanför systemet ska
    också kunna hanteras)."""

    thread_id: str | None = None
    prospect_id: str | None = None
    body: str = Field(..., min_length=1, max_length=20_000)
    # Den som svarade, när det inte är kontakten (fel 4, migration 175). Frivilliga.
    avsandare_epost: str | None = Field(None, max_length=320)
    avsandare_namn: str | None = Field(None, max_length=200)


class SoulRequest(BaseModel):
    # Taket verkställs på TVÅ ställen: här vid API-gränsen och i
    # soul.render_soul. Ett dokument som stoppats direkt i databasen ska inte
    # kunna gå förbi bara för att det aldrig passerade den här modellen.
    content: str = Field(default="", max_length=4000)


class OnskemalRequest(BaseModel):
    """Kundens feedback till sin agent (app/leads/onskemal.py).

    `feedback` = vad kunden skrev; `dokument` = den förhandsgranskade texten
    kunden godkänt. Utan `dokument` bakas feedbacken in vid sparningen."""

    model_config = {"extra": "forbid"}

    feedback: str = Field(default="", max_length=4000)
    dokument: str | None = Field(default=None, max_length=4000)


class InstruktionRequest(BaseModel):
    """Globala eller kundspecifika agentinstruktioner, skrivna av admin.

    `ravtext` är vad admin skrev. `strukturera=False` sparar den ostrukturerad
    (kalla='manuell') — det är vägen för den som redigerat modellens utkast för
    hand och inte vill få det omskrivet igen.

    Taket speglar agentcore.instruktioner.MAX_TECKEN. Det verkställs på TVÅ
    ställen av samma skäl som SoulRequest: en rad som stoppats direkt i
    databasen ska inte gå förbi för att den aldrig passerade den här modellen.
    """

    ravtext: str = Field(default="", max_length=12_000)
    #: Det färdiga dokumentet: den granskade förhandsvisningen eller en
    #: handredigering. Tom => feedbacken bakas in (agentcore/baka_in.py).
    #: Taket följer agentens grundprompt; endpointen kapar per agent.
    strukturerad_md: str | None = Field(default=None, max_length=40_000)
    strukturera: bool = True
    #: Vilket lager: 'alla' (gemensamt), 'support' eller 'leads' (migration 099).
    agent: str = Field(default="alla", pattern="^(alla|support|leads)$")
    #: Admins feedback, ordagrant. Bakas in i dokumentet som gäller och sparas
    #: bredvid versionen. None => `ravtext` används (äldre klienter).
    feedback: str | None = Field(default=None, max_length=20_000)


class TenantAktivRequest(BaseModel):
    """Manuell avstängning/återaktivering av en kund — trial-konverteringens
    mänskliga väg (beslut 2026-09-20: ingen automatisk konvertering).

    `orsak` är fri text som hamnar i platform_events — "Trial gick ut, inget
    avtal" är underlaget den som tittar i händelseloggen om ett halvår behöver.
    """

    active: bool
    orsak: str | None = Field(default=None, max_length=500)


class TenantStatusRequest(BaseModel):
    """Kontots läge från adminytans paketflik (migration 080).

    'pausad' och 'avstangd' låser ute lika hårt (active = false i samma
    skrivning); skillnaden är avsikten — en paus ska öppnas igen, en
    avstängning är ett avslut. `orsak` hamnar i platform_events, samma
    kontrakt som TenantAktivRequest.
    """

    status: Literal["aktiv", "pausad", "avstangd"]
    orsak: str | None = Field(default=None, max_length=500)


class TenantProfilRequest(BaseModel):
    """Adminens skrivning mot EN kunds agentprofil.

    Varje fält är valfritt, och None betyder "rör inte". Det är inte
    bekvämlighet: formuläret sparar en sektion i taget, och ett utelämnat fält
    som tolkats som tom sträng hade nollställt kundens SOUL varje gång någon
    ändrade tonen.
    """

    agent_type: str = Field(default="support", pattern="^(support|leads)$")
    instruktioner_rav: str | None = Field(default=None, max_length=12_000)
    instruktioner_md: str | None = Field(default=None, max_length=12_000)
    strukturera: bool = True
    tone: str | None = Field(default=None, max_length=500)
    soul: str | None = Field(default=None, max_length=4000)
    affarskontext: str | None = Field(default=None, max_length=20_000)


class KunddataRequest(BaseModel):
    """Adminens skrivning mot kundregistret (migration 053).

    Samma semantik som TenantProfilRequest: None betyder "rör inte", tom
    sträng nollställer. Datumfälten tas emot som text och valideras i
    lagringslagrets delade normalisera_kunddata — ett datum som inte parsar
    ska ge ett 422 med fältnamnet, inte ett databas-undantag.
    """

    orgnr: str | None = Field(default=None, max_length=20)
    faktureringsadress: str | None = Field(default=None, max_length=500)
    faktureringsmejl: str | None = Field(default=None, max_length=320)
    telefon: str | None = Field(default=None, max_length=40)
    foretagsadress: str | None = Field(default=None, max_length=500)
    # policy_url saknades här till 2026-09-20 och fältet föll tyst: kolumnen
    # finns (073), KUNDDATA_FALT bär den, adminvyn har rutan "Integritetspolicy
    # (URL)" och klienten skickade den — men pydantic kastar okända fält utan
    # att säga något, så spara svarade 200 och skrev ingenting. Följden var att
    # send_guard regel 2, som blockerar varje kallmejl utan policylänk, aldrig
    # kunde uppfyllas av någon kund. Uppmätt mot development.
    policy_url: str | None = Field(default=None, max_length=500)
    kund_sedan: str | None = Field(default=None, max_length=10)
    avtal_signerat: str | None = Field(default=None, max_length=10)
    #: Avtalsgrinden (ss_tenants.kraver_avtal, migration 070/118). Hör till
    #: tenanten, inte registerraden: API-vägen skriver den separat.
    kraver_avtal: bool | None = None


class KunduppgifterRequest(BaseModel):
    """Kundens egen skrivning av uppgifterna i utskicken (P1 Redo att skicka,
    Inställningar › Företaget). Fyra fält och inget annat: `extra=forbid`, så
    att ett felstavat fält svarar 422 i stället för att tyst inte sparas (så
    föll policy_url i KunddataRequest till 2026-09-20). None rör inte, tom
    sträng nollställer, utom namnet. `is_test` lägger proxyn på under ett
    kundbesök; det nekas i vägen."""

    model_config = ConfigDict(extra="forbid")

    foretagsnamn: str | None = Field(default=None, max_length=200)
    orgnr: str | None = Field(default=None, max_length=20)
    foretagsadress: str | None = Field(default=None, max_length=500)
    policy_url: str | None = Field(default=None, max_length=500)
    is_test: bool = False


class PolicylankRequest(BaseModel):
    """Sök policylänken på kundens webbplats (uppstarten, P1)."""

    model_config = ConfigDict(extra="forbid")

    webbplats: str = Field(..., min_length=3, max_length=500)
    is_test: bool = False


class KontaktRequest(BaseModel):
    """En kontaktperson i kundregistret. `namn` krävs vid skapande;
    uppdateringen låter utelämnade fält vara (None) och nollställer tomma."""

    namn: str | None = Field(default=None, max_length=200)
    roll: str | None = Field(default=None, max_length=200)
    mejl: str | None = Field(default=None, max_length=320)
    telefon: str | None = Field(default=None, max_length=40)


class KbArticleRequest(BaseModel):
    articles: list[KbArticle] = Field(..., min_length=1, max_length=50)


class KbSkannaRequest(BaseModel):
    """Kundens egen webbplats, som skannas till artikelutkast (app/kb_skanning.py).
    Skanningen skriver aldrig i kunskapsbasen. Med `spara` sparas utkasten som
    förslag (migration 121) som kunden lägger till eller avvisar; utan den
    finns de bara i jobbsvaret."""

    #: Får utelämnas när `adresser` anges: då gäller den senaste hämtningens webbplats.
    webbplats: str | None = Field(default=None, min_length=4, max_length=300)
    spara: bool = False
    #: Vem som startade skanningen. Onboardingen startar den åt kunden.
    startad_av: Literal["onboarding", "kund"] = "kund"
    #: P7: urvalet av sidor och vad som tas ut. "support" är hämtningen som den
    #: var före P7, "salj" är säljfakta i sex slag. Utelämnad = bara "support".
    #: En kund med både Leads och Support skickar båda.
    profiler: list[Literal["support", "salj"]] | None = Field(default=None, max_length=2)
    #: P7: sidor kunden lägger till (Lägg till sida) eller hämtar om. Med
    #: adresser hämtas bara de sidorna, ingen genomsökning. Varje adress måste
    #: ligga på kundens egen webbplats.
    adresser: list[Annotated[str, Field(min_length=4, max_length=500)]] = Field(default_factory=list, max_length=10)
    #: Sant när adresserna hämtas om (Hämta om på en källa): de läggs då inte
    #: till bland sidorna kunden lagt till.
    hamta_om: bool = False
    #: Kundbesök: plattformsadmin tittar som kund, och kundproxyn lägger fältet
    #: i varje skrivning. Hämtningen får köras, men inget läggs då till direkt
    #: i kundens kunskapsbas: allt blir förslag som kunden själv godkänner.
    is_test: bool = False
    # Utan webbplats gäller den som står på kunden (app/api/kb.py,
    # _kundens_webbplats). Saknas också den svarar vägen 422 med koden
    # `webbplats_saknas`, i stället för ett valideringsfel utan kod.


class KbStartfelRequest(BaseModel):
    """Ett startförsök av webbplatshämtningen som aldrig nådde fram (P7,
    rättning 2.9): onboardingen sparar det, så att kunden ser att hämtningen
    inte startade."""

    webbplats: str = Field(default="", max_length=300)
    startad_av: Literal["onboarding", "kund"] = "onboarding"
    profiler: list[Literal["support", "salj"]] | None = Field(default=None, max_length=2)
    #: Kundbesök (se KbSkannaRequest.is_test): då sparas ingenting.
    is_test: bool = False


class KbSaljProduktRequest(BaseModel):
    """Flyttar säljfakta från ett produktnamn som inte längre är en av kundens
    produkter till en som är det, eller till hela företaget (P7, rättning
    2.11: en omdöpt produkt)."""

    fran: str = Field(..., min_length=1, max_length=120)
    #: En av kundens produkter, som den heter. None = hela företaget.
    till: str | None = Field(default=None, max_length=120)
    #: Kundbesök (se KbSkannaRequest.is_test): då flyttas ingenting.
    is_test: bool = False


class KbForslagBeslutRequest(BaseModel):
    """Kundens beslut om ett eller flera utkast ur webbplatsskanningen."""

    ids: list[str] = Field(..., min_length=1, max_length=50)
    beslut: Literal["lagg_till", "avvisa"]


class KbExtraheraRequest(BaseModel):
    """Fas 5.5 (Testchatt, snipe-0r9): PDF in, textlager ut. Filen sparas
    aldrig, se app/api/kb.py. Taket här är medvetet GROVARE än det riktiga
    (~8 MB, kb.MAX_PDF_BYTES): 14 000 000 tecken täcker en base64-kodad fil
    en bra bit förbi 8 MB, så den exakta, begripliga gränsen sätts av
    endpointens egen kontroll på de AVKODADE bytesen — inte av pydantic,
    vars valideringsfel inte är skrivet för en kund att läsa."""

    filename: str = Field(default="dokument.pdf", min_length=1, max_length=255)
    data_url: str = Field(..., min_length=10, max_length=14_000_000)


class IngestAttachment(BaseModel):
    filename: str = "bilaga"
    content_type: str = "application/octet-stream"
    data_url: str | None = None


class SeedMockRequest(BaseModel):
    """Kroppen till "Hämta testmail" och "Uppdatera".

    Båda fälten är frivilliga: utan kropp byts hela testinkorgen ut, precis som
    innan facken fanns. `category` begränsar till ett fack — det är vad
    "Uppdatera" skickar när kunden står i ett filtrerat läge.
    """

    category: str | None = None
    antal: int | None = None


class HanteradRequest(BaseModel):
    """Kroppen till POST /api/inbox/{id}/hanterad — avbockningen i inkorgen.

    `hanterad: false` ångrar en avbockning. Default true, så att den enkla
    knappen kan posta utan kropp."""

    hanterad: bool = True


class IngestEmailRequest(BaseModel):
    """API-first-ingest: externa system (Zendesk, CRM, webhook) postar mail hit."""

    from_email: str = Field(..., alias="from", min_length=3)
    from_name: str | None = None
    subject: str = ""
    body: str = Field(..., min_length=1, max_length=16000)
    provider_message_id: str | None = None
    attachments: list[IngestAttachment] = []
    #: Mejlets headers säger att en maskin skickat det (Auto-Submitted,
    #: listheaders, Precedence), som connectors/imap.py:ar_automatutskick.
    automatutskick: bool = False

    model_config = {"populate_by_name": True}


class ApproveDraftRequest(BaseModel):
    edited_content: str | None = Field(default=None, max_length=16000)
    note: str | None = None


class RejectDraftRequest(BaseModel):
    note: str | None = None


class KopplaInkorgRequest(BaseModel):
    """Självbetjänad inkorgskoppling (migration 077).

    `app_losenord` är ett app-lösenord (Gmail/iCloud kräver det; Outlook ett
    vanligt eller app-lösenord med IMAP påslaget). Det verifieras mot servern,
    Fernet-krypteras och lagras — aldrig i klartext, aldrig i loggar.
    `imap_host` behövs bara för adresser utanför de kända domänerna."""

    address: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    app_losenord: str = Field(..., min_length=6, max_length=200)
    imap_host: str | None = Field(default=None, max_length=253)
    #: Migration 084: vad brevlådan används till — styr klassningen.
    syfte: Literal["support", "leads", "bada"] = "support"


class KlassaRequest(BaseModel):
    """Manuell omklassning av ett mejl (migration 084) — blir lärdata."""

    klass: Literal["support", "lead", "ej_relaterat"]


class SorteraRequest(BaseModel):
    """Provsortera: klassa mejlen nu och visa förslaget; `tillampa` skriver
    det. Taket håller ett knapptryck inom några sekunder även med Jev."""

    email_ids: list[str] = Field(default_factory=list, max_length=25)
    tillampa: bool = False
    # Omsortering i bulk (plan 2026-10-05): alla mejl i en status, i stället
    # för 25 synliga. Rader som pipelinen fortfarande håller i nås aldrig.
    status: Literal["escalated", "awaiting_approval"] | None = None

    @model_validator(mode="after")
    def _ett_urval(self) -> "SorteraRequest":
        if not self.email_ids and not self.status:
            raise ValueError("Ange email_ids eller status.")
        return self


class OmformuleraDraftRequest(BaseModel):
    """Skriv om utkastet i en riktning — Förbättra, Kortare, Mer personlig.

    `content` är texten SOM GRANSKAREN SER (inklusive egna redigeringar);
    utelämnad används det sparade utkastet. Ingenting persisteras — svaret
    landar i granskarens textruta och skickas först vid Godkänn."""

    lage: Literal["forbattra", "kortare", "personligare"]
    content: str | None = Field(default=None, max_length=16000)


class CategoryRuleRequest(BaseModel):
    category: str
    mode: str = Field(..., pattern="^(auto|draft|escalate)$")


# -- Hjälprutan (docs/PLAN-HJALPRUTAN-2026-11-25.md) --------------------------
#
# Plattformsärendena: kundens felrapporter till Snajp. Rapportör, arbetsyta,
# kund, vy, roll och besöket sätts av Next-servern ur sessionen; från klienten
# kommer bara sökvägen, de tre fälten och bilden (app/api/plattformsarenden.py).

#: Statusvärdena, spegel av check-villkoret i migration 156 (och av
#: app/storage/base.PLATTFORMSARENDE_STATUSAR).
PlattformsarendeStatus = Literal[
    "mottagen", "undersoks", "rattning_pagar", "redo_att_testa", "kund_godkand",
    "i_development", "i_main", "behover_mer", "stangd",
]


class PlattformsarendeRequest(BaseModel):
    rapportor_user_id: str = Field(..., min_length=32, max_length=40)
    rapportor_namn: str | None = Field(default=None, max_length=200)
    kund_workspace_id: str = Field(..., min_length=32, max_length=40)
    kund_tenant_slug: str = Field(..., min_length=1, max_length=100)
    vy: str = Field(..., min_length=1, max_length=40)
    roll: str = Field(..., min_length=1, max_length=40)
    besok_av_admin: bool = False
    #: Bara sökvägen, aldrig adressen med frågesträng: en frågesträng kan bära
    #: ett lead-id, en sökterm eller en mejladress.
    sida: str = Field(..., min_length=1, max_length=300)
    #: Ett ifyllt fält räcker, som rutan säger ("Fyll i minst ett av fälten") och som webbens
    #: väg släpper igenom (lib/snajp/hjalp.ts:rapportkropp). Kravet prövas i
    #: `_minst_ett_falt_ifyllt` nedan.
    gjorde: str = Field(default="", max_length=4000)
    hande: str = Field(default="", max_length=4000)
    vantade: str = Field(default="", max_length=4000)
    #: Data-URL, samma tak och samma kontroll som chattens bilagor (chat.py).
    bild: str | None = None
    #: Samma lägesbild som chatten (migration 180), så att den som rättar felet
    #: ser paket, tillägg, roll och vad som var valt på sidan.
    lage: HjalpLage | None = None
    #: Ärendets ingång (migration 221, uppgift 4.6). Den här vägen tar bara rutans två:
    #: hjälprutan i appen och samma ruta i chatten på startsidan. Mejlbron och systemet
    #: skapar sina ärenden i lagringen och kan aldrig anges härifrån.
    ingang: Literal["hjalpruta", "chatt"] = "hjalpruta"

    @field_validator("lage", mode="wrap")
    @classmethod
    def _lagesbilden_faller_aldrig_rapporten(cls, varde: object, handler) -> HjalpLage | None:
        return _lage_eller_inget(varde, handler)

    @model_validator(mode="after")
    def _minst_ett_falt_ifyllt(self) -> "PlattformsarendeRequest":
        if not (self.gjorde.strip() or self.hande.strip() or self.vantade.strip()):
            raise ValueError("Fyll i minst ett av fälten: vad du gjorde, vad som hände eller vad du väntade dig.")
        return self

    @field_validator("sida")
    @classmethod
    def _bara_sokvag(cls, varde: str) -> str:
        varde = varde.strip()
        if (
            not varde.startswith("/")
            or varde.startswith("//")
            or any(tecken in varde for tecken in "?#")
            or any(tecken.isspace() for tecken in varde)
        ):
            raise ValueError("sida ska vara en sökväg som börjar med /, utan frågesträng")
        return varde

    @field_validator("rapportor_user_id", "kund_workspace_id")
    @classmethod
    def _uuid(cls, varde: str) -> str:
        from uuid import UUID

        try:
            return str(UUID(varde))
        except ValueError as fel:
            raise ValueError("måste vara ett uuid") from fel


class PlattformsarendeSvarRequest(BaseModel):
    rapportor_user_id: str = Field(..., min_length=32, max_length=40)
    text: str = Field(..., min_length=1, max_length=4000)


class PlattformsarendeUtslagRequest(BaseModel):
    rapportor_user_id: str = Field(..., min_length=32, max_length=40)
    fungerar: bool
    kommentar: str | None = Field(default=None, max_length=4000)
    # "Det blev sämre" (planen 2026-12-04, del L): ett nej som säger att
    # ändringen gjorde det värre. Dirigenten läser händelsen `utslag_samre` och
    # öppnar en återställning (app/ka/dirigent.py, `kund_samre`).
    blev_samre: bool = False

    @model_validator(mode="after")
    def _samre_ar_ett_nej(self) -> "PlattformsarendeUtslagRequest":
        if self.blev_samre and self.fungerar:
            raise ValueError("Det blev sämre är ett nej: fungerar måste vara false.")
        return self


class PlattformsarendeStatusRequest(BaseModel):
    status: PlattformsarendeStatus
    meddelande_till_kund: str | None = Field(default=None, max_length=4000)
    testversion_url: str | None = Field(default=None, max_length=2048)

    @field_validator("testversion_url")
    @classmethod
    def _bara_https(cls, varde: str | None) -> str | None:
        if varde is None or not varde.strip():
            return None
        varde = varde.strip()
        delar = urlparse(varde)
        if delar.scheme.lower() != "https" or not delar.netloc or any(t.isspace() for t in varde):
            raise ValueError("testversion_url måste vara en https-adress")
        return varde


class KaPausRequest(BaseModel):
    """POST /api/admin/ka/paus — plattformsadmin pausar eller återupptar den kodande
    agentens dirigent (planen 2026-12-13, uppgift 1.9). Bara sant eller falskt."""

    model_config = ConfigDict(extra="forbid", strict=True)

    pausad: bool


class KaManniskansVagRequest(BaseModel):
    """POST /api/admin/ka/manniskans-vag — sessionens sammanfattning för ett ärendenummer, från
    skillen sessionsgenomgang (den autonoma supportagenten, uppgift 6.4). Bara koder, tal och
    filnamn; formen prövas i app/ka/manniskans_vag.py:las_sessionen."""

    model_config = ConfigDict(extra="forbid", strict=True)

    nummer: str = Field(..., min_length=3, max_length=16)
    sessionen: dict[str, object]


class KbForslagChattRequest(BaseModel):
    """POST /api/kb/forslag — text ur Hjälprutans samtal som ett väntande
    förslag i kundens egen kunskapsbas. Samma längder som KbArticle; förslaget
    blir en artikel först när kunden lägger till det (INV-LEARN-001)."""

    title: str = Field(..., min_length=3, max_length=200)
    content: str = Field(..., min_length=10, max_length=8000)
    category: str | None = None
    kalla: Literal["chatt"]
