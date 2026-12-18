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

Domänen är punycode (`åkeri.se` är `xn--keri-poa.se`), och en kandidats domän
känns igen när den är den listade eller en underdomän till den (`shop.kund.se`
mot `kund.se`), aldrig tvärtom. En listad domän har minst två etiketter och är
aldrig ett flernivåsuffix (`co.uk`), annars hade den fällt varje bolag under
suffixet. Ingen extern suffixlista: en liten fast lista, `FLERNIVASUFFIX`, som
står likadan i lib/leads/uteslutning.ts (granskningen 2026-12-06).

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
    "ab", "aktiebolag", "aktiebolaget", "publ", "hb", "handelsbolag", "kb", "kommanditbolag",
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
#: Suffix där varje bolag har en domän UNDER suffixet: landsdomäner i två nivåer
#: och plattformar där varje kund får en underdomän. Ett suffix är aldrig en
#: kunds domän och aldrig en överordnad domän att pröva. Samma lista står i
#: lib/leads/uteslutning.ts (test_skyddad_lista.py jämför dem).
FLERNIVASUFFIX = frozenset({
    "co.uk", "org.uk", "me.uk", "ltd.uk", "plc.uk", "ac.uk", "gov.uk", "net.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au",
    "co.nz", "org.nz", "net.nz", "co.za", "org.za",
    "com.br", "com.ar", "com.mx", "com.co",
    "co.jp", "ne.jp", "or.jp", "ac.jp",
    "com.cn", "net.cn", "org.cn", "com.hk", "com.tw", "com.sg", "com.my",
    "co.in", "net.in", "org.in", "co.kr", "co.id", "co.th",
    "com.tr", "co.il", "com.ua", "com.pl", "com.ru", "com.es", "com.pt", "com.gr", "co.at", "or.at", "com.cy",
    "github.io", "gitlab.io", "netlify.app", "vercel.app", "pages.dev", "web.app", "firebaseapp.com",
    "herokuapp.com", "azurewebsites.net", "myshopify.com",
})
#: Högst så många domäner prövas för en adress: den egna och de närmast roten.
_MAX_KANDIDATER = 6


#: "A.B." och "A. B." som bolagsform, men inte initialer ("Café A. Berg").
_AB_MED_PUNKTER = re.compile(r"(?<!\w)a\s*\.\s*b(?!\w)\.?")


def nyckel(namn: str | None) -> str:
    """Bolagsnamnet jämförbart: casefold, skiljetecken bort, bolagsform bort
    ("AB", "Aktiebolaget", "A.B." först eller sist)."""
    text = unicodedata.normalize("NFKC", str(namn or "")).casefold().replace("&", " och ")
    ord_ = re.sub(r"[^\w]+", " ", _AB_MED_PUNKTER.sub(" ab ", text)).split()
    while ord_ and ord_[-1] in _BOLAGSFORMER:
        ord_.pop()
    while ord_ and ord_[0] in ("ab", "aktiebolag", "aktiebolaget"):
        ord_.pop(0)
    return " ".join(ord_) or text.strip()


def orgnr_nyckel(orgnr: str | None) -> str | None:
    """Numret jämförbart, hur det än är skrivet: med streck, med sekel, som
    momsnummer (`SE556036079301`) eller som ett tal ur ett kalkylblad
    (`5560360793.0`). Förut gav momsformen en nyckel av fel siffror och talet
    ingen alls, så att en befintlig kund inte kändes igen (2026-11-30)."""
    # NFKC gör helbreddssiffror (５５６…) till vanliga; andra skrifters siffror
    # räknas inte, som i webbläsaren (granskningen 2026-12-06).
    ra = unicodedata.normalize("NFKC", str(orgnr or "")).strip().upper()
    ra = re.sub(r"^([0-9]+)[.,]0+$", r"\1", ra)
    siffror = "".join(ch for ch in ra if "0" <= ch <= "9")
    if len(siffror) == 14 and ra.startswith("SE") and siffror.startswith("16") and siffror.endswith("01"):
        # Momsnumret med sekelprefix: SE, 16, tio siffror och 01.
        siffror = siffror[2:12]
    elif len(siffror) == 12:
        # Momsnumret är SE, tio siffror och 01. Annars står sekelprefixet ("16") framför.
        siffror = siffror[:10] if ra.startswith("SE") and siffror.endswith("01") else siffror[2:]
    return f"{_ORGNR}{siffror}" if len(siffror) == 10 else None


_ASCII_VARD = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")


def _punycode(vard: str) -> str | None:
    """Ett värdnamn med andra tecken än ASCII som punycode, med webbläsarens
    regler (UTS 46, inte övergångsläget: `new URL(...).hostname`)."""
    if vard.isascii():
        return vard
    try:
        import idna  # httpx beroende; samma regler som webbläsarens URL

        return idna.encode(vard, uts46=True, transitional=False).decode("ascii")
    except ImportError:  # pragma: no cover - idna följer alltid med httpx
        try:
            return vard.encode("idna").decode("ascii")
        except UnicodeError:
            return None
    except (idna.IDNAError, UnicodeError):
        return None


def _vard(varde: str | None) -> str | None:
    """Värdnamnet ur en webbadress eller en mejladress: gemener, punycode, utan
    schema, sökväg, port och `www.`. None när det inte är ett värdnamn. Samma
    regler som lib/leads/uteslutning.ts (webbläsarens summor ska bli serverns)."""
    ra = str(varde or "").strip().lower()
    if not ra or " " in ra:
        return None
    if "@" in ra and "/" not in ra:
        vard = ra.rsplit("@", 1)[1]
    else:
        vard = re.sub(r"^(?:[a-z][a-z0-9+.-]*:)?//", "", ra).split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        vard = vard.rsplit("@", 1)[-1].split(":", 1)[0]
    vard = _punycode(vard.strip("."))
    if not vard:
        return None
    vard = vard.removeprefix("www.").strip(".")
    return vard if _ASCII_VARD.fullmatch(vard) else None


