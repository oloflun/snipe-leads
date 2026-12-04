"""Support-agentens regler per kund: eskalering, ton, ämnesområde, faktakontroll.

## Varifrån modellen kommer

Ebbot-researchen 2026-09-18 (bd snipe-1fl). Två iakttagelser styrde:

  * Ebbots ramverk är per kund: persona, ton och överlämningsregler ställs in
    av varje kund och inte globalt. Vår agent hyrs ut på samma sätt, så
    trösklarna som låg hårdkodade i `support_agent.py` flyttas hit och läses
    ur `agent_configs.settings` för agent_type "support".
  * Ebbots chatt loopade: två otydliga förtydliganden i följd ("fattar du
    inte?") gav samma svar tre gånger, utan motfråga och utan överlämning.
    Därför finns ett TAK för misslyckade rundor i följd, och en kund som
    säger att svaret missade räknas som en misslyckad runda.

## Var reglerna verkställs

I KOD, i `support_agent.run_support_agent`. Modellen levererar signaler
(triage: ber kunden om en människa, ligger frågan inom ämnesområdet, säger
kunden att svaret missade; research: behövs ett förtydligande) — men beslutet
att lämna över fattas här, av samma skäl som påhoppsgrinden: det ska inte gå
att prata bort.

## Läs tolerant, skriv strikt

Samma kontrakt som Iris regler (`leads/eskalering.py`): `normalisera` kastar
aldrig, okänt eller trasigt blir standardvärdet. Skrivvägen är pydantic i
`api/schemas.py`. Standardvärdena är DAGENS beteende före flytten — en kund
som aldrig rört inställningarna märker ingen skillnad utöver de nya
triggerna (uttrycklig begäran om människa, frustration).
"""

from __future__ import annotations

import re
from typing import Any, TypedDict


class Eskaleringsregler(TypedDict):
    #: Misslyckade rundor i följd som tolereras innan överlämning. En runda
    #: är misslyckad när agenten måste ställa en motfråga, eller när kunden
    #: säger att förra svaret missade. 2 = dagens beteende (två motfrågor,
    #: sedan en människa).
    max_misslyckade: int
    #: Sentiment under den här gränsen (0–100) lämnas över. 30 = dagens 0.3.
    sentimentgrans: int
    #: "erbjud": säg att frågan ligger utanför och erbjud en människa.
    #: "eskalera": lämna över direkt.
    utanfor_amnet: str
    #: Räknas "fattar du inte?" som en misslyckad runda?
    frustration_raknas: bool


class SupportInstallningar(TypedDict):
    eskalering: Eskaleringsregler
    #: Nyckel i TONLAGEN. "standard" = kanalens eller adminprofilens ton.
    tonlage: str
    #: Nyckel i FAKTAKONTROLL.
    faktakontroll: str
    #: Kundens egen beskrivning av vad agenten ska hjälpa till med. KUNDSKRIVEN
    #: text: når prompten bara wrappad och i user-position (INV-SEC-009).
    amnesomrade: str
    #: Nyckel i SPRAKVAL: svara på kundens språk, eller alltid på svenska.
    sprak: str


STANDARD_ESKALERING: Eskaleringsregler = {
    "max_misslyckade": 2,
    "sentimentgrans": 30,
    "utanfor_amnet": "erbjud",
    "frustration_raknas": True,
}

MAX_MISSLYCKADE_TAK = 5
AMNESOMRADE_TAK = 600

UTANFOR_AMNET_VAL = ("erbjud", "eskalera")

#: Tonlägen kunden väljer mellan. Texten är VÅR (ett enumval mappat till en
#: fast mening), så den kan aldrig bära en instruktion kunden skrivit.
TONLAGEN: dict[str, str] = {
    "standard": "",
    "formell": (
        "Skriv sakligt och korrekt. Inga vardagliga uttryck, inga emojier och "
        "inga utropstecken."
    ),
    "personlig": (
        "Skriv varmt och personligt, som en kunnig kollega. Visa gärna med en "
        "kort mening att du förstått kundens situation innan du svarar."
    ),
    "kortfattad": (
        "Skriv så kort det går utan att tappa sakinnehåll: kärnan i svaret "
        "först, inga inledande artighetsfraser."
    ),
}

#: Faktakontrollens nivåer (se support_faktagrind.py för vad varje nivå
#: kontrollerar). Ebbots tre nivåer, men verkställda i kod mot kunskapsbasen
#: i stället för av en andra modell.
FAKTAKONTROLL = ("tillatande", "forsiktig", "strikt", "ordagrant")

#: Svarsspråket. "kundens" = samma språk som kundens meddelande (Ebbots
#: "same as user"); "svenska" = alltid svenska, oavsett vad kunden skriver.
SPRAKVAL = ("kundens", "svenska")

