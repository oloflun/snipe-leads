"""Stilkontrollen: AI- och robotmarkörer i ett kallt mejl, i kod.

Skrivstilen (`agent-core/prompts/leads-skrivstil.md`) säger HUR mejlet ska
låta, och den når modellen i varje utkaststeg. En regel som bara står i en
prompt är en riktning, inte en garanti (samma läxa som gissningsgrinden), så
de markörer som går att känna igen mekaniskt prövas här efteråt:

  tankstreck i brödtext, "Jag ser/såg att", "vi har skapat/utvecklat",
  "X är en AI-agent som", effektivisera/effektivitet/optimera, "i dagens",
  superlativ om oss, utropstecken, två meningar i rad med samma första ord,
  meningar över 25 ord, kolonuppräkningar i löptext, en hälsningsfras
  skriven av modellen (signaturen läggs på i kod), ett mejl som slutar med en
  fråga i stället för en handling och en brödtext över 90 ord.

Batchkontrollen fångar regel 7: två mejl i samma körning får inte ha samma
ingång eller samma uppmaning.

Kontrollen FÄLLER inget. Ett fynd tvingar utkastet till mänsklig granskning
(`leads_tools._queue_outreach_draft_impl`), och skälet står på köposten så
att granskaren ser det. Resultatet har samma form som textkvalitetslagret
(`textkvalitet.Kontrollresultat`), och texten ändras aldrig.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

from ..textkvalitet import Anmarkning, Kontrollresultat
from .grounding_gate import _maska_idiom
from .text_delta import split_sentences

MAX_ORD = 25
#: Skrivstilen: 60–100 ord i brödtexten. Piloten och avslutet står i varje
#: mejl, men provkörningen 2026-10-25 gav 105–150 ord: för långt (Anton).
MAX_ORD_MEJL = 100
#: Struktur B (app/leads/utkaststruktur.py): kort och rakt på.
#: 90 sedan 2026-12-18 (Sebbe): B bär ett stycke om dem och om vad agenten
#: är före frågan, så att mottagaren förstår vad mejlet gäller. Förut 60, och
#: mejlet var ofta bara frågan ("Hur menar du?" från Falafel Alshaam).
MAX_ORD_B = 90
#: B:s fråga om utfallet är en enda mening (förebilden 27 ord). Med detaljen
#: om mottagaren som frågan ska bära blev den 33–37 ord i volymprovet
#: 2026-11-05; 40 fäller de verkligt långa utan att flagga varje anpassad fråga.
MAX_ORD_MENING_B = 40
#: Ingång som ställer krav på mottagaren i stället för att konstatera något: B
#: (volymprovet 2026-11-05) och A sedan förslag 1 (Anton 2026-11-06; provet
#: samma kväll: "… kräver att ni kontinuerligt når ut till nya företagskunder").
_KRAV_INGANG = re.compile(
    r"\b(?:kräver|behöver|måste|förutsätter)\b|\bför\s+att\s+driva\s+verksamheten\b", re.IGNORECASE
)
#: A fäller sedan 2026-11-07 bara krav riktade till dem ("kräver att ni …",
#: "ni behöver …"). Anton: förbuden gjorde ingången "väldigt generell och
#: opersonlig"; vad deras kunder behöver ("Era hyresgäster behöver svar om …")
#: är det konkreta i deras vardag som ingången ska säga. B behåller _KRAV_INGANG.
_KRAV_PA_DEM = re.compile(
    r"\b(?:kräver|förutsätter)\s+att\s+(?:ni|du)\b"
    r"|\b(?:ni|du)\s+(?:\w+\s+)?(?:behöver|måste)\b|\b(?:behöver|måste)\s+(?:ni|du)\b"
    r"|\bför\s+att\s+driva\s+verksamheten\b",
    re.IGNORECASE,
)
#: Bolagets verksamhetsbeskrivning som ingång (Anton 2026-11-07): "[Webbutiken]
#: erbjuder naturlig fotvård online …", "[Fastighetsbolaget] förvaltar
#: fastigheter …", sex av nio i provet samma dag, "exakt vad vi ville undvika
#: för länge sedan". A:s ingång skrivs till dem ("ni", deras kunder), så
#: bolagets namn bland ingångens första ord är fel. Namnordet är bolagsnamnets
#: första ord på minst tre bokstäver, inte bransch- eller bolagsformsorden.
_BOLAGSFORM = re.compile(r"\b(?:aktiebolag|ab|hb|kb|handelsbolag|publ)\b", re.IGNORECASE)
_EJ_NAMNORD = frozenset({"ni", "du", "er", "era", "ert", "din", "dina", "ditt", "de", "vi", "the", "och"})


def bolag_i_ingangen(text: str, bolag: str | None) -> str | None:
    """Bolagets namnord bland ingångens tre första ord, eller None."""
    ord_i_namn = [o for o in re.findall(r"[\wÅÄÖåäö]+", _BOLAGSFORM.sub(" ", bolag or "")) if len(o) >= 3]
    if not ord_i_namn or ord_i_namn[0].casefold() in _EJ_NAMNORD:
        return None
    meningar = _meningar(_brodtext(text))
    forsta = re.findall(r"[\wÅÄÖåäö]+", meningar[0])[:3] if meningar else []
    return next((o for o in forsta if o.casefold() == ord_i_namn[0].casefold()), None)


#: Mottagaren i tredje person (Sebbe 2026-12-18, Björkö Bygg): "Jonas Selén på
#: Björkö bygg arbetar med byggprojekt i Göteborg" till Jonas själv, och 25 av
#: 50 första mejl samma vecka öppnade "X arbetar med/erbjuder/säljer …". Mejlet
#: skrivs TILL dem; deras namn eller bolagets namn som subjekt i första meningen
#: är alltid fel, i varje struktur och i uppföljningarna.
_TREDJE_PERSON_VERB = (
    r"(?:arbetar|jobbar|erbjuder|är|säljer|levererar|utvecklar|hjälper|tillverkar|specialiserar|har|driver|"
    r"bygger|gör|utför|håller|förser|hyr|renoverar|installerar|projekterar|sysslar|verkar|finns|tar|ser|"
    r"skapar|producerar|importerar|distribuerar|förmedlar|vårdar|städar|transporterar|designar|konstruerar)"
)
_TREDJE_PERSON = re.compile(
    r"^(?P<namn>[A-ZÅÄÖÉ][\w&.'’-]*(?:\s+(?:&\s+)?[A-ZÅÄÖÉ0-9][\w&.'’-]*){0,4})"
    r"(?:\s+(?:på|hos|från|i)\s+[\w&.'’-]+(?:\s+[\w&.'’-]+){0,3}?)?\s+" + _TREDJE_PERSON_VERB + r"\b"
)
#: Ord som kan börja en mening till dem utan att vara ett namn.
_EJ_TREDJE_PERSON = frozenset({
    "när", "medan", "ni", "du", "er", "era", "ert", "din", "ditt", "dina", "vi", "jag", "om", "mitt", "mellan",
    "under", "varje", "så", "samtidigt", "i", "med", "hos", "det", "att", "som", "för", "efter", "inför",
    "utan", "tack", "en", "ett", "här", "den", "de", "alla", "många", "vad", "hur", "just", "iris", "snajp",
    "supportagenten", "vår", "våra", "vårt", "ute", "kunderna", "kunder", "frågorna", "dagarna", "ofta",
})
_INLEDANDE_HEJ = re.compile(r"^(?:hej|hejsan|hallå)\b[^,\n]*,\s*", re.IGNORECASE)


def tredje_person(text: str, bolag: str | None = None) -> str | None:
    """Början av första meningen när den talar OM mottagaren i tredje person
    ("Jonas Selén på Björkö bygg arbetar …", "Frigus säljer …"), annars None."""
    meningar = _meningar(_brodtext(text))
    if not meningar:
        return None
    forsta = _INLEDANDE_HEJ.sub("", meningar[0]).strip()
    traff = _TREDJE_PERSON.match(forsta)
    if traff and traff.group("namn").split()[0].casefold().strip(".,") not in _EJ_TREDJE_PERSON:
        return traff.group(0)
    namn = bolag_i_ingangen(forsta, bolag)
    return namn


#: B:s ingång (Sebbe 2026-12-18): "Utskicken får inte förklara självklara
#: påståenden som 'ni jobbar med blablabla' utan det ska vara 'När ni arbetar
#: med de här bitarna så skulle Iris …'". Första meningen börjar i deras
#: arbete och knyter det till agenten, med ett av de här leden först.
_BRYGGA = re.compile(
    r"^(?:när|medan|mitt\s+i|mellan|under|varje\s+gång|samtidigt\s+som|så\s+länge|ute\s+på|efter)\b",
    re.IGNORECASE,
)


def b_konstaterande_ingang(text: str) -> str | None:
    """Första meningen i ett B-mejl när den bara konstaterar något om dem
    ("Ni levererar …") i stället för att börja i deras arbete ("När ni …")."""
    meningar = _meningar(_brodtext(text))
    if len(meningar) < 2:
        return None
    forsta = _INLEDANDE_HEJ.sub("", meningar[0]).strip()
    # "När Footnet säljer …" är bryggan med bolaget som subjekt: den ska
    # handla om dem, i andra person.
    if _BRYGGA.match(forsta) and re.search(r"\b(?:ni|du|er|era|ert|dig|din|dina|ditt)\b", forsta, re.IGNORECASE):
        return None
    return forsta[:50]


_HALSNING = re.compile(
    r"^\s*(?:med\s+vänlig(?:a)?\s+hälsning(?:ar)?|vänliga\s+hälsningar|bästa\s+hälsningar|"
    r"hälsningar|mvh|ha\s+en\s+(?:bra|fin|trevlig)\s+(?:dag|helg))\b",
    re.IGNORECASE | re.MULTILINE,
)
_TILLTAL = re.compile(r"^\s*(?:hej|hejsan|hallå|goddag|god\s+morgon)\b[^.?!\n]*,?\s*$", re.IGNORECASE)
#: Foten (utskicksfot.bygg_fot) börjar med en egen rad "--".
_FOT = re.compile(r"^--\s*$", re.MULTILINE)

#: (kod, mönster, beskrivning). Beskrivningen är det granskaren läser.
_MARKORER: tuple[tuple[str, re.Pattern[str], str], ...] = (
    # Ett tankstreck i intervall ("15–20 minuter") står utan blanksteg och
    # träffas inte; ett med blanksteg runt sig är ett tankstreck i löptext.
    ("tankstreck", re.compile(r"—|\s[–-]\s"), "tankstreck i brödtexten"),
    # Skrivreglerna (granskningen 2026-10-09) förbjöd värderingen av bolaget,
    # men provet 2026-11-06 öppnade ändå "… visar ert engagemang för integritet",
    # och varvet efter "… visar ert kontinuerliga arbete med …".
    ("smicker", re.compile(
        r"\b(?:visar|vittnar\s+om)\s+(?:\w+\s+){0,3}(?:engagemang|passion|arbete|ambition\w*|kompetens|fokus)\b"
        r"|\bimponerande\b", re.IGNORECASE), "smicker eller värdering av dem"),
    ("jag_ser_att", re.compile(r"\bjag\s+(?:ser|såg|märkte|noterade|har\s+sett)\s+att\b", re.IGNORECASE),
     "börjar i vår iakttagelse (\"Jag ser att …\")"),
    ("vi_har_skapat", re.compile(r"\bvi\s+har\s+(?:skapat|utvecklat|byggt|tagit\s+fram)\b", re.IGNORECASE),
     "\"vi har skapat/utvecklat\""),
    ("ar_en_ai_agent", re.compile(r"\bär\s+en\s+(?:\w+\s+)?(?:AI-?\s?)?(?:agent|assistent)\s+som\b", re.IGNORECASE),
     "\"X är en AI-agent som …\""),
    # Undantaget (Sebbe 2026-10-29): att agenten effektiviserar just
    # prospekteringen eller kundhanteringen är budskapet i Snajps utskick, och
    # säger vad den gör. "Effektivisera arbetet" säger ingenting och fälls.
    ("effektivisera", re.compile(
        r"\b(?:effektivisera\w*\b(?!\s+(?:(?:er|din|ditt|era|dina|deras)\s+)?"
        r"(?:prospektering|kundhantering|support|kundtjänst|kundservice)\w*)|effektivitet\w*|optimera\w*)",
        re.IGNORECASE),
     "effektivisera/effektivitet/optimera"),
    ("i_dagens", re.compile(r"\bi\s+dagens\b", re.IGNORECASE), "\"i dagens …\""),
    ("utropstecken", re.compile(r"!"), "utropstecken"),
    # Omskrivningen 2026-10-29: "Vill ni testa Iris direkt i demon på
    # snajp.se/demo, eller svara på mejlet så bokar vi …" är en halv mening,
    # varken fråga eller inbjudan. "Vill du veta mer kan du titta på demon …"
    # har sin huvudsats och står kvar.
    ("halv_inbjudan",
     re.compile(r"(?:^|[.!?]\s+)vill\s+(?:ni|du)\s+(?:testa|titta|prova)\b(?:(?!\bkan\s+(?:ni|du)\b)(?:[^.?!]|\.(?=\S)))*,\s*eller\s+svara\b",
                re.IGNORECASE | re.MULTILINE),
     "avslutet är en halv mening (\"Vill ni testa …, eller svara …\"); skriv \"Vill ni testa själva finns demon på …, eller så svarar ni …\""),
    ("antagande_om_dem",
     re.compile(r"\b(?:kan\s+jag\s+tänka\s+mig|vet\s+jag\s+att|är\s+jag\s+säker\s+på|jag\s+utgår\s+från|jag\s+gissar)\b",
                re.IGNORECASE),
     "ett antagande om mottagaren"),
)
#: Ingången som mall (Anton 2026-10-12, två gånger): en allmän mening om
#: branschen med en etikett på ("För företag som ert …", "… som ni gör",
#: "liksom ni", "ett byggföretag som ert") läses som ett massutskick, oavsett
#: hur specifik resten är. De goda ingångarna (Witekk, Tingstad, Consenso) är
#: skrivna TILL mottagaren om deras verksamhet: "Med er roll inom …", "Att
#: hitta nya företagsuppdrag i Göteborg, parallellt med villor …".
_MALL_INGANG = re.compile(
    r"(?:\bför\s+(?:ett\s+|en\s+)?\w*(?:företag|bolag|byrå|firma|verksamhet)\w*\s+som\s+(?:ert|er|ditt|din|dig)\b"
    r"|\b(?:lik)?som\s+(?:ni|du)(?:\s+(?:gör|är|har|jobbar|arbetar))?\s*[,.]"
    r"|\bsom\s+(?:ert|er)\b"
    r"|\bi\s+er\s+(?:situation|bransch)\b"
    r"|\bför\s+er\s+som\b)",
    re.IGNORECASE,
)
#: En allmän ingång: "man", "den som" och "ett företag som" gör meningen till
#: en sanning om vem som helst. Ingången skrivs i andra person om just dem.
_GENERELL_INGANG = re.compile(
    r"(?:\bman\b|\bden\s+som\b|\bde\s+som\b|\b(?:ett|en)\s+\w*(?:företag|bolag|byrå|firma|verksamhet)\s+som\b"
    r"|\bföretag\s+i\s+er\b|\bmånga\s+\w*(?:företag|bolag)\b)",
    re.IGNORECASE,
)
#: Slentrianöppningen (Anton 2026-10-15): efter att "För företag som ert" och
#: "som ni gör" fälldes blev "Med er/ert/era …", "När ni …" och "Ni som …" de
#: nya mallorden, i mejl efter mejl. Ingången börjar i deras löfte eller i en
#: fråga till dem, aldrig i en av de här öppningarna.
#: "När …" gäller varje subjekt sedan provet 2026-11-06 (struktur A kortare):
#: "När ni …" blev "När Footnet säljer …" och "När Nälsta Bygg välkomnar …",
#: samma mall med bolagets namn, och ingången smälte ihop med produktmeningen.
_SLENTRIAN = re.compile(r"^(?:med\s+(?:er|ert|era|din|ditt|dina)|när|(?:ni|du)\s+som)\b", re.IGNORECASE)
#: Uppräkningen av deras utbud (Anton 2026-10-15: "en generisk upprabbling av
#: deras verksamhet"): "Med ert breda utbud av fordon, utrustning och service
#: för snöskotrar …", "Med er verksamhet som säljer båtar, motorer och
#: trailers …". En lista om tre led eller fler i ingångens första halva är en
#: återberättelse av sajten, inte en mening till dem; samma lista sist, i
#: momentet ("när kundfrågorna om båtar, motorer och trailers blir många",
#: Båtladan, Antons bästa utkast), är en detalj i spänningen och står kvar.
_UTBUD = re.compile(r"\b(?:bred(?:a|t)?\s+utbud|utbud\s+av|allt\s+från)\b", re.IGNORECASE)
_TRELEDSLISTA = re.compile(r"[\wåäöÅÄÖ-]+(?:\s+[\wåäöÅÄÖ-]+)?,\s+[\wåäöÅÄÖ-]+(?:\s+[\wåäöÅÄÖ-]+)?,?\s+(?:och|samt|eller)\s+[\wåäöÅÄÖ-]+")
#: Du och ni om samma mottagare (skrivreglerna: "blanda aldrig"). Båthuset
#: 2026-10-12: "Hej Monica" och "era kunder", sedan "du lägger" och "vi bokar
#: … åt er". Pronomenen som TILLTALAR, inte ägandeformen "er egen information".
_DU = re.compile(r"\b(?:du|dig)\b", re.IGNORECASE)
_NAMNGIVEN = re.compile(r"^\s*(?:hej|hejsan|hallå)\s+[A-ZÅÄÖ][\wåäöé-]+\s*[,!]", re.IGNORECASE)


def namngiven(text: str) -> bool:
    """Hälsar mejlet en namngiven mottagare ("Hej Per,")? Då är det du-form."""
    return bool(_NAMNGIVEN.match(text or ""))
_NI = re.compile(r"\bni\b|\båt\s+er\b|\bhos\s+er\b|\btill\s+er\b|\bert\b|\bera\b", re.IGNORECASE)
#: Mallord som omkörningen 2026-10-15 gav i fem av elva ingångar efter att
#: skrivstilen talat om bolagets "löfte": "… är ert löfte, men att svara på
#: återkommande kundfrågor tar tid från det arbetet". Löftet ska synas i deras
#: egna ord, inte benämnas; och "tar tid från det arbetet/kärnverksamheten"
#: kunde stå i vilket mejl som helst.
_MALLORD = re.compile(
    r"\b(?:ert|ditt|deras)\s+löfte\b|\blöfte\s+till\b|\bstår\s+(?:ni|du)\s+för\b|\bnågot\s+(?:ni|du)\s+står\s+för\b"
    r"|\btar\s+tid\s+från\s+(?:det\s+arbetet|det\s+(?:ni|du)\s+gör\s+bäst|er\s+kärn\w*|ert\s+kärn\w*)"
    r"|\bkärnverksamhet\w*|\bkärnuppdrag\w*|\båterkommande\s+(?:kund)?frågor\s+tar\s+tid\b"
    # Körningarna 2026-10-15/16 (189 utkast): "det är svårt att", "tar tid från
    # att" och "kräver fullt fokus" stod i fem till nio ingångar var.
    # ", inte på att hitta nästa …" är tillåtet igen sedan 2026-10-25 (Anton:
    # "helt okej om den förekommer ibland"), men bara med deras eget hantverk
    # som det de fokuserar på ("på måleriet"), aldrig ett allmänt "varje
    # projekt", och inte i varje mejl (samma_grepp i mot_andra).
    r"|\bdet\s+är\s+svårt\s+att\b|\bär\s+det\s+svårt\s+att\b"
    r"|\b(?:ta|tar)\s+tid\s+från\s+att\b|\bkräver\s+(?:fullt|ditt|ert)\s+fokus\b"
    r"|\b(?:fokus\w*|koncentrera\s+(?:er|dig))\s+på\s+(?:varje\s+(?:enskilt\s+)?(?:projekt|detalj)|projekt(?:et|en)?\b"
    r"|arbetet|uppdrag(?:et|en)?\b|verksamheten|jobbet|det\s+(?:ni|du)\s+gör)"
    r"|\bägna\s+(?:er|dig)\s+åt\s+(?:varje\s+(?:enskilt\s+)?projekt|projekt(?:et|en)?\b|arbetet|jobbet)"
    # "Att … är en balansgång" i 57 av 105 A-mejl 2026-11-01–06; ingången i
    # A är sedan Antons förslag 1 (2026-11-06) ett konstaterande om dem.
    r"|\bbalansgång\w*",
    re.IGNORECASE,
)
#: Fokusgreppet ("… kräver att ni kan fokusera på måleriet, inte på att hitta
#: nästa uppdrag"): rätt ibland, fel i varje mejl (Anton 2026-10-25; 5 av 12 i
#: provkörningen samma natt, och 4 av 11 i omkörningen med synonymer).
_FOKUSGREPP = re.compile(
    r"\b(?:fokus\w*\s+på|koncentrera\s+(?:er|dig)\s+på|ägna\s+(?:er|dig)\s+åt)\b", re.IGNORECASE
)


def fokusgrepp(text: str) -> bool:
    """Bär ingångens två första meningar fokusgreppet?"""
    return bool(_FOKUSGREPP.search(_ingangsstycke(text)))
#: Fler än så här av de senaste ingångarna i körningen får inte redan bära greppet.
FOKUSGREPP_TAK = 1
#: Avslutet som order (Anton 2026-10-25: "en svag CTA som läses som botmejl
#: och massutskick ... måste förbjudas helt"): sista meningen börjar med
#: "Svara", eller mejlet ber om ett citerat kodord ("svara 'pilot'"). "… eller
#: svara på mejlet så bokar vi en genomgång" mitt i en inbjudan är tillåtet.
_SVARA_ORDER = re.compile(r"^svara\b", re.IGNORECASE)
_SVARA_KODORD = re.compile(r"\bsvara\s+(?:med\s+)?[\"”“'‘’][^\"”“'‘’]{1,20}[\"”“'‘’]", re.IGNORECASE)
#: Ingången som kritik (Anton 2026-10-25): deras löfte ställt mot ett
#: misslyckande ("Du lovar …, men frågor … hinner sällan besvaras", "Ni lovar
#: … Men den tiden försvinner snabbt"). En utmaning i deras sorts arbete är
#: rätt; ett påstående om att just de brister träffar en öm tå.
_KRITISK_INGANG = re.compile(
    r"\b(?:ni|du)\s+lovar\b[^?]*\bmen\b"
    r"|\b(?:hinner|hinns|besvaras|blir)\s+(?:\w+\s+)?sällan\b|\bsällan\s+(?:hinner|hinns|besvaras)\b"
    r"|\bförsvinner\b|\bblir\s+(?:liggande|lidande)\b|\bhalkar\s+efter\b"
    # Sebbe 2026-10-29: "Era kunder förväntar sig snabb och kunnig hjälp …"
    # klankar ner på bolaget, och "Hur ska ni kunna hantera nya kunder
    # samtidigt som ni har mycket jobb" är säljigt och påstår att de inte
    # hinner. Mejlet visar i stället hur agenten gör arbetet enklare.
    r"|\b(?:era|dina|deras)\s+kunder\s+(?:förväntar|kräver|väntar\s+sig)\b|\bkunderna\s+(?:förväntar|kräver)\b"
    r"|\bhur\s+ska\s+(?:ni|du)\s+(?:kunna|hinna|klara)\b"
    r"|\b(?:samtidigt\s+som|när)\s+(?:ni|du)\s+har\s+(?:mycket|fullt)\b"
    r"|\btar\s+det\s+tid\s+från\b",
    re.IGNORECASE,
)
#: Registerfakta i ingången: ett antal (siffra eller ord) följt av anställda,
#: platschefer, kontor, år …, eller ett grundningsår. "Med 20-25 anställda och
#: fem platschefer" är fakta mottagaren redan vet. En tid ("15–20 minuter"),
#: ett klockslag eller ett telefonnummer är inte det.
_REGISTERFAKTA = re.compile(
    r"(?:\b(?:\d+|en|ett|två|tre|fyra|fem|sex|sju|åtta|nio|tio|tolv|femton|tjugo|trettio|fyrtio|femtio|hundra)"
    r"\s*(?:[-–]\s*\d+)?\s+(?:anställda|medarbetare|platschefer|arbetsledare|montörer|kontor|fordon|bilar|"
    r"maskiner|miljoner|mkr|msek|års?)\b"
    r"|\b(?:sedan|grundat|grundades|grundade|startade|etablerade?|etablerat)\s+(?:år\s+)?(?:19|20)\d\d\b)",
    re.IGNORECASE,
)
#: Siffror som ord, så att "fem" i mejlet täcker "5" i villkoren och tvärtom.
_TALORD = {
    "1": "en", "2": "två", "3": "tre", "4": "fyra", "5": "fem", "6": "sex", "7": "sju", "8": "åtta",
    "9": "nio", "10": "tio", "12": "tolv", "15": "femton", "20": "tjugo", "25": "tjugofem",
    "30": "trettio", "40": "fyrtio", "50": "femtio", "60": "sextio", "70": "sjuttio", "80": "åttio",
    "90": "nittio", "100": "hundra",
}
_TAL = re.compile(r"\d+(?:[.,]\d+)?")
_SUPERLATIV = re.compile(
    r"(?<![a-zåäö])(?:marknadsledande|branschledande|världsledande|revolutionerande|"
    r"banbrytande|unik|unika|unikt|överlägsen|oslagbar|bäst|bästa)(?![a-zåäö])",
    re.IGNORECASE,
)
#: Kolon följt av en uppräkning i samma mening. Inte klockslag (10:30) och
#: inte ett PS.
#: Kolonet följs av blanksteg: "brf:er och allmännyttan" är ingen uppräkning
#: (facitutkastet Fiskebäck 2026-10-12).
_KOLONLISTA = re.compile(r"(?<!\d):\s(?!\d)[^.?!\n]*(?:,|\soch\s|\ssamt\s)")


#: Demoraden (app/leads/demolank.py): kodens rad med den spårade länken, och
#: webbplatsraden (app/leads/webblank.py) med `snajp_besok=<token>` sist i adressen.
_DEMORAD = re.compile(
    r"^[^\n]*(?:/prova/[A-Za-z0-9_-]{6,}|[?&]snajp_besok=[A-Za-z0-9_-]{6,}(?:#\S*)?)[ \t]*$\n?", re.MULTILINE
)


def _brodtext(text: str) -> str:
    """Mejlet utan kodens tillägg: allt från foten och från signaturens
    hälsning och nedåt bort, och demoraden. Används när en köad text ska
    jämföras. Utan det sista hade demoraden varit "sista meningen" i varje
    köat utkast (2026-11-15), och kontrollen mot samma uppmaning tystnat."""
    text = _FOT.split(text or "", maxsplit=1)[0]
    traff = re.search(r"^\s*Vänliga hälsningar,\s*$", text, re.MULTILINE)
    text = text[: traff.start()] if traff else text
    return _DEMORAD.sub("", text)


def _meningar(text: str) -> list[str]:
    ut = []
    for start, slut in split_sentences(text):
        for rad in text[start:slut].split("\n"):
            rad = rad.strip()
            if rad and not _TILLTAL.match(rad) and re.search(r"[A-Za-zÅÄÖåäö]", rad):
                ut.append(rad)
    return ut


def _norm(mening: str) -> str:
    return re.sub(r"\s+", " ", mening).strip().casefold()


def ingang(text: str) -> str:
    """Första meningen efter tilltalet."""
    meningar = _meningar(_brodtext(text))
    return _norm(meningar[0]) if meningar else ""


def uppmaning(text: str) -> str:
    """Sista meningen i brödtexten: handlingen mejlet slutar med (skrivstilen,
    omgång 3). Förr den sista frågan, men igenkänningsfrågan står nu tidigt."""
    meningar = _meningar(_brodtext(text))
    return _norm(meningar[-1]) if meningar else ""


@dataclass(frozen=True)
class Grindregler:
    """Det i grinden som beror på mejlets upplägg (planen P6, app/leads/upplagg.py).

    A och B får sina värden ur `for_struktur`, som ger exakt det grinden
    prövade före uppläggen. Ett eget upplägg bygger sina ur fälten."""

    #: Brödtextens tak i ord, hälsningen oräknad.
    ordtak: int
    #: Tak per mening.
    meningstak: int
    #: True: mejlet ska sluta med en fråga. False: det får inte. None: fritt.
    slutar_med_fraga: bool | None
    #: B:s särregler (fyndet heter b_utan_fraga, och ingången får inte ställa krav).
    b_regler: bool = False
    #: A:s krav på ingången (ställer inga krav på dem, beskriver inte bolaget).
    ingangskrav: bool = False

    @classmethod
    def for_struktur(cls, struktur: str = "a", tak: int | None = None) -> "Grindregler":
        if struktur == "b":
            return cls(tak or MAX_ORD_B, MAX_ORD_MENING_B, True, b_regler=True)
        return cls(tak or MAX_ORD_MEJL, MAX_ORD, False, ingangskrav=True)


#: Reglerna i en uppföljning (Sebbe 2026-12-13): kort, och den får sluta med en
#: fråga. Att den gör det prövas av tonfiltret (svarston.granska).
UPPFOLJNINGSREGLER = Grindregler(90, MAX_ORD, None)

#: Första mejlets markörer som inte gäller en uppföljning. Villkoren dikterar
#: erbjudandets mening och handlingen; `agent_efter_loftet` letar efter
#: produkten efter första mejlets ingång (fem falska av sex i provet i
#: development 2026-10-31); ingångsreglerna (A, 2026-11-06) gäller första
#: mejlet, och en uppföljning får börja i det vi sett ("Jag såg att ni
#: rekryterar …"). Du till personen och ni om företaget är vanligt tilltal i en
#: tråd som redan är igång.
EJ_I_UPPFOLJNING = frozenset({
    "lang_mening", "samma_uppmaning", "agent_efter_loftet", "kravande_ingang", "jag_ser_att", "du_och_ni",
    "ni_till_person",
})


def i_uppfoljning(fynd: Sequence[Anmarkning]) -> list[Anmarkning]:
    """Fynden som gäller en uppföljning."""
    return [a for a in fynd if a.kod not in EJ_I_UPPFOLJNING]


def kontrollera(
    text: str,
    *,
    struktur: str = "a",
    tak: int | None = None,
    bolag: str | None = None,
    regler: Grindregler | None = None,
) -> Kontrollresultat:
    """Markörerna i ett mejl. Alla fynd är allvarliga: de tvingar granskning.

    `struktur` "b" (app/leads/utkaststruktur.py, Sebbe 2026-11-05): det korta
    mejlet SKA sluta med sin fråga och har ett eget ordtak; övriga markörer
    gäller som i A. `tak` är brödtextens ordtak när anroparen vet mejlets form
    (första mejlet i A: `erbjudanden.ORDTAK`); utan det gäller B:s eller det
    allmänna taket, som uppföljningarna också prövas mot. `bolag` är
    mottagarens namn: A:s ingång får inte vara bolagets verksamhetsbeskrivning.

    `regler` (ett eget upplägg, app/leads/upplagg.py) går före `struktur` och
    `tak`. Utan dem gäller strukturens regler som förut."""
    text = text or ""
    from .utkaststruktur import SNAJP_ORDTAK, ar_snajpform

    # Snajps egen form (Sebbe 2026-12-18, kväll; utkaststruktur.snajp_block):
    # B:s regler, eget ordtak, och ingången "Vi har kollat på hur ni arbetar
    # …" med "du" till personen är formen, inte ett fel.
    snajp = ar_snajpform(text) and not regler
    if snajp:
        regler = Grindregler(SNAJP_ORDTAK, MAX_ORD_MENING_B, True, b_regler=True)
    regler = regler or Grindregler.for_struktur(struktur, tak)
    ar_b = regler.b_regler
    fynd: list[Anmarkning] = []

    def lagg(kod: str, beskrivning: str) -> None:
        fynd.append(Anmarkning(kod, f"Stil: {beskrivning}", allvarlig=True))

    if _HALSNING.search(text):
        lagg("halsningsfras", "hälsningsfras skriven av modellen (signaturen läggs på i kod)")
    brod = _brodtext(text)
    for kod, monster, beskrivning in _MARKORER:
        traff = monster.search(brod)
        if traff:
            lagg(kod, f"{beskrivning}: \"{traff.group(0).strip()}\"")
    superlativ = _SUPERLATIV.search(_maska_idiom(brod.lower()))
    if superlativ:
        lagg("superlativ", f"superlativ: \"{superlativ.group(0)}\"")

    meningar = _meningar(brod)
    if meningar:
        mall = _MALL_INGANG.search(meningar[0])
        if mall:
            lagg("mall_ingang", f"ingången är en allmän mening med en etikett på (\"{mall.group(0).strip()}\")")
        generell = _GENERELL_INGANG.search(meningar[0])
        if generell and not mall:
            lagg("generell_ingang", f"ingången är allmän (\"{generell.group(0).strip()}\"), inte skriven till dem")
        fakta = _REGISTERFAKTA.search(meningar[0])
        if fakta:
            lagg("registerfakta_i_ingangen", f"registerfakta i ingången (mottagaren vet redan): \"{fakta.group(0)}\"")
        slentrian = _SLENTRIAN.search(meningar[0])
        # B börjar med flit i deras arbete, "När ni …" (Sebbe 2026-12-18); A
        # behåller förbudet (Anton 2026-11-06).
        if slentrian and ar_b and slentrian.group(0).casefold() == "när":
            slentrian = None
        if slentrian:
            lagg("slentrian_ingang", f"ingången börjar med en slentrianöppning (\"{slentrian.group(0)} …\"); börja i det konkreta i deras vardag, vilka kunder de har eller vad kunderna hör av sig om")
        utbud = _UTBUD.search(meningar[0])
        lista = _TRELEDSLISTA.search(meningar[0])
        if utbud or (lista and lista.start() < len(meningar[0]) / 2):
            traff = (utbud or lista).group(0)
            lagg("uppraknad_ingang", f"ingången räknar upp vad de säljer (\"{traff}\") i stället för vilka kunder de har eller vad kunderna hör av sig om")
        mallord = _MALLORD.search(" ".join(meningar[:2]))
        if mallord:
            lagg("mallord_i_ingangen", f"ingången bär ett mallord (\"{mallord.group(0)}\"); säg det med deras egna, konkreta ord")
        kopia = kopierat_exempel(meningar[0])
        if kopia:
            lagg("kopierat_exempel", f"ingången lånar ord ur skrivstilens exempel (\"{kopia}\")")
        kritik = _KRITISK_INGANG.search(" ".join(meningar[:2]))
        if kritik:
            lagg("kritisk_ingang", f"ingången läses som kritik av dem (\"{kritik.group(0)[:40]}\"); beskriv en utmaning i deras sorts arbete")
    tilltal = "\n".join(meningar)
    du, ni = _DU.search(tilltal), _NI.search(tilltal)
    if snajp:
        pass
    elif du and ni:
        lagg("du_och_ni", f"blandar du och ni om samma mottagare (\"{du.group(0)}\" och \"{ni.group(0)}\")")
    elif _NAMNGIVEN.match(text) and re.search(r"\bni\b", tilltal, re.IGNORECASE) and not du:
        # "Hej Per," och sedan "ni" rakt igenom (2026-10-15): till en
        # namngiven mottagare skrivs mejlet i du-form.
        lagg("ni_till_person", "hälsar med förnamn men skriver \"ni\"; till en namngiven mottagare används \"du\"")
    for forra, mening in zip(meningar, meningar[1:]):
        a, b = (re.match(r"[\wÅÄÖåäö]+", m) for m in (forra, mening))
        if a and b and a.group(0).casefold() == b.group(0).casefold():
            lagg("samma_start", f"två meningar i rad börjar med \"{b.group(0)}\"")
            break
    # Skrivstilens regel 4 och strukturen (Antons omgång 3): mejlet slutar med
    # en enkel handling, aldrig en fråga, och brödtexten är högst 90 ord.
    if ar_b:
        if meningar and not meningar[-1].endswith("?"):
            lagg("b_utan_fraga", f"struktur B slutar med sin fråga, inte med \"{meningar[-1][:60]}\"")
        # Volymprovet 2026-11-05: fyra av 30 B-ingångar sa att de "kräver att
        # ni kontinuerligt hittar nya kunder". B:s ingång konstaterar, den
        # ställer inga krav på dem (utkaststruktur.block).
        if len(meningar) > 1 and _KRAV_INGANG.search(meningar[0]):
            lagg("b_kravande_ingang", f"B-ingången ställer krav på dem (\"{_KRAV_INGANG.search(meningar[0]).group(0)}\"); konstatera något konkret om dem")
    elif regler.slutar_med_fraga is True:
        if meningar and not meningar[-1].endswith("?"):
            lagg("slutar_utan_fraga", f"upplägget slutar med en fråga, inte med \"{meningar[-1][:60]}\"")
    elif regler.slutar_med_fraga is False and meningar and meningar[-1].endswith("?"):
        lagg("slutar_med_fraga", f"slutar med en fråga i stället för en handling: \"{meningar[-1][:60]}\"")
    # A:s ingång konstaterar något om dem (Anton 2026-11-06); uppföljningarna
    # undantar fyndet (follow_up_generator._EJ_I_UPPFOLJNING).
    krav = _KRAV_PA_DEM.search(meningar[0]) if regler.ingangskrav and len(meningar) > 1 else None
    if krav:
        lagg("kravande_ingang", f"ingången ställer krav på dem (\"{krav.group(0)}\"); säg det konkreta i deras vardag")
    namn = bolag_i_ingangen(text, bolag) if regler.ingangskrav and len(meningar) > 1 else None
    if namn:
        lagg(
            "bolagsbeskrivning",
            f"ingången beskriver bolaget (\"{namn} …\") i stället för att skriva till dem; säg vilka kunder de "
            "har, eller vad deras kunder hör av sig om, med \"ni\" eller kunderna som subjekt",
        )
    svara = next((m for m in meningar[-1:] if _SVARA_ORDER.match(m)), None) or next(
        (m for m in meningar if _SVARA_KODORD.search(m)), None
    )
    # Sebbe 2026-12-18: mejlet skrivs till dem, aldrig om dem (alla strukturer).
    tredje = tredje_person(text, bolag)
    if tredje and not namn:
        lagg(
            "tredje_person",
            f"första meningen talar om mottagaren i tredje person (\"{tredje[:50]}\"); skriv till dem och börja "
            "i deras arbete: \"När ni …\"",
        )
    if ar_b:
        konstaterar = b_konstaterande_ingang(text)
        if konstaterar and not tredje and not snajp:
            lagg(
                "b_konstaterande_ingang",
                f"ingången konstaterar något de redan vet (\"{konstaterar}\"); börja i deras arbete och knyt det "
                "till agenten: \"När ni …\" och vad agenten gör åt dem då",
            )
    if svara:
        lagg("svara_sa_avslut", f"avslutet är en order (\"{svara[:50]}\"); skriv en vardaglig inbjudan")
    antal_ord = sum(len(m.split()) for m in meningar)
    tak = regler.ordtak
    if antal_ord > tak:
        lagg("for_langt", f"brödtexten är {antal_ord} ord (högst {tak})")
    # B:s fråga är en mening med flit (förebilden har 27 ord): eget tak.
    menings_tak = regler.meningstak
    for mening in meningar:
        if len(mening.split()) > menings_tak:
            lagg("lang_mening", f"mening över {menings_tak} ord: \"{mening[:60]}…\"")
            break
    for mening in meningar:
        if not mening.upper().startswith("PS") and _KOLONLISTA.search(mening):
            lagg("kolonlista", f"kolonuppräkning i löptext: \"{mening[:60]}…\"")
            break
    return Kontrollresultat(text=text, anmarkningar=fynd)


#: Fyra ord i rad ur skrivstilens exempel räcker för att en ingång ska vara
#: lånad (Anton 2026-10-15): Lycka Service fick "Att hitta nya
#: företagsuppdrag …" och Törnqvist "… inte bara snabba affärer" ordagrant ur
#: tabellen fel/rätt. Regel 7 sa det redan; nu prövas den.
_LANAD_ORDFOLJD = 4


def _ord(text: str) -> list[str]:
    return re.findall(r"[a-zåäöé0-9]+", text.casefold())


@lru_cache(maxsize=1)
def _exempelfoljder() -> frozenset[tuple[str, ...]]:
    """Ordföljderna i skrivstilens citerade exempel (allt inom citattecken
    med minst sex ord). Läses ur filen, så att ett nytt exempel täcks direkt."""
    from ..agent.leads_systemprompt import skrivstil

    foljder: set[tuple[str, ...]] = set()
    for citat in re.findall(r"\"([^\"\n]{30,})\"", skrivstil()):
        ord_ = _ord(citat)
        if len(ord_) >= 6:
            foljder.update(tuple(ord_[i : i + _LANAD_ORDFOLJD]) for i in range(len(ord_) - _LANAD_ORDFOLJD + 1))
    return frozenset(foljder)


#: Ord som står i nästan varje mejl i den här domänen och därför inte gör en
#: ordföljd lånad ("både privatpersoner och företag" är deras egna ord lika ofta).
_VANLIGA_ORD = frozenset({
    "företag", "företagen", "kunder", "kunderna", "privatpersoner", "verksamhet", "verksamheten",
    "uppdrag", "uppdragen", "arbetet", "kundfrågor", "frågor", "frågorna",
})


def _sarskiljande(foljd: tuple[str, ...]) -> bool:
    """Minst två ord i följden bär innehåll (sex bokstäver eller fler, inte
    domänens vardagsord): "inte bara snabba affärer" ja, "en utmaning att
    hitta" och "något som får vänta" nej."""
    return sum(1 for o in foljd if len(o) >= 6 and o not in _VANLIGA_ORD) >= 2


