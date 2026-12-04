"""Inbjudan, flytt och avbokning i värdens kalender (planen 2026-12-04, del F steg 7).

**Den enda modulen som skapar, flyttar eller ställer in en händelse med
deltagare (INV-MOTE-001,
snajp-support/tests/invariants/test_inv_mote_001.py).**

## Varför en egen kö

Leverantören skickar inbjudan från användarens konto, utanför Snajps sändväg.
För att den ändå ska stå bakom samma spärrar som ett mejl blir varje åtgärd en
post i `kalender_utskick` (migration 182), och varje post prövas här före
anropet:

1. testläget (en testkund kopplar och skickar ingenting),
2. spegelmarkören (development speglar produktionen: där skapas aldrig en
   händelse i en riktig kalender),
3. mottagarens spärrar, samma funktion som mejlet går igenom
   (`scheduler.mottagarens_sparrar`: begränsad behandling, spärrad domän och
   organisationsnummer, exempelbolag och provkörningar, arkiverade och
   avslutade leads),
4. avregistreringen och Kontakta inte (`suppressions` och CRM:ets kontakta
   inte, som regel 3 i send_guard).

En spärrad mottagare får ingen inbjudan.

## När

- **Skapa** (eller flytta, för ett möte som redan har en händelse): när en
  människa godkänt bekräftelsen och schemaläggaren ska skicka den
  (`fore_bekraftelse`). Händelsen skapas FÖRE mejlet: bekräftelsen säger att
  inbjudan kommer i ett eget mejl, och det ska vara sant när den går ut. Går
  det inte väntar mejlet på en människa med skälet. Har Iris köat
  bekräftelsen själv (del G1, bakom arbetsytans brytare) skapas händelsen på
  samma sätt, i samma ordning.
- **Ställ in**: när prospektet avbokar (moten.registrera_svar). Posten köas
  och behandlas av sändarens varv (`behandla_kon`), med omförsök.

Utan kopplad kalender gäller kalenderfilen från del E, oförändrad.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from .. import testlage
from ..leads import moten, svarsadress
from . import koppling, leverantor
from .leverantor import AvvisadNyckel, Motesbeskrivning

logger = logging.getLogger("snajp-support.kalender.utskick")

#: Omförsök för en köad avbokning.
MAX_FORSOK = 5
PAUS = timedelta(minutes=15)

#: Regler och skäl i granskningskön och på posten. Svenska och engelska.
SKAL: dict[str, tuple[str, str]] = {
    "testlage": (
        "Arbetsytan är i testläge: ingen inbjudan skickas från kalendern.",
        "The workspace is in test mode: no invitation is sent from the calendar.",
    ),
    "spegel": (
        "Det här är en spegel av produktionen: här skapas inga händelser i en riktig kalender.",
        "This is a mirror of production: no events are created in a real calendar here.",
    ),
    "3_suppression": (
        "Mottagaren har avregistrerat sig eller är märkt Kontakta inte. Ingen inbjudan skickas.",
        "The recipient has unsubscribed or is marked Do not contact. No invitation is sent.",
    ),
    "ingen_mottagare": ("Mötet har ingen deltagare att bjuda in.", "The meeting has no attendee to invite."),
    "mote": (
        "Mötet går inte längre att bekräfta (tiden har passerat eller mötet är avbokat).",
        "The meeting can no longer be confirmed (the time has passed or it was cancelled).",
    ),
    "ingen_koppling": (
        "Mötesvärdens kalender är inte längre kopplad. Koppla om under Inställningar › Kalender, "
        "eller skriv om bekräftelsen så att kalenderfilen bifogas.",
        "The meeting host's calendar is no longer connected. Reconnect under Settings › Calendar, "
        "or rewrite the confirmation so that the calendar file is attached.",
    ),
    "kalender_avvisad": (
        "Kalendern avvisade Snajps åtkomst. Mötesvärden behöver koppla om kalendern.",
        "The calendar rejected Snajp's access. The meeting host needs to reconnect the calendar.",
    ),
    "kalender_fel": (
        "Kalendern svarade inte. Inbjudan skickades inte; försök igen om en stund.",
        "The calendar did not respond. The invitation was not sent; try again in a while.",
    ),
}


@dataclass(frozen=True)
class Inbjudan:
    """Utfallet av en inbjudan före bekräftelsen."""

    ok: bool
    regel: str | None = None
    skal: str | None = None
    skal_en: str | None = None
    utskick_id: str | None = None
    mote_id: str | None = None
    leverantor: str | None = None
    extern_id: str | None = None
    lank: str | None = None
    vard_user_id: str | None = None


def _nej(regel: str, **mer: Any) -> Inbjudan:
    sv, en = SKAL.get(regel, (regel, regel))
    return Inbjudan(ok=False, regel=regel, skal=sv, skal_en=en, **mer)


async def vard_for(storage: Any, tenant_id: str) -> str | None:
    """Mötesvärden: den som valts under Iris inställningar, annars ägaren
    (antagande 7). None utan någon av dem."""
    installningar = moten.installningar_ur(await storage.get_agent_settings(tenant_id, agent_type="leads"))
    try:
        medlemmar = await storage.list_notismottagare(tenant_id)
    except Exception:  # noqa: BLE001
        logger.exception("Medlemmarna hos %s gick inte att läsa", tenant_id)
        return None
    vald = installningar.get("vard_user_id")
    if vald and any(str(m.get("user_id")) == vald for m in medlemmar):
        return vald
    agare = next((m for m in medlemmar if m.get("roll") == "owner"), None)
    return str(agare["user_id"]) if agare else None


async def vardens_koppling(storage: Any, tenant_id: str) -> tuple[str, dict[str, Any]] | None:
    """(värden, värdens aktiva koppling), eller None. Kastar aldrig: utan svar
    gäller kalenderfilen."""
    try:
        if await testlage.ar_testlage(storage, tenant_id):
            return None
        vard = await vard_for(storage, tenant_id)
        rad = await koppling.aktiv_for(storage, tenant_id, vard)
    except Exception:  # noqa: BLE001
        logger.exception("Värdens kalender hos %s gick inte att läsa", tenant_id)
        return None
    return (str(vard), rad) if rad and vard else None


async def vardens_upptagna(
    storage: Any, tenant_id: str, vardens: tuple[str, dict[str, Any]] | None, *, fran: datetime, dagar: int = 21
) -> list[tuple[datetime, datetime]] | None:
    """Värdens upptagna tider som intervall, för Iris tidsförslag. None utan
    koppling eller när kalendern inte svarar: då föreslås tider som förut."""
    if not vardens:
        return None
    try:
        tider = await koppling.upptagen_tid(storage, tenant_id, vardens[0], fran, fran + timedelta(days=dagar))
    except Exception as fel:  # noqa: BLE001 — förslagen får aldrig falla på kalendern
        logger.warning("Upptagen tid gick inte att läsa hos %s (%s)", tenant_id, type(fel).__name__)
        return None
    return [(t.start, t.slut) for t in tider] if tider is not None else None


async def _sparrar(storage: Any, tenant_id: str, thread: dict[str, Any] | None) -> str | None:
    """Regeln som stoppar, eller None. Samma spärrar som ett utskick."""
    from ..crm import lagring as crm_lagring
    from ..leads.scheduler import mottagarens_sparrar

    if await testlage.ar_testlage(storage, tenant_id):
        return "testlage"
    try:
        if await storage.spegel_info():
            return "spegel"
    except Exception:  # noqa: BLE001 — en spärr som inte går att pröva släpper inget
        return "spegel"
    if not thread or not svarsadress.mottagare(thread):
        return "ingen_mottagare"
    beslut = await mottagarens_sparrar(storage, tenant_id, thread)
    if beslut is not None:
        return beslut.regel or "sparr"
    mottagare = svarsadress.mottagare(thread).strip().casefold()
    sparrade = {str(a).strip().casefold() for a in await storage.list_suppressions(tenant_id)}
    sparrade |= {str(a).strip().casefold() for a in await crm_lagring.kontakta_inte_adresser(storage, tenant_id)}
    if mottagare in sparrade:
        return "3_suppression"
    return None


async def sparrande_regel(storage: Any, tenant_id: str, thread: dict[str, Any] | None) -> str | None:
    """Samma spärrar som inbjudan, för Iris egen möteslogistik (del G1,
    leads/motesautomatik.py): ett svar som skulle stoppas här skickas inte
    själv. En spärr som inte går att pröva stoppar."""
    try:
        return await _sparrar(storage, tenant_id, thread)
    except Exception:  # noqa: BLE001
        logger.exception("Spärrarna hos %s gick inte att pröva", tenant_id)
        return "sparr_okand"


async def _stoppa(storage: Any, tenant_id: str, post: dict[str, Any], regel: str, *, status: str = "stoppad") -> None:
    sv, _en = SKAL.get(regel, (regel, regel))
    await storage.satt_kalenderutskick(tenant_id, str(post["id"]), falt={"status": status, "regel": regel, "skal": sv})
    logger.info("Kalenderutskick %s stoppades (%s).", post["id"], regel)


def _beskrivning(mote: dict[str, Any], start: datetime, slut: datetime, rubrik: str) -> Motesbeskrivning:
    return Motesbeskrivning(
        nyckel=f"snajp-{mote['id']}",
        rubrik=rubrik,
        start=start,
        slut=slut,
        tidszon=mote.get("tidszon") or "Europe/Stockholm",
        deltagare_epost=str(mote.get("deltagare_epost") or ""),
        deltagare_namn=mote.get("deltagare_namn"),
        beskrivning="",
        form=str(mote.get("form") or "oklar"),
        plats=None if mote.get("form") in ("teams", "meet") else mote.get("plats"),
    )


async def _rubrik(storage: Any, tenant_id: str, mote: dict[str, Any]) -> str:
    prospekt = await storage.get_prospect(tenant_id, str(mote["prospect_id"])) or {}
    tenant = await storage.get_tenant(tenant_id) or {}
    kund = tenant.get("company_name") or tenant.get("name") or ""
    return " och ".join(x for x in (kund, prospekt.get("company_name") or "") if x) or "Möte"


async def fore_bekraftelse(
    storage: Any, tenant_id: str, *, thread: dict[str, Any], message: dict[str, Any], nu: datetime
) -> Inbjudan:
    """Skapar (eller flyttar) händelsen i värdens kalender för en godkänd
    bekräftelse, bakom spärrarna. Kastar aldrig."""
    try:
        return await _fore_bekraftelse(storage, tenant_id, thread=thread, message=message, nu=nu)
    except Exception:  # noqa: BLE001 — mejlet väntar hellre än går ut med ett osant löfte
        logger.exception("Inbjudan för utskicket %s föll oväntat", message.get("id"))
        return _nej("kalender_fel")


async def _fore_bekraftelse(
    storage: Any, tenant_id: str, *, thread: dict[str, Any], message: dict[str, Any], nu: datetime
) -> Inbjudan:
    tid = await moten.tid_for_utskick(storage, tenant_id, message=message, nu=nu)
    if tid is None:
        return _nej("mote")
    mote, start, slut = tid
    meddelande_id = str(message.get("id") or "") or None
    # Ett omtag av samma mejl (sändfel efter att händelsen skapats): samma händelse.
    for p in await storage.list_kalenderutskick(tenant_id, mote_id=str(mote["id"]), status="skickad"):
        if meddelande_id and str(p.get("meddelande_id") or "") == meddelande_id:
            return Inbjudan(ok=True, utskick_id=str(p["id"]), mote_id=str(mote["id"]), leverantor=p.get("leverantor"),
                            extern_id=p.get("extern_id"), lank=p.get("lank"), vard_user_id=mote.get("vard_user_id"))
    flytta = bool(mote.get("extern_id"))
    post = await storage.koa_kalenderutskick(
        tenant_id, mote_id=str(mote["id"]), atgard="flytta" if flytta else "skapa",
        start_at=start, slut_at=slut, meddelande_id=meddelande_id,
    )
    regel = await _sparrar(storage, tenant_id, thread)
    if regel is not None:
        await _stoppa(storage, tenant_id, post, regel)
        return _nej(regel, utskick_id=str(post["id"]), mote_id=str(mote["id"]))
    vardens = await vardens_koppling(storage, tenant_id)
    if flytta and mote.get("vard_user_id"):
        # Ett möte med händelse flyttas i den kalender där händelsen finns.
        rad = await koppling.aktiv_for(storage, tenant_id, str(mote["vard_user_id"]))
        vardens = (str(mote["vard_user_id"]), rad) if rad and rad["leverantor"] == mote.get("extern_leverantor") else None
    if vardens is None:
        await _stoppa(storage, tenant_id, post, "ingen_koppling")
        return _nej("ingen_koppling", utskick_id=str(post["id"]), mote_id=str(mote["id"]))
    vard, rad = vardens
    # Deltagaren är trådens mottagare nu, prövad ovan: samma som mejlet går till.
    mote = {**mote, "deltagare_epost": svarsadress.mottagare(thread)}
    lev = leverantor.hamta(rad["leverantor"])
    try:
        nyckel = await koppling.atkomst(storage, tenant_id, rad, nu=nu)
        if flytta:
            handelse = await lev.flytta_handelse(nyckel, str(mote["extern_id"]), start, slut, mote.get("tidszon") or "Europe/Stockholm")
        else:
            handelse = await lev.skapa_handelse(nyckel, _beskrivning(mote, start, slut, await _rubrik(storage, tenant_id, mote)))
    except (AvvisadNyckel, koppling.Kopplingsfel):
        aktuell = await storage.get_kalenderkoppling(tenant_id, str(rad["id"]))
        if aktuell and aktuell["lage"] == "aktiv":
            await koppling.markera_behover_kopplas_om(storage, tenant_id, aktuell)
        await _stoppa(storage, tenant_id, post, "kalender_avvisad", status="misslyckad")
        return _nej("kalender_avvisad", utskick_id=str(post["id"]), mote_id=str(mote["id"]))
    except Exception as fel:  # noqa: BLE001
        logger.warning("Kalendern svarade inte för möte %s (%s)", mote["id"], type(fel).__name__)
        await _stoppa(storage, tenant_id, post, "kalender_fel", status="misslyckad")
        return _nej("kalender_fel", utskick_id=str(post["id"]), mote_id=str(mote["id"]))
    await storage.satt_kalenderutskick(
        tenant_id, str(post["id"]),
        falt={"status": "skickad", "leverantor": rad["leverantor"], "extern_id": handelse.extern_id, "lank": handelse.lank},
    )
    logger.info("Inbjudan från kalendern skickad för möte %s.", mote["id"])
    return Inbjudan(ok=True, utskick_id=str(post["id"]), mote_id=str(mote["id"]), leverantor=rad["leverantor"],
                    extern_id=handelse.extern_id, lank=handelse.lank, vard_user_id=vard)


async def efter_bekraftelse(storage: Any, tenant_id: str, inbjudan: Inbjudan) -> None:
    """Händelsen på mötet när bekräftelsen gått ut (moten.py skriver mötet).
    Kastar aldrig."""
    if not inbjudan.ok or not inbjudan.mote_id or not inbjudan.extern_id:
        return
    try:
        await moten.registrera_kalenderhandelse(
            storage, tenant_id, inbjudan.mote_id, leverantor=str(inbjudan.leverantor), extern_id=inbjudan.extern_id,
            vard_user_id=str(inbjudan.vard_user_id), lank=inbjudan.lank,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Händelsen kunde inte skrivas på möte %s", inbjudan.mote_id)


async def koa_installning(storage: Any, tenant_id: str, mote: dict[str, Any]) -> dict[str, Any] | None:
    """Köar avbokningen av mötets händelse. Behandlas av `behandla_kon`."""
    if not mote.get("extern_id"):
        return None
    return await storage.koa_kalenderutskick(tenant_id, mote_id=str(mote["id"]), atgard="stall_in")


def _tid(varde: Any) -> datetime | None:
    if varde in (None, ""):
        return None
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    t = datetime.fromisoformat(str(varde).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


async def _behandla(storage: Any, tenant_id: str, post: dict[str, Any], *, nu: datetime) -> str:
    mote = await storage.get_mote(tenant_id, str(post["mote_id"]))
    if mote is None or not mote.get("extern_id"):
        await storage.satt_kalenderutskick(tenant_id, str(post["id"]), falt={"status": "stoppad", "regel": "mote"})
        return "stoppad"
    thread = await storage.get_outreach_thread(tenant_id, str(mote["thread_id"])) if mote.get("thread_id") else None
    regel = await _sparrar(storage, tenant_id, thread)
    if regel is not None:
        await _stoppa(storage, tenant_id, post, regel)
        return "stoppad"
    rad = await koppling.aktiv_for(storage, tenant_id, str(mote.get("vard_user_id") or ""))
    if rad is None or rad["leverantor"] != mote.get("extern_leverantor"):
        await _stoppa(storage, tenant_id, post, "ingen_koppling")
        return "stoppad"
    try:
        nyckel = await koppling.atkomst(storage, tenant_id, rad, nu=nu)
        await leverantor.hamta(rad["leverantor"]).stall_in_handelse(nyckel, str(mote["extern_id"]))
    except (AvvisadNyckel, koppling.Kopplingsfel):
        await _stoppa(storage, tenant_id, post, "kalender_avvisad", status="misslyckad")
        return "misslyckad"
    except Exception as fel:  # noqa: BLE001
        forsok = int(post.get("forsok") or 0) + 1
        logger.warning("Avbokningen i kalendern föll (%s), försök %s", type(fel).__name__, forsok)
        if forsok >= MAX_FORSOK:
            await _stoppa(storage, tenant_id, post, "kalender_fel", status="misslyckad")
            return "misslyckad"
        await storage.satt_kalenderutskick(
            tenant_id, str(post["id"]), falt={"forsok": forsok, "nasta_forsok": nu + PAUS, "regel": "kalender_fel"}
        )
        return "koad"
    await storage.satt_kalenderutskick(tenant_id, str(post["id"]), falt={"status": "skickad", "leverantor": rad["leverantor"]})
    return "skickad"


async def behandla_kon(storage: Any, *, nu: datetime | None = None) -> list[dict[str, Any]]:
    """Sändarens varv: köade avbokningar hos varje kund. En kund som fallerar
    stoppar inte de andra."""
    nu = nu or datetime.now(timezone.utc)
    utfall: list[dict[str, Any]] = []
    for tenant in await storage.list_tenants():
        try:
            poster = await storage.list_kalenderutskick(tenant["id"], status="koad")
        except Exception:  # noqa: BLE001 — före migration 182 i en miljö
            logger.exception("Kalenderkön hos %s gick inte att läsa", tenant.get("slug"))
            continue
        for post in poster:
            if post["atgard"] != "stall_in":
                continue
            vanta = _tid(post.get("nasta_forsok"))
            if vanta is not None and vanta > nu:
                continue
            try:
                utfall.append({"tenant": tenant.get("slug"), "utskick": post["id"],
                               "utfall": await _behandla(storage, tenant["id"], post, nu=nu)})
            except Exception:  # noqa: BLE001
                logger.exception("Kalenderutskick %s föll oväntat", post.get("id"))
    return utfall
