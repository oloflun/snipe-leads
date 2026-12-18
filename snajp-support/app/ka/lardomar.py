"""Protokollet: lärdomen när en människa tar över (planen 2026-12-13, uppgift 6.3). Ren kod, ingen I/O.

## Varför

Lärslingan (fas 6) jämför vad agenten gjorde med vad en människa sedan gjorde, ärende för ärende.
Varje varv som slutar hos en människa får därför ett protokoll av sig självt (`ka_lardomar`,
migration 225): agentens första bedömning (den låsta, uppgift 6.2), agentens lösning om den hann
göra en, varför en människa tog över (en kod), människans väg (uppgift 6.4), skillnaden på fem
punkter och åtgärden. Ett protokoll per varv, skrivet i samma skrivning som för varvet till ett
av `LARDOMSLAGEN`: i Postgres av utlösaren `ka_lardom_av_varvet`, i minneslagringen av samma
regler här. Det håller alltså också för en skrivning förbi dirigenten.

## Inga kundord

Protokollet bär koder, tal, filnamn, kontrollsummor och ärendenummer, aldrig kundens ord eller
en fri text. Varje text i protokollet är ett ord utan mellanslag ur `TOKEN`
(`bara_tillatet`), och databasen prövar samma sak i sina villkor. Agentens del räknas ur
varvets fasta fält (`agentens_del`), och ett fält i fel form följer inte med. Bär varvets
bedömning eller lösning ändå något annat skrivs protokollet utan dem och märks `bortrensat`: ett
protokoll ska alltid finnas, och en eskalering får aldrig fällas av det.

Människans del (`manniskans_vag`, `skillnad`, `atgard`) skrivs efteråt
(`andra_ka_lardom`), prövad av `kontrollera_falt`.

## Agentens del följer varvet

Så länge varvet står i ett av `LARDOMSLAGEN` räknas agentens del om vid varje skrivning av
varvet, så att ett fält som skrivs efter läget (skuggans utfall för kontrollfrågan, uppgift 6.1)
når protokollet. Bedömningen själv är låst på varvet (migration 224). Människans del rörs aldrig
av varvet.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Mapping

#: Slutlägena där en människa tar över ärendet: dirigenten eskalerade (med sorteringens skäl,
#: ett tak eller en fallen körning), en återställning slogs ihop, en människa stoppade, eller
#: varvet gick i skuggläget och ärendet sköts av en människa från början (uppgift 6.1).
LARDOMSLAGEN: tuple[str, ...] = ("eskalerad", "aterstalld", "stoppad", "skuggad")

#: Skillnaden på fem punkter (underlaget, avsnitt 5.10): diagnosen, spåret, fall eller klass, var
#: det kontrollerades och svaret till kunden. Värdet säger om människan kom fram till samma sak.
SKILLNADENS_PUNKTER: tuple[str, ...] = ("diagnosen", "sparet", "fall_eller_klass", "kontrollerat", "svaret")
SKILLNADENS_VARDEN: tuple[str, ...] = ("samma", "annan")

#: Lärdomen som åtgärd (underlaget, avsnitt 5.10).
ATGARDER: tuple[str, ...] = (
    "regel_i_skillen", "prov_i_facit", "andring_i_produkten", "hjalpartikel", "andring_i_grinden",
)

#: Fälten människans del får skriva. Agentens del skrivs bara av varvet.
LARDOMENS_FALT: tuple[str, ...] = ("manniskans_vag", "skillnad", "atgard")

#: En text i protokollet: en kod, ett filnamn, en kontrollsumma eller ett ärendenummer. Inga
#: mellanslag, högst 200 tecken. Samma regel som villkoren i migration 225.
TOKEN = re.compile(r"[A-Za-z0-9_./@+()\[\]-]{1,200}")
_KOD = re.compile(r"[a-z0-9_]{1,64}")
#: En nyckel i protokollets objekt: en kod, också med versaler (lägets brytare). Samma regel som
#: villkoren i migration 225, så att en nyckel inte kan bära en fri text.
_NYCKEL = re.compile(r"[A-Za-z0-9_]{1,64}")
_SHA256 = re.compile(r"[0-9a-f]{64}")

#: Längsta protokollfält, som json-text i byte (samma tak som migration 225).
TAK_BYTE = 16000
#: Djupet människans väg får ha.
_DJUP = 3
#: Flest värden i en lista i människans väg.
_LISTTAK = 200


def _ar_kod(varde: Any) -> bool:
    return isinstance(varde, str) and _KOD.fullmatch(varde) is not None


def _heltal(varde: Any) -> bool:
    return isinstance(varde, int) and not isinstance(varde, bool)


def bara_tillatet(varde: Any) -> bool:
    """Bär värdet bara det protokollet får bära: sant eller falskt, tal, null och texter ur
    `TOKEN`, i listor och objekt på valfritt djup, med nycklar ur `_NYCKEL`?"""
    if varde is None or isinstance(varde, (bool, int, float)):
        return True
    if isinstance(varde, str):
        return TOKEN.fullmatch(varde) is not None
    if isinstance(varde, list):
        return all(bara_tillatet(x) for x in varde)
    if isinstance(varde, Mapping):
        return all(isinstance(k, str) and _NYCKEL.fullmatch(k) is not None and bara_tillatet(x)
                   for k, x in varde.items())
    return False


def _bytes(varde: Any) -> int:
    return len(json.dumps(varde, ensure_ascii=False, default=str).encode("utf-8"))


def _godtagbart(varde: Any) -> bool:
    """Får agentens fält stå i protokollet: ett objekt (eller null) med bara tillåtna värden, inom taket."""
    if varde is None:
        return True
    return isinstance(varde, Mapping) and bara_tillatet(varde) and _bytes(varde) <= TAK_BYTE


def skal_for(varv: Mapping[str, Any]) -> str:
    """Varför en människa tog över, som en kod: eskaleringens skäl, eller läget självt (stoppad,
    skuggad, och en eskalering utan ett skäl i kodens form)."""
    lage = str(varv.get("lage"))
    if lage in ("eskalerad", "aterstalld") and _ar_kod(varv.get("eskalering")):
        return str(varv["eskalering"])
    return lage


def _koder(varde: Any) -> list[str] | None:
    """Koderna i en lista, i ordning. None när ingen finns (fältet utelämnas då)."""
    ut = [x for x in varde if _ar_kod(x)] if isinstance(varde, list) else []
    return ut or None


def losning(varv: Mapping[str, Any]) -> dict[str, Any] | None:
    """Agentens lösning, om den hann göra en: en ändringsfil (kontrollsumman) eller skuggans utfall.
    Bara grindens och granskarens fasta fält och varvets tal, aldrig ändringens rubrik, text,
    commitrad, diffens rader eller grindens brister. Ett fält utan värde utelämnas."""
    summa = varv.get("andring_sha256")
    skuggan = varv.get("skuggans_utfall")
    if not summa and skuggan is None:
        return None
    grind = varv.get("grind_utslag") if isinstance(varv.get("grind_utslag"), Mapping) else {}
    granskare = varv.get("granskare_utslag") if isinstance(varv.get("granskare_utslag"), Mapping) else {}
    ut: dict[str, Any] = {
        "andring_sha256": summa if isinstance(summa, str) and _SHA256.fullmatch(summa) else None,
        "profil": grind.get("profil") if _ar_kod(grind.get("profil")) else None,
        "vyer": _koder(grind.get("vyer")),
        "grind_godkand": grind.get("godkand") if isinstance(grind.get("godkand"), bool) else None,
        "granskaren": granskare.get("beslut") if _ar_kod(granskare.get("beslut")) else None,
        "granskarens_skal": _koder(granskare.get("skal")),
        "andringsbegaran": varv.get("andringsbegaran") if _heltal(varv.get("andringsbegaran")) else None,
        "granskarvarv": int(varv.get("granskarvarv") or 0),
        "forsok": int(varv.get("forsok") or 0),
        "kostnad_ore": int(varv.get("kostnad_ore") or 0),
        "skuggans_utfall": copy.deepcopy(skuggan) if skuggan is not None else None,
    }
    return {k: v for k, v in ut.items() if v is not None}


def agentens_del(varv: Mapping[str, Any], nummer: str) -> dict[str, Any]:
    """Protokollets fält ur varvet: det utlösaren i migration 225 räknar fram. Bär bedömningen
    eller lösningen något annat än koder och tal skrivs ingen av dem, och `bortrensat` sätts."""
    bedomning = copy.deepcopy(varv.get("bedomning")) if varv.get("bedomning") is not None else None
    los = losning(varv)
    rensat = not (_godtagbart(bedomning) and _godtagbart(los))
    return {
        "nummer": str(nummer),
        "varv": int(varv["varv"]),
        "slutlage": str(varv["lage"]),
        "skal": skal_for(varv),
        "skugga": varv.get("skugga") is True,
        "bedomning": None if rensat else bedomning,
        "losning": None if rensat else los,
        "bortrensat": rensat,
    }


def _vagens_varde(varde: Any, djup: int) -> bool:
    if varde is None or isinstance(varde, bool):
        return True
    if _heltal(varde):
        return varde >= 0
    if isinstance(varde, str):
        return TOKEN.fullmatch(varde) is not None
    if isinstance(varde, list):
        return len(varde) <= _LISTTAK and all(_vagens_varde(x, djup) for x in varde)
    if isinstance(varde, Mapping):
        return djup < _DJUP and all(_ar_kod(k) and _vagens_varde(x, djup + 1) for k, x in varde.items())
    return False


def kontrollera_falt(falt: Mapping[str, Any]) -> None:
    """Människans del (migration 225): bara `LARDOMENS_FALT`. Människans väg är ett objekt med
    koder som nycklar och värden ur koder, tal, filnamn, kontrollsummor och ärendenummer, på högst
    tre nivåer. Skillnaden har bara de fem punkterna med `samma` eller `annan`. Åtgärden är en av
    `ATGARDER`. Allt kan också vara null. Allt annat ger ValueError."""
    okanda = set(falt) - set(LARDOMENS_FALT)
    if okanda:
        raise ValueError(f"Okända fält i protokollet: {sorted(okanda)}")
    vag = falt.get("manniskans_vag")
    if vag is not None:
        if not isinstance(vag, Mapping) or not _vagens_varde(vag, 1) or _bytes(vag) > TAK_BYTE:
            raise ValueError("Människans väg bär bara koder, tal, filnamn och ärendenummer, i ett objekt.")
    skillnad = falt.get("skillnad")
    if skillnad is not None:
        if not isinstance(skillnad, Mapping) or set(skillnad) - set(SKILLNADENS_PUNKTER) \
                or any(x not in SKILLNADENS_VARDEN for x in skillnad.values()):
            raise ValueError("Skillnaden har bara de fem punkterna, med samma eller annan.")
    atgard = falt.get("atgard")
    if atgard is not None and atgard not in ATGARDER:
        raise ValueError(f"Okänd åtgärd: {atgard!r}")