def kopierat_exempel(mening: str) -> str | None:
    """Första särskiljande ordföljden i meningen som står ordagrant i ett
    exempel, eller None."""
    ord_ = _ord(mening)
    foljder = _exempelfoljder()
    for i in range(len(ord_) - _LANAD_ORDFOLJD + 1):
        foljd = tuple(ord_[i : i + _LANAD_ORDFOLJD])
        if foljd in foljder and _sarskiljande(foljd):
            return " ".join(foljd)
    return None


def amne_fynd(subject: str, *, bolag: str | None, produkt: str | None, andra: Sequence[str] = ()) -> list[Anmarkning]:
    """Ämnesraden (Anton 2026-10-15: "pinsamma ämnesrader, nämn INTE företagens
    namn i ämnesraden"). "Åkes Motor och era kundfrågor", "Pilot för Iris,
    Törnqvist Etc." och "Kundfrågor för …" i nästan varje mejl. Ämnesraden bär
    inget bolagsnamn, ingen produkt och börjar inte som ett annat mejls."""
    from .tilltal import kortnamn

    amne = " ".join(str(subject or "").split())
    fynd: list[Anmarkning] = []
    if not amne:
        return fynd
    kort = kortnamn(bolag).casefold() if bolag else ""
    if kort and (kort in amne.casefold() or _forsta_namnled(kort) in _ord(amne)):
        fynd.append(Anmarkning("namn_i_amnet", f"Stil: bolagets namn står i ämnesraden: \"{amne}\"", allvarlig=True))
    stam = produktstam(produkt)
    if stam and stam in amne.casefold():
        fynd.append(Anmarkning("produkt_i_amnet", f"Stil: produkten står i ämnesraden: \"{amne}\"", allvarlig=True))
    borjan = " ".join(_ord(amne)[:2])
    if borjan and any(" ".join(_ord(a)[:2]) == borjan for a in andra if a):
        fynd.append(Anmarkning("samma_amne", f"Stil: ämnesraden börjar som ett annat mejls: \"{amne}\"", allvarlig=True))
    if len(_ord(amne)) > 8:
        fynd.append(Anmarkning("langt_amne", f"Stil: ämnesraden är över åtta ord: \"{amne}\"", allvarlig=True))
    return fynd


