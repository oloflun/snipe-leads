"""Räknaren (planen 2026-12-13, uppgift 5.4): hur många backendändringar som slagits ihop utan
att en människa ändrat dem.

En ändring i backenden slås aldrig ihop av dirigenten (uppgift 5.3): en människa gör det. Hon
kan slå ihop agentens ändring som den är, eller lägga till en commit först. Ändringen räknas som
orörd när ändringsbegärans sista commit vid ihopslagningen är den publiceringen lade dit
(`version` på varvet), alltså agentens. Dirigenten sparar versionen GitHub visade när
ändringsbegäran var ihopslagen och när den såg det (`ihopslagen_version`, `ihopslagen_at`,
migration 220), ur samma läsning av ändringsbegäran som flyttar varvet vidare. Här räknas det ur
varven: ingen fråga till GitHub.

Talet läses av veckorapporten (fas 6) med veckans gränser, och av adminens lägesrad med
månadens, som kostnaden bredvid. Lägesraden får det bara när backendspåret är på
(`KA_BACKEND_PA`): av ger ingen rad. Bara heltal: inga ärenden och inga kunders ord.

Vad som räknas:

* bara rättningar: en återställning är publiceringens egen commit, inte agentens;
* bara varv vars ändring gick igenom grinden med backendens profil (`grind_utslag.profil`, som
  grinden sparar sedan uppgift 5.3). Gränssnittets ändringar slås ihop av dirigenten själv och
  är orörda per definition, så de säger ingenting här;
* bara ihopslagningar inom perioden: från `sedan` (med) till `till` (med), utan `till` allt
  därefter. Ett varv utan tid för ihopslagningen ligger inte i någon period.

Ett varv utan publicerad version räknas som ihopslaget men aldrig som orört: okänt är inte
agentens.

Ett varv i skuggläget (uppgift 6.1) räknas aldrig, varken backendens eller kunskapsfilens: det
publiceras aldrig, och ett tal därifrån hade sagt något om flödet som inte hänt.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from .tillstand import _tid, ar_skugga


def ar_ihopslagen_backendandring(v: dict[str, Any]) -> bool:
    """Är varvet en rättning i backendens profil som slagits ihop?"""
    grind = v.get("grind_utslag") or {}
    return (
        not ar_skugga(v)
        and v.get("slag", "rattning") == "rattning"
        and isinstance(grind, dict) and grind.get("profil") == "backend"
        and bool(v.get("ihopslagen_version"))
    )


def ar_orord(v: dict[str, Any]) -> bool:
    """Var ändringsbegärans sista commit vid ihopslagningen agentens (den publicerade)?"""
    return bool(v.get("version")) and v.get("ihopslagen_version") == v.get("version")


def backendens_ihopslagningar(
    varv: Iterable[dict[str, Any]], *, sedan: datetime, till: datetime | None = None
) -> dict[str, int]:
    """`{"ihopslagna": n, "utan_andring": k}`: backendändringar som slagits ihop i perioden, och
    hur många av dem ingen människa ändrat. Veckorapporten läser det här."""
    fran, slut = _tid(sedan), _tid(till)
    ihopslagna = utan_andring = 0
    for v in varv:
        if not ar_ihopslagen_backendandring(v):
            continue
        nar = _tid(v.get("ihopslagen_at"))
        if nar is None or (fran is not None and nar < fran) or (slut is not None and nar > slut):
            continue
        ihopslagna += 1
        utan_andring += ar_orord(v)
    return {"ihopslagna": ihopslagna, "utan_andring": utan_andring}


def kunskapens_ihopslagningar(
    varv: Iterable[dict[str, Any]], *, sedan: datetime, till: datetime | None = None
) -> dict[str, int]:
    """Samma räknare för kunskapsfilen (uppgift 5.5, `ka_varv.kunskap`): `{"ihopslagna": n,
    "utan_andring": k}`, kunskapsfiler som en människa slagit ihop i perioden, och hur många av dem
    ingen människa ändrat (ändringsbegärans sista commit vid ihopslagningen var den publicerade).
    Planen låter kunskapsfilen vänta på en människa tills tio gått igenom orörda."""
    fran, slut = _tid(sedan), _tid(till)
    ihopslagna = utan_andring = 0
    for v in varv:
        k = v.get("kunskap")
        if ar_skugga(v) or not isinstance(k, dict) or k.get("lage") != "ihopslagen" or not k.get("ihopslagen_version"):
            continue
        nar = _tid(k.get("ihopslagen_at"))
        if nar is None or (fran is not None and nar < fran) or (slut is not None and nar > slut):
            continue
        ihopslagna += 1
        utan_andring += bool(k.get("version")) and k.get("ihopslagen_version") == k.get("version")
    return {"ihopslagna": ihopslagna, "utan_andring": utan_andring}


def lagesradens_kunskap(varv: Iterable[dict[str, Any]], *, settings: Any, nu: datetime) -> dict[str, int] | None:
    """Kunskapsfilernas tal för adminens lägesrad (uppgift 5.5), samma månad som backendens. None när
    kunskapsfilen är av. Läs varven med `list_ka_varv_med_kunskap`, inte på updated_at: kunskapsfilen
    rör aldrig varvets tider."""
    if getattr(settings, "ka_kunskap_pa", False) is not True:
        return None
    from .dirigent import manadens_start

    return kunskapens_ihopslagningar(varv, sedan=manadens_start(nu), till=nu)


def lagesradens_backend(varv: Iterable[dict[str, Any]], *, settings: Any, nu: datetime) -> dict[str, int] | None:
    """Talet för adminens lägesrad: den svenska kalendermånaden fram till `nu`, som kostnaden
    bredvid. None när backendspåret är av: då står ingen rad där."""
    if not getattr(settings, "ka_backend_pa", False):
        return None
    from .dirigent import manadens_start

    return backendens_ihopslagningar(varv, sedan=manadens_start(nu), till=nu)
