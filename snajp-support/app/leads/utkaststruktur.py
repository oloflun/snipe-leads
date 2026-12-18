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


# ---------------------------------------------------------------------------
# Snajps egen form (Sebbe 2026-12-18, kväll)
#
# Sebbe skrev 90 utkast för hand med Claude i team@snajp.se och sa sedan:
# "Alla utskick som Iris gör framöver och som den har gjort ska ändras till
# precis dessa du har gjort, de blev riktigt bra." Formen gäller Snajps egna
# utskick om Iris och Supportagenten (`ar_snajps`), inte kundernas, och bara
# struktur A ("Dessa ska in på utskick val A … Ändringen ska bara ske på
# utskick A"). B är oförändrad. Ingen pilot, ingen demolänk och ingen
# bolagsfakta, bara bransch, argument, vad agenten gör och en fråga om 15
# minuter. Foten (org.nr, policy, avböj) står kvar som i alla utskick.
#
#   Hej Niklas,
#
#   Vi har kollat på hur företag arbetar inom byggnadssmide och
#   stålkonstruktioner. Där behövs det att man når entreprenören innan stomme
#   och smide handlas upp, och de projekten syns sällan förrän upphandlingen
#   redan är igång.
#
#   När vi arbetar med er hittar Iris, vår leadsagent, …
#
#   Har du 15 minuter nästa vecka för en kort genomgång?
# ---------------------------------------------------------------------------

#: Första stycket ordagrant så långt Sebbe skrev det ("Skriv istället 'Vi har
#: kollat på hur ni arbetar mot kunder inom (deras bransch). Där behövs det
#: (argument …)'"). Samma kväll ändrade han ingången: "ändra alla utskick så de
#: inte handlar om hur deras företag jobbar eller hur de jobbar mot kunder.
#: Skriv istället hur företag inom den branschen jobbar." Den gamla ingången
#: byts mot den nya i kod (`ny_snajpingang`, i hälsningspasset), så att inget
#: mejl i kön går ut med den.
SNAJP_INGANG = "Vi har kollat på hur företag arbetar inom"
SNAJP_GAMMAL_INGANG = "Vi har kollat på hur ni arbetar mot kunder inom"
SNAJP_ARGUMENT = "Där behövs det"
SNAJP_ANDRA = "När vi arbetar med er"
SNAJP_FRAGA = {
    "du": "Har du 15 minuter nästa vecka för en kort genomgång?",
    "ni": "Har ni 15 minuter nästa vecka för en kort genomgång?",
}
#: Brödtexten utan hälsningen: Sebbes 50 utkast hade 81–114 ord.
SNAJP_ORDTAK = 115
_SNAJP_INGANG = re.compile(r"\bvi\s+har\s+kollat\s+på\s+hur\s+företag\s+arbetar\s+inom\b", re.IGNORECASE)
_SNAJP_GAMMAL_INGANG = re.compile(r"\bVi\s+har\s+kollat\s+på\s+hur\s+ni\s+arbetar\s+mot\s+kunder\s+inom\b")
#: Ni, er och era i första stycket: det handlar om branschen, inte om dem.
_OM_DEM = re.compile(r"\b(?:ni|er|era|ert)\b", re.IGNORECASE)
_SNAJP_FRAGA = re.compile(r"\bhar\s+(?:du|ni)\s+15\s+minuter\s+nästa\s+vecka\b[^?]*\?\s*$", re.IGNORECASE)


def ny_snajpingang(text: str) -> str:
    """Den gamla ingången ("hur ni arbetar mot kunder inom") blir den nya
    ("hur företag arbetar inom"), ordagrant, i kod. Annan text rörs inte."""
    return _SNAJP_GAMMAL_INGANG.sub(SNAJP_INGANG, str(text or ""))


def ar_snajpform(text: str) -> bool:
    """Är mejlet skrivet i Snajps egen form? Ingången är det som känner igen
    den: ingen annan form börjar så."""
    return bool(_SNAJP_INGANG.search(text or ""))


def snajps_kunder() -> frozenset[str]:
    """Snajps egna avsändare (slug), samma som sändspärrarnas
    (`provperiod.KUNDER_STANDARD`, miljövariabeln AMNESPARR_KUNDER)."""
    import os

    from .provperiod import KUNDER_STANDARD

    ra = os.environ.get("AMNESPARR_KUNDER", KUNDER_STANDARD)
    return frozenset(d.strip() for d in ra.split(",") if d.strip())


