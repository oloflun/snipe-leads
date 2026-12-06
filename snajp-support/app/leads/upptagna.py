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

Den skyddade uteslutningslistan (P10, migration 200): kundens kunder som
kontrollsummor. Webbläsaren räknar HMAC-SHA256 med kundens salt över
`orgnr:<tio siffror>`, `namn:<namnnyckel>` och `doman:<värd>`, och servern får
bara summorna. `hamta` lägger dem i mängden som `summa:<hex>` med ett märke
`summor:<saltets fingeravtryck>`, och `upptagen` räknar kandidatens summor när
märket står där. Saltet står i processens minne (`_SALTER`), aldrig i mängden:
den skrivs i körningens liggare.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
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
_NAMN = "namn:"
#: En kontrollsumma ur en skyddad uteslutningslista, och märket som säger
#: vilket salt mängdens summor är räknade med.
_SUMMA = "summa:"
_MARKE = "summor:"
#: Saltets fingeravtryck → saltet, för de kunder vars skyddade listor lästs i
#: den här processen. Ett salt per kund, och det byts aldrig (migration 200).
_SALTER: dict[str, bytes] = {}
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


def _vard(varde: str | None) -> str | None:
    """Värdnamnet ur en webbadress eller en mejladress: gemener, utan schema,
    sökväg, port och `www.`. None när det inte är ett värdnamn. Samma regler
    som lib/leads/uteslutning.ts (webbläsarens summor ska bli serverns)."""
    ra = str(varde or "").strip().lower()
    if not ra or " " in ra:
        return None
    if "@" in ra and "/" not in ra:
        vard = ra.rsplit("@", 1)[1]
    else:
        vard = re.sub(r"^[a-z][a-z0-9+.-]*://", "", ra).split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        vard = vard.rsplit("@", 1)[-1].split(":", 1)[0]
    vard = vard.removeprefix("www.").strip(".")
    if not re.fullmatch(r"[a-z0-9åäö]([a-z0-9åäö-]*[a-z0-9åäö])?(\.[a-z0-9åäö]([a-z0-9åäö-]*[a-z0-9åäö])?)+", vard):
        return None
    return vard


def doman_nyckel(varde: str | None) -> str | None:
    """Domänen ur en webbadress eller en mejladress som nyckel, eller None när
    den inte pekar ut ett bolag: en allmän mejldomän (gmail, telia), en katalog
    (hitta, allabolag) eller ett socialt medium."""
    vard = _vard(varde)
    if not vard:
        return None
    # Sena importer: app.crm.falt importerar den här modulen.
    from ..crm.falt import doman_ar_privat
    from .webbrevision import KATALOGDOMANER

    if doman_ar_privat(vard) or any(vard == d or vard.endswith("." + d) for d in (*KATALOGDOMANER, *_DELADE_DOMANER)):
        return None
    return f"{_DOMAN}{vard}"


#: Poster som redan är nycklar och inte ska läsas som bolagsnamn.
_FARDIGA = (_ORGNR, _UTAN_NR, _DOMAN, _SUMMA, _MARKE)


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
    domaner = [d for d in (doman_nyckel(v) if v else None for v in (webbplats, epost)) if d]
    if any(d in sedda for d in domaner):
        return True
    # Den skyddade listan: kandidatens summor mot mängdens, med det salt
    # märket pekar ut. Få salt per process (ett per kund med skyddad lista).
    for avtryck, salt in _SALTER.items():
        if f"{_MARKE}{avtryck}" not in sedda:
            continue
        nycklar_ = [k for k in (o, f"{_NAMN}{nyckel(namn)}" if namn and nyckel(namn) else None, *domaner) if k]
        if any(f"{_SUMMA}{_summa(salt, k)}" in sedda for k in nycklar_):
            return True
    # Kandidaten har inget nummer att jämföra med: då får namnet avgöra också
    # mot CRM-bolag som har ett.
    return bool(namn and not o and f"{_UTAN_NR}{nyckel(namn)}" in sedda)


