"""Målgruppsgrinden: hårda uteslutningar på registerdata, FÖRE Jev och Gemini.

## Varför (Sebbe 2026-12-15)

Iris levererade SR Energy AB som lead: ett vindkraftsbolag med 29 anställda i en
koncern på 17 bolag, ägt av Stena Adactum (investmentbolag) med pensionsbolag som
delägare. Inget säljdrivet flöde, ingen kundtjänst, och besluten fattas centralt.
Snajps behovskrav ("ett riktigt företag som behöver kunder") släppte igenom det,
eftersom varje verksamt bolag uppfyller det. Ett tak på 50 anställda hade inte
räckt: det som fäller SR Energy är branschen (SNI 35), koncernen och ägaren.

## Vad grinden prövar, i kod och bara på känd data

1. Antal anställda över `anstallda_max` (50).
2. Koncern med fler än `koncern_max_bolag` bolag (5), eller utländskt moderbolag.
   "Ingår i en koncern" räcker INTE: de flesta svenska småbolag ägs via ägarens
   holdingbolag (Account i Mölndal AB, 4 anställda, koncern på 2 bolag).
3. Ägt av ett bolag som självt är finans, fond, försäkring eller pension (SNI-
   prefixen i `AGARE_SNI`), eller som ingår i en stor koncern (Stena Adactum: 66.190,
   219 bolag). Allabolags ägarlista är ofullständig (för SR Energy står bara Stena
   Adactum, inte AMF, Alecta eller KLP): den kan bara fälla, aldrig godkänna.
4. Huvudbranschen (FÖRSTA SNI-koden) i `SNI_UTESLUT`. Bara den första: ett
   elinstallationsbolag kan ha 64.994 som andra kod (Enermont AB, uppmätt).
5. Offentliga aktörer och föreningar fälls redan av `offentlig.py` (orgnr,
   bolagsform, namn); SNI 93.12 och 94 fångar föreningar som registrerats som bolag.

Varje SNI-kod i listorna är sedd i allabolags data 2026-12-15 (koden står inom
parentes). allabolag visar SNI 2025 ("69201 Redovisning och bokföring;
skatterådgivning"), inte 2007 som `sni.py`. SNI 84 (offentlig förvaltning) står inte
här: ingen sådan kod hittades i registret, och myndigheter fälls på orgnr.

## Okänt fäller aldrig, men flaggas

Saknas antalet anställda (allabolag visar "1-4" eller inget) eller gick bolagssidan
inte att läsa, flaggas leadet `okand_storlek` / `okant_agande`. Bedömningen ger det
högst nivå B och rangordningen lägger det sist. Ingenting gissas fram.

## Per kund

Grinden är ett kundval (`settings.malgruppsgrind`, `profil.kundval`), avstängt som
standard. I dag bara på för Snajp (`scripts/snajp_malgrupp.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: Standardgränserna. Kundens val i `settings.malgruppsgrind` går före.
STANDARD: dict[str, Any] = {
    "aktiv": False,
    "anstallda_max": 50,
    "koncern_max_bolag": 5,
    "utlandsk_moder": True,
}

#: Huvudbransch som fäller, som SNI-prefix (siffror, utan punkt). Inom parentes:
#: koder sedda i allabolags data 2026-12-15.
SNI_UTESLUT: dict[str, str] = {
    "35": "el, gas, värme och kyla (35110, 35120, 35140, 35150, 35210, 35300)",
    "64": "finansiella tjänster, holding och värdepapper (64212, 64993, 64994)",
    "65": "försäkring och pension (65120, 65300)",
    "661": "stödtjänster till finans (66190)",
    "663": "fondförvaltning (66301)",
    "68204": "bostadsrättsförening (68204)",
    "701": "huvudkontor (70100)",
    "9312": "idrottsförening (93120)",
    "94": "intresseorganisation eller förening (94112, 94990)",
}

#: En ägare med huvudbransch här är fond, försäkring, pension eller investment.
#: 64.2 (holding) och 64.99 står INTE här: ägarens eget holdingbolag har ofta just
#: de koderna. Ägarens koncernstorlek fångar de stora.
AGARE_SNI: dict[str, str] = {
    "643": "fond",
    "65": "försäkring eller pension",
    "661": "investment- eller finansbolag",
    "663": "fondförvaltare",
}

#: Flaggorna bedömningen och rangordningen läser.
OKAND_STORLEK = "okand_storlek"
OKANT_AGANDE = "okant_agande"


@dataclass
class Utslag:
    """`skal` = varför bolaget fälls (None = släpps). `flaggor` = det som var okänt."""

    skal: list[str] = field(default_factory=list)
    flaggor: list[str] = field(default_factory=list)

    @property
    def fallt(self) -> bool:
        return bool(self.skal)

    def text(self) -> str | None:
        return "Målgrupp: " + "; ".join(self.skal) + "." if self.skal else None


def _heltal(v: object) -> int | None:
    if isinstance(v, bool):
        return None
    try:
        tal = int(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return tal if tal >= 0 else None


def normalisera(raw: object) -> dict[str, Any] | None:
    """Kundvalet i vår form, eller None när grinden inte är på. Förlåtande:
    okända nycklar tas bort och ett trasigt tal blir standardvärdet."""
    if raw is True:
        raw = {"aktiv": True}
    if not isinstance(raw, dict) or raw.get("aktiv") is not True:
        return None
    ut = dict(STANDARD)
    ut["aktiv"] = True
    for nyckel in ("anstallda_max", "koncern_max_bolag"):
        tal = _heltal(raw.get(nyckel))
        if tal is not None:
            ut[nyckel] = tal
    if isinstance(raw.get("utlandsk_moder"), bool):
        ut["utlandsk_moder"] = raw["utlandsk_moder"]
    return ut


def _siffror(kod: object) -> str:
    return re.sub(r"\D", "", str(kod or ""))


def _prefix(kod: object, lista: dict[str, str]) -> str | None:
    s = _siffror(kod)
    return next((p for p in sorted(lista, key=len, reverse=True) if s and s.startswith(p)), None)


def sni_traff(kod: object) -> str | None:
    """Prefixet i SNI_UTESLUT som koden faller under, annars None."""
    return _prefix(kod, SNI_UTESLUT)


def _visa_sni(kod: str) -> str:
    s = _siffror(kod)
    return f"{s[:2]}.{s[2:]}" if len(s) > 2 else s


def prova(
    fakta: dict[str, Any] | None,
    konfig: dict[str, Any],
    *,
    kandidat: dict[str, Any] | None = None,
    agare: list[dict[str, Any]] | None = None,
) -> Utslag:
    """Grindens utslag för ett bolag. `fakta` = allabolag.bolagssida (None när sidan
    inte gick att läsa), `kandidat` = sökträffen (dess antal anställda används när
    sidan saknar det), `agare` = bolagssidorna för ägarbolagen som hämtades."""
    ut = Utslag()
    k = kandidat or {}
    hi = konfig.get("anstallda_max")

    # 1. Storlek: sidans tal, annars sökträffens, annars intervallet.
    antal = _heltal((fakta or {}).get("anstallda"))
    if antal is None:
        antal = _heltal(k.get("anstallda"))
    intervall = (fakta or {}).get("anstallda_intervall")
    if hi is not None:
        if antal is not None:
            if antal > hi:
                ut.skal.append(f"över {hi} anställda ({antal})")
        elif intervall and int(intervall[0]) > hi:
            ut.skal.append(f"över {hi} anställda ({intervall[0]}–{intervall[1]})")
        elif not (intervall and int(intervall[1]) <= hi):
            ut.flaggor.append(OKAND_STORLEK)

    if fakta is None:
        ut.flaggor.append(OKANT_AGANDE)
        return ut

    # 4. Huvudbranschen.
    sni = fakta.get("sni") or []
    if sni:
        forsta = sni[0]
        prefix = sni_traff(forsta.get("kod"))
        if prefix:
            ut.skal.append(f"SNI {_visa_sni(forsta['kod'])} {forsta.get('titel') or SNI_UTESLUT[prefix]}".strip())

    # 2. Koncernen.
    koncern = fakta.get("koncern") or {}
    antal_bolag = _heltal(koncern.get("antal_bolag"))
    maxbolag = konfig.get("koncern_max_bolag")
    if antal_bolag is not None and maxbolag is not None and antal_bolag > maxbolag:
        ut.skal.append(f"ingår i koncern ({antal_bolag} bolag)")
    land = str(koncern.get("moderbolag_land") or "").upper()
    if konfig.get("utlandsk_moder") and land and land != "SE":
        ut.skal.append(f"utländskt moderbolag ({koncern.get('moderbolag') or land})")

    # 3. Ägarna som är bolag (bara de som gick att läsa).
    for a in agare or []:
        namn = a.get("namn") or "ägarbolaget"
        a_sni = (a.get("sni") or [{}])[0].get("kod")
        typ = AGARE_SNI.get(_prefix(a_sni, AGARE_SNI) or "")
        a_bolag = _heltal((a.get("koncern") or {}).get("antal_bolag"))
        if typ:
            ut.skal.append(f"ägs av {namn} ({typ}, SNI {_visa_sni(a_sni)})")
        elif a_bolag is not None and maxbolag is not None and a_bolag > maxbolag:
            ut.skal.append(f"ägs av {namn}, del av koncern med {a_bolag} bolag")
    return ut


#: Högst så många ägarbolag slås upp per bolag: varje uppslag är en sidhämtning.
MAX_AGARE = 2


async def prova_bolag(orgnr: object, konfig: dict[str, Any], *, kandidat: dict[str, Any] | None = None
                      ) -> tuple[Utslag, dict[str, Any] | None]:
    """Hämtar bolagssidan (och högst MAX_AGARE ägarbolags sidor) och prövar grinden.
    Gratis sidhämtningar, cachade per kund; inget modellanrop. Kastar aldrig."""
    from .sources import allabolag

    fakta = await allabolag.bolagssida(orgnr) if orgnr else None
    agare = []
    if fakta:
        for a in (fakta.get("agare_bolag") or [])[:MAX_AGARE]:
            sida = await allabolag.bolagssida(a.get("orgnr"))
            if sida:
                agare.append({**sida, "namn": a.get("namn") or sida.get("namn")})
    return prova(fakta, konfig, kandidat=kandidat, agare=agare), fakta


def flaggtext(flaggor: list[str]) -> str:
    delar = []
    if OKAND_STORLEK in flaggor:
        delar.append("okänd storlek")
    if OKANT_AGANDE in flaggor:
        delar.append("okänt ägande")
    return "/".join(delar)
