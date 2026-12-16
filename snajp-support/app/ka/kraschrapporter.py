"""Systemets kraschrapporter hos dirigenten (planen 2026-12-13, uppgift 8.4). Ren kod, ingen I/O.

Dirigenten tar kundens ärenden. Den här regeln säger vilka av systemets egna ärenden den också
tar, och hur. Brytaren är `KA_KRASCHRAPPORTER_PA`, av som standard i varje miljö. Planens ordning
för påslagningen är först appens egna kraschrapporter, sedan kundernas ärenden, och först
`development`, sedan `main` (checklistan i `DEPLOY.md`).

## Vilka som tas

Bara appens egna kraschrapporter, de som `felrapport.rapportera` skapar: källan `system`, ingången
`system`, rapportören `felrapport.FELRAPPORTOR` och plattformens arbetsyta och slugg. Därtill:

* kraschens spår finns (uppgift 2.7, bara med `GRANSKARE_PA` på): utan spår har agenten ingenting
  att utgå från;
* ärendet har felrapporteringens fasta form, rad för rad (`_las`). En rad som felrapporteringen
  aldrig skriver gör att ärendet inte tas;
* källan är webben eller webbens server. En krasch i backenden (`api`) tas bara med
  backendspåret på (`KA_BACKEND_PA`, uppgift 5.1), och går då den vägen: en människa slår ihop;
* ärendet är öppet och inget adminbesök.

**Tas aldrig:** en demoförfrågan (`demoforfragan.far_lamnas_till_agent`), ett stoppat utskick
(`stoppat_utskick.ar_stoppat_utskick`), och alla andra systemärenden: klassens och beskedets,
de proaktiva kontrollernas, synkens, testlägets och svarsmottagningens. De prövas uttryckligen
här, utöver att rapportören måste vara felrapporteringens, så att en ändring av den ena regeln
aldrig ensam släpper in dem.

## I vilken ordning

Kundens ärenden först, äldst först som förut. Därefter kraschrapporterna: den som kommit flest
gånger först (felrapporteringen skriver en händelse `fel` för varje ny gång samma fel kommer), sedan
den äldsta. Plattformen räknas som en kund för taket: högst `dirigent.TAK_PER_KUND_DYGN` nya
kraschrapporter per svensk kalenderdag.

## Hur den går genom flödet

* **Ingen sortering.** Granskaren startas inte: det finns ingen kundsida att se, och spåret är
  beviset. Agentens första bedömning (uppgift 6.2) är spåret `rattning`, eller `backend` för en
  krasch i backenden.
* **Underlaget skrivs av kod** (`underlag_for`), utan modell: ärendet bär ingen kundtext, bara
  felrapporteringens fasta rader. Vilken kund kraschen först drabbade och backendens referens
  följer aldrig med. Fälten håller underlagets tak (`underlag.TAK`).
* **Ingen slutkontroll** (uppgift 8.1b): den jämför kundens vy med kundens ord, och här finns
  ingen kund. En ihopslagen rättning går till `hos_kunden`.
* **Löst är när kraschen inte kommer igen.** Ingen kund svarar. Kommer samma fel igen efter
  ihopslagningen (en ny händelse `fel`) är det som kundens "inte riktigt": ett nytt varv inom
  varvtaket. Har det inte kommit igen på `tillstand.SVARSTID` (sju dagar) är det som kundens ja:
  `lost`.

En kraschrapport som redan har ett varv drivs vidare när brytaren slås av, så att inget varv står
kvar längre än sin tidsgräns. Inga nya tas.

## Bara kraschrapporterna

Planens första steg tar kraschrapporterna innan kundens ärenden. `KA_BARA_KRASCHRAPPORTER` (av som
standard) gör det möjligt: med den på tar dirigenten inga nya kundärenden. Ett kundärende som redan
har ett varv drivs vidare till slutet, av samma skäl som ovan.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from .. import felrapport
from . import tillstand, underlag

#: Källorna en kraschrapport kan ha, och kategorin underlaget får. `api` är backenden.
KATEGORI_FOR_KALLA: dict[str, str] = {"webb": "granssnitt", "webbserver": "granssnitt", "api": "backend"}
#: Källornas namn i underlaget, med ord som underlagets kontroll känner.
_KALLANS_NAMN: dict[str, str] = {"webb": "webbläsaren", "webbserver": "webbens server", "api": "backenden"}

_KALLA = re.compile(r"Källa: (webb|webbserver|api)")
_KOD = re.compile(r"Felkod: (?:([45]\d\d)|ingen \(felet uppstod innan ett svar fanns\))")
_VAG = re.compile(r"Väg: (?:(GET|POST|PUT|PATCH|DELETE) )?(/\S{0,300})")
_SORT = re.compile(r"Sort: ([A-Za-z0-9_.-]{1,60})")
_REFERENS = re.compile(r"Referens \(sök på den i loggen\): (\S{1,64})")
_KUND = re.compile(r"Först hos kund: ([a-z0-9][a-z0-9-]{0,99})")
_SPARETS_RUBRIK = "Spår (innerst först):"
_SLUTRAD = "Användaren har fått beskedet att felet är skickat till supporten."


def pa(settings: Any) -> bool:
    """Är regeln på (`KA_KRASCHRAPPORTER_PA`)? Bara ett uttryckligt ja räknas."""
    return getattr(settings, "ka_kraschrapporter_pa", False) is True


def bara_kraschrapporter(settings: Any) -> bool:
    """Tar dirigenten bara kraschrapporter (`KA_BARA_KRASCHRAPPORTER`)? Planens första steg i
    påslagningen: inga nya kundärenden, de som redan har ett varv drivs vidare. Bara ett uttryckligt
    ja räknas."""
    return getattr(settings, "ka_bara_kraschrapporter", False) is True


def ar_kraschrapport(arende: Mapping[str, Any]) -> bool:
    """Är ärendet en av appens egna kraschrapporter (felrapporteringens identitet)? Säger inget om
    formen: den prövar `far_tas`."""
    return (
        arende.get("kalla") == "system"
        and (arende.get("ingang") or "system") == "system"
        and str(arende.get("rapportor_user_id") or "") == felrapport.FELRAPPORTOR
        and str(arende.get("kund_workspace_id") or "") == felrapport.PLATTFORMENS_ARBETSYTA
        and arende.get("kund_tenant_slug") == felrapport.PLATTFORMENS_SLUG
    )


def _aldrig(arende: Mapping[str, Any]) -> bool:
    """Systemärendena som aldrig tas, prövade var för sig (se modulens beskrivning)."""
    from ..demoforfragan import far_lamnas_till_agent
    from ..leads.stoppat_utskick import ar_stoppat_utskick

    return not far_lamnas_till_agent(dict(arende)) or ar_stoppat_utskick(dict(arende))


def _las(arende: Mapping[str, Any]) -> dict[str, Any] | None:
    """Felrapporteringens fasta rader (`felrapport._hande`), eller None när en rad inte har sin
    form. Ger källan, felkoden, metoden, vägen, sorten, kunden och spårets rader."""
    rader = str(arende.get("hande") or "").split("\n")
    ut: dict[str, Any] = {"kod": None, "metod": None, "sort": None, "referens": None, "kund": None, "spar": []}
    i = 0

    def nasta(monster: re.Pattern[str]) -> re.Match[str] | None:
        nonlocal i
        m = monster.fullmatch(rader[i]) if i < len(rader) else None
        if m:
            i += 1
        return m

    for namn, monster in (("kalla", _KALLA), ("kod", _KOD), ("vag", _VAG)):
        m = nasta(monster)
        if m is None:
            return None
        if namn == "kalla":
            ut["kalla"] = m[1]
        elif namn == "kod":
            ut["kod"] = int(m[1]) if m[1] else None
        else:
            ut["metod"], ut["vag"] = m[1], m[2]
    if felrapport.ren_vag(ut["vag"]) != ut["vag"]:
        return None
    if m := nasta(_SORT):
        ut["sort"] = m[1]
    if m := nasta(_REFERENS):
        ut["referens"] = m[1]
    if m := nasta(_KUND):
        ut["kund"] = m[1]
    if i < len(rader) and rader[i] == _SPARETS_RUBRIK:
        i += 1
        while i < len(rader) and rader[i].startswith("  "):
            rad = rader[i][2:]
            if felrapport.ren_spar(rad) != rad:
                return None
            ut["spar"].append(rad)
            i += 1
    if i < len(rader) and rader[i] == _SLUTRAD:
        i += 1
    return ut if i == len(rader) else None


def kund_ur(arende: Mapping[str, Any]) -> str | None:
    """Sluggen för kunden kraschen först drabbade, för läckkontrollen (uppgift 8.5). Den når aldrig
    underlaget."""
    falt = _las(arende) if ar_kraschrapport(arende) else None
    return falt["kund"] if falt else None


def grindens_text(arende: Mapping[str, Any]) -> str:
    """Det grinden prövar ändringen mot för en kraschrapport (`dirigent._arendetext`): kunden
    kraschen först drabbade och backendens referens. Inte vägen, sorten eller spåret: dem bär
    rättningen med rätta, och de är appens egna ord, inte kundens. Felrapporteringens egna namn
    (rapportören och plattformens slugg) är inte heller kundens."""
    falt = _las(arende) if ar_kraschrapport(arende) else None
    return "\n".join(v for v in ((falt or {}).get("kund"), (falt or {}).get("referens")) if v)


def far_tas(arende: Mapping[str, Any], *, backend_pa: bool) -> bool:
    """Får dirigenten ta kraschrapporten? Se modulens beskrivning, Vilka som tas."""
    if not ar_kraschrapport(arende) or _aldrig(arende):
        return False
    if arende.get("status") == "stangd" or arende.get("besok_av_admin"):
        return False
    falt = _las(arende)
    if falt is None or not falt["spar"]:
        return False
    return falt["kalla"] != "api" or backend_pa


def ganger(arende: Mapping[str, Any]) -> int:
    """Hur många gånger felet kommit: första gången, och en händelse `fel` för varje gång till."""
    return 1 + sum(1 for h in arende.get("handelser") or [] if h.get("typ") == "fel" and h.get("aktor") == "system")


def ordning(arenden: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Kraschrapporterna i den ordning dirigenten tar dem: flest gånger först, sedan den äldsta."""
    def nar(a: Mapping[str, Any]) -> float:
        tid = tillstand._tid(a.get("created_at"))
        return tid.timestamp() if tid else float("inf")

    return sorted(arenden, key=lambda a: (-ganger(a), nar(a)))


