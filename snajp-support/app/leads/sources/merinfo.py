"""Merinfo som registerkälla, hämtad via ScrapeGraphAI. TILLFÄLLIG.

## Varför den finns, och varför den är tillfällig

Antons arbetsflöde (2026-10-01): leadslistor och Iris-körningar ska börja i
ett REGISTER, inte i jobbannonser. En lista på "bygg i Norrland" ska vara
byggbolag med säte i Norrland — det vet ett register, en annons vet bara att
någon rekryterar. Merinfo har trädet färdigt:

    /sitemap/bransch                                   → bransch
    /sitemap/bransch/<län>/alla-kommuner/<bransch>      → län, dess kommuner
    /<bransch>/<kommun>/foretag/<sida>                  → specifik sökning
    /<bransch>/<län>/foretag/<sida>                     → bred sökning
    /foretag/<Namn>-<orgnr>/<id>                        → bolaget: styrelse,
                                                           telefon, adress,
                                                           anställda, omsättning

merinfos villkor (/villkor, läst 2026-10-01) förbjuder kopiering utan
skriftligt samtycke, och databasen kan omfattas av katalogskyddet i
upphovsrättslagen. Anton har begärt pris på deras API och på allabolags, och
valde den här vägen under tiden — ett affärsbeslut, inte ett kodbeslut. Därför:

* Källan är AV tills `LEADS_MERINFO=scrapegraph` sätts, per miljö.
* Hövlig hämtning: högst två samtidiga anrop, minst en sekund mellan dem,
  och varje sida hämtas en gång per process (cache).
* Byts mot API-hämtaren när avtalet finns. Tolkningen nedan är det enda som
  är bundet till HTML/markdown; urvalet (bransch, geografi, kontaktkrav,
  rangordning) står kvar oförändrat.

## Merinfo är ett filter, inte en kontaktkälla (Anton 2026-10-04)

Merinfo väljer BOLAG på bransch, geografi, storlek och omsättning. Jev
klassar dem mot kundens kriterier som första filter. Merinfos personer och
telefonnummer blir aldrig ett leads kontakt: bolagsnumret går inte att knyta
till en viss person, och styrelseledamöter kontaktas inte.

* Iris (`lage="iris"`): bolagets webbplats letas upp (merinfos fält, annars
  e-postdomänen, en gissning och sist ett uppslag) och kontaktsökningen
  läser den. Sedan fördelas bolaget (`fordela`, Antons regler 12–16
  2026-10-07): mejl → Iris, bara telefon och namngiven VD → ringlistan
  (där registrets bolagsnummer och bolags-e-post får användas), sajt utan
  hittad kontakt → prövas om, resten → ej kvalificerade.
* Listor (`lage="lista"`): en rad kräver VD:ns mejl eller telefon, och bara
  om uppgiften går att knyta till VD (discovery.hamta_vd_kontakt). VD:ns
  namn kommer från merinfo, uppgiften från bolagets egen webbplats. Merinfos
  personsidor används inte: de är privatpersonsidor (bostad, familj) och
  numren ligger bakom betalvägg (kontrollerat 2026-10-04).

## Hämtningen går via allabolag sedan 2026-10-15

ScrapeGraph-kontot har en kredit kvar (gratisplanen slut, verifierat
2026-10-15), och merinfo blockerar direkthämtning. Varje list- och
bolagssida föll på "Insufficient credits", och körningarna slutade på 4 och
8 leads av 50. Antons beställning: leverera beställt antal. allabolags
sökresultatsida går att hämta direkt och bär allt urvalet läser
(sources/allabolag.py), så den har tagit över HÄMTNINGEN. Urvalet här
(kontrollera, Jev, _komplettera, fordela, listspåret, upptagna) är
oförändrat och läser samma dict-form från båda.

`LEADS_REGISTER` väljer: `allabolag` eller `merinfo`. Osatt (eller tom) =
allabolag när registret är på (`LEADS_MERINFO=scrapegraph`), annars merinfo.
Med allabolag behövs ingen bolagssida per bolag, listsidorna är gratis och
körningens kredittak stoppar inte registret.
"""
from __future__ import annotations

import asyncio
import difflib
import json
import logging
import os
import re
import unicodedata
from pathlib import Path
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import unquote

logger = logging.getLogger("snajp-support.leads.sources.merinfo")

BAS = "https://www.merinfo.se"
TAXONOMI_FIL = Path(__file__).with_name("merinfo_taxonomi.json")

MAX_LISTSIDOR = 40          # per (bransch, plats)
MAX_BOLAGSSIDOR = 90        # tak per körning, oavsett antal
#: Iris: listrader per bolagssida som förhandsprövas med en gratis gissad
#: domän (HEAD på namn.se) innan bolagssidan köps. 2026-10-09 köptes 52
#: bolagssidor för 8 leads: de flesta bolagen saknade sajt och föll först
#: efter köpet. Rader med en levande domän hämtas först; ingen utesluts.
FORSORTERA = 3



def register() -> str:
    """Varifrån registrets sidor hämtas: "allabolag" eller "merinfo".
    `LEADS_REGISTER` avgör; osatt blir det allabolag — både när registret är
    på via ScrapeGraph och när ingen flagga alls är satt (se aktiv())."""
    val = os.environ.get("LEADS_REGISTER", "").strip().lower()
    if val in ("allabolag", "merinfo"):
        return val
    if os.environ.get("LEADS_MERINFO", "").strip().lower() == "scrapegraph":
        return "allabolag"
    return "allabolag" if os.environ.get("LEADS_REGISTER") is None else "merinfo"


def aktiv() -> bool:
    """Registret är på: merinfo via ScrapeGraph, allabolag uttryckligen —
    eller HELT OSATT, som sedan 2026-10-21 betyder allabolag på.

    Main hade varken LEADS_MERINFO eller LEADS_REGISTER, så registret var av
    och varje körning hängde på den öppna Gemini-sökningen — vars AI
    Studio-väg var dubbelt död (gemini-2.5-flash borttagen, 404; krediten
    slut, 402). Tre körningar på 70 leads 2026-10-21 slutade därför på
    "inga träffar". allabolag-hämtningen är gratis och Antons beslut
    2026-10-15 ("Registret hämtas från allabolag") gäller körningar som
    sådana, inte en miljö. En TOM sträng är fortfarande uttryckligt AV —
    det är testsvitens hermetik (tests/conftest.py) och drift-avstängningen."""
    if os.environ.get("LEADS_MERINFO", "").strip().lower() == "scrapegraph":
        return True
    reg = os.environ.get("LEADS_REGISTER")
    if reg is None:
        return True
    return reg.strip().lower() == "allabolag"


def _fran_allabolag(b: dict[str, Any]) -> bool:
    return "allabolag.se" in str(b.get("url") or "")


# -- Hämtning ---------------------------------------------------------------


async def hamta(url: str, *, fas: str = "bolag") -> str | None:
    """Sidans markdown, eller None. Kastar aldrig. merinfo blockerar
    direkthämtning, så sidan går via ScrapeGraph — genom sidhamtning, som
    cachar per kund och räknar mot körningens kredittak (plan 2026-10-05)."""
    from .. import sidhamtning

    md, fel, _via = await sidhamtning.hamta(url, fas=fas, direkt=False)
    if md is None:
        logger.warning("merinfo: %s gick inte att hämta (%s).", url, fel)
    return md


def listsida_url(bransch: str, plats: str | None, sida: int) -> str:
    return f"{BAS}/{bransch}/{plats}/foretag/{sida}" if plats else f"{BAS}/{bransch}/foretag/{sida}"


# -- Tolkning ---------------------------------------------------------------

_LISTRAD = re.compile(
    r"^#{2,3}\s+\[\s*(?P<namn>.+?)\s*\]\((?P<url>https://www\.merinfo\.se/foretag/[^)\s]+)\)",
    re.MULTILINE,
)
_TEL = re.compile(r"\[\s*(?:__\s*)?(?P<visning>0[\d][\d \-]{5,})\s*\]\(tel:")
_ORGNR_I_URL = re.compile(r"-(\d{10})/[\w-]+/?$")


def _orgnr(tio: str | None) -> str | None:
    return f"{tio[:6]}-{tio[6:]}" if tio and len(tio) == 10 else None


def tolka_lista(md: str) -> list[dict[str, Any]]:
    """Listsidans rader: namn, bolagssida, orgnr och telefon (om listad)."""
    traffar = list(_LISTRAD.finditer(md))
    rader: list[dict[str, Any]] = []
    for i, m in enumerate(traffar):
        slut = traffar[i + 1].start() if i + 1 < len(traffar) else len(md)
        tel = _TEL.search(md, m.end(), slut)
        url = m.group("url")
        orgnr = _ORGNR_I_URL.search(unquote(url))
        rader.append(
            {
                "company_name": m.group("namn").strip(),
                "url": url,
                "orgnr": _orgnr(orgnr.group(1) if orgnr else None),
                "telefon": tel.group("visning").strip() if tel else None,
            }
        )
    return rader