def _forsta_namnled(kort: str) -> str:
    """Bolagsnamnets första led när det är särskiljande ("båtladan",
    "yngvessons"), annars tomt: "bygg", "nya" och korta led säger inget."""
    led = _ord(kort)
    forsta = led[0] if led else ""
    return forsta if len(forsta) >= 6 and forsta not in _VANLIGA_LED else "\0"


_VANLIGA_LED = frozenset({"svensk", "svenska", "sverige", "nordic", "norrlands", "byggservice", "service"})


def konstruktion(text: str) -> str:
    """Ingångens tre första ord: konstruktionen, inte orden efter."""
    return " ".join(ingang(text).split()[:3])


def erbjudande_fynd(text: str, *, villkor: str | None, produkt: str | None) -> list[Anmarkning]:
    """Erbjudandet intakt (Anton 2026-10-12): kedjans omskrivningar tappade
    "fem leads utan kostnad" och lämnade en vag fråga. Varje siffra i villkoren
    (som siffra eller ord) och produktens namn ska stå kvar i brödtexten."""
    brod = _brodtext(text or "").casefold()
    fynd: list[Anmarkning] = []
    saknade: list[str] = []
    for tal in _TAL.findall(villkor or ""):
        ord_ = _TALORD.get(tal, "")
        if tal not in brod and not (ord_ and re.search(rf"\b{ord_}\b", brod)):
            saknade.append(tal)
    if saknade:
        fynd.append(Anmarkning("erbjudande_siffror", f"Stil: villkorens siffror saknas i mejlet: {', '.join(saknade)}",
                               allvarlig=True))
    namn = produktstam(produkt)
    if namn and namn not in brod:
        fynd.append(Anmarkning("erbjudande_produkt", f"Stil: produkten \"{namn}\" nämns inte", allvarlig=True))
    elif namn:
        # Agenten före löftet (Båthuset 2026-10-12: "Vi lovar att du lägger
        # minst 50 % mindre tid …" och Supportagenten först i sista meningen):
        # mottagaren ska veta VAD som lovas innan siffrorna kommer.
        # Produktens FÖRSTA omnämnande mot villkorens första siffra efter
        # ingången. Förut söktes namnet först efter första stycket, men i A står
        # produktmeningen i samma stycke som ingången (Anton 2026-11-06), och
        # pilotens "av Iris" efter siffrorna fällde då ett rätt mejl.
        forsta = ingang(text)
        ingang_slut = brod.find(forsta) + len(forsta) if forsta and forsta in brod else -1
        siffror = [m.start() for t in _TAL.findall(villkor or "") for m in re.finditer(rf"\b{re.escape(t)}\b", brod)
                   if m.start() > ingang_slut]
        if siffror and brod.find(namn) > min(siffror):
            fynd.append(Anmarkning("agent_efter_loftet",
                                   f"Stil: \"{namn}\" namnges först efter löftet; säg vad agenten gör innan siffrorna",
                                   allvarlig=True))
    # Fel produkts moment (omskrivningen 2026-10-29): ett supportmejl frågade
    # "… eller att hitta nya kunder?" och lovade att Supportagenten "tar hand
    # om båda delarna", en förmåga den inte har; och tvärtom för Iris.
    slag = produktslag(produkt)
    if slag == "support" and _LEADSMOMENT.search(brod):
        fynd.append(Anmarkning("fel_moment", "Stil: supportmejlet talar om att hitta nya kunder; "
                               "Supportagenten svarar på kundfrågor, den hittar inga kunder", allvarlig=True))
    elif slag == "leads" and _IRIS_FEL_SAK.search(brod):
        fynd.append(Anmarkning("fel_sak", f"Stil: Iris tar fram \"{_IRIS_FEL_SAK.search(brod).group(1)}\", men Iris "
                               "hittar företag; säg vilka sorters företag", allvarlig=True))
    elif slag == "leads" and _SUPPORTMOMENT.search(brod):
        fynd.append(Anmarkning("fel_moment", "Stil: Iris-mejlet talar om kundmejl eller supportchattar; "
                               "Iris hittar nya företagskunder, den svarar inte på kundfrågor", allvarlig=True))
    # Snajps instruktion: Iris är aldrig "hon" (omskrivningen 2026-10-29:
    # "Hon skriver färdiga utkast som ni själva godkänner").
    if slag == "leads" and re.search(r"(?:^|[.!?]\s+)hon\b", brod, re.MULTILINE):
        fynd.append(Anmarkning("iris_hon", "Stil: Iris kallas \"hon\"; skriv \"Iris\" eller \"den\"", allvarlig=True))
    # Fel agent (uppföljningarna i development 2026-10-31): "Med vår agent Iris
    # … tar hand om återkommande kundfrågor" i ett mejl om Supportagenten.
    if slag == "support" and re.search(r"\biris\b", brod):
        fynd.append(Anmarkning("fel_agent", "Stil: supportmejlet kallar agenten Iris; Iris är leadsagenten, "
                               "skriv Supportagenten", allvarlig=True))
    elif slag == "leads" and re.search(r"\bsupportagent", brod):
        fynd.append(Anmarkning("fel_agent", "Stil: Iris-mejlet nämner Supportagenten; mejlet handlar bara om Iris",
                               allvarlig=True))
    return fynd


