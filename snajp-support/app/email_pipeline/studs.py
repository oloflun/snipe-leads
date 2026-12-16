"""Studsar på utskick som gått genom kundens egen inkorg (handoffen
2026-12-12, "Öppet för agenten": studsar från mejl som går genom kundens egen
Gmail räknas inte i leveransstoppet).

## Varför

Leveransstoppet (send_guard regel 5e) räknar studsar och klagomål ur
`outreach_messages.leverans`. Fram till nu skrev bara Resends webhook dit
(sending_domains.apply_email_event). Sedan 2026-12-08 kan ett utskick gå från
kundens kopplade inkorg (leads/inkorg_sandning.py: Gmail API, Microsoft Graph
eller SMTP), och då når studsen aldrig Resend. Den kommer tillbaka som ett
felmeddelande från leverantörens server (mailer-daemon, postmaster) i samma
inkorg, där synken läste det som ett nyhetsbrev och lät det ligga. En kund som
skickade till en köpt lista genom sin Gmail såg därför aldrig stoppet, och
studsade adresser kontaktades igen.

## Regeln

Bara ett standardformat räknas: en leveransrapport enligt RFC 3464
(`multipart/report; report-type=delivery-status`), som Gmail, Outlook och de
vanliga servrarna skickar. Rapportens egna fält avgör, aldrig ämnet eller
texten: `Action: failed` och en permanent `Status: 5.x.x`. En tillfällig studs
(4.x.x, full brevlåda) räknas inte, samma som Resend-vägen.

Rapporten knyts till ett utskick, aldrig bara till en adress:

1. **Det studsade mejlets Message-ID** (ur den bifogade kopian eller dess
   huvuden) mot utskickets `leverantor_id`. Det fungerar för Graph och SMTP,
   där `leverantor_id` är vårt eget Message-ID.
2. **Annars mottagaren**: det senaste utskicket till den adressen som gick
   från just den här inkorgens adress. Gmail API byter ut Message-ID och
   `leverantor_id` är där Gmails eget id, så steg 1 träffar aldrig.

Träffar rapporten inget utskick (kundens eget mejl studsade, inte Iris)
händer ingenting: varken markering eller spärr.

En träff markerar utskicket `leverans = 'studs'` och spärrar adressen hos
kunden, precis som Resends webhook.
"""

from __future__ import annotations

import email
import email.message
import email.utils
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("snajp-support.studs")

#: Hur långt bak ett utskick kan knytas till en studs. Längre än
#: leveransstoppets fönster (14 dagar): en sen rapport ska ändå spärra adressen.
SOK_DAGAR = 30

_MESSAGE_ID = re.compile(r"<[^<>\s]+@[^<>\s]+>")


@dataclass(frozen=True)
class Studs:
    """En leveransrapport om permanent studs. `mottagare` i gemener."""

    mottagare: tuple[str, ...]
    original_id: str | None = None


def _adress_ur_falt(varde: object) -> str | None:
    """`rfc822; Lead@Bolaget.se` → `lead@bolaget.se`. Andra adresstyper än
    rfc822 (x400 och liknande) är inga mejladresser."""
    text = str(varde or "").strip()
    if not text:
        return None
    if ";" in text:
        typ, text = text.split(";", 1)
        if typ.strip().lower() != "rfc822":
            return None
    _, adress = email.utils.parseaddr(text.strip())
    adress = adress.strip().lower()
    return adress if adress.count("@") == 1 and "." in adress.rsplit("@", 1)[1] else None


def _permanent(block: email.message.Message) -> bool:
    if str(block.get("Action") or "").strip().lower() != "failed":
        return False
    return str(block.get("Status") or "").strip().startswith("5.")


def _original_id(rapport: email.message.Message, delar: list[Any]) -> str | None:
    """Det studsade mejlets Message-ID: ur den bifogade kopian eller dess
    huvuden, annars ur rapportens In-Reply-To/References."""
    for del_ in delar:
        typ = del_.get_content_type()
        huvuden: email.message.Message | None = None
        if typ == "message/rfc822":
            inre = del_.get_payload()
            huvuden = inre[0] if isinstance(inre, list) and inre else None
        elif typ == "text/rfc822-headers":
            innehall = del_.get_payload(decode=True) or b""
            huvuden = email.message_from_bytes(innehall if isinstance(innehall, bytes) else str(innehall).encode())
        if huvuden is not None:
            traff = _MESSAGE_ID.search(str(huvuden.get("Message-ID") or ""))
            if traff:
                return traff.group(0)
    for namn in ("In-Reply-To", "References"):
        traff = _MESSAGE_ID.search(" ".join(str(v) for v in rapport.get_all(namn) or []))
        if traff:
            return traff.group(0)
    return None


def las_studs(message: email.message.Message) -> Studs | None:
    """En leveransrapport om permanent studs, eller None.

    Bara rapportens egna delar läses (de direkta delarna i
    `multipart/report`): en vidarebefordrad rapport inuti ett vanligt mejl är
    ingen studs på kundens utskick."""
    try:
        if message.get_content_type() != "multipart/report":
            return None
        if str(message.get_param("report-type") or "").lower() != "delivery-status":
            return None
        delar = message.get_payload()
        if not isinstance(delar, list):
            return None
        mottagare: list[str] = []
        for del_ in delar:
            if del_.get_content_type() != "message/delivery-status":
                continue
            block = del_.get_payload()
            # Första blocket gäller hela rapporten, resten ett per mottagare.
            for b in block[1:] if isinstance(block, list) else []:
                if not _permanent(b):
                    continue
                adress = _adress_ur_falt(b.get("Final-Recipient")) or _adress_ur_falt(b.get("Original-Recipient"))
                if adress and adress not in mottagare:
                    mottagare.append(adress)
        if not mottagare:
            return None
        return Studs(mottagare=tuple(mottagare), original_id=_original_id(message, delar))
    except Exception:  # noqa: BLE001 — en trasig rapport ska aldrig fälla inläsningen av mejlet
        logger.exception("Kunde inte läsa leveransrapporten")
        return None


async def registrera_studs(storage: Any, tenant_id: str, *, inkorgsadress: str, studs: Studs) -> int:
    """Markerar utskicken rapporten gäller och spärrar adresserna. Returnerar
    antalet utskick som markerades. Idempotent: samma rapport två gånger
    markerar samma utskick igen och spärrar ingen adress två gånger."""
    adress = str(inkorgsadress or "").strip().lower()
    if not adress:
        return 0
    nu = datetime.now(timezone.utc)
    markerade = 0
    for mottagare in studs.mottagare:
        meddelande_id = await storage.utskick_for_studs(
            tenant_id, fran_adress=adress, mottagare=mottagare,
            original_id=studs.original_id, dagar=SOK_DAGAR,
        )
        if not meddelande_id:
            continue
        if await storage.markera_leverans(tenant_id, meddelande_id, utfall="studs", at=nu):
            markerade += 1
        await storage.add_suppression(tenant_id, email=mottagare, reason="studs")
    if markerade:
        logger.info("Studs i inkorgen %s: %d utskick markerade.", adress, markerade)
    return markerade
