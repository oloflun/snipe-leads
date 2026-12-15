r"""IMAP-connector — täcker både Gmail och Microsoft 365/Outlook.

- Gmail:   IMAP_HOST=imap.gmail.com, IMAP_USER=<adress>, IMAP_PASSWORD=<app-lösenord>
- Outlook: IMAP_HOST=outlook.office365.com, samma mönster.

Hämtar allt som kommit efter det senast hämtade mejlets UID, läst eller inte
(Anton 2026-11-23, migration 150). Den gamla sökningen på olästa (UNSEEN)
tappade varje mejl som en människa hann öppna i brevlådan före synken. Ett
mejl som redan var läst på servern bär `last_i_brevladan` (kvalificeras som
vanligt, skickas aldrig av sig självt), och ett som redan var besvarat bär
`besvarat_i_brevladan` (inget utkast). Hämtningen sker med BODY.PEEK (utan att
röra \Seen) och extraherar text + bildbilagor (som data-URLs).
Läst-markeringen görs av anroparen via mark_seen() EFTER lyckad ingest.
imaplib är synkron — körs i trådpool så event-loopen aldrig blockeras.
Alla fel fångas och returneras som tom lista + felmeddelande; pipelinen kraschar
aldrig på en trasig inkorg eller utgången token.
"""

import asyncio
import base64
import email
import email.header
import email.utils
import imaplib
import logging
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage

from ..models import InboundAttachment, InboundEmail
from ..studs import las_studs

logger = logging.getLogger("snajp-support.imap")

MAX_ATTACHMENT_BYTES = 4_000_000
MAX_MESSAGES_PER_SYNC = 20


def _avkoda(data: bytes, charset: str | None) -> str:
    """Bytes till text, och aldrig ett fel. Mejlets egen teckenkod med ersättning;
    en teckenkod Python inte känner (LookupError) faller tillbaka på utf-8 och
    sist latin-1, som läser varje byte. Ett mejl till svarsdomänen kan komma från
    vem som helst: en påhittad teckenkod fick förut hela hämtningen att falla
    (granskningen av P2 2026-12-05, fynd 4)."""
    try:
        return data.decode(charset or "utf-8", errors="replace")
    except (LookupError, TypeError, ValueError):
        pass
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _decode_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        delar = email.header.decode_header(value)
    except Exception:  # noqa: BLE001 — en trasig rubrik läses som den står
        return str(value)
    parts = []
    for text, charset in delar:
        if isinstance(text, bytes):
            parts.append(_avkoda(text, charset))
        else:
            parts.append(text)
    return "".join(parts)


#: Headers som bara automatiska utskick sätter (RFC 3834, RFC 2369, de facto
#: Precedence). Ett mejl med någon av dem skickades av en maskin till en lista.
_LISTHEADERS = ("List-Unsubscribe", "List-Id", "List-Post", "X-Auto-Response-Suppress")


def ar_automatutskick(message: email.message.Message) -> bool:
    """Nyhetsbrev, notiser och autosvar enligt headers — billigast och säkrast
    möjliga signal, före varje modell. Ett mänskligt svar bär ingen av dem."""
    if any(message.get(h) for h in _LISTHEADERS):
        return True
    auto = str(message.get("Auto-Submitted") or "").strip().lower()
    if auto and auto != "no":
        return True
    return str(message.get("Precedence") or "").strip().lower() in ("bulk", "list", "junk")


#: Huvuden som bär mejlets mottagare. To och Cc är det avsändaren skrev;
#: de övriga sätter den mottagande servern och är de enda som säger vart ett
#: mejl med dold kopia eller en samlingsbrevlåda (catch-all) faktiskt gick.
_MOTTAGARHUVUDEN = ("To", "Cc", "Delivered-To", "X-Original-To", "Envelope-To", "X-Forwarded-To")


def mottagaradresser(message: email.message.Message) -> list[str]:
    """Mejlets mottagaradresser i gemener, utan dubbletter, i huvudenas
    ordning. Svarsmottagningen läser trådens kod ur dem."""
    ut: list[str] = []
    for namn in _MOTTAGARHUVUDEN:
        varden = [str(v) for v in (message.get_all(namn) or [])]
        for _, adress in email.utils.getaddresses(varden):
            adress = adress.strip().lower()
            if adress.count("@") == 1 and adress not in ut:
                ut.append(adress)
    return ut