_LEADSMOMENT = re.compile(r"\bhitta\s+(?:nya\s+)?(?:företags)?kunder\b")
_SUPPORTMOMENT = re.compile(r"\bsupportchatt\w*|\bkundmejl\w*")
#: Vad Iris "hittar" eller "tar fram" när det inte är företag (provet
#: 2026-11-06: "Vår agent Iris tar fram nya hyresgäster åt dig"). B:s fråga har
#: sin egen kontroll av siffran (utkaststruktur.fel_sak_i_fragan), där också
#: "uppdrag" och "projekt" fälls; i A står "hittar nya uppdrag" i Antons facit
#: 2026-10-12 (Svensk Rivtjänst) och fälls därför inte här.
_IRIS_FEL_SAK = re.compile(
    r"\b(?:hittar|hitta|tar\s+fram|ta\s+fram|tog\s+fram)\s+(?:och\s+kvalificerar\s+)?(?:\d+\s*[–-]\s*\d+\s+)?"
    r"(?:nya\s+|fler\s+)?(?:sådana\s+)?(hyresgäst\w*|privatperson\w*|konsument\w*|tomt\w*|"
    r"investerare|leverantör\w*|personal|medarbetare|studenter|elever|patienter)\b"
)


#: Snajps egna namn, per stam (produktstam): agenterna, tillägget och bolaget.
_SNAJPS_NAMN = (
    ("supportagent", re.compile(r"\bsupportagent\w*", re.IGNORECASE)),
    ("iris", re.compile(r"\biris\b", re.IGNORECASE)),
    ("kvittohanterare", re.compile(r"\bkvittohanterar\w*", re.IGNORECASE)),
    ("snajp", re.compile(r"\bsnajp\w*", re.IGNORECASE)),
)


