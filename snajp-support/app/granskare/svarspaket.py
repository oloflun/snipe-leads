"""Svarspaketet: svaren granskaren spelade in, med samma form och påhittade värden (uppgift 3.4).

## Vad det är till för

Den kodande agenten når aldrig en riktig miljö. Den ser kundens sida i förhandsvisningen, som
svarar med sina egna påhittade svar. Det kan dölja felet: ett svar som backenden aldrig ger
för kundens upplägg visar en sida som aldrig kraschar. Paketet ger förhandsvisningen svaren
kundens sida faktiskt fick, i samma form och med samma lägen, men utan ett enda av kundens
värden. Läsaren i förhandsvisningen (`app/forhandsvisning/crm/svar/svarspaket.ts`) laddar
paketet och besvarar appens anrop ur det.

Paketet går till Claude-sidan (planen, Global Constraints). Därför är regeln sträng: inget
värde ur inspelningen finns kvar.

## Vad som står kvar och vad som byts

- **Formen står kvar:** varje nyckel som ser ut som ett fältnamn, varje typ, och varje listas
  längd upp till `TAK_RADER`. En längre lista kapas.
- **Lägen står kvar:** `null`, sanningsvärden, talet noll, och en kod i ett lägesfält
  (`status`, `relation`, `type` …) när koden ser ut som appens egna ord (`queued`, `customer`,
  `SE`). Det är appens ordförråd, inte kundens. Allt annat i ett lägesfält töms.
- **Ett känt fält får ett påhittat värde i samma form:** id, mejl, telefon, webbplats, domän,
  organisationsnummer, namn, adress och fritext. Samma värde får samma påhitt i hela paketet,
  så att en lista och en detaljsida hänger ihop. Tider och uuid känns igen på formen och byts
  i samma form var de än står, eftersom en tom text där får sidan att gå sönder på ett sätt
  inspelningen aldrig gjorde.
- **Ett tal** byts mot ett påhittat med samma typ och tecken. Noll står kvar, så att en tom
  räknare fortfarande är tom.
- **Ett okänt fält blir ett tomt värde av rätt typ:** en text som ingen regel känner blir `""`.
- **En nyckel som bär data** (ett namn, ett id, ett datum som nyckel) byts mot en påhittad.
- **Adresserna** förlorar värden och schema. En del av vägen som är ett id, eller som också
  står som data i svaren, byts mot samma påhitt som i svaren. Frågeleden behåller sina
  nycklar, och bara en kod under ett lägesfälts nyckel står kvar som värde (`relation=customer`,
  men aldrig `q=` eller `sok=`, där ett sökord i gemener annars såg ut som en kod).
- **Bara appens anrop** (`fetch` och `xhr` under `/api/`) följer med. Bilderna, sidans text,
  konsolen och de nekade anropen följer aldrig med.

## Brytaren

`GRANSKARE_PA` är av som standard. Av: inget paket byggs (`GranskareAv`).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlsplit

from .rapport import Fangst
from .session import GranskareAv, granskare_pa

#: Paketets form. Läsaren vägrar en annan.
VERSION = 1
#: Högst så många rader i en lista. En längre lista kapas.
TAK_RADER = 50
#: Fångsten lämnar högst 300 svar (`granskare/src/fangst.js`, TAK.svar).
TAK_SVAR = 300
#: Fält i ett svar som följer med. Allt annat i fångstens post stannar.
SVARSFALT: tuple[str, ...] = ("vy", "metod", "url", "typ", "status", "innehallstyp", "kropp", "kropp_utelamnad", "fel")

_ANROPSTYPER = frozenset({"fetch", "xhr"})
_VYER = ("bred", "telefon")
_MAX_DJUP = 40

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIDPUNKT = re.compile(
    r"^(\d{4}-\d{2}-\d{2})([T ])(\d{2}:\d{2})(:\d{2})?(\.\d{1,9})?(Z|[+-]\d{2}:?\d{2})?$"
)
_SIFFROR = re.compile(r"^\d{1,30}$")
#: Appens egna koder: ett ord i gemener med understreck eller bindestreck, eller i versaler.
_KOD = re.compile(r"^(?:[a-z][a-z0-9]*(?:[_-][a-z0-9]+)*|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*)$")
_KODTAK = 48
#: En nyckel som ser ut som ett fältnamn står kvar.
_FALTNAMN = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$-]{0,63}$")
#: Ett ord i en väg som ser ut som appens egen väg (`companies`, `v1`, `processa-om`).
_VAGORD = re.compile(r"^[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*$")

_BAS = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)

#: Lägesfält: värdet står kvar när det är en kod (`_KOD`), annars töms det.
_LAGESFALT = frozenset({
    "status", "state", "lage", "type", "typ", "kind", "sort", "slag", "kategori", "category", "relation",
    "origin", "kalla", "source", "role", "roll", "code", "kod", "error", "fel", "tillgang", "plan", "kanal",
    "channel", "mode", "beslut", "utfall", "outcome", "spar", "level", "niva", "scope", "priority",
    "prioritet", "currency", "valuta", "locale", "sprak", "language", "lang", "format", "method", "metod",
    "tier", "produkt", "skal", "reason", "orsak", "tak", "vy", "view", "stage", "fas", "direction",
    "riktning", "provider", "leverantor", "interval", "period", "unit", "enhet", "country", "land",
    "legal_form", "bolagsform", "connection", "anslutning", "object", "objekt", "action", "atgard",
    "event", "handelse", "verdict", "dom", "klass", "variant", "tema", "theme", "flagga", "flag",
    "regel", "rule", "spärr", "sparr", "steg", "step", "grind", "gate", "agent", "addon", "tillagg",
    "products", "produkter", "addons", "scopes", "lagen", "koder", "skalen", "regler", "flik", "tab",
})
_LAGESANDELSER = ("_status", "_state", "_type", "_typ", "_code", "_kod", "_lage", "_kind", "_reason", "_skal")

_ID = frozenset({"id", "uuid", "key", "nyckel", "slug", "ref", "referens", "arende", "arendenummer", "ticket",
                 "seq", "cursor", "next_cursor", "token", "etag", "hash"})
_EPOST = frozenset({"email", "epost", "e_post", "mejl", "mail", "mejladress", "customer_email", "reply_to",
                    "avsandare", "mottagare", "sender", "recipient", "from", "to", "cc", "bcc", "adressat"})
_TELEFON = frozenset({"phone", "mobile", "telefon", "mobil", "tel", "telefonnummer", "fax", "vaxel"})
_WEBB = frozenset({"url", "website", "webbplats", "hemsida", "homepage", "link", "lank", "href", "src",
                   "avatar", "logo", "logga", "bild", "image"})
_DOMAN = frozenset({"domain", "doman", "host", "vard", "hostname"})
_ORGNR = frozenset({"org_number", "orgnr", "org_nr", "organisationsnummer", "organization_number", "orgno",
                    "vat_number", "momsnummer", "personnummer"})
_BOLAG = frozenset({"company", "company_name", "bolag", "bolagsnamn", "foretag", "foretagsnamn", "tenant",
                    "tenant_name", "workspace", "workspace_name", "arbetsyta", "organisation", "organization",
                    "account_name", "kund", "kundnamn", "customer_name", "brand", "varumarke"})
_FORNAMN = frozenset({"first_name", "fornamn", "given_name", "firstname"})
_EFTERNAMN = frozenset({"last_name", "efternamn", "family_name", "surname", "lastname"})
_PERSON = frozenset({"full_name", "contact_name", "kontakt", "kontaktperson", "person", "author",
                     "forfattare", "assignee", "ansvarig", "owner", "agare", "owner_name", "user_name",
                     "username", "display_name", "rapportor_namn", "vd", "ceo", "actor", "user", "anvandare",
                     "signer", "sender_name", "avsandarnamn", "rapportor"})
_NAMN = frozenset({"name", "namn", "title", "titel", "label", "etikett", "rubrik", "heading", "rubriker"})
_GATA = frozenset({"address", "adress", "street", "gata", "gatuadress", "postal_address", "besoksadress",
                   "co", "address_line", "adressrad", "utdelningsadress"})
_ORT = frozenset({"city", "ort", "postort", "stad", "kommun", "lan", "region", "lanskod"})
_POSTNUMMER = frozenset({"zip", "postnummer", "postal_code", "postnr", "zipcode"})
_TEXT = frozenset({"text", "body", "message", "meddelande", "subject", "amne", "beskrivning", "description",
                   "note", "notes", "anteckning", "snippet", "preview", "sammanfattning", "summary",
                   "content", "innehall", "svar", "reply", "fraga", "question", "signatur", "signature",
                   "html", "comment", "kommentar", "detail", "detalj", "hint", "tips", "forklaring",
                   "motivering", "bakgrund", "ingang", "halsning", "intro", "fot", "footer"})


def _normalisera_nyckel(nyckel: str) -> str:
    """`customerEmail` och `Customer-Email` blir `customer_email`."""
    med_streck = re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", nyckel)
    return med_streck.replace("-", "_").lower().translate(str.maketrans("åäö", "aao"))


#: Slagen i den ordning de prövas, med sina namn och ändelser.
_SLAG: tuple[tuple[str, frozenset[str], tuple[str, ...]], ...] = (
    ("id", _ID, ("_id", "_ids", "_uuid")),
    ("kod", _LAGESFALT, _LAGESANDELSER),
    ("epost", _EPOST, ("_email", "_epost", "_mejl")),
    ("telefon", _TELEFON, ("_phone", "_telefon", "_mobile", "_mobil")),
    ("webb", _WEBB, ("_url", "_href", "_link", "_lank")),
    ("doman", _DOMAN, ("_domain", "_doman")),
    ("orgnr", _ORGNR, ("_org_number", "_orgnr")),
    ("bolag", _BOLAG, ("_company", "_bolag", "_tenant", "_foretag")),
    ("fornamn", _FORNAMN, ("_first_name", "_fornamn")),
    ("efternamn", _EFTERNAMN, ("_last_name", "_efternamn")),
    ("person", _PERSON, ("_person", "_contact", "_kontakt", "_owner", "_user")),
    ("namn", _NAMN, ("_name", "_namn", "_title", "_titel", "_label", "_rubrik")),
    ("gata", _GATA, ("_address", "_adress", "_street", "_gata")),
    ("ort", _ORT, ("_city", "_ort")),
    ("postnummer", _POSTNUMMER, ("_zip", "_postnummer", "_postal_code")),
    ("text", _TEXT, ("_text", "_body", "_message", "_meddelande", "_subject", "_amne",
                     "_description", "_beskrivning", "_note", "_summary", "_html")),
)


def _kategori(nyckel: str | None) -> str | None:
    """Fältets slag ur nyckeln, eller None när ingen regel känner det.

    Ett namn som står i en mängd går före en ändelse, så att `postal_code` är ett postnummer
    och inte en kod. Ett ord i plural prövas också utan sitt s (`emails`, `phones`)."""
    if not nyckel:
        return None
    k = _normalisera_nyckel(nyckel)
    prov = [k] + ([k[:-1]] if k.endswith("s") and len(k) > 3 else [])
    for p in prov:
        for slag, mangd, _ in _SLAG:
            if p in mangd:
                return slag
    for p in prov:
        for slag, _, andelser in _SLAG:
            if p.endswith(andelser):
                return slag
    return None


def _ar_kod(varde: str) -> bool:
    return len(varde) <= _KODTAK and bool(_KOD.match(varde))


class _Maskare:
    """Håller påhitten för ett paket: samma värde får samma påhitt i hela paketet."""

    def __init__(self, dataord: frozenset[str]) -> None:
        # Text som står som data i svaren (inte som en kod). Ett ord i en väg eller en fråga
        # som också står där byts ut, fast det ser ut som appens eget ord.
        self.dataord = dataord
        self._ider: dict[str, int] = {}
        self._pahitt: dict[tuple[str, str], int] = {}
        self._raknare: dict[str, int] = {}

    # -- räknarna ---------------------------------------------------------------------------

    def _nummer(self, slag: str, original: str) -> int:
        nyckel = (slag, original)
        if nyckel not in self._pahitt:
            self._raknare[slag] = self._raknare.get(slag, 0) + 1
            self._pahitt[nyckel] = self._raknare[slag]
        return self._pahitt[nyckel]

    def _idnummer(self, original: str) -> int:
        if original not in self._ider:
            self._ider[original] = len(self._ider) + 1
        return self._ider[original]

    def kant_id(self, original: str) -> bool:
        return original in self._ider

    # -- påhitten ---------------------------------------------------------------------------

    def id_(self, original: Any) -> Any:
        """Samma original ger samma id, i originalets form (heltal, siffror, uuid eller text)."""
        n = self._idnummer(str(original))
        if isinstance(original, int):
            return 900_000 + n
        text = str(original)
        if _UUID.match(text):
            return f"00000000-0000-4000-8000-{n:012d}"
        if _SIFFROR.match(text):
            return str(900_000 + n)
        return f"id-{n}"

    def tid(self, original: str) -> str:
        n = self._nummer("tid", original)
        nar = _BAS + timedelta(hours=7 * n, minutes=n % 60)
        if _DATUM.match(original):
            return nar.strftime("%Y-%m-%d")
        delar = _TIDPUNKT.match(original)
        assert delar is not None
        _, skiljetecken, _, sekunder, brak, zon = delar.groups()
        ut = nar.strftime("%Y-%m-%d") + skiljetecken + nar.strftime("%H:%M")
        if sekunder:
            ut += ":00"
        if brak:
            ut += "." + "0" * (len(brak) - 1)
        return ut + (zon or "")

    def tal(self, original: int | float) -> int | float:
        if original == 0:
            return original
        # Samma tal får samma påhitt, så att ett bolag visar samma siffror i listan och på sin sida.
        storlek = self._nummer("tal", repr(original)) % 9 + 1
        tecken = -1 if original < 0 else 1
        if isinstance(original, float):
            return tecken * (storlek + 0.25)
        return tecken * storlek

    def text(self, slag: str | None, original: str) -> str:
        """Ett påhittat värde för ett känt fält, ett tomt för ett okänt."""
        if original == "":
            return ""
        if _UUID.match(original):
            return self.id_(original)
        if _DATUM.match(original) or _TIDPUNKT.match(original):
            return self.tid(original)
        if slag == "kod":
            return original if _ar_kod(original) else ""
        if slag == "id":
            return self.id_(original)
        if slag is None:
            return ""
        n = self._nummer(slag, original)
        return {
            "epost": f"kontakt{n}@exempel{n}.test",
            "telefon": f"+46700000{n:03d}",
            "webb": f"https://exempel{n}.test/",
            "doman": f"exempel{n}.test",
            "orgnr": f"559900{n:04d}",
            "bolag": f"Exempelbolaget {n} AB",
            "fornamn": "Kim",
            "efternamn": f"Exempel {n}",
            "person": f"Kim Exempel {n}",
            "namn": f"Exempel {n}",
            "gata": f"Exempelgatan {n}",
            "ort": "Exempelstad",
            "postnummer": "123 45",
            "text": f"Påhittad text {n}.",
        }[slag]

    def nyckel(self, original: str) -> str:
        """En nyckel som ser ut som ett fältnamn står kvar. En som bär data byts."""
        if _UUID.match(original) or _SIFFROR.match(original):
            return str(self.id_(original))
        if _DATUM.match(original) or _TIDPUNKT.match(original):
            return self.tid(original)
        if _FALTNAMN.match(original) and original not in self.dataord:
            return original
        return f"nyckel_{self._nummer('nyckel', original)}"

    # -- värden -----------------------------------------------------------------------------

    def varde(self, varde: Any, nyckel: str | None = None, djup: int = 0) -> Any:
        slag = _kategori(nyckel)
        if djup > _MAX_DJUP:
            return None
        if varde is None or isinstance(varde, bool):
            return varde
        if isinstance(varde, (int, float)):
            return self.id_(varde) if slag == "id" and isinstance(varde, int) else self.tal(varde)
        if isinstance(varde, str):
            return self.text(slag, varde)
        if isinstance(varde, list):
            # En lista ärver sin nyckel, så att `emails: [...]` blir mejl och `taggar: [...]` töms.
            return [self.varde(v, nyckel, djup + 1) for v in varde[:TAK_RADER]]
        if isinstance(varde, dict):
            ut: dict[str, Any] = {}
            for k, v in varde.items():
                ny = self.nyckel(str(k))
                # Två nycklar som blir samma: den andra får en egen, så att formen står kvar.
                while ny in ut:
                    ny = f"nyckel_{self._nummer('nyckel', ny + '#')}"
                ut[ny] = self.varde(v, str(k) if ny == str(k) else None, djup + 1)
            return ut
        return None

    # -- adresser ---------------------------------------------------------------------------

    def vagdel(self, del_: str) -> str:
        if del_ == "":
            return del_
        if self.kant_id(del_) or _UUID.match(del_) or _SIFFROR.match(del_):
            return str(self.id_(del_))
        if _VAGORD.match(del_) and del_ not in self.dataord:
            return del_
        return str(self.id_(del_))

    def adress(self, url: str) -> str:
        """Väg och frågeled utan schema, värd och värden."""
        delar = urlsplit(url)
        vag = "/".join(self.vagdel(unquote(d)) for d in delar.path.split("/"))
        if not delar.query:
            return vag
        par = []
        for k, v in parse_qsl(delar.query, keep_blank_values=True):
            nyckel = k if _FALTNAMN.match(k) and k not in self.dataord else self.nyckel(k)
            if self.kant_id(v):
                varde = str(self.id_(v))
            elif (_kategori(k) == "kod" and _ar_kod(v) and v not in self.dataord
                  and not _SIFFROR.match(v)):
                # Bara ett lägesfält behåller sin kod. Ett sökord i gemener ser ut som en kod.
                varde = v
            else:
                varde = ""
            par.append(f"{quote(nyckel, safe='_-.$')}={quote(varde, safe='_-')}")
        return vag + "?" + "&".join(par)


def _dataord(varde: Any, nyckel: str | None, ut: set[str], djup: int = 0) -> None:
    """Varje text som står som data i svaren, och varje id. En kod i ett lägesfält räknas inte."""
    if djup > _MAX_DJUP:
        return
    if isinstance(varde, dict):
        for k, v in varde.items():
            _dataord(v, str(k), ut, djup + 1)
    elif isinstance(varde, list):
        for v in varde[:TAK_RADER]:
            _dataord(v, nyckel, ut, djup + 1)
    elif isinstance(varde, str) and varde:
        if _kategori(nyckel) == "kod" and _ar_kod(varde):
            return
        ut.add(varde)
    elif isinstance(varde, int) and not isinstance(varde, bool) and _kategori(nyckel) == "id":
        ut.add(str(varde))


def _ider(varde: Any, nyckel: str | None, maskare: _Maskare, djup: int = 0) -> None:
    """Registrerar svarens id först, så att adresserna känner igen dem oavsett ordning."""
    if djup > _MAX_DJUP:
        return
    if isinstance(varde, dict):
        for k, v in varde.items():
            _ider(v, str(k), maskare, djup + 1)
    elif isinstance(varde, list):
        for v in varde[:TAK_RADER]:
            _ider(v, nyckel, maskare, djup + 1)
    elif isinstance(varde, (str, int)) and not isinstance(varde, bool) and varde != "":
        if _kategori(nyckel) == "id" or (isinstance(varde, str) and _UUID.match(varde)):
            maskare.id_(varde)


def _ar_json(innehallstyp: str) -> bool:
    return "json" in innehallstyp.lower()


def _medietyp(innehallstyp: Any) -> str:
    text = str(innehallstyp or "").split(";", 1)[0].strip().lower()
    return text if re.match(r"^[a-z0-9.+-]+/[a-z0-9.+-]+$", text) else ""


def _ar_appens_anrop(post: dict[str, Any]) -> bool:
    if post.get("typ") not in _ANROPSTYPER:
        return False
    vag = urlsplit(str(post.get("url") or "")).path
    return vag.startswith("/api/")


def _las_kropp(post: dict[str, Any]) -> tuple[bool, Any]:
    kropp = post.get("kropp")
    if not isinstance(kropp, str) or not _ar_json(str(post.get("innehallstyp") or "")):
        return False, None
    try:
        return True, json.loads(kropp)
    except (ValueError, RecursionError):
        return False, None


def bygg_svarspaket(fangst: Fangst | dict[str, Any] | Any, *, settings: Any = None) -> dict[str, Any] | None:
    """Paketet ur en fångst, eller None när fångsten föll. `GranskareAv` när brytaren är av.

    Tar fångsttjänstens svar som det kom (`granskare/src/fangst.js`) eller en tolkad `Fangst`.
    Bilderna, sidans text, konsolen och de nekade anropen läses aldrig."""
    if not granskare_pa(settings):
        raise GranskareAv("GRANSKARE_PA är av.")
    if isinstance(fangst, Fangst):
        adress, status, svar = fangst.adress, fangst.status, fangst.svar
    elif isinstance(fangst, dict) and fangst.get("fel") is None:
        adress, status, svar = fangst.get("adress"), fangst.get("status"), fangst.get("svar")
    else:
        return None
    if not isinstance(svar, list) or not isinstance(adress, str):
        return None

    poster = [p for p in svar[:TAK_SVAR] if isinstance(p, dict) and _ar_appens_anrop(p)]
    kroppar = [_las_kropp(p) for p in poster]

    ord_: set[str] = set()
    for ok, kropp in kroppar:
        if ok:
            _dataord(kropp, None, ord_)
    maskare = _Maskare(frozenset(ord_))
    for ok, kropp in kroppar:
        if ok:
            _ider(kropp, None, maskare)

    ut: list[dict[str, Any]] = []
    for post, (ok, kropp) in zip(poster, kroppar):
        ny: dict[str, Any] = {}
        if post.get("vy") in _VYER:
            ny["vy"] = post["vy"]
        metod = str(post.get("metod") or "GET").upper()
        ny["metod"] = metod if metod in ("GET", "HEAD") else "GET"
        ny["url"] = maskare.adress(str(post.get("url") or ""))
        ny["typ"] = post["typ"]
        ny["status"] = post["status"] if isinstance(post.get("status"), int) and not isinstance(
            post.get("status"), bool) else 0
        if "innehallstyp" in post:
            ny["innehallstyp"] = _medietyp(post.get("innehallstyp"))
        if ok:
            ny["kropp"] = json.dumps(maskare.varde(kropp), ensure_ascii=False, separators=(",", ":"))
        elif isinstance(post.get("kropp_utelamnad"), str) and _ar_kod(post["kropp_utelamnad"]):
            ny["kropp_utelamnad"] = post["kropp_utelamnad"]
        elif "kropp" in post:
            ny["kropp_utelamnad"] = "inte_json"
        if isinstance(post.get("fel"), str) and _ar_kod(post["fel"]):
            ny["fel"] = post["fel"]
        ut.append(ny)

    return {
        "version": VERSION,
        "adress": maskare.adress(adress),
        "status": {vy: v for vy, v in (status or {}).items()
                   if vy in _VYER and isinstance(v, int) and not isinstance(v, bool)}
        if isinstance(status, dict) else {},
        "svar": ut,
    }
