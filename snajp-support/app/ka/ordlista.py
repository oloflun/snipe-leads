"""Ordlistan: kundens egna ord ur kundens arbetsyta (planen 2026-12-13, uppgift 3.1).

## Varför

Underlaget till den kodande agenten lämnar EU. Innan det gör det byts det kända mot
platshållare (`underlag.Maskning`, uppgift 3.2), och det som ändå är okänt stoppar
ärendet (`underlag.kontrollera`, uppgift 3.3). Ordlistan är "det kända": de namn, bolag,
kontakter, adresser, domäner och nummer som kunden själv har i sin arbetsyta och som
därför kan stå i kundens felrapport.

## Vad som läses

Bara ur ärendets egen kund (`kund_tenant_slug`), genom appens lagring:

- kundraden och kundregistret: företagsnamnet, sluggen, org.nr, telefon, adresser,
  faktureringsmejl och policylänkens domän,
- kundens kontakter: namn, mejl och telefon,
- arbetsytans användare (notismottagarna): mejladressen,
- avsändarna och inkorgarna: namn och adress,
- kundens leads (högst `TAK_LEADS`): bolag, kontaktperson, mejl, telefon, org.nr och
  webbplatsens domän,
- rapportörens namn ur ärendet.

En läsning som faller står i `kunde_inte_lasas`. Ordlistan blir då mindre, aldrig fel:
det ordlistan inte känner stoppar i kontrollen efter maskningen.

## Formen

Varje ord har sitt slag (`BOLAG`, `PERSON`, `ADRESS`, `MEJL`, `DOMAN`, `TAL`), sitt
värde i jämförbar form (gemener, nummer som bara siffror) och sin grupp: det hela namnet
ordet hör till. "Ada" och "Lindqvist" hör till gruppen "ada lindqvist", så att samma
person får samma platshållare var i underlaget hon än står. Gränssnittets egna ord
(`underlag._granssnittsord`) blir aldrig ett eget ord, och inte heller fria mejldomäner
eller Snajps egna: "Leads" i "Leads Partner AB" ska inte maskas överallt.

Ordlistan lämnar aldrig Snajp. Den följer inte med underlaget.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Iterable, Mapping

log = logging.getLogger(__name__)

#: Slagen, i den ordning de maskas när två ord krockar.
SLAG: tuple[str, ...] = ("MEJL", "DOMAN", "TAL", "ADRESS", "BOLAG", "PERSON")
#: Så många av kundens leads läses. Nyast först.
TAK_LEADS = 500
#: Bolagsformer som inte är en del av namnet.
_BOLAGSFORMER = frozenset({"ab", "hb", "kb", "aktiebolag", "handelsbolag", "kommanditbolag", "ek", "för",
                           "ekonomisk", "förening", "ef", "enskild", "firma", "publ", "(publ)", "i"})
#: Mejldomäner som inte är kundens: en adress där är kundens, domänen är det inte.
FRIA_DOMANER = frozenset({
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.se", "outlook.com", "outlook.se", "live.com", "live.se",
    "msn.com", "icloud.com", "me.com", "mac.com", "yahoo.com", "yahoo.se", "telia.com", "spray.se", "bredband.net",
    "bahnhof.se", "comhem.se", "tele2.se", "passagen.se", "protonmail.com", "proton.me", "gmx.com", "aol.com",
})
#: Snajps egna domäner: de står i gränssnittet och är aldrig kundens.
SNAJPS_DOMANER = frozenset({"snajp.se", "snajp.com", "snajp.app"})

_DELA = re.compile(r"[\s\-]+")
_SIFFROR = re.compile(r"\D")
_VARDNAMN = re.compile(r"^(?:https?://)?(?:www\.)?([^/\s?#:]+)", re.IGNORECASE)


@dataclass(frozen=True)
class Ord:
    """Ett känt ord: slaget, värdet i jämförbar form och det hela namnet det hör till."""

    slag: str
    varde: str
    grupp: str


@dataclass(frozen=True)
class Ordlista:
    ord: tuple[Ord, ...] = ()
    kunde_inte_lasas: tuple[str, ...] = field(default=())

    def namn(self) -> list[str]:
        """Bolags- och personnamnen, för kontrollen efter maskningen (`underlag.kontrollera`)."""
        return [o.varde for o in self.ord if o.slag in ("BOLAG", "PERSON")]


def _ren(text: Any) -> str:
    return " ".join(str(text or "").split()).strip().lower()


def ascii_form(text: str) -> str:
    """Samma ord utan prickar och ringar: "Strömmens" och "strommens" är samma namn."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def siffror(text: Any) -> str:
    """Numret som bara siffror. Landsnumret +46 (eller 0046) blir en nolla."""
    t = str(text or "").strip()
    d = _SIFFROR.sub("", t)
    if t.startswith("+46") or d.startswith("0046"):
        d = "0" + d[4 if d.startswith("0046") else 2:]
    return d


