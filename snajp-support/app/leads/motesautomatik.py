"""Iris bokar själv på nivån Till bokat möte (planen 2026-12-04, del G1).

Antons ord (docs/BESLUT.md 2026-12-04): "om eskaleringen är satt till bokat
möte är det dit agenten ska driva det och även lösa det logistiska".

## Regeln och hindren

Regeln bor på ETT ställe: `autonomy.motesutskick_action`. Den här modulen gör
I/O och samlar hindren som regeln dömer på, samma uppdelning som
scheduler/send_guard. Anropas från `svar._skriv_svarsutkast` (där
`force_review` avgörs) och från `scheduler._process_due_item` (före
utskicket, ifall brytaren, nivån eller kalendern ändrats medan utkastet låg i
kön).

Går alltid till en människa, också med brytaren på (ett hinder var):

- svaret bär också en fråga, en invändning, pris, avtal eller juridik
  (klassningens fält och eskaleringens ordfilter), eller något av
  överlämningsvalen under Iris inställningar slår till;
- extra deltagare;
- en tid som kodens prövningar inte godtar, en tid utanför mötestiderna, en
  tid tidigare än nästa arbetsdag, fel antal förslag;
- modellens text är mer än en inledande mening, eller nämner själv en tid, ett
  datum eller en veckodag, eller påstår en gjord handling som mötesposten inte
  bär;
- fler än `autonomy.TAK_AUTOMATISKA_MEJL` automatiska mejl i tråden utan att
  en människa sett den;
- allt som stoppar utskick i dag (testläget, spegelmarkören, begränsad
  behandling, avregistrering, Kontakta inte, spärrad domän: samma funktion som
  kalenderinbjudan, `kalender.utskick.sparrande_regel`). Sändspärrarna som
  bara går att pröva vid utskicket (sändtaket, takten) gör i schemaläggaren
  ett automatiskt utkast till ett utkast för granskning.

Då blir det ett utkast och en notis (händelsen `utkast` eller `overlamnat`).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from . import autonomy, eskalering, konversation, moten

logger = logging.getLogger("snajp-support.leads-motesautomatik")

#: Skälen i granskningskön och händelseloggen, svenska och engelska.
SKAL: dict[str, tuple[str, str]] = {
    "brytare_av": (
        "Iris bokar inte själv i den här arbetsytan.",
        "Iris does not book on her own in this workspace.",
    ),
    "niva": (
        "Autonominivån är inte Till bokat möte.",
        "The autonomy level is not Up to a booked meeting.",
    ),
    "ingen_kalender": (
        "Mötesvärdens kalender är inte kopplad, så mötessvaret väntar på dig.",
        "The meeting host's calendar is not connected, so the meeting reply waits for you.",
    ),
    "motesautomatik": (
        "Iris skickade inte mötessvaret själv: läs konversationen och skicka eller skriv om.",
        "Iris did not send the meeting reply on her own: read the conversation and send or rewrite it.",
    ),
}

#: Hindren i klassningen och tiden. Skälen ovan räcker för granskningskön;
#: koderna står i händelsens detalj för den som vill se exakt varför.
_TIDSSKAL_SOM_GAR = (None, "ingen_tid", "bara_en_dag")

_HALSNING = re.compile(
    r"^\s*(?:hej|hejsan|hallå|god\s+(?:morgon|dag|eftermiddag)|hi|hello|dear)\b[^\n]*$", re.IGNORECASE
)
_AVSLUT = re.compile(
    r"^\s*(?:med\s+vänlig[a]?\s+hälsning(?:ar)?|vänlig[a]?\s+hälsning(?:ar)?|hälsningar|mvh|"
    r"best\s+regards|kind\s+regards|regards|best|cheers)\b[^\n]*$",
    re.IGNORECASE,
)
#: Tid, datum eller veckodag i modellens egen text. Koden skriver tiderna.
_TIDSORD = re.compile(
    r"\d|\b(?:måndag|tisdag|onsdag|torsdag|fredag|lördag|söndag|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|januari|februari|mars|april|maj|juni|juli|augusti|september|oktober|november|"
    r"december|january|february|march|may|june|july|august|october|imorgon|i\s+morgon|idag|i\s+dag|"
    r"övermorgon|tomorrow|today|förmiddag|eftermiddag|morning|afternoon|nästa\s+vecka|next\s+week|kl\.?)\b",
    re.IGNORECASE,
)
#: Handlingar som mötesposten kan bära: en inbjudan eller bokning som
#: systemet självt skapar före mejlet, och en avbokning.
_INBJUDAN = re.compile(r"\b(?:inbjudan|kalenderinbjudan|bokat|bokningen|bekräftat|invit\w*|booked|confirmed|scheduled|sent)\b", re.IGNORECASE)
_AVBOKAT = re.compile(r"\b(?:avbokat|avbokad|ställt\s+in|inställt|cancel\w*)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Forutsattningar:
    """Arbetsytans läge för G1: nivån, brytaren och värdens kopplade kalender."""

    autonomi: str
    brytare: bool
    vardens: tuple[str, dict[str, Any]] | None

    @property
    def mojlig(self) -> bool:
        """Kan något alls gå utan granskning? Prövat med samma regel."""
        return autonomy.motesutskick_action(
            self.autonomi, brytare=self.brytare, kalender_kopplad=self.vardens is not None,
            slag=autonomy.MOTESLOGISTIK[0],
        ).skickas


async def forutsattningar(storage: Any, tenant_id: str, installningar: dict[str, Any] | None = None) -> Forutsattningar:
    """Läser nivån och brytaren; kalendern bara när brytaren är på, så att
    en arbetsyta utan brytare inte gör ett enda anrop mer än före G1."""
    from ..kalender import utskick as kalenderutskick

    if installningar is None:
        installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    niva = autonomy.normalize(installningar.get("autonomy"))
    brytare = moten.installningar_ur(installningar)[autonomy.MOTESBRYTARE] is True
    vardens = None
    if brytare and niva == "meeting":
        vardens = await kalenderutskick.vardens_koppling(storage, tenant_id)
    return Forutsattningar(niva, brytare, vardens)


# -- Hindren -------------------------------------------------------------------------


def hinder_ur_svaret(
    *,
    klassificering: dict[str, Any],
    body: str,
    utlasning: moten.MotesUtlasning,
    regler: Any,
    annan_avsandare: str | None = None,
    oppnat: bool = False,
    klass: str | None = None,
) -> list[str]:
    """Det prospektets svar bär utöver mötet."""
    ut: list[str] = []
    if klass == "negativt" and eskalering.normalisera(regler)["negativt_svar"]:
        # Överlämningsvalet Negativt svar: Iris lämnar över ett nej.
        ut.append("overlamningsval")
    if str(klassificering.get("fraga_karna") or "").strip():
        ut.append("fraga")
    if str(klassificering.get("invandning_karna") or "").strip():
        ut.append("invandning")
    amnen = set(eskalering.amnen_i_svar(body))
    if klassificering.get("tar_upp_pris") is True:
        amnen.add("pris")
    if klassificering.get("tar_upp_juridik") is True:
        amnen.add("juridik")
    if "pris" in amnen:
        ut.append("pris")
    if "juridik" in amnen:
        ut.append("juridik")
    if eskalering.aktiva_amnen(eskalering.normalisera(regler), amnen):
        ut.append("overlamningsval")
    if utlasning.extra_deltagare:
        ut.append("extra_deltagare")
    if annan_avsandare:
        # Svaret kom från en adress som inte blev trådens: mejlet hade gått
        # till någon annan än den som svarade.
        ut.append("annan_avsandare")
    if oppnat:
        # Någon har öppnat svaret i brevlådan: en människa kan vara på väg.
        ut.append("oppnat_i_brevladan")
    return ut


def hinder_for_mote(mote: dict[str, Any]) -> list[str]:
    """Kodens prövning av prospektets tid (del E): en tid som inte godtogs går
    till en människa, i stället för att Iris föreslår andra tider ovanpå den."""
    skal = mote.get("skal")
    return [] if skal in _TIDSSKAL_SOM_GAR else ["tid_ej_godtagen"]


def hinder_for_tid(
    start: datetime, slut: datetime, *, mottaget: datetime, installningar: dict[str, Any]
) -> list[str]:
    ut: list[str] = []
    if not moten.inom_motestiderna(start, slut, installningar):
        ut.append("utanfor_motestiderna")
    if start < moten.nasta_arbetsdag(mottaget, installningar):
        ut.append("for_snart")
    return ut


def meningar(text: str) -> list[str]:
    """Modellens meningar utan hälsning och avslutning."""
    rader: list[str] = []
    for rad in (text or "").splitlines():
        if _AVSLUT.match(rad):
            break
        if _HALSNING.match(rad):
            continue
        rader.append(rad)
    return [m for m in re.split(r"(?<=[.!?])\s+", " ".join(rader).strip()) if m.strip()]


def handlingar_utan_stod(text: str, *, slag: str | None, mote: dict[str, Any] | None, mote_data: dict[str, Any]) -> list[str]:
    """Påståenden om gjorda handlingar, prövade mot mötesposten (del G1 punkt
    9): en inbjudan eller bokning håller när bekräftelsen skapar händelsen i
    värdens kalender före mejlet (`inbjudan: kalender`) och mötet inte är
    avbokat; en avbokning håller när mötet är avbokat. Allt annat (bifogat,
    offert, ringt) går till en människa som förut."""
    lage = (mote or {}).get("lage")
    ut: list[str] = []
    for fras in konversation.handlingspastaenden(text):
        if (
            slag in ("bekraftelse", "ombokning") and mote_data.get("inbjudan") == "kalender"
            and lage not in (None, "avbokad", "genomford", "uteblev") and _INBJUDAN.search(fras)
            and not _AVBOKAT.search(fras)
        ):
            continue
        if slag == "avbokning" and lage == "avbokad" and _AVBOKAT.search(fras):
            continue
        ut.append(fras)
    return ut


def hinder_i_texten(
    subject: str, text: str, *, slag: str | None, mote: dict[str, Any] | None, mote_data: dict[str, Any]
) -> list[str]:
    """Modellen får högst en inledande mening, utan tid eller datum (del G1
    punkt 2). Datum, tider och länkar skriver koden."""
    ut: list[str] = []
    if len(meningar(text)) > 1:
        ut.append("fler_meningar")
    if _TIDSORD.search(f"{subject}\n{' '.join(meningar(text))}"):
        ut.append("tid_i_inledningen")
    if handlingar_utan_stod(text, slag=slag, mote=mote, mote_data=mote_data):
        ut.append("handling_utan_stod")
    return ut


def _detalj(rad: dict[str, Any]) -> dict[str, Any]:
    d = rad.get("detalj")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            return {}
    return d if isinstance(d, dict) else {}


def _tid(varde: Any) -> datetime | None:
    if varde in (None, ""):
        return None
    try:
        return konversation._som_tid(varde)
    except (TypeError, ValueError):
        return None


async def antal_automatiska(storage: Any, tenant_id: str, thread_id: str) -> int:
    """Automatiska mejl i tråden sedan en människa senast såg den: en
    händelse gjord av en människa, eller en notis i tråden som lästs."""
    handelser = await storage.list_handelser(tenant_id, thread_id=thread_id)
    sett: datetime | None = None
    for h in handelser:
        d = _detalj(h)
        tider = []
        if h.get("kalla") == "manuell":
            tider.append(_tid(h.get("created_at")))
        if h.get("notis") and h.get("last_at") and not d.get("autosvar"):
            tider.append(_tid(h.get("last_at")))
        for t in tider:
            if t is not None and (sett is None or t > sett):
                sett = t
    return sum(
        1 for h in handelser
        if h.get("typ") == "utkast" and _detalj(h).get("utan_granskning")
        and (sett is None or (_tid(h.get("created_at")) or sett) > sett)
    )


async def hinder_i_traden(storage: Any, tenant_id: str, thread: dict[str, Any]) -> list[str]:
    """Spärrarna som stoppar utskick i dag, och taket per tråd."""
    from ..kalender import utskick as kalenderutskick

    ut: list[str] = []
    regel = await kalenderutskick.sparrande_regel(storage, tenant_id, thread)
    if regel is not None:
        ut.append(f"sparr:{regel}")
    try:
        if await antal_automatiska(storage, tenant_id, str(thread["id"])) >= autonomy.TAK_AUTOMATISKA_MEJL:
            ut.append("tak_per_trad")
    except Exception:  # noqa: BLE001 — ett tak som inte går att räkna släpper inget
        logger.exception("De automatiska mejlen i tråd %s gick inte att räkna", thread.get("id"))
        ut.append("tak_per_trad")
    return ut


async def prova(
    storage: Any,
    tenant_id: str,
    *,
    thread: dict[str, Any],
    forut: Forutsattningar,
    slag: str | None,
    hinder: list[str],
    subject: str,
    text: str,
    mote_data: dict[str, Any],
) -> autonomy.Motesbeslut:
    """Det slutliga beslutet för ett svarsutkast, med modellens text."""
    alla = list(hinder)
    mote = await storage.get_mote(tenant_id, str(mote_data.get("mote_id") or "")) if mote_data.get("mote_id") else None
    alla += hinder_i_texten(subject, text, slag=slag, mote=mote, mote_data=mote_data)
    if forut.mojlig:
        alla += await hinder_i_traden(storage, tenant_id, thread)
    return autonomy.motesutskick_action(
        forut.autonomi, brytare=forut.brytare, kalender_kopplad=forut.vardens is not None, slag=slag, hinder=alla,
    )


def slag_for(message: dict[str, Any] | None) -> str | None:
    """Utkastslaget när utkastet köades utan granskning, annars None."""
    data = (message or {}).get("mote_data") or {}
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            return None
    slag = data.get("utan_granskning") if isinstance(data, dict) else None
    return slag if slag in autonomy.MOTESLOGISTIK else None


async def vid_utskick(storage: Any, tenant_id: str, *, thread: dict[str, Any], message: dict[str, Any]) -> autonomy.Motesbeslut:
    """Prövas igen före utskicket: brytaren, nivån och kalendern kan ha
    ändrats medan utkastet låg i kön, och taket och spärrarna likaså."""
    from ..kalender import utskick as kalenderutskick

    slag = slag_for(message)
    forut = await forutsattningar(storage, tenant_id)
    hinder: list[str] = []
    if forut.mojlig:
        regel = await kalenderutskick.sparrande_regel(storage, tenant_id, thread)
        if regel is not None:
            hinder.append(f"sparr:{regel}")
    return autonomy.motesutskick_action(
        forut.autonomi, brytare=forut.brytare, kalender_kopplad=forut.vardens is not None, slag=slag, hinder=hinder,
    )


async def lamna_over(storage: Any, tenant_id: str, *, thread: dict[str, Any], skal: list[str] | tuple[str, ...]) -> None:
    """Notisen när ett automatiskt utkast i stället väntar på en människa.
    Kastar aldrig (konversation.logga)."""
    await konversation.logga(
        storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=str(thread["id"]), typ="overlamnat",
        detalj={"klass": None, "eskalerat": ["motesautomatik"], "hinder": list(skal)},
    )


async def logga_skickat(storage: Any, tenant_id: str, *, thread: dict[str, Any], message: dict[str, Any], slag: str) -> None:
    """Händelsen när Iris själv skickat möteslogistiken. Kastar aldrig."""
    await konversation.logga(
        storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=str(thread["id"]), typ="skickat",
        detalj={"message_id": str(message.get("id") or ""), "utan_granskning": slag, "utfall": "sent"},
    )
