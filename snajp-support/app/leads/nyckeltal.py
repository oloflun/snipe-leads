"""Signaler ur bokslut och registerhändelser: det utskicket kan trycka på.

## Varför (Sebbe 2026-12-15)

Ett lead blir starkare när mejlet kan peka på något som hänt hos bolaget. Bokslutet
säger mycket, och åt båda hållen: växer omsättningen utan att personalen gör det
behöver bolaget mer kapacitet, och minskar den, eller pressas marginalen eller
likviditeten, har bolaget inte råd att anställa en säljare till. För Snajp är det
senare inget minus: en agent som tar fram kunder är just det ett pressat bolag har
råd med. En ny adress kan betyda nya lokaler, och då nya abonnemang (Telecom Buddy).

## Regler

* Bara siffror ur bolagets EGET bokslut (`companyAccounts`, inte koncernens) och
  allabolags registerhändelser. Kodernas betydelse är jämförd mot sidans etiketter
  (`sources/allabolag.py`). Inget räknas fram som inte står där.
* Två bokslut jämförs bara när båda är tolvmånadersperioder.
* Varje signal är en mening med siffror, period och källa, så att den går att
  citera ordagrant som belägg (`bedomning.verifierade_belagg`) och visas som den är.
* Tröskelvärdena står i `GRANSER`, inte i koden nedanför.

Per kund: kundvalet `settings.nyckeltalssignaler`, eller målgruppsgrinden, slår på
det. Av som standard.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

GRANSER: dict[str, float] = {
    #: Procentuell förändring av omsättningen som räknas som en signal.
    "omsattning_pct": 10.0,
    #: Under den här omsättningen (tkr) är procenten brus.
    "omsattning_min_tkr": 300.0,
    #: Förändring av antalet anställda: minst så många personer ...
    "anstallda_min_diff": 1.0,
    #: ... och minst så många procent.
    "anstallda_pct": 10.0,
    #: Resultat efter finansnetto som minskat minst så mycket (procent).
    "resultat_pct": 25.0,
    #: Vinstmarginalen sjunker minst så många procentenheter.
    "vinstmarginal_pe": 5.0,
    #: Kassalikviditet under den här nivån (procent) är ansträngd.
    "kassalikviditet_lag": 100.0,
    #: En adressändring räknas så här länge (dagar).
    "adress_dagar": 365.0,
    #: Ett bolag registrerat för högst så här länge sedan (dagar) är nystartat.
    "nystartat_dagar": 730.0,
}

#: allabolags händelsetyper för en adressändring (sedda 2026-12-15).
ADRESSTYPER = ("CONTACT_ADDRESS", "DOMICILE")

#: Signaltyperna, och vilket behov de pekar på (bedömningen och utkasten läser texten).
TYPER = (
    "omsattning_okar",
    "omsattning_minskar",
    "tillvaxt_utan_nyanstallning",
    "anstallda_okar",
    "anstallda_minskar",
    "forlust",
    "resultat_minskar",
    "vinstmarginal_sjunker",
    "anstrangd_likviditet",
    "adressandring",
    "nystartat",
)


@dataclass(frozen=True)
class Signal:
    typ: str
    text: str
    datum: str | None

    def som_dict(self) -> dict[str, Any]:
        return asdict(self)


#: Över så här stor ökning säger procenten inget (första hela körningen med grinden,
#: 2026-12-15: "ökade 19326 %" för ett bolag som knappt omsatte något året innan).
_STOR_OKNING_PCT = 300


def _okning(pct: float, fore: float, nu: float) -> str:
    """"57 % till 16,2 Mkr", eller "från 80 tkr till 15,5 Mkr" när procenten blir orimlig."""
    if pct > _STOR_OKNING_PCT:
        return f"från {_kr(fore)} till {_kr(nu)}"
    return f"{pct:.0f} % till {_kr(nu)}"


def _kr(tkr: float) -> str:
    """5287 tkr → '5,3 Mkr', 840 → '840 tkr'."""
    if abs(tkr) >= 1000:
        return f"{tkr / 1000:.1f} Mkr".replace(".", ",")
    return f"{tkr:.0f} tkr"


def _dec(tal: float) -> str:
    return f"{tal:.1f}".replace(".", ",")


def _pct(nu: float, fore: float) -> float | None:
    if not fore:
        return None
    return 100.0 * (nu - fore) / abs(fore)


def _period(rad: dict[str, Any]) -> str:
    return str(rad.get("period_slut") or "")[:7]


def _jamforbara(bokslut: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    tolv = [b for b in bokslut if b.get("langd") == 12 and b.get("period_slut")]
    if len(tolv) < 2:
        return None
    tolv.sort(key=lambda b: b["period_slut"], reverse=True)
    return tolv[0], tolv[1]


def _dagar_sedan(iso: str | None, idag: date) -> int | None:
    try:
        return (idag - date.fromisoformat(str(iso)[:10])).days
    except (TypeError, ValueError):
        return None


def signaler(fakta: dict[str, Any] | None, *, idag: date | None = None,
             granser: dict[str, float] | None = None) -> list[Signal]:
    """Signalerna ur bolagssidan (allabolag.bolagssida), viktigast först."""
    if not fakta:
        return []
    g = {**GRANSER, **(granser or {})}
    idag = idag or date.today()
    ut: list[Signal] = []
    par = _jamforbara(fakta.get("bokslut") or [])
    if par:
        nu, fore = par
        jmf = f"bokslut {_period(nu)} mot {_period(fore)}"
        datum = nu.get("period_slut")
        oms_nu, oms_fore = nu.get("omsattning_tkr"), fore.get("omsattning_tkr")
        ant_nu, ant_fore = nu.get("anstallda"), fore.get("anstallda")
        oms_pct = None
        if oms_nu is not None and oms_fore is not None and max(oms_nu, oms_fore) >= g["omsattning_min_tkr"]:
            oms_pct = _pct(oms_nu, oms_fore)
        if oms_pct is not None and oms_pct >= g["omsattning_pct"]:
            if ant_nu is not None and ant_fore is not None and ant_nu <= ant_fore:
                ut.append(Signal("tillvaxt_utan_nyanstallning",
                                 f"Omsättningen ökade {_okning(oms_pct, oms_fore, oms_nu)} medan antalet anställda "
                                 f"stod still på {ant_nu:.0f} ({jmf}).", datum))
            else:
                ut.append(Signal("omsattning_okar", f"Omsättningen ökade {_okning(oms_pct, oms_fore, oms_nu)} ({jmf}).",
                                 datum))
        elif oms_pct is not None and oms_pct <= -g["omsattning_pct"]:
            ut.append(Signal("omsattning_minskar",
                             f"Omsättningen minskade {abs(oms_pct):.0f} % till {_kr(oms_nu)} ({jmf}).", datum))
        if ant_nu is not None and ant_fore is not None and ant_fore > 0:
            diff = ant_nu - ant_fore
            pct = _pct(ant_nu, ant_fore) or 0.0
            if abs(diff) >= g["anstallda_min_diff"] and abs(pct) >= g["anstallda_pct"]:
                if diff > 0 and not any(s.typ == "tillvaxt_utan_nyanstallning" for s in ut):
                    ut.append(Signal("anstallda_okar",
                                     f"Antalet anställda ökade från {ant_fore:.0f} till {ant_nu:.0f} ({jmf}).", datum))
                elif diff < 0:
                    ut.append(Signal("anstallda_minskar",
                                     f"Antalet anställda minskade från {ant_fore:.0f} till {ant_nu:.0f} ({jmf}).", datum))
        res_nu, res_fore = nu.get("resultat_efn_tkr"), fore.get("resultat_efn_tkr")
        arets = nu.get("arets_resultat_tkr")
        if arets is not None and arets < 0:
            ut.append(Signal("forlust", f"Årets resultat var en förlust på {_kr(abs(arets))} "
                                        f"(bokslut {_period(nu)}).", datum))
        elif res_nu is not None and res_fore is not None and res_fore > 0:
            res_pct = _pct(res_nu, res_fore)
            if res_pct is not None and res_pct <= -g["resultat_pct"]:
                # "minskade 101 % till -9 tkr" säger inget: ett minus skrivs som en förlust.
                text = (f"Resultatet efter finansnetto gick från {_kr(res_fore)} till en förlust på {_kr(abs(res_nu))}"
                        if res_nu < 0 else
                        f"Resultatet efter finansnetto minskade {abs(res_pct):.0f} % till {_kr(res_nu)}")
                ut.append(Signal("resultat_minskar", f"{text} ({jmf}).", datum))
        vm_nu, vm_fore = nu.get("vinstmarginal"), fore.get("vinstmarginal")
        if vm_nu is not None and vm_fore is not None and vm_fore - vm_nu >= g["vinstmarginal_pe"]:
            ut.append(Signal("vinstmarginal_sjunker",
                             f"Vinstmarginalen sjönk från {_dec(vm_fore)} % till {_dec(vm_nu)} % ({jmf}).",
                             datum))
    senaste = (fakta.get("bokslut") or [{}])[0]
    kl = senaste.get("kassalikviditet")
    if kl is not None and kl < g["kassalikviditet_lag"]:
        ut.append(Signal("anstrangd_likviditet",
                         f"Kassalikviditeten var {kl:.0f} % (bokslut {_period(senaste)}), under 100 %.",
                         senaste.get("period_slut")))
    adress = sorted(
        (h["datum"] for h in fakta.get("handelser") or [] if h.get("typ") in ADRESSTYPER and h.get("datum")),
        reverse=True,
    )
    if adress:
        dagar = _dagar_sedan(adress[0], idag)
        if dagar is not None and 0 <= dagar <= g["adress_dagar"]:
            ut.append(Signal("adressandring",
                             f"Bolaget registrerade en ny adress {adress[0]}, vilket kan betyda nya lokaler.",
                             adress[0]))
    dagar = _dagar_sedan(fakta.get("registrerad"), idag)
    if dagar is not None and 0 <= dagar <= g["nystartat_dagar"]:
        ut.append(Signal("nystartat", f"Bolaget registrerades {fakta['registrerad']}.", fakta["registrerad"]))
    return ut


def som_material(sig: list[Signal], url: str | None) -> str:
    """Researchens rubrik. Raderna står ordagrant, så att de går att citera."""
    if not sig:
        return ""
    return f"## Nyckeltal och registerhändelser (källa: {url or 'allabolag.se'})\n" + "\n".join(
        f"- {s.text}" for s in sig
    )


def utan_dubbletter(matta: list[str], modellens: list[str]) -> list[str]:
    """De mätta signalerna först, sedan modellens som inte säger samma sak.

    Modellen skrev om de mätta raderna med egna ord ("Antalet anställda ökade
    från 5 till 8 enligt bokslutet"), så två rader sa samma sak (första hela
    körningen med grinden, development 2026-12-15). En rad av modellen vars
    siffror alla redan står i en mätt rad är en upprepning."""
    import re

    def tal(text: str) -> set[str]:
        return {t.lstrip("0") or "0" for t in re.findall(r"\d+", text)}

    ut = list(dict.fromkeys(matta))
    for rad in dict.fromkeys(modellens):
        egna = tal(rad)
        if rad in ut or (len(egna) >= 2 and any(egna <= tal(m) for m in matta)):
            continue
        ut.append(rad)
    return ut