#: Språken Snajp erbjuder (Sebbe 2026-10-06): svenska och engelska. "kundens"
#: betyder kundens språk BLAND dessa — fram till dess svarade agenten på
#: vilket språk som helst (bd snipe-xtr).
TILLATNA_SPRAK = ("sv", "en")

#: Språknamn för prompten. En ISO-kod utanför listan skickas som kod —
#: modellen känner dem — men de vanligaste får ett namn, så att instruktionen
#: inte kan läsas som något annat än ett språk.
SPRAKNAMN: dict[str, str] = {
    "sv": "svenska", "en": "engelska", "de": "tyska", "fr": "franska",
    "es": "spanska", "it": "italienska", "pt": "portugisiska", "nl": "nederländska",
    "da": "danska", "no": "norska", "nb": "norska", "nn": "nynorska",
    "fi": "finska", "is": "isländska", "et": "estniska", "lv": "lettiska",
    "lt": "litauiska", "pl": "polska", "uk": "ukrainska", "ru": "ryska",
    "ar": "arabiska", "fa": "persiska", "so": "somaliska", "ti": "tigrinja",
    "tr": "turkiska", "ku": "kurdiska", "bs": "bosniska", "hr": "kroatiska",
    "sr": "serbiska", "ro": "rumänska", "hu": "ungerska", "el": "grekiska",
    "zh": "kinesiska", "ja": "japanska", "ko": "koreanska", "th": "thailändska",
    "vi": "vietnamesiska", "hi": "hindi", "ur": "urdu",
}

_ISO_KOD = re.compile(r"^[a-z]{2}$")

STANDARD: SupportInstallningar = {
    "eskalering": STANDARD_ESKALERING,
    "tonlage": "standard",
    "faktakontroll": "forsiktig",
    "amnesomrade": "",
    "sprak": "kundens",
}


def svarsprak(
    installningar: SupportInstallningar,
    signal: Any,
    *,
    tidigare: Any = None,
) -> str:
    """Vilket språk svaret ska skrivas på, som ISO 639-1-kod.

    `signal` är triagens bedömning av kundens meddelande. Svenska vinner
    varje tveksamhet: ett ogiltigt värde, en saknad signal, eller kundens
    val "svenska". `tidigare` är samtalets språk från förra turen och
    används när signalen saknas — ett "ok" mitt i ett engelskt samtal ska
    inte slå om till svenska för att triagen inte hade något att gå på.
    """
    if installningar["sprak"] == "svenska":
        return "sv"
    for kandidat in (signal, tidigare):
        kod = str(kandidat or "").strip().lower()[:2]
        if _ISO_KOD.match(kod):
            # Snajp erbjuder svenska och engelska (Sebbe 2026-10-06). Ett
            # tredje språk får svenska — och grundprompten 8.3 säger att
            # svaret då nämner att ärendet kan hanteras på svenska eller
            # engelska.
            return kod if kod in TILLATNA_SPRAK else "sv"
    return "sv"


#: Ord som bara finns i engelskan bland de två språk Snajp svarar på. Inga ord
#: som också är svenska ("i", "for", "is", "man", "under", "bra"): de hade
#: gjort en svensk mening till engelska.
_ENGELSKA_ORD = frozenset({
    "how", "what", "where", "when", "why", "which", "who",
    "do", "does", "did", "can", "could", "would", "should",
    "the", "you", "your", "my", "this", "that", "there", "with",
    "have", "has", "are", "was", "want", "need", "like", "help", "please",
})
#: Vanliga svenska ord. Ett enda räcker för att texten inte ska räknas som
#: tydlig engelska: svenska vinner varje tveksamhet.
_SVENSKA_ORD = frozenset({
    "hur", "vad", "var", "när", "varför", "vilken", "vilket", "vem",
    "jag", "du", "ni", "vi", "och", "att", "är", "det", "den", "inte", "kan",
    "på", "för", "med", "som", "har", "vill", "ska", "en", "ett", "min", "mitt",
    "er", "ert", "hej", "tack", "funkar", "fungerar",
})
_ORD = re.compile(r"[a-zåäöéü]+")


def tydlig_engelska(text: Any) -> bool:
    """Är meddelandet tydligt skrivet på engelska?

    Avgörs i kod, utan modell: minst två olika ord som bara finns i engelskan,
    inget vanligt svenskt ord och inget å, ä eller ö. Regeln är snäv med
    flit. Ett "Thanks" eller ett engelskt produktnamn i en svensk fråga
    räcker inte, och tyska eller franska räknas aldrig hit.
    """
    lag = str(text or "").lower()
    if any(tecken in lag for tecken in "åäö"):
        return False
    ord_i_texten = set(_ORD.findall(lag))
    if ord_i_texten & _SVENSKA_ORD:
        return False
    return len(ord_i_texten & _ENGELSKA_ORD) >= 2