def _extract_body_text(message: email.message.Message) -> str:
    """Mejlets text. Textdelen först; har mejlet bara en HTML-del läses texten
    ut ur den (htmltext.som_text), så att konversationen aldrig visar taggar.
    Ett mejl utan delar som ÄR text/html går samma väg (Outlook i mobilen,
    Snajp 2026-12-11), liksom en textdel som bär HTML-kod (ärendesystem)."""
    from ..htmltext import som_text

    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                payload = part.get_payload(decode=True)
                if payload:
                    return som_text(_avkoda(payload, part.get_content_charset()))
        for part in message.walk():
            if part.get_content_type() == "text/html" and not part.get_filename():
                payload = part.get_payload(decode=True)
                if payload:
                    return som_text(_avkoda(payload, part.get_content_charset()), ar_html=True)
        return ""
    payload = message.get_payload(decode=True)
    if payload:
        return som_text(
            _avkoda(payload, message.get_content_charset()),
            ar_html=message.get_content_type() == "text/html",
        )
    return ""


def _extract_attachments(message: email.message.Message) -> list[InboundAttachment]:
    attachments: list[InboundAttachment] = []
    if not message.is_multipart() and message.get_content_type() != "text/calendar":
        return attachments
    for part in message.walk():
        filename = part.get_filename()
        content_type = part.get_content_type()
        if not filename and content_type == "text/calendar":
            # Kalenderdelen i en inbjudan (planen 2026-12-04, del E steg 11):
            # Outlook skickar den som en del utan filnamn, och utan namn sparades
            # den förut inte alls. Den sparas som en bilaga, så att svarsvägen
            # kan läsa prospektets tid ur den (leads/kalenderinbjudan.py).
            filename = "inbjudan.ics"
        if not filename:
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        is_image = content_type.startswith("image/")
        data_url = None
        if len(payload) <= MAX_ATTACHMENT_BYTES:
            data_url = f"data:{content_type};base64,{base64.b64encode(payload).decode()}"
        attachments.append(
            InboundAttachment(
                filename=_decode_header(filename),
                content_type=content_type,
                data_url=data_url,
                is_image=is_image,
                size_bytes=len(payload),
            )
        )
    return attachments


