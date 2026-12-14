"""Kunskapsfilen, dirigentens sida (planen 2026-12-13, uppgift 5.5, byggloggens K9).

Ändrar en rättning vad hjälpagenten ska kunna svara lämnar den kodande agenten en kunskapsfil
(`kunskap.patch`) bredvid ändringen: hjälpartiklarna, deras källistor och facit. Den går en egen
väg bredvid rättningen och påverkar den aldrig:

  1. **Grinden.** När rättningen prövas prövas också kunskapsfilen, i sin egen grind
     (`scripts/ka_grind.py:prova_kunskap`): bara de tre filerna, och i dem bara ändrad text och nya
     poster, läst i filernas syntaxträd. Fyra ord i följd ur ärendet eller underlaget fäller den.
     Utfallet står på varvet (`ka_varv.kunskap`, migration 222) som `godkand` eller `falld`. En
     fälld kunskapsfil fäller inte rättningen: den publiceras bara aldrig.
  2. **Publiceringen.** Först när granskaren sagt ja till varvets ändring (granskaren läser
     kunskapsfilen och kan säga nej med `kunskap_saknas`) publiceras den, efter att den prövats en
     gång till mot sin kontrollsumma och grinden: samma arbetsflöde med `kunskap`, på grenen
     `ka/<ärende>-v<varv>-kunskap`. Arbetsflödet sätter sitt eget tillägg på rubriken och texten.
  3. **En människa.** Ändringsbegäran slås aldrig ihop av dirigenten (arbetsflödet för
     ihopslagning vägrar också grenen). Plattformsadmin aviseras en gång. Dirigenten läser den
     varje runda: ihopslagen (med versionen GitHub visade, för räknaren i `raknaren.py`, samma som
     uppgift 5.4) eller stängd.

Rättningen går vidare även när kunskapsfilen väntar: kunskapsfilens läge skrivs med lagrets egen
metod (`andra_ka_kunskap`), som varken flyttar varvet eller dess tider. En kunskapsfil som väntar
läses också när ärendet stängts. Med pausen på, eller när en människa stoppat ärendet, startas
ingen publicering; en ändringsbegäran som redan väntar läses ändå.

**Avstängd som standard** (`KA_KUNSKAP_PA`). Av: kunskapsfilen prövas inte och publiceras aldrig,
och rättningen går som förut.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from . import tillstand
from .motparter import (
    KUNSKAPENS_FILER,
    Andringspaket,
    ArtefaktenHarLoptUt,
    KorningSaknas,
    filer_i_diff,
    kontrollsumma,
    kunskapens_namn,
)

if TYPE_CHECKING:
    from .dirigent import Dirigent

log = logging.getLogger(__name__)

#: Kunskapsfilens lägen där dirigenten har något kvar att göra.
VANTANDE: tuple[str, ...] = ("godkand", "publiceras", "vantar_manniska")
#: Lägen som en ny prövning vid grinden får skriva över: inget är publicerat än.
OPROVADE: tuple[str | None, ...] = (None, "falld", "godkand")
#: Aviseringens kod när kunskapsfilen väntar på en människa.
VANTAR = "kunskap_vantar"


def kunskap_pa(settings: Any) -> bool:
    """Är kunskapsfilen på (`KA_KUNSKAP_PA`)? Bara ett uttryckligt ja räknas."""
    return getattr(settings, "ka_kunskap_pa", False) is True


def _texter(x: Any) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [t for v in x.values() for t in _texter(v)]
    if isinstance(x, (list, tuple)):
        return [t for v in x for t in _texter(v)]
    return []


def grindens_text(arendetext: str, underlag: Any) -> str:
    """Texten kunskapsfilen prövas mot: ärendets råa text och underlagets texter. Lämnar aldrig
    dirigenten."""
    return "\n".join([arendetext, *_texter(underlag)])


async def _prova(d: "Dirigent", arende: dict[str, Any], v: dict[str, Any], paket: Andringspaket) -> list[dict[str, str]]:
    """Grindens brister i kunskapsfilen. Filerna läses hela på varvets bas; en fil som inte går att
    läsa saknas, och då fäller grinden."""
    from .dirigent import _arendetext

    if d.kunskapens_grind is None:
        return [{"regel": "grinden saknas", "var": "-"}]
    if not paket.kunskap or not paket.kunskap_sha256 or kontrollsumma(paket.kunskap) != paket.kunskap_sha256:
        return [{"regel": "kontrollsumman", "var": "-"}]
    bas_filer: dict[str, str] = {}
    for sokvag in dict.fromkeys(f for f in filer_i_diff(paket.kunskap) if f in KUNSKAPENS_FILER):
        try:
            text = await d.m.github.filens_innehall(sokvag, ref=v.get("bas") or "")
        except Exception:  # noqa: BLE001 - en fil som inte gick att läsa saknas: grinden fäller
            d.logg.append(f"kunskapsfilens {sokvag} gick inte att läsa på bas")
            continue
        if text is not None:
            bas_filer[sokvag] = text
    fynd = d.kunskapens_grind(paket.kunskap, grindens_text(_arendetext(arende), v.get("underlag")),
                              bas_filer=bas_filer, commits=paket.commitrad, text=f"{paket.rubrik}\n\n{paket.text}")
    return [{"regel": b.regel, "var": b.var} for b in fynd]


async def vid_grinden(d: "Dirigent", arende: dict[str, Any], v: dict[str, Any], paket: Andringspaket) -> None:
    """Prövar varvets kunskapsfil när rättningen prövas, och sparar utfallet på varvet. Rör aldrig
    rättningens väg. En kodning utan kunskapsfil tar bort en tidigare kodnings opublicerade."""
    if not kunskap_pa(d.settings):
        return
    if paket.kunskap is None:
        if (v.get("kunskap") or {}).get("lage") in ("falld", "godkand"):
            await d.s.andra_ka_kunskap(v["id"], kunskap=None, kraver=("falld", "godkand"))
        return
    brister = await _prova(d, arende, v, paket)
    nummer, varv = arende["nummer"], int(v["varv"])
    kunskap = {
        "lage": "falld" if brister else "godkand", "sha256": paket.kunskap_sha256, "brister": brister[:50],
        "arende": nummer, "varv": varv, "gren": kunskapens_namn(nummer, varv),
    }
    if await d.s.andra_ka_kunskap(v["id"], kunskap=kunskap, kraver=OPROVADE):
        d.logg.append(f"{nummer} v{varv}: kunskapsfilen {'fälld' if brister else 'godkänd'} i grinden")


def _granskad(v: dict[str, Any]) -> bool:
    """Har granskaren sagt ja till varvets ändring? Bara då publiceras kunskapsfilen."""
    utslag = v.get("granskare_utslag") or {}
    return bool(v.get("andring_sha256")) and utslag.get("beslut") == "ja" \
        and utslag.get("andring_sha256") == v.get("andring_sha256")


async def _skriv(d: "Dirigent", v: dict[str, Any], kunskap: dict[str, Any], fore: str) -> dict[str, Any] | None:
    nytt = await d.s.andra_ka_kunskap(v["id"], kunskap=kunskap, kraver=(fore,))
    if nytt:
        d.logg.append(f"{kunskap.get('arende')} v{kunskap.get('varv')}: kunskapsfilen {fore} -> {kunskap['lage']}")
    return nytt


async def driv(d: "Dirigent", arende: dict[str, Any], v: dict[str, Any], *, far_starta: bool) -> None:
    """Ett steg för varvets kunskapsfil. `far_starta` falskt (pausen, ett stoppat ärende): ingen
    publicering startas, men en ändringsbegäran som väntar läses."""
    k = dict(v.get("kunskap") or {})
    lage = k.get("lage")
    if lage in ("godkand", "publiceras"):
        await _publiceringen(d, arende, v, k, far_starta=far_starta)
    elif lage == "vantar_manniska":
        andring = await d.m.github.andring(int(k["andringsbegaran"]))
        if andring.ihopslagen:
            # Versionen GitHub visade vid ihopslagningen: lika med den publicerade betyder att
            # ingen människa ändrade kunskapsfilen (räknaren, samma som uppgift 5.4).
            await _skriv(d, v, {**k, "lage": "ihopslagen", "ihopslagen_version": andring.version,
                                "ihopslagen_at": d.nu.isoformat()}, lage)
        elif not andring.oppen:
            await _skriv(d, v, {**k, "lage": "stangd"}, lage)


async def _publiceringen(d: "Dirigent", arende: dict[str, Any], v: dict[str, Any], k: dict[str, Any], *,
                         far_starta: bool) -> None:
    lage = k["lage"]
    if not _granskad(v):
        if lage == "godkand" and v.get("lage") in tillstand.SLUTLAGEN:
            # Varvet slutade innan granskaren sagt ja: kunskapsfilen hör till en rättning som inte kom.
            await _skriv(d, v, {**k, "lage": "avbruten"}, lage)
        return
    gh = d.m.github
    korning = await gh.publiceringens_lage(arendenummer=k["arende"], varv=int(k["varv"]), kunskap=True)
    if korning == "fel":
        await _skriv(d, v, {**k, "lage": "publicering_fel"}, lage)
        return
    nummer = await gh.oppen_andring_for_gren(k["gren"])
    if nummer is not None:
        andring = await gh.andring(int(nummer))
        if await _skriv(d, v, {**k, "lage": "vantar_manniska", "andringsbegaran": int(nummer),
                               "version": andring.version}, lage):
            try:
                await d.avisera_vantar(arende, VANTAR)
            except Exception:  # noqa: BLE001 - aviseringen får aldrig fälla flödet
                log.warning("Aviseringen om kunskapsfilen för %s kunde inte skickas.", k.get("arende"), exc_info=True)
        return
    if korning == "klar":
        # Arbetsflödet slutade grönt utan en öppen ändringsbegäran (en stängd fanns redan): en människa.
        await _skriv(d, v, {**k, "lage": "publicering_fel"}, lage)
        return
    if korning != "saknas" or not far_starta:
        return
    # Ingen körning finns: kunskapsfilen prövas en gång till mot sin kontrollsumma och grinden, och
    # publiceringen startas. Läget skrivs före starten, så att en start som föll görs om.
    try:
        paket = await d.m.claude.andringen(korning=v["kodkorning"])
    except (KorningSaknas, ArtefaktenHarLoptUt):
        paket = None
    if paket is None or not d._summan_stammer(paket, v.get("andring_sha256")) \
            or paket.kunskap_sha256 != k.get("sha256") or await _prova(d, arende, v, paket):
        await _skriv(d, v, {**k, "lage": "publicering_fel"}, lage)
        return
    if lage == "godkand" and not await _skriv(d, v, {**k, "lage": "publiceras"}, lage):
        return
    await gh.publicera(
        arendenummer=k["arende"], varv=int(k["varv"]), bas=v["bas"], kodkorning=v["kodkorning"],
        andring_sha256=v["andring_sha256"], rubrik=paket.rubrik, text=paket.text, commitrad=paket.commitrad,
        kunskap=True, kunskap_sha256=k["sha256"],
    )