#: Rollerna i beslutsordning. Suppleanter och revisorer är aldrig kontakt.
ROLLORDNING = (
    "verkställande direktör",
    "vd",
    "extern verkställande direktör",
    "innehavare",
    "ordförande",
    "styrelseordförande",
    "komplementär",
    "bolagsman",
    "styrelseledamot",
    "ledamot",
)
_ROLL = re.compile(
    r"^\s*(?P<roll>[A-ZÅÄÖa-zåäö][\wåäöÅÄÖ .\-]{1,45}?):\s*\n\s*\[\s*(?P<namn>[^\]\n]+?)\s*\]\(https://www\.merinfo\.se/person/",
    re.MULTILINE,
)


def _falt(md: str, etikett: str) -> str | None:
    m = re.search(rf"^\s*{etikett}\s*:?\s*\n\s*(?:__\s*)?(?P<v>[^\n]+)", md, re.MULTILINE)
    return m.group("v").strip() if m else None


def _heltal(text: str | None) -> int | None:
    siffror = re.sub(r"[^\d]", "", text or "")
    return int(siffror) if siffror else None


def tolka_bolag(md: str, url: str) -> dict[str, Any]:
    """Bolagssidans fält. Saknade fält blir None, aldrig gissade."""
    namn = re.search(r"^#\s+\[(?P<n>.+?)\]\(", md, re.MULTILINE)
    orgnr = re.search(r"Org\.nr:\s*(\d{6}-\d{4})", md)

    personer = []
    for m in _ROLL.finditer(md):
        roll = m.group("roll").strip()
        if roll.casefold() in ROLLORDNING:
            personer.append((ROLLORDNING.index(roll.casefold()), roll, m.group("namn").strip()))
    personer.sort()

    tel = _TEL.search(md)
    adress = re.search(r"##\s*Adress\s*\n(?P<blk>(?:.*\n){1,6})", md)
    postort = re.search(r"(?P<postnr>\d{3} \d{2})\s+(?P<ort>[^\n\[]+)", adress.group("blk")) if adress else None

    anstallda = re.search(r"Antal anställda:\s*\n\s*(\d[\d ]*)\s*st", md)
    oms = re.search(r"^Omsättning\s+(?P<v>-?[\d ]+)\s*tkr", md, re.MULTILINE)

    epost = _falt(md, "E-post")
    hemsida = _falt(md, "Hemsida")
    # Registret skriver ibland bara "bolaget.se" (utan www. eller https://),
    # och då fick bolaget ingen webbplats alls (Antons fynd 2026-10-07).
    hemsida_url = re.search(
        r"(https?://[^\s\])]+|www\.[^\s\])]+|(?<![@\w.-])[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?![\w@-]))",
        hemsida if hemsida and "@" not in hemsida else "",
        re.IGNORECASE,
    )
    sni = re.search(r"^\s*\*\s*(?P<kod>\d{5})\s*\[(?P<namn>[^\]]+)\]", md, re.MULTILINE)
    verksamhet = re.search(r"###\s*Verksamhetsbeskrivning\s*\n\s*(?P<t>[^\n]+)", md)

    return {
        "company_name": namn.group("n").strip() if namn else None,
        "orgnr": orgnr.group(1) if orgnr else None,
        "personer": [{"roll": r, "namn": n} for _, r, n in personer],
        "telefon": tel.group("visning").strip() if tel else None,
        "postnr": postort.group("postnr") if postort else None,
        "ort": (_falt(md, "Kommunsäte") or (postort.group("ort").strip() if postort else None)),
        "lan": _falt(md, "Länssäte"),
        "anstallda": _heltal(anstallda.group(1)) if anstallda else None,
        "omsattning": (_heltal(oms.group("v")) * 1000) if oms and _heltal(oms.group("v")) is not None else None,
        "epost": epost if epost and "@" in epost and "lägg till" not in epost.casefold() else None,
        "website": hemsida_url.group(1) if hemsida_url else None,
        "status": _falt(md, "Status"),
        "bolagsform": _falt(md, "Bolagsform"),
        "sni": sni.group("kod") if sni else None,
        "sni_namn": sni.group("namn").strip() if sni else None,
        "verksamhet": verksamhet.group("t").strip() if verksamhet else None,
        "url": url,
    }


def bolagsfakta_text(md: str, url: str) -> str:
    """Bolagssidan som källmaterial, utan personer och telefonnummer.

    Registret är ett filter, inte en kontaktkälla (Antons regel 1,
    2026-10-04): det som når researchprompten är bolagsfakta, aldrig namn
    eller nummer som modellen kan göra till leadets kontakt."""
    return bolagsfakta_ur(tolka_bolag(md, url))


def bolagsfakta_ur(b: dict[str, Any]) -> str:
    """Ett bolag i tolka_bolag-formen (merinfo eller allabolag) som
    källmaterial: samma fält, aldrig personer eller nummer."""
    falt = (
        ("Bolag", b.get("company_name")),
        ("Organisationsnummer", b.get("orgnr")),
        ("Postadress", " ".join(filter(None, [b.get("postnr"), b.get("ort")])) or None),
        ("Antal anställda", b.get("anstallda")),
        ("Omsättning (kr)", b.get("omsattning")),
        ("Bolagsform", b.get("bolagsform")),
        ("Status", b.get("status")),
        ("Bransch", b.get("sni_namn")),
        ("Verksamhet", b.get("verksamhet")),
        ("Webbplats enligt registret", b.get("website")),
    )
    return "\n".join(f"{namn}: {varde}" for namn, varde in falt if varde not in (None, ""))


# -- Trädet (bransch + geografi) ---------------------------------------------

_SITEMAPLANK = re.compile(
    r"\[\s*(?P<namn>[^\]\n]+?)\s*\]\(https://www\.merinfo\.se/sitemap/bransch/(?P<lan>[\w-]+)/alla-kommuner/(?P<slug>[\w-]+)\)"
)
_KOMMUNLANK = re.compile(
    r"\[\s*(?P<namn>[^\]\n]+?)\s*\]\(https://www\.merinfo\.se/byggbranschen/(?P<slug>[\w-]+)/foretag/1\)"
)


async def bygg_taxonomi() -> dict[str, Any]:
    """Läser merinfos sitemap EN gång och skriver trädet till JSON som
    checkas in — körningarna ska inte bero på att sitemapen svarar."""
    topp = await hamta(f"{BAS}/sitemap/bransch")
    if not topp:
        raise RuntimeError("merinfo: sitemapen gick inte att hämta.")
    branscher = {m.group("slug"): m.group("namn") for m in _SITEMAPLANK.finditer(topp) if m.group("lan") == "alla-lan"}
    bygg = await hamta(f"{BAS}/sitemap/bransch/alla-lan/alla-kommuner/byggbranschen") or ""
    lan = {m.group("lan"): m.group("namn") for m in _SITEMAPLANK.finditer(bygg)
           if m.group("lan") != "alla-lan" and m.group("slug") == "byggbranschen"}
    ut_lan = []
    for slug, namn in sorted(lan.items()):
        sida = await hamta(f"{BAS}/sitemap/bransch/{slug}/alla-kommuner/byggbranschen") or ""
        kommuner = {m.group("slug"): m.group("namn") for m in _KOMMUNLANK.finditer(sida) if m.group("slug") != slug}
        ut_lan.append({"slug": slug, "namn": namn, "kommuner": [{"slug": s, "namn": n} for s, n in sorted(kommuner.items())]})
    return {
        "kalla": f"{BAS}/sitemap/bransch",
        "branscher": [{"slug": s, "namn": n} for s, n in sorted(branscher.items())],
        "lan": ut_lan,
    }


_TAXONOMI: dict[str, Any] | None = None


def taxonomi() -> dict[str, Any]:
    global _TAXONOMI
    if _TAXONOMI is None:
        _TAXONOMI = json.loads(TAXONOMI_FIL.read_text(encoding="utf-8"))
    return _TAXONOMI


def _norm(text: str) -> str:
    bas = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(t for t in bas if not unicodedata.combining(t))


_STOPPORD = {
    "och", "med", "av", "for", "inom", "utom", "samt", "via", "annan", "annat", "ovrig", "ovriga",
    "ovrigt", "bolag", "foretag", "branschen", "bransch", "verksamhet", "sverige", "ab", "i", "pa",
}


#: Generiska efterled i sammansättningar: 'byggföretag' handlar om bygg.
_EFTERLED = ("foretagen", "foretag", "bolagen", "bolag", "firmor", "firma", "branschen", "bransch", "verksamhet")


