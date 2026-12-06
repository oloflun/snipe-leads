"""Ringlistan och återkopplingen (leadsregel 15 och 17, Antons beställning 2026-10-07).

Två listor över samma sorts arbete, att ringa ett bolag:

* **Återkoppling:** Iris-leads som fått mejl (status `contacted`) och har ett
  telefonnummer, äldst kontakt först.
* **Ringlista:** bolag med bara telefon och namngiven VD (`origin='ring'`),
  ur skarpa körningar. En provkörnings ringbolag blir sedan 2026-11-24 en
  lista under Listor, "Ringlista, Iris <datum>", och hamnar inte här
  (api/leads.py:_spara_listspar). Om skarpa körningar ska göra likadant
  väntar på Antons beslut.

Varje samtal sparas i `lead_samtal` (migration 107) med ett utfall. Utfallet
flyttar prospektets status i samma anrop, så att mejlflödet och listorna
aldrig är oense: ej intresserad → `lost`, kontakta inte → `suppressed` (och
adressen spärras), möte → `meeting`. De tre avslutar leadet och stoppar allt
som väntar på att skickas. Ej svar och återkom håller leadet kvar; systemet
tar fram det igen när det är dags (`nasta_samtal`). Ett mejlsvar flyttar
statusen i app/leads/svar.py, och då försvinner leadet ur återkopplingen av
sig självt eftersom listan bara tar `contacted`.

Uppföljningsmejlen kommer från uppföljningssvepet på sitt eget schema, alltid
som utkast till granskning; samtalen och mejlen går parallellt.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from .scheduler import avbryt_utskick_for_prospekt
from .timing_gate import swedish_no_send_dates

Utfall = Literal["ej_svar", "aterkom", "ej_intresserad", "kontakta_inte", "mote"]

#: Utfall som avslutar leadet: statusen det får.
AVSLUTANDE: dict[str, str] = {"ej_intresserad": "lost", "kontakta_inte": "suppressed", "mote": "meeting"}

#: Ett obesvarat samtal kommer tillbaka efter så många arbetsdagar.
EJ_SVAR_ARBETSDAGAR = 2

_KLARA = {"lost", "suppressed", "meeting", "won"}
_EJ_PROSPEKT = {"example", "test"}


def _datum(varde: Any) -> date | None:
    if varde in (None, ""):
        return None
    if isinstance(varde, datetime):
        return varde.astimezone(timezone.utc).date() if varde.tzinfo else varde.date()
    if isinstance(varde, date):
        return varde
    text = str(varde)
    return datetime.fromisoformat(text).date() if "T" in text or " " in text else date.fromisoformat(text)


def plus_arbetsdagar(fran: date, antal: int) -> date:
    """Hoppar över helger och de svenska helgdagar då vi inte heller mejlar."""
    dag = fran
    while antal > 0:
        dag += timedelta(days=1)
        if dag.weekday() < 5 and dag not in swedish_no_send_dates(dag.year):
            antal -= 1
    return dag


def nasta_samtal(senaste: dict[str, Any] | None) -> date | None:
    """Dagen leadet ska ringas nästa gång. None = aldrig (avslutat).
    Inget samtal än = i dag (date.min sorterar först)."""
    if senaste is None:
        return date.min
    utfall = senaste.get("utfall")
    if utfall in AVSLUTANDE:
        return None
    if utfall == "aterkom":
        return _datum(senaste.get("aterkom_datum")) or date.min
    return plus_arbetsdagar(_datum(senaste.get("created_at")) or date.min, EJ_SVAR_ARBETSDAGAR)


def samtalslista(
    prospekter: list[dict[str, Any]],
    samtal: list[dict[str, Any]],
    forsta_kontakt: dict[str, Any],
    *,
    lista: Literal["aterkoppling", "ring"],
    idag: date,
    aterkom: dict[str, Any] | None = None,
    sparrade_nummer: frozenset[str] | set[str] = frozenset(),
    sparrade_orgnr: frozenset[str] | set[str] = frozenset(),
    webbplats_kravs: bool = True,
) -> list[dict[str, Any]]:
    """Raderna i en lista, de som ska ringas i dag först, sedan äldst först.

    `samtal` är tenantens samtal i skapandeordning; `forsta_kontakt` är
    prospekt-id → första skickade mejlets tid. `aterkom` är prospekt-id →
    konversationens återkomdatum (migration 149): ett lead som svarat
    "återkom" och har telefon står i återkopplingen från det datumet, så att
    konversationen och samtalen är samma arbetslista.

    `sparrade_nummer` (E.164) och `sparrade_orgnr` (tio siffror) är den
    gemensamma spärren för telefon (app/crm/sparr.py, migration 166): ett lead
    vars nummer eller organisationsnummer står där faller bort ur båda
    listorna. Där hör NIX-tvättens nummer hemma.

    Ringlistans rader bär efterkontrollens spår (`kontaktspar`, P8) och om
    raden kan bli ett lead med ett klick (`kan_bli_lead`, `lead_hinder`,
    efterkontroll.lead_hinder; `webbplats_kravs` är kundens val, regel 22).
    Utan värdet antas kravet, det försiktiga: knappen visas inte för en rad
    som vägen sedan hade godtagit, aldrig tvärtom."""
    from .efterkontroll import lead_hinder

    aterkom = aterkom or {}
    per_prospekt: dict[str, list[dict[str, Any]]] = {}
    for rad in samtal:
        per_prospekt.setdefault(str(rad["prospect_id"]), []).append(rad)

    rader = []
    for p in prospekter:
        if p.get("arkiverad_at") or p.get("origin") in _EJ_PROSPEKT:
            continue
        if lista == "ring":
            if p.get("origin") != "ring" or p.get("status") in _KLARA:
                continue
        elif (
            p.get("origin") == "ring"
            or not p.get("contact_phone")
            or not (p.get("status") == "contacted" or (p.get("status") == "replied" and str(p["id"]) in aterkom))
        ):
            continue
        if (sparrade_nummer or sparrade_orgnr) and _sparrad_for_telefon(p, sparrade_nummer, sparrade_orgnr):
            continue
        pid = str(p["id"])
        historik = per_prospekt.get(pid, [])
        senaste = historik[-1] if historik else None
        nasta = nasta_samtal(senaste)
        konv = _datum(aterkom.get(pid))
        if lista == "aterkoppling" and konv and nasta is not None and (
            senaste is None or (_datum(senaste.get("created_at")) or date.min) < konv
        ):
            # Konversationens datum gäller tills någon ringt på eller efter det.
            nasta = konv
        if nasta is None:
            continue
        kontaktad = _datum(forsta_kontakt.get(pid))
        rader.append(
            {
                "prospect_id": pid,
                "company_name": p.get("company_name"),
                "ort": p.get("ort"),
                "website": p.get("website"),
                "contact_name": p.get("contact_name"),
                "contact_role": p.get("contact_role"),
                "contact_phone": p.get("contact_phone"),
                "contact_email": p.get("contact_email"),
                "anstallda": p.get("anstallda"),
                "status": p.get("status"),
                "kontaktad": kontaktad.isoformat() if kontaktad else None,
                "antal_samtal": len(historik),
                "senaste_utfall": senaste.get("utfall") if senaste else None,
                "senaste_samtal": str(senaste["created_at"]) if senaste else None,
                "aterkom_datum": str(senaste["aterkom_datum"]) if senaste and senaste.get("aterkom_datum") else None,
                "nasta": None if nasta == date.min else nasta.isoformat(),
                "ring_idag": nasta <= idag,
                "_ordning": kontaktad or _datum(p.get("created_at")) or date.min,
                "_nasta": nasta,
                **(
                    {
                        "kontaktspar": p.get("kontaktspar") if isinstance(p.get("kontaktspar"), dict) else None,
                        "kan_bli_lead": (hinder := lead_hinder(p, webbplats_kravs=webbplats_kravs)) is None,
                        "lead_hinder": hinder,
                    }
                    if lista == "ring" else {}
                ),
            }
        )
    rader.sort(key=lambda r: (not r["ring_idag"], r["_nasta"] if not r["ring_idag"] else date.min, r["_ordning"]))
    for r in rader:
        del r["_ordning"], r["_nasta"]
    return rader


def _sparrad_for_telefon(p: dict[str, Any], nummer: frozenset[str] | set[str], orgnr: frozenset[str] | set[str]) -> bool:
    """Står leadets nummer eller organisationsnummer i telefonspärren? Ett
    värde som inte går att tolka kan inte matcha en spärr."""
    from ..crm import falt as crm_falt

    if nummer and p.get("contact_phone"):
        try:
            if crm_falt.telefon(p["contact_phone"]) in nummer:
                return True
        except crm_falt.FaltFel:
            pass
    if orgnr and p.get("orgnr"):
        try:
            if crm_falt.orgnr(p["orgnr"])[1] in orgnr:
                return True
        except crm_falt.FaltFel:
            pass
    return False


async def registrera(
    storage: Any,
    tenant_id: str,
    prospect: dict[str, Any],
    *,
    utfall: Utfall,
    aterkom_datum: date | None,
    anteckning: str | None,
    mote_start: datetime | None = None,
) -> dict[str, Any]:
    """Sparar samtalet och verkställer utfallet. Returnerar samtalsraden.

    `mote_start` (planen 2026-12-04, del E steg 12) är den frivilliga tiden
    för Möte bokat: med den blir mötet bekräftat av en människa, utan den får
    mötesposten läget utan_tid."""
    pid = str(prospect["id"])
    rad = await storage.add_lead_samtal(
        tenant_id, prospect_id=pid, utfall=utfall,
        aterkom_datum=aterkom_datum.isoformat() if aterkom_datum else None,
        anteckning=anteckning,
    )
    ny_status = AVSLUTANDE.get(utfall)
    if ny_status and utfall == "mote":
        # Möte bokat stoppar säljutskick men inte mötets logistik (del E).
        from . import moten

        trad = await storage.find_outreach_thread(tenant_id, prospect_id=pid)
        if trad:
            await moten.stall_in_saljutskick(storage, tenant_id, str(trad["id"]))
    elif ny_status:
        await avbryt_utskick_for_prospekt(storage, tenant_id, pid)
        if utfall == "kontakta_inte" and prospect.get("contact_email"):
            await storage.add_suppression(tenant_id, email=prospect["contact_email"], reason="kontakta inte (samtal)")
    elif prospect.get("status") in ("new", "ready"):
        # Ett samtal till ett bolag på ringlistan är en kontakt.
        ny_status = "contacted"
    if ny_status and ny_status != prospect.get("status"):
        await storage.update_prospect(tenant_id, pid, status=ny_status, status_kalla="manuell")
    await _i_konversationen(
        storage, tenant_id, prospect, utfall=utfall, aterkom_datum=aterkom_datum, har_tid=mote_start is not None
    )
    if utfall == "mote":
        await _motespost(storage, tenant_id, pid, mote_start)
    return rad


async def _motespost(storage: Any, tenant_id: str, prospect_id: str, start: datetime | None) -> None:
    """Mötesposten för Möte bokat i Samtal (del E steg 12), genom
    leads/moten.py (INV-MOTE-002). En tråd skapas om leadet saknar en: mötet
    hör till konversationen. Kastar aldrig: samtalet är sparat."""
    from . import moten

    try:
        trad = await storage.ensure_outreach_thread(tenant_id, prospect_id=prospect_id)
        trad = await storage.get_outreach_thread(tenant_id, str(trad["id"])) or trad
        start = await moten.i_arbetsytans_zon(storage, tenant_id, start)
        await moten.bekrafta_manuellt(storage, tenant_id, thread=trad, start=start)
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger("snajp-support.leads").exception("Mötesposten för %s gick inte att skapa", prospect_id)


async def _i_konversationen(
    storage: Any, tenant_id: str, prospect: dict[str, Any], *, utfall: str, aterkom_datum: date | None,
    har_tid: bool = False,
) -> None:
    """Samtalet i konversationen (migration 149, Antons beställning
    2026-11-22: "allt hänger ihop"). Återkom med datum blir konversationens
    återkomdatum, och ett bokat möte blir en notis till resten av arbetsytan.
    Själva samtalet visas i tråden ur lead_samtal. Kastar aldrig."""
    from . import konversation

    if utfall not in ("aterkom", "mote"):
        return
    try:
        trad = await storage.find_outreach_thread(tenant_id, prospect_id=str(prospect["id"]))
        if trad is None:
            return
        if utfall == "aterkom" and aterkom_datum:
            await storage.satt_trad_steg(tenant_id, str(trad["id"]), steg="aterkom", aterkom_datum=aterkom_datum)
        elif utfall == "mote" and not har_tid and prospect.get("status") not in ("meeting", "won"):
            # Med en tid loggar leads/moten.py händelsen när mötet bekräftas.
            await konversation.logga(
                storage, tenant_id, prospect_id=str(prospect["id"]), thread_id=str(trad["id"]), typ="mote",
                kalla="manuell", detalj={"via": "samtal"}, last=True,
            )
    except Exception:  # noqa: BLE001 — konversationen får inte fälla samtalet
        pass
