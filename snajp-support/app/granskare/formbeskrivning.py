"""Formbeskrivningen: formen på ett objekt utan dess innehåll (uppgift 3.5).

## Vad den är till för

Ett fel i backenden syns ofta bara i formen på det som sparats: ett mejl med bara en HTML-del
som sparats som kod, ett fält som är tomt där det borde vara en lista, en lista som är längre
än sidan klarar. Den kodande agenten får aldrig se objektet, eftersom det är kundens data.
Beskrivningen ger den formen i stället: typer, längder, antal delar och vilka fält som finns,
aldrig ett värde.

Beskrivningen går till Claude-sidan (planen, Global Constraints). Därför är regeln sträng: inget
tecken ur ett värde följer med, och inte heller en nyckel som själv är data.

## Vad som står kvar

- **Typen** för varje värde: `null`, `bool`, `heltal`, `flyttal`, `decimaltal`, `uuid`,
  `tidpunkt`, `text`, `binar`, `lista`, `mangd`, `objekt` och `mejl`. Ett tal ger bara sin typ,
  aldrig storlek eller tecken.
- **En text** ger sin längd, sitt antal rader och sin form ur en fast lista (`tom`, `uuid`,
  `datum`, `tidpunkt`, `siffror`, `epost`, `url`, `json`, `html`, `text`). Formen är en kod som
  koden väljer, aldrig ett utdrag.
- **Binärt innehåll** ger sin längd och sitt format ur de första bytena (`png`, `pdf`, `zip` …),
  eller `text` när det går att läsa som UTF-8, annars `okant`.
- **En lista** ger sitt antal och formen på de första `TAK_DELAR` delarna. En mängd likaså.
- **Ett objekt** ger sitt antal fält och formen under varje fältnamn. Ett fältnamn är kod: det
  börjar med en liten bokstav (eller är skrivet i versaler) och har ingen lång sifferföljd.
  **En nyckel som bär data** (en mejladress, ett id, ett datum, ett namn) följer aldrig med. Den
  står i `datanycklar` med sin egen form bredvid formen på värdet.
- **Ett mejl** (`email.message.Message`) ger innehållstyp, teckenkodning, överföringskodning,
  om det är flerdelat, varje del med samma beskrivning, och `delar_per_typ` över hela mejlet.
  Innehållstypen och teckenkodningen kommer ur fasta listor: en typ eller kodning som avsändaren
  hittat på blir `<huvudtyp>/annan` respektive `okand`.
  Rubrikerna står kvar med namn när namnet finns i listan över kända rubriker och med formen på
  värdet. En okänd rubrik räknas bara, eftersom dess namn kan bära data. Filnamn och gränsrader
  följer aldrig med.

## Gränsen

Ett fältnamn i gemener, i camelCase eller i versaler som också råkar vara ett ord ur kundens data
(en nyckel som heter som en person) går inte att skilja från ett fältnamn utan att se värdena. Den som anropar
beskriver därför objekt i den form backenden sparar dem, där nycklarna är kodens egna.

## Brytaren

`GRANSKARE_PA` är av som standard. Av: ingen beskrivning (`GranskareAv`).
"""

from __future__ import annotations

import codecs
import dataclasses
import json
import re
from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import Decimal
from email.message import Message
from typing import Any
from uuid import UUID

from .session import GranskareAv, granskare_pa

#: Högst så många delar i en lista beskrivs. Antalet står alltid kvar.
TAK_DELAR = 50
#: Högst så många fält i ett objekt beskrivs. Antalet står alltid kvar.
TAK_FALT = 200
#: Djupare än så beskrivs inte.
MAX_DJUP = 20
#: En text längre än så prövas inte som json.
_JSONTAK = 1_000_000

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIDPUNKT = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?(\.\d{1,9})?(Z|[+-]\d{2}:?\d{2})?$")
_SIFFROR = re.compile(r"^\d+$")
_EPOST = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://\S+$")
_HTML = re.compile(r"<\s*(?:!doctype|html|head|body|div|p|br|table|span|a|img|style|meta)\b", re.IGNORECASE)