def _stammar(text: str) -> list[str]:
    """Grov svensk stam: ordet utan generiskt efterled, kapat med
    böjningsändelsen. 'konsulter' → 'konsul', 'byggföretag' → 'bygg'.
    Två bokstäver ('it') står kvar."""
    ut = []
    for w in re.findall(r"[a-z0-9]+", _norm(text)):
        for led in _EFTERLED:
            if w.endswith(led) and len(w) - len(led) >= 3:
                w = w[: -len(led)]
                break
        if len(w) >= 2 and w not in _STOPPORD:
            ut.append(w if len(w) <= 4 else w[: max(4, len(w) - 3)])
    return ut


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _norm(text)).strip("-")


#: Ord som aldrig blir en egen merinfo-slugg: de säger vem kunden säljer
#: till, inte vilken bransch bolaget har. "B2B/B2C" blev /b2b-b2c/…, 404 på
#: varje sida och en körning utan ett enda bolag (2026-10-06, 463a9087).
_EJ_SLUGG = {"b2b", "b2c", "b2b-b2c", "b2c-b2b", "b2g", "smb", "sme", "foretag", "bolag", "kunder", "alla"}


#: Breda B2B-branscher för en målgrupp utan bransch ("B2B", "företag som
#: söker kunder"). Registret filtrerar då bara på område och storlek, och Jev
#: klassar mot kundens kriterier (Antons regel 1–2). Före 2026-10-07 gav en
#: sådan målgrupp None, den öppna sökningen svarade [] i tre rundor och
#: körningen slutade med 0 undersökta (6ed99585, f92ed14d).
BRED_B2B = ("foretagstjanster", "byggbranschen", "grossister")


def ar_generisk_bransch(termer: list[str]) -> bool:
    """Inga branschord alls, eller bara ord om VEM bolaget säljer till."""
    delar = [_slug(t) for t in termer if str(t or "").strip()]
    return all(d in _EJ_SLUGG or set(d.split("-")) <= _EJ_SLUGG for d in delar)


def _delfraser(termer: list[str]) -> list[str]:
    """Kundens branschfält delat i sina delar: "e-utbildning & möblerfirmor
    för företagskontor" är två branscher, och som en fras matchade den ingen
    (2026-10-06: registret föll bort helt). Delarna provas efter frasen."""
    ut: list[str] = []
    for term in termer:
        ut.append(term)
        delar = [d.strip() for d in re.split(r"\s*(?:[&,;/+]|\boch\b|\bsamt\b|\bfor\b|\bför\b|\btill\b)\s*", str(term)) if d.strip()]
        if len(delar) > 1:
            ut += delar
    return list(dict.fromkeys(ut))


def valj_branscher(termer: list[str]) -> list[str]:
    """Kundens branschord → merinfos branschsluggar, en per ord, högst tre.

    Matchningen är ordstammar mot sitemapens namn; vid lika poäng vinner det
    kortaste (bredaste) namnet, så 'Bygg' blir Byggbranschen och inte
    'Byggande av bostadshus och andra byggnader'. Ett ord utan träff
    provas som egen slugg ('golvläggare' → /golvlaggare/…), eftersom
    merinfos listor har finare branscher än sitemapen visar.
    ponytail: stammatchning, inget LLM; byt mot ett modellval när en kund
    beskriver branschen i fraser som ingen stam träffar."""
    ut: list[str] = []
    for term in _delfraser(termer):
        stammar = _stammar(term)
        if not stammar:
            continue
        bast: tuple[float, int, str] | None = None
        for b in taxonomi()["branscher"]:
            ord_ = re.findall(r"[a-z0-9]+", _norm(b["namn"]))
            traff = sum(1 for s in stammar if any(w.startswith(s) or (len(s) >= 4 and s in w) for w in ord_))
            if traff:
                kandidat = (traff / len(stammar), -len(b["namn"]), b["slug"])
                if bast is None or kandidat > bast:
                    bast = kandidat
        # Egen slugg bara för ett branschord, aldrig för en mening: Alunix
        # målgrupp ("Företag med gamla … hemsidor") blev annars en påhittad
        # merinfo-bransch, noll träffar och ett "ärligt nej" i stället för
        # reservkedjan (provkörningen 2026-10-04).
        ensamt_ord = len(re.findall(r"[a-z0-9]+", _norm(term))) <= 2
        egen = _slug(term) if ensamt_ord else None
        if egen and (egen in _EJ_SLUGG or set(egen.split("-")) <= _EJ_SLUGG):
            egen = None
        slug = bast[2] if bast and bast[0] >= 0.5 else egen
        if slug and slug not in ut:
            ut.append(slug)
    return ut[:3]


#: Landsdelar och vanliga regionnamn → län. Det är här "flera sammanhängande
#: områden" blir ett bredare filter.
LANDSDELAR: dict[str, tuple[str, ...]] = {
    "norrland": ("norrbottens-lan", "vasterbottens-lan", "jamtlands-lan", "vasternorrlands-lan", "gavleborgs-lan"),
    "norra sverige": ("norrbottens-lan", "vasterbottens-lan", "jamtlands-lan", "vasternorrlands-lan", "gavleborgs-lan"),
    "svealand": ("stockholms-lan", "uppsala-lan", "sodermanlands-lan", "vastmanlands-lan", "orebro-lan", "varmlands-lan", "dalarnas-lan"),
    "malardalen": ("stockholms-lan", "uppsala-lan", "sodermanlands-lan", "vastmanlands-lan", "orebro-lan"),
    "vastsverige": ("vastra-gotalands-lan", "hallands-lan"),
    "vastkusten": ("vastra-gotalands-lan", "hallands-lan"),
    "sydsverige": ("skane-lan", "blekinge-lan"),
    "smaland": ("jonkopings-lan", "kronobergs-lan", "kalmar-lan"),
    "stockholmsomradet": ("stockholms-lan",),
    "storstockholm": ("stockholms-lan",),
    "goteborgsomradet": ("vastra-gotalands-lan",),
    "storgoteborg": ("vastra-gotalands-lan",),
}


#: Vardagsnamn som ingen stavningsjämförelse når.
ORTALIAS: dict[str, str] = {
    "ovik": "ornskoldsvik",
    "o-vik": "ornskoldsvik",
    "gbg": "goteborg",
    "sthlm": "stockholm",
    "stockholms stad": "stockholm",
}


def _narmaste(n: str, index: dict[str, Any]) -> str | None:
    """En felstavning ('Luelå') → närmaste kända namn, men bara när den är
    entydigt nära. Korta ord jämförs inte: 'Mora' ska inte bli 'Mola'."""
    if len(n) < 4:
        return None
    traff = difflib.get_close_matches(n, list(index), n=1, cutoff=0.8)
    return traff[0] if traff else None


def _geoindex() -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    lan: dict[str, str] = {}
    kommuner: dict[str, tuple[str, str]] = {}
    for l in taxonomi()["lan"]:
        namn = _norm(l["namn"])
        for nyckel in {namn, namn.removesuffix(" lan"), namn.removesuffix("s lan"), l["slug"]}:
            lan[nyckel.strip()] = l["slug"]
        for k in l["kommuner"]:
            kommuner[_norm(k["namn"])] = (k["slug"], l["slug"])
    return lan, kommuner


def valj_platser(termer: list[str]) -> list[str | None] | None:
    """Kundens områden → merinfos platssluggar, enligt Antons regel:

    * inget område                         → [None] (hela Sverige)
    * ett län eller en landsdel            → länen, bred sökning
    * två kommuner                         → två separata sökningar
    * tre eller fler kommuner i samma län  → länet (sammanhängande område)
    * en kommun i ett län som också nämns  → länet täcker den
    * bara okända ord                      → None (anroparen faller tillbaka
      i stället för att söka i hela landet på en felstavning)
    """
    termer = [t for t in (str(x).strip() for x in termer) if t]
    if not termer:
        return [None]
    lan_index, kommun_index = _geoindex()
    lan: list[str] = []
    per_lan: dict[str, list[str]] = {}
    for term in termer:
        hel = _norm(term).strip()
        n = hel.removesuffix(" lan").strip()
        n = ORTALIAS.get(n, n)
        if n not in LANDSDELAR and n not in kommun_index and n not in lan_index and not hel.endswith(" lan"):
            gissning = _narmaste(n, kommun_index) or _narmaste(n, lan_index)
            if gissning:
                logger.info("merinfo: området %r tolkas som %r.", term, gissning)
                n = gissning
        # Kommunen före länet: "Stockholm" är staden, "Stockholms län" länet.
        if n in LANDSDELAR:
            lan += list(LANDSDELAR[n])
        elif hel.endswith(" lan") and (n in lan_index or hel in lan_index):
            lan.append(lan_index.get(hel) or lan_index[n])
        elif n in kommun_index:
            kslug, lslug = kommun_index[n]
            per_lan.setdefault(lslug, [])
            if kslug not in per_lan[lslug]:
                per_lan[lslug].append(kslug)
        elif n in lan_index:
            lan.append(lan_index[n])
        else:
            logger.info("merinfo: området %r känns inte igen.", term)
    for lslug, kslugs in per_lan.items():
        if lslug in lan:
            continue
        if len(kslugs) >= 3:
            lan.append(lslug)
        else:
            lan += kslugs
    platser = list(dict.fromkeys(lan))
    return platser or None