def doman(text: Any) -> str:
    """Domänen i en länk, en domän eller en mejladress, i gemener och utan www."""
    t = str(text or "").strip().lower()
    if "@" in t and "://" not in t:
        t = t.rsplit("@", 1)[1]
    m = _VARDNAMN.match(t)
    vard = (m.group(1) if m else "").strip(".")
    return vard if "." in vard and re.fullmatch(r"[a-z0-9.\-åäö]+\.[a-z]{2,}", vard) else ""


def _kundens_doman(d: str) -> bool:
    return bool(d) and d not in FRIA_DOMANER and not any(d == s or d.endswith("." + s) for s in SNAJPS_DOMANER)


def bygg(
    *,
    bolag: Iterable[Any] = (),
    personer: Iterable[Any] = (),
    mejl: Iterable[Any] = (),
    domaner: Iterable[Any] = (),
    nummer: Iterable[Any] = (),
    adresser: Iterable[Any] = (),
    kunde_inte_lasas: Iterable[str] = (),
) -> Ordlista:
    """Ordlistan ur råa värden. Ren kod: samma värden in ger samma lista ut."""
    from .underlag import _granssnittsord

    kanda = _granssnittsord()
    ut: dict[tuple[str, str], Ord] = {}

    def lagg(slag: str, varde: str, grupp: str) -> None:
        if not varde or varde in kanda:
            return
        for v in dict.fromkeys((varde, ascii_form(varde))):
            ut.setdefault((slag, v), Ord(slag, v, grupp))

    for m in mejl:
        adress = _ren(m)
        if "@" in adress and " " not in adress:
            lagg("MEJL", adress, adress)
            d = doman(adress)
            if _kundens_doman(d):
                lagg("DOMAN", d, d)
    for d0 in domaner:
        d = doman(d0)
        if _kundens_doman(d):
            lagg("DOMAN", d, d)
    for n in nummer:
        d = siffror(n)
        if len(d) >= 6:
            lagg("TAL", d, d)
    for a in adresser:
        hel = _ren(a)
        for del_ in (p.strip() for p in hel.split(",")):
            if len(del_) >= 5:
                lagg("ADRESS", del_, hel)
    for b in bolag:
        hel = _ren(b)
        if len(hel) < 3:
            continue
        lagg("BOLAG", hel, hel)
        ord_ = [o for o in _DELA.split(hel) if o]
        utan_form = " ".join(o for o in ord_ if o not in _BOLAGSFORMER)
        if len(utan_form) >= 3:
            lagg("BOLAG", utan_form, hel)
        for o in ord_:
            if len(o) >= 4 and o not in _BOLAGSFORMER:
                lagg("BOLAG", o, hel)
    for p in personer:
        hel = _ren(p)
        if len(hel) < 3:
            continue
        lagg("PERSON", hel, hel)
        for o in _DELA.split(hel):
            if len(o) >= 3:
                lagg("PERSON", o, hel)
    ordning = {s: i for i, s in enumerate(SLAG)}
    return Ordlista(
        ord=tuple(sorted(ut.values(), key=lambda o: (ordning[o.slag], -len(o.varde), o.varde))),
        kunde_inte_lasas=tuple(dict.fromkeys(kunde_inte_lasas)),
    )


