"""Kundens egen fot: kontrollen när den sparas, och bytet i osända utkast.

Anton 2026-12-11: "Se till att den delen av foten också kan anpassas, så
länge den innehåller länkarna som behövs." Kunden skriver fotens rader och
vad de två länkarna säger; adresserna sätter koden (`utskicksfot.bygg_fot`),
så länken till policyn och avregistreringslänken går inte att ta bort.

Det som sparas prövas mot samma predikat som sändspärren läser, så att en
kund aldrig sparar en fot som sedan stoppar varje utskick:

* företagsnamnet ska stå i foten (regel 1: mottagaren ska se vem som skriver),
* policyraden ska kännas igen som en policylänk (regel 2, `har_policylank`),
* kunden ska ha en policylänk i kundregistret: utan den finns ingen länk att
  bära det foten inte längre säger.

Modulen står för sig, eftersom `utskicksfot` inte importerar spärren (den som
skriver ska inte känna den som dömer) och det här är stället där de möts.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from . import send_guard, utskicksfot

logger = logging.getLogger("snajp-support.leads")

#: Gränserna för det kunden skriver. Foten ska förbli en fot.
MAX_RADER = 6
MAX_RAD = 200
MAX_LANKTEXT = 120

_STYRTECKEN = re.compile(r"[\x00-\x09\x0b-\x1f\x7f\u200b-\u200f\u2028\u2029\ufeff]")
#: Radbrytningar så som de kommer ur olika program (Windows, Word, webbformulär): alla blir \n.
_RADBRYT = re.compile(r"\r\n?|[\x0b\x0c\x85\u2028\u2029]")


def _rader(text: Any) -> list[str]:
    """Texten rad för rad: radbrytningar i alla former, tabbar som mellanslag,
    inga styrtecken, blanksteg hopslagna och inga tomma rader."""
    ren = _RADBRYT.sub("\n", str(text or "")).replace("\t", " ")
    return [rad for rad in (" ".join(r.split()) for r in _STYRTECKEN.sub("", ren).split("\n")) if rad]


class EgenFotFel(ValueError):
    """Foten går inte att spara. `kod` för klienten, texten på båda språken."""

    def __init__(self, kod: str, sv: str, en: str) -> None:
        super().__init__(sv)
        self.kod, self.sv, self.en = kod, sv, en


def _lanktext(varde: Any, *, vad_sv: str, vad_en: str) -> str:
    # En länktext är en rad: radbrytningar blir mellanslag.
    text = " ".join(_rader(varde)).rstrip(":").strip()
    if not text:
        raise EgenFotFel("lanktext_tom", f"Skriv vad {vad_sv} ska säga.", f"Write what {vad_en} should say.")
    if len(text) > MAX_LANKTEXT:
        raise EgenFotFel(
            "lanktext_lang",
            f"Texten på {vad_sv} får vara högst {MAX_LANKTEXT} tecken.",
            f"The text of {vad_en} can be at most {MAX_LANKTEXT} characters.",
        )
    if "http://" in text.lower() or "https://" in text.lower():
        raise EgenFotFel(
            "lanktext_adress",
            f"Skriv bara vad {vad_sv} ska säga. Adressen lägger Snajp in.",
            f"Write only what {vad_en} should say. Snajp adds the address.",
        )
    return text


def normalisera(varde: Any, *, foretagsnamn: str, policy_url: str) -> dict[str, str]:
    """Det som sparas under `utskicksfot.FOT_EGEN`, eller EgenFotFel."""
    if not str(policy_url or "").strip():
        raise EgenFotFel(
            "policylank_saknas",
            "Fyll först i länken till er integritetspolicy. En egen fot behöver den.",
            "First fill in the link to your privacy policy. A footer of your own needs it.",
        )
    varde = varde if isinstance(varde, dict) else {}
    # "--" är fotens avgränsare (utskicksfot.byt_fot letar efter den): aldrig en egen rad.
    rader = [rad for rad in _rader(varde.get("text")) if rad.replace(" ", "").strip("-")]
    if len(rader) > MAX_RADER or any(len(rad) > MAX_RAD for rad in rader):
        raise EgenFotFel(
            "text_lang",
            f"Foten får ha högst {MAX_RADER} rader, och en rad högst {MAX_RAD} tecken.",
            f"The footer can have at most {MAX_RADER} lines, and a line at most {MAX_RAD} characters.",
        )
    # Formen avgör, vilken värd länken än har (utskicksfot.har_fot). Spärrens egen kontroll
    # (send_guard.har_avregistreringslank) godtar bara den publika adressens värd, och då hade en
    # sådan rad släppts igenom i varje miljö med en annan adress (development 2026-12-11).
    if utskicksfot.har_fot("\n".join(rader)):
        raise EgenFotFel(
            "text_lank",
            "Skriv inte in avregistreringslänken själv. Snajp lägger in den, med mottagarens egen kod.",
            "Do not write the unsubscribe link yourself. Snajp adds it, with the recipient's own code.",
        )
    delar = {
        "text": "\n".join(rader),
        "policytext": _lanktext(varde.get("policytext"), vad_sv="länken till policyn", vad_en="the policy link"),
        "avregistreringstext": _lanktext(
            varde.get("avregistreringstext"), vad_sv="avregistreringslänken", vad_en="the unsubscribe link"
        ),
    }
    if not utskicksfot.bar_foretagsnamnet(delar, foretagsnamn):
        raise EgenFotFel(
            "foretagsnamn_saknas",
            f"Foten behöver säga företagsnamnet, {foretagsnamn}. Lagen kräver att mottagaren ser vem som skriver.",
            f"The footer needs to state the company name, {foretagsnamn}. The law requires that the recipient "
            "can see who is writing.",
        )
    if not send_guard.har_policylank(f"{delar['policytext']}: {policy_url.strip()}"):
        raise EgenFotFel(
            "policytext",
            'Texten på länken till policyn behöver säga vad den leder till, till exempel "Integritetspolicy" '
            'eller "Så behandlar vi personuppgifter".',
            'The text of the policy link needs to say what it leads to, for example "Privacy policy" '
            'or "Integritetspolicy".',
        )
    return delar


#: Fotens sista rad slutar alltid med avregistreringslänken (varje form av foten), med eller utan språket.
def gallande(installningar: Any, *, foretagsnamn: str, policy_url: str) -> tuple[dict[str, str] | None, str | None]:
    """Kundens egen fot om den gäller just nu, annars `(None, skälet)`. Utan
    egen fot: `(None, None)`.

    Foten prövades när den sparades, men det den prövades mot kan ha bytts
    sedan dess under Företaget: namnet, eller länken till policyn. En fot som
    spärren skulle stoppa går då inte ut; Snajps fot gör det, och skälet
    visas i fotkortet så att kunden kan rätta sin egen. Skälen:

    * `policylank`: kunden har ingen policylänk längre,
    * `foretagsnamn`: foten säger inte företagsnamnet (regel 1),
    * `policytext`: policyraden känns inte igen som en policylänk (regel 2).
    """
    egen = utskicksfot.egen_fot(installningar)
    if egen is None:
        return None, None
    lank = str(policy_url or "").strip()
    if not lank:
        return None, "policylank"
    if not utskicksfot.bar_foretagsnamnet(egen, foretagsnamn):
        return None, "foretagsnamn"
    if not send_guard.har_policylank(f"{egen['policytext']}: {lank}"):
        return None, "policytext"
    return egen, None


_SISTA_LANK = re.compile(r"(?P<lank>https?://\S+?)(?:\?l=(?:sv|en))?\s*$")
_FOTSTART = "\n--\n"


def ny_text(body: str, underlag: dict, *, mottagare: str | None, kontakt_kalla: str | None) -> str | None:
    """Utkastets text med foten ombyggd ur `underlag` (leads_tools._fotunderlag),
    eller None när utkastet saknar en fot att byta. Utkastet behåller sin egen
    avregistreringslänk och sitt språk. Samma bedömning som `lagstadgad_fot`:
    en kontakt med en registrerad källa (Kaspr) får alltid hela stycket med
    källan, vad kunden än valt."""
    from .sources.base import Prospect

    i = body.rfind(_FOTSTART)
    if i < 0:
        return None
    gammal = body[i:]
    # Bara fotens sista rad: en adress i kundens egna rader ("…/a/b") är inte avregistreringslänken.
    lank = _SISTA_LANK.search(gammal.rstrip().rsplit("\n", 1)[-1])
    if not lank or not utskicksfot.har_fot(gammal):
        return None
    valt = {**underlag}
    if kontakt_kalla:
        valt["minimal"], valt["egen"] = False, None
    fot = utskicksfot.bygg_fot(
        **valt,
        lank=lank.group("lank"),
        kalla=utskicksfot.fotkalla(kontakt_kalla),
        personlig=bool(kontakt_kalla) or Prospect(company_name="", contact_email=mottagare or "").epost_ar_personlig,
        sprak="en" if "?l=en" in gammal or "Click here" in gammal else "sv",
    )
    return utskicksfot.byt_fot(body, fot=fot)


async def byt_i_utkast(storage: Any, tenant_id: str) -> int:
    """Bygger om foten i kundens alla osända utkast, granskade och köade, efter
    kundens nuvarande val. Sändvägen bygger om foten när ett utkast godkänns
    (scheduler._fot_vid_godkannande); det här gör att granskaren ser den nya
    foten redan innan. Returnerar antalet ändrade utkast."""
    from ..agent.leads_tools import _fotunderlag

    _, underlag = await _fotunderlag(storage, tenant_id)
    if not underlag["foretagsnamn"]:
        return 0
    byten: list[tuple[str, str]] = []
    for utkast in await storage.osanda_utkast(tenant_id):
        body = utkast.get("body") or ""
        ny = ny_text(body, underlag, mottagare=utkast.get("mottagare"), kontakt_kalla=utkast.get("kontakt_kalla"))
        if ny is not None and ny != body:
            byten.append((str(utkast["message_id"]), ny))
    await storage.skriv_utkasttexter(tenant_id, byten)
    return len(byten)