# -- Urval: kontaktkrav, rangordning, sökning ---------------------------------


def _intervall(icp: dict[str, Any], profil: dict[str, Any] | None) -> tuple[int | None, int | None]:
    p = profil or {}
    storlek = icp.get("size") or {}
    lo = p.get("anstallda_min") if p.get("anstallda_min") is not None else storlek.get("anstallda_min")
    hi = p.get("anstallda_max") if p.get("anstallda_max") is not None else storlek.get("anstallda_max")
    return lo, hi


def kontrollera(b: dict[str, Any], icp: dict[str, Any], profil: dict[str, Any] | None) -> str | None:
    """None = kvalificerat för listan. Annars skälet. Bara känd data fäller."""
    from ..forfilter import ar_enskild_firma

    if not b.get("company_name"):
        return "Bolagssidan gick inte att läsa."
    if b.get("status") and "aktiv" not in b["status"].casefold():
        return f"Inte aktivt: {b['status']}."
    if ar_enskild_firma(b.get("orgnr")) or "enskild" in str(b.get("bolagsform") or "").casefold():
        return "Enskild firma: personuppgifter, och e-post kräver förhandssamtycke (MFL 19 §)."
    # Bara privata bolag, om kunden inte själv pekat ut offentlig sektor eller
    # skolor (leads/offentlig.py). Registret bär bolagsformen, så här fälls
    # även stiftelser och föreningar som namnet inte avslöjar.
    if not (profil or {}).get("offentlig_sektor"):
        from ..offentlig import offentlig_eller_skola

        offentligt = offentlig_eller_skola(b)
        if offentligt:
            return offentligt
    lo, hi = _intervall(icp, profil)
    antal = b.get("anstallda")
    if isinstance(antal, int):
        if hi is not None and antal > hi:
            return f"För stort: {antal} anställda (högst {hi})."
        if lo is not None and antal < lo:
            return f"För litet: {antal} anställda (minst {lo})."
    text = _norm(f"{b.get('verksamhet') or ''} {b.get('sni_namn') or ''} {b.get('company_name') or ''}")
    for u in [*(icp.get("exclude_industries") or []), *((profil or {}).get("undvik_branscher") or [])]:
        if any(s in text for s in _stammar(u)):
            return f"Bransch kunden undviker: {u}."
    storlek = icp.get("size") or {}
    lo_oms = (profil or {}).get("omsattning_min", storlek.get("omsattning_min"))
    hi_oms = (profil or {}).get("omsattning_max", storlek.get("omsattning_max"))
    oms = b.get("omsattning")
    if isinstance(oms, int):
        # Gränsen står i skälet (2026-11-24), som för storleken ovan: påfyllnaden
        # vidgar närmast gränsen först (korning.tolka_storleksskal).
        if hi_oms is not None and oms > hi_oms:
            return f"För hög omsättning: {oms} kr (högst {hi_oms} kr)."
        if lo_oms is not None and oms < lo_oms:
            return f"För låg omsättning: {oms} kr (minst {lo_oms} kr)."
    return None


_VD_ROLLER = ("verkställande direktör", "vd", "extern verkställande direktör")


def vd_namn(b: dict[str, Any]) -> str | None:
    """VD enligt registret, eller None. Bara VD, aldrig en ledamot."""
    return next((p["namn"] for p in b.get("personer") or [] if p["roll"].casefold() in _VD_ROLLER), None)


def _kodpoang(b: dict[str, Any], icp: dict[str, Any], profil: dict[str, Any] | None) -> float:
    """Rangordningen utan Jev: hur väl det KÄNDA matchar kundens målgrupp."""
    p = profil or {}
    poang = 0.0
    # Bara bolagsfakta: merinfos kontaktuppgifter väger inte (filter, inte källa).
    poang += 1 if vd_namn(b) else 0
    lo, hi = _intervall(icp, profil)
    if isinstance(b.get("anstallda"), int) and (lo is not None or hi is not None):
        poang += 1
    poang += 1 if b.get("website") else 0
    poang += 0.5 if (b.get("omsattning") or 0) > 0 else 0
    onskat = " ".join([*(icp.get("must_have") or []), *(k.get("text", "") for k in p.get("kriterier") or [])])
    text = _norm(f"{b.get('verksamhet') or ''} {b.get('sni_namn') or ''}")
    poang += min(3, sum(1 for s in set(_stammar(onskat)) if len(s) >= 4 and s in text))
    return poang


def till_kandidat(b: dict[str, Any], icp: dict[str, Any], profil: dict[str, Any] | None) -> dict[str, Any]:
    """Bolagssidan i hitta_bolag-formen, som resten av kedjan redan läser.
    Utan kontakt: den fylls av webbplatsen (Iris) eller VD-kontrollen (lista)."""
    webb = b.get("website")
    if webb and not webb.startswith("http"):
        webb = f"https://{webb}"
    return {
        "company_name": b["company_name"],
        "website": webb,
        "orgnr": b.get("orgnr"),
        "ort": b.get("ort"),
        "postnr": b.get("postnr"),
        # Webbpoolens fördelning efter län (migration 108).
        "lan": b.get("lan"),
        "contact_name": None,
        "contact_role": None,
        "contact_phone": None,
        "contact_email": None,
        "contact_level": None,
        "contact_form_url": None,
        "vd_namn": vd_namn(b),
        "anstallda": b.get("anstallda"),
        "omsattning": b.get("omsattning"),
        "sni": b.get("sni"),
        # INV-DATA-001: varifrån uppgiften kom — bolagssidan, eller
        # allabolags sökträff (sources/allabolag.py, 2026-10-15).
        "source_name": "allabolag" if _fran_allabolag(b) else "merinfo",
        "source_url": b.get("url"),
        "signal": "bransch" if b.get("sni_namn") else None,
        "signal_detalj": b.get("sni_namn"),
        "verksamhet": b.get("verksamhet"),
        # Bara för listspåret (Antons beslut 2026-10-05); blir aldrig ett
        # Iris-leads kontakt.
        "_ensam_vd_telefon": ensam_vd_telefon(b),
        # Bolagsnivå, för fördelningen efter kontaktsökningen (Antons regler
        # 13 och 15, 2026-10-07): registrets bolags-e-post räcker för Iris,
        # och bolagsnumret för ringlistan när VD är namngiven.
        "_epost": b.get("epost"),
        "_telefon": b.get("telefon"),
        "_bolagsform": b.get("bolagsform"),
    }


