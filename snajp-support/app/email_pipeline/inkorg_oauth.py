"""Inkorgen med inloggning hos Google eller Microsoft (Buddy 2026-12-08).

## Varför

Buddy, den första kunden, ville skicka från sin Gmail-adress och fick det
inte att fungera. Två saker stod i vägen:

* Utgående SMTP är stängt från Railway i både development och main (uppmätt
  2026-12-08 med `/api/admin/sandvag`: 587, 465 och 2525 stängda, 993 öppen).
  En inkorg med app-lösenord kan alltså läsas men aldrig skicka.
* Microsoft har stängt app-lösenorden för IMAP och SMTP. Outlook och
  Microsoft 365 går bara att koppla med OAuth.

Med inloggningen läses inkorgen med IMAP och XOAUTH2 (port 993, öppen), och
utskicken går FRÅN inkorgens adress genom Gmail API eller Microsoft Graph,
båda över HTTPS (app/leads/inkorg_sandning.py).

## Flödet

1. Webben anropar `POST /api/inbox/oauth/{leverantör}/start` (api/inbox.py),
   som svarar med adressen hos leverantören (`starta`).
2. Leverantören skickar tillbaka till webbens väg
   `/api/inkorg/aterkomst/{leverantör}`, som kräver session och lämnar koden
   och tillståndet till `POST /api/inbox/oauth/aterkomst`.
3. `aterkomst` prövar tillståndet, byter koden mot nycklar och sparar inkorgen
   med förnyelsenyckeln krypterad (samma kolumn och nyckel som
   app-lösenordet, `secret_enc`, `{"oauth": "google", "fornyelse": "…"}`).

## Tillståndet

Tillståndet bär kund, användare, leverantör, syfte och giltighetstid, och är
signerat med en nyckel härledd ur INTEGRATION_NYCKEL. Ingen tabell behövs:
PKCE-verifieraren härleds ur tillståndets nonce med samma nyckel och lämnar
aldrig backenden, och koden hos leverantören går bara att lösa in en gång.

## Klienterna

`INKORG_<LEVERANTÖR>_KLIENT_ID` och `_KLIENTHEMLIGHET`, annars kalenderns
(`KALENDER_*`): en registrering hos leverantören räcker, med båda
återanropsadresserna. Behörigheterna står i `BEHORIGHETER`. Google kräver
granskning för `https://mail.google.com/`; till dess ser kunden varningen
"Google har inte verifierat appen" (högst 100 användare).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

import httpx

from ..config import get_settings
from ..integrationer import hemligheter

logger = logging.getLogger("snajp-support.inkorg-oauth")

LEVERANTORER = ("google", "microsoft")

#: Kolumnen `ss_mailboxes.provider` för en inkorg kopplad med inloggningen.
PROVIDER = {"google": "gmail", "microsoft": "outlook"}

#: IMAP-värden (XOAUTH2). Outlook.com och Microsoft 365 delar värd.
IMAP_VARD = {"google": "imap.gmail.com", "microsoft": "outlook.office365.com"}

AUKTORISERING = {
    "google": "https://accounts.google.com/o/oauth2/v2/auth",
    "microsoft": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
}
TOKEN = {
    "google": "https://oauth2.googleapis.com/token",
    "microsoft": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
}

#: Behörigheterna som efterfrågas i samtyckesrutan. Google: `mail.google.com`
#: är den enda som ger både IMAP och utskick genom Gmail API. Microsoft: IMAP
#: och Mail.Send ligger hos två olika resurser, så samtycket ges för båda och
#: förnyelsenyckeln löses in per resurs (`_MS_RESURS`).
BEHORIGHETER = {
    "google": ("openid", "email", "https://mail.google.com/"),
    "microsoft": (
        "openid", "email", "offline_access",
        "https://outlook.office.com/IMAP.AccessAsUser.All",
        "https://graph.microsoft.com/Mail.Send",
    ),
}
_MS_RESURS = {
    "imap": "https://outlook.office.com/IMAP.AccessAsUser.All offline_access",
    "skicka": "https://graph.microsoft.com/Mail.Send offline_access",
}

GILTIGHET_SEKUNDER = 600
_TIDSTAK = 20.0

#: Hur leverantören visas i ytan.
VISNINGSNAMN = {"google": "Google", "microsoft": "Microsoft"}


class Oauthfel(ValueError):
    """Flödet gick inte att slutföra. `kod` är stabil för ytan."""

    def __init__(self, kod: str) -> None:
        super().__init__(kod)
        self.kod = kod


class AvvisadNyckel(Exception):
    """Leverantören avvisade förnyelsenyckeln: inkorgen behöver kopplas om."""


class Leverantorsfel(Exception):
    """Ett fel hos leverantören som kan gå över."""


#: Testerna byter transporten mot en MockTransport.
transport: httpx.AsyncBaseTransport | None = None


def _klient() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=_TIDSTAK, transport=transport)


# -- Klienterna -----------------------------------------------------------------


def klient(lev: str) -> tuple[str, str]:
    """(id, hemlighet) för leverantören: inkorgens egen klient, annars kalenderns."""
    s = get_settings()
    if lev == "google":
        if s.inkorg_google_klient_id and s.inkorg_google_klienthemlighet:
            return s.inkorg_google_klient_id, s.inkorg_google_klienthemlighet
        return s.kalender_google_klient_id, s.kalender_google_klienthemlighet
    if lev == "microsoft":
        if s.inkorg_microsoft_klient_id and s.inkorg_microsoft_klienthemlighet:
            return s.inkorg_microsoft_klient_id, s.inkorg_microsoft_klienthemlighet
        return s.kalender_microsoft_klient_id, s.kalender_microsoft_klienthemlighet
    return "", ""


def tillgangliga() -> list[str]:
    """Leverantörerna med klient-id och hemlighet i miljön, och en publik
    adress att skicka tillbaka till."""
    if not (get_settings().publik_bas_url or "").strip():
        return []
    return [lev for lev in LEVERANTORER if all(klient(lev))]


def omdirigering(lev: str) -> str:
    """Återanropets adress i webben. Samma värde i adressen och i bytet."""
    bas = (get_settings().publik_bas_url or "").strip().rstrip("/")
    if not bas:
        raise Oauthfel("ej_tillganglig")
    return f"{bas}/api/inkorg/aterkomst/{lev}"


# -- Tillståndet ----------------------------------------------------------------


def _nyckel() -> bytes:
    # Härledd, så att signaturen aldrig är samma värde som krypteringsnyckeln.
    return hmac.new(hemligheter._nycklar()[0], b"snajp-inkorg-tillstand", hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _ob64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def verifierare(nonce: str) -> str:
    """PKCE-verifieraren ur tillståndets nonce. Lämnar aldrig backenden."""
    return _b64(hmac.new(_nyckel(), f"pkce|{nonce}".encode(), hashlib.sha256).digest())


def kodutmaning(verif: str) -> str:
    """PKCE S256 (RFC 7636)."""
    return _b64(hashlib.sha256(verif.encode("ascii")).digest())


def signera(data: dict[str, Any]) -> str:
    kropp = _b64(json.dumps(data, separators=(",", ":"), sort_keys=True).encode())
    return f"{kropp}.{_b64(hmac.new(_nyckel(), kropp.encode(), hashlib.sha256).digest())}"


def las_tillstand(tillstand: str, *, tenant_id: str, user_id: str | None, lev: str, nu: float | None = None) -> dict:
    """Tillståndets innehåll när det stämmer för kunden, användaren och
    leverantören och inte gått ut. Kastar Oauthfel."""
    delar = (tillstand or "").split(".")
    if len(delar) != 2:
        raise Oauthfel("ogiltigt_tillstand")
    vantad = _b64(hmac.new(_nyckel(), delar[0].encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(vantad, delar[1]):
        raise Oauthfel("ogiltigt_tillstand")
    try:
        data = json.loads(_ob64(delar[0]))
    except (ValueError, TypeError):
        raise Oauthfel("ogiltigt_tillstand") from None
    if data.get("t") != tenant_id or data.get("l") != lev:
        raise Oauthfel("fel_anvandare")
    if data.get("u") and data.get("u") != (user_id or ""):
        raise Oauthfel("fel_anvandare")
    if int(data.get("g") or 0) < int(nu if nu is not None else time.time()):
        raise Oauthfel("tillstandet_har_gatt_ut")
    return data


def starta(*, tenant_id: str, user_id: str | None, lev: str, syfte: str, adress: str | None = None,
           nu: float | None = None) -> str:
    """Adressen hos leverantören. Kastar Oauthfel."""
    if lev not in tillgangliga():
        raise Oauthfel("ej_tillganglig")
    nonce = secrets.token_urlsafe(18)
    tillstand = signera({
        "n": nonce, "t": tenant_id, "u": user_id or "", "l": lev, "s": syfte,
        "g": int((nu if nu is not None else time.time()) + GILTIGHET_SEKUNDER),
    })
    fraga = {
        "client_id": klient(lev)[0],
        "redirect_uri": omdirigering(lev),
        "response_type": "code",
        "scope": " ".join(BEHORIGHETER[lev]),
        "state": tillstand,
        "code_challenge": kodutmaning(verifierare(nonce)),
        "code_challenge_method": "S256",
    }
    if lev == "google":
        # offline + consent: Google lämnar bara en förnyelsenyckel vid samtycket.
        fraga.update({"access_type": "offline", "prompt": "consent", "include_granted_scopes": "false"})
    else:
        fraga.update({"prompt": "select_account", "response_mode": "query"})
    if adress and "@" in adress:
        fraga["login_hint"] = adress.strip().lower()
    return f"{AUKTORISERING[lev]}?{urlencode(fraga)}"


# -- Nycklarna ------------------------------------------------------------------


@dataclass(frozen=True)
class Nycklar:
    atkomst: str = field(repr=False)
    fornyelse: str | None = field(default=None, repr=False)
    giltig_sekunder: int = 3000
    konto_epost: str | None = None


def _jwt_pastaenden(token: str | None) -> dict[str, Any]:
    """Påståendena i id-token. Ingen signaturkontroll: token kom direkt från
    leverantörens tokenadress över TLS, i svaret på vår egen begäran."""
    try:
        return json.loads(_ob64(str(token).split(".")[1]))
    except Exception:  # noqa: BLE001
        return {}


def _felkod(svar: httpx.Response) -> str:
    try:
        varde = svar.json()
    except ValueError:
        return "okant"
    if isinstance(varde, dict):
        fel = varde.get("error")
        if isinstance(fel, dict):
            fel = fel.get("code") or fel.get("status")
        return str(fel or "okant")[:60]
    return "okant"


async def _token(lev: str, data: dict[str, str]) -> Nycklar:
    klient_id, hemlighet = klient(lev)
    if not (klient_id and hemlighet):
        raise Leverantorsfel("klienten saknas")
    async with _klient() as k:
        svar = await k.post(TOKEN[lev], data={**data, "client_id": klient_id, "client_secret": hemlighet})
    if svar.status_code >= 400:
        kod = _felkod(svar)
        if kod in ("invalid_grant", "unauthorized_client", "interaction_required", "consent_required"):
            raise AvvisadNyckel(kod)
        raise Leverantorsfel(f"token {svar.status_code} {kod}")
    varde = svar.json()
    atkomst = str(varde.get("access_token") or "")
    if not atkomst:
        raise Leverantorsfel("ingen access_token")
    pastaenden = _jwt_pastaenden(varde.get("id_token"))
    epost = pastaenden.get("email") or pastaenden.get("preferred_username") or pastaenden.get("upn")
    return Nycklar(
        atkomst=atkomst,
        fornyelse=varde.get("refresh_token") or None,
        giltig_sekunder=int(varde.get("expires_in") or 3000),
        konto_epost=str(epost).strip().lower() if epost and "@" in str(epost) else None,
    )


async def byt_kod(*, lev: str, kod: str, tillstand: dict) -> Nycklar:
    """Byter koden från återanropet mot nycklar."""
    data = {
        "grant_type": "authorization_code",
        "code": kod,
        "redirect_uri": omdirigering(lev),
        "code_verifier": verifierare(str(tillstand.get("n") or "")),
    }
    if lev == "microsoft":
        data["scope"] = "openid email " + _MS_RESURS["imap"]
    try:
        return await _token(lev, data)
    except AvvisadNyckel:
        raise Oauthfel("nekad_av_leverantoren") from None


# -- Åtkomst för en inkorg ------------------------------------------------------

#: Kortlivade åtkomstnycklar i processen: (förnyelsenyckelns hash, ändamål)
#: → (nyckel, går ut). Pollern läser inkorgen varje minut; utan cachen hade
#: varje varv förnyat hos leverantören.
_CACHE: dict[tuple[str, str], tuple[str, float]] = {}


def hemlighet_for(mailbox: dict) -> dict[str, str]:
    """Radens dekrypterade hemlighet, eller tom vid fel."""
    token = mailbox.get("secret_enc")
    if not token:
        return {}
    try:
        return hemligheter.dekryptera(token)
    except Exception:  # noqa: BLE001 — en oläsbar rad är "saknas", aldrig 500
        return {}


def inloggning_for_inkorg(mailbox: dict) -> str | None:
    """Leverantören en inkorg med app-lösenord kan loggas in hos i stället
    (`google` för Gmail, `microsoft` för Outlook), eller None. Inloggningen på
    samma adress ersätter app-lösenordet (`upsert_mailbox`), och sedan går
    utskicken från adressen. Buddy 2026-12-10: inkorgen var kopplad med
    app-lösenord, kunde bara ta emot svaren, och inget sa vilket steg som saknades."""
    if leverantor_for(mailbox):
        return None
    vard = str(mailbox.get("imap_host") or "").strip().lower()
    lev = next((l for l, p in PROVIDER.items() if p == mailbox.get("provider")), None)
    lev = lev or next((l for l, v in IMAP_VARD.items() if v == vard), None)
    return lev if lev and lev in tillgangliga() else None


def leverantor_for(mailbox: dict) -> str | None:
    """`google` eller `microsoft` för en inkorg kopplad med inloggningen."""
    lev = hemlighet_for(mailbox).get("oauth")
    return lev if lev in LEVERANTORER else None


async def atkomst(mailbox: dict, andamal: str, *, storage: Any = None, tenant_id: str | None = None) -> str:
    """En åtkomstnyckel för inkorgen: `imap` för läsningen, `skicka` för
    utskicket. Kastar AvvisadNyckel (koppla om) och Leverantorsfel.

    Microsoft byter förnyelsenyckel vid varje förnyelse. Den nya sparas på
    raden när `storage` finns, annars dör kopplingen efter 90 dagar."""
    hemlighet = hemlighet_for(mailbox)
    lev = hemlighet.get("oauth")
    fornyelse = hemlighet.get("fornyelse")
    if lev not in LEVERANTORER or not fornyelse:
        raise AvvisadNyckel("ingen förnyelsenyckel")
    nyckel = (hashlib.sha256(fornyelse.encode()).hexdigest(), f"{lev}:{andamal}")
    traff = _CACHE.get(nyckel)
    if traff and traff[1] > time.time() + 60:
        return traff[0]
    data = {"grant_type": "refresh_token", "refresh_token": fornyelse}
    if lev == "microsoft":
        data["scope"] = _MS_RESURS[andamal]
    nycklar = await _token(lev, data)
    _CACHE[nyckel] = (nycklar.atkomst, time.time() + max(60, nycklar.giltig_sekunder))
    if nycklar.fornyelse and nycklar.fornyelse != fornyelse and storage is not None and tenant_id:
        try:
            ny = hemligheter.kryptera({**hemlighet, "fornyelse": nycklar.fornyelse})
            await storage.upsert_mailbox(
                tenant_id, provider=mailbox.get("provider") or PROVIDER[lev], address=mailbox["address"],
                imap_host=mailbox.get("imap_host"), secret_enc=ny, syfte=mailbox.get("syfte") or "support",
            )
            mailbox["secret_enc"] = ny
            _CACHE[(hashlib.sha256(nycklar.fornyelse.encode()).hexdigest(), f"{lev}:{andamal}")] = _CACHE[nyckel]
        except Exception:  # noqa: BLE001 — den gamla nyckeln gäller ännu
            logger.warning("Den nya förnyelsenyckeln för %s gick inte att spara.", mailbox.get("address"))
    return nycklar.atkomst


def glom_cache() -> None:
    """För tester."""
    _CACHE.clear()