async def ar_snajps(storage, tenant_id: str) -> bool:
    """Skickar kunden Snajps egna utskick? Snajps fasta id eller en slug i
    `snajps_kunder`. Kastar aldrig: ett läsfel ger False, alltså kundens
    vanliga form."""
    from ..config import SNAJP_TENANT_ID

    if str(tenant_id or "") == SNAJP_TENANT_ID:
        return True
    try:
        tenant = await storage.get_tenant(tenant_id) or {}
    except Exception:  # noqa: BLE001 — formvalet får inte fälla utkastet
        return False
    return bool(tenant.get("slug")) and tenant["slug"] in snajps_kunder()


#: Förebilderna är ett urval av Sebbes 50 utkast, ordagrant utom hälsningen.
#: De gäller riktiga branscher men inga namn: bolaget står aldrig i mejlet.
SNAJP_FOREBILDER: dict[str, tuple[str, ...]] = {
    "leads": (
        "Vi har kollat på hur företag arbetar inom ljud, ljus och scen för event. Där behövs det att "
        "man når arrangören medan eventet planeras, ofta månader innan, och inte när tekniken redan är bokad "
        "hos någon annan."
        "\n\nNär vi arbetar med er hittar Iris, vår leadsagent, företag och arrangörer som planerar "
        "konferenser, mässor och event, och skriver ett färdigt första mejl till var och en. Du godkänner "
        "varje mejl innan det skickas, och Iris följer sedan upp dem som inte svarar."
        "\n\nHar du 15 minuter nästa vecka för en kort genomgång?",
        "Vi har kollat på hur företag arbetar inom gardiner och solskydd. Där behövs det att man når "
        "kontor, hotell och fastighetsbolag när de renoverar, eftersom solskyddet bestäms tidigt i projektet "
        "och sällan byts förrän nästa ombyggnad."
        "\n\nNär vi arbetar med er hittar Iris, vår leadsagent, kontor, hotell och fastighetsbolag i "
        "Stockholm som renoverar eller flyttar in i nya lokaler, och skriver ett färdigt första mejl till var "
        "och en. Ni godkänner varje mejl innan det skickas, och Iris följer sedan upp dem som inte svarar."
        "\n\nHar ni 15 minuter nästa vecka för en kort genomgång?",
        "Vi har kollat på hur företag arbetar inom jaktelektronik via återförsäljare. Där behövs det "
        "fler butiker som tar in sortimentet, och varje butik behöver en egen kontakt i god tid före "
        "jaktsäsongen, när inköpen görs."
        "\n\nNär vi arbetar med er hittar Iris, vår leadsagent, jakt- och friluftsbutiker som ännu inte har "
        "ert sortiment, och skriver ett färdigt första mejl till var och en. Du godkänner varje mejl innan "
        "det skickas, och Iris följer sedan upp dem som inte svarar."
        "\n\nHar du 15 minuter nästa vecka för en kort genomgång?",
    ),
    "support": (
        "Vi har kollat på hur företag arbetar inom uthyrning av kajak och SUP. Där behövs det snabba "
        "svar under högsäsongen, när bokningsfrågorna kommer som mest samtidigt som hela personalen är ute "
        "på vattnet."
        "\n\nNär vi arbetar med er svarar vår Supportagent direkt på de frågor som återkommer, som bokning, "
        "vad som ingår, vilken nivå en tur kräver och hur företagsevent går till. Den svarar i chatt och mejl "
        "dygnet runt, utifrån er egen information, och lämnar över till någon av er när den inte säkert kan "
        "svara."
        "\n\nHar ni 15 minuter nästa vecka för en kort genomgång?",
        "Vi har kollat på hur företag arbetar inom värmepumpar. Där behövs det snabba svar till "
        "husägare som jämför flera installatörer samtidigt, och den som svarar först och tydligast får "
        "oftast jobbet."
        "\n\nNär vi arbetar med er svarar vår Supportagent direkt på frågorna som kommer in i chatt och mejl, "
        "som vilken pump som passar huset, hur en installation går till och när servicen ska göras. Den "
        "svarar dygnet runt, utifrån er egen information, och lämnar över frågor som kräver en bedömning "
        "till er, med kundens uppgifter samlade."
        "\n\nHar ni 15 minuter nästa vecka för en kort genomgång?",
        "Vi har kollat på hur företag arbetar inom symaskiner och sykurser. Där behövs det svar på "
        "vilken maskin som passar, service och kurstider, och de frågorna kommer ofta när butiken är stängd."
        "\n\nNär vi arbetar med er svarar vår Supportagent direkt på de frågor som återkommer, som vilken "
        "maskin som passar, när nästa kurs går, service och leveranser. Den svarar i chatt och mejl dygnet "
        "runt, utifrån er egen information, och lämnar över till någon i butiken när den inte säkert kan "
        "svara."
        "\n\nHar ni 15 minuter nästa vecka för en kort genomgång?",
    ),
}