def _refresh_access_token(client_id: str, client_secret: str, refresh_token: str, token_url: str) -> str:
    """Hämta en kortlivad access-token utan att logga hemligheter."""
    data = urllib.parse.urlencode({
        "client_id": client_id, "client_secret": client_secret,
        "refresh_token": refresh_token, "grant_type": "refresh_token",
    }).encode()
    request = urllib.request.Request(token_url, data=data, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        import json
        payload = json.loads(response.read().decode())
    token = str(payload.get("access_token") or "")
    if not token:
        raise RuntimeError("OAuth-leverantören returnerade ingen access_token.")
    return token


def _xoauth2_bytes(user: str, access_token: str) -> bytes:
    return f"user={user}\x01auth=Bearer {access_token}\x01\x01".encode()


#: Märket före en åtkomstnyckel i lösenordets plats (app/email_pipeline/
#: inkorg_oauth.py): en inkorg kopplad med inloggningen hos Google eller
#: Microsoft loggar in med XOAUTH2 i stället för ett app-lösenord. Ett NUL-tecken
#: står aldrig i ett riktigt lösenord, så märket kan inte förväxlas med ett.
XOAUTH2_MARKE = "\x00xoauth2\x00"


def xoauth2_losen(access_token: str) -> str:
    """Åtkomstnyckeln i lösenordets plats: varje funktion här tar den."""
    return XOAUTH2_MARKE + access_token


def _inloggning(client: imaplib.IMAP4_SSL, user: str, password: str) -> None:
    """LOGIN med app-lösenordet, eller XOAUTH2 med en åtkomstnyckel."""
    if password.startswith(XOAUTH2_MARKE):
        token = password[len(XOAUTH2_MARKE):]
        client.authenticate("XOAUTH2", lambda _: _xoauth2_bytes(user, token))
    else:
        client.login(user, password)


def _logga_in(client: imaplib.IMAP4_SSL, user: str, password: str, *,
              oauth_client_id: str = "", oauth_client_secret: str = "",
              oauth_refresh_token: str = "",
              oauth_token_url: str = "https://oauth2.googleapis.com/token") -> None:
    if oauth_client_id and oauth_client_secret and oauth_refresh_token:
        access_token = _refresh_access_token(
            oauth_client_id, oauth_client_secret, oauth_refresh_token, oauth_token_url
        )
        client.authenticate("XOAUTH2", lambda _: _xoauth2_bytes(user, access_token))
    else:
        _inloggning(client, user, password)


#: IMAP:s datumform kräver engelska månadsnamn, oberoende av systemets språk.
_MANADER = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_FLAGGOR = re.compile(rb"FLAGS \(([^)]*)\)")


def _imapdatum(dag: date) -> str:
    """dd-Mon-yyyy med engelska månadsnamn, oberoende av processens locale."""
    return f"{dag.day:02d}-{_MANADER[dag.month - 1]}-{dag.year}"


def _svarskod(client, kod: str) -> int | None:
    """UIDVALIDITY eller UIDNEXT ur svaret på select. None när servern inte
    gav koden eller svaret inte går att läsa: hämtningen klarar sig utan."""
    try:
        _, varden = client.response(kod)
        return int(varden[-1])
    except Exception:  # noqa: BLE001
        return None


def _flaggor(msg_data: list) -> set[bytes]:
    """Mejlets flaggor ur fetch-svaret, i gemener (\\seen, \\answered …). De
    står före eller efter kroppen beroende på server, så varje del som inte
    är själva kroppen läses."""
    flaggor: set[bytes] = set()
    for del_ in (d[0] if isinstance(d, tuple) else d for d in msg_data):
        if not isinstance(del_, bytes):
            continue
        traff = _FLAGGOR.search(del_)
        if traff:
            flaggor.update(traff.group(1).lower().split())
    return flaggor


def _fetch_sync(
    host: str, user: str, password: str, folder: str, *,
    efter_uid: int | None = None, uidvalidity: int | None = None,
    tillbakablick_dagar: int = 0, tillstand: dict | None = None,
    oauth_client_id: str = "", oauth_client_secret: str = "",
    oauth_refresh_token: str = "",
    oauth_token_url: str = "https://oauth2.googleapis.com/token",
) -> list[InboundEmail]:
    # UID + BODY.PEEK[], inte sekvensnummer + RFC822, och ingen \Seen-flagga
    # här. PEEK rör ingenting; pollern markerar via mark_seen() när raden
    # faktiskt står i databasen. UID och inte sekvensnummer för att markeringen
    # sker i en EGEN anslutning — sekvensnummer kan glida mellan två select,
    # UID:n står stilla så länge UIDVALIDITY gör det.
    #
    # Vad som hämtas (2026-11-23):
    #   med märke   allt med högre UID än `efter_uid`, läst eller inte. Ett
    #               mejl någon öppnat i brevlådan kommer in ändå.
    #   utan märke  (första synken, eller servern har bytt UIDVALIDITY) olästa
    #               plus allt från de senaste `tillbakablick_dagar` dagarna.
    #               Redan sparade mejl faller som dubletter i ingest_email.
    # Lägst UID först och högst MAX_MESSAGES_PER_SYNC per varv: märket flyttas
    # bara förbi det som står i databasen, så inget hoppas över.
    emails: list[InboundEmail] = []
    client = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        _logga_in(
            client, user, password,
            oauth_client_id=oauth_client_id, oauth_client_secret=oauth_client_secret,
            oauth_refresh_token=oauth_refresh_token, oauth_token_url=oauth_token_url,
        )
        client.select(folder)
        giltighet = _svarskod(client, "UIDVALIDITY")
        market_galler = efter_uid is not None and (
            uidvalidity is None or giltighet is None or giltighet == uidvalidity
        )
        if market_galler:
            _, data = client.uid("search", None, "UID", f"{efter_uid + 1}:*")
        elif tillbakablick_dagar > 0:
            fran = datetime.now(timezone.utc).date() - timedelta(days=tillbakablick_dagar)
            _, data = client.uid("search", None, "OR", "UNSEEN", "SINCE", _imapdatum(fran))
        else:
            _, data = client.uid("search", None, "UNSEEN")
        traffar = sorted({int(u) for u in (data[0] or b"").split() if u.isdigit()})
        if market_galler:
            # "n:*" ger alltid mappens sista mejl, också när dess UID är lägre än n.
            traffar = [u for u in traffar if u > efter_uid]
        if tillstand is not None:
            tillstand.update(
                uidvalidity=giltighet, uidnext=_svarskod(client, "UIDNEXT"),
                market_galler=market_galler, aterstar=max(len(traffar) - MAX_MESSAGES_PER_SYNC, 0),
            )
        for uid in traffar[:MAX_MESSAGES_PER_SYNC]:
            msg_uid = str(uid).encode()
            _, msg_data = client.uid("fetch", msg_uid, "(FLAGS BODY.PEEK[])")
            if not msg_data or not msg_data[0] or not isinstance(msg_data[0], tuple):
                logger.warning("IMAP-svaret för UID %s gick inte att läsa; mejlet hoppas över.", uid)
                continue
            try:
                emails.append(_las_meddelande(msg_data, msg_uid))
            except Exception:  # noqa: BLE001 — ett oläsbart mejl får aldrig stoppa resten
                # Hoppas över och lämnas i `tillstand["olasbara"]`: svarsmottagningen
                # märker det läst och räknar det, så att nästa varv inte börjar om på
                # samma mejl. Varken avsändare eller innehåll loggas.
                logger.warning("Mejlet med UID %s gick inte att läsa; det hoppas över.", uid)
                if tillstand is not None:
                    tillstand.setdefault("olasbara", []).append(msg_uid.decode())
    finally:
        try:
            client.logout()
        except Exception:
            pass
    return emails


#: Märket i Message-ID på Snajps kopior (svarsmottagning._skicka_vidare). Samma
#: text som svarsmottagning.KOPIEMARKE; ett test låser att de är lika.
KOPIEMARKE = "snajp-kopia-"


def ar_snajp_markt(message: email.message.Message) -> bool:
    """Bär mejlet Snajps eget märke? Huvudet X-Snajp-Notis (kundnotis.NOTISHEADER),
    eller kopians Message-ID-märke i In-Reply-To eller References."""
    if message.get("X-Snajp-Notis") is not None:
        return True
    referenser = " ".join(str(v) for namn in ("In-Reply-To", "References") for v in (message.get_all(namn) or []))
    return f"<{KOPIEMARKE}" in referenser


def _las_meddelande(msg_data: list, msg_uid: bytes) -> InboundEmail:
    """Ett hämtat mejl som `InboundEmail`. Kastar när mejlet inte går att läsa."""
    message = email.message_from_bytes(msg_data[0][1])
    flaggor = _flaggor(msg_data)
    from_name, from_email = email.utils.parseaddr(message.get("From", ""))
    received = None
    if message.get("Date"):
        try:
            received = email.utils.parsedate_to_datetime(message["Date"]).isoformat()
        except Exception:
            received = None
    return InboundEmail(
        provider="imap",
        provider_message_id=message.get("Message-ID") or f"imap-{msg_uid.decode()}",
        from_email=from_email or "okand@avsandare.se",
        from_name=_decode_header(from_name) or None,
        subject=_decode_header(message.get("Subject")),
        body_text=_extract_body_text(message).strip()[:8000],
        received_at=received,
        attachments=_extract_attachments(message),
        imap_uid=msg_uid.decode(),
        automatutskick=ar_automatutskick(message),
        # Besvarat räknas också som öppnat: vissa klienter sätter
        # \Answered utan \Seen.
        last_i_brevladan=b"\\seen" in flaggor or b"\\answered" in flaggor,
        besvarat_i_brevladan=b"\\answered" in flaggor,
        till=mottagaradresser(message),
        autentisering=[" ".join(str(v).split()) for v in message.get_all("Authentication-Results") or []],
        snajp_markt=ar_snajp_markt(message),
        studs=las_studs(message),
    )


def _mark_seen_sync(
    host: str, user: str, password: str, folder: str, uids: list[str], *,
    oauth_client_id: str = "", oauth_client_secret: str = "",
    oauth_refresh_token: str = "",
    oauth_token_url: str = "https://oauth2.googleapis.com/token",
) -> None:
    client = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        _logga_in(
            client, user, password,
            oauth_client_id=oauth_client_id, oauth_client_secret=oauth_client_secret,
            oauth_refresh_token=oauth_refresh_token, oauth_token_url=oauth_token_url,
        )
        client.select(folder)
        client.uid("store", ",".join(uids), "+FLAGS", "\\Seen")
    finally:
        try:
            client.logout()
        except Exception:
            pass



def _radera_sync(host: str, user: str, password: str, folder: str, uids: list[str]) -> None:
    """Flaggar UID:na som raderade och rensar mappen. Bara för Snajps
    svarsbrevlåda (svarsmottagning.py), aldrig för kundens inkorg."""
    client = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        _inloggning(client, user, password)
        client.select(folder)
        client.uid("store", ",".join(uids), "+FLAGS", "\\Deleted")
        client.expunge()
    finally:
        try:
            client.logout()
        except Exception:
            pass


def _gallra_sync(host: str, user: str, password: str, folder: str, *, dagar: int) -> int:
    """Raderar LÄSTA mejl som kom före gränsen (`dagar` bakåt, mejlets
    ankomstdatum i brevlådan). Returnerar antalet. Ett oläst mejl har Snajp
    aldrig prövat och raderas aldrig (andra rättningsrundan av P2 2026-12-06):
    förut tog gallringen också svar som stod olästa medan mottagningen var av."""
    client = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        _inloggning(client, user, password)
        client.select(folder)
        grans = _imapdatum(date.today() - timedelta(days=dagar))
        status, data = client.uid("search", None, "SEEN", "BEFORE", grans)
        uids = [u.decode() for u in (data[0] or b"").split()] if status == "OK" and data else []
        if uids:
            client.uid("store", ",".join(uids), "+FLAGS", "\\Deleted")
            client.expunge()
        return len(uids)
    finally:
        try:
            client.logout()
        except Exception:
            pass


async def radera(host: str, user: str, password: str = "", folder: str = "INBOX", uids: list[str] | None = None) -> str | None:
    """Raderar UID:na ur svarsbrevlådan. None vid framgång, annars ett fel.
    Kastar aldrig: det som inte raderas nu gallras senare."""
    if not uids:
        return None
    try:
        await asyncio.to_thread(_radera_sync, host, user, password, folder, uids)
        return None
    except Exception as error:  # noqa: BLE001 — raderingen får aldrig fälla varvet
        logger.warning("Kunde inte radera %d mejl ur svarsbrevlådan: %s", len(uids), error)
        return f"Kunde inte radera mejlen: {error}"


async def gallra(host: str, user: str, password: str = "", folder: str = "INBOX", *, dagar: int) -> tuple[int, str | None]:
    """Gallrar svarsbrevlådan: (antal, fel). Kastar aldrig."""
    try:
        return await asyncio.to_thread(_gallra_sync, host, user, password, folder, dagar=dagar), None
    except Exception as error:  # noqa: BLE001 — gallringen får aldrig fälla varvet
        logger.warning("Kunde inte gallra svarsbrevlådan: %s", error)
        return 0, f"Kunde inte gallra brevlådan: {error}"


def _prova_sync(host: str, user: str, password: str) -> None:
    client = imaplib.IMAP4_SSL(host, timeout=15)
    try:
        _inloggning(client, user, password)
    finally:
        try:
            client.logout()
        except Exception:
            pass


#: Början på hämtningens fel när mejlservern nekade (IMAP4.error: fel lösenord,
#: utgången token). Listan över inkorgar läser den (`ar_nekad`) och säger att
#: inkorgen behöver kopplas om, i stället för "Kopplad" (bildfynd B8,
#: granskningen av P2 2026-12-05). Ett nätfel börjar annorlunda.
NEKAD = "IMAP-fel (utgången token/fel lösenord?)"


def ar_nekad(fel: str | None) -> bool:
    """Nekade mejlservern den senaste hämtningen? Läser `last_error`."""
    return bool(fel) and str(fel).startswith(NEKAD)


async def prova_inloggning(host: str, user: str, password: str) -> str | None:
    """Provar en IMAP-inloggning. None när den lyckas, annars ett KUNDVÄNLIGT fel.

    Körs när kunden kopplar sin inkorg: ett fel app-lösenord ska fångas i det
    ögonblicket, med ett besked som går att agera på — inte vid första synken
    som ett kryptiskt IMAP-fel på en inställningssida kunden redan lämnat.
    """
    try:
        await asyncio.to_thread(_prova_sync, host, user, password)
        return None
    except imaplib.IMAP4.error as error:
        logger.info("IMAP-inloggning nekades för %s@%s: %s", user, host, error)
        return (
            "Inloggningen nekades. Kontrollera att adressen stämmer och att du "
            "använder ett APP-LÖSENORD (inte ditt vanliga lösenord) — Gmail och "
            "iCloud kräver det, och Outlook kräver att IMAP är påslaget."
        )
    except Exception as error:  # noqa: BLE001 — nätfel ska ge besked, inte 500
        logger.warning("IMAP-inloggning mot %s gick inte att prova: %s", host, error)
        return f"Gick inte att nå mejlservern {host}. Försök igen om en stund."


async def mark_seen(
    host: str, user: str, password: str = "", folder: str = "INBOX",
    uids: list[str] | None = None, *,
    oauth_client_id: str = "", oauth_client_secret: str = "",
    oauth_refresh_token: str = "",
    oauth_token_url: str = "https://oauth2.googleapis.com/token",
) -> str | None:
    """Markerar UID:n som lästa EFTER lyckad ingest. None vid framgång,
    annars ett felmeddelande. Kastar aldrig — misslyckas markeringen hämtas
    mejlen igen nästa synk och faller bort som dubletter i ingest_email,
    vilket är den billiga sidan av felet (den dyra är ett tappat mejl)."""
    if not uids:
        return None
    try:
        await asyncio.to_thread(
            _mark_seen_sync, host, user, password, folder, uids,
            oauth_client_id=oauth_client_id,
            oauth_client_secret=oauth_client_secret,
            oauth_refresh_token=oauth_refresh_token,
            oauth_token_url=oauth_token_url,
        )
        return None
    except Exception as error:  # noqa: BLE001 — markeringen får aldrig fälla synken
        logger.warning("Kunde inte markera %d mejl som lästa: %s", len(uids), error)
        return f"Kunde inte markera mejlen som lästa: {error}"


async def fetch_new(
    host: str, user: str, password: str = "", folder: str = "INBOX", *,
    efter_uid: int | None = None, uidvalidity: int | None = None,
    tillbakablick_dagar: int = 0, tillstand: dict | None = None,
    oauth_client_id: str = "", oauth_client_secret: str = "",
    oauth_refresh_token: str = "",
    oauth_token_url: str = "https://oauth2.googleapis.com/token",
) -> tuple[list[InboundEmail], str | None]:
    """Returnerar (mail, felmeddelande). Kastar aldrig.

    `efter_uid` och `uidvalidity` är brevlådans märke (ss_mailboxes, migration
    150); `tillstand` fylls med mappens uidvalidity, uidnext, om märket gällde
    och hur många träffar som återstår efter varvets tak."""
    try:
        emails = await asyncio.to_thread(
            _fetch_sync, host, user, password, folder,
            efter_uid=efter_uid, uidvalidity=uidvalidity,
            tillbakablick_dagar=tillbakablick_dagar, tillstand=tillstand,
            oauth_client_id=oauth_client_id,
            oauth_client_secret=oauth_client_secret,
            oauth_refresh_token=oauth_refresh_token,
            oauth_token_url=oauth_token_url,
        )
        return emails, None
    except imaplib.IMAP4.error as error:
        logger.warning("IMAP-autentisering/protokollfel: %s", error)
        return [], f"{NEKAD}: {error}"
    except Exception as error:  # noqa: BLE001 — inkorgen får aldrig fälla tjänsten
        logger.warning("IMAP-hämtning misslyckades: %s", error)
        return [], f"IMAP-hämtning misslyckades: {error}"


#: Mappar att prova när LIST-svaret inte bär \Sent-attributet. Engelsk Gmail
#: först (vanligast), sedan de generiska namn Outlook/iCloud/cPanel använder.
SKICKAT_KANDIDATER = (
    "[Gmail]/Sent Mail",
    "Sent",
    "Sent Items",
    "Sent Messages",
    "INBOX.Sent",
)

#: En LIST-rad: (attribut) "avgränsare" mappnamn — namnet citerat eller inte.
_LIST_RAD = re.compile(rb'^\((?P<attrs>[^)]*)\)\s+(?:"(?:[^"]*)"|NIL)\s+(?P<namn>.+)$')


def _skickatmapp(client) -> str | None:
    """Mappen med \\Sent-attributet ur LIST (RFC 6154).

    Gmail och Outlook bär attributet i sitt vanliga LIST-svar, och det är
    enda pålitliga vägen: NAMNET är lokaliserat efter kontots språk — svensk
    Gmail heter "[Gmail]/Skickat", engelsk "[Gmail]/Sent Mail". Hårdkodade
    namn är bara fallback (SKICKAT_KANDIDATER)."""
    return mapp_med_attribut(client, b"\\sent")


def mapp_med_attribut(client, attribut: bytes) -> str | None:
    """Mappen som bär ett särskilt attribut i LIST (RFC 6154), angivet med
    gemener: b"\\sent" eller b"\\trash". Namnet ges tillbaka i den form
    servern gav det."""
    typ, rader = client.list()
    if typ != "OK":
        return None
    for rad in rader or []:
        if not isinstance(rad, bytes):
            continue
        traff = _LIST_RAD.match(rad.strip())
        if not traff or attribut not in traff.group("attrs").lower():
            continue
        namn = traff.group("namn").strip()
        if namn.startswith(b'"') and namn.endswith(b'"'):
            namn = namn[1:-1]
        # Modified UTF-7 (RFC 2060) är ren ASCII — namnet skickas tillbaka
        # till servern i exakt den form LIST gav det.
        return namn.decode("ascii", errors="replace")
    return None


def _skickat_meddelande(
    *, fran: str, till: str, amne: str, brodtext: str, html: str | None = None, fran_namn: str = "",
    datum: datetime | None = None, message_id: str | None = None,
) -> EmailMessage:
    """Kopian som den läggs i Skickat: samma delar som mottagaren fick.

    Förut bar kopian bara textdelen och avsändaradressen utan namn. Utskicket
    hade HTML-delen med signaturen och logotypen, men den som öppnade Skickat
    såg ett rent textmejl utan logga och drog slutsatsen att mottagaren fått
    samma sak (Anton 2026-11-23, skärmbilderna). Kopian är kundens kvitto och
    ska visa det som gick ut.
    """
    meddelande = EmailMessage()
    meddelande["From"] = email.utils.formataddr((fran_namn, fran)) if fran_namn else fran
    meddelande["To"] = till
    meddelande["Subject"] = amne
    # `datum` och `message_id` är för kopior som läggs dit i efterhand
    # (scripts/skickat_original.py): sändtiden i stället för nu, och ett eget
    # id som gör en omkörning ofarlig.
    meddelande["Date"] = email.utils.format_datetime(datum) if datum else email.utils.formatdate()
    if message_id:
        meddelande["Message-ID"] = message_id
    meddelande.set_content(brodtext)
    if html:
        meddelande.add_alternative(html, subtype="html")
    return meddelande


def _spara_skickat_sync(
    host: str, user: str, password: str, *, fran: str, till: str, amne: str, brodtext: str,
    html: str | None = None, fran_namn: str = "",
) -> None:
    client = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        _inloggning(client, user, password)
        meddelande = _skickat_meddelande(
            fran=fran or user, till=till, amne=amne, brodtext=brodtext, html=html, fran_namn=fran_namn,
        )

        mappar = [m for m in (_skickatmapp(client),) if m] or list(SKICKAT_KANDIDATER)
        sista_fel: object = None
        for mapp in mappar:
            try:
                typ, svar = client.append(
                    f'"{mapp}"', "\\Seen", imaplib.Time2Internaldate(time.time()),
                    meddelande.as_bytes(),
                )
            except imaplib.IMAP4.error as error:
                sista_fel = error
                continue
            if typ == "OK":
                return
            sista_fel = svar
        raise RuntimeError(f"APPEND nekades av {host}: {sista_fel!r}")
    finally:
        try:
            client.logout()
        except Exception:
            pass


async def spara_i_skickat(
    host: str, user: str, password: str, *, fran: str, till: str, amne: str, brodtext: str,
    html: str | None = None, fran_namn: str = "",
) -> str | None:
    """Lägger en kopia av ett skickat mejl i kontots Skickat-mapp (APPEND).

    Utskicken går över Resend/SMTP och passerar aldrig kundens eget konto —
    utan den här kopian är "Skickat" i kundens mejlklient tomt. None vid
    framgång, annars ett felmeddelande. Kastar aldrig: kopian är en
    bekvämlighet och får inte fälla eller fördröja sändningen den speglar.
    """
    try:
        await asyncio.to_thread(
            _spara_skickat_sync, host, user, password,
            fran=fran, till=till, amne=amne, brodtext=brodtext, html=html, fran_namn=fran_namn,
        )
        return None
    except Exception as error:  # noqa: BLE001 — kopian får aldrig fälla sändningen
        logger.warning("Kunde inte spara kopia i Skickat för %s@%s: %s", user, host, error)
        return f"Kopian till Skickat misslyckades: {error}"
