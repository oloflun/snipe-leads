"""Klassning av inkommande mejl: support, lead eller ej relaterat (plan del D).

Antons beställning 2026-10-01: Jev ska sortera kundtjänstinkorgen i vad som är
supportrelaterat, vad som inte hör hit alls, och vad som är ett lead — och
leads-kunder ska ha en egen inkorg under Iris, i samma system som
kundtjänstinkorgen.

Ordningen är billigast först och säkrast först (samma mönster som
Iris-profilen: koden avgör, Jev är förgrind, modellen formulerar):

  1. Kodregler, som fäller säkert: avsändare som avregistrerat sig →
     ej relaterat; avsändare som är ett prospekt eller en outreach-tråd →
     lead; nyhetsbrev (ämnesord) → ej relaterat; brevlådans syfte 'leads'
     → lead.
  2. Jev (choice support | lead | ej relaterat), bara när svaret är säkert
     (τ ≥ 0,9). Ett osäkert svar räknas inte.
  3. Standard: support — kundtjänstinkorgens vanliga väg, där LLM-triagen
     redan finns.

Varje beslut bär sin källa (`kalla`) så en manuell omklassning blir lärdata
och Jev går att mäta mot människan.

## Jev i inkorgen är en egen brytare (INKORG_JEV, 2026-10-04)

Kundmejl är kundens data, och Antons beslut 2026-09-30 (app/leads/jev.py)
är att Jev aldrig ser kundmejl eller e-postadresser. IRIS_JEV räcker därför
inte: inkorgen frågar Jev bara när `INKORG_JEV` säger det — `off` (standard,
bara kodregler), `prov` (knappen Provsortera, aldrig automatiskt) eller
`auto` (varje nytt mejl). Även då går bara avsändarens domän och en text
utan adresser och telefonnummer till Jev.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from ..leads import jev

logger = logging.getLogger("snajp-support.klassning")

KLASSER = ("support", "lead", "ej_relaterat", "kontomejl")
JEV_TROSKEL = 0.9

_NYHETSBREV = re.compile(
    r"\b(nyhetsbrev|newsletter|unsubscribe|avregistrera|avsluta prenumeration|no-?reply)\b",
    re.IGNORECASE,
)


#: Sidfotsfraser i utskick. Bara i brödtextens slut och utan "no-reply": en
#: kund kan skriva "jag fick ett mejl från no-reply" mitt i ett riktigt ärende.
_SIDFOT = re.compile(
    r"(unsubscribe|avregistrera|avsluta (din )?prenumeration|hantera (dina )?prenumerationer|"
    r"manage (your )?(email )?(preferences|subscriptions?)|view (this email )?in (your )?browser|"
    r"visa (mejlet|e-postmeddelandet) i (din )?webbläsare)",
    re.IGNORECASE,
)

#: Maskinadresser, var som helst i lokaldelen: CloudPlatform-noreply@,
#: notifications@, mailer-daemon@ (Alunix 2026-10-04 — prefixkollen missade dem).
_MASKINADRESS = re.compile(r"(no-?reply|do-?not-?reply|notifications?|mailer-daemon|postmaster|bounces?)")


#: Kontomejl (planen 2026-12-04, del C, fel 3): en leverantör skriver om
#: kundens EGET konto. Faktura räknas bara i ämnet: ett nyhetsbrev kan erbjuda
#: "betala mot faktura" i texten. Resten är fraser som inte står i ett utskick
#: som bara marknadsför något.
_KONTO_AMNE = re.compile(r"\b(faktura\w*|invoice\w*|kvitto på betalning)\b", re.IGNORECASE)
_KONTO_FRAS = re.compile(
    r"(betalningspåminnelse|påminnelse om (betalning|faktura)|payment reminder|"
    r"förfallodag\w*|förfallodatum|förfaller (den|i dag|idag|imorgon|om)|förfallen faktura|"
    r"\bdue date\b|\bis (now )?overdue\b|\bpast due\b|"
    r"provperiod\w*.{0,40}?(går ut|löper ut|slutar|upphör|tar slut|avslutas)|"
    r"\btrial\b.{0,40}?\b(ends|ending|expires?|expiring|is over|will end)\b|"
    r"uppsägning\w*|(abonnemang\w*|prenumeration\w*|avtal\w*) (är|har) (sagts upp|avslutats|upphört)|"
    r"(subscription|plan|account) (has been|was|will be) (cancell?ed|terminated|ended)|cancell?ation of your|"
    r"(betalningen|dragningen|debiteringen|kortbetalningen) (misslyckades|gick inte igenom|nekades)|"
    r"misslyckad (dragning|betalning|debitering)|"
    r"payment (has )?(failed|was declined|was unsuccessful|could not be processed)|card (was )?declined|"
    r"could not (charge|process) your|"
    r"\binkasso\w*|debt collection|collection agency|"
    r"(kontot|ert konto|ditt konto) (stängs|kommer att stängas|har stängts|spärras|har spärrats)|"
    r"account (will be|has been|is being) (closed|suspended|deactivated|terminated))",
    re.IGNORECASE | re.S,
)


def ar_kontomejl(amne: str, text: str) -> bool:
    """Bär mejlet ett ämnesord om kundens eget konto? Prövar bara orden;
    att mejlet är maskinskickat avgör `klassa`. Nyhetsbrev i ämnet går aldrig hit."""
    if _NYHETSBREV.search(amne or ""):
        return False
    return bool(_KONTO_AMNE.search(amne or "") or _KONTO_FRAS.search(amne or "") or _KONTO_FRAS.search((text or "")[:4000]))


def ar_maskinavsandare(fran: str) -> bool:
    lokal = fran.rsplit("@", 1)[0] if "@" in fran else ""
    return bool(lokal and _MASKINADRESS.search(lokal))


def _doman(adress: str) -> str:
    return adress.rsplit("@", 1)[-1].casefold().strip() if "@" in adress else ""


def _webbdoman(website: str | None) -> str:
    w = re.sub(r"^https?://(www\.)?", "", str(website or "").casefold())
    return w.split("/")[0]


async def _svarsadresser(storage, tenant_id: str) -> dict[str, str]:
    """Trådarnas svarsadresser (migration 175) → prospektets id. Tom om
    trådarna inte går att läsa: då gäller kontaktadressen och domänen som förut."""
    try:
        tradar = await storage.list_outreach_threads(tenant_id)
    except Exception:  # noqa: BLE001 — en trasig läsning fäller inte klassningen
        logger.exception("Kunde inte läsa trådarnas svarsadresser för %s", tenant_id)
        return {}
    return {
        str(t["svarsadress"]).casefold(): str(t.get("prospect_id"))
        for t in tradar
        if t.get("svarsadress") and t.get("prospect_id")
    }


async def _prospektmatch(storage, tenant_id: str, fran: str) -> dict[str, Any] | None:
    """Prospektet avsändaren hör till, i två varv (fel 4, 2026-12-04):

    1. exakt adress: leadets kontaktadress, eller en tråds svarsadress (en
       kollega som svarat förut);
    2. domän: samma domän som bolagets sajt (ett svar från en annan adress på
       samma domän), aldrig en gratisdomän.

    Förut togs första träffen i listan, så en domänträff på ett annat prospekt
    kunde vinna över en exakt adressträff när två prospekt delar domän."""
    if not fran:
        return None
    doman = _doman(fran)
    # Alla prospekt, inte de 500 senaste (2026-10-09): ett lead som kontaktats
    # för länge sedan svarar ofta sist, och dess svar ska nå Inkorgen och
    # flytta leadet till Svarat precis som ett nytt.
    prospekt = await storage.list_prospects(tenant_id, limit=20_000)
    for p in prospekt:
        if str(p.get("contact_email") or "").casefold() == fran:
            return p
    svarad = (await _svarsadresser(storage, tenant_id)).get(fran)
    if svarad:
        for p in prospekt:
            if str(p.get("id")) == svarad:
                return {**p, "_svarsadress": True}
    if doman and doman not in _ALLMANNA_DOMANER:
        for p in prospekt:
            if _webbdoman(p.get("website")) == doman:
                return p
    return None


#: Gratisdomäner: samma domän betyder inte samma bolag.
_ALLMANNA_DOMANER = {
    "gmail.com", "hotmail.com", "outlook.com", "live.se", "hotmail.se", "icloud.com",
    "yahoo.com", "yahoo.se", "telia.com", "bredband.net", "me.com", "protonmail.com",
}


def jev_lage() -> str:
    from ..config import get_settings

    varde = (get_settings().inkorg_jev or "off").strip().lower()
    return varde if varde in ("off", "prov", "auto") else "off"


def _jev_nyckel() -> bool:
    """Inkorgen styrs av INKORG_JEV ensam, inte av IRIS_JEV: en kund kan vilja
    ha Jev i inkorgen utan Jev i Iris och tvärtom. Nyckeln är det enda delade."""
    # Sedan 2026-11-22 svarar Gemini på Vertex i EU som standard (jev.motor).
    return jev.redo()


async def klassa(
    storage, tenant_id: str, email: dict[str, Any], *, syfte: str = "support", med_jev: bool = False
) -> dict[str, Any]:
    """→ {klass, kalla, stodrad, prospect_id, thread_id, jev}. Kastar aldrig.
    `med_jev`: anroparen har läst INKORG_JEV och får fråga Jev."""
    fran = str(email.get("from_email") or "").casefold().strip()
    amne = str(email.get("subject") or "")
    text = str(email.get("body_text") or "")

    # 1. Kodregler.
    try:
        if fran and fran in {s.casefold() for s in await storage.list_suppressions(tenant_id)}:
            return _utfall("ej_relaterat", "regel", "Avsändaren har avregistrerat sig.")
    except Exception:  # noqa: BLE001 — en trasig suppressionsläsning fäller inte klassningen
        logger.exception("Kunde inte läsa suppressions för %s", tenant_id)
    prospekt = await _prospektmatch(storage, tenant_id, fran)
    # Kontaktpersonen själv som svarar är aldrig ett utskick, även om
    # mejlklienten sätter en listheader. Bara domänen räcker inte: bolagets
    # eget nyhetsbrev från samma domän är fortfarande ett utskick.
    # Trådens svarsadress (migration 175) räknas som kontakten själv.
    sjalv = bool(prospekt) and (
        str(prospekt.get("contact_email") or "").casefold() == fran or bool(prospekt.get("_svarsadress"))
    )
    if not sjalv:
        # Kontomejl FÖRE regeln som gömmer automatutskick (del C): samma tecken
        # på att en maskin skickat mejlet, plus ett ämnesord om kundens eget
        # konto. Ett mejl från en människa om en faktura är fortfarande ett
        # supportärende, där grundpromptens regel om betalningsproblem gäller.
        maskin = bool(email.get("automatutskick")) or ar_maskinavsandare(fran) or bool(_SIDFOT.search(text[-1500:]))
        if maskin and ar_kontomejl(amne, text):
            return _utfall("kontomejl", "regel", "Rör ert konto hos en leverantör.")
        if email.get("automatutskick"):
            return _utfall("ej_relaterat", "regel", "Automatiskt utskick enligt mejlets headers.")
        if _NYHETSBREV.search(amne) or ar_maskinavsandare(fran) or _SIDFOT.search(text[-1500:]):
            return _utfall("ej_relaterat", "regel", "Nyhetsbrev eller automatutskick.")
    if prospekt:
        trad = None
        try:
            trad = await storage.find_outreach_thread(tenant_id, prospect_id=prospekt["id"])
        except Exception:  # noqa: BLE001
            logger.exception("Kunde inte slå upp tråden för %s", prospekt["id"])
        return _utfall(
            "lead", "regel", f"Avsändaren hör till prospektet {prospekt.get('company_name')}.",
            prospect_id=prospekt["id"], thread_id=str(trad["id"]) if trad else None,
        )
    if syfte == "leads":
        return _utfall("lead", "syfte", "Brevlådan används bara för leads.")

    # 2. Jev, bara när svaret är säkert. Ett osäkert svar fäller inget men
    # följer med som `jev`, så Provsortera kan visa vad Jev trodde.
    gissning = None
    if med_jev and _jev_nyckel():
        try:
            svar = await jev.fraga(
                {
                    "sender_domain": _doman(fran),
                    "subject": jev._utan_personuppgifter(amne)[:200],
                    "excerpt": jev._utan_personuppgifter(text)[:1500],
                    "mailbox_purpose": syfte,
                },
                {
                    "klass": {
                        "type": "choice",
                        "instructions": (
                            "Is this email a customer support request to the company (support), "
                            "a reply or inquiry from a sales prospect (lead), or unrelated "
                            "(newsletter, spam, vendor pitch, automatic notice)?"
                        ),
                        "criteria": {"support": None, "lead": None, "ej_relaterat": None},
                    }
                },
            )
            val = (svar.get("klass") or {}).get("choice")
            konf = (svar.get("klass") or {}).get("confidence")
            if val in KLASSER and isinstance(konf, (int, float)):
                gissning = {"klass": val, "konfidens": round(float(konf), 2)}
                if konf >= JEV_TROSKEL:
                    return _utfall(val, "jev", f"Jev: {val} ({konf:.2f})", jev_svar=gissning)
        except Exception:  # noqa: BLE001 — Jev faller öppet
            logger.warning("Jev-klassningen gick inte att köra; standardvägen tar vid.")

    # 3. Standard.
    return _utfall("support", "standard", None, jev_svar=gissning)


def _utfall(klass: str, kalla: str, stodrad: str | None, *, prospect_id: str | None = None,
            thread_id: str | None = None, jev_svar: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"klass": klass, "kalla": kalla, "stodrad": stodrad, "prospect_id": prospect_id,
            "thread_id": thread_id, "jev": jev_svar}


def demo() -> None:
    """Minsta kontroll: nyhetsbrev och no-reply faller utan att röra lagret."""
    assert _NYHETSBREV.search("Vårt nyhetsbrev vecka 40")
    assert _doman("Anna@Alfa.SE") == "alfa.se"
    assert _webbdoman("https://www.alfa.se/kontakt") == "alfa.se"
    assert ar_maskinavsandare("cloudplatform-noreply@google.com")
    assert ar_maskinavsandare("notifications@github.com")
    assert not ar_maskinavsandare("anna@alfa.se")
    assert _SIDFOT.search("Hälsningar. Klicka här för att avregistrera dig")
    assert ar_kontomejl("Er provperiod hos Snajp går ut imorgon", "")
    assert not ar_kontomejl("Vårt nyhetsbrev", "Betala mot faktura")


if __name__ == "__main__":
    demo()
    print("ok")