def snajp_block(*, produkt: str | None, namngiven_: bool) -> str:
    """Promptblocket för Snajps egen form. Ersätter erbjudandeblocket och
    B-blocket: inget erbjudande, ingen pilot och ingen demo står i mejlet."""
    from .stilkontroll import produktslag

    leads = produktslag(produkt) != "support"
    tilltal = "du" if namngiven_ else "ni"
    agent = "Iris, vår leadsagent," if leads else "vår Supportagent"
    delar = [
        "## Mejlets form: Snajps egen (gäller före skrivstilens regler om ingång, avslut och längd)",
        "Mejlet har efter hälsningen exakt tre stycken med en tom rad emellan. Inget annat: ingen pilot, ingen "
        "rabatt, ingen demo, ingen länk och ingen mening om vem bolaget är eller vad de gör.",
        "\n### Första stycket: branschen och argumentet (två meningar)",
        f"Första meningen är ordagrant \"{SNAJP_INGANG} [deras bransch].\". Branschen ur researchen, så "
        "konkret att den bara passar dem (\"byggnadssmide och stålkonstruktioner\", \"djurfoder på "
        "prenumeration\", \"uthyrning av kajak och SUP\"), aldrig bara \"bygg\" eller \"handel\".",
        f"Andra meningen börjar ordagrant \"{SNAJP_ARGUMENT}\" (aldrig \"Där krävs det\", \"Där är det viktigt\" "
        "eller en annan variant) och är det skarpaste argumentet för "
        + (
            "Iris i just den branschen: NÄR och HUR deras kunder väljer leverantör, och varför man måste "
            "nå dem före det (\"innan upphandlingen\", \"när de renoverar\", \"före säsongen\", \"under "
            "första året, eftersom de flesta sedan behåller sin byrå i många år\")."
            if leads else
            "Supportagenten i just den branschen: NÄR deras kunders frågor kommer och vad ett sent svar "
            "kostar (\"under högsäsongen när personalen är ute\", \"kvällar när butiken är stängd\", \"den "
            "som inte får hjälp direkt avslutar hellre prenumerationen\")."
        )
        + " Ett sant och branschkunnigt påstående om hur branschen fungerar, inte om just dem: aldrig att de "
        "brister, missar eller inte hinner, och aldrig ett påstående om bolaget som inte står i researchen.",
        "Första stycket handlar om hur företag i branschen arbetar, aldrig om hur de själva arbetar eller "
        "arbetar mot sina kunder: inget \"ni\", \"er\" eller \"era\" i det stycket (\"man\", \"företagen\" "
        "eller \"kunderna\" i stället).",
        "\n### Andra stycket: vad agenten gör för just dem (två meningar)",
        f"Börjar ordagrant \"{SNAJP_ANDRA}\" och sedan "
        + (
            f"\"hittar {agent} [vilka sorters företag som kan bli deras kunder, så konkret som underlaget "
            "tillåter, gärna med ort], och skriver ett färdigt första mejl till var och en.\" Andra meningen: "
            f"\"{'Du' if namngiven_ else 'Ni'} godkänner varje mejl innan det skickas, och Iris följer sedan "
            "upp dem som inte svarar.\" Iris hittar FÖRETAG, aldrig privatpersoner, konsumenter eller "
            "hushåll."
            if leads else
            f"\"svarar {agent} direkt på [deras kunders återkommande frågor, uppräknade konkret för deras "
            "bransch].\" Andra meningen: \"Den svarar i chatt och mejl dygnet runt, utifrån er egen "
            "information, och lämnar över till [någon av er / någon i butiken] när den inte säkert kan svara.\""
        ),
        "\n### Tredje stycket: frågan",
        f"Ordagrant: \"{SNAJP_FRAGA[tilltal]}\" Mejlet slutar med den.",
        "\n### Tilltal",
        (
            "Mottagaren är namngiven: \"du\" till personen (\"Du godkänner\", \"Har du\"), och \"er\" om "
            "bolaget i andra stycket (\"När vi arbetar med er\", \"utifrån er egen information\"). Den "
            "blandningen är formen, inte ett fel. Första stycket tilltalar ingen."
            if namngiven_ else
            "Ingen namngiven mottagare: \"ni\" och \"er\" rakt igenom."
        ),
        "\n### Ämnesraden",
        "Tre till sex ord om det mejlet handlar om för just dem, utan bolagets och produktens namn: för Iris "
        "vilka nya kunder (\"Fler återförsäljare inom jakt\", \"Solskydd till kontor och hotell\"), för "
        "Supportagenten vilka frågor (\"Frågor om uthyrning och kurser\", \"Frågor om värmepumpar\").",
        f"\nHela brödtexten högst {SNAJP_ORDTAK - 10} ord.",
        "\n### Förebilder (brödtexten efter hälsningen)\n"
        "Följ dem i form och ton. Branscherna i dem gäller andra bolag: skriv aldrig av ett argument, hitta "
        "det som gäller just mottagarens bransch.\n"
        + "\n".join(f"- \"{e}\"" for e in SNAJP_FOREBILDER["leads" if leads else "support"]).replace("\n\n", " / "),
    ]
    return "\n".join(delar)


