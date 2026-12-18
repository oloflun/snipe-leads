"""Verktyg för leads-agenterna (onboarding, outreach). Samma princip som
app/agent/tools.py: tenant kommer ALDRIG från ett verktygsargument (INV-
SEC-002) — den läses ur kontexten, satt av servern.

INV-SEC-004: inget verktyg här kan skicka. queue_outreach_draft skriver
ENDAST till send_queue med status='queued' — app/leads/scheduler.py är den
enda kodvägen som någonsin sätter status='sent'.

Varje verktyg är en tunn @function_tool-wrapper runt en vanlig, testbar
async-funktion (_impl-suffix) — SDK:ns ToolContext är omständlig att
konstruera direkt i ett test, så testerna anropar _impl-funktionerna med
en vanlig Context-instans i stället för att gå via verktygsprotokollet.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any

from agents import RunContextWrapper, function_tool

from ..leads.autonomy import allowed_action
from ..leads.language_gate import LanguageGateError, check_send_gate
from ..leads.outreach_playbook import finalize_outreach_body
from ..leads.signatur import HALSNING, med_signatur, normalisera as normalisera_signatur
from ..leads.timing_gate import check_cold_outreach_gate
from ..leads.utskicksfot import (
    avregistreringslank,
    bygg_fot,
    byt_fot,
    jagform,
    minimalfot,
)
from ..notifications.prioriterat_mejl import skicka_prioriterat
from .leads_context import OnboardingContext, OutreachContext


async def _save_context_doc_impl(onboarding: OnboardingContext, kind: str, content: str) -> str:
    if kind not in ("product_marketing", "customer_research", "retention_playbook"):
        return json.dumps({"error": f"Okänd kind: {kind}"})
    doc = await onboarding.storage.save_context_doc(
        onboarding.tenant_id, kind=kind, content=content, source="onboarding-agent"
    )
    onboarding.saved_docs.append(doc)
    if kind == "product_marketing":
        from ..leads.context_pack import materialize_product_marketing

        materialize_product_marketing(onboarding.tenant_id, content)
    return json.dumps({"saved": True, "kind": kind, "version": doc["version"]}, ensure_ascii=False)


async def _mark_onboarding_done_impl(onboarding: OnboardingContext) -> str:
    onboarding.done = True
    return json.dumps({"done": True})


#: Markör för "källan skickades inte in": då läses den via tråden.
_LAS_KALLAN: Any = object()


async def _med_lagstadgad_fot(
    outreach: OutreachContext, brodtext: str, *, sprak: str = "sv", kontakt_kalla: Any = _LAS_KALLAN
) -> str:
    """Lägger på avsändaridentifikation, ändamål, källa och avregistreringslänk.

    KODEN skriver den, inte modellen — se app/leads/utskicksfot.py för varför.
    Det här är den enda anropsplatsen, och den ligger vid köningen så att den
    text en människa granskar i dashboarden är exakt den text som skickas.

    SAKNAS UNDERLAGET LÄGGS INGEN FOT PÅ, och det är avsiktligt. En halv
    sidfot hade passerat regel 2 (länken finns) och fallit på regel 1 med ett
    diffust "sidfoten saknar postadress" — medan den verkliga orsaken är att
    tenanten aldrig fyllt i sina bolagsuppgifter. Utan fot fälls utskicket av
    regel 1 med hela listan över vad som saknas, vilket är det besked som går
    att åtgärda.
    """
    return await lagstadgad_fot(
        outreach.storage,
        outreach.tenant_id,
        outreach.prospect_email,
        brodtext,
        sprak=sprak,
        # Köningen har redan prospektet och skickar in källan (granskningen
        # 2026-12-06: två läsningar per utkast i onödan); andra vägar läser den.
        kontakt_kalla=await _kontaktens_kalla(outreach) if kontakt_kalla is _LAS_KALLAN else kontakt_kalla,
    )


async def _kontaktens_kalla(outreach: OutreachContext) -> str | None:
    """Leadets `kontakt_kalla` (migration 203), via tråden. None när tråden eller
    prospektet inte går att läsa: då gäller fotens vanliga källa."""
    try:
        trad = await outreach.storage.get_outreach_thread(outreach.tenant_id, outreach.thread_id)
        if not trad or not trad.get("prospect_id"):
            return None
        prospekt = await outreach.storage.get_prospect(outreach.tenant_id, str(trad["prospect_id"]))
    except Exception:  # noqa: BLE001 — foten ska aldrig fälla köningen
        return None
    return (prospekt or {}).get("kontakt_kalla")


async def lagstadgad_fot(
    storage,
    tenant_id: str,
    prospect_email: str | None,
    brodtext: str,
    *,
    kontakt_kalla: str | None = None,
    sprak: str = "sv",
) -> str:
    """Foten för en brödtext, eller texten oförändrad när underlaget saknas
    (se _med_lagstadgad_fot). Också Godkänn och skicka går hit
    (scheduler.skicka_godkant): ett utkast skrivet innan kundregistret var
    ifyllt får sin fot när det godkänns, i stället för att stoppas av regel 1.

    byt_fot och inte med_fot (2026-10-20): en fot byggd NÄR registret var
    ofyllt saknar policyrad och org.nr, och med_fot lät den stå kvar — 65
    köposter i main var blockerade av regel 2 fast policy_url var åtgärdbar.
    Blocket byts mot den aktuella foten; avregistreringstoken är idempotent
    per (tenant, adress) så länken i tidigare mejl fortsätter gälla."""
    from ..leads.sources.base import Prospect
    from ..leads.utskicksfot import fotkalla

    bas_url, underlag = await _fotunderlag(storage, tenant_id)

    # Org.nr och postadress är inte krav (Anton 2026-10-10): foten tar med dem
    # när kundregistret har dem.
    if not (bas_url and underlag["foretagsnamn"] and prospect_email):
        return brodtext

    token = await storage.avregistreringstoken(tenant_id, email=prospect_email)
    # En kontakt med en registrerad källa (Kaspr) får alltid meningen om
    # varifrån uppgiften kom, också hos en kund med den minimala foten:
    # Kasprs villkor (15.2) kräver att källan sägs i mejlet.
    underlag["minimal"] = underlag["minimal"] and not kontakt_kalla
    # Detsamma gäller kundens egen fot (egen_fot.ny_text gör samma bedömning).
    if kontakt_kalla:
        underlag["egen"] = None
    return byt_fot(
        brodtext,
        fot=bygg_fot(
            **underlag,
            lank=avregistreringslank(bas_url, token),
            # Varifrån kontakten kom (migration 203, P12): Kaspr sägs vid namn.
            kalla=fotkalla(kontakt_kalla),
            # Samma bedömning som send_guard regel 4 får i scheduler. En kontakt
            # med en registrerad källa (Kaspr) får alltid källmeningen, också
            # till en adress som ser ut som en funktionsadress (granskningen K2).
            personlig=bool(kontakt_kalla)
            or Prospect(company_name="", contact_email=prospect_email).epost_ar_personlig,
            # Avregistreringsraden på utkastets språk (P3); resten av foten är svensk.
            sprak=sprak,
        ),
    )


async def _fotunderlag(storage, tenant_id: str) -> tuple[str, dict]:
    """Den publika adressen och det ur kundregistret och inställningarna som
    foten byggs av. En källa för utskickets fot och för provfoten, så att
    förhandsvisningen aldrig visar en annan fot än den som skickas."""
    from ..config import get_settings  # lokalt: undviker cirkulär import vid modulladdning

    tenant = await storage.get_tenant(tenant_id) or {}
    # "…mejl från mig" när kunden valt jag-form (Anton 2026-12-10). En
    # inställning som inte går att läsa ger "oss": foten fäller aldrig köningen.
    # Samma sak för den minimala foten (Anton 2026-12-11): går valet inte att
    # läsa byggs den vanliga foten, som bär alla upplysningar.
    from ..leads import egen_fot as egen_fot_modul

    foretagsnamn = str(tenant.get("juridiskt_namn") or tenant.get("company_name") or tenant.get("name") or "").strip()
    policy_url = str(tenant.get("policy_url") or "").strip()
    try:
        installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
        jag, minimal = jagform(installningar), minimalfot(installningar)
        # Kundens egen fot (Anton 2026-12-11) gäller bara så länge den håller
        # mot spärren: byts namnet eller policylänken under Företaget går
        # Snajps fot ut i stället för en fot som regel 1 eller 2 stoppar.
        egen, _ = egen_fot_modul.gallande(installningar, foretagsnamn=foretagsnamn, policy_url=policy_url)
    except Exception:  # noqa: BLE001
        jag, minimal, egen = False, False, None
    return get_settings().publik_bas_url, {
        "foretagsnamn": foretagsnamn,
        "orgnr": str(tenant.get("orgnr") or "").strip(),
        "postadress": str(tenant.get("postal_address") or "").strip(),
        "kontakt_epost": str(tenant.get("contact_email") or "").strip(),
        # Ur kundregistret (migration 073). Saknas den byggs foten utan
        # policyrad och send_guard regel 2 blockerar med besked — samma
        # fail-closed-mönster som resten av underlaget.
        "policy_url": policy_url,
        "jag": jag,
        "minimal": minimal,
        "egen": egen,
    }


async def provfot(
    storage, tenant_id: str, *, sprak: str = "sv", personlig: bool = True, utan_egen: bool = False
) -> str:
    """Kundens fot så som den står i ett utskick, med provlänken i stället för
    ett leads kod (`/a/prov` avregistrerar ingen). För signaturens
    förhandsvisning och testmejl (Anton 2026-12-11: hela mejlet ska synas som
    mottagaren ser det). Tom när underlaget saknas, som i utkastet.
    `utan_egen`: foten som går ut om kunden tar bort sin egen."""
    bas_url, underlag = await _fotunderlag(storage, tenant_id)
    return provfot_ur(bas_url, underlag, sprak=sprak, personlig=personlig, utan_egen=utan_egen)


def provfot_ur(
    bas_url: str,
    underlag: dict,
    *,
    sprak: str = "sv",
    personlig: bool = True,
    utan_egen: bool = False,
    fullstandig: bool = False,
) -> str:
    """Provfoten ur ett redan läst underlag (`_fotunderlag`). Signaturvyn
    bygger åtta fötter ur ett underlag i stället för att läsa kunden åtta gånger.

    `fullstandig`: Snajps fot i sin hela form, också när kunden har den korta
    foten eller en egen. Det är exemplet som bär stycket till namngivna
    personer, och det ska gå att se också hos en kund som inte får det."""
    from ..leads.utskicksfot import provlank

    if not (bas_url and underlag["foretagsnamn"]):
        return ""
    if fullstandig:
        underlag = {**underlag, "egen": None, "minimal": False}
    elif utan_egen:
        underlag = {**underlag, "egen": None}
    # Språket sätter avregistreringsraden själv på länken (`?l=en`).
    return bygg_fot(**underlag, lank=provlank(bas_url), personlig=personlig, sprak=sprak)


async def _queue_outreach_draft_impl(
    outreach: OutreachContext,
    *,
    subject: str,
    body: str,
    language_state: str,
    humanizer_variant: str,
    force_review: bool = False,
    stilkontroll: bool = False,
    kampanj_id: str | None = None,
    #: Utkastets struktur (app/leads/utkaststruktur.py): B prövas mot sina
    #: egna regler, så att varje B-mejl inte flaggas för att det slutar med
    #: sin fråga.
    struktur: str = "a",
    #: A-formens ordtak (erbjudanden.ORDTAK, Anton 2026-11-06), samma tak som
    #: kedjans stilgrind prövade; None = stilkontrollens eget.
    ordtak: int | None = None,
    #: Uppläggets val för utkastet (app/leads/upplagg.Val, planen P6): grinden
    #: prövar uppläggets regler, och valet sparas på tråden med första mejlet.
    #: None = strukturen och taket ovan, som förut.
    upplagg_val: object | None = None,
    #: Demolänken (app/leads/demolank.py) i utkastet. False bara för svar i
    #: ett levande samtal (app/leads/svar.py).
    demolank: bool = True,
    #: Kodens eget stycke (mötets tider, planen 2026-12-04 del E): läggs till
    #: EFTER korrekturen, så att varken korrekturen eller humaniseraren kan
    #: ändra ett datum eller ett klockslag.
    kodstycke: str | None = None,
    #: Mötesdata bredvid texten (outreach_messages.mote_data, migration 179):
    #: våra förslag eller vår bekräftelse, som sparas och prövas vid utskicket.
    mote_data: dict | None = None,
    #: Den som svarade, när det är någon annan än kontakten: hälsningen gäller
    #: hen (Sebbe 2026-12-13). None = leadets kontakt.
    mottagare: str | None = None,
    mottagare_signerade: bool = False,
    #: Hälsningsfrasen före signaturen (kundens tonval). None = standard.
    avslutning: str | None = None,
    #: Sätts till den slutliga brödtexten (hälsning, korrektur och kodens
    #: stycke, före signaturen), för anroparen som sparar förslagen.
    brodtext_ut: list[str] | None = None,
) -> str:
    # Textkvalitetslagret (app/textkvalitet.py): sista efterkontrollen innan
    # texten kan nå en kund. Platshållare ("[förnamn]") kontrolleras på
    # RÅTEXTEN — finalize_outreach_body raderar dem annars tyst och lämnar
    # "Hej ," eller en mening med ett saknat ord, vilket är exakt de fel
    # kunder har sett. Därefter putsas den strippade texten, med
    # LLM-korrektur bara om något flaggats. Kvarstår en allvarlig
    # anmärkning tvingas utkastet till mänsklig granskning — åt det
    # försiktiga hållet, precis som force_review. Allt körs FÖRE sidfoten,
    # som är kodens egen text.
    from ..textkvalitet import kontrollera, sakra_utgaende_text

    sprak = "en" if language_state == "en_confirmed" else "sv"
    platshallare = [
        a for a in kontrollera(body, sprak=sprak).allvarliga if a.kod == "platshallare"
    ]

    finalized_body = finalize_outreach_body(body)
    # Hälsningsraden avgörs i kod (Sebbe 2026-10-11): personens förnamn när
    # mottagaren är namngiven, annars bolagets namn — aldrig "kontaktpersoner"
    # eller en text utan hälsning. Före korrekturen, så att den läser den
    # slutliga formen. Se app/leads/halsning.py.
    from ..leads.halsning import normalisera_utkast

    trad = await outreach.storage.get_outreach_thread(outreach.tenant_id, outreach.thread_id) or {}
    prospekt = (
        await outreach.storage.get_prospect(outreach.tenant_id, str(trad["prospect_id"]))
        if trad.get("prospect_id")
        else None
    ) or {}
    finalized_body = normalisera_utkast(
        finalized_body,
        kontakt=mottagare or prospekt.get("contact_name"),
        bolag=prospekt.get("company_name"),
        sprak=sprak,
        epost=outreach.prospect_email if mottagare else prospekt.get("contact_email"),
        svar=bool(trad.get("last_inbound_at")),
        signerat=bool(mottagare) and mottagare_signerade,
    )
    # Hälsningspasset kan göra "Hej Per," till "Hej," och mejlet till ni-form;
    # ämnesraden följer med (omskrivningen 2026-10-29: "Support 24/7 för dina
    # kunder" över ett "Hej,").
    if sprak != "en" and not kampanj_id and not trad.get("last_inbound_at"):
        from ..leads.erbjudanden import till_ni
        from ..leads.stilkontroll import namngiven

        if not namngiven(finalized_body):
            subject = till_ni(subject)
    # En kampanj är samma människoskrivna text till hela listan: korrektur bara
    # när något flaggats, inte ett modellanrop per mottagare.
    kvalitet = await sakra_utgaende_text(finalized_body, sprak=sprak, alltid_korrektur=not kampanj_id)
    finalized_body = kvalitet.text
    granskningsskal: str | None = None
    if kvalitet.kraver_granskning or platshallare:
        force_review = True
        delar = [a.beskrivning for a in platshallare] + (
            [kvalitet.sammanfattning()] if kvalitet.kraver_granskning else []
        )
        granskningsskal = "; ".join(delar)
    if kodstycke:
        finalized_body = f"{finalized_body.rstrip()}\n\n{kodstycke.strip()}"
    if brodtext_ut is not None:
        brodtext_ut.append(finalized_body.strip())

    # Stilkontrollen (app/leads/stilkontroll.py) för kalla första mejl: AI-
    # och robotmarkörer, och samma ingång eller uppmaning som ett annat utkast
    # som väntar på granskning (körningens andra mejl). Fäller inget, men ett
    # fynd tvingar granskning, och skälet står på köposten (`held`) så att
    # granskaren ser det.
    if stilkontroll:
        from ..leads import stilkontroll as stil

        andra = [
            str(r.get("body") or "")
            for r in await outreach.storage.list_review_queue(outreach.tenant_id)
            if r.get("thread_id") != outreach.thread_id
        ]
        # En uppföljning har egna regler: den får sluta med en fråga och börja i
        # det vi sett (stilkontroll.UPPFOLJNINGSREGLER, 2026-12-13).
        ar_uppfoljning = int(outreach.sequence_index or 0) > 0 and not upplagg_val
        stilfynd = stil.kontrollera(
            finalized_body, struktur=struktur, tak=ordtak, bolag=prospekt.get("company_name"),
            regler=upplagg_val.upplagg.grindregler(ordtak) if upplagg_val
            else stil.UPPFOLJNINGSREGLER if ar_uppfoljning else None,
        ).anmarkningar + stil.mot_andra(
            finalized_body, andra, struktur=struktur
        )
        if upplagg_val:
            from ..leads.upplagg import fynd_mot_upplagg

            stilfynd += fynd_mot_upplagg(finalized_body, upplagg_val.upplagg)
        if ar_uppfoljning:
            stilfynd = stil.i_uppfoljning(stilfynd)
        elif (
            not (upplagg_val and upplagg_val.upplagg.eget)
            and not kampanj_id
            and int(outreach.sequence_index or 0) == 0
        ):
            # Ämnesraden i första mejlet (Sebbe 2026-12-18, app/leads/amnesrad.py):
            # kvarstår ett fynd efter kedjans omskrivningar går mejlet till en
            # människa, aldrig ut som det står. Också med ett uttryckligt A/B
            # (development 2026-12-18: "service på portar och dörrar" köades
            # utan skäl när B valts); bara kundens egna upplägg styr själva.
            from ..leads import amnesrad
            from ..textkvalitet import Anmarkning

            stilfynd += [
                Anmarkning(f.kod, f"Stil: {f.beskrivning}", allvarlig=True)
                for f in amnesrad.fynd(subject, brodtext=finalized_body)
            ]
        if stilfynd:
            force_review = True
            granskningsskal = "; ".join(
                [*([granskningsskal] if granskningsskal else []), *(a.beskrivning for a in stilfynd)]
            )

    # Målgruppsgrindens flagga (Sebbe 2026-12-15, INV-LEADS-ICP-001): okänd
    # storlek eller okänt ägande går aldrig ut utan att en människa sett
    # leadet, oavsett autonominivå. Åt det försiktiga hållet, som ovan.
    from ..leads.rangpoang import flaggat

    if flaggat(prospekt):
        force_review = True
        granskningsskal = "; ".join(
            [*([granskningsskal] if granskningsskal else []), "Okänd storlek/okänt ägande: kontrollera bolaget."]
        )

    # Signaturen (kodens text, inte modellens) läggs på efter kvalitets-
    # kontrollen och före foten — vid köningen, så att granskningstexten är
    # utskickstexten. Se app/leads/signatur.py. Inställningarna läses här och
    # återanvänds av autonomigrinden nedan — en läsning, inte två.
    agent_settings = await outreach.storage.get_agent_settings(
        outreach.tenant_id, agent_type="leads"
    )
    # Den ansvarigas egen signatur före arbetsytans, och signaturens val av
    # nya utskick eller uppföljningar (Inställningar › Mejl › Signatur).
    from ..leads.signatur import for_trad as signatur_for_trad

    signatur = signatur_for_trad(
        agent_settings, prospekt=prospekt, uppfoljning=int(outreach.sequence_index or 0) > 0,
        tenant_id=outreach.tenant_id,
    )
    if signatur:
        finalized_body = med_signatur(finalized_body, signatur, halsning=avslutning or HALSNING[sprak])

    # Demolänken (Anton 2026-11-15, app/leads/demolank.py): kodens rad efter
    # brödtexten och före hälsningsfrasen, efter kvalitets- och stilkontrollen
    # (den är kodens text) och före foten. Aldrig i ett svar i ett levande
    # samtal (svar.py skickar demolank=False).
    if demolank:
        from ..leads import demolank as demo

        finalized_body = await demo.lagg_till(
            outreach.storage,
            outreach.tenant_id,
            outreach.thread_id,
            finalized_body,
            sprak=sprak,
            installningar=agent_settings,
        )
    # Utkastets struktur A/B på tråden (migration 116), satt av första mejlet:
    # mätningen per struktur läser den. Uppföljningar har sequence_index > 0.
    if stilkontroll and outreach.sequence_index == 0 and not kampanj_id:
        try:
            await outreach.storage.satt_trad_struktur(outreach.tenant_id, outreach.thread_id, struktur)
            if upplagg_val:
                # Upplägget och testets arm (migration 195), och produkten på
                # leadet när körningen inte redan satt den.
                from ..leads.upplagg import spara_val

                await spara_val(outreach.storage, outreach.tenant_id, outreach.thread_id, upplagg_val)
                if upplagg_val.produkt and trad.get("prospect_id"):
                    await outreach.storage.satt_prospekt_produkt(
                        outreach.tenant_id, str(trad["prospect_id"]), upplagg_val.produkt["id"], bara_tom=True
                    )
        except Exception:  # noqa: BLE001 — mätningen får inte fälla köningen
            logging.getLogger("snajp-support.leads").exception("Kunde inte spara strukturen för tråd %s", outreach.thread_id)

    finalized_body = await _med_lagstadgad_fot(
        outreach, finalized_body, sprak=sprak, kontakt_kalla=prospekt.get("kontakt_kalla")
    )
    try:
        check_send_gate(language_state=language_state, humanizer_variant=humanizer_variant)
    except LanguageGateError as error:
        outreach.escalated = True
        outreach.escalation_reason = f"Språkgrinden vägrade köa utkastet: {error}"
        return json.dumps({"queued": False, "error": str(error)}, ensure_ascii=False)

    # Ett väntande utkast per tråd (2026-10-08). Kön har ingen koppling till
    # VILKET utkast en post gäller: sändaren tar trådens senaste osända. Två
    # jobb för samma lead gav två utkast, och ett godkänt utkast hade gått ut
    # med det nyare, ogranskade utkastets text. Ett godkänt utkast står kvar
    # (granskaren har sagt ja till just det); ett ogranskat ersätts.
    from ..leads.scheduler import godkannande

    vantande = await outreach.storage.list_pending_sends(outreach.tenant_id, outreach.thread_id)
    if any(p.get("status") == "queued" and godkannande(p) for p in vantande):
        return json.dumps(
            {"queued": False, "error": "Ett godkänt utkast väntar redan på att skickas i den här tråden."},
            ensure_ascii=False,
        )
    # Ett osänt utkast utan aktiv köpost räknas också (Telecom Buddy
    # 2026-11-18: utkastet låg kvar utan post och hade annars blivit ett andra
    # väntande utkast i tråden). Det ersatta syns i konversationen och går att
    # återställa där (migration 149).
    ersatt = await outreach.storage.get_pending_outreach_message(outreach.tenant_id, outreach.thread_id)
    if vantande or ersatt:
        await outreach.storage.cancel_pending_sends(outreach.tenant_id, outreach.thread_id)
    if ersatt:
        from ..leads import konversation

        await konversation.logga(
            outreach.storage, outreach.tenant_id, prospect_id=trad.get("prospect_id"),
            thread_id=outreach.thread_id, typ="utkast_ersatt", detalj={"message_id": str(ersatt["id"])},
        )

    now = datetime.now(timezone.utc)
    timing = check_cold_outreach_gate(now)
    # Köar ändå om vi är utanför fönstret just NU — scheduled_at sätts till
    # nästa dag 08:00 lokal tid i stället för "nu". Schemaläggaren kör
    # grindarna igen ändå vid faktisk utskickstid (Del J).
    # nasta_sandtid: nästa vardag 08:00 svensk tid. Förut sattes dagens 08:00
    # UTC, en tid som redan passerat (ofarligt, grinden prövar igen, men fel).
    from ..leads.utkaststatus import nasta_sandtid

    nasta = None if timing.allowed else nasta_sandtid(now, now=now)
    scheduled_at = datetime.fromisoformat(nasta) if nasta else now

    # Kundens autonominivå avgör om utkastet får gå till schemaläggaren eller
    # måste granskas av en människa först. Regeln bor i app/leads/autonomy.py
    # och anropas från exakt två ställen — här och i scheduler.process_due_item.
    #
    # `force_review` åsidosätter autonomin ÅT DET FÖRSIKTIGA HÅLLET, aldrig
    # tvärtom: ett svar i ett levande samtal (app/leads/svar.py) granskas av
    # en människa, oavsett vilken nivå kunden valt för den utgående
    # sekvensen. Enda undantaget är möteslogistiken på `meeting` bakom
    # arbetsytans brytare (del G1, autonomy.motesutskick_action): där skickar
    # svar.py force_review=False, och nivån avgörs här som för en uppföljning.
    # Två skäl till granskning oavsett nivå (2026-10-07): en testkörning
    # skickar aldrig till riktiga bolag, och utan schemaläggare
    # (SEND_QUEUE_POLL_SECONDS osatt, i dag i båda miljöerna) blev ett
    # 'queued' utkast liggande osynligt — varken skickat eller granskningsbart.
    from ..config import get_settings

    if force_review or outreach.is_test or get_settings().send_queue_poll_seconds <= 0:
        queue_status = "awaiting_review"
    else:
        action = allowed_action(agent_settings.get("autonomy"), outreach.sequence_index)
        queue_status = "queued" if action == "send" else "awaiting_review"

    # Mejlvalet och avsändaren (tillägg A punkt 5, planen P2): utan gjort val
    # eller utan avsändare köas inget utskick, på någon väg. Utkastet skrivs
    # som vanligt och läggs för granskning med skälet, så att det syns och
    # går att godkänna när valet är gjort.
    if queue_status == "queued":
        from ..leads.scheduler import SG_BLOCKERA, avsandarens_sparr

        sparr, _ = await avsandarens_sparr(outreach.storage, outreach.tenant_id, outreach.thread_id)
        if sparr is not None and sparr.atgard == SG_BLOCKERA:
            queue_status = "awaiting_review"
            granskningsskal = "; ".join([*([granskningsskal] if granskningsskal else []), sparr.skal])
            # Utkastet når aldrig sändaren, så stoppet anmäls här: en kund på
            # autopilot utan mejlval hade annars fastnat utan att Snajp såg det
            # (P4, granskningen 2026-12-06 S2). Kastar aldrig.
            from ..leads import stoppat_utskick

            await stoppat_utskick.anmal(outreach.storage, outreach.tenant_id, sparr.regel, sparr.orsak, now=now)

    result = await outreach.storage.queue_outreach_message(
        outreach.tenant_id,
        thread_id=outreach.thread_id,
        body=finalized_body,
        subject=subject,
        humanizer_variant=humanizer_variant,
        scheduled_at=scheduled_at,
        status=queue_status,
        gate_checks={"held": granskningsskal} if granskningsskal else None,
        **({"kampanj_id": kampanj_id} if kampanj_id else {}),
    )
    outreach.queued = True
    if mote_data:
        await outreach.storage.satt_mote_data(outreach.tenant_id, result["message"]["id"], data=mote_data)
    svar = {
        "queued": True,
        "queue_item_id": result["queue_item"]["id"],
        "status": queue_status,
        "awaiting_review": queue_status == "awaiting_review",
    }
    if granskningsskal:
        svar["textkvalitet"] = granskningsskal
    return json.dumps(svar, ensure_ascii=False)


async def _request_human_handoff_impl(outreach: OutreachContext, reason: str) -> str:
    """Den faktiska överlämningspunkten i leads.

    ## Varför mejlet skickas här och inte i `app/leads/handoff.py`

    `handoff.py` bär namnet, men `route_handoff()` där har INGEN
    produktionsanropare — `app/leads/autonomy.py` säger det rakt ut på två
    ställen ("handoff.py saknar produktionsanropare", och autonominivån
    `meeting` är avstängd just därför). Att koppla mejlet dit hade gett en
    sändväg som aldrig går.

    Det här är i stället choke pointen som faktiskt körs: den anropas dels av
    verktyget `request_human_handoff` (modellens väg), dels av fyra kodvägar i
    `leads_agent.run_outreach_draft` — brutet utdatakontrakt, tom brödtext,
    kvarstående ostött påstående efter reparation, och brutet kontrakt i
    reparationsstegen. Alla fyra slutar med att utkastet INTE köas och att en
    människa måste ta över.
    """
    outreach.escalated = True
    outreach.escalation_reason = reason

    # Nyckeln är TRÅDEN, inte anropet. Modellen kan anropa verktyget flera
    # gånger i samma körning, och kodvägarna i run_outreach_draft kan följa på
    # varandra (en reparationsrunda som själv bryter kontraktet). Det är en
    # överlämning, alltså ett mejl.
    await skicka_prioriterat(
        "Leads-tråd lämnad till människa",
        tenant_id=outreach.tenant_id,
        # Tråd-id, inte prospektets mejladress. Adressen är personuppgift om en
        # utomstående, och tråd-id:t pekar ut samma sak för den som ska agera —
        # samma hållning som prioriterat_mejl:s docstring beskriver för kundens
        # ärendetext.
        vad=f"Utkastet i tråd {outreach.thread_id} köades inte.",
        varfor=reason,
        nyckel=f"leads-handoff:{outreach.tenant_id}:{outreach.thread_id}",
    )
    return json.dumps({"escalated": True, "reason": reason}, ensure_ascii=False)


@function_tool
async def save_context_doc(
    ctx: RunContextWrapper[OnboardingContext], kind: str, content: str
) -> str:
    """Sparar ett kontextdokument från onboarding-samtalet.

    Args:
        kind: Ett av product_marketing, customer_research, retention_playbook.
        content: Det insamlade innehållet, på svenska.
    """
    return await _save_context_doc_impl(ctx.context, kind, content)


@function_tool
async def mark_onboarding_done(ctx: RunContextWrapper[OnboardingContext]) -> str:
    """Markerar onboarding som klar (alla tre kontextdokument insamlade)."""
    return await _mark_onboarding_done_impl(ctx.context)


@function_tool
async def queue_outreach_draft(
    ctx: RunContextWrapper[OutreachContext],
    subject: str,
    body: str,
    language_state: str,
    humanizer_variant: str,
) -> str:
    """Köar ett färdigt utkast för utskick. Skickar INGENTING direkt — bara
    lägger det i send_queue, som schemaläggaren senare kontrollerar
    grindarna mot igen (Del J).

    Args:
        subject: Ämnesraden, ren text.
        body: Brödtexten, plain text — ingen markdown.
        language_state: 'sv' eller 'en_confirmed', enligt trådens faktiska tillstånd.
        humanizer_variant: Vilken humanizer-skill som kördes sist (snajp:humanizer-svenska
            eller snajp:humanizer).
    """
    return await _queue_outreach_draft_impl(
        ctx.context,
        subject=subject,
        body=body,
        language_state=language_state,
        humanizer_variant=humanizer_variant,
    )


@function_tool
async def request_human_handoff(ctx: RunContextWrapper[OutreachContext], reason: str) -> str:
    """Flaggar tråden för mänsklig handoff. Agenten bokar aldrig själv och
    förhandlar aldrig pris (Fas E) — det här är det enda den kan göra när
    prospektet svarar positivt eller ställer en fråga agenten inte får
    besvara själv.

    Args:
        reason: Svensk motivering.
    """
    return await _request_human_handoff_impl(ctx.context, reason)


ONBOARDING_TOOLS = [save_context_doc, mark_onboarding_done]
OUTREACH_TOOLS = [queue_outreach_draft, request_human_handoff]
