"""Tonen i svarsutkast och uppföljningar: mejltypen, inriktningen och filtret
(Sebbe 2026-12-13, docs/BESLUT.md).

Svarsutkasten ska låta som en avslappnad, kunnig människa. Tre saker bor här,
och bara här, så att svaren och uppföljningarna följer samma regler:

* `avgor`        vilket slags svar det är (mejltypen), om en människa måste ta
                 över och om Iris alls skriver ett utkast. Modellen föreslår,
                 koden avgör: ett hot om anmälan får aldrig ett AI-svar, vad
                 modellen än kallade det.
* `INRIKTNING`   vad svaret ska göra per mejltyp, och vinklarna som skiljer
                 förslagen åt. Går in i skrivstegets uppgift.
* `granska`      filtret i kod. Det ger fynden som text: skrivsteget får dem
                 tillbaka EN gång, och ett förslag med ett hårt fynd köas aldrig.

Klassen (`svar.KLASSER`) styr fortfarande tillståndet: kön, spärren, steget och
mötet. Mejltypen är en finare indelning av samma svar och styr bara texten.

Tonreglerna i ord och exemplen står i agent-core/overlays/leads-reply.md och
leads-followup.md. Ändras förbudslistan här ska overlayen ändras i samma diff.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import autosvar, eskalering, konversation

# -- Mejltypen ---------------------------------------------------------------------

MEJLTYPER = (
    "intresserad", "fraga", "pris", "forhandling", "inte_nu", "nej", "vilka_ar_ni", "fortydligande", "juridik",
    "avregistrering", "fel_person", "autosvar", "klagomal", "invandning", "oklart",
)

#: Mejltypen när modellen inte angett någon, eller en som motsäger klassen.
_TYP_UR_KLASS = {
    "positivt": "intresserad", "aterkom": "inte_nu", "invandning": "invandning", "fraga": "fraga",
    "negativt": "nej", "avregistrering": "avregistrering", "autosvar": "autosvar",
}
#: Typerna som får stå under en annan klass än sin egen.
_FRIA_TYPER = {
    "fraga": {"fraga", "pris", "vilka_ar_ni", "fortydligande", "fel_person", "invandning", "oklart"},
    "invandning": {"invandning", "pris", "fraga", "fel_person", "vilka_ar_ni", "fortydligande"},
    "positivt": {"intresserad", "pris", "fel_person"},
}
#: Typerna Iris aldrig skriver ett svar på.
UTAN_UTKAST = frozenset({"forhandling", "juridik", "klagomal", "avregistrering", "autosvar"})

#: Mottagaren förstod inte vad mejlet gällde (Sebbe 2026-12-18: Falafel
#: Alshaam svarade "Hej, Hur menar du?" på ett mejl som bara var frågan). Ett
#: kort svar med de här orden är ett förtydligande, vad modellen än klassar
#: det som: det ska förklara vilka vi är och vad agenten gör för just dem.
_FORTYDLIGANDE = re.compile(
    r"^\W*(?:hej\W+)?(?:hur\s+menar\s+(?:du|ni)|vad\s+menar\s+(?:du|ni)|vad\s+(?:är|gäller)\s+(?:det\s+här|detta|det)|"
    r"vad\s+(?:säljer|gör|erbjuder)\s+ni|vad\s+handlar\s+det\s+om|vad\s+är\s+iris|vem\s+är\s+(?:du|ni)|"
    r"jag\s+(?:förstår|fattar)\s+inte|förstår\s+inte|what\s+do\s+you\s+mean|what\s+is\s+(?:this|it)|"
    r"i\s+don'?t\s+understand|\?+)\W*",
    re.IGNORECASE,
)
_FORTYDLIGANDE_MAX_ORD = 15

#: Hänvisningen till en kollega (Sebbe 2026-12-18, SR Energy AB: "Ta gärna
#: kontakt med Kim Exempel, vår projektcehef"). Verbet följt av ett namn med
#: versal eller "vår/min …", eller "rätt/fel person". "Kontakta mig" är ingen.
_FEL_PERSON = re.compile(
    r"(?i:tar?\s+(?:gärna\s+)?kontakt\s+med|kontakta|vänd\s+(?:dig|er)\s+(?:hellre\s+)?till|"
    r"hör\s+(?:gärna\s+|hellre\s+)?av\s+(?:dig|er)\s+till|prata\s+(?:hellre\s+)?med|skicka\s+(?:det|mejlet)\s+"
    r"(?:vidare\s+)?till|please\s+contact|reach\s+out\s+to)\s+"
    r"(?:(?i:vår|våran|vårt|min|mitt|our)\s+\w+|[A-ZÅÄÖ][a-zåäöé]+)"
    r"|(?i:\b(?:rätt|fel)\s+person\b|\binte\s+rätt\s+(?:person|mottagare)\b|\bwrong\s+person\b)"
    # Budi (development 2026-12-18): "Jag har vidarebefordrat ditt mail" är
    # också en hänvisning, till någon vi inte vet namnet på.
    r"|(?i:\b(?:har|kommer\s+att|ska|kan|att)\s+(?:bara\s+)?vidarebefordra(?:t|r)?\b|\bvidarebefordrar\b|"
    r"\bforwarded\s+your\b)"
)


def ar_fel_person(body: str) -> bool:
    """Hänvisar svaret till någon annan på bolaget?"""
    return bool(_FEL_PERSON.search(egen_text(body)))


def ar_fortydligande(body: str) -> bool:
    """Är svaret en kort fråga om vad mejlet gällde ("Hur menar du?", "?")?"""
    egen = " ".join(egen_text(body).split())
    # Skiftlägesokänsligt: "Med vänlig hälsning / Best Regards" stod kvar med
    # hela signaturen, och Falafels "Hur menar du?" blev 30 ord (development
    # 2026-12-18).
    utan_avslut = re.split(
        r"\b(?:mvh|med\s+vänliga?|vänliga?\s+hälsningar|hälsningar|best\s+regards|kind\s+regards|regards)\b|\s/\s",
        egen, maxsplit=1, flags=re.IGNORECASE,
    )[0]
    return len(utan_avslut.split()) <= _FORTYDLIGANDE_MAX_ORD and bool(_FORTYDLIGANDE.search(utan_avslut))


_FORHANDLING = re.compile(
    r"\b(?:rabatt\w*|billigare|pruta|prutmån|bättre\s+pris|lägre\s+pris|sänk\w*\s+pris\w*|"
    r"(?:gå|kom)\s+ner\s+i\s+pris|discount|cheaper|better\s+price|lower\s+(?:the\s+)?price)\b",
    re.IGNORECASE,
)
_KLAGOMAL = re.compile(
    r"\b(?:anmäl(?:a|er|t)\s+(?:(?:jag|vi)\s+)?(?:er|detta|det\s+här|det)|(?:polis|gdpr-?)anmäl\w*|"
    r"(?:gör|göra|lämna|lämnar|skicka|skickar)\s+(?:in\s+)?en\s+anmälan|"
    r"integritetsskyddsmyndigheten|datainspektionen|konsumentverket|stämma\s+er|stämningsansökan|"
    r"trakasseri\w*|sluta\s+spamma|spamma(?:r|t)?|oseriös\w*|skandal|"
    r"report\s+you|file\s+a\s+complaint|stop\s+spamming|harass\w*)\b|\bIMY\b",
    re.IGNORECASE,
)

#: Skälen som följer med till människan, per mejltyp.
SKAL = {
    "pris": "Svaret handlar om pris. Kontrollera utkastet innan det skickas.",
    "forhandling": "Prospektet vill förhandla om priset. Det avgör en människa.",
    "juridik": "Svaret rör avtal, juridik eller personuppgifter.",
    "klagomal": "Prospektet är missnöjt eller hotar med anmälan.",
    "oklart": "Svaret gick inte att tolka säkert. Läs det innan utkastet skickas.",
}


@dataclass(frozen=True)
class Bedomning:
    """Mejltypen och vad den kräver. `skal` är kort svensk text till människan."""

    mejltyp: str
    behover_manniska: bool
    skal: str | None
    skriv_utkast: bool

    def som_dict(self) -> dict[str, Any]:
        return {"mejltyp": self.mejltyp, "behover_manniska": self.behover_manniska, "skal": self.skal}


def egen_text(body: str) -> str:
    """Det prospektet själv skrivit, utan citatet av vårt mejl. Citatet bär
    vår fot ("personuppgifter", "avregistrera") och vår svenska, och ska inte
    avgöra vad svaret handlar om. Är allt citat läses hela texten."""
    text = body or ""
    citat = autosvar._CITAT.search(text)
    return (text[: citat.start()].strip() if citat else text) or text


_AVSLUTSFRAS = r"(?:(?:med\s+)?vänlig(?:a)?\s+hälsning(?:ar)?|hälsningar|mvh|(?:kind\s+|best\s+)?regards|best)"
# Avslutsfraserna får stå flera i rad ("Med vänliga hälsningar/Best regards"),
# och namnet läses skiftlägeskänsligt: förut blev "Best regards" ett namn och
# utkastet sa "Hej Best" (provet i development 2026-12-15).
_UNDERTECKNAT = re.compile(
    rf"(?:^|\n)\s*(?:{_AVSLUTSFRAS}(?:\s*[,/]?\s*{_AVSLUTSFRAS})*|/)"
    r"\s*,?\s*/?\s*(?-i:([A-ZÅÄÖ][a-zåäöé]+(?:[ ][A-ZÅÄÖ][a-zåäöé]+)?))\s*(?:\n|$)",
    re.IGNORECASE | re.MULTILINE,
)
_INTE_NAMN = frozenset({"best", "regards", "kind", "med", "mvh", "hälsningar", "vänliga", "vänlig", "tack", "thanks"})


def undertecknat(body: str) -> str | None:
    """Namnet prospektet skrivit under med ("Mvh Anna", "/Olle"), eller None."""
    m = _UNDERTECKNAT.search(egen_text(body))
    if not m or not m.group(1)[0].isupper() or m.group(1).split()[0].lower() in _INTE_NAMN:
        return None
    return m.group(1)


def avgor(klassificering: dict[str, Any], klass: str, body: str, regler: Any = None) -> Bedomning:
    """Mejltypen ur modellens klassning och svarets egna ord.

    Orden går före modellen för det en människa alltid ska ta: förhandling,
    klagomål och hot. Pris och juridik följer kundens överlämningsregler
    (`eskalering`), med samma ordfilter som förut."""
    ur_modellen = str(klassificering.get("mejltyp") or "").strip().lower()
    regler = eskalering.normalisera(regler)
    body = egen_text(body)
    amnen = set(eskalering.amnen_i_svar(body))
    if klassificering.get("tar_upp_pris") is True:
        amnen.add("pris")
    # "Hur fick ni min adress?" är ingen juridisk fråga, vad modellen än
    # flaggar: källan svarar vi på själva. Orden i svaret gäller alltid.
    if klassificering.get("tar_upp_juridik") is True and ur_modellen != "vilka_ar_ni":
        amnen.add("juridik")

    if klass == "autosvar":
        return Bedomning("autosvar", False, None, False)
    if ur_modellen == "klagomal" or _KLAGOMAL.search(body or ""):
        return Bedomning("klagomal", True, SKAL["klagomal"], False)
    if klass == "avregistrering":
        return Bedomning("avregistrering", False, None, False)
    if ur_modellen == "forhandling" or _FORHANDLING.search(body or ""):
        return Bedomning("forhandling", True, SKAL["forhandling"], False)

    typ = ur_modellen if ur_modellen in _FRIA_TYPER.get(klass, ()) else _TYP_UR_KLASS.get(klass, "oklart")
    # Sebbe 2026-12-18: "Hur menar du?" är inget oklart svar och ingen fråga om
    # adressen. Det är en mottagare som inte förstod vad vi erbjöd.
    if klass in ("fraga", "invandning", "positivt", "oklart") and ar_fortydligande(body):
        typ = "fortydligande"
    elif klass in ("fraga", "invandning", "positivt", "oklart", "negativt", "aterkom") and ar_fel_person(body):
        # SR Energy (2026-12-18): en hänvisning till en kollega är varken ett
        # nej eller en fråga. Utkastet tackar och frågar efter kollegans adress.
        typ = "fel_person"
    if klass in ("fraga", "invandning"):
        if "juridik" in amnen and regler["juridik"]:
            return Bedomning("juridik", True, SKAL["juridik"], False)
        if "pris" in amnen:
            typ = "pris"
    if typ == "pris":
        # Kundens regel Prisfrågor: Iris skriver ett utkast men lämnar över.
        # Utan regeln är det ett vanligt utkast till granskning.
        return Bedomning("pris", regler["prisfragor"], SKAL["pris"] if regler["prisfragor"] else None, True)
    if typ == "oklart" or klassificering.get("behover_manniska") is True:
        skal = str(klassificering.get("manniska_skal") or "").strip()[:200] or SKAL["oklart"]
        return Bedomning(typ, True, skal, True)
    return Bedomning(typ, False, None, True)


# -- Kundens tonval ------------------------------------------------------------------

TONER = ("avslappnad", "neutral", "formell")
TILLTAL = ("spegla", "du", "ni")
AVSLUTNINGAR = {
    "halsningar": {"sv": "Hälsningar,", "en": "Best,"},
    "mvh": {"sv": "Mvh,", "en": "Best,"},
    "vanliga_halsningar": {"sv": "Vänliga hälsningar,", "en": "Best regards,"},
}
STANDARD: dict[str, str] = {"ton": "avslappnad", "tilltal": "spegla", "avslutning": "halsningar"}

_TONTEXT = {
    "avslappnad": "Avslappnad: som till en kollega på ett annat företag. Vardagliga ord, inget slang.",
    "neutral": "Neutral: vänlig och saklig, utan utrop och utan småprat.",
    "formell": "Formell: artig och korrekt, hela meningar. Fortfarande korta meningar och vanliga ord.",
}
#: Den som skriver Ni, Er eller "Med vänlig hälsning" till oss vill bli tilltalad så.
_FORMELLT = re.compile(r"(?<![.!?\n]\s)(?<!^)\b(?:Ni|Er|Ert|Era)\b|\bBäste\b|\bHerr\b|\bFru\b", re.MULTILINE)


def normalisera(varde: Any) -> dict[str, str]:
    """Kundens tonval (`agent_configs.settings["svarston"]`). Ett okänt värde
    blir standard, det fäller aldrig något."""
    val = varde if isinstance(varde, dict) else {}
    return {
        "ton": val.get("ton") if val.get("ton") in TONER else STANDARD["ton"],
        "tilltal": val.get("tilltal") if val.get("tilltal") in TILLTAL else STANDARD["tilltal"],
        "avslutning": val.get("avslutning") if val.get("avslutning") in AVSLUTNINGAR else STANDARD["avslutning"],
    }


def tontext(val: dict[str, str]) -> str:
    return _TONTEXT[val["ton"]]


def avslutning(val: dict[str, str], sprak: str) -> str:
    return AVSLUTNINGAR[val["avslutning"]]["en" if sprak == "en" else "sv"]


def halsning_for(installningar: dict[str, Any] | None, trad: dict[str, Any] | None) -> str | None:
    """Hälsningsfrasen i ett svar eller en uppföljning, efter kundens val.
    None för det första mejlet, som behåller sin egen (INV-LEADS-UTKAST-002)."""
    trad = trad or {}
    if not trad.get("last_inbound_at") and int(trad.get("outbound_sent_count") or 0) < 1:
        return None
    sprak = "en" if trad.get("language_state") == "en_confirmed" else "sv"
    return avslutning(normalisera((installningar or {}).get("svarston")), sprak)


def tilltal_for(val: dict[str, str], body: str) -> str:
    """"du" eller "ni" i svaret: kundens val, annars prospektets eget tilltal."""
    if val["tilltal"] in ("du", "ni"):
        return val["tilltal"]
    return "ni" if _FORMELLT.search(body or "") else "du"


def tonblock(
    val: dict[str, str], *, tilltal: str, sprak: str, ord_i_svaret: int, saljforsok: bool = False
) -> str:
    langd = "en till tre korta meningar" if ord_i_svaret <= 15 else "två till fem korta meningar"
    if saljforsok:
        # Säljförsöket efter ett nej behöver plats för skälet, nyttan och
        # förslaget (Sebbe 2026-12-15), också när deras svar var en rad.
        langd = "tre till åtta korta meningar, högst 120 ord"
    rader = [f"## Tonen i det här svaret\n- {_TONTEXT[val['ton']]}"]
    if sprak == "en":
        rader.append("- Skriv på engelska: prospektet skrev på engelska.")
    else:
        rader.append(
            "- Tilltala personen med du. Om företaget får du skriva er." if tilltal == "du"
            else "- Tilltala med ni och er: prospektet skriver så, eller så har kunden valt det."
        )
    rader.append(
        f"- Längd: {langd}."
        + ("" if saljforsok else f" Deras svar var på {ord_i_svaret} ord; skriv i samma storlek, hellre kortare.")
    )
    return "\n".join(rader)


# -- Inriktningen per mejltyp ----------------------------------------------------------


@dataclass(frozen=True)
class Inriktning:
    """Vad svaret ska göra. `vinklar` skiljer förslagen åt i angreppssätt, inte
    i ordval. `fraga`: ska svaret sluta med en fråga (None = valfritt)?"""

    text: str
    vinklar: tuple[tuple[str, str], ...]
    fraga: bool | None = True


#: Typerna där Iris gör ett säljförsök till i stället för att tacka och sluta
#: (Sebbe 2026-12-15). De får längre svar och kundens underlag (svar.py).
SALJFORSOKSTYPER = frozenset({"nej", "inte_nu"})
#: Typerna som får ett längre svar (förklaringen behöver plats) och demolänken.
FORKLARANDE_TYPER = frozenset({"fortydligande"})

SALJFORSOK = (
    "Prospektet har tackat nej eller sagt att det inte passar nu, för första gången. Ge inte upp: gör ett, och "
    "bara ett, säljförsök till, byggt på det de faktiskt skrev. Tacka kort för svaret, utan att skriva namnet "
    "igen: det står redan i hälsningen. Läs svaret efter köp- och säljsignaler: skälet de ger (ont om tid, fullt "
    "upp, för få händer, för många kundfrågor, svårt att hinna sälja eller följa upp, att de redan har något) är "
    "oftast just problemet erbjudandet löser. Vänd det skäl de faktiskt gav till nyttan: en mening om vad som "
    "brukar ta tiden hos bolag som deras, och en mening om hur det ni erbjuder tar bort det arbetet, med bara "
    "det som står i underlaget. Skriver de att de har fullt upp eller ont om tid: just då brukar lösningen vara "
    "att effektivisera arbetet framåt. Har de inte skrivit något om tid, säg aldrig att de har fullt upp. Säger "
    "de bara att de inte har behov eller inte är intresserade: ta reda på vad problemet är, med en kort fråga om "
    "hur de i dag hanterar det arbete erbjudandet tar bort. Har de redan en lösning: säg att det är bra och vad "
    "ni tar bort utöver den, utan att döma deras. Föreslå sedan att du går igenom hur det fungerar i praktiken "
    "på 15–20 minuter, på telefon eller video, och visa att du inte vill ta mer av deras tid än nödvändigt. "
    "Argumentera aldrig emot dem, skuldbelägg inte och påstå inget som inte står i underlaget."
)
_FORSOKSVINKLAR = (
    ("nytta", "Vänd skälet de gav till nyttan för dem och föreslå 15–20 minuter på telefon eller video."),
    ("fraga", "Ta reda på vad problemet är: en mening om nyttan och en kort fråga om vad som tar mest tid för "
     "dem i dag, innan du föreslår något."),
)


INRIKTNING: dict[str, Inriktning] = {
    "intresserad": Inriktning(
        "Prospektet är intresserat. Bekräfta kort att det är kul och föreslå ett möte. Ingen pitch: de har redan "
        "sagt ja.",
        (
            ("dag", "Säg att du gärna bokar in ett möte och föreslå en konkret dag. Låt klockslaget vara öppet."),
            ("oppen", "Fråga öppet när det passar med ett möte, utan att nämna en veckodag."),
            ("demo", "Säg att du gärna visar hur det fungerar på en kort visning, och fråga om det passar. En tanke per "
             "mening."),
        ),
    ),
    "fraga": Inriktning(
        "Svara på frågan i första meningen, med det som står i underlaget. Står svaret inte där: säg det rakt ut "
        "och säg att du tar reda på det. Gissa aldrig.",
        (
            ("svar", "Svara rakt på frågan och ställ en lätt följdfråga om deras läge."),
            ("samtal", "Svara rakt på frågan och fråga om de vill se det på ett kort samtal."),
        ),
    ),
    "pris": Inriktning(
        "Prospektet frågar om pris. Står priset i underlaget: säg det, med villkoren. Annars: säg att priset beror "
        "på vad de behöver, och föreslå ett kort samtal så att de får en siffra som stämmer. Nämn aldrig rabatt.",
        (
            ("samtal", "Föreslå ett kort samtal, gärna en konkret dag."),
            ("fraga", "Fråga i stället om det enda du behöver veta för att kunna säga ett pris."),
        ),
    ),
    "invandning": Inriktning(
        "Prospektet tvekar. Ge inte upp, men argumentera aldrig emot dem. Läs vad tvekan egentligen handlar om: "
        "tiden, att de har fullt upp, att de redan har något, priset eller att de inte ser behovet. Det är ofta "
        "just det problemet erbjudandet löser. Säg kort att det är okej, utan att upprepa eller värdera det de "
        "skrev, och koppla sedan just det de tog upp till en sak ur underlaget som tar bort det arbetet för dem. "
        "Talar underlaget för dem (de är till exempel mindre än dem ni säljer till): håll med.",
        (
            ("svar", "Svara på just invändningen med nyttan för dem, och fråga om ni kan ta 15–20 minuter på "
             "telefon eller video så att du visar hur det fungerar i praktiken."),
            ("fraga", "Ta reda på vad problemet är: en mening om nyttan som svarar på det de tog upp, och en kort "
             "fråga om hur de löser det i dag."),
        ),
    ),
    # Ett första nej eller "inte nu" får ETT säljförsök till (Sebbe 2026-12-15,
    # ersätter tacket från 2026-12-13). Ett andra nej spärrar adressen, och en
    # avregistrering eller ett klagomål får aldrig ett utkast (UTAN_UTKAST).
    "inte_nu": Inriktning(
        SALJFORSOK + " Avsluta med att du annars hör av dig vid den tidpunkt uppgiften nämner.",
        _FORSOKSVINKLAR,
        fraga=None,
    ),
    "nej": Inriktning(
        SALJFORSOK + " Avsluta med att du annars kan höra av dig lite längre fram.",
        _FORSOKSVINKLAR,
        fraga=None,
    ),
    "vilka_ar_ni": Inriktning(
        "Prospektet undrar vilka ni är eller hur ni fick adressen. Svara ärligt med källan under \"Källan till "
        "adressen\" och varför ni hörde av er enligt tråden. Säg att du tar bort dem direkt om de vill slippa mejl. "
        "Sälj ingenting.",
        (("svar", "Källan, skälet och erbjudandet om borttagning."), ("kort", "Samma sak, kortare.")),
        fraga=None,
    ),
    "fortydligande": Inriktning(
        "Prospektet förstod inte vad mejlet gällde (\"Hur menar du?\", \"Vad är det här?\"). Det var vårt mejl "
        "som var otydligt. Tacka kort för svaret och ta på dig oklarheten i en kort bisats. Presentera dig med "
        "förnamn och bolaget enligt signaturen, och säg enkelt vad agenten är och vad den skulle göra för just dem, "
        "med en konkret detalj om dem ur underlaget (vad de gör, vilka kunder, orten). Säg sedan nyttan i en mening: "
        "vad de slipper eller får. Föreslå en kort genomgång på 15 minuter. En länk till demon läggs på i kod efter "
        "din text: skriv ingen länk själv, men du får säga att den finns nedan. Lova inget som inte står i underlaget.",
        (
            ("genomgang", "Förklara, och föreslå 15 minuter där du visar konkreta exempel för deras ort och bransch."),
            ("kort", "Samma förklaring kortare, och erbjud genomgången eller demon nedan."),
        ),
        fraga=None,
    ),
    "fel_person": Inriktning(
        # Sebbe 2026-12-18 (SR Energy AB bad oss ta kontakt med en kollega):
        # svaret ska gå att skicka som det står, och få fram kollegans adress.
        "Prospektet säger att någon annan är rätt kontakt. Tacka kort och vänligt för att de tog sig tid att "
        "svara. Har de nämnt en person men ingen mejladress: säg att du gärna hör av dig till personen direkt, och "
        "fråga vilken mejladress du kan nå hen på, med förnamnet om de skrev det. Har de redan gett en adress: tacka, "
        "säg att du hör av dig dit och att du nämner att de tipsade, och ställ ingen fråga. Har de inte nämnt någon: "
        "fråga vem som är rätt person att prata med om det mejlet gällde, och hur du når hen. Ingen pitch och ingen "
        "ursäkt för mejlet: en mening om vad det gällde räcker om de själva verkar osäkra. Lova inget om vad du "
        "skriver till kollegan.",
        (
            ("adress", "Tacka och fråga efter mejladressen till personen de nämnde, eller vem det är och hur du når hen."),
            ("vidare", "Tacka och fråga om de vill skicka vidare mejlet till personen, eller ge dig adressen."),
        ),
        fraga=None,
    ),
    "oklart": Inriktning(
        "Det är oklart vad prospektet menar. Påstå inte att du förstått. Fråga kort vad de undrar över.",
        (("fraga", "Fråga öppet vad de tänkte på."), ("erbjud", "Säg i en mening vad det gällde och fråga om det är av intresse.")),
    ),
}


def inriktning_for(mejltyp: str) -> Inriktning:
    return INRIKTNING.get(mejltyp) or INRIKTNING["oklart"]


# -- Filtret -------------------------------------------------------------------------

#: Fraserna som avslöjar en mall (Sebbe 2026-12-13). Speglas i overlayen.
_FORBJUDET: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(m, re.IGNORECASE), f"standardfrasen \"{namn}\"")
    for m, namn in (
        (r"hoppas\s+(?:att\s+)?(?:detta|det\s+här|mitt)\s+(?:mejl|mail|meddelande)", "Hoppas detta mejl finner dig väl"),
        (r"ta(?:r)?\s+tillfället\s+i\s+akt", "ta tillfället i akt"),
        (r"tack\s+för\s+(?:ditt|ert|er)\s+intresse", "Tack för ditt intresse"),
        (r"ser\s+fram\s+emot\s+(?:ett\s+)?(?:fortsatt|gott|framtida)\s+samarbete", "ser fram emot ett fortsatt samarbete"),
        (r"pass(?:a|ar)\s+på\s+att", "passa på att"),
        (r"som\s+(?:jag\s+)?tidigare\s+nämn(?:ts|de)", "Som tidigare nämnts"),
        (r"(?:bara|ville\s+bara)\s+kolla(?:r)?\s+(?:in|läget|av)", "bara kollar in"),
        (r"(?:bara\s+)?en\s+(?:snabb|vänlig|liten)\s+påminnelse", "bara en snabb påminnelse"),
        (r"\bvill(?:e)?\s+bara\s+(?:höra|följa\s+upp|stämma\s+av|påminna)", "påminnelsen \"jag ville bara höra\""),
        (r"\bfölj(?:er|a)\s+upp\s+(?:på\s+)?mitt\s+(?:förra|tidigare|senaste)", "påminnelsen \"följer upp mitt förra mejl\""),
        (r"\bjag\s+har\s+inte\s+(?:hört|fått)\s+(?:något|svar)|\beftersom\s+(?:du|ni)\s+inte\s+(?:har\s+)?svarat", "förebråelsen att de inte svarat"),
        (r"tveka\s+(?:inte|gärna\s+inte)\s+(?:att|på\s+att)", "tveka inte att"),
        (r"(?:du|ni)\s+(?:nämnde|skrev|sa)\s+att\s+(?:du|ni)\s+(?:är|var)\s+intressera", "Du nämnde att du är intresserad av"),
        (r"det\s+låter\s+(?:fint|bra|kul|roligt)\s+att\s+det\s+(?:kan\s+vara|är)\s+intressant", "Det låter fint att det är intressant"),
        # Svaret på ett ja: att deras intresse "låter kul" är att betygsätta det egna erbjudandet (2026-12-14).
        (r"\bdet\s+låter\s+(?:väl\s+)?(?:kul|roligt)\b(?!\s+att)", "Det låter kul"),
        (r"\bdet\s+(?:låter|är)\s+(?:(?:helt|fullt|mycket|väldigt|bara|ju)\s+)?(?:klokt|rimligt|smidigt|hektiskt|förståeligt)\b",
         "Det låter klokt"),
        (r"tider\s+som\s+passar\s+(?:oss|mig)\s*:", "Här är några tider som passar oss"),
        (r"svara\s+med\s+den\s+tid", "Svara med den tid som passar"),
        (r"i\s+hope\s+this\s+(?:email|message)\s+finds\s+you", "I hope this email finds you well"),
        (r"thank\s+you\s+for\s+your\s+interest", "Thank you for your interest"),
        (r"just\s+checking\s+in", "just checking in"),
    )
)
_TIDSZON = re.compile(
    r"\b(?:svensk|lokal)\s+tid\b|\bswedish\s+time\b|\bCES?T\b|\bGMT\b|\bUTC\b|Europe/\w+", re.IGNORECASE
)
_LISTA = re.compile(r"^\s*(?:[-*•–]|\d{1,2}[.)])\s+\S", re.MULTILINE)
_MARKDOWN = re.compile(r"\*\*|__|^#{1,6}\s|`", re.MULTILINE)
_PLATSHALLARE = re.compile(r"\[[^\]\n]{1,60}\]|\{[^}\n]{1,60}\}|<[a-zåäö_ ]{2,40}>|\bXX+\b", re.IGNORECASE)
_TANKSTRECK = re.compile(r"\s[–—]\s|—")
_KLOCKSLAG = re.compile(
    r"\bkl(?:ockan|\.)?\s*\d{1,2}(?:[:.]\d{2})?|\b(?:[01]?\d|2[0-3])[:.][0-5]\d\b(?!\s*(?:kr|%))|\b\d{1,2}\s*(?:am|pm)\b", re.IGNORECASE
)
_VECKODAG = {
    0: r"måndag(?:en)?|monday", 1: r"tisdag(?:en)?|tuesday", 2: r"onsdag(?:en)?|wednesday",
    3: r"torsdag(?:en)?|thursday", 4: r"fredag(?:en)?|friday", 5: r"lördag(?:en)?|saturday",
    6: r"söndag(?:en)?|sunday",
}
_MANAD = {
    1: "januari|january", 2: "februari|february", 3: "mars|march", 4: "april", 5: "maj",
    6: "juni|june", 7: "juli|july", 8: "augusti|august", 9: "september", 10: "oktober|october",
    11: "november", 12: "december",
}
_NARA_DAG = re.compile(r"\b(?:i\s*morgon|imorgon|i\s*övermorgon|tomorrow|senare\s+i\s*dag|later\s+today)\b", re.IGNORECASE)
_DU = re.compile(r"\b(?:du|dig|din|ditt|dina)\b", re.IGNORECASE)
_HALSNINGSRAD = re.compile(r"^\s*(?:hej|hejsan|hallå|god\s+dag|hi|hello|hey|dear)\b[^.!?\n]{0,40}[,!.]?\s*$", re.IGNORECASE)
_AVSLUTSRAD = re.compile(
    r"^\s*(?:(?:med\s+)?(?:vänlig[a]?|bästa)\s+hälsning(?:ar)?|hälsningar|mvh|best(?:\s+regards)?|kind\s+regards|regards)\s*,?\s*$",
    re.IGNORECASE,
)


def veckodagar_i(text: str) -> set[int]:
    return {d for d, m in _VECKODAG.items() if re.search(rf"\b(?:{m})\b", text or "", re.IGNORECASE)}


def manader_i(text: str) -> set[int]:
    return {n for n, m in _MANAD.items() if re.search(rf"\b(?:{m})\b", text or "", re.IGNORECASE)}


def brodtext(text: str) -> str:
    """Texten utan hälsningsrad och avslutningsfras: det filtret mäter."""
    rader: list[str] = []
    for rad in (text or "").strip().split("\n"):
        if _AVSLUTSRAD.match(rad):
            break
        if not rader and (not rad.strip() or _HALSNINGSRAD.match(rad)):
            continue
        rader.append(rad)
    return "\n".join(rader).strip()


def meningar(text: str) -> list[str]:
    return [m for m in re.split(r"(?<=[.!?])\s+", " ".join(brodtext(text).split())) if re.search(r"\w", m)]


def med_fraga(text: str, fraga: str) -> str:
    """Texten med `fraga` som nästa steg: den ersätter frågan texten slutar
    med, annars läggs den sist. Ett mejl har ett nästa steg, inte två."""
    stycken = (text or "").rstrip().split("\n\n")
    # "kl. 10.00" är ingen meningsgräns: frågan kan redan bära en tid.
    sista = re.split(r"(?<=[.!?])(?<!\bkl\.)\s+", stycken[-1].strip(), flags=re.IGNORECASE)
    if sista[-1].endswith("?"):
        sista[-1] = fraga
        return "\n\n".join([*stycken[:-1], " ".join(sista)])
    return "\n\n".join([*stycken, fraga]).strip()


@dataclass(frozen=True)
class Krav:
    """Det filtret prövar för ett visst förslag."""

    sprak: str = "sv"
    tilltal: str = "du"
    max_ord: int = 90
    max_meningar: int = 5
    #: True = exakt en fråga, False = ingen, None = högst en.
    fraga: bool | None = True
    #: Dagarna texten får nämna. None = dagar prövas inte (frågan gäller något annat).
    dagar: tuple[date, ...] | None = ()
    #: Dagen som texten räknar "nästa vecka" från.
    idag: date | None = None
    manader: frozenset[int] = field(default_factory=frozenset)
    #: Prospektets egna ord: en dag eller månad de själva nämnt får upprepas.
    deras_text: str = ""
    #: Texten ska säga att det gäller ett möte, en visning eller ett samtal:
    #: "Hur ser det ut på tisdag?" lämnar prospektet att gissa (Sebbe 2026-12-14).
    mote: bool = False
    #: Texten ska säga "nästa vecka": "slutet av veckan" kan vara den här.
    nasta_vecka: bool = False
    #: Kundens möteslängd. Texten får inte lova en annan. None = prövas inte.
    minuter: int | None = None
    #: Säljförsöket (Sebbe 2026-12-15): prospektets egna ord, utan underlaget.
    #: Texten får säga att de har fullt upp bara om de själva skrivit något om
    #: tid. None = prövas inte.
    kundens_ord: str | None = None


@dataclass(frozen=True)
class Forslagsplan:
    """Ett förslag: vinkeln, vad det ska göra och vad filtret kräver. Koden
    lägger till `kodstycke` (tider, bekräftelser) efter modellens text, och
    `mote_data` följer med förslaget när det väljs."""

    vinkel: str
    uppdrag: str
    krav: Krav
    kodstycke: str | None = None
    mote_data: dict[str, Any] | None = None


@dataclass(frozen=True)
class Fynd:
    text: str
    #: Ett hårt fynd köas aldrig: det är ett sakfel, inte en smakfråga.
    hart: bool = False


#: Det som lovas åt en människa att skicka, och villkor som låter som fakta
#: (provet 2026-12-14: "vår digitala katalog", "vi har ingen minimigräns").
#: Ordet får stå när det finns i underlaget.
_LOFTEN = re.compile(
    r"\b\w*(?:katalog|broschyr|sammanställning|prislista|produktblad|checklista|offert|lathund)\w*\b"
    r"|\b(?:ingen|inga)\s+(?:minimi\w*|undre\s+gräns|nedre\s+gräns|bindningstid|startavgift\w*|uppsägningstid)\b"
    r"|\b(?:alla\s+storlekar|oavsett\s+storlek|gratis|utan\s+kostnad|kostnadsfri\w*)\b"
    r"|\bi\s+efterhand\b|\bpå\s+egen\s+hand\b|\binstallera\w*|\bbyta\s+(?:\w+\s+){0,2}system\w*",
    re.IGNORECASE,
)
#: Hur lång tid det tar att komma igång, i ord (siffror tar grounding_gate).
_STARTTID = re.compile(r"\b(?:kvart|halvtimme|halvtimma|timme|timma|dag|vecka|minuter)\b", re.IGNORECASE)
_START = re.compile(r"\b(?:igång|installera\w*|sätta\s+upp|uppstart\w*)\b", re.IGNORECASE)
#: Ett egennamn inne i en mening: versal efter gemen eller komma.
_EGENNAMN = re.compile(r"(?<=[a-zåäö0-9,] )[A-ZÅÄÖ][a-zåäöé]{2,}\b")
_ALLTID_KANDA = frozenset({"sverige", "sveriges", "norden"})
_LOFTESSTAM = re.compile(
    r"katalog|broschyr|sammanställning|prislista|produktblad|checklista|offert|lathund|kostnadsfri", re.IGNORECASE
)


def loften_utan_stod(text: str, underlag: str) -> list[Fynd]:
    """Löften och villkor som inte står i underlaget. Hårda fynd: en människa
    hade fått hålla dem."""
    kallan = " ".join(underlag.lower().split())
    ut: list[Fynd] = []
    for m in _LOFTEN.finditer(brodtext(text)):
        ord_ = " ".join(m.group(0).lower().split())
        stam = _LOFTESSTAM.search(ord_)
        if (stam.group(0).lower() if stam else ord_) not in kallan:
            ut.append(Fynd(f"\"{ord_}\" står inte i underlaget: lova inget som inte finns där", True))
    for mening in meningar(text):
        tid = _STARTTID.search(mening)
        if tid and _START.search(mening) and not any(
            tid.group(0).lower() in k.lower() and _START.search(k) for k in re.split(r"(?<=[.!?])\s+|\n", underlag)
        ):
            ut.append(Fynd(f"\"{mening}\": hur lång tid det tar att komma igång står inte i underlaget", True))
    return ut


def namn_utan_stod(text: str, underlag: str) -> list[Fynd]:
    """Orter, kunder och verktyg som inte står i underlaget (provet
    2026-12-14: "tre färdiga exempel på företag i Göteborg" till ett bolag
    vars ort ingen visste)."""
    kallan = underlag.lower()
    ut: list[Fynd] = []
    for m in _EGENNAMN.finditer(" ".join(brodtext(text).split())):
        namn = m.group(0).lower()
        if namn not in _ALLTID_KANDA and namn not in kallan and namn.removesuffix("s") not in kallan:
            ut.append(Fynd(f"\"{m.group(0)}\" står inte i underlaget: nämn ingen ort, kund eller verktyg som inte finns där", True))
    return ut


_NASTA_VECKA = re.compile(r"\bnästa\s+vecka\b|\bnext\s+week\b", re.IGNORECASE)
_MINUTER = re.compile(r"\b(\d+)[\s-]*min(?:uter|utes?|uters)?\b", re.IGNORECASE)
_MOTE = re.compile(
    r"\b(?:\w*möte\w*|mötas|ses|träffas|\w*samtal\w*|\w*visning\w*|visa[rs]?|demo\w*|"
    r"meet(?:ing)?|call|chat|show|walk\s+you\s+through)\b",
    re.IGNORECASE,
)


def angav_egen_tid(text: str) -> bool:
    """Har prospektet själv nämnt en dag, månad eller vecka? Då ska svaret
    inte tvingas till "nästa vecka"."""
    return bool(veckodagar_i(text) or manader_i(text) or re.search(r"\b(?:veckan?|veckor|weeks?)\b", text, re.IGNORECASE))


#: Det utkastet säger om deras tid ("just när det är fullt upp").
_FULLT_UPP = re.compile(
    r"\b(?:fullt\s+upp|mycket\s+att\s+göra|ont\s+om\s+tid|hinner\s+inte|inte\s+hinner|tidsbrist|upptagna|"
    r"mycket\s+på\s+bordet|busy)\b",
    re.IGNORECASE,
)
#: Det prospektet själv kan ha skrivit om sin tid.
_TID_I_SVARET = re.compile(
    r"\b(?:tid|tiden|hinn\w*|att\s+göra|fullt\s+upp|upptag\w*|stress\w*|belast\w*|kapacitet|resurser|"
    r"mycket\s+på\s+bordet|busy|time)\b",
    re.IGNORECASE,
)


def tid_i_svaret(text: str) -> bool:
    """Har prospektet skrivit något om sin tid eller sin arbetsbörda?"""
    return bool(_TID_I_SVARET.search(egen_text(text or "")))


def granska(text: str, krav: Krav) -> list[Fynd]:
    """Allt i texten som bryter mot tonen eller mot det koden vet. Tom lista =
    rent. Faktagrinden (grounding_gate, gissnings_gate) körs bredvid den här."""
    kropp = brodtext(text)
    if not kropp:
        return [Fynd("texten är tom", True)]
    ut: list[Fynd] = []
    if _MARKDOWN.search(kropp) or _LISTA.search(kropp):
        ut.append(Fynd("listor, rubriker eller fetstil: skriv löpande text", True))
    if _PLATSHALLARE.search(text):
        ut.append(Fynd("en platshållare som ingen fyllt i", True))
    if _TIDSZON.search(kropp):
        ut.append(Fynd("en tidszon eller \"svensk tid\": båda vet vilken tid som gäller", True))
    for monster, namn in _FORBJUDET:
        if monster.search(kropp):
            ut.append(Fynd(namn))
    if _TANKSTRECK.search(kropp):
        ut.append(Fynd("tankstreck: dela meningen eller använd komma"))
    ord_ = len(re.findall(r"\w+", kropp))
    if ord_ > krav.max_ord:
        ut.append(Fynd(f"{ord_} ord: högst {krav.max_ord}"))
    antal = len(meningar(kropp))
    if antal > krav.max_meningar:
        ut.append(Fynd(f"{antal} meningar: högst {krav.max_meningar}"))
    if kropp.count("!") > 2:
        ut.append(Fynd("för många utropstecken: högst två"))

    fragor = kropp.count("?")
    if fragor > 1:
        ut.append(Fynd("flera frågor: ett enda nästa steg"))
    elif krav.fraga is True and not fragor:
        ut.append(Fynd("inget nästa steg: sluta med en lätt fråga"))
    elif krav.fraga is False and fragor:
        ut.append(Fynd("en fråga där svaret bara ska avsluta vänligt"))

    if krav.mote and not _MOTE.search(kropp):
        ut.append(Fynd("det framgår inte vad tiden gäller: säg att det är ett möte, en visning eller ett samtal"))
    if krav.nasta_vecka and not _NASTA_VECKA.search(kropp):
        ut.append(Fynd("det framgår inte vilken vecka: skriv \"nästa vecka\""))

    if krav.minuter is not None:
        langder = {int(m) for m in _MINUTER.findall(kropp)} - {int(m) for m in _MINUTER.findall(krav.deras_text)}
        if langder - {krav.minuter}:
            ut.append(Fynd(f"fel möteslängd: mötet är {krav.minuter} minuter", True))

    if krav.dagar is not None:
        deras_siffror = set(re.findall(r"\d+", krav.deras_text))
        if any(not set(re.findall(r"\d+", m.group(0))) <= deras_siffror for m in _KLOCKSLAG.finditer(kropp)):
            ut.append(Fynd("ett klockslag som ingen angett: låt tiden vara öppen", True))
        if _NARA_DAG.search(kropp) and not _NARA_DAG.search(krav.deras_text):
            ut.append(Fynd("\"imorgon\" eller \"senare idag\": utkastet kan skickas en annan dag", True))
        namnda = veckodagar_i(kropp)
        tillatna = {d.weekday() for d in krav.dagar}
        if namnda - tillatna - veckodagar_i(krav.deras_text):
            ut.append(Fynd("en veckodag som inte står under Dagar du får nämna", True))
        elif (namnda & tillatna) - veckodagar_i(krav.deras_text) and krav.idag and not _sager_vilken_vecka(kropp, krav.dagar, krav.idag):
            ut.append(Fynd("en veckodag utan att det framgår vilken vecka: skriv \"nästa vecka\" eller datumet", True))
        if manader_i(kropp) - krav.manader - {d.month for d in krav.dagar} - manader_i(krav.deras_text):
            ut.append(Fynd("en månad eller ett datum som ingen angett", True))
    if krav.kundens_ord is not None and _FULLT_UPP.search(kropp) and not tid_i_svaret(krav.kundens_ord):
        ut.append(Fynd("säger att de har fullt upp, men det har de inte skrivit: bygg på skälet de faktiskt gav", True))
    if krav.sprak != "en" and krav.tilltal == "ni" and _DU.search(kropp):
        ut.append(Fynd("du-tilltal: prospektet skriver ni"))
    for pastaende in konversation.handlingspastaenden(kropp):
        ut.append(Fynd(f"påstår att något redan är gjort (\"{pastaende}\")"))
    return ut


def _sager_vilken_vecka(text: str, dagar: Sequence[date], idag: date) -> bool:
    """Framgår det vilken vecka dagen gäller? "Nästa vecka" räcker när dagarna
    ligger där, annars datumet. På fredag till söndag är "på tisdag" entydigt."""
    nasta = ligger_nasta_vecka(dagar, idag)
    if nasta and (_NASTA_VECKA.search(text) or idag.weekday() >= 4):
        return True
    return any(re.search(rf"\b{d.day}\b", text) and d.month in manader_i(text) for d in dagar)


def ligger_nasta_vecka(dagar: Sequence[date], idag: date) -> bool:
    return all(d.isocalendar()[:2] == _nasta_vecka(idag) for d in dagar)


def _nasta_vecka(idag: date) -> tuple[int, int]:
    from datetime import timedelta

    return (idag + timedelta(days=7 - idag.weekday())).isocalendar()[:2]


def fyndtext(fynd: Sequence[Fynd]) -> str:
    return "\n".join(f"- {f.text}" for f in fynd)