#: Ett fältnamn: gemener först (snake_case, camelCase, kebab-case) eller versaler (`KA_PA`).
_FALTNAMN = re.compile(r"^(?:[a-z_$][A-Za-z0-9_$]*(?:-[A-Za-z0-9_$]+)*|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*)$")
_FALTNAMN_TAK = 64
#: En lång sifferföljd eller en lång hexföljd i en nyckel är ett id, ett nummer eller en summa.
_SIFFERFOLJD = re.compile(r"\d{5,}")
_HEXFOLJD = re.compile(r"[0-9a-fA-F]{16,}")

_KODORD = re.compile(r"^[A-Za-z0-9._-]{1,40}$")

#: Huvudtyper vars namn står kvar. Undertypen står kvar bara om den finns i `_KANDA_MEDIETYPER`,
#: annars `<huvudtyp>/annan`: avsändaren skriver typen själv, så en okänd undertyp kan bära data.
_KANDA_HUVUDTYPER = frozenset({"text", "multipart", "message", "application", "image", "audio", "video",
                               "font", "model"})
_KANDA_MEDIETYPER = frozenset({
    "text/plain", "text/html", "text/calendar", "text/csv", "text/xml", "text/enriched", "text/richtext",
    "text/rfc822-headers", "text/markdown", "text/css", "text/javascript", "text/vcard", "text/x-vcard",
    "multipart/mixed", "multipart/alternative", "multipart/related", "multipart/signed",
    "multipart/encrypted", "multipart/report", "multipart/digest", "multipart/parallel",
    "message/rfc822", "message/delivery-status", "message/disposition-notification", "message/partial",
    "message/external-body", "message/global", "message/global-headers", "message/global-delivery-status",
    "application/octet-stream", "application/pdf", "application/zip", "application/gzip",
    "application/x-zip-compressed", "application/json", "application/xml", "application/rtf",
    "application/ics", "application/msword", "application/vnd.ms-excel", "application/vnd.ms-powerpoint",
    "application/vnd.ms-outlook", "application/ms-tnef", "application/vnd.ms-tnef",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.oasis.opendocument.text", "application/vnd.oasis.opendocument.spreadsheet",
    "application/pkcs7-signature", "application/x-pkcs7-signature", "application/pkcs7-mime",
    "application/x-pkcs7-mime", "application/pgp-signature", "application/pgp-encrypted",
    "application/pgp-keys", "application/javascript",
    "image/png", "image/jpeg", "image/jpg", "image/pjpeg", "image/gif", "image/webp", "image/bmp",
    "image/tiff", "image/svg+xml", "image/heic", "image/heif", "image/x-icon", "image/vnd.microsoft.icon",
    "audio/mpeg", "audio/mp4", "audio/wav", "audio/x-wav", "audio/ogg", "audio/aac", "audio/webm",
    "video/mp4", "video/mpeg", "video/quicktime", "video/webm", "video/x-msvideo",
    "font/ttf", "font/otf", "font/woff", "font/woff2",
})
_OVERFORINGAR = frozenset({"7bit", "8bit", "binary", "quoted-printable", "base64"})

#: Rubriker vars namn står kvar. Ett annat namn räknas bara.
_KANDA_RUBRIKER: dict[str, str] = {namn.lower(): namn for namn in (
    "From", "To", "Cc", "Bcc", "Reply-To", "Sender", "Subject", "Date", "Message-ID", "In-Reply-To",
    "References", "MIME-Version", "Content-Type", "Content-Transfer-Encoding", "Content-Disposition",
    "Content-ID", "Content-Language", "Content-Description", "Return-Path", "Received", "Received-SPF",
    "Delivered-To", "DKIM-Signature", "ARC-Seal", "ARC-Message-Signature", "ARC-Authentication-Results",
    "Authentication-Results", "List-Unsubscribe", "List-Unsubscribe-Post", "List-Id", "Auto-Submitted",
    "Precedence", "X-Mailer", "User-Agent", "Importance", "Priority", "X-Priority", "Thread-Topic",
    "Thread-Index", "X-Original-To", "X-Spam-Status", "X-Auto-Response-Suppress", "Feedback-ID",
)}

#: Format ur de första bytena.
_MAGI: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
    (b"%PDF-", "pdf"),
    (b"PK\x03\x04", "zip"),
    (b"\x1f\x8b", "gzip"),
    (b"RIFF", "riff"),
)