def signal_med_ordkontroll(signal: Any, text: Any) -> Any:
    """Triagens språksignal, rättad när texten är tydlig engelska.

    Triagen ska svara "sv" när den är osäker, och bedömer ibland en kort
    engelsk fråga som osäker ("How do I add a product for Iris?" fick svenskt
    svar, provet i main 2026-11-30). Kontrollen slår bara om FRÅN svenska
    (eller från en saknad signal) och bara när `tydlig_engelska` säger ja. En
    signal om ett annat språk står kvar, och kundens val "svenska" går som
    förut före allt (`svarsprak`).
    """
    kod = str(signal or "").strip().lower()[:2]
    if kod in ("", "sv") and tydlig_engelska(text):
        return "en"
    return signal


def utanfor_sprakstodet(signal: Any) -> bool:
    """Skriver kunden på ett språk utanför svenska och engelska?"""
    kod = str(signal or "").strip().lower()[:2]
    return bool(_ISO_KOD.match(kod)) and kod not in TILLATNA_SPRAK


def spraknamn(kod: str) -> str:
    """Namnet på språket, för prompten ("engelska"), eller koden själv."""
    return SPRAKNAMN.get(kod, kod)


def normalisera_eskalering(ratt: Any) -> Eskaleringsregler:
    """Sparat värde → fullständiga eskaleringsregler. Kastar aldrig."""
    regler: Eskaleringsregler = dict(STANDARD_ESKALERING)  # type: ignore[assignment]
    if not isinstance(ratt, dict):
        return regler
    tak = ratt.get("max_misslyckade")
    if isinstance(tak, (int, float)) and not isinstance(tak, bool):
        regler["max_misslyckade"] = max(0, min(MAX_MISSLYCKADE_TAK, int(tak)))
    grans = ratt.get("sentimentgrans")
    if isinstance(grans, (int, float)) and not isinstance(grans, bool):
        regler["sentimentgrans"] = max(0, min(100, int(grans)))
    if ratt.get("utanfor_amnet") in UTANFOR_AMNET_VAL:
        regler["utanfor_amnet"] = ratt["utanfor_amnet"]
    if isinstance(ratt.get("frustration_raknas"), bool):
        regler["frustration_raknas"] = ratt["frustration_raknas"]
    return regler


def normalisera(settings: Any) -> SupportInstallningar:
    """Hela `agent_configs.settings` för support → fullständiga inställningar."""
    rad = settings if isinstance(settings, dict) else {}
    tonlage = rad.get("tonlage")
    faktakontroll = rad.get("faktakontroll")
    amnesomrade = rad.get("amnesomrade")
    sprak = rad.get("sprak")
    return {
        "eskalering": normalisera_eskalering(rad.get("eskalering")),
        "tonlage": tonlage if tonlage in TONLAGEN else "standard",
        "faktakontroll": faktakontroll if faktakontroll in FAKTAKONTROLL else "forsiktig",
        "amnesomrade": (
            amnesomrade.strip()[:AMNESOMRADE_TAK] if isinstance(amnesomrade, str) else ""
        ),
        "sprak": sprak if sprak in SPRAKVAL else "kundens",
    }


# -- Orsakskoder -----------------------------------------------------------

#: Varför ett samtal lämnades över. Koden sparas i ss_chat_state och i
#: agentens resultat; texten är vad medarbetaren ser. Fritextmotiveringen på
#: ärendet (`escalation_reason`) är oförändrad — den bär detaljen.
ORSAKER: dict[str, str] = {
    "kund_bad_om_manniska": "Kunden bad om att få prata med en människa.",
    "utanfor_amnesomradet": "Frågan ligger utanför det agenten är inställd att hjälpa till med.",
    "utanfor_kunskapsbasen": "Kunskapsbasen saknar svar på en tydlig fråga.",
    "fortydligandetak": "Agenten fick inte ihop ett svar trots förtydliganden.",
    "sakerhet": "Känsligt ärende: pengar, juridik, personuppgifter eller missnöje.",
    "pahopp": "Samtalet avbröts efter hot eller påhopp.",
    "modellbedomning": "Eskaleringsbedömningen krävde en människa.",
    "medarbetare_tog_over": "En medarbetare tog över samtalet.",
}


# -- Signaler som avgörs i kod ---------------------------------------------

