"""Den påhittade kalenderleverantören (planen 2026-12-04, del F steg 6).

För testsviten, `scripts/lokal_stack.py` och förhandsvisningen. Beter sig som
de riktiga där det spelar roll för Snajps kod:

- Inloggningen: adressen leder direkt tillbaka till återanropet med en kod,
  och bytet prövar PKCE (fel verifierare avvisas).
- Förnyelsen byter förnyelsenyckeln varje gång, som Microsoft. Den gamla
  slutar gälla. En avvisad nyckel ger `AvvisadNyckel`.
- Händelserna ligger i minnet, med deltagarens svar, flytt och borttagning
  som ett test kan göra "i kalendern".

Gäller bara där ingen riktig kunddata finns (`leverantor.pahittad_tillaten`).
Ingenting lämnar processen.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .leverantor import AvvisadNyckel, Handelse, Leverantorsfel, Motesbeskrivning, Nycklar, Upptagen, kodutmaning

KONTO = "exempel@kalender.test"
BEHORIGHETER = ("kalender.upptagen", "kalender.egna_handelser")


@dataclass
class _Handelse:
    extern_id: str
    nyckel: str
    start: datetime
    slut: datetime
    deltagare: str
    svar: str = "vantar"
    borttagen: bool = False
    lank: str | None = None
    #: Utskick till deltagaren: inbjudan, flytt, avbokning. Bara för tester.
    utskick: list[str] = field(default_factory=list)


class Pahittad:
    namn = "pahittad"
    behorigheter = BEHORIGHETER

    def __init__(self) -> None:
        self.koder: dict[str, str] = {}
        self.atkomst: dict[str, datetime] = {}
        self.fornyelser: set[str] = set()
        self.aterkallade: list[str] = []
        self.handelser: dict[str, _Handelse] = {}
        #: Upptagna tider. Standard: i morgon 10 till 11 svensk tid, för förhandsvisningen.
        self.upptaget: list[Upptagen] | None = None
        self.antal_fornyelser = 0
        self.nasta_fornyelse_fel: Exception | None = None

    def auktoriseringsadress(self, *, tillstand: str, kodutmaning: str, omdirigering: str) -> str:
        kod = "pahittad-" + secrets.token_urlsafe(12)
        self.koder[kod] = kodutmaning
        return f"{omdirigering}?{urlencode({'code': kod, 'state': tillstand})}"

    def _nya(self, *, konto: bool = False) -> Nycklar:
        atkomst = "pahittad-atkomst-" + secrets.token_urlsafe(16)
        fornyelse = "pahittad-fornyelse-" + secrets.token_urlsafe(16)
        giltig = datetime.now(timezone.utc) + timedelta(hours=1)
        self.atkomst[atkomst] = giltig
        self.fornyelser.add(fornyelse)
        return Nycklar(
            atkomst=atkomst, fornyelse=fornyelse, giltig_till=giltig, behorigheter=BEHORIGHETER,
            konto_epost=KONTO if konto else None,
        )

    async def byt_kod(self, *, kod: str, verifierare: str, omdirigering: str) -> Nycklar:
        utmaning = self.koder.pop(kod, None)
        if utmaning is None or utmaning != kodutmaning(verifierare):
            raise AvvisadNyckel("invalid_grant")
        return self._nya(konto=True)

    async def fornya(self, fornyelse: str) -> Nycklar:
        self.antal_fornyelser += 1
        if self.nasta_fornyelse_fel is not None:
            fel, self.nasta_fornyelse_fel = self.nasta_fornyelse_fel, None
            raise fel
        if fornyelse not in self.fornyelser:
            raise AvvisadNyckel("invalid_grant")
        # Rotation: den gamla förnyelsenyckeln slutar gälla.
        self.fornyelser.discard(fornyelse)
        return self._nya()

    def avvisa_allt(self) -> None:
        """Som när användaren tar bort appens åtkomst hos leverantören."""
        self.atkomst.clear()
        self.fornyelser.clear()

    def lat_atkomsten_ga_ut(self) -> None:
        for nyckel in self.atkomst:
            self.atkomst[nyckel] = datetime.now(timezone.utc) - timedelta(seconds=1)

    async def aterkalla(self, nyckel: str) -> bool:
        self.aterkallade.append(nyckel)
        self.fornyelser.discard(nyckel)
        self.atkomst.pop(nyckel, None)
        return True

    def _krav(self, atkomst: str) -> None:
        giltig = self.atkomst.get(atkomst)
        if giltig is None or giltig <= datetime.now(timezone.utc):
            raise AvvisadNyckel("401")

    async def upptagen(self, atkomst: str, fran: datetime, till: datetime) -> list[Upptagen]:
        self._krav(atkomst)
        if self.upptaget is None:
            from zoneinfo import ZoneInfo

            zon = ZoneInfo("Europe/Stockholm")
            imorgon = (datetime.now(zon) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
            upptaget = [Upptagen(start=imorgon, slut=imorgon + timedelta(hours=1))]
        else:
            upptaget = self.upptaget
        return [u for u in upptaget if u.slut > fran and u.start < till]

    def _ut(self, h: _Handelse) -> Handelse:
        return Handelse(extern_id=h.extern_id, start=h.start, slut=h.slut, borttagen=h.borttagen,
                        deltagarsvar=h.svar, lank=h.lank)

    async def skapa_handelse(self, atkomst: str, mote: Motesbeskrivning) -> Handelse:
        self._krav(atkomst)
        befintlig = next((h for h in self.handelser.values() if h.nyckel == mote.nyckel), None)
        if befintlig is not None:
            return self._ut(befintlig)
        extern_id = "pahittad-" + secrets.token_hex(6)
        lank = f"https://mote.exempel.test/{extern_id}" if mote.form in ("teams", "meet") else None
        h = _Handelse(extern_id=extern_id, nyckel=mote.nyckel, start=mote.start, slut=mote.slut,
                      deltagare=mote.deltagare_epost, lank=lank, utskick=["inbjudan"])
        self.handelser[extern_id] = h
        return self._ut(h)

    async def las_handelse(self, atkomst: str, extern_id: str) -> Handelse | None:
        self._krav(atkomst)
        h = self.handelser.get(extern_id)
        return self._ut(h) if h else Handelse(extern_id=extern_id, borttagen=True)

    async def flytta_handelse(self, atkomst: str, extern_id: str, start: datetime, slut: datetime, tidszon: str) -> Handelse:
        self._krav(atkomst)
        h = self.handelser.get(extern_id)
        if h is None:
            raise Leverantorsfel("404")
        h.start, h.slut = start, slut
        h.utskick.append("flytt")
        return self._ut(h)

    async def stall_in_handelse(self, atkomst: str, extern_id: str) -> None:
        self._krav(atkomst)
        h = self.handelser.get(extern_id)
        if h is not None:
            h.borttagen = True
            h.utskick.append("avbokning")

    # -- Det en människa gör i kalendern (bara tester) --------------------------

    def svara(self, extern_id: str, svar: str) -> None:
        self.handelser[extern_id].svar = svar

    def flytta_i_kalendern(self, extern_id: str, start: datetime, slut: datetime) -> None:
        h = self.handelser[extern_id]
        h.start, h.slut = start, slut

    def ta_bort_i_kalendern(self, extern_id: str) -> None:
        self.handelser[extern_id].borttagen = True