def snajp_produkt_hos_kund(text: str, *, slug: str | None, produkter: Sequence[dict]) -> list[Anmarkning]:
    """Snajps produktnamn i en annan kunds utkast (kunddemon 2026-11-24: en ny
    kund utan produktlista fick "Vår Supportagent svarar på de frågorna …",
    skrivstilens exempel). Fyndet stoppar köningen. Hos Snajp ("snajp") och
    när namnet är kundens egen produkt är det inget fynd. Hälsningsraden räknas
    inte: Iris är också ett förnamn."""
    if slug == "snajp":
        return []
    egna = " ".join(str(p.get("namn") or "") for p in produkter if isinstance(p, dict)).casefold()
    brod = " ".join(_meningar(_brodtext(text or "")))
    namn = [stam for stam, monster in _SNAJPS_NAMN if monster.search(brod) and stam not in egna]
    if not namn:
        return []
    return [Anmarkning(
        "snajp_produkt_hos_kund",
        f"Stil: mejlet nämner Snajps egna namn ({', '.join(namn)}), inte kundens produkt; utkastet köas inte",
        allvarlig=True,
    )]


def produktslag(produkt: str | None) -> str | None:
    """"support" eller "leads" för Snajps två agenter, annars None (en annan
    kunds produkt, där frågans moment inte går att avgöra i kod)."""
    namn = (produkt or "").casefold()
    if "support" in namn:
        return "support"
    if "iris" in namn or "lead" in namn:
        return "leads"
    return None