async def sok(
    icp: dict[str, Any],
    antal: int,
    *,
    uteslut: set[str] | frozenset[str] = frozenset(),
    profil: dict[str, Any] | None = None,
    puls: Callable[[], Awaitable[Any]] | None = None,
    lage: str = "iris",
    listspar: list[dict[str, Any]] | None = None,
    bred: bool = False,
    bortval: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]] | None:
    """Antons arbetsflöde: bransch → län/kommun → listsidor → bolagssidor →
    filter på bolagsfakta → Jev mot kundens kriterier (första filtret) →
    rangordning → webbplats (Iris) eller VD-kontakt (lista) → de `antal`
    bästa.

    None = målgruppen gick inte att översätta till merinfos träd (anroparen
    faller tillbaka på den gamla kedjan). [] = översatt, men inget bolag
    klarade filtret och steget efter — ett ärligt nej, ingen utfyllnad.

    `bred=True` (sista skyddsnätet i discovery.hitta_bolag): sök i de breda
    B2B-branscherna i kundens område oavsett branschord.

    `bortval`: registerbolag som filtret eller Jev fällde, med skäl. Körningen
    lägger dem i tratten så att nästa sökrunda inte prövar dem igen (main
    2026-10-22: utan dem bedömde varje runda samma fällda bolag från sida 1,
    nådde taket på granskade och slutade på 18 av 200).

    Hämtningen går via allabolag när `register()` säger det (2026-10-15):
    sökorden är kundens egna ord, varje kommun och län en egen sökning,
    listraden är redan hela bolaget och inget räknas mot kredittaket."""
    from . import allabolag

    p = profil or {}
    via_allabolag = register() == "allabolag"
    branschord = list(dict.fromkeys([*(icp.get("industries") or []), *(p.get("branscher") or [])]))
    if via_allabolag:
        branscher = allabolag.valj_termer(branschord, malgrupp=p.get("malgrupp"))
    else:
        branscher = valj_branscher(branschord)
        if not branscher and p.get("malgrupp"):
            branscher = valj_branscher([p["malgrupp"]])
    if bred or (not branscher and ar_generisk_bransch(branschord)):
        logger.info("merinfo: bred B2B-sökning (branschord=%s, bred=%s).", branschord, bred)
        branscher = list(allabolag.BRED_B2B if via_allabolag else BRED_B2B)
    # Regionnycklarna (icp.geo, app/leads/geo.py) är redan kommuner i
    # profilen; utan profil (listjobb som inte kunde läsa den) expanderas de
    # här, annars blev "goteborg" bara staden i stället för området.
    from ..geo import REGIONER

    geo = [
        *(icp.get("geography") or []),
        *(k.namn for n in (icp.get("geo") or []) if n in REGIONER for k in REGIONER[n].kommuner),
        *(p.get("kommuner") or []),
        *(p.get("omraden") or []),
    ]
    geo = list(dict.fromkeys(geo))
    platser = allabolag.valj_filter(geo) if via_allabolag else valj_platser(geo)
    if not branscher or platser is None:
        logger.info("merinfo: målgruppen gick inte att översätta (branscher=%s, platser=%s).", branscher, platser)
        return None
    # allabolag: listsidorna är gratis och ingen bolagssida köps, så en
    # körning på 50 leads får bläddra hundratals bolag (Antons beställning
    # 2026-10-15: leverera beställt antal). merinfo behåller sina tak.
    max_listsidor = allabolag.MAX_LISTSIDOR if via_allabolag else MAX_LISTSIDOR
    max_bolag = allabolag.MAX_BOLAG if via_allabolag else MAX_BOLAGSSIDOR
    sokningar = [(b, pl) for b in branscher for pl in platser][: allabolag.MAX_SOKNINGAR if via_allabolag else 10]
    from .. import jev, sidhamtning
    from ..forfilter import ar_enskild_firma

    from .. import upptagna

    # Namn och orgnr (app/leads/upptagna.py): Iris-prospekt, listrader och
    # kundens CRM-kunder, så Iris och listorna aldrig hämtar samma bolag.
    sedda = upptagna.nycklar(uteslut)
    rader: list[dict[str, Any]] = []
    aktiva = list(sokningar)
    sida = 1
    gav_rader = False
    hamtfel = 0

    async def listsida(s: tuple[str, str | None]) -> list[dict[str, Any]]:
        nonlocal hamtfel
        if via_allabolag:
            bolag = await allabolag.sok_sida(s[0], s[1], sida)
            if bolag is None:
                hamtfel += 1
            return bolag or []
        md = await hamta(listsida_url(s[0], s[1], sida), fas="lista")
        return tolka_lista(md) if md else []

    async def fyll_rader(behov: int) -> None:
        """Listsidor tills `behov` rader väntar eller listorna är slut. Varje
        listsida är ett betalt anrop hos merinfo: loopen bryts så fort det
        räcker, i stället för att bläddra alla sökningar en sida djupare i
        onödan."""
        nonlocal sida, gav_rader
        while aktiva and len(rader) < behov and sida <= max_listsidor:
            for s in list(aktiva):
                if len(rader) >= behov:
                    return
                listrader = await listsida(s)
                if puls:
                    await puls()
                if not listrader:
                    aktiva.remove(s)
                    continue
                gav_rader = True
                for r in listrader:
                    if not r.get("company_name") or upptagna.upptagen(sedda, r["company_name"], r.get("orgnr")):
                        continue
                    sedda.add(upptagna.nyckel(r["company_name"]))
                    # Förfilter utan hämtning: en enskild firma fälls ändå av
                    # kontrollera(), och orgnr står redan på listraden.
                    # allabolag visar ingen enskild firmas orgnr, bara formen.
                    if ar_enskild_firma(r.get("orgnr")) or "enskild" in str(r.get("bolagsform") or "").casefold():
                        continue
                    rader.append(r)
            sida += 1

    async def granska(r: dict[str, Any]) -> dict[str, Any] | None:
        if via_allabolag:
            # Sökträffen ÄR bolaget (allabolag.tolka_traff): ingen bolagssida.
            return r
        md = await hamta(r["url"], fas="bolag")
        if puls:
            await puls()
        if not md:
            return None
        b = tolka_bolag(md, r["url"])
        b["orgnr"] = b["orgnr"] or r["orgnr"]
        return b

    # Jev frågas inte om webbkriterierna här: den har ingen sajt att titta på
    # än, och utslaget räknas i kod ur webbrevisionen under researchen.
    jev_profil = (
        {**profil, "kriterier": [k for k in profil.get("kriterier") or [] if k.get("belagg") != "webbsignal"]}
        if profil else None
    )

    grind = (profil or {}).get("malgruppsgrind") or None

    async def ranka(granskade: list[dict[str, Any]]) -> list[dict[str, Any]]:
        # Jev-bedömningarna körs samtidigt (2026-10-09): en i taget tog 2–3 s
        # styck, minuter per sökrunda. Ordningen avgörs av poängen nedan.
        sem = asyncio.Semaphore(SAMTIDIGA)

        async def bedom(b: dict[str, Any]) -> tuple[float, dict[str, Any]] | None:
            skal = kontrollera(b, icp, profil)
            if skal is not None:
                if bortval is not None:
                    bortval.append({"company_name": b.get("company_name"), "orgnr": b.get("orgnr"), "skal": skal})
                return None
            # Målgruppsgrinden (leads/malgruppsgrind.py, Sebbe 2026-12-15): SNI,
            # koncern, ägare och storlek ur bolagssidan, före Jev och research.
            # Gratis sidhämtning; ett fällt bolag kostar inget mer.
            flaggor: list[str] = []
            if grind and lage == "iris" and b.get("orgnr"):
                from .. import malgruppsgrind

                utslag, _fakta = await malgruppsgrind.prova_bolag(b["orgnr"], grind, kandidat=b)
                if utslag.fallt:
                    if bortval is not None:
                        bortval.append({"company_name": b.get("company_name"), "orgnr": b.get("orgnr"),
                                        "skal": utslag.text()})
                    return None
                flaggor = utslag.flaggor
            k = till_kandidat(b, icp, profil)
            if flaggor:
                k["malgrupp_flaggor"] = flaggor
            poang = _kodpoang(b, icp, profil)
            if jev_profil and jev.aktiv():
                async with sem:
                    triage = await jev.triage(
                        jev_profil, k, utdrag="\n".join(filter(None, [b.get("verksamhet"), b.get("sni_namn")])), signaler=[]
                    )
                if triage:
                    k["jev_triage"] = triage
                    if triage.get("beslut") == "fall":
                        if bortval is not None:
                            bortval.append({
                                "company_name": b.get("company_name"), "orgnr": b.get("orgnr"),
                                "skal": "; ".join(triage.get("fall_skal") or []) or "Jev: utanför kundens kriterier",
                                "jev": True,
                            })
                        return None
                    if isinstance(triage.get("fit"), (int, float)):
                        poang += 10 * triage["fit"]
            k["merinfo_poang"] = round(poang, 2)
            return poang, k

        rankade = [r for r in await asyncio.gather(*(bedom(b) for b in granskade)) if r]
        rankade.sort(key=lambda t: t[0], reverse=True)
        return [k for _, k in rankade]

    # I takt med behovet (plan 2026-10-05): bolagssidor för två kandidater per
    # saknat lead åt gången, och fler bara om omgången inte räckte. Tidigare
    # hämtades tre per beställt lead på en gång (upp till 90 sidor), och alla
    # filter kördes först efteråt.
    ut: list[dict[str, Any]] = []
    granskade_n = godkanda_n = 0
    # Försorteringen finns för att inte KÖPA bolagssidor för bolag utan sajt;
    # med allabolag köps ingen bolagssida.
    forsortera = lage == "iris" and sidhamtning._direkt_forst() and not via_allabolag
    from ..discovery import gissa_webbplats_via_head

    head_sem = asyncio.Semaphore(12)

    async def gissa(r: dict[str, Any]) -> None:
        if "_gissad" in r:
            return
        async with head_sem:
            try:
                r["_gissad"] = await gissa_webbplats_via_head(r["company_name"])
            except Exception:  # noqa: BLE001 — en gissning är bara en ordning
                r["_gissad"] = None

    while len(ut) < antal and granskade_n < max_bolag:
        behov = antal - len(ut)
        omgang = min(behov * 2, max_bolag - granskade_n)
        await fyll_rader(omgang * FORSORTERA if forsortera else omgang)
        if not rader:
            break
        if forsortera:
            pool = rader[: omgang * FORSORTERA]
            await asyncio.gather(*(gissa(r) for r in pool))
            # Stabil sortering: registrets ordning står kvar inom grupperna.
            pool.sort(key=lambda r: 0 if r.get("_gissad") else 1)
            rader[: len(pool)] = pool
        batch, rader[:] = rader[:omgang], rader[omgang:]
        granskade_n += len(batch)
        granskade = [b for b in await asyncio.gather(*(granska(r) for r in batch)) if b]
        rankade = await ranka(granskade)
        godkanda_n += len(rankade)
        ut += await _komplettera(
            rankade, behov, lage=lage, puls=puls, listspar=listspar,
            webbplats_kravs=(profil or {}).get("webbplats_kravs") is not False,
        )
        kontext = sidhamtning.aktuell()
        if kontext and kontext.slut and not via_allabolag:
            # allabolags sidor kostar inget, så taket för betalda register-
            # och researchsidor stoppar inte registret (2026-10-15).
            logger.info("merinfo: kredittaket (%d anrop) nått.", kontext.tak)
            break
        if kontext and lage == "iris" and kontext.webb_slut:
            # Fler bolagssidor vore betalda för bolag vars sajter inte kan
            # läsas i den här körningen; de prövas nästa körning (regel 12).
            logger.info("merinfo: taket för webbsidor (%d anrop) nått.", kontext.webb_tak)
            break
    if not gav_rader:
        # Sidorna gick inte att HÄMTA: kredittaket, slut på kredit hos
        # ScrapeGraph eller tjänsten nere (sidhamtning räknar det). Det är
        # inte "kunde inte tolka". Före 2026-10-06 gav även det None, och
        # körningen föll tillbaka på den öppna Gemini-sökningen, som hittade
        # på bolag.
        if via_allabolag:
            if hamtfel:
                from ..discovery import DiscoveryError

                raise DiscoveryError("Registret gick inte att läsa: allabolags sökresultat kunde inte hämtas.")
            logger.info("allabolag: inga träffar för %s.", sokningar)
            return None
        kontext = sidhamtning.aktuell()
        if kontext and kontext.slut:
            logger.info("merinfo: kredittaket (%d anrop) nått före första listraden.", kontext.tak)
            return []
        if kontext and kontext.tjanstefel:
            from ..discovery import DiscoveryError

            raise DiscoveryError("Registret gick inte att läsa: listsidorna kunde inte hämtas.")
        # Ingen sluggkombination gav en enda listrad: branschordet fanns inte
        # som lista hos merinfo. Det är "kunde inte tolka", inte "inga bolag".
        logger.info("merinfo: inga listrader för %s.", sokningar)
        return None
    logger.info(
        "register %s (%s): %d sökningar, %d bolag granskade, %d efter filter och Jev → %d levereras.",
        register(), lage, len(sokningar), granskade_n, godkanda_n, len(ut),
    )
    return ut


