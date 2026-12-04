"""Ett bekräftat möte gör leadet till ett bolag i CRM:et (planen 2026-12-04, del I steg 1 och 2).

Antagande 11 (agentens förslag, inte prövat av Anton): ett bekräftat möte gör
leadet till ett bolag med en affär i steget Möte bokat, för arbetsytor med
tillägget Snajp CRM. Utan tillägget händer ingenting här.

Anropas från `app/leads/moten.py:_bekrafta`, det enda stället där ett möte blir
bekräftat. Mötet skrivs bara där (INV-MOTE-002): den här modulen lämnar bolagets
och affärens id, och `_bekrafta` knyter mötet till dem.

## Vad som händer

1. Bolaget hittas: det som redan bär leadet (`prospect_id`), annars samma
   organisationsnummer, annars samma domän (aldrig en e-postleverantörs). Finns
   inget skapas det, med källan Iris och relationen prospekt. Ett bolag som
   redan finns ändras inte, utöver att `prospect_id` fylls i när det är tomt.
2. Personerna: kontakten på leadet (namn och adress, när leadet inte kommer ur
   ringlistan, med källan bolagets webbplats) och den som svarade på
   utskicket (mötets deltagare, källan svar på mejl). En person med samma
   adress rörs inte.
3. En affär i steget Möte bokat, om bolaget saknar en öppen. Har det en öppen
   knyts mötet till den, och den flyttas inte.
4. Händelsen `meeting.booked` till kundens webhooks, med id, tid och form,
   utan personuppgifter.

Funktionen går att köra om: den andra gången hittar den samma bolag, samma
personer och samma öppna affär.

## Vad som aldrig följer med

Registrets personer och telefonnummer (Leads-regel 1): inget nummer läses ur
leadet, och kontakten följer bara med från ett lead som inte kommer ur
ringlistan, där registrets VD kan stå som kontakt. Webbplatsbedömningen:
prospektet läses med en uttrycklig lista av fält.
"""

from __future__ import annotations

import logging
from typing import Any

from . import lagring, objekt, synk, tillgang

logger = logging.getLogger("snajp-support.crm.fran_lead")

#: Det enda som läses ur prospektet. Uttryckligt, så att bedömningen av bolagets sajt aldrig följer med.
PROSPEKTFALT = ("id", "company_name", "orgnr", "website", "contact_name", "contact_email", "contact_role", "origin")
#: Steget en ny affär hamnar i. Har kunden döpt om stegen tas det öppna steg som ligger närmast i sannolikhet.
STEG = "Möte bokat"
_STEGETS_SANNOLIKHET = 40


def _urval(prospekt: dict[str, Any]) -> dict[str, Any]:
    return {k: prospekt.get(k) for k in PROSPEKTFALT}


async def _hitta_bolag(storage: Any, tenant_id: str, p: dict[str, Any]) -> dict[str, Any] | None:
    from ..leads.svarsadress import _doman, _webbdoman
    from ..leads.upptagna import orgnr_nyckel
    from .falt import doman_ar_privat

    traff = await lagring.hitta_poster(storage, tenant_id, "bolag", "prospect_id", [str(p["id"])])
    if traff:
        return traff[0]
    nyckel = orgnr_nyckel(p.get("orgnr"))
    if nyckel:
        traff = await lagring.hitta_poster(storage, tenant_id, "bolag", "orgnr_nyckel", [nyckel.split(":", 1)[1]])
        if traff:
            return traff[0]
    doman = _webbdoman(p.get("website")) or _doman(str(p.get("contact_email") or ""))
    if doman and not doman_ar_privat(doman):
        traff = await lagring.hitta_poster(storage, tenant_id, "bolag", "doman", [doman])
        if traff:
            return traff[0]
    return None


async def _bolag(storage: Any, tenant_id: str, p: dict[str, Any]) -> tuple[dict[str, Any] | None, bool]:
    """(bolaget, skapat). None när leadet saknar namn."""
    befintligt = await _hitta_bolag(storage, tenant_id, p)
    if befintligt is None:
        if not p.get("company_name"):
            return None, False
        falten = {"namn": p["company_name"], "relation": "prospekt"}
        if p.get("orgnr"):
            falten["orgnr"] = p["orgnr"]
        if p.get("website"):
            falten["webbplats"] = p["website"]
        try:
            befintligt, _ = await synk.skapa(storage, tenant_id, "bolag", falten, kalla="iris", via="system", aktor="iris:mote")
        except synk.OgiltigPost:
            # Ett organisationsnummer eller en adress som inte går att läsa ska inte hindra bolaget.
            befintligt, _ = await synk.skapa(storage, tenant_id, "bolag", {"namn": p["company_name"], "relation": "prospekt"},
                                             kalla="iris", via="system", aktor="iris:mote")
        skapat = True
    else:
        skapat = False
    if not befintligt.get("prospect_id"):
        befintligt = await lagring.uppdatera_post(storage, tenant_id, "bolag", befintligt["id"], {"prospect_id": str(p["id"])}) or befintligt
    return befintligt, skapat


