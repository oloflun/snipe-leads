"""Erbjudandena i Iris kalla mejl: katalog, kundens val, tilldelning och mätning.

Antons beställning 2026-10-10: A/B-testa de erbjudanden kunden väljer, mät
resultaten löpande och kunna byta erbjudande enkelt.

## Var delarna bor

- **Katalogen** är `agent-core/prompts/leads-erbjudanden.md`: ett `## nyckel`-
  avsnitt per erbjudande, och de gemensamma reglerna överst. Läses en gång
  per process, samma mönster som `leads_systemprompt.skrivstil`.
- **Kundens val** står i leads-agentens inställningar
  (`agent_configs.settings["erbjudanden"]`, samma ställe som `signatur`):
  `{"aktiva": [{"nyckel", "vikt"}], "villkor": {nyckel: text},
  "egna": {nyckel: {"namn", "form"}}}`. `egna` är kundens egna erbjudanden
  (Anton 2026-10-25: kunden listar sina erbjudanden, och agenten anpassar dem
  till varje prospekt); katalogens nycklar fungerar som förut.
- **Formen** (`FORMER`) är mejlets struktur: A rakt på, B med frågan om
  vilket av två moment som tar mest tid. Två erbjudanden med samma villkor
  och olika form A/B-testar formen.
- **Tilldelningen** sker per prospekt i utkaststeget (`for_trad`), och valet
  sparas som en `offers`-rad per kund och nyckel plus `outreach_threads.offer_id`
  (migration 010, tabellerna fanns men användes inte).
- **Mätningen** räknas ur trådarnas verkliga läge (`storage.erbjudande_utfall`)
  och sammanställs här (`sammanstall`).

## Invarianterna

- Villkoren är kundens text och det enda mejlet får lova om erbjudandet.
  Katalogen innehåller inga villkor. Villkoren går ordagrant in i ärendet
  (användarpositionen, INV-SEC-009), aldrig i systemprompten, och in i
  faktagrindens underlag så att deras siffror släpps igenom men inga andra.
- Ett erbjudande är bara valbart med ifyllda villkor.
- Inget valbart erbjudande = exakt dagens beteende: inget block, ingen rad.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from ..agentcore.registry import AGENT_CORE_ROOT

logger = logging.getLogger("snajp-support.leads.erbjudanden")

KATALOG_FIL = AGENT_CORE_ROOT / "prompts" / "leads-erbjudanden.md"

#: Kundens villkor per erbjudande, i tecken. Längre än så är det ett avtal,
#: inte ett erbjudande i ett kallt mejl.
VILLKOR_MAX = 600
VIKT_MAX = 10
NAMN_MAX = 60
_EGEN_NYCKEL = re.compile(r"^[a-z0-9_-]{1,40}$")
#: Kundens ämnesrader per produkt (Sebbe 2026-10-29), i tecken och antal.
AMNE_MAX = 90
AMNEN_MAX = 40

#: Brödtextens tak per form i första mejlet (struktur A), hälsningen oräknad.
#: Anton 2026-11-06 (förslag 1): A låg på median 105 ord och 96 av 105 över
#: formens 90, så A blev en mening per steg. Form B har en mening till, frågan.
#: Stilgrinden prövar taket (stilkontroll.kontrollera(tak=…)).
ORDTAK = {"rak": 80, "fraga": 90}

#: Ingången och produktmeningen i struktur A (Anton 2026-11-06, förslag 1):
#: ett konstaterande om dem som produktmeningen tar vid ifrån, i stället för
#: "utmaningen" som blev "Att … är en balansgång" i 57 av 105 mejl.
#: Anton 2026-11-07: "konstaterande om deras verksamhet" blev bolagets
#: verksamhetsbeskrivning ("[Webbutiken] erbjuder …", "[Plattformen] arbetar för att …") i
#: sex av nio, opersonligt och mallaktigt. Ingången är det konkreta i deras
#: vardag som produkten tar vid ifrån, som i förslagets exempel ("Ni lägger de
#: flesta golven åt fastighetsbolag …", "Dina kunder frågar ofta om …").
_INGANG_A = (
    "ingången, en mening om högst 20 ord skriven till dem, med \"ni\" (\"du\") eller deras kunder som subjekt "
    "och aldrig bolagets namn: det konkreta i deras vardag som produkten tar vid ifrån och som går att anta "
    "ur deras verksamhet enligt researchen. För en agent som hittar kunder: vilka kunder de säljer till eller "
    "arbetar åt, så konkret som underlaget tillåter (bransch, ort), så att produkten kan ta fram fler sådana. "
    "För en supportagent: vad deras kunder (hyresgäster, medlemmar, gäster) hör av sig om, en eller två "
    "konkreta frågor de ställer, aldrig bara bolagets bransch eller produktkategori. En egen huvudsats, aldrig en beskrivning av bolaget eller "
    "vad det erbjuder, aldrig en bisats som leder in i produktmeningen (\"När ni …\"), aldrig en abstrakt utmaning eller "
    "balansgång och aldrig en fråga"
)
_PRODUKTMENING_A = (
    "produktmeningen, högst 25 ord: produkten namnges först och tar vid där ingången slutar (\"fler sådana "
    "kunder\", \"de frågorna\"), med utfallet nedan översatt till deras verksamhet"
)

#: Mejlets form (Anton 2026-10-25): (namn, regler). Reglerna beskriver
#: rörelsen, aldrig färdiga meningar, så att mejlen inte blir kopior.
FORMER: dict[str, tuple[str, str]] = {
    "rak": (
        "A, rakt på",
        f"Efter hälsningen, i den här ordningen och inget annat: (1) {_INGANG_A}; (2) {_PRODUKTMENING_A}. "
        "(1) och (2) är första stycket. (3) Erbjudandet med villkorens innehåll, en eller två korta "
        "meningar; (4) avslutet, villkorens handling som en vardaglig inbjudan, en mening om högst 20 ord. "
        f"Ingen fråga och ingen mening utöver dessa. Hela brödtexten högst {ORDTAK['rak']} ord.",
    ),
    "fraga": (
        "B, med en fråga",
        f"Hela brödtexten högst {ORDTAK['fraga']} ord. Efter hälsningen, i den här ordningen: (1) {_INGANG_A}; "
        "(2) en fråga om högst 15 ord om vilket av två konkreta moment som tar mest tid för dem i dag. "
        "Båda momenten är saker produkten gör enligt dess nytta, aldrig något den inte gör: " + "{moment}" + "; "
        f"(3) {_PRODUKTMENING_A}, i båda delarna; (4) erbjudandet med villkorens innehåll, en eller två "
        "korta meningar; (5) avslutet, villkorens handling som en vardaglig inbjudan, högst 20 ord. "
        "Frågan står aldrig sist.",
    ),
}
#: Frågans två moment i form B. Utan känd produkt får modellen båda paren och
#: väljer; med Snajps produkt väljs paret i kod (omskrivningen 2026-10-29: ett
#: supportmejl frågade om att "hitta nya kunder" och lovade att Supportagenten
#: tog hand om det).
_MOMENT = {
    "leads": "att hantera de förfrågningar som redan kommer in eller att hitta nya kunder, inga andra moment",
    "support": "att gå igenom kundmejlen eller att sitta i supportchattarna, inga andra moment; aldrig att hitta nya kunder",
    None: (
        "för en leadsagent att hantera de förfrågningar som redan kommer in eller att hitta nya kunder, "
        "för en supportagent att gå igenom kundmejlen eller att sitta i supportchattarna"
    ),
}


def formregler(form: str, produkt: str | None = None) -> str:
    """Formens regler, med frågans moment för `produkt` i form B."""
    from .stilkontroll import produktslag

    return FORMER[form][1].replace("{moment}", _MOMENT[produktslag(produkt)])


#: Skickade mejl per arm innan någon arm får kallas ledande.
MIN_SKICKADE = 30
#: Signifikansnivån för tvåproportionstestet.
ALFA = 0.05

_OM_FILEN = re.compile(r"^> \*\*Om filen:\*\*.*\n+", re.MULTILINE)
#: Raderna i ett avsnitt som är katalogens metadata, inte skrivregler.
_METARAD = re.compile(r"^\*\*(?:Namn|Kräver villkor):\*\*.*\n?", re.MULTILINE)
_NAMN = re.compile(r"^\*\*Namn:\*\*\s*(.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Erbjudande:
    nyckel: str
    namn: str
    #: Avsnittets skrivregler (hävstång, hur mejlet bär det, uppmaning, undvik).
    #: Tom för kundens egna erbjudanden: villkoren är hela erbjudandet.
    regler: str
    form: str = "rak"


@lru_cache(maxsize=1)
def _las() -> tuple[str, dict[str, Erbjudande]]:
    text = _OM_FILEN.sub("", KATALOG_FIL.read_text(encoding="utf-8"))
    delar = re.split(r"(?m)^## ", text)
    # Huvudet: titeln bort, de gemensamma reglerna kvar.
    gemensamt = re.sub(r"^# .*\n+", "", delar[0]).strip()
    katalog: dict[str, Erbjudande] = {}
    for del_ in delar[1:]:
        nyckel, _, kropp = del_.partition("\n")
        namn = _NAMN.search(kropp)
        katalog[nyckel.strip()] = Erbjudande(
            nyckel=nyckel.strip(),
            namn=namn.group(1).strip() if namn else nyckel.strip(),
            regler=_METARAD.sub("", kropp).strip(),
        )
    return gemensamt, katalog


def katalog() -> dict[str, Erbjudande]:
    """Nyckel → erbjudande, i filens ordning."""
    return _las()[1]


def gemensamt() -> str:
    """De gemensamma reglerna som följer med varje erbjudande."""
    return _las()[0]


# -- Kundens val ----------------------------------------------------------


#: Villkoren för ett erbjudande: en text som gäller alla produkter, eller en
#: text per produkt ({kundens produktnamn: text}). Per produkt sedan
#: 2026-10-10: varv 3 av provkörningen gav ett Supportagent-mejl Iris-villkoret
#: "tio bolag med färdiga mejl", eftersom villkoren bara fanns per erbjudande.
Villkor = str | dict[str, str]


def _villkoret(raw: Any) -> Villkor | None:
    if isinstance(raw, str):
        return raw.strip()[:VILLKOR_MAX] or None
    if isinstance(raw, dict):
        per = {
            str(p).strip(): v.strip()[:VILLKOR_MAX]
            for p, v in raw.items()
            if str(p).strip() and isinstance(v, str) and v.strip()
        }
        return per or None
    return None


def villkor_for(villkor: Villkor | None, produkt: str | None) -> str:
    """Villkoret som gäller för `produkt`, eller "". En text för alla gäller
    alltid; en text per produkt bara när researchen valt en av kundens
    produkter (namnet jämförs utan hänsyn till versaler)."""
    if isinstance(villkor, str):
        return villkor
    if isinstance(villkor, dict) and produkt:
        nyckel = produkt.strip().casefold()
        return next((v for p, v in villkor.items() if p.casefold() == nyckel), "")
    return ""


def produkt_ur_research(research_summary: str) -> str | None:
    """Produkten researchen valde (`vald_produkt` eller `produkt`, som
    {namn, nytta} eller ett namn), ur utkastets research-JSON."""
    try:
        fynd = json.loads(research_summary or "{}")
    except (TypeError, ValueError):
        return None
    if not isinstance(fynd, dict):
        return None
    vald = fynd.get("vald_produkt") or fynd.get("produkt")
    namn = str((vald.get("namn") if isinstance(vald, dict) else vald) or "").strip()
    return namn or None


def produkt_nu(
    namn: str | None, text: str, produkter: list[dict[str, str]]
) -> dict[str, str] | None:
    """Kundens produkt i dag ({namn, nytta}) för ett utkast, eller None.

    Omskrivningen av Snajps kö 2026-10-29 ("Skapa om utkast" ur sparad
    research): 31 av 243 leads hade en research där produkten saknades eller
    hette något annat än i dag. Då valdes inget erbjudande, mejlet tog
    researchens gamla erbjudandeförslag ("prova gratis i två månader") och
    varken piloten eller ämnesraderna kom med. Ordningen: samma namn, samma
    kortform före kommat, det ena namnet början på det andra, samma slag av
    Snajps agenter; utan namn det första produktnamnet som står i `text`
    (stammen, så att "Vår Supportagent" räknas), sedan det först nämnda slaget
    av Snajps agenter ("vår AI-support"); och har kunden bara en produkt är
    det den. Uppföljningarna läser produkten ur trådens skickade mejl så
    (Sebbe 2026-10-31): 127 av 418 väntande i main nämnde ingen produkt med
    dess fulla namn."""
    from .stilkontroll import produktslag, produktstam

    if not produkter:
        return None

    def kort(s: str) -> str:
        return s.split(",")[0].strip().casefold()

    def i_text(p: dict[str, str]) -> str:
        stam = produktstam(p["namn"])
        return stam if len(stam) >= 4 else kort(p["namn"])

    if namn and namn.strip():
        n = namn.strip().casefold()
        for prov in (
            lambda p: p["namn"].casefold() == n,
            lambda p: kort(p["namn"]) == kort(n),
            lambda p: len(kort(n)) >= 4 and (p["namn"].casefold().startswith(kort(n)) or n.startswith(kort(p["namn"]))),
            lambda p: produktslag(n) is not None and produktslag(p["namn"]) == produktslag(n),
        ):
            traff = next((p for p in produkter if prov(p)), None)
            if traff:
                return traff
    lag = (text or "").casefold()
    forst = sorted(
        ((lag.find(i_text(p)), p) for p in produkter if i_text(p) and i_text(p) in lag),
        key=lambda t: t[0],
    )
    if forst:
        return forst[0][1]
    slag = sorted(
        ((m.start(), p) for p in produkter if produktslag(p["namn"])
         for m in [_SLAGORD[produktslag(p["namn"])].search(lag)] if m),
        key=lambda t: t[0],
    )
    if slag:
        return slag[0][1]
    return produkter[0] if len(produkter) == 1 else None


#: Orden som bär Snajps agenters slag i en text utan produktnamnet.
_SLAGORD = {"support": re.compile(r"support"), "leads": re.compile(r"\biris\b|\bleads")}


def normalisera(raw: Any) -> dict[str, Any]:
    """Kundens sparade val, tolerant läst: okända nycklar faller bort, vikten
    hålls inom 0–10 och villkoren strippas. Skrivvägen (`validera`) är strikt;
    läsvägen ska aldrig fälla en körning för ett gammalt värde."""
    raw = raw if isinstance(raw, dict) else {}
    kat = katalog()
    egna = {
        str(k): {"namn": str(v.get("namn") or "").strip()[:NAMN_MAX], "form": v.get("form") if v.get("form") in FORMER else "rak"}
        for k, v in (raw.get("egna") or {}).items()
        if isinstance(v, dict) and _EGEN_NYCKEL.match(str(k)) and k not in kat and str(v.get("namn") or "").strip()
    }
    kanda = kat.keys() | egna.keys()
    villkor = {
        k: v
        for k, v in ((k, _villkoret(v)) for k, v in (raw.get("villkor") or {}).items())
        if k in kanda and v
    }
    aktiva: list[dict[str, Any]] = []
    for rad in raw.get("aktiva") or []:
        if not isinstance(rad, dict) or rad.get("nyckel") not in kanda:
            continue
        if any(a["nyckel"] == rad["nyckel"] for a in aktiva):
            continue
        try:
            vikt = int(rad.get("vikt", 1))
        except (TypeError, ValueError):
            vikt = 1
        aktiva.append({"nyckel": rad["nyckel"], "vikt": min(max(vikt, 0), VIKT_MAX)})
    amnen = _amnena(raw.get("amnen"))
    kort = _kort_utfall(raw.get("kort_utfall"))
    from .demolank import normalisera as normalisera_demo

    from .webblank import normalisera as normalisera_webbplats

    demo = normalisera_demo(raw.get("demo"))
    webbplats = normalisera_webbplats(raw.get("webbplats"))
    return {
        "aktiva": aktiva, "villkor": villkor, "egna": egna,
        **({"amnen": amnen} if amnen else {}),
        **({"kort_utfall": kort} if kort else {}),
        # Demolänken i varje utkast (Anton 2026-11-15, app/leads/demolank.py).
        **({"demo": demo} if demo else {}),
        # Länken till kundens egen webbplats (tillägget webblank, app/leads/webblank.py).
        **({"webbplats": webbplats} if webbplats else {}),
    }


# -- Det korta utfallet (struktur B) -------------------------------------------
#
# Sebbe 2026-11-05: struktur B (app/leads/utkaststruktur.py) är en fråga om
# ett konkret utfall, "Om Iris kunde ta fram 40–50 nya företag i veckan …,
# skulle det vara till nytta?". Utfallet är kundens text per produkt, inte
# modellens: siffran ska vara en kunden står för, och den går in i
# faktagrindens underlag. Utan text bygger frågan på produktens nytta.

#: Ett utfall är en bisats i en fråga, inte ett stycke.
KORT_UTFALL_MAX = 200


def _kort_utfall(raw: Any) -> dict[str, str]:
    """{produktnamn: utfall}, strippat."""
    if not isinstance(raw, dict):
        return {}
    return {
        str(p).strip(): " ".join(v.split())[:KORT_UTFALL_MAX]
        for p, v in raw.items()
        if str(p).strip() and isinstance(v, str) and v.strip()
    }


def kort_utfall_for(val: dict[str, Any] | None, produkt: str | None) -> str:
    """Kundens korta utfall för `produkt` (namnet utan hänsyn till versaler), eller ""."""
    if not produkt:
        return ""
    nyckel = produkt.strip().casefold()
    return next((v for p, v in ((val or {}).get("kort_utfall") or {}).items() if p.casefold() == nyckel), "")


# -- Ämnesraderna ------------------------------------------------------------
#
# Sebbe 2026-10-29: ämnesraderna ska handla om effektiviseringen, prospektering
# för Iris och support för Supportagenten, ur kundens egen lista. Modellens
# ämnesrader ("Fokus på varje affär", "Nya kunder med höga krav") sa inget om
# vad mottagaren vinner. Listan står per produkt i kundens erbjudandeval
# (`amnen`), och koden väljer raden efter att modellen skrivit mejlet: en regel
# i en prompt är en riktning, ett val i kod en garanti. Utan lista för
# produkten står modellens ämnesrad kvar, så andra kunder märker ingenting.


def _amnena(raw: Any) -> dict[str, list[str]]:
    """{produktnamn: [ämnesrad, …]}, strippat och utan dubbletter."""
    if not isinstance(raw, dict):
        return {}
    ut: dict[str, list[str]] = {}
    for produkt, rader in raw.items():
        if not str(produkt).strip() or not isinstance(rader, list):
            continue
        unika = list(dict.fromkeys(" ".join(str(r).split())[:AMNE_MAX] for r in rader if str(r).strip()))
        if unika:
            ut[str(produkt).strip()] = unika[:AMNEN_MAX]
    return ut


def amnen_for(amnen: dict[str, list[str]] | None, produkt: str | None) -> list[str]:
    """Ämnesraderna för `produkt` (namnet utan hänsyn till versaler), eller []."""
    if not amnen or not produkt:
        return []
    nyckel = produkt.strip().casefold()
    return next((r for p, r in amnen.items() if p.casefold() == nyckel), [])


#: Du-form → ni-form. Listan skrivs i du-form; ett mejl utan namngiven
#: mottagare skrivs i ni-form rakt igenom, ämnesraden medräknad.
_TILL_NI = {"du": "ni", "dig": "er", "din": "er", "ditt": "ert", "dina": "era"}
_DU_ORD = re.compile(r"\b(du|dig|din|ditt|dina)\b", re.IGNORECASE)


def till_ni(amne: str) -> str:
    def byt(m: re.Match[str]) -> str:
        ord_ = _TILL_NI[m.group(1).lower()]
        return ord_.capitalize() if m.group(1)[0].isupper() else ord_

    return _DU_ORD.sub(byt, amne)


def valj_amne(rader: list[str], nyckel: str, *, du: bool) -> str | None:
    """Ämnesraden för ett mejl, deterministisk per `nyckel` (kund och prospekt),
    så att ett omskrivet utkast behåller sin rad. Den första raden är kundens
    starkaste och väger som halva resten, ungefär vart tredje mejl; övriga
    lika. `du` False ger ni-form."""
    if not rader:
        return None
    vikter = [max(1, round((len(rader) - 1) / 2))] + [1] * (len(rader) - 1)
    punkt = int.from_bytes(hashlib.sha256(f"amne:{nyckel}".encode("utf-8")).digest()[:8], "big") % sum(vikter)
    for rad, vikt in zip(rader, vikter):
        if punkt < vikt:
            return rad if du else till_ni(rad)
        punkt -= vikt
    return None  # nås inte: punkt < summan


_UPP_TILL = re.compile(r"\bupp\s+till\s+(\d+)\s*%", re.IGNORECASE)


def behall_upp_till(body: str, villkor: str) -> str:
    """Står villkorens siffra som "upp till 50 %" sätts "upp till" tillbaka när
    mejlet tappat det ("får 50 % rabatt"). Sebbe 2026-10-29: rabatten är upp
    till 50 %, och ett mejl som lovar 50 % rakt av lovar mer än villkoren.
    Siffror som redan står med "upp till" eller "högst" rörs inte."""
    for tal in dict.fromkeys(_UPP_TILL.findall(villkor or "")):
        body = re.sub(
            rf"(?<!upp till )(?<!högst )(?<![\d,.])\b{tal}(\s*)(%|procent)",
            lambda m: f"upp till {tal}{m.group(1)}{m.group(2)}",
            body,
            flags=re.IGNORECASE,
        )
    return body


def armar(val: dict[str, Any] | None) -> dict[str, Erbjudande]:
    """Alla erbjudanden kunden kan slå på: katalogens, sedan kundens egna i
    den ordning de lades till."""
    egna = (val or {}).get("egna") or {}
    return {
        **katalog(),
        **{k: Erbjudande(nyckel=k, namn=e["namn"], regler="", form=e["form"]) for k, e in egna.items()},
    }


def validera(
    aktiva: list[dict[str, Any]],
    villkor: dict[str, Villkor],
    produkter: list[str] | None = None,
    egna: dict[str, Any] | None = None,
    amnen: dict[str, list[str]] | None = None,
    kort_utfall: dict[str, str] | None = None,
    demo: Any = None,
    webbplats: Any = None,
) -> dict[str, Any]:
    """Skrivvägen: kastar ValueError med ett svenskt besked. Typer och
    gränser (vikt 0–10, villkorslängd) prövas redan av API-schemat.
    `produkter` är kundens produktnamn; villkor per produkt måste gälla en av dem.
    `egna`: kundens egna erbjudanden, {nyckel: {namn, form}}.
    `amnen`: ämnesrader per produkt, {produktnamn: [rad, …]}.
    `kort_utfall`: struktur B:s utfall per produkt, {produktnamn: text}.
    `demo`: demolänken, en URL för alla eller {produktnamn: URL}.
    `webbplats`: länken till kundens egen sajt (tillägget webblank), samma form.
    Tillägget prövas i routen, inte här."""
    from .demolank import validera as validera_demo
    from .webblank import validera as validera_webbplats

    demo = validera_demo(demo, list(produkter or []))
    webbplats = validera_webbplats(webbplats, list(produkter or []))
    giltiga = normalisera({"egna": egna})["egna"]
    kat = armar({"egna": giltiga})
    for nyckel, e in (egna or {}).items():
        if nyckel not in giltiga:
            raise ValueError(f"Erbjudandet {nyckel} behöver ett namn och en giltig nyckel.")
        if (e or {}).get("form", "rak") not in FORMER:
            raise ValueError(f"Okänd form för {kat[nyckel].namn}.")
    kanda = {p.strip().casefold() for p in produkter or []}
    for nyckel in [a["nyckel"] for a in aktiva] + list(villkor):
        if nyckel not in kat:
            raise ValueError(f"Okänt erbjudande: {nyckel}.")
    for nyckel, v in villkor.items():
        for produkt in v if isinstance(v, dict) else ():
            if produkt.strip().casefold() not in kanda:
                raise ValueError(
                    f"Villkoren för {kat[nyckel].namn} gäller produkten \"{produkt}\", "
                    "som inte finns bland era produkter."
                )
    for produkt in amnen or {}:
        if produkt.strip().casefold() not in kanda:
            raise ValueError(f"Ämnesraderna gäller produkten \"{produkt}\", som inte finns bland era produkter.")
    for produkt in kort_utfall or {}:
        if produkt.strip().casefold() not in kanda:
            raise ValueError(f"Det korta utfallet gäller produkten \"{produkt}\", som inte finns bland era produkter.")
    nycklar = [a["nyckel"] for a in aktiva]
    if len(nycklar) != len(set(nycklar)):
        raise ValueError("Ett erbjudande står två gånger bland de aktiva.")
    for a in aktiva:
        if not _villkoret(villkor.get(a["nyckel"])):
            raise ValueError(
                f"Fyll i villkoren för {kat[a['nyckel']].namn} innan erbjudandet slås på."
            )
    return normalisera(
        {"aktiva": aktiva, "villkor": villkor, "egna": egna, "amnen": amnen, "kort_utfall": kort_utfall, "demo": demo,
         "webbplats": webbplats}
    )


def valbara(val: dict[str, Any], produkt: str | None = None) -> list[tuple[str, int]]:
    """De aktiva erbjudandena som får användas för ett prospekt vars mejl
    handlar om `produkt`: kända, vikt över noll och med villkor för just den
    produkten. Armarnas ordning, så att tilldelningen inte beror på i vilken
    ordning kunden råkade slå på dem."""
    vikter = {a["nyckel"]: a["vikt"] for a in val.get("aktiva") or []}
    villkor = val.get("villkor") or {}
    return [
        (nyckel, vikter[nyckel])
        for nyckel in armar(val)
        if vikter.get(nyckel, 0) > 0 and villkor_for(villkor.get(nyckel), produkt)
    ]


def tilldela(tenant_id: str, prospect_id: str, armar: list[tuple[str, int]]) -> str | None:
    """Viktad, deterministisk tilldelning: samma prospekt får samma erbjudande
    så länge de aktiva och vikterna är desamma. En hash och inte slumpen, så
    att ett omskrivet utkast inte byter arm och förstör mätningen."""
    total = sum(vikt for _, vikt in armar)
    if total <= 0:
        return None
    digest = hashlib.sha256(f"{tenant_id}:{prospect_id}".encode("utf-8")).digest()
    punkt = int.from_bytes(digest[:8], "big") % total
    for nyckel, vikt in armar:
        if punkt < vikt:
            return nyckel
        punkt -= vikt
    return None  # nås inte: punkt < total


def block(
    nyckel: str, villkor: str, erbjudande: Erbjudande | None = None, produkt: str | None = None, utfall: str = ""
) -> str:
    """Promptblocket för utkaststeget och humanizern. Kundens villkor står
    ordagrant under sin egen rubrik, som katalogens gemensamma regler pekar på.
    `utfall` är kundens korta utfall för produkten (`kort_utfall_for`), som
    produktmeningen översätter; utan det bygger den på produktens nytta."""
    erbjudande = erbjudande or katalog()[nyckel]
    formnamn = FORMER[erbjudande.form][0]
    return (
        "## Erbjudandet i det här mejlet\n"
        # Anton 2026-10-25: erbjudandet lades till som ett stycke, och vinkeln
        # kom ur researchens eget förslag. Nu bär det hela mejlet.
        "Kunden har valt det här erbjudandet för mejlet, och det styr hela mejlet, inte bara ett "
        "stycke. Det går före vinkeln under \"Erbjudandet som styr vinkeln\".\n"
        "- Ingången och produktmeningen bygger på samma konkreta sak hos just dem, och produkten är den "
        "researchen valde.\n"
        "- Översätt erbjudandet till mottagarens verksamhet: vad det betyder för just deras arbete "
        "och kunder. Villkorens innehåll, siffror och löften står kvar oförändrade i sak, och "
        "inget annat lovas.\n"
        # Provkörningen 2026-10-25: Iris "föreslår nya tomter för byggen" och
        # hittar "investerare och tomtägare". Anpassningen hittade på förmågor.
        "- Produkten gör bara det som står i dess nytta i produktlistan och i villkoren. Hitta "
        "aldrig på en förmåga för att passa deras verksamhet: en agent som hittar kunder hittar "
        "inte tomter, investerare, leverantörer eller personal.\n"
        f"- Kort: högst {ORDTAK[erbjudande.form]} ord i brödtexten, i formen nedan och utan andra meningar.\n"
        # Provkörningen 2026-10-10 (scripts/prova_erbjudanden.py): katalogens
        # exempel på uppmaningar gick ordagrant in i mejlen, samma fråga i
        # upp till elva av tolv, och villkor skrivna i ni-form blandade
        # tilltalet i mejl till en namngiven person.
        "- Citaten nedan visar formen, aldrig orden.\n"
        "- Återge villkorens innehåll exakt, varken mer eller mindre, men i mejlets "
        "tilltal (du eller ni) och i hela meningar, så som en person skriver till en annan.\n"
        "- Mejlet slutar med villkorens handling som en vardaglig inbjudan, aldrig som en order "
        "av formen \"Svara X så gör vi Y\" och aldrig med en fråga.\n\n"
        f"{gemensamt()}\n\n"
        f"### {erbjudande.namn}\n{erbjudande.regler or 'Kundens eget erbjudande: villkoren nedan är hela erbjudandet.'}\n\n"
        f"### Mejlets form ({formnamn})\n{formregler(erbjudande.form, produkt)}\n\n"
        "### Utfallet produktmeningen bygger på\n"
        f"{utfall.strip() or 'Produktens nytta i produktlistan.'}\n"
        "Översätt det till just dem, skriv det aldrig ordagrant. Siffror som inte står här eller i villkoren "
        "skrivs aldrig.\n\n"
        f"### Villkor för erbjudandet\n{villkor.strip()}"
    )


def uppfoljningsblock(villkor: str, *, kort: bool = False) -> str:
    """Erbjudandet i en uppföljning: samma villkor som i första mejlet, i
    uppföljningens korta form och inte formen A/B. Sebbe 2026-10-31: de 418
    väntande uppföljningarna i main bar ännu "svara 'pilot'" och "era fem
    vanligaste kundfrågor", för kedjan läste bara de tidigare mejlen.

    `kort`: den andra uppföljningen och framåt är en eller två meningar, och då
    ryms inte villkoren (Sebbe 2026-12-13). De står ändå i prompten, så att
    modellen inte erbjuder något annat."""
    if kort:
        return (
            "## Erbjudandet i uppföljningen\n"
            "Det här är kundens erbjudande, och det är redan nämnt i tråden. Upprepa det inte. Nämner du det "
            "ändå ska siffrorna och löftena vara oförändrade, och inget annat får lovas.\n\n"
            f"### Villkor för erbjudandet\n{villkor.strip()}"
        )
    return (
        "## Erbjudandet i uppföljningen\n"
        "Kunden har valt det här erbjudandet för tråden, och det gäller nu, även om ett tidigare mejl "
        "erbjöd något annat. Det tidigare erbjudandet nämns inte.\n"
        "- Nämn produkten med sitt namn och vad den gör åt dem i en kort mening: bara det som står i "
        "dess nytta, men med vardagsord och inte produkttextens formuleringar.\n"
        "- Erbjudandet i en mening med villkorens innehåll: siffrorna och löftena oförändrade i sak, i "
        "mejlets tilltal. Handlingen i en mening till. Inget annat lovas.\n"
        "- Har ett tidigare mejl redan nämnt erbjudandet: påminn om det med andra ord, och låt vinkeln "
        "vara det nya.\n"
        "- Mejlet slutar med villkorens handling som en lätt fråga (\"Vill du titta på demon på …?\"), "
        "aldrig som en order av formen \"Svara X så gör vi Y\".\n\n"
        f"### Villkor för erbjudandet\n{villkor.strip()}"
    )


@dataclass(frozen=True)
class Valt:
    nyckel: str
    villkor: str
    erbjudande: Erbjudande | None = None
    #: Kundens ämnesrader för produkten (tomt = modellens ämnesrad står kvar).
    amnen: tuple[str, ...] = ()
    #: Produkten researchen valde: frågans moment i form B följer den.
    produkt: str | None = None
    #: Kundens korta utfall för produkten (tomt = produktens nytta).
    utfall: str = ""

    @property
    def form(self) -> str:
        return self.erbjudande.form if self.erbjudande else "rak"

    def block(self) -> str:
        return block(self.nyckel, self.villkor, self.erbjudande, self.produkt, self.utfall)


async def for_trad(
    storage,
    tenant_id: str,
    thread: dict[str, Any],
    produkt: str | None = None,
    *,
    tvinga: str | None = None,
    spara: bool = True,
) -> Valt | None:
    """Erbjudandet för trådens nästa utkast, eller None (dagens beteende).

    `produkt` är produkten researchen valde för mejlet: bara erbjudanden med
    villkor för den (eller för alla produkter) kan väljas, och villkoret som
    följer med är just den produktens. Sparar valet (offers-rad + outreach_threads.offer_id). Går sparandet fel
    skrivs utkastet utan erbjudande: ett mejl med ett erbjudande som inte
    räknas hade gjort mätningen tyst fel, och mätningen är skälet till att
    erbjudandet väljs här.

    `tvinga` (planen P6, app/leads/upplagg.py): armen i produktens test bär ett
    eget erbjudande, och det går före viktningen när det har villkor för
    produkten. `spara=False` är provutkastet (Visa exempel): inget skrivs."""
    if not thread.get("id"):
        return None
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    val = normalisera(installningar.get("erbjudanden"))
    if tvinga and tvinga in armar(val) and villkor_for(val["villkor"].get(tvinga), produkt):
        nyckel = tvinga
    else:
        nyckel = tilldela(tenant_id, str(thread.get("prospect_id") or thread["id"]), valbara(val, produkt))
    if not nyckel:
        return None
    if spara:
        try:
            await storage.tilldela_erbjudande(tenant_id, thread["id"], nyckel=nyckel)
        except Exception:  # noqa: BLE001 — se docstringen
            logger.exception("Kunde inte spara erbjudandet för tråd %s; utkastet skrivs utan.", thread["id"])
            return None
    return Valt(
        nyckel=nyckel,
        villkor=villkor_for(val["villkor"][nyckel], produkt),
        erbjudande=armar(val)[nyckel],
        amnen=tuple(amnen_for(val.get("amnen"), produkt)),
        produkt=produkt,
        utfall=kort_utfall_for(val, produkt),
    )


# -- Mätningen ------------------------------------------------------------


def p_varde(x1: int, n1: int, x2: int, n2: int) -> float:
    """Tvåsidigt p-värde för tvåproportions z-testet (poolad varians)."""
    if n1 <= 0 or n2 <= 0:
        return 1.0
    pool = (x1 + x2) / (n1 + n2)
    se = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = (x1 / n1 - x2 / n2) / se
    return math.erfc(abs(z) / math.sqrt(2))


#: Räknefälten per arm (storage.erbjudande_utfall / struktur_utfall).
UTFALLSFALT = ("utkast", "skickade", "svar", "positiva", "moten", "ja", "nej", "kanske", "fragor", "klick", "besok")


def _arm(nyckel: str, namn: str, form: str | None, r: dict[str, Any]) -> dict[str, Any]:
    """En arms räkning med andelar. Ja, Nej och Kanske/Återkom är andelar av
    svaren (vad svaren säger); svar, klick och besök är andelar av de
    skickade (hur många som reagerade alls)."""
    arm: dict[str, Any] = {
        "nyckel": nyckel,
        "namn": namn,
        **({"form": form} if form else {}),
        **{f: int(r.get(f) or 0) for f in UTFALLSFALT},
    }
    n, svar = arm["skickade"], arm["svar"]
    arm["svarsfrekvens"] = round(svar / n, 4) if n else None
    arm["positiv_andel"] = round(arm["positiva"] / n, 4) if n else None
    for f in ("ja", "nej", "kanske", "fragor"):
        arm[f"{f}_andel"] = round(arm[f] / svar, 4) if svar else None
    for f in ("klick", "besok"):
        arm[f"{f}_andel"] = round(arm[f] / n, 4) if n else None
    return arm


def _ledare(utfall: list[dict[str, Any]]) -> tuple[str | None, float | None]:
    """Ledaren avgörs på positiva svar per skickat mejl: det är det kunden vill
    ha mer av, och svar räknar även nej. En arm kallas ledande först när minst
    två armar har `MIN_SKICKADE` skickade och skillnaden mot den näst bästa
    håller i ett tvåproportions z-test (p < `ALFA`). Annars är det för tidigt
    att säga, för alla."""
    mogna = sorted(
        (a for a in utfall if a["skickade"] >= MIN_SKICKADE),
        key=lambda a: a["positiva"] / a["skickade"],
        reverse=True,
    )
    ledare, p = None, None
    if len(mogna) >= 2:
        bast, tvaa = mogna[0], mogna[1]
        p = p_varde(bast["positiva"], bast["skickade"], tvaa["positiva"], tvaa["skickade"])
        if p < ALFA and bast["positiva"] / bast["skickade"] > tvaa["positiva"] / tvaa["skickade"]:
            ledare = bast["nyckel"]
    for arm in utfall:
        arm["lage"] = "leder" if arm["nyckel"] == ledare else "for_tidigt"
    return ledare, p


#: Demolänkens mått per arm. Antons beslut 2026-11-29: syns ENDAST i
#: Admin-översikten, så de lämnar bara master-vägen (api/admin.py, SEC-08).
DEMOLANKSFALT = ("klick", "besok", "klick_andel", "besok_andel")


def utan_demolank(resultat: dict[str, Any]) -> dict[str, Any]:
    """`sammanstall` utan demolänkens mått, så som kunden får det."""
    return {
        **resultat,
        **{
            dim: [{f: v for f, v in arm.items() if f not in DEMOLANKSFALT} for arm in resultat.get(dim) or []]
            for dim in ("armar", "strukturer")
        },
    }


def bara_demolank(resultat: dict[str, Any]) -> dict[str, Any]:
    """Bara demolänkens mått per arm och struktur, för Admin-översikten."""
    return {
        dim: [{f: arm.get(f) for f in ("nyckel", "namn", "skickade", *DEMOLANKSFALT)} for arm in resultat.get(dim) or []]
        for dim in ("armar", "strukturer")
    }


#: Strukturernas namn i mätningen (app/leads/utkaststruktur.py).
STRUKTURNAMN = {"a": "A", "b": "B", "eget": "Eget"}


def sammanstall(
    rader: list[dict[str, Any]],
    val: dict[str, Any] | None = None,
    strukturrader: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Utfallet per erbjudande ur `storage.erbjudande_utfall`, och per
    utkaststruktur A/B ur `storage.struktur_utfall`, med andelar och en
    försiktig ledare per dimension (`_ledare`)."""
    per = {str(r.get("nyckel")): r for r in rader}
    utfall = [
        _arm(nyckel, erbjudande.namn, erbjudande.form, per.get(nyckel) or {})
        for nyckel, erbjudande in armar(val).items()
    ]
    ledare, p = _ledare(utfall)
    per_struktur = {str(r.get("nyckel")): r for r in strukturrader or []}
    # Egna upplägg (planen P6) står som en rad först när ett sådant mejl finns:
    # en kund som bara kör A och B ser samma två rader som förut.
    strukturer = [
        _arm(k, namn, None, per_struktur.get(k) or {})
        for k, namn in STRUKTURNAMN.items()
        if k != "eget" or k in per_struktur
    ]
    struktur_ledare, struktur_p = _ledare(strukturer)
    return {
        "armar": utfall,
        "ledare": ledare,
        "p_varde": None if p is None else round(p, 4),
        "strukturer": strukturer,
        "struktur_ledare": struktur_ledare,
        "struktur_p_varde": None if struktur_p is None else round(struktur_p, 4),
        "min_skickade": MIN_SKICKADE,
    }
