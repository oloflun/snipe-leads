"""Google Kalender genom Calendar API v3 (planen 2026-12-04, del F).

Behörigheterna, de snävaste som räcker:

- `calendar.events.owned`: skapa, flytta och ställa in mötet i användarens
  egna kalender, och läsa en händelse Snajp själv skapat.
- `calendar.freebusy`: se när användaren är upptagen, utan ämnen eller
  deltagare.

Anropen, och vad de läser:

- Upptagen tid: `POST /freeBusy` för kalendern `primary`. Svaret bär bara
  intervall.
- Kontots adress: `GET /calendars/primary/events?maxResults=1&fields=summary`,
  kalenderns eget namn, som för huvudkalendern är kontots adress. Inga
  händelser begärs (`fields` tar bara kalenderns namn). Är namnet inte en
  adress sparas ingen.
- Skapa: `POST /calendars/primary/events?conferenceDataVersion=1&sendUpdates=all`
  med deltagaren och, när formen är Meet, `conferenceData.createRequest`.
  Händelsens id är härlett ur mötets id, så att ett omtag inte skapar två.
  Google skickar inbjudan till deltagaren (`sendUpdates=all`). Länken till
  Meet skapas asynkront och läses av senare (avlasning.py).
- Läs: `GET /calendars/primary/events/{id}` med bara tid, läge, deltagarnas
  svar och länken.
- Flytta: `PATCH ...?sendUpdates=all`. Ställ in: `DELETE ...?sendUpdates=all`.
- Återkallelse: `POST https://oauth2.googleapis.com/revoke` med nyckeln i
  kroppen (aldrig i adressen, som loggas).

`sendUpdates` står bara i de tre anropen som når deltagaren, och de anropas
bara från kalender/utskick.py (INV-MOTE-001).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

from ..config import get_settings
from .leverantor import AvvisadNyckel, Handelse, Leverantorsfel, Motesbeskrivning, Nycklar, Upptagen

AUKTORISERING = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
ATERKALLA = "https://oauth2.googleapis.com/revoke"
KALENDER = "https://www.googleapis.com/calendar/v3"
BEHORIGHETER = (
    "https://www.googleapis.com/auth/calendar.events.owned",
    "https://www.googleapis.com/auth/calendar.freebusy",
)
_TIDSTAK = 15.0
_FALT = "id,status,start,end,attendees(email,responseStatus),hangoutLink"
_SVAR = {"accepted": "accepterad", "declined": "avbojd", "tentative": "preliminar", "needsAction": "vantar"}
#: Googles händelse-id: tecknen a till v och 0 till 9 (base32hex), 5 till 1024 tecken.
_BASE32HEX = set("abcdefghijklmnopqrstuv0123456789")


def handelse_id(nyckel: str) -> str:
    """Händelsens id ur mötets id: ett uuid i hex är redan base32hex."""
    id_ = "snajp" + "".join(t for t in nyckel.lower() if t in _BASE32HEX)
    return id_[:1024]


def _tid(varde: dict[str, Any] | None) -> datetime | None:
    if not varde:
        return None
    text = varde.get("dateTime")
    if not text:
        return None
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _google_tid(t: datetime, tidszon: str) -> dict[str, str]:
    return {"dateTime": t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), "timeZone": tidszon}


class Google:
    namn = "google"
    behorigheter = BEHORIGHETER
    transport: httpx.AsyncBaseTransport | None = None

    def _klient(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport)

    def auktoriseringsadress(self, *, tillstand: str, kodutmaning: str, omdirigering: str) -> str:
        fraga = {
            "client_id": get_settings().kalender_google_klient_id,
            "redirect_uri": omdirigering,
            "response_type": "code",
            "scope": " ".join(BEHORIGHETER),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "false",
            "state": tillstand,
            "code_challenge": kodutmaning,
            "code_challenge_method": "S256",
        }
        return f"{AUKTORISERING}?{urlencode(fraga)}"

    async def _token(self, data: dict[str, str]) -> Nycklar:
        settings = get_settings()
        kropp = {
            **data,
            "client_id": settings.kalender_google_klient_id,
            "client_secret": settings.kalender_google_klienthemlighet,
        }
        async with self._klient() as klient:
            svar = await klient.post(TOKEN, data=kropp)
        if svar.status_code >= 400:
            kod = _felkod(svar)
            if kod in ("invalid_grant", "unauthorized_client"):
                raise AvvisadNyckel(kod)
            raise Leverantorsfel(f"token {svar.status_code} {kod}")
        varde = svar.json()
        return Nycklar(
            atkomst=str(varde["access_token"]),
            fornyelse=varde.get("refresh_token"),
            giltig_till=datetime.now(timezone.utc) + timedelta(seconds=int(varde.get("expires_in") or 3600)),
            behorigheter=tuple(str(varde.get("scope") or "").split()),
        )

    async def byt_kod(self, *, kod: str, verifierare: str, omdirigering: str) -> Nycklar:
        nycklar = await self._token({
            "grant_type": "authorization_code", "code": kod, "redirect_uri": omdirigering, "code_verifier": verifierare,
        })
        konto = await self._konto(nycklar.atkomst)
        return Nycklar(
            atkomst=nycklar.atkomst, fornyelse=nycklar.fornyelse, giltig_till=nycklar.giltig_till,
            behorigheter=nycklar.behorigheter, konto_epost=konto,
        )

    async def fornya(self, fornyelse: str) -> Nycklar:
        nycklar = await self._token({"grant_type": "refresh_token", "refresh_token": fornyelse})
        # Google byter inte förnyelsenyckeln: den gamla gäller vidare.
        return Nycklar(
            atkomst=nycklar.atkomst, fornyelse=nycklar.fornyelse or fornyelse,
            giltig_till=nycklar.giltig_till, behorigheter=nycklar.behorigheter,
        )

    async def aterkalla(self, nyckel: str) -> bool:
        async with self._klient() as klient:
            svar = await klient.post(ATERKALLA, data={"token": nyckel})
        return svar.status_code < 400

    async def _anrop(self, atkomst: str, metod: str, vag: str, **kw: Any) -> httpx.Response:
        async with self._klient() as klient:
            svar = await klient.request(
                metod, f"{KALENDER}{vag}", headers={"Authorization": f"Bearer {atkomst}"}, **kw
            )
        if svar.status_code == 401:
            raise AvvisadNyckel("401")
        return svar

    async def _konto(self, atkomst: str) -> str | None:
        svar = await self._anrop(
            atkomst, "GET", "/calendars/primary/events", params={"maxResults": "1", "fields": "summary"}
        )
        if svar.status_code >= 400:
            return None
        namn = str((svar.json() or {}).get("summary") or "")
        return namn if "@" in namn else None

    async def upptagen(self, atkomst: str, fran: datetime, till: datetime) -> list[Upptagen]:
        svar = await self._anrop(
            atkomst, "POST", "/freeBusy",
            json={
                "timeMin": fran.astimezone(timezone.utc).isoformat(),
                "timeMax": till.astimezone(timezone.utc).isoformat(),
                "items": [{"id": "primary"}],
            },
        )
        if svar.status_code >= 400:
            raise Leverantorsfel(f"freeBusy {svar.status_code} {_felkod(svar)}")
        upptaget = (((svar.json() or {}).get("calendars") or {}).get("primary") or {}).get("busy") or []
        ut = []
        for b in upptaget:
            start, slut = _tid({"dateTime": b.get("start")}), _tid({"dateTime": b.get("end")})
            if start and slut:
                ut.append(Upptagen(start=start, slut=slut))
        return ut

    def _handelse(self, varde: dict[str, Any], deltagare: str | None = None) -> Handelse:
        svar = None
        for d in varde.get("attendees") or []:
            if d.get("self"):
                continue
            if deltagare is None or str(d.get("email") or "").casefold() == deltagare.casefold():
                svar = _SVAR.get(str(d.get("responseStatus") or ""), "vantar")
                break
        return Handelse(
            extern_id=str(varde["id"]),
            start=_tid(varde.get("start")),
            slut=_tid(varde.get("end")),
            borttagen=varde.get("status") == "cancelled",
            deltagarsvar=svar,
            lank=varde.get("hangoutLink") or None,
        )

    async def skapa_handelse(self, atkomst: str, mote: Motesbeskrivning) -> Handelse:
        id_ = handelse_id(mote.nyckel)
        kropp: dict[str, Any] = {
            "id": id_,
            "summary": mote.rubrik,
            "description": mote.beskrivning,
            "start": _google_tid(mote.start, mote.tidszon),
            "end": _google_tid(mote.slut, mote.tidszon),
            "attendees": [{"email": mote.deltagare_epost, **({"displayName": mote.deltagare_namn} if mote.deltagare_namn else {})}],
        }
        if mote.form == "meet":
            kropp["conferenceData"] = {"createRequest": {"requestId": id_, "conferenceSolutionKey": {"type": "hangoutsMeet"}}}
        elif mote.plats:
            kropp["location"] = mote.plats
        svar = await self._anrop(
            atkomst, "POST", "/calendars/primary/events",
            params={"conferenceDataVersion": "1", "sendUpdates": "all", "fields": _FALT}, json=kropp,
        )
        if svar.status_code == 409:
            # Händelsen finns redan (ett omtag): läs den i stället för att skapa en till.
            befintlig = await self.las_handelse(atkomst, id_)
            if befintlig is not None:
                return befintlig
        if svar.status_code >= 400:
            raise Leverantorsfel(f"events {svar.status_code} {_felkod(svar)}")
        return self._handelse(svar.json(), mote.deltagare_epost)

    async def las_handelse(self, atkomst: str, extern_id: str) -> Handelse | None:
        svar = await self._anrop(atkomst, "GET", f"/calendars/primary/events/{extern_id}", params={"fields": _FALT})
        if svar.status_code in (404, 410):
            return Handelse(extern_id=extern_id, borttagen=True)
        if svar.status_code >= 400:
            raise Leverantorsfel(f"event {svar.status_code} {_felkod(svar)}")
        return self._handelse(svar.json())

    async def flytta_handelse(self, atkomst: str, extern_id: str, start: datetime, slut: datetime, tidszon: str) -> Handelse:
        svar = await self._anrop(
            atkomst, "PATCH", f"/calendars/primary/events/{extern_id}",
            params={"sendUpdates": "all", "fields": _FALT},
            json={"start": _google_tid(start, tidszon), "end": _google_tid(slut, tidszon)},
        )
        if svar.status_code >= 400:
            raise Leverantorsfel(f"flytta {svar.status_code} {_felkod(svar)}")
        return self._handelse(svar.json())

    async def stall_in_handelse(self, atkomst: str, extern_id: str) -> None:
        svar = await self._anrop(
            atkomst, "DELETE", f"/calendars/primary/events/{extern_id}", params={"sendUpdates": "all"}
        )
        if svar.status_code >= 400 and svar.status_code not in (404, 410):
            raise Leverantorsfel(f"stall_in {svar.status_code} {_felkod(svar)}")


def _felkod(svar: httpx.Response) -> str:
    """Leverantörens felkod, aldrig svarskroppen."""
    try:
        varde = svar.json()
    except ValueError:
        return "okant"
    if isinstance(varde, dict):
        fel = varde.get("error")
        if isinstance(fel, str):
            return fel[:60]
        if isinstance(fel, dict):
            return str(fel.get("status") or fel.get("code") or "okant")[:60]
    return "okant"
