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

_STYRTECKEN = re.compile(r"[\x00-\x09\x0b-\x1f\x7f​-‏  ﻿]")


class EgenFotFel(ValueError):
    """Foten går inte att spara. `kod` för klienten, texten på båda språken."""

    def __init__(self, kod: str, sv: str, en: str) -> None:
        super().__init__(sv)
        self.kod, self.sv, self.en = kod, sv, en


def _lanktext(varde: Any, *, vad_sv: str, vad_en: str) -> str:
    text = " ".join(_STYRTECKEN.sub("", str(varde or "")).split()).rstrip(":").strip()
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
            "Lägg först in länken till er integritetspolicy under Inställningar › Företaget. Foten behöver den.",
            "First add the link to your privacy policy under Settings › Company. The footer needs it.",
        )
    varde = varde if isinstance(varde, dict) else {}
    rader = [" ".join(rad.split()) for rad in _STYRTECKEN.sub("", str(varde.get("text") or "")).split("\n")]
    rader = [rad for rad in rader if rad and rad != "--"]
    if len(rader) > MAX_RADER or any(len(rad) > MAX_RAD for rad in rader):
        raise EgenFotFel(
            "text_lang",
            f"Foten får ha högst {MAX_RADER} rader, och en rad högst {MAX_RAD} tecken.",
            f"The footer can have at most {MAX_RADER} lines, and a line at most {MAX_RAD} characters.",
        )
    if send_guard.har_avregistreringslank("\n".join(rader)):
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
            'Texten på länken till policyn behöver säga vad den leder till, till exempel "Så behandlar vi personuppgifter".',
            'The text of the policy link needs to say what it leads to, for example "Så behandlar vi personuppgifter".',
        )
    return delar


_LANK = re.compile(r"https?://[^\s/]+/(?:a|avregistrera)/[A-Za-z0-9]+")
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
    lank = _LANK.search(gammal)
    if not lank:
        return None
    valt = {**underlag}
    if kontakt_kalla:
        valt["minimal"], valt["egen"] = False, None
    fot = utskicksfot.bygg_fot(
        **valt,
        lank=lank.group(0),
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
