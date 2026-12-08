"""Den faktiska sändvägen — den ENDA plats i kodbasen som får sätta ett
send_queue-item till 'sent' (INV-SEC-004: modellen kan bara köa).

Tre providers, i fallande allvar:

  * `SmtpMailer` — riktig sändning, väljs BARA när SMTP_HOST + SMTP_USER +
    SMTP_PASSWORD alla är satta. ETT konto för hela plattformen i v1;
    per-tenant-avsändare ("utskick från kundens egen domän", Del F) kräver
    credentials som inte är modellerade än — samma lucka som fanns för IMAP
    innan IMAP_PASSWORD_<SLUG> etablerades (TENANTS.md).
  * `DryRunMailer` — skriver mejlet till fil. Vinner ÖVER SmtpMailer om båda
    råkar vara konfigurerade: den som satt SNAJP_OUTBOX_DIR håller på att
    verifiera något lokalt, och det värsta utfallet av den kollisionen ska
    vara en .eml-fil för mycket, aldrig ett riktigt mejl för mycket.
  * `LoggingSendProvider` — default. Loggar avsikten, skickar inget, och
    tjänsten degraderar gracefully utan konfiguration (samma mönster som
    MemoryStorage/simuleringsläge).

`levererar`-attributet är kontraktet mot anroparna: bara en provider med
`levererar = True` når internet, och det är det attributet — inte typen —
som t.ex. supportens godkännandeväg läser för att veta om "skickat" är sant.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import smtplib
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from typing import Protocol

from ..config import Settings, get_settings

logger = logging.getLogger("snajp-support.send-provider")

#: Tak för en hel SMTP-session. Skickningen körs i schemaläggarloopen och i
#: godkännande-requests; en server som inte svarat på tjugo sekunder kommer
#: inte att svara på trettio, och anroparen ska få veta det medan den
#: fortfarande kan agera på det.
SMTP_TIDSTAK_SEKUNDER = 20.0


@dataclass(frozen=True)
class Bilaga:
    """En fil som följer med mejlet (planen 2026-12-04, del E steg 1).

    Första användningen är kalenderfilen (ICS) i ett mötes bekräftelse:
    `mimetyp` "text/calendar" och `metod` "REQUEST" eller "CANCEL", som
    hamnar som parameter på delens Content-Type så att Outlook och Google
    Kalender visar den som en inbjudan och inte som en okänd fil."""

    filnamn: str
    innehall: bytes
    mimetyp: str = "application/octet-stream"
    metod: str | None = None

    def huvudtyp(self) -> tuple[str, str]:
        huvud, _, under = self.mimetyp.partition("/")
        return huvud or "application", under or "octet-stream"


class SendProvider(Protocol):
    #: True bara för providers som faktiskt når internet.
    levererar: bool

    async def send(self, *, to: str, subject: str, body: str, html: str | None = None, from_email: str | None = None, from_name: str | None = None, reply_to: str | None = None, tags: list[dict[str, str]] | None = None, headers: dict[str, str] | None = None, bilagor: list[Bilaga] | None = None) -> str | None: ...


#: Koden i en avregistreringslänk (utskicksfot.ny_token, eller en äldre kod på
#: 32 hexdecimaler). Samma form som `avregistrera_via_token` slår upp.
_AVREGISTRERINGSKOD = re.compile(r"[a-z2-7]{16}|[0-9a-f]{32}")


def avregistreringshuvuden(bas_url: str | None, kod: str | None) -> dict[str, str]:
    """`List-Unsubscribe` och `List-Unsubscribe-Post` (RFC 8058) för ett
    utskick till ett lead, byggda ur den publika adressen (`publik_bas_url`)
    och koden för just den mottagaren. Mejlprogrammets egen "Avregistrera"
    skickar då POST till `/api/avregistrera/<kod>`
    (app/api/avregistrera/[kod]/route.ts), som avregistrerar utan bekräftelse.

    Bara sändvägen till leadet (scheduler._behandla_post) anropar den.
    Sändarna läser aldrig mejlets text (granskningen 2026-12-06, M1): förut
    byggdes huvudet ur fotens länk i texten, och provmejlet och kopian av
    leadets svar, som går till KUNDEN men bär leadets fot, fick då ett
    "Avregistrera" som avregistrerade leadet.

    Inga huvuden utan https (RFC 8058 kräver det) eller utan en giltig kod."""
    from urllib.parse import urlsplit

    delar = urlsplit(str(bas_url or "").strip())
    if delar.scheme != "https" or not delar.netloc or not _AVREGISTRERINGSKOD.fullmatch(str(kod or "")):
        return {}
    return {
        "List-Unsubscribe": f"<https://{delar.netloc}/api/avregistrera/{kod}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


class LoggingSendProvider:
    """Default. Skickar inget riktigt mail — loggar och returnerar."""

    levererar = False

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
    ) -> None:
        logger.info(
            "SIMULERAT UTSKICK till %s från %s: %r (%d tecken, %d bilagor)",
            to, from_email or "(sändarens standard)", subject, len(body), len(bilagor or []),
        )


#: Tecken som avslutar en rubrikrad, eller som en mejlserver kan läsa så.
_RADBRYTANDE = frozenset("\r\n\x00\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")


#: Tecken som aldrig står i ett avsändarnamn: de bryter adressens form
#: (`<>"`, `\\`) och kan få mottagarens klient att visa en annan adress.
_NAMNETS_FORBJUDNA = frozenset('<>"\\')


def tvatta_avsandarnamn(namn: str | None) -> str | None:
    """Avsändarnamnet utan `<>"\\` och styr- och formattecken (Unicode Cc och
    Cf, bland dem riktningsväxlare som vänder texten), med blanktecken
    hopvikta. Resend-vägen satte förut ihop `namn <adress>` ordagrant: ett namn
    som `Vd <vd@banken.test>` gav en From med två adresser (granskningen av P2
    2026-12-05, läst men inte provad). None står kvar som None."""
    if namn is None:
        return None
    import unicodedata

    ren = "".join(
        " " if unicodedata.category(t) in ("Cc", "Cf") and t.isspace() else t
        for t in str(namn)
        if t not in _NAMNETS_FORBJUDNA and not (unicodedata.category(t) in ("Cc", "Cf") and not t.isspace())
    )
    return " ".join(ren.split())


def _fran_med_namn(namn: str | None, adress: str) -> str:
    """From för Resend: namnet inom citattecken, så att ett komma eller en
    punkt i namnet aldrig läses som en adresslista."""
    ren = tvatta_avsandarnamn(namn)
    return f'"{ren}" <{adress}>' if ren else adress


def vagra_radbrytning(
    *, to: str | None = None, subject: str | None = None, from_email: str | None = None,
    from_name: str | None = None, reply_to: str | None = None, headers: dict[str, str] | None = None,
) -> None:
    """Kastar ValueError när en rubrik bär en radbrytning. Varje sändare prövar
    det före nätet (granskningen av P2 2026-12-05, fynd 6): en radbrytning i
    ämnet eller ett namn kan bära in en egen rubrik ("Bcc: ..."), och Resend
    får rubrikerna som JSON utan egen prövning. ValueError som sändarnas
    adresskontroll, så att utskicket räknas som avvisat och inte prövas om
    (scheduler._ar_avvisat). Värdet står inte i felet."""
    falt = [("To", to), ("Subject", subject), ("From", from_email), ("From-namn", from_name), ("Reply-To", reply_to)]
    for namn, varde in (headers or {}).items():
        falt += [("med ett rubriknamn som", namn), (str(namn)[:40], varde)]
    for namn, varde in falt:
        if varde is not None and any(t in _RADBRYTANDE for t in str(varde)):
            raise ValueError(f"Rubriken {namn} bär en radbrytning — inget skickat.")


def bygg_meddelande(
    *,
    to: str,
    subject: str,
    body: str,
    fran: str,
    namn: str | None = None,
    html: str | None = None,
    reply_to: str | None = None,
    headers: dict[str, str] | None = None,
    bilagor: list[Bilaga] | None = None,
) -> EmailMessage:
    """Hela mejlet som MIME, så som SMTP-sändaren och inkorgssändaren
    (app/leads/inkorg_sandning.py) skickar det: textdelen, HTML-delen med
    signaturen och bilagorna. Rubrikerna prövas av anroparen
    (`vagra_radbrytning`) innan något byggs."""
    meddelande = EmailMessage()
    meddelande["Subject"] = subject
    # Kundens avsändare när anroparen lämnar en (leadsutskicken gör det
    # alltid, app/leads/avsandare.py), annars plattformens för Snajps egna
    # mejl (notiser, kontomejl).
    ren = tvatta_avsandarnamn(namn)
    meddelande["From"] = formataddr((ren, fran)) if ren else fran
    meddelande["To"] = to
    if reply_to:
        meddelande["Reply-To"] = reply_to
    # Trådningsheadrar (In-Reply-To/References) från supportsvar — satta
    # före set_content så de följer med i själva meddelandet.
    for rubrik, varde in (headers or {}).items():
        meddelande[rubrik] = varde
    meddelande.set_content(body)
    if html:
        # multipart/alternative: textdelen är den granskade texten, HTML-
        # delen samma text renderad med signaturens logotyp (signatur.py).
        meddelande.add_alternative(html, subtype="html")
    for bilaga in bilagor or ():
        # add_attachment gör meddelandet till multipart/mixed med text-
        # (och HTML-)delen först. Kalenderfilens metod följer med som
        # parameter på Content-Type.
        huvud, under = bilaga.huvudtyp()
        parametrar = {"method": bilaga.metod} if bilaga.metod else {}
        meddelande.add_attachment(
            bilaga.innehall, maintype=huvud, subtype=under, filename=bilaga.filnamn, params=parametrar
        )
    return meddelande


class SmtpMailer:
    """Riktig sändning över SMTP. Kastar vid fel — med flit.

    Anroparna markerar 'sent' EFTER ett lyckat anrop, och ett undantag härifrån
    är vad som håller den ordningen ärlig: ett mejl som inte gick fram får
    aldrig bli en 'sent'-rad. Schemaläggaren fångar per post (process_all_due)
    så posten blir kvar som 'queued' och prövas igen; godkännandevägen
    översätter till 502 så människan ser att inget skickades.

    Samma trådmönster som prioriterat_mejl.py och av samma skäl: smtplib är
    blockerande, och rakt på event-loopen stannar hela tjänsten så länge
    SMTP-servern funderar.
    """

    levererar = True

    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        password: str,
        avsandare: str,
        avsandarnamn: str = "",
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.avsandare = avsandare
        self.avsandarnamn = avsandarnamn

    def _blockerande(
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
    ) -> None:
        meddelande = bygg_meddelande(
            to=to, subject=subject, body=body, html=html,
            fran=from_email or self.avsandare,
            namn=from_name if from_name is not None else self.avsandarnamn,
            reply_to=reply_to, headers=headers, bilagor=bilagor,
        )

        # 465 är implicit TLS från första byte (SMTPS); allt annat är klartext
        # som uppgraderas med STARTTLS. Att alltid köra starttls() mot 465
        # hänger sig i stället för att fela — servern väntar på TLS-handskakning
        # medan klienten väntar på ett SMTP-hälsningsmeddelande.
        if self.port == 465:
            server_klass, behov_starttls = smtplib.SMTP_SSL, False
        else:
            server_klass, behov_starttls = smtplib.SMTP, True

        with server_klass(self.host, self.port, timeout=SMTP_TIDSTAK_SEKUNDER) as server:
            if behov_starttls:
                server.starttls()
            server.login(self.user, self.password)
            server.send_message(meddelande)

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
    ) -> None:
        adress = (to or "").strip()
        if not adress or "@" not in adress:
            # Hellre ett tydligt fel än ett SMTP-avvisande tre lager ned:
            # scheduler.py skickar "okänd" som fallback-adress när tråden
            # saknar prospect_email, och det värdet ska stoppas HÄR — synligt
            # — inte bli ett kryptiskt 501 från servern.
            raise ValueError(f"Ogiltig mottagaradress: {to!r} — inget skickat.")
        vagra_radbrytning(
            to=adress, subject=subject, from_email=from_email, from_name=from_name, reply_to=reply_to, headers=headers
        )
        try:
            await asyncio.wait_for(
                asyncio.to_thread(
                    self._blockerande,
                    to=adress,
                    subject=subject,
                    body=body,
                    html=html,
                    from_email=from_email,
                    from_name=from_name,
                    reply_to=reply_to,
                    headers=headers,
                    bilagor=bilagor,
                ),
                timeout=SMTP_TIDSTAK_SEKUNDER + 5,
            )
        except OSError as fel:
            # Hostingplattformen blockerar porten — inte ett fel i uppgifterna.
            # Render gjorde det 2026-07-30 och Railway gör det på Free/Trial/
            # Hobby. Utan den här grenen läser man "Network is unreachable" som
            # ett nätverksstrul och felsöker lösenordet i timmar. Errno 101/111/
            # 110 = unreachable/refused/timeout, de tre formerna blockeringen tar.
            if getattr(fel, "errno", None) in (101, 110, 111):
                raise BlockeradSmtpPort(
                    f"Plattformen blockerar utgående SMTP till {self.host}:{self.port} "
                    f"({fel}). Railway släpper bara igenom SMTP på Pro och uppåt, "
                    f"och Render inte alls på gratisplanen. Sätt RESEND_API_KEY och "
                    f"skicka över HTTPS i stället — se DEPLOY.md."
                ) from fel
            raise
        logger.info("SMTP-UTSKICK till %s: %r (%d tecken)", adress, subject, len(body))


class DryRunMailer:
    """Skriver HELA mejlet till en fil i stället för att skicka det.

    Skillnaden mot `LoggingSendProvider` är att den här bevarar brödtexten.
    Loggraden säger att ett utskick skedde; filen säger VAD som stod i det —
    och det är det senare som går att granska. En sidfot som tappat
    organisationsnumret syns inte i "SIMULERAT UTSKICK till x (412 tecken)".

    Det här är default vid all lokal verifiering. Riktig SMTP kopplas in först
    när en människa uttryckligen sagt till, och `get_send_provider` returnerar
    aldrig något som når internet utan att en miljövariabel satts.
    """

    levererar = False

    def __init__(self, outbox: str | Path) -> None:
        self.outbox = Path(outbox)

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
    ) -> None:
        vagra_radbrytning(
            to=to, subject=subject, from_email=from_email, from_name=from_name, reply_to=reply_to, headers=headers
        )
        self.outbox.mkdir(parents=True, exist_ok=True)
        nu = datetime.now(timezone.utc)
        filnamn = f"{nu:%Y%m%dT%H%M%S%f}-{_filnamnssaker(to)}.eml"
        sokvag = self.outbox / filnamn

        # Headers + body, i den form ett riktigt mejl har. Att skriva bara
        # brödtexten hade gjort filen oanvändbar för att granska adressering
        # och ämnesrad, vilket är två av de tre sakerna som går fel.
        sokvag.write_text(
            "\n".join(
                [
                    f"Date: {nu:%a, %d %b %Y %H:%M:%S +0000}",
                    # Avsändaren och svarsadressen så som de hade gått ut:
                    # det är dem ett kundutskick granskas på (P2). Utan
                    # lämnad avsändare säger filen det rakt ut.
                    "From: " + (
                        (formataddr((tvatta_avsandarnamn(from_name), from_email)) if tvatta_avsandarnamn(from_name) else from_email)
                        if from_email else "(ingen avsändare lämnad)"
                    ),
                    f"To: {to}",
                    *([f"Reply-To: {reply_to}"] if reply_to else []),
                    f"Subject: {subject}",
                    # Trådningen (In-Reply-To/References) granskas här som allt annat.
                    *(f"{namn}: {varde}" for namn, varde in (headers or {}).items()),
                    "X-Snajp-Provider: DryRunMailer (INGET SKICKAT)",
                    "",
                    body,
                ]
                # HTML-delen bevaras av samma skäl som brödtexten: en logga
                # som pekar på fel URL syns bara i det som faktiskt renderas.
                + (["", "--- HTML-DEL (multipart/alternative) ---", html] if html else [])
                # Bilagorna i klartext när de är text (kalenderfilen), annars
                # bara namn och storlek: filen ska gå att läsa, inte öppna.
                + [
                    rad
                    for bilaga in bilagor or ()
                    for rad in (
                        "",
                        f"--- BILAGA {bilaga.filnamn} ({bilaga.mimetyp}"
                        + (f"; method={bilaga.metod}" if bilaga.metod else "")
                        + f", {len(bilaga.innehall)} byte) ---",
                        bilaga.innehall.decode("utf-8", errors="replace")
                        if bilaga.mimetyp.startswith("text/") else "(binär fil)",
                    )
                ]
            ),
            encoding="utf-8",
        )
        logger.info("TORRKÖRNING: mejlet till %s skrevs till %s", to, sokvag)


def _filnamnssaker(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)[:80] or "okand"


class SandningAvvisad(RuntimeError):
    """Mejltjänsten svarade med en felkod. `status_code` låter sändvägen
    skilja ett mejl tjänsten aldrig tar emot (400, 422: ogiltig adress eller
    avvisat innehåll) från ett tillfälligt fel (5xx, 429, nyckel eller domän
    som vi rättar). RuntimeError som förut, så att äldre anropare som fångar
    den fortsätter att göra det."""

    def __init__(self, meddelande: str, *, status_code: int) -> None:
        super().__init__(meddelande)
        self.status_code = status_code


class BlockeradSmtpPort(OSError):
    """Porten är stängd av hostingplattformen, inte av mottagaren.

    Egen typ för att felet ska gå att skilja från ett riktigt SMTP-fel i
    loggen och i felmeddelandet — åtgärden är en annan (byt kanal, inte
    byt lösenord)."""


class ResendMailer:
    """Utskick över Resends HTTPS-API i stället för SMTP.

    Finns för att hostingplattformarna blockerar SMTP-portarna på sina
    billiga planer (se config.email_provider). HTTPS berörs inte, och
    Resend signerar dessutom med DKIM för den verifierade domänen — vilket
    ger bättre leveransbarhet än både Gmail och en delad SMTP-brevlåda.

    Kastar vid fel, av exakt samma skäl som SmtpMailer: anroparen sätter
    'sent' EFTER ett lyckat anrop, och den ordningen håller bara om ett
    misslyckande når fram.
    """

    levererar = True

    #: Resends endpoint. Konstant för att testerna ska kunna peka om den.
    ENDPOINT = "https://api.resend.com/emails"

    def __init__(self, *, api_key: str, avsandare: str, avsandarnamn: str = "") -> None:
        self.api_key = api_key
        self.avsandare = avsandare
        self.avsandarnamn = avsandarnamn

    def _from(self) -> str:
        return _fran_med_namn(self.avsandarnamn, self.avsandare)

    async def send(self, *, to: str, subject: str, body: str, html: str | None = None, from_email: str | None = None, from_name: str | None = None, reply_to: str | None = None, tags: list[dict[str, str]] | None = None, headers: dict[str, str] | None = None, idempotensnyckel: str | None = None, bilagor: list[Bilaga] | None = None) -> str | None:
        adress = (to or "").strip()
        if not adress or "@" not in adress:
            raise ValueError(f"Ogiltig mottagaradress: {to!r} — inget skickat.")
        vagra_radbrytning(
            to=adress, subject=subject, from_email=from_email, from_name=from_name, reply_to=reply_to, headers=headers
        )

        import hashlib
        import json

        import httpx
        actual_from = from_email or self.avsandare
        display = from_name if from_name is not None else self.avsandarnamn
        payload = {"from": _fran_med_namn(display, actual_from), "to": [adress], "subject": subject, "text": body}
        if html:
            # text + html tillsammans ger multipart/alternative hos Resend —
            # textdelen förblir den granskade texten, HTML-delen bär logotypen.
            payload["html"] = html
        if reply_to: payload["reply_to"] = reply_to
        if tags: payload["tags"] = tags
        # Resend tar egna headrar rakt av — trådningen (In-Reply-To/References)
        # går samma väg som i SMTP-fallet.
        if headers: payload["headers"] = headers
        if bilagor:
            # Resends bilagor: innehållet base64-kodat, och typen uttryckligen
            # så att kalenderfilen bär sin metod (text/calendar; method=REQUEST).
            payload["attachments"] = [
                {
                    "filename": b.filnamn,
                    "content": base64.b64encode(b.innehall).decode("ascii"),
                    "content_type": b.mimetyp + (f"; method={b.metod}" if b.metod else ""),
                }
                for b in bilagor
            ]
        anropshuvud = {"Authorization": f"Bearer {self.api_key}"}
        if idempotensnyckel:
            # Anroparen sätter 'sent' EFTER ett lyckat anrop. Bryts processen
            # däremellan skickar nästa varv samma rad igen (Fas 0-fyndet K5,
            # 2026-11-09). Med nyckeln svarar Resend med det första
            # utskickets svar i stället för att skicka en gång till (24 h).
            #
            # Innehållets hash ingår med flit: samma nyckel med ANNAT
            # innehåll ger 409 hos Resend, och ett utkast som rättats efter
            # ett misslyckat försök hade då fastnat i ett dygn. Samma
            # utskick ger samma nyckel; ett ändrat utskick är ett nytt.
            avtryck = hashlib.sha256(
                json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()[:24]
            anropshuvud["Idempotency-Key"] = f"{idempotensnyckel[:200]}-{avtryck}"
        async with httpx.AsyncClient(timeout=SMTP_TIDSTAK_SEKUNDER) as klient:
            svar = await klient.post(self.ENDPOINT, headers=anropshuvud, json=payload)
        if svar.status_code >= 400:
            # Kroppen bär Resends egen förklaring (overifierad domän, ogiltig
            # nyckel, kvot slut) och är det som gör felet åtgärdbart. Klipps
            # för att inte fylla en logg med HTML vid ett gateway-fel.
            raise SandningAvvisad(
                f"Resend avvisade sändningen ({svar.status_code}): {svar.text[:300]}",
                status_code=svar.status_code,
            )
        data = svar.json() if hasattr(svar, "json") else {}
        logger.info("RESEND-UTSKICK till %s: %r (%d tecken)", adress, subject, len(body))
        return data.get("id")


def get_send_provider(settings: Settings | None = None) -> SendProvider:
    """Väljer provider. Ordningen är en säkerhetsordning, inte en smaksak.

    1. `SNAJP_OUTBOX_DIR` (torrkörning) vinner över ALLT, även en komplett
       SMTP-konfiguration. Den sätts i `.env.local` för lokal verifiering, och
       om båda råkar vara satta ska felet vara en .eml-fil för mycket — aldrig
       ett riktigt mejl för mycket. Kollisionen loggas så den syns.
    2. `RESEND_API_KEY` ger `ResendMailer` (HTTPS) och går FÖRE SMTP. Ordningen
       är avsiktlig: den som satt en Resend-nyckel har gjort det för att SMTP
       inte fungerar på plattformen, och då ska en kvarglömd SMTP-konfiguration
       inte vinna och skicka oss tillbaka i väggen. `EMAIL_PROVIDER=smtp`
       tvingar ändå SMTP-vägen, för den som vill mäta just den.
    3. Komplett SMTP-konfiguration (host + user + password) ger `SmtpMailer`.
       Fungerar bara där plattformen släpper igenom portarna — Railway kräver
       Pro, se config.email_provider.
    4. Allt annat ger `LoggingSendProvider`, som skickar ingenting. En HALVSATT
       SMTP-konfiguration hamnar också här, med en varning: den som satt en av
       tre variabler tror sig ha en sändväg och har det inte, och /health-radens
       "Ingen riktig sändväg" är då ledtråden.

    `settings`-parametern finns för testerna; anropsplatserna i drift skickar
    inget och får den cachade konfigurationen.
    """
    settings = settings or get_settings()

    outbox = os.environ.get("SNAJP_OUTBOX_DIR", "").strip()
    if outbox:
        if settings.smtp_host:
            logger.warning(
                "SNAJP_OUTBOX_DIR och SMTP_HOST är BÅDA satta — torrkörningen "
                "vinner och ingenting skickas. Ta bort SNAJP_OUTBOX_DIR när "
                "riktig sändning är avsikten."
            )
        return DryRunMailer(outbox)

    kanal = (settings.email_provider or "").strip().lower()
    resend_nyckel = (settings.resend_api_key or "").strip()
    if resend_nyckel and kanal != "smtp":
        return ResendMailer(
            api_key=resend_nyckel,
            avsandare=(settings.smtp_from or "").strip() or (settings.smtp_user or "").strip(),
            avsandarnamn=(settings.smtp_from_name or "").strip(),
        )
    if kanal == "resend" and not resend_nyckel:
        logger.warning(
            "EMAIL_PROVIDER=resend men RESEND_API_KEY saknas — ingenting skickas."
        )
        return LoggingSendProvider()

    host = (settings.smtp_host or "").strip()
    user = (settings.smtp_user or "").strip()
    losenord = (settings.smtp_password or "").strip()
    if host and user and losenord:
        return SmtpMailer(
            host=host,
            port=settings.smtp_port,
            user=user,
            password=losenord,
            avsandare=(settings.smtp_from or "").strip() or user,
            avsandarnamn=(settings.smtp_from_name or "").strip(),
        )
    if host or user or losenord:
        logger.warning(
            "SMTP-konfigurationen är halvsatt (host=%s, user=%s, lösenord=%s) — "
            "faller tillbaka på LoggingSendProvider, ingenting skickas.",
            "satt" if host else "saknas",
            "satt" if user else "saknas",
            "satt" if losenord else "saknas",
        )
    return LoggingSendProvider()