def domankandidater(vard: str | None, *, foraldrar: bool = True) -> list[str]:
    """Domänerna en adress prövas som: värdnamnet och, med `foraldrar`, varje
    överordnad domän med minst två etiketter som inte är ett flernivåsuffix,
    närmast först. Högst `_MAX_KANDIDATER`: värdnamnet och de närmast roten.
    Utan `foraldrar` (en rad i kundens lista) bara värdnamnet, och ingenting
    när det är ett flernivåsuffix."""
    if not vard or vard in FLERNIVASUFFIX:
        return []
    if not foraldrar:
        return [vard]
    delar = vard.split(".")
    ut: list[str] = []
    for i in range(len(delar) - 1):
        d = ".".join(delar[i:])
        if d in FLERNIVASUFFIX:
            break
        ut.append(d)
    if len(ut) > _MAX_KANDIDATER:
        ut = [ut[0], *ut[-(_MAX_KANDIDATER - 1):]]
    return ut


def doman_listad(adress: str | None, listade: Iterable[str]) -> bool:
    """Står adressens domän, eller en domän över den, bland de listade? För
    sändspärren: spärrlistans `kund.se` stoppar `vd@mail.kund.se`."""
    vard = _vard(adress)
    if not vard:
        return False
    normerade = {v for v in map(_vard, listade) if v}
    return vard in normerade or any(d in normerade for d in domankandidater(vard))


def doman_nyckel(varde: str | None) -> str | None:
    """Domänen ur en webbadress eller en mejladress som nyckel, eller None när
    den inte pekar ut ett bolag: en allmän mejldomän (gmail, telia), en katalog
    (hitta, allabolag) eller ett socialt medium."""
    vard = _vard(varde)
    return f"{_DOMAN}{vard}" if vard and _pekar_ut_ett_bolag(vard) else None


def _pekar_ut_ett_bolag(vard: str) -> bool:
    """Inte en allmän mejldomän, en katalog, ett socialt medium eller ett
    flernivåsuffix."""
    # Sena importer: app.crm.falt importerar den här modulen.
    from ..crm.falt import doman_ar_privat
    from .webbrevision import KATALOGDOMANER

    return not (
        vard in FLERNIVASUFFIX
        or doman_ar_privat(vard)
        or any(vard == d or vard.endswith("." + d) for d in (*KATALOGDOMANER, *_DELADE_DOMANER))
    )


def _kandidatens_domaner(*varden: str | None) -> list[str]:
    """Domännycklarna en kandidat prövas med: värdnamnet och domänerna över
    det, utom de som inte pekar ut ett bolag."""
    ut: list[str] = []
    for varde in varden:
        vard = _vard(varde) if varde else None
        if not vard or not _pekar_ut_ett_bolag(vard):
            continue
        for d in domankandidater(vard):
            k = f"{_DOMAN}{d}"
            if _pekar_ut_ett_bolag(d) and k not in ut:
                ut.append(k)
    return ut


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
    domaner = _kandidatens_domaner(webbplats, epost)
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
    foraldrar: bool = False,
) -> list[str]:
    """Det som räknas om till summor för ett bolag, i fast ordning: numret,
    namnet och domänerna. Samma funktion finns i lib/leads/uteslutning.ts och
    prövas mot samma vektorer (tests/fixtures/uteslutning_vektorer.json).

    Varje domän tas med, också en allmän (gmail): att den aldrig ger en träff
    avgörs när kandidaten prövas (`doman_nyckel`), inte här.

    `foraldrar` är frågan i rutan "Står bolaget på listan?": där prövas också
    domänerna över värdnamnet (`domankandidater`), som för en kandidat."""
    ut: list[str] = []
    o = orgnr_nyckel(orgnr)
    if o:
        ut.append(o)
    n = nyckel(namn) if namn and str(namn).strip() else ""
    if n:
        ut.append(f"{_NAMN}{n}")
    for varde in (webbplats, epost):
        for d in domankandidater(_vard(varde) if varde else None, foraldrar=foraldrar):
            if f"{_DOMAN}{d}" not in ut:
                ut.append(f"{_DOMAN}{d}")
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
    foraldrar: bool = False,
) -> list[str]:
    """Bolagets kontrollsummor med kundens salt (64 hextecken). Det här är
    vad webbläsaren skickar; servern räknar samma summor för en kandidat."""
    nyckel_ = bytes.fromhex(salt)
    return [_summa(nyckel_, k) for k in summanycklar(namn, orgnr, webbplats=webbplats, epost=epost, foraldrar=foraldrar)]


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
    mottagarens adress. Sedan 2026-12-18 (Sebbe, Buddy AB) räknas också
    CRM-bolagen med relationen kund (crm/lagring.py: kundrader): kunder som
    laddats upp i CRM:et stoppades förut bara på sina adresser, och ett lead
    som Iris hittat med en annan adress gick igenom. Prospekt och leads som
    flyttats till CRM:et räknas inte: de bearbetas."""
    from ..crm import lagring as crm_lagring
    from . import svarsadress

    sedda = (
        bolagsnycklar(await storage.lista_kundlistans_bolag(tenant_id))
        | bolagsnycklar(await crm_lagring.kundrader(storage, tenant_id))
        | await skyddade_nycklar(storage, tenant_id)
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
