"""Den som svarar på ett utskick (fel 4, planen 2026-12-04 del A).

Ett svar på Iris mejl kommer inte alltid från kontakten. En kollega på samma
bolag svarar, och förut gick Iris svar ändå till kontaktens adress, en
avregistrering spärrade kontaktens adress i stället för avsändarens, och
konversationen kunde inte visa vem som skrev.

Nu sparas avsändaren på meddelandet (migration 175), och tråden får en
svarsadress när avsändaren klarar prövningen här. Svarsadressen är den
adress svarsutkastet, utskicket, send_guard och avregistreringslänken gäller
(`mottagare`). Leadets kontakt ändras aldrig automatiskt: den som svarar blir
en andra person, och den ursprungliga står kvar.

Agentens antaganden (planens beslut 1, inte prövade av Anton):

- den som svarar blir en andra person, kontakten står kvar;
- Iris svar går till den som svarade;
- en avregistrering spärrar både avsändaren och trådens ursprungliga adress;
- roll och telefon ur signaturen tolkas inte, och ett nummer i en signatur
  går aldrig till ringlistan.

Risken är att svarsadressen byts av ett mejl som en utomstående skrivit.
Därför prövningen: samma domän som bolagets webbplats eller kontaktadress,
aldrig en gratisdomän, aldrig en HR-, ekonomi-, jobb- eller robotadress,
aldrig en spärrad adress.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("snajp-support.leads-svarsadress")

#: Skälen till att en avsändare inte blir svarsadress. Koderna står i
#: konversationens händelse och i svarshanteringens utfall. `autosvar` sätts av
#: svarshanteringen (app/leads/svar.py): en frånvaroavisering byter aldrig adress.
SKAL = ("saknas", "samma", "funktionsadress", "robot", "sparrad", "gratisdoman", "annan_doman", "autosvar")


def mottagare(thread: dict[str, Any] | None) -> str:
    """Adressen ett mejl i tråden går till: svarsadressen om den finns, annars
    prospektets kontaktadress. Lagringen räknar fram fältet `mottagare`
    (get_outreach_thread); en tråd som byggts för hand utan det faller
    tillbaka på samma regel."""
    if not thread:
        return ""
    return str(thread.get("mottagare") or thread.get("svarsadress") or thread.get("prospect_email") or "").strip()


def _doman(adress: str) -> str:
    from .discovery import _epostdoman

    return _epostdoman(adress) if "@" in adress else ""


def _webbdoman(webbplats: str | None) -> str:
    from .discovery import _host

    w = str(webbplats or "").strip()
    if not w:
        return ""
    return _host(w if "://" in w else f"https://{w}")


def prova(
    avsandare: str | None,
    *,
    kontaktadress: str | None,
    webbplats: str | None,
    sparrade: set[str] | frozenset[str] = frozenset(),
) -> str | None:
    """None om avsändaren får bli trådens svarsadress, annars skälet (SKAL).

    Samma prövning som en kontaktadress får (discovery.mottagare och
    ar_saljadress), plus att domänen måste vara bolagets: webbplatsens domän
    eller kontaktadressens. En gratisdomän räcker aldrig, inte heller när
    kontakten själv har en gmail-adress: två gmail-adresser säger inget om
    att de hör till samma bolag."""
    from ..email_pipeline.klassning import ar_maskinavsandare
    from .discovery import ar_privat_epost, ar_saljadress

    adress = str(avsandare or "").strip().casefold()
    if not adress or "@" not in adress:
        return "saknas"
    if adress == str(kontaktadress or "").strip().casefold():
        return "samma"
    if ar_maskinavsandare(adress):
        return "robot"
    if not ar_saljadress(adress):
        return "funktionsadress"
    if adress in {s.strip().casefold() for s in sparrade}:
        return "sparrad"
    if ar_privat_epost(adress):
        return "gratisdoman"
    doman = _doman(adress)
    bolagets = {d for d in (_webbdoman(webbplats), _doman(str(kontaktadress or "").casefold())) if d}
    bolagets = {d for d in bolagets if not ar_privat_epost(f"x@{d}")}
    if not doman or not any(doman == d or doman.endswith("." + d) for d in bolagets):
        return "annan_doman"
    return None


async def lagg_till_i_crm(
    storage: Any, tenant_id: str, *, prospekt: dict[str, Any] | None, epost: str, namn: str | None
) -> dict[str, Any] | None:
    """Med tillägget Snajp CRM: den som svarat blir en person på bolaget,
    med källan `svar_pa_mejl` och rättslig grund berättigat intresse.

    Bara när bolaget redan finns i CRM:et (samma organisationsnummer, annars
    samma domän) och ingen person med adressen finns. En befintlig person rörs
    inte. Bara namn och adress följer med: webbplatsbedömningen och
    prospektets övriga fält läses aldrig här. Fäller aldrig svarshanteringen:
    returnerar den nya personen, eller None."""
    if not prospekt or not epost:
        return None
    try:
        from ..crm import lagring as crm_lagring
        from ..crm import synk as crm_synk
        from ..crm import tillgang as crm_tillgang
        from ..crm.falt import doman_ar_privat
        from .upptagna import orgnr_nyckel

        if not await crm_tillgang.har_tillgang(storage, tenant_id):
            return None
        if await crm_lagring.hitta_poster(storage, tenant_id, "person", "epost", [epost]):
            return None
        bolag: list[dict[str, Any]] = []
        nyckel = orgnr_nyckel(prospekt.get("orgnr"))
        if nyckel:
            bolag = await crm_lagring.hitta_poster(storage, tenant_id, "bolag", "orgnr_nyckel", [nyckel.split(":", 1)[1]])
        if not bolag:
            doman = _webbdoman(prospekt.get("website")) or _doman(str(prospekt.get("contact_email") or ""))
            if doman and not doman_ar_privat(doman):
                bolag = await crm_lagring.hitta_poster(storage, tenant_id, "bolag", "doman", [doman])
        if not bolag:
            return None
        falten: dict[str, Any] = {
            "epost": epost,
            "bolag_id": bolag[0]["id"],
            "kalla_typ": "svar_pa_mejl",
            "kalla_namn": "Svar på ett mejl från Iris",
            "rattslig_grund": "berattigat_intresse",
        }
        if namn:
            falten["namn"] = namn
        post, skapad = await crm_synk.skapa(storage, tenant_id, "person", falten, kalla="iris", via="iris")
        return post if skapad else None
    except Exception:  # noqa: BLE001 — CRM:et får aldrig fälla hanteringen av ett svar
        logger.exception("Personen som svarade kunde inte läggas till i CRM:et (%s)", tenant_id)
        return None