#: Hur många rangordnade bolag som provas per beställt lead i steget efter
#: filtret. Varje prov kan kosta ett webbplatsuppslag (ett grounded anrop).
PROV_PER_LEAD = 4

#: Bolag som bedöms (Jev) och kontaktsöks samtidigt. Sidhämtningen har sin
#: egen semafor mot ScrapeGraph; det här taket skonar Vertex och bolagens
#: egna sajter (2026-10-09: förut ett bolag i taget, minuter per sökrunda).
SAMTIDIGA = 6


#: Operatörer och e-posttjänster utöver discovery._PRIVATA_DOMÄNER: en
#: bolags-e-post där säger inget om bolagets webbplats.
_LEVERANTORSDOMANER = frozenset(
    {
        "telia.se", "comhem.se", "tele2.se", "bredband2.com", "bahnhof.se", "ownit.se", "glocalnet.net",
        "swipnet.se", "passagen.se", "home.se", "tiscali.se", "algonet.se", "telenor.se", "tre.se",
        "yahoo.com", "gmx.com", "gmx.se", "mail.com", "zoho.com",
    }
)


def _epostdomanens_sajt(epost: object) -> str | None:
    """https://<domän> ur registrets bolags-e-post, eller None för en privat
    adress eller en operatör."""
    from .. import discovery

    epost = str(epost or "").strip()
    if "@" not in epost or discovery.ar_privat_epost(epost):
        return None
    doman = discovery._epostdoman(epost)
    if doman in _LEVERANTORSDOMANER:
        return None
    url = f"https://{doman}"
    return url if discovery.webbplats_ar_bolagets(url) else None


#: "192 79 Sollentuna": postnummer och postort på en sajt.
_POSTADRESS = re.compile(r"\b(\d{3})\s?(\d{2})\s+([A-ZÅÄÖ][a-zåäöé]+(?:[ -][A-ZÅÄÖ][a-zåäöé]+)?)")


def adress_motsager_registret(text: str, k: dict[str, Any]) -> bool:
    """Säger sajtens egen adress att den hör till ett bolag på en annan ort än
    registrets? 2026-10-09: "Landin & Markström AB" i Piteå fick landin.se
    (en bilverkstad i Sollentuna) och "JM Utbildning & säkerhet AB" i
    Östersund en förarskola i Gävle; namnkontrollen godtog båda, och
    researchen valde sedan bort dem på geografin, med leadet förlorat.

    Motsägelse kräver en postadress på sidan och att ingen av dem stämmer:
    samma två första siffror i postnumret eller samma ort. Står registrets ort
    någonstans på sidan, eller finns ingen adress alls, godtas sajten."""
    ort = str(k.get("ort") or "").strip()
    postnr = re.sub(r"\D", "", str(k.get("postnr") or ""))
    if not text or not (ort or postnr):
        return False
    if ort and ort.casefold() in text.casefold():
        return False
    adresser = _POSTADRESS.findall(text)
    if not adresser:
        return False
    for a, b, stad in adresser:
        if postnr and (a + b)[:2] == postnr[:2]:
            return False
        if ort and stad.casefold() == ort.casefold():
            return False
    return True


async def _ligger_annorstades(url: str, k: dict[str, Any]) -> bool:
    """Startsidan läses (samma cache som kontaktsökningen, ingen extra
    kostnad när sajten ändå blir vald) och prövas mot registrets ort."""
    from .. import sidhamtning

    text, _fel, _via = await sidhamtning.hamta(url, fas="webb", direkt=True)
    if adress_motsager_registret(text or "", k):
        logger.info(
            "merinfo: %s har en adress på annan ort än %s (%s) — inte bolagets sajt.",
            url, k.get("company_name"), k.get("ort"),
        )
        return True
    return False


async def _webbplats(
    k: dict[str, Any], *, betald: bool = True, utom: frozenset[str] | set[str] = frozenset()
) -> str | None:
    """Bolagets webbplats, billigaste vägen först (Antons regel 12, 2026-10-07):

    1. registrets hemsida: bolagets egen uppgift, godtas utan namnmatchning
       (förut fällde matchningen registrets egen hemsida),
    2. domänen i registrets bolags-e-post, verifierad med HEAD,
    3. en gissad domän ur namnet, verifierad med HEAD,
    4. det betalda uppslaget (grounded Gemini), med namnmatchning.

    Steg 2–3 är gratis men gör riktiga anrop, så de körs bara när
    direkthämtningen är på (av i testsviten). `betald=False` hoppar över
    steg 4 (omklassningsskriptet). Platshållarkontrollen gör anroparen.

    `utom`: adresser som redan fällts för bolaget (namnkontrollen i
    _komplettera_iris, P8 2026-12-05). De prövas inte igen, så att nästa väg
    får sin chans i stället för att samma sajt returneras på nytt."""
    from .. import discovery, sidhamtning

    utom_norm = {discovery.normalisera_webbplats(u) for u in utom}

    def fri(url: str | None) -> bool:
        return bool(url) and discovery.normalisera_webbplats(url) not in utom_norm

    namn = k["company_name"]
    webb = k.get("website")
    if webb and discovery.webbplats_ar_bolagets(webb) and fri(webb):
        return webb if webb.startswith("http") else f"https://{webb}"
    if sidhamtning._direkt_forst():
        sajt = _epostdomanens_sajt(k.get("_epost"))
        if sajt:
            for url in (sajt, sajt.replace("https://", "https://www.", 1)):
                if fri(url) and await discovery._head_ok(url):
                    return url
        try:
            gissad = await discovery.gissa_webbplats_via_head(namn)
        except Exception:  # noqa: BLE001 — en gissning får inte fälla körningen
            gissad = None
        if (
            gissad and fri(gissad) and discovery.webbplats_ar_bolagets(gissad)
            and not await _ligger_annorstades(gissad, k)
        ):
            return gissad
    if not betald:
        return None
    # Efterkontrollen (efterkontroll._kontrollera, steg 3) söker inte om ett
    # bolag som körningen redan sökt: samma fråga två gånger kostar två gånger.
    k["_sokt"] = True
    try:
        webb = await discovery.sla_upp_webbplats(namn, geografi=k.get("ort"))
    except Exception:  # noqa: BLE001 — ett uppslag får inte fälla körningen
        logger.info("merinfo: webbplatsuppslaget för %s föll.", namn)
        return None
    if not webb or not discovery.webbplats_ar_bolagets(webb) or not fri(webb):
        return None
    if not discovery.webbplats_matchar_namn(namn, webb):
        return None
    webb = webb if webb.startswith("http") else f"https://{webb}"
    # Gissningen och uppslaget är namnmatchningar, inte registrets uppgift:
    # en sajt vars adress ligger på en annan ort är någon annans.
    if await _ligger_annorstades(webb, k):
        return None
    return webb