def kom_igen(arende: Mapping[str, Any], *, sedan: Any) -> bool:
    """Har samma fel kommit igen sedan `sedan` (när varvet kom till `hos_kunden`)?"""
    fran = tillstand._tid(sedan)
    if fran is None:
        return False
    return any(
        h.get("typ") == "fel" and h.get("aktor") == "system" and (tillstand._tid(h.get("tid")) or fran) > fran
        for h in arende.get("handelser") or []
    )


def bedomning(arende: Mapping[str, Any]) -> dict[str, Any]:
    """Agentens första bedömning (uppgift 6.2) i samma form som sorteringens
    (`overlamning.bedomning`): spåret ur kraschens källa, inget läge."""
    falt = _las(arende) or {}
    spar = "backend" if falt.get("kalla") == "api" else "rattning"
    return {"spar": [spar], "skal": None, "manniska": False, "arende_till_snajp": False, "arendeslag": None,
            "las_forst": [], "delas_av": 0, "systemarende": None, "lage": {}}


def underlag_for(arende: Mapping[str, Any], *, varv: int, backend_pa: bool) -> underlag.Resultat:
    """Underlaget för en kraschrapport, skrivet av kod (se modulens beskrivning). Fel form ger
    samma eskalering som kundens underlag när kontrollen slår till."""
    falt = _las(arende) if ar_kraschrapport(arende) else None
    if falt is None or not falt["spar"]:
        return underlag.Resultat(None, ["fel_form"], eskalera="underlaget_bar_personuppgifter")
    anrop = f"{falt['metod']} {falt['vag']}" if falt["metod"] else falt["vag"]
    steg = f"1. Anropet {anrop} i {_KALLANS_NAMN[falt['kalla']]}."
    if varv > 1:
        steg += " Förra rättningen höll inte: samma fel kom igen efter ihopslagningen."
    kod = f"felkod {falt['kod']}" if falt["kod"] else "ingen felkod"
    sort = f", sort {falt['sort']}" if falt["sort"] else ""
    faktiskt = f"Appen kraschade ({kod}{sort}). Spår, innerst först:"
    for rad in falt["spar"]:
        if len(faktiskt) + 1 + len(rad) > underlag.TAK["faktiskt"]:
            break
        faktiskt += "\n" + rad
    ut: dict[str, Any] = {
        "steg": steg[: underlag.TAK["steg"]],
        "vantat": "Att sidan eller anropet fungerade.",
        "faktiskt": faktiskt,
        "kategori": KATEGORI_FOR_KALLA[falt["kalla"]],
        **underlag._sida(dict(arende)),
    }
    if ut["kategori"] in underlag.eskaleras_alltid(backend_pa):
        return underlag.Resultat(ut, [], eskalera="kraver_backenden")
    return underlag.Resultat(ut)
