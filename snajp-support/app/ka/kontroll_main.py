"""Kontrollen i main (planen 2026-12-13, uppgift 8.2b). Ren kod, ingen I/O.

## Varför

Supportskillens grundregel: ett ärende är löst när det stämmer för kunden i main, i kundens vy
och kundens läge. Rättat i development är ett mellanbesked. Veckans vanligaste fel var att säga
klart i det första läget. Därför sätter dirigenten kundens status `i_main` ("Ute i Snajp") bara
ur läget `kontroll_main`, och bara när villkoren här håller. De är skillens fem punkter under
"Kontroll innan du säger klart", som villkor i kod och inte som en uppmaning, och ett sjätte som
de fem förutsätter: att det granskaren ser är main med rättningen i.

## Villkoren

- `driftsatt`: miljön granskaren ser är byggd ur main, och versionen som körs innehåller
  ihopslagningen (dirigenten läser det, `Dirigent._driftsatt_i_main`).
- `sett`: granskaren har sett kundens sida i main, i kundens vy och läge, på bred skärm och i
  telefon, och ser inte längre det kunden beskrev (`stammer_med_kunden` är `nej`), utan fel på
  sidan och utan anrop som föll (`sidfel` noll, `svarsfel` tom). Bara en rapport räknas, aldrig
  en överlämning.
- `las`: de lås i miljön som rör ärendet är på i main och gick att läsa (uppgift 2.5). Ett lås
  som är av hade lämnat ärendet till en människa i sorteringen; här prövas det igen i main.
- `andra_kunder`: samma läge hos andra kunder är räknat, och ingen annan kund delar det. Delar
  någon det står frågan om dem på kortet i stället för att ärendet sägs klart.
- `svaret`: svaret till kunden går att ge i skillens ordning. Ingen fråga står obesvarad (kundens
  status står kvar i `i_development`, ingen har bytt den), och klickvägen finns: ärendets sida är
  en sökväg. Var rättningen gäller säger statusen själv ("Ute i Snajp").
- `kunskapen`: beskedet i produkten säger nästa steg (granskarens `besked_utan_nasta_steg` är
  falskt), och artikeln är uppdaterad: kunskapsfilen är ihopslagen, eller prövad som obehövlig
  (ingen kunskapsfil, och kodgranskarens ja utan skälet `kunskap_saknas`, uppgift 5.5). En
  kunskapsfil som väntar, stängdes eller föll står som en öppen fråga på kortet.

Ett villkor som inte går att pröva är falskt. Hellre en människa för mycket än ett "Ute i Snajp"
som inte stämmer.

## Brytaren

`KA_MAIN_PA` är av som standard. Av: kundens ja slutar i `lost` med `i_development`, som förut.
Brytaren hör hemma i miljön där kunderna är (main): i en annan miljö håller `driftsatt` aldrig,
och ärendet går till en människa.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

#: Villkoren i den ordning kortet visar dem. Varje villkor har en text i webben
#: (`lib/admin/sprak.ts`, `frOvMain_<villkor>`).
VILLKOR: tuple[str, ...] = ("driftsatt", "sett", "las", "andra_kunder", "svaret", "kunskapen")
#: Fälten kontrollens utfall får bära på varvet (`ka_varv.main_kontroll`, migration 226).
UTFALLETS_FALT: tuple[str, ...] = ("utfall", *VILLKOR, "delas_av")
#: Grenen miljön ska vara byggd ur för att det granskaren ser ska vara main.
MAINS_GREN = "main"

_SHA = re.compile(r"^[0-9a-f]{40}$")
#: Ärendets sida är en sökväg utan frågedel (samma form som `granskare/granskning.py`).
_SOKVAG = re.compile(r"^/(?!/)[^\s?#]*$")


def main_pa(settings: Any) -> bool:
    """Är kontrollen i main påslagen? Bara ett uttryckligt sant räknas."""
    return getattr(settings, "ka_main_pa", False) is True


def ar_sha(varde: Any) -> bool:
    return isinstance(varde, str) and bool(_SHA.match(varde))


def miljons_version(settings: Any) -> str | None:
    """Versionen som körs i den här miljön, om miljön är byggd ur main. Railway sätter
    `RAILWAY_GIT_BRANCH` och `RAILWAY_GIT_COMMIT_SHA` för en tjänst som driftsätts ur GitHub.
    None när miljön är byggd ur en annan gren eller versionen saknas."""
    gren = str(getattr(settings, "railway_git_branch", "") or "").strip()
    version = str(getattr(settings, "railway_git_commit_sha", "") or "").strip().lower()
    return version if gren == MAINS_GREN and ar_sha(version) else None


def _ordbok(varde: Any) -> Mapping[str, Any]:
    return varde if isinstance(varde, Mapping) else {}


def sett(granskning: Mapping[str, Any] | None) -> bool:
    """Har granskaren sett kundens sida i main, i båda vyerna, utan det kunden beskrev?"""
    if not isinstance(granskning, Mapping) or granskning.get("utfall") != "rapport":
        return False
    rad = _ordbok(granskning.get("rapport"))
    bilder = rad.get("bilder") if isinstance(rad.get("bilder"), list) else []
    sidfel = rad.get("sidfel")
    # Ett anrop som föll på sidan är ett fel som sidfelet (samma som `granskare/spar.py`): ett
    # anrop som inte går att läsa som en lista räknas som fel.
    svarsfel = rad.get("svarsfel", [])
    return (
        {"bred", "telefon"} <= set(bilder)
        and rad.get("stammer_med_kunden") == "nej"
        and isinstance(sidfel, int) and not isinstance(sidfel, bool) and sidfel == 0
        and isinstance(svarsfel, list) and not svarsfel
    )


def las(lage: Mapping[str, Any] | None) -> bool:
    """Är låsen som rör ärendet på i main, och gick de att läsa?"""
    lage = _ordbok(lage)
    olast = lage.get("kunde_inte_lasas") if isinstance(lage.get("kunde_inte_lasas"), list) else []
    if "las" in olast or not isinstance(lage.get("las"), Mapping):
        return False
    return all(v == "pa" for v in lage["las"].values())


def andra_kunder(delas_av: Any) -> bool:
    """Är samma läge hos andra kunder räknat, och delar ingen annan kund det?"""
    return isinstance(delas_av, int) and not isinstance(delas_av, bool) and 0 < delas_av <= 1


def svaret(arende: Mapping[str, Any] | None) -> bool:
    """Går svaret att ge i skillens ordning: ingen fråga obesvarad och en klickväg att visa?"""
    arende = _ordbok(arende)
    return arende.get("status") == "i_development" and bool(_SOKVAG.match(str(arende.get("sida") or "")))


def kunskapen(granskning: Mapping[str, Any] | None, varv: Mapping[str, Any] | None) -> bool:
    """Säger beskedet nästa steg, och är artikeln uppdaterad eller prövad som obehövlig?"""
    if not isinstance(granskning, Mapping) or granskning.get("utfall") != "rapport":
        return False
    if _ordbok(granskning.get("rapport")).get("besked_utan_nasta_steg") is not False:
        return False
    varv = _ordbok(varv)
    kunskap = varv.get("kunskap")
    if isinstance(kunskap, Mapping):
        return kunskap.get("lage") == "ihopslagen"
    utslag = _ordbok(varv.get("granskare_utslag"))
    skal = utslag.get("skal") if isinstance(utslag.get("skal"), list) else []
    return utslag.get("beslut") == "ja" and "kunskap_saknas" not in skal


def villkor(
    *,
    driftsatt: bool,
    granskning: Mapping[str, Any] | None,
    lage: Mapping[str, Any] | None,
    delas_av: Any,
    arende: Mapping[str, Any] | None,
    varv: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Kontrollens utfall: varje villkor sant eller falskt, hur många kunder som delar läget, och
    `utfall` som är `ja` bara när alla villkor håller. Bara koder, sant eller falskt och tal: det
    sparas på varvet och står på kortet."""
    ut: dict[str, Any] = {
        "driftsatt": driftsatt is True,
        "sett": driftsatt is True and sett(granskning),
        "las": las(lage),
        "andra_kunder": andra_kunder(delas_av),
        "svaret": svaret(arende),
        "kunskapen": kunskapen(granskning, varv),
    }
    ut["delas_av"] = delas_av if isinstance(delas_av, int) and not isinstance(delas_av, bool) and delas_av >= 0 else 0
    ut["utfall"] = "ja" if haller(ut) else "nej"
    return ut


def haller(utfall: Mapping[str, Any] | None) -> bool:
    """Håller alla villkor? Ett villkor som saknas håller inte."""
    utfall = _ordbok(utfall)
    return all(utfall.get(namn) is True for namn in VILLKOR)
