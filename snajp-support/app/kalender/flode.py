"""Inloggningsflödet mot kalenderleverantören (planen 2026-12-04, del F steg 4).

## Vägen

1. Användaren trycker Koppla kalender. Webben anropar
   `POST /api/kalender/kopplingar/{leverantör}/start` med sessionens
   användare (X-Snajp-User). `starta` sparar ett tillstånd och svarar med
   adressen hos leverantören.
2. Leverantören visar sin samtyckesruta och skickar användaren tillbaka till
   webbens väg `/api/kalender/aterkomst/{leverantör}`, som kräver session och
   lämnar koden och tillståndet vidare till
   `POST /api/kalender/kopplingar/aterkomst`.
3. `aterkomst` prövar tillståndet, byter koden mot nycklar och sparar dem
   krypterade.

## Tillståndet

`<nonce>.<giltig till>.<signatur>`. Signaturen är en HMAC över nonce,
giltighetstid, kund, användare och leverantör, med en nyckel härledd ur
INTEGRATION_NYCKEL. Den binder tillståndet till kunden och användaren som
startade: en annan användare, en annan kund eller en ändrad tid ger en
signatur som inte stämmer. Tillståndet gäller i tio minuter (`GILTIGHET`).

Raden i `kalender_tillstand` bär PKCE-verifieraren, krypterad, och tas bort
när återanropet läser den. Ett tillstånd går alltså inte att använda två
gånger, och verifieraren lämnar aldrig backenden: leverantören får bara
utmaningen (S256).

Klientens hemlighet finns bara i backendens miljö (config.py,
`KALENDER_*_KLIENTHEMLIGHET`).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from ..integrationer import hemligheter
from . import koppling, leverantor

logger = logging.getLogger("snajp-support.kalender.flode")

GILTIGHET = timedelta(minutes=10)


class Tillstandsfel(ValueError):
    """Tillståndet gick inte att godta. `kod` är stabil för ytan."""

    def __init__(self, kod: str) -> None:
        super().__init__(kod)
        self.kod = kod


def _nyckel() -> bytes:
    # Härledd, så att tillståndets signatur aldrig är samma värde som krypteringsnyckeln.
    return hmac.new(hemligheter._nycklar()[0], b"snajp-kalender-tillstand", hashlib.sha256).digest()


def _signatur(nonce: str, giltig: int, tenant_id: str, user_id: str, namn: str) -> str:
    meddelande = f"{nonce}|{giltig}|{tenant_id}|{user_id}|{namn}".encode()
    return base64.urlsafe_b64encode(hmac.new(_nyckel(), meddelande, hashlib.sha256).digest()).rstrip(b"=").decode()[:43]


def signera(nonce: str, giltig_till: datetime, *, tenant_id: str, user_id: str, namn: str) -> str:
    giltig = int(giltig_till.timestamp())
    return f"{nonce}.{giltig}.{_signatur(nonce, giltig, tenant_id, user_id, namn)}"


def las(tillstand: str, *, tenant_id: str, user_id: str, namn: str, nu: datetime) -> str:
    """Nonce ur ett tillstånd som stämmer för kunden, användaren och
    leverantören och inte gått ut. Kastar Tillstandsfel."""
    delar = (tillstand or "").split(".")
    if len(delar) != 3 or not delar[1].isdigit():
        raise Tillstandsfel("ogiltigt_tillstand")
    nonce, giltig, signatur = delar[0], int(delar[1]), delar[2]
    if not hmac.compare_digest(signatur, _signatur(nonce, giltig, tenant_id, user_id, namn)):
        # Fel användare, fel kund, fel leverantör eller ett ändrat tillstånd.
        raise Tillstandsfel("fel_anvandare")
    if giltig < int(nu.timestamp()):
        raise Tillstandsfel("tillstandet_har_gatt_ut")
    return nonce


async def starta(storage: Any, tenant_id: str, *, user_id: str, namn: str, nu: datetime | None = None) -> str:
    """Adressen hos leverantören. Kastar leverantor.EjTillganglig och
    koppling.Kopplingsfel."""
    nu = nu or datetime.now(timezone.utc)
    lev = leverantor.hamta(namn)
    await koppling.kraev_medlem(storage, tenant_id, user_id)
    annan = [
        k for k in await storage.list_kalenderkopplingar(tenant_id, user_id=user_id)
        if k["leverantor"] != namn and k["lage"] == "aktiv"
    ]
    if annan:
        # En kalender per användare: annars vet ingen vilken kalender mötet hamnar i.
        raise koppling.Kopplingsfel("annan_kalender_kopplad")
    omdirigering = leverantor.omdirigering(namn)
    nonce = secrets.token_urlsafe(24)
    verifierare = secrets.token_urlsafe(48)
    giltig_till = nu + GILTIGHET
    await storage.spara_kalendertillstand(
        tenant_id, nonce=nonce, user_id=user_id, leverantor=namn,
        verifierare=hemligheter.kryptera({"v": verifierare}), giltig_till=giltig_till,
    )
    return lev.auktoriseringsadress(
        tillstand=signera(nonce, giltig_till, tenant_id=tenant_id, user_id=user_id, namn=namn),
        kodutmaning=leverantor.kodutmaning(verifierare),
        omdirigering=omdirigering,
    )


def _tid(varde: Any) -> datetime | None:
    if varde in (None, ""):
        return None
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    t = datetime.fromisoformat(str(varde).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


async def aterkomst(
    storage: Any, tenant_id: str, *, user_id: str, namn: str, kod: str, tillstand: str, nu: datetime | None = None
) -> dict[str, Any]:
    """Byter koden mot nycklar och sparar kopplingen. Kastar Tillstandsfel,
    leverantor.EjTillganglig och leverantor.AvvisadNyckel."""
    nu = nu or datetime.now(timezone.utc)
    lev = leverantor.hamta(namn)
    nonce = las(tillstand, tenant_id=tenant_id, user_id=user_id, namn=namn, nu=nu)
    rad = await storage.ta_kalendertillstand(tenant_id, nonce)
    if rad is None:
        raise Tillstandsfel("tillstandet_ar_anvant")
    if str(rad["user_id"]) != str(user_id) or rad["leverantor"] != namn:
        raise Tillstandsfel("fel_anvandare")
    giltig_till = _tid(rad["giltig_till"])
    if giltig_till is None or giltig_till < nu:
        raise Tillstandsfel("tillstandet_har_gatt_ut")
    await koppling.kraev_medlem(storage, tenant_id, user_id)
    verifierare = hemligheter.dekryptera(rad["verifierare"]).get("v", "")
    nycklar = await lev.byt_kod(kod=kod, verifierare=verifierare, omdirigering=leverantor.omdirigering(namn))
    sparad = await koppling.spara(storage, tenant_id, user_id=user_id, namn=namn, nycklar=nycklar)
    logger.info("Kalendern hos %s kopplad för en användare hos %s.", namn, tenant_id)
    return sparad
