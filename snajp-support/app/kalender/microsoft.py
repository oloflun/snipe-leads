"""Microsoft 365 genom Microsoft Graph (planen 2026-12-04, del F).

Behörigheterna: `Calendars.ReadWrite` (skapa, flytta och ställa in mötet i
användarens kalender, och läsa när användaren är upptagen) och
`offline_access` (förnyelsenyckeln). Inget annat begärs: kontots adress läses
ur kalenderns ägare (`GET /me/calendar?$select=owner`), som ryms i samma
behörighet.

Anropen, och vad de läser:

- Upptagen tid: `GET /me/calendarView` med `$select=start,end,showAs,isCancelled`.
  Ämne, plats, deltagare och text begärs aldrig och når därför aldrig Snajp.
- Skapa: `POST /me/events` med deltagaren, `isOnlineMeeting` och
  `onlineMeetingProvider: teamsForBusiness` när formen är Teams, och
  `transactionId` ur mötets id så att ett omtag inte skapar två händelser.
  Microsoft skickar inbjudan till deltagaren.
- Läs: `GET /me/events/{id}` med `$select=start,end,isCancelled,attendees,onlineMeeting`,
  bara för en händelse Snajp själv skapat.
- Flytta: `PATCH /me/events/{id}` med ny start och slut. Deltagaren får ändringen.
- Ställ in: `POST /me/events/{id}/cancel`. Deltagaren får en avbokning.
- Återkallelse: finns inte per nyckel hos Microsoft. Användaren tar bort
  appens åtkomst själv (ytan säger var).

Förnyelsen byter förnyelsenyckeln varje gång (rotation): den nya sparas i
samma steg som åtkomstnyckeln (koppling.py).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

from ..config import get_settings
from .leverantor import AvvisadNyckel, Handelse, Leverantorsfel, Motesbeskrivning, Nycklar, Upptagen

INLOGGNING = "https://login.microsoftonline.com/common/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0"
BEHORIGHETER = ("Calendars.ReadWrite", "offline_access")
_TIDSTAK = 15.0

_SVAR = {"accepted": "accepterad", "declined": "avbojd", "tentativelyAccepted": "preliminar"}


def _tid(varde: dict[str, Any] | None) -> datetime | None:
    """Graphs {dateTime, timeZone}; vi begär alltid UTC (Prefer-rubriken)."""
    if not varde or not varde.get("dateTime"):
        return None
    text = str(varde["dateTime"])[:26]
    try:
        t = datetime.fromisoformat(text)
    except ValueError:
        return None
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t


def _graph_tid(t: datetime) -> dict[str, str]:
    return {"dateTime": t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"}


class Microsoft:
    namn = "microsoft"
    behorigheter = BEHORIGHETER
    #: Tester sätter en httpx.MockTransport.
    transport: httpx.AsyncBaseTransport | None = None

    def _klient(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport)

    def auktoriseringsadress(self, *, tillstand: str, kodutmaning: str, omdirigering: str) -> str:
        fraga = {
            "client_id": get_settings().kalender_microsoft_klient_id,
            "response_type": "code",
            "redirect_uri": omdirigering,
            "response_mode": "query",
            "scope": " ".join(BEHORIGHETER),
            "state": tillstand,
            "code_challenge": kodutmaning,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{INLOGGNING}/authorize?{urlencode(fraga)}"

    async def _token(self, data: dict[str, str]) -> Nycklar:
        settings = get_settings()
        kropp = {
            **data,
            "client_id": settings.kalender_microsoft_klient_id,
            "client_secret": settings.kalender_microsoft_klienthemlighet,
            "scope": " ".join(BEHORIGHETER),
        }
        async with self._klient() as klient:
            svar = await klient.post(f"{INLOGGNING}/token", data=kropp)
        if svar.status_code >= 400:
            kod = _felkod(svar)
            if kod in ("invalid_grant", "interaction_required", "consent_required"):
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
        return await self._token({"grant_type": "refresh_token", "refresh_token": fornyelse})

    async def aterkalla(self, nyckel: str) -> bool:
        return False

    async def _anrop(self, atkomst: str, metod: str, vag: str, **kw: Any) -> httpx.Response:
        rubriker = {"Authorization": f"Bearer {atkomst}", 'Prefer': 'outlook.timezone="UTC"'}
        async with self._klient() as klient:
            svar = await klient.request(metod, f"{GRAPH}{vag}", headers=rubriker, **kw)
        if svar.status_code == 401:
            raise AvvisadNyckel("401")
        return svar

    async def _konto(self, atkomst: str) -> str | None:
        svar = await self._anrop(atkomst, "GET", "/me/calendar", params={"$select": "owner"})
        if svar.status_code >= 400:
            return None
        return ((svar.json() or {}).get("owner") or {}).get("address") or None

    async def upptagen(self, atkomst: str, fran: datetime, till: datetime) -> list[Upptagen]:
        svar = await self._anrop(
            atkomst, "GET", "/me/calendarView",
            params={
                "startDateTime": fran.astimezone(timezone.utc).isoformat(),
                "endDateTime": till.astimezone(timezone.utc).isoformat(),
                "$select": "start,end,showAs,isCancelled",
                "$top": "250",
            },
        )
        if svar.status_code >= 400:
            raise Leverantorsfel(f"calendarView {svar.status_code} {_felkod(svar)}")
        ut = []
        for h in (svar.json() or {}).get("value", []):
            if h.get("isCancelled") or h.get("showAs") == "free":
                continue
            start, slut = _tid(h.get("start")), _tid(h.get("end"))
            if start and slut:
                ut.append(Upptagen(start=start, slut=slut))
        return ut

    def _handelse(self, varde: dict[str, Any], deltagare: str | None = None) -> Handelse:
        svar = None
        for d in varde.get("attendees") or []:
            adress = str(((d.get("emailAddress") or {}).get("address")) or "").casefold()
            if deltagare is None or adress == deltagare.casefold():
                svar = _SVAR.get(((d.get("status") or {}).get("response")) or "", "vantar")
                break
        return Handelse(
            extern_id=str(varde["id"]),
            start=_tid(varde.get("start")),
            slut=_tid(varde.get("end")),
            borttagen=bool(varde.get("isCancelled")),
            deltagarsvar=svar,
            lank=((varde.get("onlineMeeting") or {}).get("joinUrl")) or None,
        )

    async def skapa_handelse(self, atkomst: str, mote: Motesbeskrivning) -> Handelse:
        kropp: dict[str, Any] = {
            "subject": mote.rubrik,
            "body": {"contentType": "text", "content": mote.beskrivning},
            "start": _graph_tid(mote.start),
            "end": _graph_tid(mote.slut),
            "attendees": [{
                "emailAddress": {"address": mote.deltagare_epost, "name": mote.deltagare_namn or mote.deltagare_epost},
                "type": "required",
            }],
            "transactionId": mote.nyckel,
        }
        if mote.form == "teams":
            kropp["isOnlineMeeting"] = True
            kropp["onlineMeetingProvider"] = "teamsForBusiness"
        elif mote.plats:
            kropp["location"] = {"displayName": mote.plats}
        svar = await self._anrop(atkomst, "POST", "/me/events", json=kropp)
        if svar.status_code >= 400:
            raise Leverantorsfel(f"events {svar.status_code} {_felkod(svar)}")
        return self._handelse(svar.json(), mote.deltagare_epost)

    async def las_handelse(self, atkomst: str, extern_id: str) -> Handelse | None:
        svar = await self._anrop(
            atkomst, "GET", f"/me/events/{extern_id}",
            params={"$select": "start,end,isCancelled,attendees,onlineMeeting"},
        )
        if svar.status_code == 404:
            return Handelse(extern_id=extern_id, borttagen=True)
        if svar.status_code >= 400:
            raise Leverantorsfel(f"event {svar.status_code} {_felkod(svar)}")
        return self._handelse(svar.json())

    async def flytta_handelse(self, atkomst: str, extern_id: str, start: datetime, slut: datetime, tidszon: str) -> Handelse:
        svar = await self._anrop(
            atkomst, "PATCH", f"/me/events/{extern_id}", json={"start": _graph_tid(start), "end": _graph_tid(slut)}
        )
        if svar.status_code >= 400:
            raise Leverantorsfel(f"flytta {svar.status_code} {_felkod(svar)}")
        return self._handelse(svar.json())

    async def stall_in_handelse(self, atkomst: str, extern_id: str) -> None:
        svar = await self._anrop(atkomst, "POST", f"/me/events/{extern_id}/cancel", json={"comment": ""})
        if svar.status_code >= 400 and svar.status_code != 404:
            raise Leverantorsfel(f"cancel {svar.status_code} {_felkod(svar)}")


def _felkod(svar: httpx.Response) -> str:
    """Leverantörens felkod, aldrig svarskroppen (den kan eka en nyckel)."""
    try:
        varde = svar.json()
    except ValueError:
        return "okant"
    if isinstance(varde, dict):
        fel = varde.get("error")
        if isinstance(fel, dict):
            return str(fel.get("code") or "okant")[:60]
        if isinstance(fel, str):
            return fel[:60]
    return "okant"
