"""Avsändarens äkthet: har mottagarservern styrkt From-domänen?

Den autonoma supportagenten, uppgift 4.1. Kontrollen låg förut i
svarsmottagningen (`svarsmottagning.fran_styrkt`, beslut 2026-12-06) och
användes bara för svar på leadsutskick. Den bor nu här, så att både
svarsmottagningen och inkorgarnas ingest använder samma regel, och utfallet
sparas med mejlet (`ss_emails.autentisering`, `ss_emails.fran_styrkt`,
migration 221) när brytaren `MEJLINGANG_PA` är på.

## Regeln

Ett mejl räknas som styrkt bara när det översta huvudet Authentication-Results
bär `dmarc=pass` med `header.from` på From-domänen, eller `spf=pass` med
`smtp.mailfrom` på From-domänen eller en domän i samma träd (studs.bolaget.se).
Allt annat, också ett mejl helt utan huvudet och ett där bara DKIM godkänts,
räknas aldrig som styrkt.

Bron från mejl till hjälpsamtal (`kundmejl.py`) har en strängare regel,
`styrkt_for_bron`: `dmarc=pass` med `header.from` på just From-domänen, eller
`dkim=pass` med `header.d` på just From-domänen. Saknar raden `header.d`, som
Gmail (mx.google.com) gör, läses domänen i `header.i`: signaturen är då gjord av
From-domänen eller av dess överdomän. `spf=pass` räcker inte där.
Den regeln avgör också flaggan som sparas med mejlet, eftersom bara bron läser
den. Svarsmottagningen för leadssvar använder `fran_styrkt` som förut.

Bara det översta huvudet läses: det är mottagarserverns eget, och rader längre
ner kan avsändaren ha skrivit själv. Kommentarer inom parentes läses inte. En
rad utan authserv-id är ingen servers. Den som vet vilken server som sätter
huvudet i en viss brevlåda kan ange den (`betrodda`): då räknas bara en översta
rad som den servern skrivit.

## Vad som sparas

Bara den översta raden, utan NUL och klippt till `MAXLANGD` tecken, och
utfallet som sant eller falskt. Ingenting av det skrivs i beslutsloggen.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from ..leads import avsandare as avsandarval

#: Mekanismerna som styrker From-domänen, och vilken egenskap som bär domänen.
STYRKER = {"dmarc": "header.from", "spf": "smtp.mailfrom"}

#: Mekanismerna som styrker From-domänen för bron till hjälpsamtalet (styrkt_for_bron),
#: i den ordning de prövas. DKIM:s egenskap är den signerande domänen.
BRON_STYRKER = ("dmarc", "dkim")

_EGENSKAP = {**STYRKER, "dkim": "header.d"}

#: Längsta översta raden som sparas med mejlet (samma tal som checken i migration 221).
MAXLANGD = 2000


def _oversta(autentisering: Iterable[object] | None) -> str | None:
    for rad in autentisering or []:
        return str(rad)
    return None


def _utan_kommentarer(rad: str) -> str | None:
    """Raden utan kommentarer, som RFC 8601 läser den: en kommentar kan ligga i en
    annan, och ett tecken efter ett omvänt snedstreck räknas inte. None när raden
    bär ett citattecken eller när en kommentar aldrig avslutas: en sådan rad går
    inte att läsa entydigt, och hellre ostyrkt än fel läst."""
    if '"' in rad:
        return None
    ut: list[str] = []
    djup = 0
    i = 0
    while i < len(rad):
        tecken = rad[i]
        if tecken == "\\" and djup:
            i += 2
            continue
        if tecken == "(":
            djup += 1
        elif tecken == ")" and djup:
            djup -= 1
            if not djup:
                ut.append(" ")
        elif not djup:
            ut.append(tecken)
        i += 1
    return None if djup else "".join(ut)


def _egenskap(resten: str, namn: str) -> str | None:
    """Värdet på egenskapen `namn` (header.d, header.i, header.from ...) i ett resultat."""
    v = re.search(rf"(?:^|\s){re.escape(namn)}\s*=\s*([^\s;]+)", resten, re.I)
    return v.group(1) if v else None


def _authserv_id(forsta_delen: str) -> str:
    """Serverns namn: första ordet före första semikolonet (RFC 8601)."""
    ord_ = forsta_delen.split()
    return ord_[0].strip().lower() if ord_ else ""


def _godkanda(
    from_email: object, autentisering: Iterable[object] | None, betrodda: Iterable[str] | None
) -> tuple[str, list[tuple[str, str]]] | None:
    """From-domänen och de godkända resultaten på den översta raden, som par
    (mekanism, domänen egenskapen bär): dmarc med header.from, spf med
    smtp.mailfrom, dkim med header.d (eller domänen i header.i när header.d
    saknas). None när raden inte går att lita på: den
    saknas, går inte att läsa entydigt, saknar authserv-id, är skriven av en
    server som inte är betrodd, eller bär dmarc eller spf mer än en gång.

    `betrodda`: servrarna (authserv-id) som får ha skrivit den översta raden.
    None prövar inte vem som skrev den; en tom mängd godtar ingen."""
    fran = avsandarval.normalisera_adress(from_email)
    topp_ra = _oversta(autentisering)
    if not fran or not topp_ra:
        return None
    doman = fran.rsplit("@", 1)[1]
    topp = _utan_kommentarer(topp_ra)
    if topp is None:
        return None
    delar = topp.split(";")
    if len(delar) < 2 or "=" in delar[0] or not delar[0].strip():
        return None  # utan authserv-id är raden inte en servers
    if betrodda is not None and _authserv_id(delar[0]) not in {str(b).strip().lower() for b in betrodda}:
        return None
    # En mekanism som står mer än en gång avgör inget: servern skriver sitt utfall en gång.
    # DKIM är undantaget: ett mejl kan bära flera signaturer, och servern skriver en rad per signatur.
    mekanismer = [m.group(1).lower() for d in delar[1:] if (m := re.match(r"\s*(dmarc|spf)\s*=", d, re.I))]
    if len(mekanismer) != len(set(mekanismer)):
        return None
    godkanda: list[tuple[str, str]] = []
    for del_ in delar[1:]:
        m = re.match(r"\s*(dmarc|spf|dkim)\s*=\s*([a-z]+)(.*)$", del_, re.I | re.S)
        if not m or m.group(2).lower() != "pass":
            continue
        mekanism = m.group(1).lower()
        v = _egenskap(m.group(3), _EGENSKAP[mekanism])
        # Den signerande domänen (header.d) är en domän, aldrig en adress.
        if v and mekanism == "dkim" and "@" in v:
            continue
        if v is None and mekanism == "dkim":
            # Gmail (mx.google.com) skriver signaturen som header.i, utan header.d. Domänen i i=
            # är d= eller en underdomän till den (RFC 6376 3.5), och servern har prövat det när
            # den skrev pass: är i=-domänen From-domänen är signaturen gjord av From-domänen
            # eller av dess överdomän, samma ägare. Bara en adress med snabel-a räknas.
            i = _egenskap(m.group(3), "header.i")
            if not i or "@" not in i:
                continue
            v = i
        styrkt = avsandarval._idna(v.rsplit("@", 1)[-1]) if v else None
        # En domän utan punkt (en toppdomän ensam) styrker ingenting.
        if styrkt and "." in styrkt:
            godkanda.append((mekanism, styrkt))
    return doman, godkanda


def styrkt_av(
    from_email: object, autentisering: Iterable[object] | None, *, betrodda: Iterable[str] | None = None
) -> str | None:
    """`dmarc` eller `spf` när den mekanismen styrker From-domänen, annars None.

    `betrodda`: servrarna (authserv-id) som får ha skrivit den översta raden.
    None prövar inte vem som skrev den; en tom mängd godtar ingen."""
    utfall = _godkanda(from_email, autentisering, betrodda)
    if utfall is None:
        return None
    doman, godkanda = utfall
    for mekanism, styrkt in godkanda:
        if mekanism not in STYRKER:
            continue
        if styrkt == doman or doman.endswith("." + styrkt) or styrkt.endswith("." + doman):
            return mekanism
    return None


def _dmarc_fail(rad: str) -> bool:
    """Bär raden (utan kommentarer) utfallet dmarc=fail?"""
    return any(re.match(r"\s*dmarc\s*=\s*fail\b", del_, re.I) for del_ in rad.split(";")[1:])


def styrkt_for_bron(
    from_email: object, autentisering: Iterable[object] | None, *, betrodda: Iterable[str] | None = None
) -> str | None:
    """Brons strängare regel (kundmejl.py): `dmarc` när dmarc=pass gäller just
    From-domänen, `dkim` när en godkänd signatur är gjord av just From-domänen
    (header.d), eller, när header.d saknas som hos Gmail, när domänen i header.i
    är just From-domänen (signerad av From-domänen eller dess överdomän), annars
    None. spf=pass räcker aldrig här: SPF styrker bara
    kuvertets domän, som på en delad tjänst kan skilja sig från From. En
    underdomän eller överdomän räknas inte. Samma krav på raden som styrkt_av.
    Säger raden dmarc=fail avgör det: en signatur av just From-domänen ger dmarc=pass
    hos servern, så den raden godtas inte heller med dkim."""
    utfall = _godkanda(from_email, autentisering, betrodda)
    if utfall is None:
        return None
    if _dmarc_fail(_utan_kommentarer(_oversta(autentisering) or "") or ""):
        return None
    doman, godkanda = utfall
    for onskad in BRON_STYRKER:
        if any(mekanism == onskad and styrkt == doman for mekanism, styrkt in godkanda):
            return onskad
    return None


def fran_styrkt(mejl: Any, *, betrodda: Iterable[str] | None = None) -> bool:
    """Har mottagarservern godkänt DMARC eller SPF för From-domänen? Läser
    `mejl.from_email` och `mejl.autentisering` (InboundEmail)."""
    return styrkt_av(
        getattr(mejl, "from_email", None), getattr(mejl, "autentisering", None), betrodda=betrodda
    ) is not None


def att_spara(mejl: Any) -> str | None:
    """Den översta raden som den sparas med mejlet: en rad, utan NUL, högst
    `MAXLANGD` tecken. None när mejlet saknar huvudet."""
    topp = _oversta(getattr(mejl, "autentisering", None))
    if topp is None:
        return None
    rad = " ".join(topp.replace("\x00", "").split())
    return rad[:MAXLANGD] or None