#: Kunden ber uttryckligen om en människa. Fram till 2026-09-18 var regexen
#: bara en väckarklocka för eskaleringssteget, och modellen kunde rösta nej.
#: Sedan Ebbot-researchen är den en TRIGGER: en kund som ber om en människa
#: får en, utan övertalningsförsök. Ett falskt utslag kostar en överlämning;
#: ett missat kostar en kund som bad om en människa och fick en bot.
_BER_OM_MANNISKA = re.compile(
    r"\b(prata|tala|snacka|chatta)\s+med\s+(en\s+)?(människa|person|någon|"
    r"handläggare|anställd|medarbetare|kollega|er\s+personal|kundtjänst)|"
    r"\b(riktig|levande|verklig)\s+(människa|person)\b|"
    r"\bmänsklig\s+(hjälp|kontakt|support|handläggare)\b|"
    r"\bkoppla\s+(mig|vidare|in\s+en)\b|"
    r"\bringa?\s+(upp\s+)?mig\b|"
    # Engelska (planen 2026-12-04, del D punkt 10). Den engelska
    # AI-upplysningen lovar en människa på begäran, och mejlvägen har ingen
    # modell som läser begäran: regexen är det enda som håller löftet där.
    # Facit: chattens evalfall human-request-english.
    r"\b(talk|speak|chat)\s+(to|with)\s+(a\s+|an\s+|some\s+|your\s+|one\s+of\s+your\s+)?"
    r"(real\s+|live\s+|actual\s+)?(human|person|people|someone|somebody|agent|representative|"
    r"staff|colleague|member\s+of\s+(your\s+|the\s+)?(staff|team)|customer\s+service)\b|"
    r"\b(real|live|actual)\s+(human|person)\b|"
    r"\bhuman\s+(help|contact|support|agent|being)\b|"
    r"\bconnect\s+me\s+(to|with)\b|\btransfer\s+me\b|"
    r"\bask\s+for\s+a\s+member\s+of\s+(your|the)\s+(team|staff)\b|"
    r"\bcall\s+me\s+back\b|\bgive\s+me\s+a\s+call\b",
    re.IGNORECASE,
)

#: Nekande ord strax före en träff ("jag behöver INTE prata med någon",
#: "I don't need to talk to anyone").
_NEKANDE_FORE = re.compile(
    r"\b(inte|ej|ingen|inga|slippa|slipper|utan\s+att|not|don't|dont|do\s+not|no\s+need|without)\b",
    re.IGNORECASE,
)


def ber_om_manniska(text: str) -> bool:
    """Ber texten uttryckligen om en människa? Nekade formuleringar räknas inte."""
    if fragar_om_ai(text) and not _UTTRYCKLIG_ONSKAN.search(text or ""):
        return False
    for traff in _BER_OM_MANNISKA.finditer(text or ""):
        fore = (text or "")[max(0, traff.start() - 30) : traff.start()]
        if not _NEKANDE_FORE.search(fore):
            return True
    return False


#: Kunden frågar om agenten är en människa eller en AI. Ingen begäran om en
#: människa i sig (grundprompten 7.3): svaret är ärligt och ERBJUDER en kollega.
_IDENTITETSFRAGA = re.compile(
    r"\b(pratar|chattar|skriver|talar)\s+jag\s+med\s+(en\s+)?(riktig|äkta|levande|"
    r"verklig|människa|person|bot|robot|ai|maskin)|"
    r"\bär\s+du\s+(en\s+)?(riktig|äkta|levande|människa|person|bot|robot|ai|maskin)\b|"
    r"\bare\s+you\s+(a\s+)?(real|human|person|bot|robot|ai)\b|"
    r"\bam\s+i\s+(talking|chatting)\s+(to|with)\s+(a\s+)?(real|human|person|bot|robot|ai)\b",
    re.IGNORECASE,
)

#: En uttrycklig önskan, som gäller även i en identitetsfråga ("är du en bot?
#: jag vill prata med en människa").
_UTTRYCKLIG_ONSKAN = re.compile(
    r"\b(vill|önskar|kan\s+jag\s+få|får\s+jag|snälla|want\s+to|can\s+i)\b[^.?!]{0,40}"
    r"\b(prata|tala|chatta|snacka|talk|speak|chat)\b",
    re.IGNORECASE,
)


def fragar_om_ai(text: str) -> bool:
    """Frågar kunden om agenten är en människa eller AI?"""
    return bool(_IDENTITETSFRAGA.search(text or ""))


#: Ett kort jakande svar. Läses BARA när agenten i förra repliken erbjöd en
#: människa (ss_chat_state.erbjod_manniska) — då är "ja" en begäran, annars
#: är det ett svar på något annat.
_JAKANDE = re.compile(
    r"^\s*(ja|japp|jajamän|jo|gärna|ja\s+tack|ja\s+gärna|ok(ej|ay)?|absolut|visst|"
    r"gör\s+det|det\s+vill\s+jag|snälla|yes)\b",
    re.IGNORECASE,
)


def jakande_svar(text: str) -> bool:
    """Är meddelandet ett kort ja? Långa meddelanden är nya frågor, även när
    de börjar med "ja" ("Ja, men hur lång är leveranstiden?")."""
    kort = (text or "").strip()
    return len(kort) <= 40 and bool(_JAKANDE.match(kort)) and "?" not in kort