def ensam_vd_telefon(b: dict[str, Any]) -> str | None:
    """Registrets telefonnummer när VD är den enda personen i bolaget, annars
    None. Antons beslut 2026-10-05: då tillhör numret i praktiken VD (regel 5),
    och undantaget från regel 1 gäller bara då. Ensam = högst en anställd och
    ingen annan person med roll (suppleanter och revisorer räknas inte; de
    är aldrig kontakt och tolkas inte in i `personer`)."""
    vd = vd_namn(b)
    if not vd or not b.get("telefon"):
        return None
    if _fran_allabolag(b):
        # allabolags sökträff visar EN person, inte bolagets alla roller:
        # att VD är ensam går inte att se, och då gäller inte undantaget
        # (2026-10-15). Regel 15 (ringlistan) läser vd_namn, inte det här.
        return None
    if not isinstance(b.get("anstallda"), int) or b["anstallda"] > 1:
        return None
    if any(p["namn"].casefold() != vd.casefold() for p in b.get("personer") or []):
        return None
    return b["telefon"]


def _listrad(k: dict[str, Any], skal: str, *, spar: str = "ej_kvalificerad") -> dict[str, Any]:
    """Ett bolag som inte blir ett Iris-lead men hör hemma i en lista, så att
    kunden kan nå det med ett mer generellt erbjudande (Anton 2026-10-05:
    bolag utan sajt är pengar på bordet för en webbyrå)."""
    tel = k.get("_ensam_vd_telefon")
    return {
        **{f: k.get(f) for f in ("company_name", "website", "ort", "orgnr", "source_name", "source_url")},
        "contact_name": k.get("vd_namn") if tel else None,
        "contact_role": "VD" if tel else None,
        "contact_phone": tel,
        "contact_email": None,
        "contact_level": "named_role_match" if tel else None,
        "signal": "listspar",
        "signal_detalj": skal,
        "spar": spar,
        # Efterkontrollens spår (P8), när den kördes före placeringen.
        **({"kontaktspar": k["kontaktspar"]} if isinstance(k.get("kontaktspar"), dict) else {}),
    }


def ar_enskild(k: dict[str, Any]) -> bool:
    from ..forfilter import ar_enskild_firma

    return ar_enskild_firma(k.get("orgnr")) or "enskild" in str(k.get("_bolagsform") or "").casefold()


def registrets_epost(k: dict[str, Any]) -> str | None:
    """Registrets bolags-e-post när den duger som Iris-adress (regel 13)."""
    from .. import discovery

    epost = str(k.get("_epost") or "").strip().lower()
    if not epost or not discovery.ar_saljadress(epost) or discovery._ar_skrapadress(epost):
        return None
    return epost


def fordela(
    k: dict[str, Any], kontakt: dict[str, Any] | None, *, webbplats_kravs: bool = True
) -> tuple[str, str | None]:
    """Spåret efter kontaktsökningen, med skälet (Antons regler 12, 13, 15
    och 16, 2026-10-07). `k` är kandidaten med `website` satt till den
    webbplats som söktes (None utan sajt eller med en parkerad domän),
    `kontakt` svaret från discovery.hamta_person_kontakt.

    * "iris": en mejladress, från sajten eller registrets bolags-e-post.
    * "ring": ingen mejladress men sajtens publicerade telefon, eller
      registrets bolagsnummer och en VD namngiven i registret.
    * "prova_om": sökningen stoppades av sidtaket, eller sajten finns men
      inget kontaktsätt hittades på den. Varken lista eller uteslutning:
      bolaget prövas nästa körning (regel 12).
    * "ej_kvalificerad": enskild firma (NIX-spärren och MFL 19 §), registrets
      nummer utan namngiven VD och utan sajt, eller varken sajt, mejl eller
      telefon.

    Tolkning (orkestratorn 2026-10-08): regel 12 går före VD-kravet. En sajt
    vars enda kontaktsätt är en telefon hamnar på ringlistan även utan VD i
    registret: numret är bolagets eget publicerade. VD-kravet i regel 15
    gäller registrets nummer, som annars inte går att knyta till någon.

    `webbplats_kravs=False` (kundens val, profil.kundval; Sebbe 2026-10-30
    för Snajp): registrets bolags-e-post räcker för Iris även utan sajt.
    Researchen läser då registeruppgifterna som källmaterial
    (allabolag.registerfakta), så att bolaget inte faller på "Inget
    källmaterial" som 2026-10-15.

    Ren funktion: används av körningen (_komplettera) och av
    scripts/omklassa_listspar.py."""
    if ar_enskild(k):
        return "ej_kvalificerad", "Enskild firma (NIX-kontroll krävs)"
    kontakt = kontakt or {}
    if kontakt.get("tak") and not kontakt.get("contact_email"):
        return "prova_om", "Stoppad av sidtaket"
    # Iris kräver en webbplats (regel 10): researchen och ingången bygger på
    # bolagets egna sidor. Registrets bolags-e-post ensam gav Iris-leads utan
    # sajt sedan allabolag blev registret, och 9 av 11 föll i researchen på
    # "Inget källmaterial" (körningen 2026-10-15). Adressen räcker fortfarande
    # som KONTAKT när sajten finns (regel 13).
    if k.get("website") and (kontakt.get("contact_email") or registrets_epost(k)):
        return "iris", None
    if not webbplats_kravs and registrets_epost(k):
        return "iris", None
    if kontakt.get("contact_phone"):
        return "ring", None
    if k.get("_telefon") and (k.get("vd_namn") or k.get("_telefon_katalog")):
        # Katalogens nummer (leads/katalog.py) är bolagets publicerade, som
        # sajtens: det kräver ingen VD i registret (Anton 2026-10-10).
        return "ring", None
    if k.get("website"):
        return "prova_om", "Sajt utan hittad kontakt"
    if k.get("_telefon"):
        return "ej_kvalificerad", "Ingen namngiven VD"
    if registrets_epost(k):
        return "ej_kvalificerad", "Utan webbplats"
    return "ej_kvalificerad", "Inget kontaktsätt"


def iris_kandidat(k: dict[str, Any], kontakt: dict[str, Any] | None) -> dict[str, Any]:
    """Kandidaten på Iris-spåret. `kontakt_kalla` säger varifrån adressen kom
    (webbplats eller register): bara de två får ligga utanför bolagets domän
    (regel 13, se api/leads.py:_skapa_prospekt_ur_kandidat)."""
    kontakt = {f: v for f, v in (kontakt or {}).items() if f != "tak"}
    if kontakt.get("contact_email"):
        return {**k, **kontakt, "kontakt_kalla": "webbplats"}
    return {
        **k, **kontakt,
        "contact_email": registrets_epost(k),
        "contact_level": "role_address",
        "kontakt_kalla": "register",
    }


def ringrad(k: dict[str, Any], kontakt: dict[str, Any] | None) -> dict[str, Any]:
    """Prospektet på ringlistan (regel 15): VD ur registret (annars personen
    sajten nämner vid numret), bolagets telefon och antal anställda, så att
    säljaren vet att numret kan gå till någon annan. contact_level ur
    migration 058:s värden: 'named_role_match' när VD är namngiven,
    'role_address' när numret bara är bolagets växel."""
    kontakt = kontakt or {}
    telefon = kontakt.get("contact_phone") or k.get("_telefon")
    vd = k.get("vd_namn")
    # Registrets bolags-e-post följer med (P8, 2026-12-05): Svea Elresurser
    # stod i ringlistan utan adress fast registret hade den. Ringprospektet
    # skickas aldrig till (origin 'ring', ingen research), så adressen är
    # bara synlig för säljaren tills kunden klickar Gör till lead.
    epost = registrets_epost(k)
    return {
        **{f: k.get(f) for f in (
            "company_name", "website", "ort", "postnr", "orgnr", "anstallda", "omsattning", "sni",
            "source_name", "source_url", "jev_triage",
        )},
        "contact_name": vd or kontakt.get("contact_name"),
        "contact_role": "VD" if vd else kontakt.get("contact_role"),
        "contact_phone": telefon,
        "contact_email": epost,
        **({"kontakt_kalla": "register"} if epost else {}),
        "contact_level": "named_role_match" if vd else "role_address",
        "signal": "ring",
        "signal_detalj": (
            "Bara telefon, VD namngiven i registret" if vd
            else "Bara telefon på sajten" if kontakt.get("contact_phone")
            else "Bara telefon, bolagets nummer i hitta.se"
        ),
        "spar": "ring",
        **({"kontaktspar": k["kontaktspar"]} if isinstance(k.get("kontaktspar"), dict) else {}),
    }