def snajpform_fynd(text: str, produkt: str | None) -> list[str]:
    """Det som skiljer ett utkast från Snajps egen form, som text till
    omskrivningen. Tom lista = formen hålls."""
    from .stilkontroll import produktslag

    stycken = [s.strip() for s in str(text or "").strip().split("\n\n") if s.strip()]
    if stycken and _HALSNINGSRAD.match(stycken[0].splitlines()[0]):
        _, *rest = stycken[0].splitlines()
        stycken = (["\n".join(rest).strip()] if "".join(rest).strip() else []) + stycken[1:]
    fynd: list[str] = []
    if not stycken or not stycken[0].startswith(SNAJP_INGANG):
        fynd.append(f"Form: första stycket ska börja ordagrant \"{SNAJP_INGANG} [deras bransch].\"")
    elif SNAJP_ARGUMENT not in stycken[0]:
        fynd.append(f"Form: andra meningen i första stycket ska börja \"{SNAJP_ARGUMENT}\" med branschens argument")
    if stycken and (traff := _OM_DEM.search(stycken[0])):
        fynd.append(
            f"Form: första stycket handlar om hur företag i branschen arbetar, inte om dem: inget "
            f"\"{traff.group(0)}\" där"
        )
    if len(stycken) != 3:
        fynd.append(f"Form: mejlet ska ha exakt tre stycken efter hälsningen, inte {len(stycken)}")
    if len(stycken) >= 2 and not stycken[1].startswith(SNAJP_ANDRA):
        fynd.append(f"Form: andra stycket ska börja \"{SNAJP_ANDRA}\" och säga vad agenten gör för dem")
    if stycken and not _SNAJP_FRAGA.search(stycken[-1]):
        fynd.append("Form: mejlet ska sluta med \"Har du/ni 15 minuter nästa vecka för en kort genomgång?\"")
    if re.search(r"https?://|www\.|\bdemo\b|\bpilot\w*|\brabatt\b", text or "", re.IGNORECASE):
        fynd.append("Form: ingen länk, demo, pilot eller rabatt i Snajps form")
    slag = produktslag(produkt)
    namn = "iris" if slag == "leads" else "supportagent"
    if slag and len(stycken) >= 2 and namn not in stycken[1].casefold():
        fynd.append(f"Form: andra stycket ska namnge {'Iris' if slag == 'leads' else 'Supportagenten'}")
    return fynd


def snajp_argument(text: str) -> str:
    """Meningen "Där behövs det …" ur ett mejl i Snajps form, eller ""."""
    traff = re.search(r"\bDär behövs det\b[^.?!]*[.?!]", text or "")
    return traff.group(0).strip() if traff else ""


#: Modellens omskrivningar av "Där behövs det" (provet i development
#: 2026-12-18: "Där krävs det", "Där är det avgörande med", "Där är det
#: viktigt att nå"). Sebbe skrev formen ordagrant; de vanliga varianterna rättas i kod.
_DAR_VARIANTER = (
    (re.compile(r"\bDär\s+krävs\s+det\s+"), "Där behövs det "),
    (re.compile(r"\bDär\s+är\s+det\s+(?:avgörande|viktigt|centralt|nödvändigt)\s+med\s+"), "Där behövs det "),
    (re.compile(r"\bDär\s+är\s+det\s+(?:avgörande|viktigt|centralt|nödvändigt)\s+att\s+nå\b"), "Där behövs det att man når"),
)


def med_snajpfraga(text: str, *, namngiven_: bool) -> str:
    """Sista stycket blir frågan i rätt tilltal, i kod: hälsningen kan ha
    rättats efter modellen (`tilltal.ratta_tilltal`). Och argumentet börjar
    "Där behövs det" när modellen skrivit en av de vanliga varianterna."""
    text = str(text or "")
    if SNAJP_ARGUMENT not in text:
        for monster, ersattning in _DAR_VARIANTER:
            text, antal = monster.subn(ersattning, text, count=1)
            if antal:
                break
    stycken = text.rstrip().split("\n\n")
    if stycken and _SNAJP_FRAGA.search(stycken[-1].strip()):
        stycken[-1] = SNAJP_FRAGA["du" if namngiven_ else "ni"]
    return "\n\n".join(stycken)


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