async def _person(storage: Any, tenant_id: str, bolag_id: str, *, epost: str | None, namn: str | None,
                  titel: str | None, kalla_typ: str, kalla_namn: str) -> dict[str, Any] | None:
    """Personen med adressen, ny eller befintlig. En befintlig person ändras inte."""
    if not epost:
        return None
    finns = await lagring.hitta_poster(storage, tenant_id, "person", "epost", [epost.strip().lower()])
    if finns:
        return finns[0]
    falten: dict[str, Any] = {"epost": epost, "bolag_id": bolag_id, "kalla_typ": kalla_typ, "kalla_namn": kalla_namn,
                              "rattslig_grund": "berattigat_intresse"}
    if namn:
        falten["namn"] = namn
    if titel:
        falten["titel"] = titel
    try:
        post, _ = await synk.skapa(storage, tenant_id, "person", falten, kalla="iris", via="system", aktor="iris:mote")
    except synk.OgiltigPost:
        return None
    return post


async def _steg_id(storage: Any, tenant_id: str) -> str:
    steg = [s for s in await objekt.lista_steg(storage, tenant_id) if s.get("typ") == "oppen"]
    for s in steg:
        if str(s.get("namn") or "").strip().casefold() == STEG.casefold():
            return s["id"]
    return min(steg, key=lambda s: abs(int(s.get("sannolikhet") or 0) - _STEGETS_SANNOLIKHET))["id"]


async def _affar(storage: Any, tenant_id: str, bolag: dict[str, Any], person: dict[str, Any] | None) -> dict[str, Any]:
    """Bolagets öppna affär (den senast ändrade), eller en ny i steget Möte bokat."""
    oppna = [a for a in await lagring._valj(storage, tenant_id, "crm_affarer", lika={"bolag_id": bolag["id"]}, levande=True)
             if not a.get("avslutad_at")]
    if oppna:
        return max(oppna, key=lambda a: str(a.get("updated_at") or ""))
    falten: dict[str, Any] = {"namn": bolag.get("namn") or STEG, "bolag_id": bolag["id"], "steg_id": await _steg_id(storage, tenant_id)}
    if person:
        falten["person_id"] = person["id"]
    return await objekt.skapa(storage, tenant_id, "affar", falten, kalla="iris", via="system", aktor="iris:mote")


def _tid(varde: Any) -> str | None:
    return varde.isoformat() if hasattr(varde, "isoformat") else (str(varde) if varde else None)


def webhookdata(mote: dict[str, Any], *, bolag_id: str, affar_id: str | None, ombokat: bool) -> dict[str, Any]:
    """`meeting.booked`: fältnamn som de andra händelserna, och inga personuppgifter (varken
    deltagarens namn eller adress, och ingen plats)."""
    return {
        "object": "meeting", "id": str(mote["id"]), "starts_at": _tid(mote.get("start_at")), "ends_at": _tid(mote.get("slut_at")),
        "timezone": mote.get("tidszon"), "format": mote.get("form"), "company_id": bolag_id, "deal_id": affar_id,
        "lead_id": str(mote["prospect_id"]), "rescheduled": ombokat,
    }


async def vid_bekraftat_mote(storage: Any, tenant_id: str, *, mote: dict[str, Any], ombokat: bool = False) -> dict[str, Any] | None:
    """Bolaget, personerna och affären för ett bekräftat möte. Returnerar fälten
    som knyter mötet (`crm_bolag_id`, `crm_affar_id`), eller None utan tillägget.
    Fäller aldrig bekräftelsen."""
    try:
        if not await tillgang.har_tillgang(storage, tenant_id):
            return None
        rad = await storage.get_prospect(tenant_id, str(mote["prospect_id"]))
        if not rad or rad.get("origin") in ("example", "test"):
            return None
        p = _urval(rad)
        bolag, _ = await _bolag(storage, tenant_id, p)
        if bolag is None:
            return None
        kontakt = None
        if p.get("origin") != "ring" and p.get("contact_name"):
            kontakt = await _person(storage, tenant_id, bolag["id"], epost=p.get("contact_email"), namn=p.get("contact_name"),
                                    titel=p.get("contact_role"), kalla_typ="bolagets_webbplats",
                                    kalla_namn="Bolagets webbplats, hittad av Iris")
        deltagare = None
        if mote.get("deltagare_epost") and str(mote["deltagare_epost"]).lower() != str(p.get("contact_email") or "").lower():
            deltagare = await _person(storage, tenant_id, bolag["id"], epost=mote["deltagare_epost"], namn=mote.get("deltagare_namn"),
                                      titel=None, kalla_typ="svar_pa_mejl", kalla_namn="Svar på ett mejl från Iris")
        affar = await _affar(storage, tenant_id, bolag, deltagare or kontakt)
        from . import webhooks

        await webhooks.koa(storage, tenant_id, [("meeting.booked", webhookdata(mote, bolag_id=bolag["id"], affar_id=affar["id"], ombokat=ombokat))])
        return {"crm_bolag_id": bolag["id"], "crm_affar_id": affar["id"]}
    except Exception:  # noqa: BLE001 — CRM:et får aldrig fälla ett bekräftat möte
        logger.exception("Mötet %s kunde inte knytas till ett bolag i CRM:et (%s)", mote.get("id"), tenant_id)
        return None
