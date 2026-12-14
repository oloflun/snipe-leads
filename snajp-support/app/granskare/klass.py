"""Klassen: samma läge hos flera kunder är ett fel i produkten (planen 2026-12-13, uppgift 2.5).

## Vad som händer

Supportskillens steg 6 ("fall eller klass"): när samma läge finns hos två kunder är det
inte två kunders problem utan ett fel hos Snajp. Den här modulen räknar hur många kunder
som delar ärendets läge (`delas_av`), och gör två kunders läge till ETT systemärende i
stället för två kundärenden. Sorteringen (`spar.py`) märker då ärendet `arende_till_snajp`,
och dirigenten lämnar kundernas ärenden till en människa med koden `samma_lage` i stället
för att låta den kodande agenten ta vart och ett.

## Vad som är samma läge

Läget är det miljöns läge säger om ärendet (`miljolage.las`), och klassen byggs bara av
hindren i det (`hinder`): ett lås som är av, en inloggning som inte går, spärrarna på
kundens köade mejl, databasen och appen som skiljer sig åt, ett mejlval som inte är gjort,
en inkorg med fel och köade mejl som borde ha gått. Ett läge utan hinder har ingen klass:
två olika fel på samma sida är inte samma läge. Klassen bär också sidan, så att samma hinder
bakom två olika fel inte slås ihop (`nyckel`). Allt är koder, aldrig kundens värden.

Bara hinder som rör ärendets sida räknas (`_ror_sidan`, samma tanke som
`miljolage._relevanta_las`). Ett mejlval som inte är gjort är vanligt hos många kunder: två
kunder med olika fel på en sida som inte skickar något hade annars blivit en klass bara för
att båda saknar valet. Utskickens hinder rör sidorna som skickar eller visar mejl, inkorgens
fel och inloggningen hos leverantören rör mejlets, inkorgens och kalenderns sidor, och
supportåtkomstens lås säkerhetens. Databasen mot appen jämförs bara för sidans egen lista
och rör alltid sidan. Ett hinder ingen regel känner räknas inte.

## Systemärendet

Ett systemärende per klass (`systemarende`): källan `system`, en fast rapportör
(`KLASSRAPPORTOR`), sidan, och ett `gjorde` med klassens nyckel som gör att samma klass
hittar samma ärende. Ärendet är internt och bär inga kunders namn: bara hindren och hur
många kunder som delar läget. Varje kundärende i klassen får en intern händelse med
systemärendets nummer, en gång (`koppla`), och kunden ser numret som för beskedet
(`koppla_synligt`, dirigentens beslut 2026-12-14).

## Ett besked utan nästa steg

Samma mekanism ger beskedets systemärende (`beskedets_arende`, byggloggens K5): ett per sida
när granskaren sett ett besked som inte säger vad kunden ska göra härnäst. Rapporten bär
bara att beskedet finns, inte vilket det är (granskarens fria text är ingen nyckel), så
nyckeln är sidan. Kunden får systemärendets nummer som en händelse kunden ser, en gång
(`koppla_synligt`). Händelsen bär bara numret: texten runt det står på kundens språk i
gränssnittet, som stegen i ärendet gör.

## Varför systemärendena går till en människa

Ett systemärende går aldrig genom sorteringen och aldrig till den kodande agenten:
dirigenten tar bara kundens egna ärenden (`dirigent.KUNDINGANGAR`). Systemärendet har ingen
kundsida att granska (arbetsytan är den fasta `KLASSENS_ARBETSYTA`, och granskarens biljett
kräver en kund), så sorteringen hade bara kunnat säga oklart. Felet rör flera kunder, och
rättningen ändrar vad alla ser: det är ett produktbeslut hos Snajp, och kundernas egna
ärenden bär redan rättningens väg eller står hos en människa.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from typing import Any, Awaitable, Callable, Mapping

from . import miljolage

log = logging.getLogger(__name__)

#: Systemets rapportör och arbetsyta för klassens ärenden. Fasta, så att de går att känna igen.
KLASSRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/granskare/klass"))
KLASSRAPPORTOR_NAMN = "Snajp, samma läge hos flera kunder"
KLASSENS_ARBETSYTA = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/granskare/klass/arbetsyta"))
KLASSENS_SLUG = "snajp-klass"
#: Ärendets vy (`plattformsarenden.vy`).
VY = "klass"
#: Kundärendets läge som räknas: det som inte är avslutat.
_AVSLUTADE = ("i_main", "kund_godkand", "stangd")
#: Händelsens typ på kundärendet.
HANDELSE = "klass"

#: Beskedets systemärende: en egen fast rapportör, så att det går att skilja från klassens.
BESKEDRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/granskare/besked"))
BESKEDRAPPORTOR_NAMN = "Snajp, besked utan nästa steg"
#: Händelsen kunden ser på sitt ärende: meddelandet är systemärendets nummer och inget annat.
HANDELSE_TILL_SNAJP = "till_snajp"

#: Sidorna där utskickens hinder rör ärendet: de som skickar, köar eller visar mejl.
_UTSKICKSSIDOR: tuple[str, ...] = (
    "leads", "kampanj", "utkast", "utskick", "autopilot", *miljolage._MEJLSIDOR,
)
#: Låsen i miljön och sidorna de rör. Ett lås som inte står här räknas inte.
_LASENS_SIDOR: dict[str, tuple[str, ...]] = {
    "LEADS_AUTOPILOT": _UTSKICKSSIDOR,
    "INKORG_SMTP_SANDNING": _UTSKICKSSIDOR,
    "SUPPORTATKOMST_KRAVS": miljolage._SAKERHETSSIDOR,
}

#: Ett lås per klass i processen, så att två samtidiga rundor inte skapar två ärenden.
_LAS: dict[tuple[int, str], asyncio.Lock] = {}


def _las(nyckel_: str) -> asyncio.Lock:
    return _LAS.setdefault((id(asyncio.get_running_loop()), nyckel_), asyncio.Lock())


def _ror_sidan(kod: str, sida: str) -> bool:
    """Rör hindret ärendets sida? Samma tanke som `miljolage._relevanta_las`."""
    slag, _, namn = kod.partition(":")
    if slag == "behorighet":
        return True  # sidans egen lista mot databasen
    if slag == "las":
        sidorna = _LASENS_SIDOR.get(namn)
    elif slag in ("inloggning", "inkorg"):
        sidorna = miljolage._MEJLSIDOR
    elif slag in ("sparr", "mejlval", "utskick"):
        sidorna = _UTSKICKSSIDOR
    else:
        sidorna = None
    return bool(sidorna) and miljolage._sidan_ror(sida, sidorna)


def hinder(lage: Any, *, sida: Any) -> tuple[str, ...]:
    """Hindren i läget som rör sidan, som sorterade koder. Tomt när läget inte bär något
    hinder på sidan."""
    if not isinstance(lage, Mapping):
        return ()
    ut: set[str] = set()
    las = lage.get("las") if isinstance(lage.get("las"), Mapping) else {}
    ut.update(f"las:{namn}" for namn, v in las.items() if v == "av")
    inloggning = lage.get("inloggning") if isinstance(lage.get("inloggning"), Mapping) else {}
    ut.update(f"inloggning:{lev}" for lev, v in inloggning.items() if v == "inte_mojlig")
    sparrar = lage.get("ko_sparrar") if isinstance(lage.get("ko_sparrar"), (list, tuple)) else []
    ut.update(f"sparr:{s}" for s in sparrar if isinstance(s, str))
    if lage.get("behorighet") == "skiljer":
        ut.add("behorighet")
    if lage.get("mejlval") == "inget_val":
        ut.add("mejlval:inget_val")
    if any(isinstance(r, Mapping) and r.get("fel") is True for r in lage.get("inkorgar") or []):
        ut.add("inkorg:fel")
    forsenade = lage.get("forsenade")
    if isinstance(forsenade, int) and not isinstance(forsenade, bool) and forsenade > 0:
        ut.add("utskick:forsenade")
    sidan = str(sida or "")
    return tuple(sorted(k for k in ut if _ror_sidan(k, sidan)))


def nyckel(sida: Any, lage: Any) -> str | None:
    """Klassens nyckel: sidan och hindren som rör den. None när läget saknar hinder på sidan."""
    h = hinder(lage, sida=sida)
    if not h:
        return None
    kanonisk = json.dumps([str(sida or ""), list(h)], separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(kanonisk.encode("utf-8")).hexdigest()[:16]


def _kund(arende: Mapping[str, Any]) -> str:
    return str(arende.get("kund_workspace_id") or arende.get("kund_tenant_slug") or "")


LasLage = Callable[[Mapping[str, Any]], Awaitable[Any]]


async def delas_av(
    storage: Any, arende: Mapping[str, Any], lage: Any, *, las_lage: LasLage,
    oppna: list[dict[str, Any]] | None = None,
) -> int:
    """Hur många kunder som har ärendets läge, ärendets egen kund inräknad. Bara öppna
    kundärenden på samma sida räknas, en gång per kund, och varje annan kunds läge läses
    med `las_lage` i dag. 1 när läget saknar hinder eller ärendena inte går att läsa."""
    egen = nyckel(arende.get("sida"), lage)
    if egen is None:
        return 1
    if oppna is None:
        try:
            oppna = await storage.list_plattformsarenden(limit=200, kalla="kund", oppna=True)
        except Exception:  # noqa: BLE001 - utan de andra ärendena räknas bara det egna
            log.warning("klass: de öppna ärendena gick inte att läsa", exc_info=True)
            return 1
    kunder = {_kund(arende)}
    for annat in oppna or []:
        kund = _kund(annat)
        if (annat.get("id") == arende.get("id") or kund in kunder or annat.get("kalla") != "kund"
                or annat.get("status") in _AVSLUTADE or str(annat.get("sida") or "") != str(arende.get("sida") or "")):
            continue
        try:
            if nyckel(annat.get("sida"), await las_lage(annat)) == egen:
                kunder.add(kund)
        except Exception:  # noqa: BLE001 - ett läge som inte går att läsa räknas inte
            log.warning("klass: ett annat ärendes läge gick inte att läsa", exc_info=True)
    return len(kunder)


def _gjorde(nyckel_: str) -> str:
    return f"Samma läge hos flera kunder (klass {nyckel_})."


def _hande(hindren: tuple[str, ...], antal: int) -> str:
    return (
        f"{antal} kunder har samma läge på samma sida. Hindren: {', '.join(hindren)}. "
        "Det är ett fel i produkten och rättas en gång för alla. Kundernas namn och text står med flit inte här."
    )


async def _hitta_eller_skapa(
    storage: Any, *, nyckel_: str, rapportor: str, rapportor_namn: str, vy: str, sida: str, gjorde: str,
    hande: str, vantade: str, lage: dict[str, Any],
) -> dict[str, Any] | None:
    """Det öppna systemärendet med samma rapportör och `gjorde`, annars ett nytt. Samma
    mekanism för klassen och beskedet. Kastar aldrig."""
    try:
        async with _las(nyckel_):
            for a in await storage.list_plattformsarenden(limit=200, kalla="system", oppna=True):
                if (str(a.get("rapportor_user_id") or "") == rapportor and a.get("gjorde") == gjorde
                        and a.get("status") not in _AVSLUTADE):
                    return a
            from ..api.schemas import PlattformsarendeRequest

            falt = PlattformsarendeRequest(
                rapportor_user_id=rapportor, rapportor_namn=rapportor_namn,
                kund_workspace_id=KLASSENS_ARBETSYTA, kund_tenant_slug=KLASSENS_SLUG, vy=vy, roll="system",
                besok_av_admin=False, sida=sida or "/", gjorde=gjorde, hande=hande, vantade=vantade,
            ).model_dump()
            falt["lage"] = lage
            return await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
    except Exception as fel:  # noqa: BLE001 - systemärendet får aldrig fälla dirigenten
        log.warning("klass: systemärendet kunde inte skapas (%s).", type(fel).__name__)
        return None


async def systemarende(storage: Any, arende: Mapping[str, Any], lage: Any, antal: int) -> dict[str, Any] | None:
    """Klassens systemärende: det öppna som redan finns, annars ett nytt. None när läget
    saknar klass eller ärendet inte gick att skapa. Kastar aldrig."""
    sida = str(arende.get("sida") or "")
    nyckel_ = nyckel(sida, lage)
    if nyckel_ is None:
        return None
    hindren = hinder(lage, sida=sida)
    return await _hitta_eller_skapa(
        storage, nyckel_=nyckel_, rapportor=KLASSRAPPORTOR, rapportor_namn=KLASSRAPPORTOR_NAMN, vy=VY,
        sida=sida, gjorde=_gjorde(nyckel_), hande=_hande(hindren, antal),
        vantade="Att läget inte stoppar någon kund.",
        # Bara koder: klassens nyckel, hindren och hur många kunder som delar läget.
        lage={"klass": nyckel_, "hinder": list(hindren), "delas_av": int(antal)},
    )


def beskedets_nyckel(sida: Any) -> str:
    """Beskedets nyckel: sidan. Rapporten säger bara att ett besked saknar nästa steg."""
    # Ett per sida, inte ett per sida och besked (dirigentens beslut 2026-12-14). Skälet:
    # rapporten säger bara att ett besked på sidan saknar nästa steg, inte vilket, och
    # granskarens fria text duger inte som nyckel. Två besked på samma sida delar därför
    # ett systemärende, och den som rättar läser sidan och ser båda.
    kanonisk = json.dumps(["besked", str(sida or "")], separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(kanonisk.encode("utf-8")).hexdigest()[:16]


async def beskedets_arende(storage: Any, arende: Mapping[str, Any]) -> dict[str, Any] | None:
    """Beskedets systemärende för ärendets sida: det öppna som redan finns, annars ett nytt.
    None när det inte gick att skapa. Kastar aldrig. Bär sidan och nyckeln, aldrig kundens
    ord eller granskarens text om sidan."""
    sida = str(arende.get("sida") or "")
    nyckel_ = beskedets_nyckel(sida)
    return await _hitta_eller_skapa(
        storage, nyckel_=f"besked:{nyckel_}", rapportor=BESKEDRAPPORTOR, rapportor_namn=BESKEDRAPPORTOR_NAMN,
        vy="besked", sida=sida, gjorde=f"Ett besked utan nästa steg (besked {nyckel_}).",
        hande=("Granskaren såg ett besked på sidan som inte säger vad kunden ska göra härnäst. Det är ett fel "
               "i produkten och rättas en gång för alla, så att beskedet namnger nästa steg. Kundernas namn och "
               "text står med flit inte här."),
        vantade="Att beskedet säger vad kunden ska göra härnäst.",
        lage={"besked": nyckel_},
    )


def ar_kopplat(arende: Mapping[str, Any], system: Mapping[str, Any]) -> bool:
    return any(
        h.get("typ") == HANDELSE and str(system.get("nummer")) in str(h.get("meddelande") or "")
        for h in arende.get("handelser") or [] if isinstance(h, Mapping)
    )


async def koppla(storage: Any, arende: Mapping[str, Any], system: Mapping[str, Any]) -> None:
    """Kundärendet får en intern händelse med systemärendets nummer, en gång."""
    if ar_kopplat(arende, system):
        return
    await storage.andra_plattformsarende(
        arende["id"], status=arende["status"], kraver_status=(arende["status"],),
        handelse={"typ": HANDELSE, "synlig_for_kund": False, "aktor": "system",
                  "meddelande": f"Samma läge som hos andra kunder: systemärende {system.get('nummer')}."},
    )


def ar_synligt_kopplat(arende: Mapping[str, Any], system: Mapping[str, Any]) -> bool:
    return any(
        h.get("typ") == HANDELSE_TILL_SNAJP and str(h.get("meddelande") or "") == str(system.get("nummer"))
        for h in arende.get("handelser") or [] if isinstance(h, Mapping)
    )


async def koppla_synligt(storage: Any, arende: Mapping[str, Any], system: Mapping[str, Any]) -> None:
    """Kundärendet får en händelse kunden ser med systemärendets nummer, en gång. Meddelandet
    är bara numret: gränssnittet säger resten på kundens språk."""
    if ar_synligt_kopplat(arende, system) or not system.get("nummer"):
        return
    await storage.andra_plattformsarende(
        arende["id"], status=arende["status"], kraver_status=(arende["status"],),
        handelse={"typ": HANDELSE_TILL_SNAJP, "synlig_for_kund": True, "aktor": "system",
                  "meddelande": str(system["nummer"])},
    )
