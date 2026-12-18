"""Svarspaketet: svaren granskaren spelade in, med samma form och påhittade värden (uppgift 3.4).

## Vad det är till för

Den kodande agenten når aldrig en riktig miljö. Den ser kundens sida i förhandsvisningen, som
svarar med sina egna påhittade svar. Det kan dölja felet: ett svar som backenden aldrig ger
för kundens upplägg visar en sida som aldrig kraschar. Paketet ger förhandsvisningen svaren
kundens sida faktiskt fick, i samma form och med samma lägen, men utan ett enda av kundens
värden. Läsaren i förhandsvisningen (`app/forhandsvisning/crm/svar/svarspaket.ts`) laddar
paketet och besvarar appens anrop ur det.

Paketet går till Claude-sidan (planen, Global Constraints). Därför är regeln sträng: inget
värde ur inspelningen finns kvar. Det som står kvar är appens eget ordförråd, och det ska gå
att belägga i repot, inte gissas ur formen. Orden står i `appens_ord.json`, som
`scripts/ka_appens_ord.py` bygger ur webbens typer, backendens svarsmodeller, lagringens
kolumner och appens vägar (`tests/granskare/test_appens_ord.py` fäller när filen och
källorna går isär).

## Vad som står kvar och vad som byts

- **Formen står kvar:** varje typ och varje listas längd upp till `TAK_RADER`. En längre
  lista kapas.
- **En nyckel står kvar bara när den är ett av appens fältnamn** (`FALTNAMN`), en räknares
  namn, eller en av appens koder för ett fält som paketets egna listrader bär en kod i
  (`status: {"closed": 2}` bredvid rader med `status`). Varje annan nyckel byts mot en
  påhittad nyckel av samma form (gemener, Versal eller VERSALER, med samma skiljetecken), lika
  för lika genom hela paketet. Ett id, en tid eller ett datum som nyckel byts i sin form.
- **Lägen står kvar:** `null`, sanningsvärden, talet noll, och en kod i ett lägesfält bara när
  den är en av appens koder för just det fältet (`KODER`: `relation` får `customer` men inte
  `queued`). Allt annat i ett lägesfält töms, också ett ord som bara ser ut som en kod.
- **Ett känt fält får ett påhittat värde i samma form:** id, mejl, telefon, webbplats, domän,
  organisationsnummer, namn, adress och fritext. Samma värde får samma påhitt i hela paketet,
  så att en lista och en detaljsida hänger ihop. Tider och uuid känns igen på formen och byts
  i samma form var de än står, eftersom en tom text där får sidan att gå sönder på ett sätt
  inspelningen aldrig gjorde.
- **Ett okänt fält blir ett tomt värde av rätt typ:** en text som ingen regel känner blir `""`.
- **Adresserna** förlorar värden och schema. En del av vägen står kvar bara när den är en del
  av appens vägar (`VAGDELAR`) och inte också står som data i svaren. Ett id byts mot samma
  påhitt som i svaren, allt annat mot ett påhittat id. Frågeleden behåller appens nycklar
  (andra byts som i svaren), och bara en av appens koder för just den nyckeln står kvar som
  värde (`relation=customer`, `sort=-updated`, aldrig ett sökord).
- **Bara appens anrop** (`fetch` och `xhr` under `/api/`) följer med. Bilderna, sidans text,
  konsolen och de nekade anropen följer aldrig med.

## Talen

Ett tal byts mot ett påhittat med samma typ och tecken (1 till 9), inte mot noll. Skälet är
lägena: sidan väljer ofta läge på om ett tal är noll (en tom räknare, "Inga bolag", ett
dolt märke), och noll i stället för ett tal skulle visa ett annat läge än inspelningen. Noll
står kvar av samma skäl. Samma tal får samma påhitt i hela paketet.

Två slags tal står kvar, eftersom de går att räkna fram ur paketets egen form och därför
inte säger något utöver den:

- en räknare bredvid en lista i samma svar (`total`, `count`, `antal`, `totalt`) är listans
  längd i paketet, så att räknaren och raderna stämmer,
- en räknare (de namnen, `alla`, eller ett tal i en räkning, en ordbok med bara heltal som
  `bolag: {"alla": 4, "kund": 2}`) som är lika med längden på en lista i paketet (högst
  `TAK_RADER`), eller med antalet rader i en sådan lista som bär samma kod i ett fält. I en
  räkning gäller det bara under en räknares namn eller en av appens koder för ett fält som
  listornas rader bär en kod i (`relation` ger `kund`). Ett annat tal, till exempel antal
  anställda på en rad eller i en ordbok med bara heltal under andra nycklar, står aldrig kvar
  fast det råkar vara lika med en längd.

Inne i en listrad, på vilket djup som helst, står ett tal aldrig kvar för att det är lika
med en längd, inte heller under en räknares namn: där är det radens data. Bara räknaren
bredvid en lista i samma ordbok sätts till den listans längd i paketet.

## Brytaren

`GRANSKARE_PA` är av som standard. Av: inget paket byggs (`GranskareAv`).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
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
#: Fångstens egna koder (`kropp_utelamnad`, `fel`): ett ord i gemener med understreck eller
#: bindestreck, eller i versaler. Aldrig ett värde ur kundens svar.
_KOD = re.compile(r"^(?:[a-z][a-z0-9]*(?:[_-][a-z0-9]+)*|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*)$")
_KODTAK = 48

_ORDEN = Path(__file__).with_name("appens_ord.json")


def _las_orden() -> tuple[frozenset[str], dict[str, frozenset[str]], frozenset[str]]:
    data = json.loads(_ORDEN.read_bytes().decode("utf-8"))
    return (frozenset(data["faltnamn"]), {k: frozenset(v) for k, v in data["koder"].items()},
            frozenset(data["vagdelar"]))


#: Appens egna ord, belagda i repot (`scripts/ka_appens_ord.py`): fältnamnen, koderna per fält
#: och vägdelarna.
FALTNAMN, KODER, VAGDELAR = _las_orden()
#: Räknare bredvid en lista i samma svar: de är listans längd.
_RAKNARE_BREDVID = frozenset({"total", "count", "antal", "totalt", "total_count", "antal_totalt"})
#: Räknare som står kvar när de går att räkna fram ur paketets form.
_RAKNARE = _RAKNARE_BREDVID | {"alla", "all"}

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


def _koder_for(nyckel: str | None) -> frozenset[str] | None:
    """Appens koder för fältet, eller None när källorna inte ger fältet några."""
    if not nyckel:
        return None
    return KODER.get(nyckel) or KODER.get(_normalisera_nyckel(nyckel))


def _ar_appens_kod(nyckel: str | None, varde: str) -> bool:
    """Är värdet en av appens koder för just det fältet? Bara i ett fält som inte bär data."""
    koder = _koder_for(nyckel)
    return koder is not None and varde in koder and _kategori(nyckel) in ("kod", None)


def _ar_raknare(nyckel: str | None) -> bool:
    return nyckel is not None and _normalisera_nyckel(nyckel) in _RAKNARE


def _ar_rakning(varde: dict[Any, Any]) -> bool:
    """En räkning: minst två nycklar och bara heltal (`bolag: {"alla": 4, "kund": 2}`)."""
    return len(varde) >= 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in varde.values())


def _harledbara(kroppar: list[Any]) -> frozenset[int]:
    """Talen som går att räkna fram ur paketets form: längden på varje lista som inte kapas,
    och hur många rader i en sådan lista som bär samma av appens koder i ett fält."""
    ut: set[int] = set()

    def gå(varde: Any, djup: int) -> None:
        if djup > _MAX_DJUP:
            return
        if isinstance(varde, dict):
            for v in varde.values():
                gå(v, djup + 1)
        elif isinstance(varde, list):
            if len(varde) <= TAK_RADER:
                ut.add(len(varde))
                per_kod: Counter[tuple[str, str]] = Counter()
                for rad in varde:
                    if isinstance(rad, dict):
                        for k, v in rad.items():
                            if isinstance(v, str) and _ar_appens_kod(str(k), v):
                                per_kod[(str(k), v)] += 1
                ut.update(per_kod.values())
            for v in varde[:TAK_RADER]:
                gå(v, djup + 1)

    for kropp in kroppar:
        gå(kropp, 0)
    return frozenset(ut)


def _rakningens_nycklar(kroppar: list[Any]) -> frozenset[str]:
    """Nycklarna en räkning får bära för att dess tal ska stå kvar: räknarnas namn och appens
    koder för de fält som raderna i paketets listor bär en kod i (`relation` ger `kund`,
    `prospekt` ...). En ordbok med bara heltal under andra nycklar är data, inte en räkning."""
    ut: set[str] = set(_RAKNARE)

    def gå(varde: Any, djup: int) -> None:
        if djup > _MAX_DJUP:
            return
        if isinstance(varde, dict):
            for v in varde.values():
                gå(v, djup + 1)
        elif isinstance(varde, list):
            if len(varde) <= TAK_RADER:
                for rad in varde:
                    if isinstance(rad, dict):
                        for k, v in rad.items():
                            if isinstance(v, str) and _ar_appens_kod(str(k), v):
                                ut.update(_koder_for(str(k)) or ())
            for v in varde[:TAK_RADER]:
                gå(v, djup + 1)

    for kropp in kroppar:
        gå(kropp, 0)
    return frozenset(ut)


class _Maskare:
    """Håller påhitten för ett paket: samma värde får samma påhitt i hela paketet."""

    def __init__(self, dataord: frozenset[str], harledbara: frozenset[int] = frozenset(),
                 rakningens_nycklar: frozenset[str] = _RAKNARE) -> None:
        # Text som står som data i svaren (inte som en kod). Ett ord i en väg som också står
        # där byts ut, fast det är en av appens vägdelar.
        self.dataord = dataord
        # Talen som går att räkna fram ur paketets form (`_harledbara`).
        self.harledbara = harledbara
        # Nycklarna under vilka en räknings tal får stå kvar (`_rakningens_nycklar`).
        self.rakningens_nycklar = rakningens_nycklar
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

    def tal(self, original: int | float, nyckel: str | None = None, i_rad: bool = False) -> int | float:
        """Ett påhittat tal. Noll står kvar, och en räknare som går att räkna fram ur paketets
        form, men aldrig inne i en listrad: där är talet radens data, fast det råkar vara lika
        med en listas längd."""
        if original == 0:
            return original
        if isinstance(original, int) and original in self.harledbara and _ar_raknare(nyckel) and not i_rad:
            return original
        # Samma tal får samma påhitt, så att ett bolag visar samma siffror i listan och på sin sida.
        storlek = self._nummer("tal", repr(original)) % 9 + 1
        if storlek == abs(original):
            # Påhittet blir aldrig talet självt, också när inspelningen bar ett litet tal.
            storlek = storlek % 9 + 1
        tecken = -1 if original < 0 else 1
        if isinstance(original, float):
            return tecken * (storlek + 0.25)
        return tecken * storlek

    def text(self, slag: str | None, original: str, koder: frozenset[str] | None = None) -> str:
        """Ett påhittat värde för ett känt fält, ett tomt för ett okänt. En kod står kvar bara
        när den är en av appens koder för fältet."""
        if original == "":
            return ""
        if _UUID.match(original):
            return self.id_(original)
        if _DATUM.match(original) or _TIDPUNKT.match(original):
            return self.tid(original)
        if slag in ("kod", None) and koder is not None:
            return original if original in koder else ""
        if slag == "kod":
            return ""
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
        """Ett av appens fältnamn, en räknares namn eller en kod för ett fält som paketets egna
        listrader bär (`_rakningens_nycklar`) står kvar. Varje annan nyckel byts mot en påhittad
        av samma form, lika för lika genom hela paketet."""
        if _UUID.match(original) or _SIFFROR.match(original):
            return str(self.id_(original))
        if _DATUM.match(original) or _TIDPUNKT.match(original):
            return self.tid(original)
        if original in FALTNAMN or original in self.rakningens_nycklar:
            return original
        return self._pahittad_nyckel(original)

    def _pahittad_nyckel(self, original: str) -> str:
        """`Sommarkampanj` blir `Nyckel_1`, `andersson` `nyckel_2`, `ANDERSSON` `NYCKEL_3`."""
        n = self._nummer("nyckel", original)
        bokstaver = [c for c in original if c.isalpha()]
        if bokstaver and all(c.isupper() for c in bokstaver):
            stam = "NYCKEL"
        elif bokstaver and bokstaver[0].isupper():
            stam = "Nyckel"
        else:
            stam = "nyckel"
        skilje = " " if " " in original else "-" if "-" in original and "_" not in original else "_"
        return f"{stam}{skilje}{n}"

    # -- värden -----------------------------------------------------------------------------

    def varde(self, varde: Any, nyckel: str | None = None, djup: int = 0, i_rad: bool = False) -> Any:
        """Värdet maskat. `i_rad`: värdet står i en listas rad, på vilket djup som helst."""
        slag = _kategori(nyckel)
        if djup > _MAX_DJUP:
            return None
        if varde is None or isinstance(varde, bool):
            return varde
        if isinstance(varde, (int, float)):
            return self.id_(varde) if slag == "id" and isinstance(varde, int) else self.tal(varde, nyckel, i_rad)
        if isinstance(varde, str):
            return self.text(slag, varde, _koder_for(nyckel))
        if isinstance(varde, list):
            # En lista ärver sin nyckel, så att `emails: [...]` blir mejl och `taggar: [...]` töms.
            return [self.varde(v, nyckel, djup + 1, True) for v in varde[:TAK_RADER]]
        if isinstance(varde, dict):
            ut: dict[str, Any] = {}
            nya: dict[str, str] = {}
            for k, v in varde.items():
                ny = self.nyckel(str(k))
                # Två nycklar som blir samma: den andra får en egen, så att formen står kvar.
                while ny in ut:
                    ny = f"nyckel_{self._nummer('nyckel', ny + '#')}"
                nya[str(k)] = ny
                ut[ny] = self.varde(v, str(k) if ny == str(k) else None, djup + 1, i_rad)
            # En räkning vars tal går att räkna fram ur paketets form står kvar: bara under en
            # räknares namn eller en kod för ett fält som listornas rader bär, och aldrig inne i
            # en listrad.
            if _ar_rakning(varde) and not i_rad:
                for k, v in varde.items():
                    if v in self.harledbara and str(k) == nya[str(k)] and str(k) in self.rakningens_nycklar:
                        ut[nya[str(k)]] = v
            # En räknare bredvid den enda listan i samma svar är listans längd i paketet.
            listor = [k for k, v in varde.items() if isinstance(v, list)]
            if len(listor) == 1:
                for k, v in varde.items():
                    if (isinstance(v, int) and not isinstance(v, bool) and v != 0
                            and _normalisera_nyckel(str(k)) in _RAKNARE_BREDVID):
                        ut[nya[str(k)]] = len(ut[nya[str(listor[0])]])
            return ut
        return None

    # -- adresser ---------------------------------------------------------------------------

    def vagdel(self, del_: str) -> str:
        if del_ == "":
            return del_
        if self.kant_id(del_) or _UUID.match(del_) or _SIFFROR.match(del_):
            return str(self.id_(del_))
        if del_ in VAGDELAR and del_ not in self.dataord:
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
            nyckel = self.nyckel(k)
            koder = _koder_for(k) if nyckel == k else None
            if self.kant_id(v):
                varde = str(self.id_(v))
            elif koder is not None and v in koder and not _SIFFROR.match(v):
                # Bara en av appens koder för just den nyckeln står kvar, aldrig ett sökord.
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
        if _ar_appens_kod(nyckel, varde):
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
    lasta = [kropp for ok, kropp in kroppar if ok]
    maskare = _Maskare(frozenset(ord_), _harledbara(lasta), _rakningens_nycklar(lasta))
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
