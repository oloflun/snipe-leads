"""Bron från mejl till hjälpsamtal och ärende (den autonoma supportagenten, uppgift 4.3).

## Vad som händer

Ett mejl till Snajps egna adresser (kontakt@, team@ och aliasen till samma brevlåda)
från en registrerad användare hos en kund är kundens fråga till Snajps support, inte ett
kundmejl som Snajps egen inkorg ska klassa och skriva ett utkast till. Med brytaren
`MEJLINGANG_PA` på går ett sådant mejl, före klassningen (`processor.process_email`),
hit i stället:

1. Mejlet blir ett hjälpsamtal under HJÄLPENS egen kund (`Settings.hjalp_tenant_slug`)
   och användarens egen identitet, `<användar-id>@kund.snajp.se`: samma samtal som
   användaren har i hjälprutan (`api/hjalp.py`, `lib/snajp/hjalp.ts`). Aldrig kundens
   kund, aldrig Snajps, och aldrig arbetsytans tal (`arbetsyta` sätts inte): det är
   CLAUDE.md, Hjälprutan regel 1, för mejlvägen.
2. När hjälpen bedömer att något är fel (`ar_fel`) blir det också ett plattformsärende
   med användaren som rapportör, så att det syns under Mina ärenden för just den
   användaren och ingen annan (`api/plattformsarenden.py` filtrerar på rapportören).
   Ett svar i samma tråd blir en händelse på det öppna ärendet i stället för ett nytt,
   alltid, också när hjälpen svarar själv.
3. Hjälpens svar går till kunden (uppgift 4.4, `sender.skicka_kundsvar`): bara till
   adressen som den står i registret, aldrig till en adress som bara stod i mejlet, och
   från Snajps supportadress (inställningen `SNAJP_SUPPORTADRESS`).
4. Mejlet i Snajps inkorg går till Att hantera, avbockat: det är besvarat av hjälpen,
   men syns för den som vill se det.

## Vem som räknas som kund

Bara när ALLT detta håller, annars går mejlet den vanliga vägen, oförändrad:

- brytaren är på och mejlet ligger i Snajps egen inkorg (kunden `SNAJPS_SLUG`);
- avsändaren är styrkt (uppgift 4.1): flaggan på mejlraden är sann OCH den sparade
  raden Authentication-Results styrker From-domänen när den prövas om här, och den är
  skriven av en betrodd server (`MEJLINGANG_BETRODDA`; tom lista = inget är styrkt).
  Bron kräver `dmarc=pass` för From-domänen eller `dkim=pass` signerat av just
  From-domänen (`akthet.styrkt_for_bron`); `spf=pass` ensam räcker inte;
- avsändaren är en registrerad användare (uppgift 4.2, `anvandare_for_adress`) hos en
  annan kund än Snajp och hjälpen;
- mejlet är inget automatutskick och inte redan besvarat i brevlådan;
- hjälpens kund finns.

En adress som bara liknar en kunds, ett ostyrkt mejl eller ett mejl från en okänd
avsändare ger alltså ingen insyn i något konto. Begränsad behandling (GDPR art. 18) och
Snajps egna notiser prövas före bron i processorn och går före den.

## När hjälpen inte kan svara

Saknar hjälpens kund avtal, är dess dygnsbudget eller användarens tak i hjälprutan
slut (`rate_limit_db`, samma räknare) eller faller körningen går mejlet
till Att hantera, oavbockat, så att en människa läser det. Är mejlet ett svar i
tråden till ett öppet ärende blir det ändå händelsen kundsvar där, en gång: föll
skrivningen av ärendet självt prövas den inte igen. Det går aldrig tillbaka till
Snajps vanliga väg: kundens mejl ska inte få ett utkast skrivet under Snajps egna regler.
Samma sak när svaret inte når kunden (supportadressen saknas, sändningen faller, spärren
för begränsad behandling, ett simulerat utskick eller ett testmejl): samtalet och ett
ärende står kvar, men mejlet blir oavbockat. Ett mejl utan ämne och text från en styrkt
kund går också till en människa.

## En körning till av samma mejl

Bron tar mejlet (oavbockat i Att hantera) innan hjälpen körs, och bockar av det först när
svaret nått kunden. Körs mejlet om, till exempel för att en skrivning föll efter att
svaret gått ut, ser bron i lagret att mejlet redan är taget och gör ingenting: kunden får
inget andra svar och ärendet ingen andra händelse kundsvar.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from ..config import get_settings
from ..notifications.prioriterat_mejl import skicka_felrapport
from ..storage.base import Storage
from . import akthet
from .. import omfang

logger = logging.getLogger("snajp-support.kundmejl")

#: Snajps eget konto: bron gäller bara mejl som hämtats ur dess inkorg.
SNAJPS_SLUG = "snajp"

#: Kanalen hjälpsamtalet förs i: mejlets ton och längd (ss_channel_configs).
KANAL = "email"

#: Eskaleringskoder (agent/support_regler.ORSAKER) som inte gör samtalet till ett
#: ärende: ett påhopp, och ett samtal som en medarbetare redan äger.
INGET_ARENDE = frozenset({"pahopp", "medarbetare_tog_over"})

#: Sidan på ärendet och i hjälpens tur: ett mejl har ingen sida, och fältet kräver en
#: sökväg. I turen gör den mejlet till en hjälpfråga (se `_kor_hjalpen`).
SIDA = "/"

#: Vyn på ärendet: kundens egen yta, som en rapport ur hjälprutan utan adminbesök.
VY = "egen"

#: Svarsprefix som tas bort från ämnet, så att ett svar i samma tråd hittar ärendet.
_SVARSPREFIX = re.compile(r"^\s*(?:(?:re|sv|vs|aw|fw|fwd|vb)\s*:\s*)+", re.IGNORECASE)

#: Mejlets lägen där bron ännu inte tagit det. Allt annat är redan taget (av bron, eller
#: av en människa), och en omkörning gör ingenting.
_OBEHANDLAD = frozenset({"new", "failed"})

#: Fältens tak i PlattformsarendeRequest.
_FALTTAK = 4000

#: Mejlen om nya ärenden körs i bakgrunden. Referenserna håller uppgifterna vid
#: liv (asyncio.create_task är svag).
_pagaende: set[asyncio.Task] = set()


def ar_fel(svar: dict[str, Any]) -> bool:
    """Bedömer hjälpen att något är fel? Ja när den inte kunde lösa det själv
    (eskalerade), utom för koderna i `INGET_ARENDE`."""
    return bool(svar.get("escalated")) and svar.get("escalation_code") not in INGET_ARENDE


def _amne(subject: object) -> str:
    return _SVARSPREFIX.sub("", str(subject or "")).strip()


def _styrkt(email: dict[str, Any]) -> bool:
    """Flaggan från ingest räcker inte ensam: raden den byggde på prövas om med
    brons regel (DMARC, eller DKIM signerat av From-domänen; aldrig SPF ensam), och
    bara en rad som en betrodd server skrivit räknas (MEJLINGANG_BETRODDA). Utan
    betrodda servrar är inget mejl styrkt."""
    if email.get("fran_styrkt") is not True:
        return False
    rad = email.get("autentisering")
    betrodda = get_settings().mejlingang_betrodda_servrar()
    return bool(rad) and akthet.styrkt_for_bron(email.get("from_email"), [rad], betrodda=betrodda) is not None


async def _tenant_med_slug(storage: Storage, slug: str) -> str | None:
    for tenant in await storage.list_tenants():
        if tenant.get("slug") == slug:
            return str(tenant["id"])
    return None


async def _kor_hjalpen(
    storage: Storage, tenant_id: str, *, meddelande: str, amne: str, kundadress: str, is_test: bool
) -> dict[str, Any]:
    """En tur i hjälpsamtalet, som chatten kör den (api/chat.py:_process)."""
    if get_settings().is_simulation():
        from ..simulation.sim_agent import run_sim_agent

        return await run_sim_agent(
            storage, tenant_id, message=meddelande, subject=amne, channel=KANAL,
            customer_email=kundadress, customer_name=None, has_image=False,
        )
    from ..agent.support_agent import run_support_agent

    # `sida` gör turen till en hjälpfråga i agenten (support_agent: `hjalpfraga`):
    # samtalsreglerna med säkerhetsregeln, urvalet utan plattformsadminens artiklar och
    # ingen svarscache. SIDA pekar inte ut något gränssnitt (snajp_hjalp.plats ger
    # okänt), och agenten säger då att kunden kan stå i vilket som helst.
    return await run_support_agent(
        storage, tenant_id, message=meddelande, subject=amne, channel=KANAL,
        customer_email=kundadress, customer_name=None, attachments=[], is_test=is_test,
        sida=SIDA,
    )


async def _vem(storage: Storage, tenant_id: str, email: dict[str, Any]) -> dict[str, Any] | None:
    """Användaren och hjälpens kund när mejlet ska över bron, annars None.
    Varje villkor i modulens beskrivning prövas här, billigast först."""
    if not get_settings().mejlingang_pa:
        return None
    if email.get("automatutskick") or email.get("besvarat_i_brevladan"):
        return None
    if not _styrkt(email):
        return None
    if ((await storage.get_tenant(tenant_id)) or {}).get("slug") != SNAJPS_SLUG:
        return None
    anvandare = await storage.anvandare_for_adress(str(email.get("from_email") or ""))
    if not anvandare:
        return None
    hjalp = await _tenant_med_slug(storage, get_settings().hjalp_tenant_slug)
    if hjalp is None or str(anvandare["tenant_id"]) in (str(tenant_id), hjalp):
        return None
    return {"anvandare": anvandare, "hjalp": hjalp}


async def _mejla_om_arende(nummer: str, arende_id: str, hjalp: str) -> None:
    try:
        await skicka_felrapport(nummer=nummer, arende_id=arende_id, tenant_id=hjalp)
    except Exception:  # noqa: BLE001 — mejlet får aldrig fälla ärendet
        logger.warning("Mejlet om ärende %s kunde inte skickas.", nummer, exc_info=True)


async def _arende(
    storage: Storage, anvandare: dict[str, Any], hjalp: str, *, amne: str, text: str, skapa: bool
) -> str | None:
    """En händelse på det öppna ärendet för samma tråd, alltid när det finns ett,
    och annars, när `skapa` är sant (hjälpen bedömer att något är fel), ett nytt
    ärende med användaren som rapportör. Numret, eller None när inget ärende berörs
    eller kunden saknar slug."""
    from ..api.schemas import PlattformsarendeRequest

    kund = await storage.get_tenant(str(anvandare["tenant_id"])) or {}
    slug = kund.get("slug")
    if not slug:
        if skapa:
            logger.info("Kundmejlet fick inget ärende: kunden saknar slug (tenant %s).", anvandare["tenant_id"])
        return None
    gjorde = (amne or text)[:_FALTTAK]
    hande = text[:_FALTTAK]
    rapportor, yta = str(anvandare["user_id"]), str(anvandare["workspace_id"])

    # Samma tråd: händelsen skrivs villkorat på statusen som lästes, som i
    # api/plattformsarenden.svara_pa_arende. Byter någon status emellan söks det om.
    for _ in range(3):
        oppet = await storage.hitta_oppet_plattformsarende(
            rapportor_user_id=rapportor, kund_workspace_id=yta, kund_tenant_slug=slug, gjorde=gjorde)
        if oppet is None:
            break
        andrat = await storage.andra_plattformsarende(
            oppet["id"],
            status="undersoks" if oppet["status"] == "behover_mer" else oppet["status"],
            kraver_status=(oppet["status"],),
            rapportor_user_id=rapportor,
            handelse={"typ": "kundsvar", "meddelande": hande, "synlig_for_kund": True, "aktor": "kund"},
        )
        if andrat is not None:
            return oppet["nummer"]
    else:
        logger.warning("Kundmejlets ärende bytte status under skrivningen tre gånger.")
        return None
    if not skapa:
        return None

    falt = PlattformsarendeRequest(
        rapportor_user_id=rapportor, rapportor_namn=None, kund_workspace_id=yta, kund_tenant_slug=slug,
        vy=VY, roll=str(anvandare.get("roll") or "member")[:40], besok_av_admin=False, sida=SIDA,
        gjorde=gjorde, hande=hande, vantade="",
    ).model_dump()
    # Kunden skrev mejlet: ärendet är kundens (kalla 'kund'), som en rapport ur
    # hjälprutan, och den första händelsen syns i Mina ärenden. Ingången är mejlet (uppgift 4.6).
    falt.pop("ingang", None)
    arende = await storage.skapa_plattformsarende(falt, aktor="kund", synlig_for_kund=True, ingang="mejl")
    uppgift = asyncio.create_task(omfang.bakgrund(_mejla_om_arende(arende["nummer"], arende["id"], hjalp)))
    _pagaende.add(uppgift)
    uppgift.add_done_callback(_pagaende.discard)
    return arende["nummer"]


async def bro(storage: Storage, tenant_id: str, email: dict[str, Any]) -> dict[str, Any] | None:
    """Kör bron för mejlet. None: mejlet går den vanliga vägen, och ingenting är
    skrivet. Annars processorns utfall. Kastar aldrig."""
    email_id = email["id"]
    try:
        vem = await _vem(storage, tenant_id, email)
    except Exception:  # noqa: BLE001 — en uppslagning som faller ändrar ingenting
        logger.exception("Bron kunde inte pröva mejlet %s; det går den vanliga vägen.", email_id)
        return None
    if vem is None:
        return None

    from ..api import rate_limit_db
    from ..api.hjalp import KUNDDOMAN
    from ..avtalsgrind import avtal_saknas
    from ..budget import kontrollera_support_budget

    anvandare, hjalp = vem["anvandare"], vem["hjalp"]
    # En omkörning av ett mejl som bron redan tagit (svaret skickat, eller mejlet hos en
    # människa) gör ingenting: inget andra svar till kunden och ingen andra händelse på
    # ärendet. Läget läses i lagret, aldrig ur mejlet som det lästes in.
    nu = await storage.get_email(tenant_id, email_id) or {}
    if nu.get("status") not in _OBEHANDLAD:
        logger.info("Mejlet %s är redan taget av bron (status %s); ingen ny körning.", email_id, nu.get("status"))
        return {"action": "att_hantera"}

    amne = _amne(email.get("subject"))
    text = str(email.get("body_text") or "").strip() or amne
    if not text:
        # Styrkt och från en registrerad kund, men inget att fråga hjälpen om. Det går
        # inte heller den vanliga vägen (kundens mejl får inget utkast under Snajps
        # regler): en människa läser det.
        await storage.update_email(tenant_id, email_id, status="att_hantera")
        await storage.log_decision(
            tenant_id, email_id=email_id, event="kundmejl",
            detail={"note": "Från en registrerad kund, men utan ämne och text: till Att hantera.",
                    "user_id": str(anvandare["user_id"]), "fel": None, "arende": None},
        )
        return {"action": "att_hantera"}

    # Samma tak som hjälprutan (api/chat.py): hjälpens kund och användarens id.
    tak = rate_limit_db.scopes_for(hjalp, str(anvandare["user_id"]))
    # Ärendet prövas en gång per mejl, aldrig två: faller anropet efter att händelsen
    # skrivits ska det inte skrivas igen (hellre en händelse som saknas än två).
    arende_provat = False
    # Mejlet tas FÖRE hjälpen, ärendet och svaret: det läggs oavbockat i Att hantera, och
    # bockas av först när svaret nått kunden. Faller något efter det här, också
    # skrivningarna efter ett skickat svar, står mejlet hos en människa och en ny körning
    # gör ingenting (ovan). Faller själva skrivningen här är ingenting gjort, och mejlet
    # står kvar som nytt.
    await storage.update_email(tenant_id, email_id, status="att_hantera")
    try:
        if await avtal_saknas(storage, hjalp):
            raise RuntimeError("hjälpens kund saknar avtal")
        await kontrollera_support_budget(storage, hjalp)
        await rate_limit_db.enforce(storage, tak)
        svar = await _kor_hjalpen(
            storage, hjalp, meddelande=text, amne=amne,
            kundadress=f"{anvandare['user_id']}{KUNDDOMAN}", is_test=bool(email.get("is_test")),
        )
        await rate_limit_db.record(storage, tak, sum(1 for steg in (svar.get("step_log") or []) if "skill" in steg))
        fel = ar_fel(svar)
        # Ett svar i samma tråd som ett öppet ärende blir alltid händelsen kundsvar,
        # också när hjälpen svarar själv; ett nytt ärende bara när något är fel.
        arende_provat = True
        nummer = await _arende(storage, anvandare, hjalp, amne=amne, text=text, skapa=fel)
    except Exception as orsak:  # noqa: BLE001 — också budgeten och taket: en människa läser mejlet
        logger.warning("Hjälpen kunde inte ta kundmejlet %s (%s); till Att hantera.", email_id, type(orsak).__name__)
        # Kundens svar i tråden hamnar ändå på det öppna ärendet (avtal, budget, tak,
        # fel), så att ett ärende i behover_mer inte står kvar där. Inget nytt ärende:
        # hjälpen har inte bedömt något. Mejlet ligger redan i Att hantera (taget ovan).
        nummer = None
        if not arende_provat:
            try:
                nummer = await _arende(storage, anvandare, hjalp, amne=amne, text=text, skapa=False)
            except Exception as fel_i_arendet:  # noqa: BLE001 — mejlet går ändå till en människa
                logger.warning("Kundsvaret på mejlet %s kunde inte skrivas på ärendet (%s).",
                               email_id, type(fel_i_arendet).__name__)
        await storage.log_decision(
            tenant_id, email_id=email_id, event="kundmejl",
            detail={"note": "Från en registrerad kund, men hjälpen kunde inte svara: till Att hantera.",
                    "user_id": str(anvandare["user_id"]), "fel": None, "arende": nummer},
        )
        return {"action": "att_hantera", "arende": nummer} if nummer else {"action": "att_hantera"}

    # Svaret till kunden (uppgift 4.4): bara till adressen i registret och från Snajps
    # supportadress, båda prövade i sender.skicka_kundsvar. Går det inte ut har kunden
    # inget svar, och mejlet står kvar oavbockat i Att hantera för en människa.
    utskick, skickat = await _skicka_svaret(storage, tenant_id, email, anvandare, svar)
    detalj = {
        "user_id": str(anvandare["user_id"]),
        "hjalp_ticket_id": svar.get("ticket_id"),
        "hjalp_customer_id": svar.get("customer_id"),
        "fel": fel,
        "arende": nummer,
        "utskick": utskick,
    }
    if not skickat:
        # Mejlet ligger redan oavbockat i Att hantera (taget ovan).
        await _bokfor(storage, tenant_id, email_id, avbocka=False, detail={
            "note": "Från en registrerad kund, men svaret nådde inte kunden: till Att hantera.", **detalj})
        return {"action": "att_hantera", "arende": nummer}

    await _bokfor(storage, tenant_id, email_id, avbocka=True, detail={
        "note": "Från en registrerad kund: besvarat i hjälpsamtalet.", **detalj})
    return {"action": "hjalpsamtal", "arende": nummer}


async def _bokfor(storage: Storage, tenant_id: str, email_id: str, *, avbocka: bool, detail: dict[str, Any]) -> None:
    """Avbockningen och beslutsloggen efter svaret. Kastar aldrig: svaret har redan gått
    (eller inte), och ett fel här får inte göra att mejlet körs om. Faller avbockningen
    står mejlet oavbockat i Att hantera, där en människa ser det."""
    try:
        if avbocka:
            await storage.update_email(tenant_id, email_id, status="att_hantera", hanterad=True)
        await storage.log_decision(tenant_id, email_id=email_id, event="kundmejl", detail=detail)
    except Exception as orsak:  # noqa: BLE001 — se ovan
        logger.warning("Kundmejlet %s kunde inte bokföras efter svaret (%s).", email_id, type(orsak).__name__)


async def _skicka_svaret(
    storage: Storage, tenant_id: str, email: dict[str, Any], anvandare: dict[str, Any], svar: dict[str, Any]
) -> tuple[str, bool]:
    """Hjälpens svar till kunden. (Noteringen för beslutsloggen, om mejlet räknas som
    besvarat.) Kastar aldrig: ett svar som inte gick ut är ett utfall, inte ett fel.
    Ett simulerat utskick och ett testmejl har inte nått kunden och räknas inte som
    besvarade."""
    from .sender import NOT_SIMULERAT, NOT_TESTMEJL, SandningsFel, skicka_kundsvar

    text = str(svar.get("reply") or "").strip()
    if not text:
        return "Hjälpen gav inget svar att skicka.", False
    try:
        notering = await skicka_kundsvar(
            storage, email, user_id=str(anvandare["user_id"]), tenant_id=tenant_id, content=text)
    except SandningsFel as orsak:
        logger.warning("Kundsvaret på mejlet %s gick inte ut (%s).", email["id"], type(orsak).__name__)
        return str(orsak), False
    except Exception as orsak:  # noqa: BLE001 — en människa svarar i stället
        logger.exception("Kundsvaret på mejlet %s föll (%s).", email["id"], type(orsak).__name__)
        return "Svaret kunde inte skickas.", False
    return notering, notering not in (NOT_SIMULERAT, NOT_TESTMEJL)