def _summa(salt: bytes, nyckel_: str) -> str:
    return hmac.new(salt, nyckel_.encode("utf-8"), hashlib.sha256).hexdigest()


def summanycklar(
    namn: str | None, orgnr: str | None = None, *, webbplats: str | None = None, epost: str | None = None,
) -> list[str]:
    """Det som räknas om till summor för ett bolag, i fast ordning: numret,
    namnet och domänerna. Samma funktion finns i lib/leads/uteslutning.ts och
    prövas mot samma vektorer (tests/fixtures/uteslutning_vektorer.json).

    Varje domän tas med, också en allmän (gmail): att den aldrig ger en träff
    avgörs när kandidaten prövas (`doman_nyckel`), inte här."""
    ut: list[str] = []
    o = orgnr_nyckel(orgnr)
    if o:
        ut.append(o)
    n = nyckel(namn) if namn and str(namn).strip() else ""
    if n:
        ut.append(f"{_NAMN}{n}")
    for varde in (webbplats, epost):
        v = _vard(varde) if varde else None
        if v and f"{_DOMAN}{v}" not in ut:
            ut.append(f"{_DOMAN}{v}")
    return ut


@functools.lru_cache(maxsize=64)
def allmanna_summor(salt: str) -> frozenset[str]:
    """Summorna av de domäner som aldrig pekar ut ett bolag (gmail, telia,
    katalogerna, de sociala medierna), räknade med kundens salt.

    Webbläsaren räknar en summa för varje domän i kundens fil, också gmail.com:
    listan över allmänna domäner finns bara här. Servern, som har saltet,
    stryker de summorna innan de sparas och innan en fråga prövas. Annars hade
    två kunder med gmail-adress setts som samma bolag, och frågan "står
    anna@gmail.com på listan?" fått ett ja för att någon annan kund har gmail."""
    # Samma listor som doman_nyckel läser (crm.falt.doman_ar_privat är _PRIVATA_DOMÄNER).
    from .discovery import _PRIVATA_DOMÄNER
    from .webbrevision import KATALOGDOMANER

    nyckel_ = bytes.fromhex(salt)
    return frozenset(
        _summa(nyckel_, f"{_DOMAN}{d}") for d in {*_PRIVATA_DOMÄNER, *KATALOGDOMANER, *_DELADE_DOMANER}
    )


def radsummor(
    salt: str, namn: str | None, orgnr: str | None = None, *, webbplats: str | None = None, epost: str | None = None,
) -> list[str]:
    """Bolagets kontrollsummor med kundens salt (64 hextecken). Det här är
    vad webbläsaren skickar; servern räknar samma summor för en kandidat."""
    nyckel_ = bytes.fromhex(salt)
    return [_summa(nyckel_, k) for k in summanycklar(namn, orgnr, webbplats=webbplats, epost=epost)]


async def skyddade_nycklar(storage: Any, tenant_id: str) -> set[str]:
    """Kundens skyddade uteslutningslistor som nycklar i mängden: varje summa
    och märket för saltet. Tom mängd när kunden ingen skyddad lista har."""
    summor = await storage.lista_uteslutningssummor(tenant_id)
    if not summor:
        return set()
    salt = await storage.uteslutningssalt(tenant_id)
    if not salt:
        return set()
    avtryck = hashlib.sha256(salt.encode("ascii")).hexdigest()[:16]
    _SALTER[avtryck] = bytes.fromhex(salt)
    return {f"{_MARKE}{avtryck}", *(f"{_SUMMA}{s}" for s in summor)}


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
    return (
        bolagsnycklar(await storage.lista_upptagna_bolag(tenant_id))
        | await _sparrnycklar(storage, tenant_id, kanal=kanal)
        | await skyddade_nycklar(storage, tenant_id)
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

    sedda = bolagsnycklar(await storage.lista_kundlistans_bolag(tenant_id)) | await skyddade_nycklar(
        storage, tenant_id
    )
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
