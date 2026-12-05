"""Upptagna bolag: det som varken Iris eller en leadslista får hämta igen.

Sebbes beställning 2026-10-06: Iris-leads och leadslistor är två skilda spår.
Iris hittar de kvalificerade bolagen med webbplats och research; listorna är
de mindre kvalificerade, mer "kalla samtal", och ska aldrig dela bolag med
Iris. Kundens egna kunder (en uppladdad CRM-lista, `kalla='crm'`) ska inte
prospekteras alls.

En nyckel per bolag: orgnr när det finns, annars namnet utan bolagsform och
skiljetecken ("Byggarna Berggren AB" och "byggarna berggren" är samma bolag).
Mängden innehåller båda sorterna, så ett register-träff med orgnr fastnar
även när namnet stavats annorlunda i kundens CRM.

Två undantag för bolagen i Snajp CRM (Antons svar 2026-11-26, koden i
app/crm/lagring.py:upptagen_rad): en tidigare kund är fri att bearbeta, och
ett CRM-bolag som har organisationsnummer utesluter på numret. Dess namn
fäller bara en kandidat som själv saknar nummer.

Domänen (P10, 2026-12-05): kundens egna kunder (kundlistan, CRM-bolagen) och
spärrlistans domäner utesluter också på webbplatsens eller mejladressens
domän, så att en kund som står i listan under ett annat namn än registrets
och utan nummer ändå känns igen. Ett LEAD utesluter inte på domän: två bolag
i en koncern delar ofta domän, och ett lead på det ena ska inte spärra det
andra. Allmänna mejldomäner och kataloger ger aldrig en domännyckel.

Spärrlistans organisationsnummer och domäner (app/crm/sparr.py, kanalen mejl
eller alla) räknas som upptagna: ett bolag som inte får mejlas ska inte
hämtas, researchas och få ett utkast som sändspärren sedan stoppar.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import Any

#: Bolagsformer som inte skiljer två bolag åt. Sist i namnet stryks de alla
#: ("Volvo AB (publ)", "Bygg HB i likvidation"); först bara AB ("AB Volvo").
_BOLAGSFORMER = {
    "ab", "aktiebolag", "publ", "hb", "handelsbolag", "kb", "kommanditbolag",
    "ek", "för", "ekonomisk", "förening", "ef", "enskild", "firma", "i", "likvidation",
}
_ORGNR = "orgnr:"
#: Namnet på ett CRM-bolag som HAR organisationsnummer. Det fäller bara en
#: kandidat som själv saknar nummer: har båda nummer avgör numren ensamma.
_UTAN_NR = "namn_utan_nr:"
_DOMAN = "doman:"
#: Källorna vars domän utesluter: kundens kunder och spärrarna, aldrig leads.
_DOMANKALLOR = ("crm", "sparr")
#: Sociala medier och plattformar där många bolag har sin sida: domänen pekar
#: inte ut ett bolag. Katalogerna står i webbrevision.KATALOGDOMANER.
_DELADE_DOMANER = (
    "facebook.com", "fb.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "youtube.com",
    "tiktok.com", "google.com", "sites.google.com", "wixsite.com", "wordpress.com", "blogspot.com",
    "webnode.se", "one.com", "bokadirekt.se", "blocket.se",
)


def nyckel(namn: str | None) -> str:
    """Bolagsnamnet jämförbart: casefold, skiljetecken bort, bolagsform bort."""
    text = unicodedata.normalize("NFKC", str(namn or "")).casefold().replace("&", " och ")
    ord_ = re.sub(r"[^\w]+", " ", text).split()
    while ord_ and ord_[-1] in _BOLAGSFORMER:
        ord_.pop()
    while ord_ and ord_[0] in ("ab", "aktiebolag"):
        ord_.pop(0)
    return " ".join(ord_) or text.strip()


def orgnr_nyckel(orgnr: str | None) -> str | None:
    """Numret jämförbart, hur det än är skrivet: med streck, med sekel, som
    momsnummer (`SE556036079301`) eller som ett tal ur ett kalkylblad
    (`5560360793.0`). Förut gav momsformen en nyckel av fel siffror och talet
    ingen alls, så att en befintlig kund inte kändes igen (2026-11-30)."""
    ra = str(orgnr or "").strip().upper()
    ra = re.sub(r"^(\d+)[.,]0+$", r"\1", ra)
    siffror = "".join(ch for ch in ra if ch.isdigit())
    if len(siffror) == 12:
        # Momsnumret är SE, tio siffror och 01. Annars står sekelprefixet ("16") framför.
        siffror = siffror[:10] if ra.startswith("SE") and siffror.endswith("01") else siffror[2:]
    return f"{_ORGNR}{siffror}" if len(siffror) == 10 else None


def doman_nyckel(varde: str | None) -> str | None:
    """Domänen ur en webbadress eller en mejladress som nyckel, eller None när
    den inte pekar ut ett bolag: en allmän mejldomän (gmail, telia), en katalog
    (hitta, allabolag) eller ett socialt medium."""
    ra = str(varde or "").strip().casefold()
    if not ra or " " in ra:
        return None
    if "@" in ra and "/" not in ra:
        vard = ra.rsplit("@", 1)[1]
    else:
        vard = re.sub(r"^[a-z][a-z0-9+.-]*://", "", ra).split("/", 1)[0].split("?", 1)[0]
        vard = vard.rsplit("@", 1)[-1].split(":", 1)[0]
    vard = vard.removeprefix("www.").strip(".")
    if not re.fullmatch(r"[a-z0-9åäö]([a-z0-9åäö-]*[a-z0-9åäö])?(\.[a-z0-9åäö]([a-z0-9åäö-]*[a-z0-9åäö])?)+", vard):
        return None
    # Sena importer: app.crm.falt importerar den här modulen.
    from ..crm.falt import doman_ar_privat
    from .webbrevision import KATALOGDOMANER

    if doman_ar_privat(vard) or any(vard == d or vard.endswith("." + d) for d in (*KATALOGDOMANER, *_DELADE_DOMANER)):
        return None
    return f"{_DOMAN}{vard}"


#: Poster som redan är nycklar och inte ska läsas som bolagsnamn.
_FARDIGA = (_ORGNR, _UTAN_NR, _DOMAN)


def nycklar(uteslut: Iterable[str]) -> set[str]:
    """Normaliserar en blandad mängd: namn blir namnnycklar, `orgnr:`-poster
    står kvar."""
    ut: set[str] = set()
    for post in uteslut:
        if not post:
            continue
        ut.add(post if post.startswith(_FARDIGA) else nyckel(post))
    return ut


def bolagsnycklar(bolag: Iterable[dict[str, Any]]) -> set[str]:
    """Nycklarna för rader med `company_name` och (valfritt) `orgnr`.

    En rad märkt `bara_orgnr` (ett bolag i kundens CRM som har ett
    organisationsnummer) utesluter på numret: det kan inte förväxlas, och med
    en stor kundstock hade namnet fällt varje annat bolag som heter likadant
    (docs/BESLUT.md 2026-11-26). Namnet står kvar bakom `_UTAN_NR` och fäller
    bara en kandidat som själv saknar nummer, se `upptagen`.

    En rad ur kundens kunder eller spärrar (`kalla` i `_DOMANKALLOR`) ger
    också domännycklar ur `website`, `contact_email` och `doman`."""
    ut: set[str] = set()
    for b in bolag:
        o = orgnr_nyckel(b.get("orgnr"))
        if o:
            ut.add(o)
        if b.get("kalla") in _DOMANKALLOR:
            ut.update(d for d in map(doman_nyckel, (b.get("website"), b.get("contact_email"), b.get("doman"))) if d)
        if not b.get("company_name"):
            continue
        namn = nyckel(b["company_name"])
        ut.add(f"{_UTAN_NR}{namn}" if o and b.get("bara_orgnr") else namn)
    return ut


def upptagen(
    sedda: set[str], namn: str | None, orgnr: str | None = None, *,
    webbplats: str | None = None, epost: str | None = None,
) -> bool:
    """Står bolaget redan hos kunden? `webbplats` och `epost` prövas mot
    domänerna hos kundens kunder och spärrar; utan dem gäller namn och nummer."""
    o = orgnr_nyckel(orgnr)
    if (o and o in sedda) or (namn and nyckel(namn) in sedda):
        return True
    for varde in (webbplats, epost):
        d = doman_nyckel(varde) if varde else None
        if d and d in sedda:
            return True
    # Kandidaten har inget nummer att jämföra med: då får namnet avgöra också
    # mot CRM-bolag som har ett.
    return bool(namn and not o and f"{_UTAN_NR}{nyckel(namn)}" in sedda)


def upptagen_rad(sedda: set[str], rad: dict[str, Any]) -> bool:
    """`upptagen` för en rad med `company_name`, `orgnr`, `website` och
    `contact_email` (en kandidat, en listrad, en rad ur webbpoolen)."""
    return upptagen(sedda, rad.get("company_name"), rad.get("orgnr"),
                    webbplats=rad.get("website"), epost=rad.get("contact_email"))


def samma_bolag(rad: dict[str, Any], namn: str | None, orgnr: str | None = None) -> bool:
    """Samma bolag som raden? Org.nr avgör när båda har ett (två bolag kan
    heta likadant), annars namnet utan bolagsform. Grinden i
    storage.create_prospect (Antons krav 2026-10-08: ett bolag, ett ställe)."""
    a, b = orgnr_nyckel(rad.get("orgnr")), orgnr_nyckel(orgnr)
    if a and b:
        return a == b
    return bool(namn) and nyckel(rad.get("company_name")) == nyckel(namn)


async def hamta(storage: Any, tenant_id: str, *, kanal: str = "alla") -> set[str]:
    """Alla bolag kunden redan har: Iris-prospekt, rader i varje leadslista
    (sökta, kombinerade, importerade), CRM-kunder och spärrade bolag.

    `kanal` avgör vilka spärrar som räknas. Standard (`alla`): bara spärrar
    som gäller varje kanal, så att ringlistan och listorna inte tappar ett
    bolag som bara spärrat mejl. En Iris-körning frågar med `mejl`: där leder
    varje lead till ett mejl, och en mejlspärr gör bolaget upptaget."""
    return bolagsnycklar(await storage.lista_upptagna_bolag(tenant_id)) | await _sparrnycklar(
        storage, tenant_id, kanal=kanal
    )


async def _sparrnycklar(storage: Any, tenant_id: str, *, kanal: str) -> set[str]:
    """Spärrlistans organisationsnummer och domäner (app/crm/sparr.py,
    migration 166). `alla`: spärrar lagda för alla kanaler. `mejl`: också de
    som bara gäller mejl. En spärr bara för telefon stoppar inget mejl, och en
    hävd spärr gäller inte."""
    from ..crm import lagring

    kanaler = ("mejl", "alla") if kanal == "mejl" else ("alla",)
    ut = {
        f"{_ORGNR}{nr}"
        for nr in await lagring.sparrade_varden(storage, tenant_id, kanaler=kanaler, slag="orgnr")
        if nr
    }
    domaner = await lagring.sparrade_varden(storage, tenant_id, kanaler=kanaler, slag="doman")
    ut.update(d for d in map(doman_nyckel, domaner) if d)
    return ut


async def kund_enligt_listan(storage: Any, tenant_id: str, thread: dict[str, Any]) -> bool:
    """Står trådens bolag i kundens uppladdade kundlista? Sändspärren frågar
    vid varje utskick (app/leads/scheduler.py), så att ett lead som fanns före
    uppladdningen inte får ett mejl när bolaget står som kund.

    Prövas på organisationsnummer, bolagsnamn och domän: leadets webbplats och
    mottagarens adress. Bara kundlistan räknas, inte CRM-bolagen: dit flyttas
    också leads som bearbetas, och kunderna där stoppas redan på sina adresser
    (crm/lagring.py: kundadresser)."""
    from . import svarsadress

    sedda = bolagsnycklar(await storage.lista_kundlistans_bolag(tenant_id))
    if not sedda:
        return False
    prospekt: dict[str, Any] = {}
    if thread.get("prospect_id"):
        prospekt = await storage.get_prospect(tenant_id, thread["prospect_id"]) or {}
    return upptagen(
        sedda,
        prospekt.get("company_name") or thread.get("prospect_company"),
        prospekt.get("orgnr") or thread.get("prospect_orgnr"),
        webbplats=prospekt.get("website") or thread.get("prospect_website"),
        epost=svarsadress.mottagare(thread) or prospekt.get("contact_email"),
    )