async def _las(namn: str, hamta: Callable[[], Awaitable[Any]], olast: list[str]) -> Any:
    """En läsning. Faller den står namnet i `olast`. Ett tomt svar är inget fel här."""
    try:
        return await hamta()
    except Exception:  # noqa: BLE001 - en läsning som faller gör ordlistan mindre, aldrig fel
        log.info("ordlista: läsningen %s föll", namn, exc_info=True)
        olast.append(namn)
        return None


async def las(storage: Any, arende: Mapping[str, Any]) -> Ordlista:
    """Ordlistan för ärendets kund, bara ur den kundens arbetsyta. Fäller aldrig."""
    olast: list[str] = []
    bolag: list[Any] = []
    personer: list[Any] = [arende.get("rapportor_namn")]
    mejl: list[Any] = []
    domaner: list[Any] = []
    nummer: list[Any] = []
    adresser: list[Any] = []

    slug = str(arende.get("kund_tenant_slug") or "")
    alla = await _las("kunden", storage.list_tenants, olast) if slug else None
    rad = next((t for t in alla or [] if str(t.get("slug") or "") == slug), None)
    tenant = await _las("kunden", lambda: storage.get_tenant(str(rad["id"])), olast) if rad else None
    if not isinstance(tenant, dict):
        if "kunden" not in olast:
            olast.append("kunden")
        return bygg(personer=personer, kunde_inte_lasas=olast)

    tid = str(tenant["id"])
    installt = tenant.get("settings") if isinstance(tenant.get("settings"), dict) else {}
    bolag += [tenant.get("name"), tenant.get("company_name"), tenant.get("tenant_name"), slug.replace("-", " ")]
    nummer += [tenant.get("orgnr"), tenant.get("telefon")]
    adresser += [tenant.get("postal_address")]
    domaner += [tenant.get("policy_url"), installt.get("policy_url"), installt.get("website")]

    detaljer = await _las("kundregistret", lambda: storage.get_customer_details(tid), olast)
    if isinstance(detaljer, dict):
        nummer += [detaljer.get("orgnr"), detaljer.get("telefon")]
        adresser += [detaljer.get("foretagsadress"), detaljer.get("faktureringsadress")]
        mejl += [detaljer.get("faktureringsmejl")]
        domaner += [detaljer.get("policy_url")]

    for r in await _las("kontakter", lambda: storage.list_customer_contacts(tid), olast) or []:
        personer.append(r.get("namn"))
        mejl.append(r.get("mejl"))
        nummer.append(r.get("telefon"))

    for r in await _las("anvandare", lambda: storage.list_notismottagare(tid), olast) or []:
        mejl.append(r.get("email"))

    for r in await _las("avsandare", lambda: storage.list_avsandare(tid), olast) or []:
        personer.append(r.get("namn"))
        mejl.append(r.get("adress"))

    for r in await _las("inkorgar", lambda: storage.list_mailboxes(tid), olast) or []:
        mejl.append(r.get("address"))

    leads = await _las("leads", lambda: storage.list_prospects(
        tid, limit=TAK_LEADS,
        kolumner=("company_name", "contact_name", "contact_email", "contact_phone", "orgnr", "website"),
    ), olast)
    for r in leads or []:
        bolag.append(r.get("company_name"))
        personer.append(r.get("contact_name"))
        mejl.append(r.get("contact_email"))
        nummer += [r.get("contact_phone"), r.get("orgnr")]
        domaner.append(r.get("website"))

    return bygg(bolag=bolag, personer=personer, mejl=mejl, domaner=domaner, nummer=nummer, adresser=adresser,
                kunde_inte_lasas=olast)