def produktstam(produkt: str | None) -> str:
    """Produktens kortform utan bestämd form: "Kvittohanteraren" → "kvittohanterare",
    "Supportagenten" → "supportagent", "Iris, leadsagenten" → "iris". Mejlet
    skriver "Vår Kvittohanterare" (outreach_playbook._produktnamn)."""
    namn = (produkt or "").split(",")[0].split("(")[0].strip().casefold()
    for suffix in ("aren", "eren", "en", "n"):
        if namn.endswith(suffix) and len(namn) > len(suffix) + 3:
            return namn[: -len(suffix)] + ("are" if suffix in ("aren", "eren") else "")
    return namn


def _gemensam_fras(a: str, b: str, n: int = 4) -> str | None:
    """Första ordföljden om n ord som två ingångar delar, eller None."""
    oa, ob = _ord(a), _ord(b)
    foljder = {tuple(ob[i : i + n]) for i in range(len(ob) - n + 1)}
    for i in range(len(oa) - n + 1):
        if tuple(oa[i : i + n]) in foljder:
            return " ".join(oa[i : i + n])
    return None


_UTAN_DAR = re.compile(r"^\s*där\s+behövs\s+det\s+(?:att\s+)?", re.IGNORECASE)


def mot_andra(text: str, andra: Sequence[str], *, struktur: str = "a") -> list[Anmarkning]:
    """Batchkontrollen för ETT mejl mot de andra i samma körning.

    I struktur B prövas bara samma ingång ordagrant: frågan om utfallet är
    byggd likadant i varje B-mejl med flit, och kundens utfallstext står i
    dem alla, så konstruktionen, frasen och uppmaningen skulle fälla varje
    B-mejl och ge omskrivningar som inte går att lyckas med."""
    fynd = []
    egen_ingang, egen_uppmaning = ingang(text), uppmaning(text)
    # Snajps egen form (Sebbe 2026-12-18, kväll) börjar och slutar likadant med
    # flit: bara samma bransch ordagrant är ett fynd.
    from .utkaststruktur import ar_snajpform, snajp_argument

    if ar_snajpform(text):
        if egen_ingang and any(ingang(t) == egen_ingang for t in andra):
            fynd.append(Anmarkning("samma_ingang", "Stil: samma ingång som ett annat mejl i körningen", allvarlig=True))
        # Argumentet är det som ska vara skrivet för just dem (provet i
        # development 2026-12-18: "innan entreprenörerna är bundna till andra
        # avtal" i tre av sju mejl, trots listan i prompten).
        eget_arg = _UTAN_DAR.sub("", snajp_argument(text))
        for annan in andra:
            fras = _gemensam_fras(eget_arg, _UTAN_DAR.sub("", snajp_argument(annan)), n=5) if eget_arg else None
            if fras:
                fynd.append(Anmarkning(
                    "samma_argument",
                    f"Stil: argumentet efter \"Där behövs det\" delar \"{fras}\" med ett annat mejl; skriv ett "
                    "argument för just deras bransch med egna ord",
                    allvarlig=True,
                ))
                break
        return fynd
    # I B är pilotmeningen villkoret självt och står likadant i varje
    # pilotmejl (volymprovet 2026-11-05): den är ingen ingång att variera.
    pilot_i_b = struktur == "b" and "pilot" in egen_ingang
    if egen_ingang and not pilot_i_b and any(ingang(t) == egen_ingang for t in andra):
        fynd.append(Anmarkning("samma_ingang", "Stil: samma ingång som ett annat mejl i körningen", allvarlig=True))
    elif struktur != "b" and egen_ingang and any(konstruktion(t) == konstruktion(text) for t in andra if ingang(t)):
        fynd.append(Anmarkning("samma_konstruktion", "Stil: ingången är byggd som ett annat mejl i körningen",
                               allvarlig=True))
    elif struktur != "b" and egen_ingang:
        # Samma fras i ingången som ett annat mejl, var den än står
        # (2026-10-15: "tar tid från det arbetet" sist i fem ingångar som
        # började olika).
        fras = next((f for t in andra if (f := _gemensam_fras(egen_ingang, ingang(t)))), None)
        if fras:
            fynd.append(Anmarkning("samma_fras", f"Stil: ingången delar frasen \"{fras}\" med ett annat mejl i körningen",
                                   allvarlig=True))
    if struktur == "b":
        return fynd
    # Ett eget upplägg (planen P6) föreskriver avslutet: samma uppmaning i två
    # mejl är då upplägget, inte en upprepning.
    if struktur != "eget" and egen_uppmaning and any(uppmaning(t) == egen_uppmaning for t in andra):
        fynd.append(Anmarkning("samma_uppmaning", "Stil: samma uppmaning som ett annat mejl i körningen", allvarlig=True))
    if _FOKUSGREPP.search(_ingangsstycke(text)) and (
        sum(1 for t in andra[-12:] if _FOKUSGREPP.search(_ingangsstycke(t))) > FOKUSGREPP_TAK
    ):
        fynd.append(Anmarkning(
            "samma_grepp", "Stil: \"fokusera på …\" står redan i flera ingångar i körningen; bygg ingången på ett annat sätt",
            allvarlig=True,
        ))
    return fynd


def _ingangsstycke(text: str) -> str:
    """Ingångens två första meningar: greppet står ofta i den andra."""
    return " ".join(_meningar(_brodtext(text))[:2])


def kontrollera_batch(texter: Sequence[str]) -> list[list[Anmarkning]]:
    """Batchkontrollen över en hel körning: per mejl, fynden mot de andra."""
    return [mot_andra(t, [*texter[:i], *texter[i + 1 :]]) for i, t in enumerate(texter)]
