"""Utskick FRÅN kundens kopplade inkorg (Buddy 2026-12-08).

Förut gick ett utskick med valet Kopplad inkorg alltid från kundens
Snajp-adress, eftersom Resend bara skickar från en verifierad domän och
utgående SMTP genom kundens server inte var byggt (docs/BESLUT.md 2026-12-05,
P2). Buddy ville skicka från sin Gmail och kunde inte.

## Tre sätt (`sandsatt`)

* `google`: en inkorg kopplad med inloggningen hos Google. Mejlet går genom
  Gmail API (`users.messages.send`) över HTTPS, och Gmail lägger det i
  Skickat själv.
* `microsoft`: inloggningen hos Microsoft. Mejlet går genom Microsoft Graph
  (`/me/sendMail` med hela MIME-meddelandet), och Outlook lägger det i
  Skickade objekt.
* `smtp`: en inkorg kopplad med app-lösenord, genom leverantörens SMTP med
  samma lösenord. Bara när `INKORG_SMTP_SANDNING` är satt: Railway stänger
  utgående SMTP på allt under Pro (uppmätt 2026-12-08), och ett sätt som
  aldrig kan lyckas ska inte erbjudas.

Mejlet byggs av `send_provider.bygg_meddelande`, samma MIME som SMTP-sändaren:
textdelen, HTML-delen med signaturen, bilagorna och rubrikerna (trådning,
List-Unsubscribe). From är alltid inkorgens adress, vad anroparen än lämnar.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import smtplib
from email.utils import make_msgid
from typing import Any

import httpx

from ..config import get_settings
from ..email_pipeline import inkorg_oauth
from .send_provider import (
    SMTP_TIDSTAK_SEKUNDER,
    Bilaga,
    BlockeradSmtpPort,
    SandningAvvisad,
    bygg_meddelande,
    vagra_radbrytning,
)

logger = logging.getLogger("snajp-support.leads.inkorg-sandning")

GMAIL_SKICKA = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
GRAPH_SKICKA = "https://graph.microsoft.com/v1.0/me/sendMail"

#: IMAP-värd → (SMTP-värd, port) för app-lösenordets väg.
SMTP_FOR_IMAP = {
    "imap.gmail.com": ("smtp.gmail.com", 587),
    "imap.mail.me.com": ("smtp.mail.me.com", 587),
    "outlook.office365.com": ("smtp.office365.com", 587),
    "mailcluster.loopia.se": ("mailcluster.loopia.se", 587),
    "imap.one.com": ("send.one.com", 587),
}


def smtp_vard(imap_vard: str | None) -> tuple[str, int] | None:
    """SMTP-värden för en IMAP-värd: de kända först, annars `imap.` bytt mot `smtp.`."""
    vard = (imap_vard or "").strip().lower()
    if not vard:
        return None
    if vard in SMTP_FOR_IMAP:
        return SMTP_FOR_IMAP[vard]
    if vard.startswith("imap."):
        return "smtp." + vard[len("imap."):], 587
    return None


def sandsatt(mailbox: dict, tenant_slug: str = "") -> str | None:
    """`google`, `microsoft`, `smtp` eller None: hur ett utskick kan gå från
    inkorgens egen adress. None betyder att det inte kan det, och då går
    mejlet från Snajp-adressen med inkorgen som svarsadress, som förut."""
    if mailbox.get("status") != "active" or mailbox.get("provider") == "mock" or not mailbox.get("address"):
        return None
    lev = inkorg_oauth.leverantor_for(mailbox)
    if lev:
        return lev if lev in inkorg_oauth.tillgangliga() else None
    if not get_settings().inkorg_smtp_sandning:
        return None
    from ..email_pipeline.poller import host_for_mailbox, losenord_for

    if smtp_vard(host_for_mailbox(mailbox)) and losenord_for(mailbox, tenant_slug):
        return "smtp"
    return None


class InkorgMailer:
    """Skickar från en kopplad inkorg. Kastar vid fel, som de andra sändarna:
    anroparen sätter 'sent' först efter ett lyckat anrop."""

    levererar = True

    def __init__(self, *, storage: Any, tenant_id: str, mailbox: dict, satt: str, tenant_slug: str = "") -> None:
        self.storage = storage
        self.tenant_id = tenant_id
        self.mailbox = mailbox
        self.satt = satt
        self.tenant_slug = tenant_slug
        self.adress = str(mailbox["address"]).strip().lower()
        #: Leverantören lägger mejlet i Skickat själv; SMTP gör det inte.
        self.sparar_i_skickat = satt in ("google", "microsoft")

    async def send(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        html: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
        reply_to: str | None = None,
        headers: dict[str, str] | None = None,
        bilagor: list[Bilaga] | None = None,
        **_: Any,
    ) -> str | None:
        adress = (to or "").strip()
        if not adress or "@" not in adress:
            raise ValueError(f"Ogiltig mottagaradress: {to!r} — inget skickat.")
        if from_email and from_email.strip().lower() != self.adress:
            # Avsändarvalet och sändaren ska peka på samma inkorg. Gör de inte
            # det har något ändrats mellan valet och utskicket: hellre ett
            # tillfälligt fel än ett mejl från en annan adress än den valda.
            raise RuntimeError("Avsändaren är inte inkorgens adress — inget skickat.")
        svar_till = reply_to if reply_to and reply_to.strip().lower() != self.adress else None
        vagra_radbrytning(to=adress, subject=subject, from_name=from_name, reply_to=svar_till, headers=headers)
        rubriker = dict(headers or {})
        meddelande_id = make_msgid(domain=self.adress.rsplit("@", 1)[1])
        rubriker.setdefault("Message-ID", meddelande_id)
        meddelande = bygg_meddelande(
            to=adress, subject=subject, body=body, html=html, fran=self.adress, namn=from_name,
            reply_to=svar_till, headers=rubriker, bilagor=bilagor,
        )
        if self.satt == "google":
            return await self._gmail(meddelande.as_bytes())
        if self.satt == "microsoft":
            await self._graph(meddelande.as_bytes())
            return rubriker["Message-ID"]
        await self._smtp(meddelande)
        return rubriker["Message-ID"]

    async def _token(self) -> str:
        try:
            return await inkorg_oauth.atkomst(self.mailbox, "skicka", storage=self.storage, tenant_id=self.tenant_id)
        except inkorg_oauth.AvvisadNyckel as fel:
            # Kunden behöver koppla om inkorgen. Inte ett avvisat mejl: när
            # kopplingen är gjord går samma mejl att skicka.
            raise SandningAvvisad(
                f"Inloggningen för {self.adress} gäller inte längre: koppla om inkorgen ({fel}).", status_code=401
            ) from fel

    async def _gmail(self, ra: bytes) -> str | None:
        token = await self._token()
        async with inkorg_oauth._klient() as klient:
            svar = await klient.post(
                GMAIL_SKICKA, headers={"Authorization": f"Bearer {token}"},
                json={"raw": base64.urlsafe_b64encode(ra).decode("ascii")},
            )
        if svar.status_code >= 400:
            raise SandningAvvisad(f"Gmail svarade {svar.status_code} {inkorg_oauth._felkod(svar)}", status_code=svar.status_code)
        varde = svar.json() if svar.content else {}
        logger.info("Utskick från inkorgen %s genom Gmail.", self.adress)
        return str(varde.get("id") or "") or None

    async def _graph(self, ra: bytes) -> None:
        token = await self._token()
        async with inkorg_oauth._klient() as klient:
            svar = await klient.post(
                GRAPH_SKICKA,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "text/plain"},
                content=base64.b64encode(ra),
            )
        if svar.status_code >= 400:
            raise SandningAvvisad(f"Microsoft svarade {svar.status_code} {inkorg_oauth._felkod(svar)}", status_code=svar.status_code)
        logger.info("Utskick från inkorgen %s genom Microsoft Graph.", self.adress)

    async def _smtp(self, meddelande) -> None:
        from ..email_pipeline.poller import host_for_mailbox, losenord_for

        vard = smtp_vard(host_for_mailbox(self.mailbox))
        losen = losenord_for(self.mailbox, self.tenant_slug)
        if not vard or not losen:
            raise RuntimeError(f"Inkorgen {self.adress} saknar SMTP-värd eller lösenord — inget skickat.")

        def blockerande() -> None:
            with smtplib.SMTP(vard[0], vard[1], timeout=SMTP_TIDSTAK_SEKUNDER) as server:
                server.starttls()
                server.login(self.adress, losen)
                server.send_message(meddelande)

        try:
            await asyncio.wait_for(asyncio.to_thread(blockerande), timeout=SMTP_TIDSTAK_SEKUNDER + 5)
        except smtplib.SMTPAuthenticationError as fel:
            raise SandningAvvisad(f"{vard[0]} nekade inloggningen ({fel.smtp_code}).", status_code=401) from fel
        except OSError as fel:
            if getattr(fel, "errno", None) in (101, 110, 111):
                raise BlockeradSmtpPort(
                    f"Plattformen blockerar utgående SMTP till {vard[0]}:{vard[1]}. Stäng av INKORG_SMTP_SANDNING."
                ) from fel
            raise
        logger.info("Utskick från inkorgen %s över SMTP.", self.adress)


async def sandare_for(storage: Any, tenant_id: str, inkorg_id: str | None, standard: Any) -> Any:
    """Sändaren för ett utskick: inkorgens när avsändarvalet pekar på en inkorg
    (`Val.inkorg_id`), annars `standard`.

    Står inkorgen inte längre att skicka från (urkopplad, inloggningen
    avslagen) kastas RuntimeError: utskicket prövas igen och väljer då om,
    i stället för att gå genom Resend från en adress Resend aldrig får skicka
    från."""
    if not inkorg_id or not getattr(standard, "levererar", False):
        # Testernas och torrkörningens sändare skickar ingenting: de behåller sin väg.
        return standard
    mailbox = next((m for m in await storage.list_mailboxes(tenant_id) if str(m.get("id")) == str(inkorg_id)), None)
    tenant = await storage.get_tenant(tenant_id) or {}
    slug = str(tenant.get("slug") or "")
    satt = sandsatt(mailbox, slug) if mailbox else None
    if not satt:
        raise RuntimeError("Inkorgen som valts som avsändare går inte att skicka från just nu.")
    return InkorgMailer(storage=storage, tenant_id=tenant_id, mailbox=mailbox, satt=satt, tenant_slug=slug)
