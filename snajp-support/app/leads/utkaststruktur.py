"""Utkastets struktur: A (utförlig, dagens) eller B (kort och rakt på).

Sebbes beställning 2026-11-05: den som kör Iris väljer A eller B vid "Kör
Iris", och alla nya leads i körningen får sina första mejl i den strukturen.
Förebilden för B är ett engelskt mejl på tre rader: hälsning, en enda fråga
om ett konkret utfall ("If I could … would that be useful?"), signatur.

## Vad som skiljer B från A

- **A** är oförändrad: ingång, produkt, erbjudande, inbjudan (facit
  2026-10-16, INV-LEADS-UTKAST-002, och formen i `erbjudanden.FORMER`).
- **B** är hälsningen, ett kort stycke om dem och om vad agenten är, och en
  fråga om produktens utfall för dem. Mejlet SLUTAR med frågan, och
  erbjudandet (piloten) står bara i ungefär vart tredje B-mejl
  (`med_erbjudande`). Reglerna "aldrig sluta med en fråga" och "piloten i
  varje mejl" gäller A, inte B (Sebbe 2026-11-05: "gäller bara en förändring
  i nya B").

## Presentationen före frågan (Sebbe 2026-12-18)

Fram till 2026-12-18 var B ofta bara frågan: "Om vår agent Iris kunde hitta
… skulle det vara till nytta för er?". Mottagaren fick aldrig veta vad Iris
är, och Falafel Alshaam svarade "Hur menar du?". Sebbe: frågan ska stå kvar,
"men kanske ett stycke ovan om det företaget och att Iris tar fram nya
kunder åt er". Varje B-mejl har sedan dess ett första stycke med (1) en
konkret, sann sak om just dem ur researchen och (2) vem som skriver och vad
agenten gör, i en eller två meningar, och sedan frågan i eget stycke.
Stilgrinden fäller ett B-mejl utan stycket (`b_utan_presentation`).

Samma dag, andra varvet (Björkö Bygg fick "Jonas Selén på Björkö bygg
arbetar med byggprojekt i Göteborg"): stycket konstaterar aldrig vad de gör
och talar aldrig om dem i tredje person. Det börjar i deras arbete och knyter
det till agenten ("När ni är ute på servicejobben kan det ta mycket tid från
försäljningen. Vi på Snajp har en AI-agent, Iris, som under tiden …").
Stilgrinden fäller `tredje_person` i alla mejl och `b_konstaterande_ingang`
i B.

## Utfallet frågan bygger på

Kundens korta utfall per produkt (`erbjudanden.kort_utfall`, t.ex. Snajps
"40–50 nya företag i veckan som passar er …"). Utan det bygger frågan på
produktens nytta. Utfallet går in i faktagrindens underlag, så att dess
siffror får stå i mejlet men inga andra.

## Var valet bor

Körningens tillstånd (`k["struktur"]`), varje barnjobbs nyttolast, och
utkastets agent_runs-post (`{"step": "struktur"}`), så att "Skapa om utkast"
skriver om ett B-mejl som B (`tidigare`).
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Literal

#: "eget" är ett upplägg kunden byggt själv (planen P6, app/leads/upplagg.py).
#: Det väljs aldrig med `normalisera`: bara ett upplägg ur tabellen ger det.
Struktur = Literal["a", "b", "eget"]
STRUKTURER: tuple[str, ...] = ("a", "b", "eget")
STANDARD: Struktur = "a"
#: Postens nyckel i utkastets step_log (samma form som kodgrindarna).
LOGGSTEG = "struktur"

#: Brödtextens tak i B, hälsningen oräknad. Förebilden är 20 ord; 60 ger
#: plats åt den korta ingången och en erbjudandemening. Prövas i
#: stilkontrollen, som äger talet.
from .stilkontroll import MAX_ORD_B  # noqa: E402


def normalisera(varde: Any) -> Struktur:
    """Okänt eller saknat värde = A, så att gamla jobb och klienter som inte
    skickar fältet beter sig exakt som förut."""
    return "b" if str(varde or "").strip().casefold() == "b" else "a"


def med_erbjudande(tenant_id: str, prospect_id: str | None) -> bool:
    """Står erbjudandet i just det här B-mejlet? Ungefär vart tredje,
    deterministiskt per prospekt så att ett omskrivet utkast behåller sin
    variant (samma skäl som erbjudandearmarna i `erbjudanden.tilldela`)."""
    digest = hashlib.sha256(f"struktur_b:{tenant_id}:{prospect_id}".encode("utf-8")).digest()
    return digest[0] % 3 == 0


def med_ingang(tenant_id: str, prospect_id: str | None) -> bool:
    """Bär B-mejlet ett stycke om dem före frågan? Alltid sedan 2026-12-18
    (Sebbe): utan det förstod mottagaren inte vad mejlet gällde. Förut hälften
    av mejlen utan erbjudandet. Signaturen står kvar för anroparna."""
    return True


_HANDLING = re.compile(r"\s*Handling:.*$", re.IGNORECASE | re.DOTALL)


def kort_villkor(villkor: str | None) -> str:
    """Erbjudandet i B: villkorens första mening, utan dess "Handling".
    B:s handling är frågan, och villkorens övriga siffror (provperiodens längd, upp
    till 50 %) gjorde B-mejlet i provet 2026-11-05 lika långt som A. Det som
    står här är också det stilgrinden kräver ska stå kvar i mejlet."""
    text = _HANDLING.sub("", (villkor or "").strip())
    forsta = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0].strip()
    return forsta


#: Förebilderna (Sebbe 2026-11-05: "alla utskick ska utgå från de du skrev som
#: exempel, för både leads och support"). Tre per agent: bara frågan, en rad
#: om dem före frågan, och med erbjudandet. Bolagsdetaljerna gäller påhittade
#: bolag och ska bytas mot mottagarens; formen och tonen är det som följs.
#: Hälsningen och signaturen läggs på i kod och står därför inte här.
FOREBILDER: dict[str | None, tuple[str, ...]] = {
    # Sebbe 2026-12-18: frågan står kvar, men först ett stycke om dem och om
    # vad agenten är. Bolagen är påhittade; formen är det som följs. "\n\n"
    # är stycket.
    # Sebbe 2026-12-18, andra varvet (Björkö Bygg): ingången konstaterar
    # aldrig vad de gör ("Ni levererar …", "X arbetar med …"), den börjar i
    # deras arbete och knyter det till agenten: "När ni …".
    "leads": (
        "När ni är ute på servicejobben hos fastighetsbolagen kan det ta mycket tid från försäljningen. "
        "Vi på Snajp har en AI-agent, Iris, som tar fram nya företagskunder åt er och skriver "
        "ett personligt första mejl till var och en, som ni godkänner innan något skickas."
        "\n\nOm Iris kunde ta fram 40–50 fastighetsbolag och föreningar i veckan som behöver "
        "ventilationsservice, skulle det vara till nytta för er?",
        "Medan ni bakar och kör ut till kontoren på morgonen kan Iris, vår AI-agent här på Snajp, leta "
        "upp fler företag som vill ha fikat levererat och skriva första mejlet till dem åt er."
        "\n\nOm Iris varje vecka tog fram kontor och konferensanläggningar i Göteborg som kan bli "
        "nya kunder, skulle det hjälpa er?",
        "Mellan era kurstillfällen blir det lätt kort om tid att hitta nästa företag att utbilda. Vi på "
        "Snajp har en AI-agent, Iris, som hittar nya företagskunder och skriver det första mejlet åt er. "
        "Den finns just nu i en kostnadsfri pilot för 20 företag."
        "\n\nOm Iris tog fram byggföretag i regionen som behöver utbilda sin personal, vore det "
        "intressant för er?",

        # Sebbe 2026-12-18: "Det är bra utskick. Behåll dessa och liknande. De
        # får vi svar på." Frågan som han skrev den, stycket före anpassat.
        "När ni står mitt i ett badrumsbygge är det sällan läge att leta efter nästa förening att "
        "renovera åt. Vi på Snajp har en AI-agent, Iris, som gör det åt er."
        "\n\nOm vår agent Iris kunde hitta och kvalificera nya kunder åt er, skriva det första mejlet "
        "till dem och följa upp dem, skulle det vara till nytta för er?",
    ),
    "support": (
        "När ni har maskinerna ute hos kunderna kommer frågorna om lediga datum och priser ändå hela "
        "dagen. Vi på Snajp har en Supportagent som svarar på dem direkt i chatten och mejlen, utifrån er "
        "egen information, och lämnar över när den inte är säker."
        "\n\nOm den svarade på frågorna om lediga datum och priser dygnet runt, skulle det frigöra "
        "tid för er?",
        "Medan ni står i kurslokalen kommer frågorna om datum och intyg in i mejlen. Vi på Snajp har en "
        "Supportagent som svarar kunderna utifrån er egen information, även kvällar och helger."
        "\n\nOm den tog frågorna om datum och intyg i chatten och mejlen, skulle det vara användbart?",
        "När ni plockar och packar ordrarna kan frågorna om storlekar och leveranser ta mycket tid. Vi på "
        "Snajp har en Supportagent, just nu i en kostnadsfri pilot för 20 företag, som svarar på sådana "
        "frågor utifrån er egen information."
        "\n\nOm den svarade era kunder direkt, även efter stängning, låter det som något för er?",
    ),
}


def forebilder(produkt: str | None) -> tuple[str, ...]:
    """Förebilderna för produktens slag (Snajps Iris eller Supportagent).
    En annan kunds produkt får inga: förebilderna handlar om Snajps agenter,
    och formreglerna räcker."""
    from .stilkontroll import produktslag

    return FOREBILDER.get(produktslag(produkt), ())


def block(
    *,
    produkt: str | None,
    nytta: str | None,
    utfall: str | None,
    villkor: str | None,
    ingang: bool = True,
    avsandare: str | None = None,
) -> str:
    """Promptblocket för struktur B, i utkaststeget och humanizern. Ersätter
    erbjudandeblocket i A. `villkor` = erbjudandets villkor när just det här
    mejlet ska bära erbjudandet (`med_erbjudande`), annars None. `avsandare`
    är kundens namn ("Snajp"), som presentationen bär. `ingang` står kvar för
    gamla anropare: stycket om dem finns alltid sedan 2026-12-18."""
    namn = (produkt or "produkten").split(",")[0].strip()
    # "Snajp AI Handelsbolag" har kortnamnet "Snajp AI"; "Vi på Snajp AI har en
    # AI-agent" säger AI två gånger.
    avs = re.sub(r"\s+AI$", "", (avsandare or "").strip())
    vi = f"Vi på {avs}" if avs else "Vi"
    grund = (utfall or "").strip() or (nytta or "").strip()
    from .stilkontroll import produktslag

    leads = produktslag(produkt) != "support"
    delar = [
        "## Mejlets struktur: B, kort, personligt och tydligt",
        "Mejlet är ett kort, personligt meddelande till just det här bolaget, inte ett säljmejl. Mottagaren "
        "ska efter tio sekunder veta vem som skriver, vad agenten är och vad den skulle göra för just dem. "
        "Sälj på det som är värt mest för just dem: den del av deras arbete agenten tar över. "
        "Det går före skrivstilens regler om ingång, stycken och avslut. Efter hälsningen, två stycken "
        "med en tom rad emellan:",
        "\n### Första stycket (två, högst tre meningar, högst 50 ord)",
        "(1) Börja i deras arbete och knyt det till agenten (Sebbe 2026-12-18). Första meningen börjar "
        "med \"När ni …\", \"Medan ni …\", \"Mitt i …\" eller \"Mellan …\" och tar en konkret sak de gör "
        "i vardagen ur researchen (tar_mest_tid_hos_dem, deras sidor): vilket arbete och för vilka kunder. "
        "Den säger vad som då får stå tillbaka, och det är det agenten tar hand om: "
        + ("att hitta och kontakta nästa kund, alltså försäljningen."
           if leads else "kundernas frågor, som kommer in medan de arbetar.")
        + " Konstatera aldrig vad de gör som ett eget påstående (\"Ni levererar …\", \"Ni arbetar med …\"): "
        "det vet de redan. Skriv aldrig om dem i tredje person: aldrig bolagets namn, en persons namn eller "
        "\"de\" som subjekt. Ingen kritik: aldrig att de brister, missar eller inte hinner, och aldrig vad "
        "de eller deras kunder kräver, förväntar sig, behöver eller måste. Ingen uppräkning av sortimentet. "
        "Påstå aldrig att något är nytt, växer, rekryterar eller öppnar om inte researchen säger det med "
        "en källa.",
        f"(2) Avsändaren och agenten: \"{vi} har …\" och vad {namn} gör åt dem i just det läget (får stå "
        "i samma mening som (1): \"… kan Iris, vår AI-agent här på Snajp, …\"), "
        + (
            "konkret för dem: tar fram nya företagskunder av den sort som passar dem och skriver ett "
            "personligt första mejl till var och en, som de godkänner innan något skickas."
            if leads else
            "konkret för dem: svarar på deras kunders återkommande frågor direkt, utifrån deras egen "
            "information, och lämnar över till en människa när den inte är säker."
        )
        + " Namnge agenten och säg att det är en AI-agent.",
    ]
    if villkor:
        delar.append(
            f"(3) Erbjudandet i EN kort mening ur villkoren nedan, där {namn} står före siffrorna "
            "(\"Den finns just nu i …\"), siffrorna oförändrade i sak. Inget annat ur villkoren."
        )
    delar.append(
        "\n### Andra stycket: frågan (en mening, högst 35 ord)\n"
        f"Om {namn} kunde ge dem utfallet nedan, översatt till deras verksamhet, skulle det vara till "
        "nytta (eller användbart, intressant) för dem? Frågan bär en konkret detalj om just dem, till "
        "exempel vilka sorters "
        + ("företag som kan bli deras kunder (\"40–50 restauranger och caféer i Göteborg\" i stället "
           "för \"40–50 nya företag som passar er\"). Detaljen får aldrig ändra vad produkten gör: Iris "
           "hittar FÖRETAG. Aldrig privatpersoner, konsumenter, entusiaster, hushåll, uppdrag eller "
           "projekt. Säljer bolaget bara till privatpersoner finns ingen sådan fråga att ställa: skriv då "
           "hellre om något annat de gör för företag, och hitta aldrig på det."
           if leads else
           "frågor deras kunder har (\"lediga datum och priser\")."
        )
        + " Har första stycket redan sagt vilka kunder det gäller får frågan ha den allmänna form som "
        "fått svar (\"hitta och kvalificera nya kunder åt er, skriva det första mejlet till dem och följa "
        "upp dem\"), om utfallet nedan säger det. Skriv inte bolagsnamnet i frågan: \"för er\" eller "
        "\"för dig\" räcker. Frågan upprepar inte första stycket ordagrant."
    )
    delar.append(
        "\nMejlet SLUTAR med frågan. Ingen inbjudan efter den, ingen länk och ingen bokning: en länk till "
        "demon läggs på i kod efter frågan. "
        + ("" if villkor else "Inget erbjudande, ingen pilot och ingen rabatt i det här mejlet. ")
        + f"Hela brödtexten högst {MAX_ORD_B} ord."
    )
    delar.append(
        "\n### Ämnesraden\n"
        "Skriv den för just dem: tre till sju ord, högst 60 tecken, om vad de vinner, med en konkret "
        "detalj ur mejlet (vilka kunder, orten, vad de gör), så att de tänker \"det här gäller oss\". "
        "Det ämnesraden säger ska förklaras i mejlet. Aldrig bolagets namn eller produktens namn, aldrig "
        "tidsord eller händelser som inte står i mejlet (nyheten, färsk, just nu, rekryterar, växer, "
        "expanderar, redo att köpa), aldrig våra egna ord (prospektering, pipeline, leads, leadlistor, "
        "säljteam, research, effektivisering), inget utropstecken och ingen punkt sist. Stor bokstav "
        "först och på ortnamn, som i en vanlig mening. "
        "Formen, för andra bolag än mottagaren: \"Fler kontor som vill ha fikat levererat\", "
        "\"Nya fastighetskunder i Västerbotten\", \"Frågorna om lediga datum, besvarade direkt\"."
    )
    delar.append(
        f"\n### Utfallet frågan bygger på\n{grund or 'Det som står om produkten i produktlistan.'}\n"
        "Översätt det till just dem, skriv det aldrig ordagrant. Lova inget utöver det här och "
        "produktens nytta: siffror som inte står här eller i villkoren skrivs aldrig."
    )
    exempel = forebilder(produkt)
    if exempel:
        delar.append(
            "\n### Förebilder (brödtexten efter hälsningen)\n"
            "Mejlet utgår från de här förebilderna: samma längd, ton och rörelse, anpassat till just "
            "mottagarens verksamhet ur researchen. Bolagen i dem är påhittade; deras detaljer (ventilation, "
            "kaffe, kurser) skrivs aldrig om de inte stämmer för mottagaren, och ingen mening skrivs av. "
            "Bryggan och orden runt den (\"kan det ta mycket tid\", \"under tiden\") är exempel: välj den "
            "brygga och de ord som passar just deras arbete, så att två mejl aldrig låter likadant "
            "(provet i development 2026-12-18: sex av åtta skrev samma två fraser).\n"
            + "\n".join(f"- \"{e}\"" for e in exempel).replace("\n\n", " / ")
        )
    if villkor:
        delar.append(f"\n### Villkor för erbjudandet\n{villkor.strip()}")
    return "\n".join(delar)


def har_presentation(text: str, produkt: str | None) -> bool:
    """Står agenten och vad den är i ett stycke före frågan? (Sebbe
    2026-12-18). Brödtexten utan hälsningsrad; frågan är sista stycket."""
    rader = [r.strip() for r in str(text or "").strip().splitlines()]
    if rader and _HALSNINGSRAD.match(rader[0] or ""):
        rader = rader[1:]
    stycken = [s.strip() for s in "\n".join(rader).split("\n\n") if s.strip()]
    if len(stycken) < 2:
        # Ett enda stycke: presentationen godtas bara när mer än frågan står där.
        meningar = re.split(r"(?<=[.!?])\s+", stycken[0]) if stycken else []
        fore = " ".join(meningar[:-1])
    else:
        fore = " ".join(stycken[:-1])
    stam = (produkt or "").split(",")[0].strip().casefold()[:5]
    if not fore or not stam:
        return False
    return stam in fore.casefold() and bool(re.search(r"\b(ai|\w*agent\w*)\b", fore, re.IGNORECASE))


#: Privatpersoner i ett Iris-mejl (Sebbe 2026-12-18): Sigge Cykel fick "nya
#: cykelentusiaster i Vällingby", Hundsamvaro "hudvårdsprodukter". Iris hittar
#: företag; att erbjuda en butik privatpersoner är både fel produkt och en
#: GDPR-fråga.
_PRIVATPERSONER = re.compile(
    r"\b(?:privatperson\w*|privatkund\w*|konsument\w*|\w*entusiast\w*|hushåll\w*|villaägar\w*|"
    r"husägar\w*|familjer|hundägar\w*|bilägar\w*|patienter|motionär\w*|privata\s+kunder|"
    r"kunder\s+som\s+söker\s+\w*behandling\w*)\b",
    re.IGNORECASE,
)


def privatpersoner_i_iris(text: str, produkt: str | None) -> str | None:
    """Ordet som lovar privatpersoner i ett Iris-mejl, annars None."""
    from .stilkontroll import produktslag

    if produktslag(produkt) != "leads":
        return None
    traff = _PRIVATPERSONER.search(text or "")
    return traff.group(0) if traff else None


_HALSNINGSRAD = re.compile(r"^(hej|hejsan|hallå|hi|hello)\b[^.?!]*,?$", re.IGNORECASE)
_HALSNINGSFRAS = re.compile(r"^(vänliga|bästa|med vänlig|hälsningar|mvh|best|kind)\b", re.IGNORECASE)
#: Demoraden efter frågan (app/leads/demolank.py, läggs på i kod).
_DEMORAD = re.compile(r"^(länk till vår demo|here is a link to our demo)\b", re.IGNORECASE)


def ar_b(text: str) -> bool:
    """Är mejlet skrivet i struktur B? Brödtexten (utan hälsningsrad,
    hälsningsfras och demorad) är högst 110 ord (70 före 2026-12-18) och slutar med en fråga; ett A-mejl slutar
    aldrig med en fråga. Samma regel som `lib/leads/struktur.ts:arStrukturB`,
    för verktyg som läser köade utkast utan körningens spår
    (scripts/granska_utkast.py)."""
    rader = [r.strip() for r in str(text or "").strip().splitlines() if r.strip()]
    if rader and _HALSNINGSRAD.match(rader[0]):
        rader.pop(0)
    while rader and (_HALSNINGSFRAS.match(rader[-1]) or _DEMORAD.match(rader[-1]) or "/prova/" in rader[-1]):
        rader.pop()
    brod = " ".join(rader)
    return bool(brod) and brod.endswith("?") and len(brod.split()) <= 110


def _ordfoljd(text: str) -> list[str]:
    return re.findall(r"[0-9a-zåäöé–-]+", (text or "").casefold())


def utfall_ordagrant(text: str, utfall: str | None) -> bool:
    """Står kundens utfallstext ordagrant i mejlet? Då är frågan inte översatt
    till mottagaren (volymprovet 2026-11-05: "40–50 nya företag i veckan som
    passar er" i nästan varje B-mejl, med bara bolagsnamnet utbytt)."""
    ord_ = _ordfoljd(utfall or "")
    if len(ord_) < 5:
        return False
    hela = " ".join(_ordfoljd(text))
    return f" {' '.join(ord_)} " in f" {hela} "


#: Vad siffran i Iris-frågan får gälla: sorters företag. Bekräftelseprovet
#: 2026-11-05 lovade "40–50 nya byggprojekt" och "nya konsultuppdrag", och
#: volymprov fyra "nya kunder som söker hudvårdsbehandlingar" (privatpersoner).
_FEL_SAK = re.compile(
    r"\d+\s*[–-]\s*\d+\s+nya\s+(\w*projekt\w*|\w*uppdrag\w*|privatpersoner|kunder|konsumenter)\b",
    re.IGNORECASE,
)


def fel_sak_i_fragan(text: str, produkt: str | None) -> str | None:
    """Ordet efter siffran i ett Iris-mejl när det inte är en sorts företag
    ("byggprojekt", "uppdrag", "kunder"), annars None. Gäller bara Iris:
    Supportagentens fråga har ingen sådan siffra."""
    from .stilkontroll import produktslag

    if produktslag(produkt) != "leads":
        return None
    traff = _FEL_SAK.search(text or "")
    return traff.group(1) if traff else None


#: Iris produktmening i A som inte säger vilka kunder (provet 2026-11-06: fyra
#: av fem Iris-mejl i tredje varvet sa bara "nya företagskunder åt er"). Prövas
#: i kedjan och inte i stilkontrollen, som `utfall_ordagrant`: facit 2026-10-16
#: (Ö-Logistik) har just den meningen.
#: Provet 2026-11-07 (ingången som deras vardag): "Iris hittar 40–50 nya
#: företagskunder åt er varje vecka och …" och "… varje vecka som behöver era
#: produkter" i tre av sex Iris-mejl, utfallet avskrivet i stället för "fler
#: sådana" ur ingången som i förslag 1.
_GENERISK_IRIS = re.compile(
    r"\b(?:iris|den)\s+(?:hittar|tar\s+fram)\s+(?:och\s+kvalificerar\s+)?(?:\d+\s*[–-]\s*\d+\s+)?"
    r"(?:nya\s+|fler\s+)?(?:företags)?kunder"
    r"(?:\s+(?:åt\s+(?:er|dig)|varje\s+vecka|i\s+veckan|som\s+passar\s+(?:er|dig)"
    r"|som\s+behöver\s+(?:era|dina)\s+(?:produkter|tjänster)))*\s*(?:[,.]|och\b)",
    re.IGNORECASE,
)


def generisk_iris_mening(text: str, produkt: str | None) -> bool:
    """Säger Iris-mejlet bara "nya företagskunder (åt er)" utan vilka sorters?"""
    from .stilkontroll import produktslag

    return produktslag(produkt) == "leads" and bool(_GENERISK_IRIS.search(text or ""))


def loggpost(struktur: Struktur, *, med_erbjudande_: bool = False, med_ingang_: bool = False) -> dict[str, Any]:
    post: dict[str, Any] = {"step": LOGGSTEG, "struktur": struktur if struktur in STRUKTURER else STANDARD}
    if struktur == "b":
        post.update(erbjudande=med_erbjudande_, ingang=med_ingang_)
    return post


async def tidigare(storage, tenant_id: str, prospect_id: str) -> Struktur:
    """Strukturen leadets senaste utkast skrevs i, eller A. Läses ur
    utkastets agent_runs-post; kastar aldrig."""
    try:
        # I kundens omfång (INV-SEC-016): leadsjobbet är en kundväg.
        runs = await storage.list_agent_runs(
            tenant_id, agent_type="leads_outreach", prospect_id=prospect_id, limit=1
        )
    except Exception:  # noqa: BLE001 — ett läsfel ska ge dagens beteende, inte fälla jobbet
        return STANDARD
    if not runs:
        return STANDARD
    logg = runs[0].get("step_log")
    if isinstance(logg, str):
        import json

        try:
            logg = json.loads(logg)
        except ValueError:
            return STANDARD
    for post in logg if isinstance(logg, list) else []:
        if isinstance(post, dict) and post.get("step") == LOGGSTEG:
            return normalisera(post.get("struktur"))
    return STANDARD