def _ar_faltnamn(nyckel: Any) -> bool:
    """En nyckel som ser ut som kodens eget fältnamn. Allt annat bär data."""
    if not isinstance(nyckel, str) or not nyckel or len(nyckel) > _FALTNAMN_TAK:
        return False
    if not _FALTNAMN.match(nyckel) or _UUID.match(nyckel):
        return False
    return not (_SIFFERFOLJD.search(nyckel) or _HEXFOLJD.search(nyckel))


def _textform(text: str) -> str:
    if text == "":
        return "tom"
    rensad = text.strip()
    if _UUID.match(rensad):
        return "uuid"
    if _DATUM.match(rensad):
        return "datum"
    if _TIDPUNKT.match(rensad):
        return "tidpunkt"
    if _SIFFROR.match(rensad):
        return "siffror"
    if _EPOST.match(rensad):
        return "epost"
    if _URL.match(rensad):
        return "url"
    if rensad[:1] in ("{", "[") and len(rensad) <= _JSONTAK:
        try:
            json.loads(rensad)
            return "json"
        except (ValueError, RecursionError):
            pass
    if _HTML.search(text):
        return "html"
    return "text"


def _text(text: str) -> dict[str, Any]:
    return {"typ": "text", "langd": len(text), "rader": len(text.splitlines()), "form": _textform(text)}


def _binarform(data: bytes) -> str:
    for borjan, namn in _MAGI:
        if data.startswith(borjan):
            return namn
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "okant"
    return "text"


def _binar(data: bytes) -> dict[str, Any]:
    return {"typ": "binar", "langd": len(data), "format": _binarform(data)}


def _medietyp(typ: str) -> str:
    """En innehållstyp ur fasta listor, aldrig avsändarens egen stavning."""
    typ = typ.strip().lower()
    if typ in _KANDA_MEDIETYPER:
        return typ
    huvudtyp = typ.partition("/")[0]
    return f"{huvudtyp}/annan" if huvudtyp in _KANDA_HUVUDTYPER else "okand"


def _teckenkodning(namn: str) -> str:
    """Pythons eget namn på en teckenkodning den känner, annars `okand`."""
    try:
        return codecs.lookup(namn).name
    except (LookupError, ValueError, TypeError):
        return "okand"


def _klassnamn(varde: Any) -> str:
    namn = type(varde).__name__
    return namn if _KODORD.match(namn) else "okand"


