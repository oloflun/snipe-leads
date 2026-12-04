"""Notismejl till kundens egna användare (planen 2026-12-04, del B).

## Varför

Inställningar › Notiser (lib/actions/notiser.ts, tabellen
`notification_preferences`) har sedan migration 043 frågat varje användare om
hen vill ha mejl, och om vad. Ingen kod läste svaret: det enda som mejlades
var Snajps eget larm (prioriterat_mejl.py), till Snajp. Den här modulen är
sändvägen till kunden.

## Vem som får mejlet

Alla medlemmar i arbetsytan, inte bara ägaren (`storage.list_notismottagare`),
var och en efter sin EGEN rad. Saknas raden har personen aldrig svarat, och då
gäller standarden: mejl på, alla händelser (`STANDARD_HANDELSER`, samma som
lib/notiser.ts och kolumnens standard i migration 176; ett test jämför dem).

Ingenting går ut från en spegel (development, `spegel_info`): där är
användarna produktionens riktiga kunder. Testläget (app/testlage.py) stoppar
däremot inte notisen: den går till arbetsytans egna användare, inte till
någon utomstående (docs/crm/TESTLAGE.md 1.2).

## Vad som INTE står i mejlet

Kundens kunders text: inget ämne, inget citat, ingen avsändare. Samma regel
som det prioriterade mejlet ("Vad som INTE står i mejlet" i
prioriterat_mejl.py). Mejlet säger vad som väntar och länkar in i appen, där
åtkomsten redan är reglerad.

## Tak

- En gång per användare, händelse och objekt (`notis_utskick`, unik nyckel).
  Spärren ligger i databasen och överlever en omstart, till skillnad från
  prioriterat_mejl.py:s minne.
- Högst `TAK_PER_TIMME` mejl per användare och timme. Når en händelse taket
  går ett mejl som samlar resten ("fler saker väntar"), och därefter är det
  tyst resten av timmen.

## Märkningen

Mejlet bär `Auto-Submitted: auto-generated` och `X-Snajp-Notis`, och ämnet
börjar med `AMNESMARKOR` och texten med `AVSANDARRAD`. Kopplar kunden den
brevlåda notisen hamnar i känner processor.py:ar_snajp_notis igen den, så att
den varken blir ett ärende, ett kontomejl eller en ny notis.

## Vad som aldrig får hända

Notisen får inte fälla det som föranledde den. Varje fel fångas och loggas,
och `skicka_kundnotis` returnerar antalet skickade mejl i stället för att
kasta.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import get_settings

logger = logging.getLogger("snajp-support.kundnotis")

#: Händelserna, i samma ordning som lib/notiser.ts (NOTISHANDELSER) och
#: migration 176:s check.
HANDELSER: tuple[str, ...] = ("lead", "escalation", "meeting", "account_mail")

#: Standarden för den som aldrig svarat. Speglar lib/notiser.ts (STANDARD) och
#: kolumnens standard; tests/notifications/test_kundnotis.py jämför dem.
STANDARD_EPOST = True
STANDARD_HANDELSER: tuple[str, ...] = ("lead", "escalation", "meeting", "account_mail")

#: Mejl per användare och timme innan resten samlas i ett.
TAK_PER_TIMME = 5

_TIDSTAK_SEKUNDER = 10.0

#: Headern som märker notisen. processor.py:ar_snajp_notis läser den.
NOTISHEADER = "X-Snajp-Notis"

#: Ämnets prefix och avsändarraden i texten. Ett kontrakt med
#: processor.py:ar_snajp_notis: ändras de här måste de ändras där.
AMNESMARKOR = "[Snajp]"
AVSANDARRAD = {"sv": "Det här mejlet kommer från Snajp.", "en": "This email comes from Snajp."}

#: Inställningens namn, som det står i Inställningar › Notiser
#: (components/crm/app/installningar/NotiserSektion.tsx).
_ETIKETT = {
    "lead": {"sv": "Nytt lead", "en": "New lead"},
    "escalation": {"sv": "Eskalering", "en": "Escalation"},
    "meeting": {"sv": "Bokat möte", "en": "Booked meeting"},
    "account_mail": {"sv": "Mejl om ert konto", "en": "Email about your account"},
}

#: Ämne och text per händelse och språk. Aldrig kundens kunders ord.
_TEXT = {
    "lead": {
        "sv": ("Ett lead har svarat positivt",
               "Ett lead har svarat positivt på ett utskick. Iris har stoppat uppföljningarna, "
               "så nästa steg är ert."),
        "en": ("A lead has replied positively",
               "A lead has replied positively to an outreach email. Iris has stopped the "
               "follow-ups, so the next step is yours."),
    },
    "escalation": {
        "sv": ("Ett ärende väntar på en människa",
               "Supportagenten har lämnat över ett ärende till en människa. Öppna det i Snajp "
               "för att svara kunden."),
        "en": ("A case is waiting for a person",
               "The support agent has handed a case over to a person. Open it in Snajp to "
               "reply to the customer."),
    },
    "meeting": {
        "sv": ("Ett möte är bokat",
               "Ett möte med ett lead är bokat. Tiden och tråden står i Snajp."),
        "en": ("A meeting has been booked",
               "A meeting with a lead has been booked. The time and the thread are in Snajp."),
    },
    "account_mail": {
        "sv": ("Ett mejl om ert konto väntar",
               "En leverantör har skrivit om ert konto, en faktura eller en provperiod. Mejlet "
               "ligger i Att hantera utan svarsutkast, så att en människa läser det."),
        "en": ("An email about your account is waiting",
               "A supplier has written about your account, an invoice or a trial. The email "
               "is in To handle without a draft reply, so that a person reads it."),
    },
}

#: Besked om användarens EGEN koppling (planen 2026-12-04, del F steg 5). Inte ett
#: val under Notiser: det gäller något bara användaren kan göra, och går till
#: just den användaren (`skicka_till_anvandare`).
TJANSTEHANDELSER: tuple[str, ...] = ("kalender",)

_TJANSTETEXT = {
    "kalender": {
        "sv": ("Koppla om din kalender",
               "Snajp kommer inte längre åt din kalender. Det händer när åtkomsten tagits bort hos "
               "Microsoft eller Google, eller när den gått ut. Tills du kopplar om skapas inga möten i "
               "din kalender, och kalenderfilen i bekräftelsemejlet gäller som förut."),
        "en": ("Reconnect your calendar",
               "Snajp can no longer reach your calendar. This happens when access was removed at "
               "Microsoft or Google, or when it expired. Until you reconnect, no meetings are created in "
               "your calendar, and the calendar file in the confirmation email works as before."),
    },
}

_SAMLAT = {
    "sv": ("Fler saker väntar på er",
           "Flera saker väntar på er i Snajp. För att inte fylla er inkorg skickar vi inga "
           "fler notiser den närmaste timmen. Öppna Snajp för att se allt."),
    "en": ("More things are waiting for you",
           "Several things are waiting for you in Snajp. To keep your inbox calm we send no "
           "more notifications for the next hour. Open Snajp to see everything."),
}


@dataclass(frozen=True)
class Kundnotis:
    """Ett färdigt notismejl. Bär bara våra egna texter och en länk."""

    amne: str
    text: str


def sprak_for(locale: str | None) -> str:
    """Arbetsytans språk: engelska bara när locale säger det, annars svenska."""
    return "en" if str(locale or "").strip().lower().startswith("en") else "sv"


def vill_ha(mottagare: dict[str, Any], handelse: str) -> bool:
    """Om användaren ska få mejlet. Saknad rad (None) ger standarden."""
    pa = mottagare.get("email_enabled")
    handelser = mottagare.get("events")
    pa = STANDARD_EPOST if pa is None else bool(pa)
    handelser = STANDARD_HANDELSER if handelser is None else tuple(handelser)
    return pa and handelse in handelser


def _lank(vag: str) -> str:
    bas = (get_settings().publik_bas_url or "").strip().rstrip("/")
    if not bas:
        return ""
    return f"{bas}{vag}" if vag.startswith("/") else ""


def bygg_notis(handelse: str, sprak: str, *, lank: str = "", installningar: str = "", samlat: bool = False) -> Kundnotis:
    """Mejlet. Tar inga uppgifter om ärendet, så det kan inte bära kundtext."""
    sprak = sprak if sprak in ("sv", "en") else "sv"
    rubrik, brod = _SAMLAT[sprak] if samlat else _TEXT[handelse][sprak]
    rader = [AVSANDARRAD[sprak], "", brod]
    if lank:
        rader += ["", ("Öppna i Snajp: " if sprak == "sv" else "Open in Snajp: ") + lank]
    etikett = _ETIKETT[handelse][sprak]
    rader += [
        "",
        (f"Ni får mejlet för att {etikett} är på under Inställningar › Notiser. Där kan ni stänga av det."
         if sprak == "sv" else
         f"You get this email because {etikett} is on under Settings › Notifications. You can turn it off there."),
    ]
    if installningar:
        rader.append(installningar)
    return Kundnotis(amne=f"{AMNESMARKOR} {rubrik}", text="\n".join(rader))


def ar_kundnotis(subject: str | None, body: str | None) -> bool:
    """Är mejlet en av våra notiser? Både ämnets prefix och avsändarraden
    krävs, så att en kund som skriver "[Snajp]" i ett ämne får ett svar."""
    text = body or ""
    return (subject or "").strip().startswith(AMNESMARKOR) and any(r in text for r in AVSANDARRAD.values())


def _headers_om_mojligt(provider: Any) -> dict[str, Any]:
    """Headers bara till en provider som tar emot dem (samma mönster som
    leads/provmejl.py): torrkörningen och loggningen har ingen parameter."""
    try:
        params = inspect.signature(provider.send).parameters
    except (TypeError, ValueError):
        return {}
    har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if "headers" in params or har_kwargs:
        return {"headers": {"Auto-Submitted": "auto-generated", NOTISHEADER: "1"}}
    return {}


async def _skicka(provider: Any, till: str, notis: Kundnotis, handelse: str) -> None:
    extra = _headers_om_mojligt(provider)
    if "headers" in extra:
        extra["headers"][NOTISHEADER] = handelse
    await asyncio.wait_for(
        provider.send(to=till, subject=notis.amne, body=notis.text, **extra),
        timeout=_TIDSTAK_SEKUNDER,
    )


async def skicka_kundnotis(
    storage: Any,
    tenant_id: str,
    *,
    handelse: str,
    objekt: str,
    vag: str = "",
    provider: Any = None,
) -> int:
    """Mejlar arbetsytans användare om en händelse. Kastar aldrig.

    Args:
        handelse: En av `HANDELSER`.
        objekt: Händelsens identitet (mejlets, ärendets eller trådens id).
            Samma objekt ger högst ett mejl per användare och händelse.
        vag: Sökvägen i appen, till exempel "/dashboard/support/arenden?arende=…".
            Länken blir `PUBLIC_BASE_URL` + vägen.
        provider: Sändvägen. Standard är `get_send_provider()`.

    Returns:
        Antalet mejl som gick iväg (det samlade räknas).
    """
    if handelse not in HANDELSER or not str(objekt or "").strip():
        logger.warning("Kundnotis med okänd händelse %r eller utan objekt hoppades över.", handelse)
        return 0
    objekt = str(objekt)[:200]
    try:
        if await storage.spegel_info():
            logger.info("Kundnotis %s hoppades över: spegeln mejlar inte produktionens användare.", handelse)
            return 0
        mottagare = await storage.list_notismottagare(tenant_id)
    except Exception:  # noqa: BLE001 — notisen får inte fälla det som föranledde den
        logger.exception("Kunde inte läsa notismottagarna för %s", tenant_id)
        return 0
    if not mottagare:
        return 0

    if provider is None:
        from ..leads.send_provider import get_send_provider

        provider = get_send_provider()
    lank = _lank(vag)
    installningar = _lank("/dashboard/installningar/notiser")
    skickade = 0
    for m in mottagare:
        adress = str(m.get("email") or "").strip()
        user_id = str(m.get("user_id") or "")
        if "@" not in adress or not user_id or not vill_ha(m, handelse):
            continue
        try:
            notis_id = await storage.reservera_notis(tenant_id, user_id=user_id, handelse=handelse, objekt=objekt)
            if notis_id is None:
                continue
            antal = await storage.rakna_notiser(
                tenant_id, user_id=user_id, sedan=datetime.now(timezone.utc) - timedelta(hours=1)
            )
            if antal > TAK_PER_TIMME:
                await storage.satt_notis_utfall(tenant_id, notis_id, "tyst")
                continue
            samlat = antal == TAK_PER_TIMME
            notis = bygg_notis(
                handelse, sprak_for(m.get("locale")),
                lank="" if samlat else lank, installningar=installningar, samlat=samlat,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Kundnotisen %s kunde inte bokas för %s", handelse, tenant_id)
            continue
        try:
            await _skicka(provider, adress, notis, handelse)
        except Exception as fel:  # noqa: BLE001 — en död mejlväg fäller inget
            logger.warning("Kundnotisen %s gick inte att skicka (%s)", handelse, type(fel).__name__)
            try:
                await storage.slapp_notis(tenant_id, notis_id)
            except Exception:  # noqa: BLE001
                logger.exception("Bokningen av kundnotisen kunde inte släppas")
            continue
        try:
            await storage.satt_notis_utfall(tenant_id, notis_id, "samlad" if samlat else "skickad")
        except Exception:  # noqa: BLE001
            logger.exception("Utfallet av kundnotisen kunde inte sparas")
        skickade += 1
    if skickade:
        logger.info("Kundnotis %s skickad till %d användare hos %s", handelse, skickade, tenant_id)
    return skickade


async def skicka_till_anvandare(
    storage: Any,
    tenant_id: str,
    *,
    user_id: str,
    handelse: str,
    objekt: str,
    vag: str = "",
    provider: Any = None,
) -> bool:
    """Ett besked till EN användare om något bara hen kan göra (TJANSTEHANDELSER),
    oavsett valen under Notiser. Samma dubblettspärr och märkning som
    `skicka_kundnotis`, och inget går ut från en spegel. Kastar aldrig;
    True när mejlet gick iväg."""
    if handelse not in TJANSTEHANDELSER or not str(objekt or "").strip():
        logger.warning("Besked med okänd händelse %r eller utan objekt hoppades över.", handelse)
        return False
    objekt = str(objekt)[:200]
    try:
        if await storage.spegel_info():
            return False
        mottagare = next(
            (m for m in await storage.list_notismottagare(tenant_id) if str(m.get("user_id")) == str(user_id)), None
        )
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte läsa mottagaren av beskedet hos %s", tenant_id)
        return False
    adress = str((mottagare or {}).get("email") or "").strip()
    if "@" not in adress:
        return False
    sprak = sprak_for((mottagare or {}).get("locale"))
    rubrik, brod = _TJANSTETEXT[handelse][sprak]
    rader = [AVSANDARRAD[sprak], "", brod]
    lank = _lank(vag)
    if lank:
        rader += ["", ("Öppna i Snajp: " if sprak == "sv" else "Open in Snajp: ") + lank]
    notis = Kundnotis(amne=f"{AMNESMARKOR} {rubrik}", text="\n".join(rader))
    try:
        notis_id = await storage.reservera_notis(tenant_id, user_id=str(user_id), handelse=handelse, objekt=objekt)
    except Exception:  # noqa: BLE001
        logger.exception("Beskedet %s kunde inte bokas", handelse)
        return False
    if notis_id is None:
        return False
    if provider is None:
        from ..leads.send_provider import get_send_provider

        provider = get_send_provider()
    try:
        await _skicka(provider, adress, notis, handelse)
    except Exception as fel:  # noqa: BLE001
        logger.warning("Beskedet %s gick inte att skicka (%s)", handelse, type(fel).__name__)
        try:
            await storage.slapp_notis(tenant_id, notis_id)
        except Exception:  # noqa: BLE001
            logger.exception("Bokningen av beskedet kunde inte släppas")
        return False
    try:
        await storage.satt_notis_utfall(tenant_id, notis_id, "skickad")
    except Exception:  # noqa: BLE001
        logger.exception("Utfallet av beskedet kunde inte sparas")
    return True


__all__ = [
    "AMNESMARKOR",
    "AVSANDARRAD",
    "HANDELSER",
    "NOTISHEADER",
    "STANDARD_EPOST",
    "STANDARD_HANDELSER",
    "TAK_PER_TIMME",
    "TJANSTEHANDELSER",
    "Kundnotis",
    "ar_kundnotis",
    "bygg_notis",
    "skicka_kundnotis",
    "skicka_till_anvandare",
    "sprak_for",
    "vill_ha",
]