async def _komplettera(
    rankade: list[dict[str, Any]], antal: int, *, lage: str, puls: Callable[[], Awaitable[Any]] | None,
    listspar: list[dict[str, Any]] | None = None, webbplats_kravs: bool = True,
) -> list[dict[str, Any]]:
    """Iris: kontaktsökningen på bolagets sajt och fördelningen efter den
    (fordela, Antons regler 12–16 2026-10-07). Bolagen på Iris-spåret
    returneras; ringlistan, ej kvalificerade och de som prövas om läggs i
    `listspar` med sitt spår, och körningen sparar dem när den är klar
    (api/leads.py:_spara_listspar). Ingen dyr research körs på dem.

    Lista: oförändrat VD-krav — VD:ns mejl eller telefon på sajten, eller
    ensam-VD-undantaget."""
    from .. import discovery

    ut: list[dict[str, Any]] = []
    if lage == "iris":
        return await _komplettera_iris(
            rankade, antal, puls=puls, listspar=listspar, webbplats_kravs=webbplats_kravs
        )
    for k in rankade[: max(antal, 1) * PROV_PER_LEAD]:
        if len(ut) >= antal:
            break
        if lage == "lista":
            if not k.get("vd_namn"):
                continue
            webb = await _webbplats(k)
            if puls:
                await puls()
            kontakt = await discovery.hamta_vd_kontakt(webb, k["vd_namn"]) if webb else None
            if kontakt:
                ut.append({**k, "website": webb, **kontakt, "contact_name": k["vd_namn"], "contact_role": "VD",
                           "contact_level": "named_role_match"})
            elif k.get("_ensam_vd_telefon"):
                skal = "VD är ensam i bolaget" if webb else "Ingen webbplats; VD är ensam i bolaget"
                ut.append({**_listrad({**k, "website": webb}, skal), "signal": None})
            continue
    return ut


async def _komplettera_iris(
    rankade: list[dict[str, Any]], antal: int, *, puls: Callable[[], Awaitable[Any]] | None,
    listspar: list[dict[str, Any]] | None, webbplats_kravs: bool = True,
) -> list[dict[str, Any]]:
    """Iris-spåret i `_komplettera`, SAMTIDIGT i omgångar om SAMTIDIGA
    bolag (2026-10-09). Förut ett bolag i taget: webbplatsuppslag,
    parkeringskontroll och kontaktsökning på flera sidor, 5–10 s per bolag.
    Fördelningen görs i rangordning efter varje omgång, och stoppet (nog
    många leads, webbtaket) prövas mellan omgångarna."""
    from .. import discovery, efterkontroll, katalog, sidhamtning
    from ..platshallare import AVVECKLAT, ar_platshallare

    async def sok(k: dict[str, Any]) -> tuple[dict[str, Any], str | None, dict[str, Any] | None, Any] | None:
        # Katalogen först: dess e-post kan ge webbplatsen (steg 2 i _webbplats).
        k = await katalog.berika(k)
        webb = await _webbplats(k)
        if puls:
            await puls()
        fallda: set[str] = set()
        while webb and not discovery.webbplats_matchar_namn(k["company_name"], webb):
            # Registrets hemsida kan vara kedjans eller koncernens (2026-10-15:
            # Thorneus Radio & TV -> giganten.se, Vitvaruspecialisten -> elon.se,
            # Mariedals Möbler -> mio.se). Bär varken domänen eller startsidan
            # bolagets namn är det inte bolagets sajt.
            from ..existens import styrk
            from ..webbsignal import mat_webbplats

            if not styrk({"company_name": k["company_name"], "website": webb}, await mat_webbplats(webb)):
                break
            # Namnfällningen avslutar inte sökningen (P8, 2026-12-05): Svea
            # Elresurser fick e-postdomänens sveahus.se, som fälldes, och blev
            # ringbolag utan sajt fast elresurser.se fanns. Nästa väg prövas,
            # utan de fällda adresserna, högst tre gånger.
            logger.info(
                "merinfo: %s fälldes på bolagsnamnet för %s; sökningen fortsätter.", webb, k["company_name"]
            )
            fallda.add(webb)
            webb = await _webbplats(k, utom=frozenset(fallda)) if len(fallda) < 3 else None
            if puls:
                await puls()
        parkerad = await ar_platshallare(webb) if webb else None
        if parkerad == AVVECKLAT:
            # Ett avvecklat bolag är inget lead i något spår (Anton 2026-10-08).
            return None
        k = {**k, "website": None if parkerad else webb}
        kontakt = (
            await discovery.hamta_person_kontakt(
                k["website"], k.get("vd_namn"), bolagsadress_racker=True, bolagsnamn=k.get("company_name")
            )
            if k["website"] else None
        )
        if efterkontroll.aktiv() and not ar_enskild(k):
            spar_fore, _skal = fordela(k, kontakt, webbplats_kravs=webbplats_kravs)
            if spar_fore in ("ring", "ej_kvalificerad"):
                # Efterkontrollen före placeringen (P8, planen 2026-12-04 avsnitt
                # 4 rad 3): delnamn, fler toppdomäner, sökningen och sajtens
                # kontaktsidor innan bolaget hamnar i ringlistan eller bland ej
                # kvalificerade. En mejladress här gör bolaget till Iris-kandidat
                # i samma runda och räknas mot beställningen (regel 24).
                fallda_nu = set(fallda) | ({webb} if webb and parkerad else set())
                k, kontakt, avvecklat = await efterkontroll.fore_placering(k, kontakt, fallda=fallda_nu)
                if avvecklat:
                    return None
                if k.get("website") and k["website"] != webb:
                    webb, parkerad = k["website"], None
        return k, webb, kontakt, parkerad

    ut: list[dict[str, Any]] = []
    prov = rankade[: max(antal, 1) * PROV_PER_LEAD]
    for start in range(0, len(prov), SAMTIDIGA):
        if len(ut) >= antal:
            break
        kontext = sidhamtning.aktuell()
        if kontext and kontext.webb_slut:
            # Resten prövas nästa körning: inget av dem skrivs till en lista
            # eller hamnar i uteslutningen (regel 12).
            break
        for svar in await asyncio.gather(*(sok(k) for k in prov[start:start + SAMTIDIGA])):
            if svar is None:
                continue
            k, webb, kontakt, parkerad = svar
            spar, skal = fordela(k, kontakt, webbplats_kravs=webbplats_kravs)
            if spar == "iris":
                if len(ut) < antal:
                    ut.append(iris_kandidat(k, kontakt))
                elif listspar is not None:
                    # Fler än behövs i den sista omgången: prövas nästa körning.
                    listspar.append({
                        **{f: k.get(f) for f in ("company_name", "orgnr", "website")},
                        "signal_detalj": "Fler än körningen behövde", "spar": "prova_om", "tak": False,
                    })
            elif listspar is None:
                continue
            elif spar == "ring":
                listspar.append(ringrad(k, kontakt))
            elif spar == "prova_om":
                listspar.append({
                    **{f: k.get(f) for f in ("company_name", "orgnr", "website")},
                    "signal_detalj": skal, "spar": spar, "tak": bool((kontakt or {}).get("tak")),
                })
            else:
                if parkerad:
                    skal = f"{skal}; parkerad domän ({parkerad})"
                # Ingen kontaktuppgift på raden: ett nummer utan namngiven VD, eller
                # en enskild firmas (NIX), hör inte hemma i en lista (regel 5, 15).
                listspar.append(_listrad({**k, "website": webb, "_ensam_vd_telefon": None}, skal or "Inget kontaktsätt"))
    return ut


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["taxonomi"]:
        data = asyncio.run(bygg_taxonomi())
        TAXONOMI_FIL.write_bytes(json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))
        print(f"{len(data['branscher'])} branscher, {len(data['lan'])} län, "
              f"{sum(len(l['kommuner']) for l in data['lan'])} kommuner -> {TAXONOMI_FIL.name}")