class _Beskrivare:
    def __init__(self) -> None:
        self.delar_per_typ: dict[str, int] = {}

    # -- värden -----------------------------------------------------------------------------

    def varde(self, varde: Any, djup: int = 0) -> dict[str, Any]:
        if djup > MAX_DJUP:
            return {"typ": "for_djupt"}
        if varde is None:
            return {"typ": "null"}
        if isinstance(varde, bool):
            return {"typ": "bool"}
        if isinstance(varde, int):
            return {"typ": "heltal"}
        if isinstance(varde, float):
            return {"typ": "flyttal"}
        if isinstance(varde, Decimal):
            return {"typ": "decimaltal"}
        if isinstance(varde, UUID):
            return {"typ": "uuid"}
        if isinstance(varde, (datetime, date, time)):
            return {"typ": "tidpunkt"}
        if isinstance(varde, str):
            return _text(varde)
        if isinstance(varde, (bytes, bytearray, memoryview)):
            return _binar(bytes(varde))
        if isinstance(varde, Message):
            return self.mejl(varde, djup)
        if isinstance(varde, Mapping):
            return self.objekt(varde, djup)
        if isinstance(varde, (list, tuple)):
            return self.lista(list(varde), djup, "lista")
        if isinstance(varde, (set, frozenset)):
            return self.lista(list(varde), djup, "mangd")
        if dataclasses.is_dataclass(varde) and not isinstance(varde, type):
            return self.objekt({f.name: getattr(varde, f.name, None) for f in dataclasses.fields(varde)}, djup)
        dump = getattr(varde, "model_dump", None)
        if callable(dump):
            try:
                return self.objekt(dump(), djup)
            except Exception:  # noqa: BLE001 — ett objekt som inte går att läsa beskrivs som okänt
                pass
        return {"typ": "okand", "klass": _klassnamn(varde)}

    def lista(self, delar: list[Any], djup: int, typ: str) -> dict[str, Any]:
        beskrivna = [self.varde(d, djup + 1) for d in delar[:TAK_DELAR]]
        if typ == "mangd":
            # En mängd har ingen ordning: delarna sorteras på sin form, så att samma mängd ger
            # samma beskrivning.
            beskrivna.sort(key=lambda d: json.dumps(d, sort_keys=True))
        ut: dict[str, Any] = {"typ": typ, "antal": len(delar), "delar": beskrivna}
        if len(delar) > TAK_DELAR:
            ut["kapad"] = True
        return ut

    def objekt(self, objekt: Mapping[Any, Any], djup: int) -> dict[str, Any]:
        falt: dict[str, Any] = {}
        datanycklar: list[dict[str, Any]] = []
        for i, (nyckel, varde) in enumerate(objekt.items()):
            if i >= TAK_FALT:
                break
            if _ar_faltnamn(nyckel):
                falt[nyckel] = self.varde(varde, djup + 1)
            else:
                datanycklar.append({"nyckel": self.varde(nyckel, djup + 1), "varde": self.varde(varde, djup + 1)})
        ut: dict[str, Any] = {"typ": "objekt", "antal": len(objekt), "falt": falt}
        if datanycklar:
            ut["datanycklar"] = datanycklar
        if len(objekt) > TAK_FALT:
            ut["kapad"] = True
        return ut

    # -- mejl -------------------------------------------------------------------------------

    def mejl(self, mejl: Message, djup: int) -> dict[str, Any]:
        innehallstyp = _medietyp(mejl.get_content_type())
        ut: dict[str, Any] = {"typ": "mejl", "innehallstyp": innehallstyp, "flerdelat": mejl.is_multipart()}

        teckenkodning = mejl.get_content_charset()
        if teckenkodning:
            ut["teckenkodning"] = _teckenkodning(teckenkodning)
        overforing = str(mejl.get("Content-Transfer-Encoding") or "").strip().lower()
        if overforing:
            ut["overforingskodning"] = overforing if overforing in _OVERFORINGAR else "okand"

        rubriker: list[dict[str, Any]] = []
        utan_namn = 0
        for namn, varde in mejl.items():
            kant = _KANDA_RUBRIKER.get(str(namn).lower())
            if kant is None:
                utan_namn += 1
            else:
                rubriker.append({"namn": kant, "varde": _text(str(varde))})
        ut["rubriker"] = rubriker
        ut["rubriker_utan_namn"] = utan_namn

        ut["bilaga"] = mejl.get_content_disposition() == "attachment"
        ut["har_filnamn"] = mejl.get_filename() is not None

        if djup > MAX_DJUP:
            ut["innehall"] = {"typ": "for_djupt"}
            return ut
        if mejl.is_multipart():
            delar = mejl.get_payload()
            delar = delar if isinstance(delar, list) else []
            ut["antal"] = len(delar)
            ut["delar"] = [self.mejl(d, djup + 1) if isinstance(d, Message) else self.varde(d, djup + 1)
                           for d in delar[:TAK_DELAR]]
            if len(delar) > TAK_DELAR:
                ut["kapad"] = True
            return ut

        self.delar_per_typ[innehallstyp] = self.delar_per_typ.get(innehallstyp, 0) + 1
        data = mejl.get_payload(decode=True)
        if not isinstance(data, (bytes, bytearray)):
            ut["innehall"] = {"typ": "null"}
        elif mejl.get_content_maintype() == "text":
            try:
                text = bytes(data).decode(teckenkodning or "utf-8", errors="replace")
            except LookupError:
                text = bytes(data).decode("utf-8", errors="replace")
            ut["innehall"] = _text(text)
        else:
            ut["innehall"] = _binar(bytes(data))
        return ut


def beskriv(objekt: Any, *, settings: Any = None) -> dict[str, Any]:
    """Formen på `objekt` utan ett enda värde. `GranskareAv` när brytaren är av.

    Tar det backenden har i handen: en rad (dict), en lista, en text, bytes, ett tolkat mejl
    (`email.message.Message`), en dataclass eller en pydantic-modell. Ett mejl får dessutom
    `delar_per_typ`, antalet delar av varje innehållstyp i hela mejlet."""
    if not granskare_pa(settings):
        raise GranskareAv("GRANSKARE_PA är av.")
    beskrivare = _Beskrivare()
    ut = beskrivare.varde(objekt)
    if ut.get("typ") == "mejl":
        ut["delar_per_typ"] = dict(beskrivare.delar_per_typ)
    return ut
