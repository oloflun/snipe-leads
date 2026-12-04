"""Kunddata i de former kunder faktiskt har (Antons handoff 2026-11-30 § 5).

En påhittad kundstock med känt facit, och samma stock skriven som kundens
system skulle ha lämnat den: svensk Excels CSV i fem teckenkodningar, en
engelsk export med citat, ett eget system med camelCase, en pandas-export med
flyttal och NaN, ett gammalt affärssystem med versaler utan å, ä och ö.

Varje värde skrivs i en av flera former som förekommer (organisationsnumret
med och utan streck, med sekel, som momsnummer, som tal; telefonnumret med
landskod, med parentes, utan nolla). Formen väljs av radens nummer, så varje
form förekommer i varje fil och utfallet är detsamma varje körning.

`mat` skickar en form genom API:t, läser tillbaka bolagen och räknar per fält:
rätt, förklarat bortfall (svaret säger varför) och tyst bortfall (värdet
saknas eller är fel utan att svaret säger något). Det tysta ska vara noll.

    python -m tests.crm.kunddata      skriver tabellen (från snajp-support/)
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable

from app.leads.orgnr import _luhn_stammer

V1 = "/api/crm/v1"

#: Fälten som mäts, med API:ts namn. `domain` står för webbplatsen: adressen
#: sparas som kunden skrev den, domänen är det jämförbara.
BOLAGSFALT = (
    "name", "org_number", "vat_number", "legal_form", "sni_code", "domain", "email", "phone",
    "address.street", "address.postal_code", "address.city", "address.country",
    "employees", "revenue_sek", "relation", "customer_since", "contract_end", "owner",
)
PERSONFALT = ("first_name", "last_name", "title", "email", "phone", "mobile", "company")

_FORLED = (
    "Åkessons Bygg", "Öhrlings Rör", "Björk & Söner", "Café Lyckan", "Larsson, Berg & Co", 'Bygg "Kalle"',
    "Nordström; Ek", "Sjöbergs El", "Älvdalens Trä", "Müller & Östlund", "D'Angelo Pizza", "3:ans Däck",
    "Hägglunds VVS", "Lindqvist Redovisning", "Norrlands Åkeri",
)
_EFTERLED = (("AB", "AB"), ("HB", "HB"), ("i Umeå AB", "AB"), ("Sverige AB", "AB"), ("KB", "KB"))
_ORTER = ("Göteborg", "Malmö", "Umeå", "Örebro", "Västerås", "Åre", "Stockholm", "Härnösand", "Östersund", "Skellefteå")
_GATOR = ("Storgatan", "Östra Ågatan", "Kungsgatan", "Björkvägen", "Industrivägen")
_SNI = ("62010", "43210", "41200", "56100", "49410")
_RELATIONER = ("customer", "prospect", "former_customer", "partner", "supplier")
_ANSVARIGA = ("Anna Berg", "Örjan Åström", "Li Nyström")
_FORNAMN = ("Anna", "Örjan", "Åsa", "Li", "Björn", "Märta", "José", "Karl-Johan")
_EFTERNAMN = ("Berg", "Åström", "Öberg", "Nyström", "Lindqvist", "von Essen", "Sjöberg", "Hägg")
_TITLAR = ("VD", "Inköpschef", "Ekonomiansvarig", "Säljare", "Ägare")


def orgnr(i: int) -> str:
    """Tio siffror med rätt kontrollsiffra, i serien 5699, som projektets övriga
    påhittade bolag (569900-1219 i listimportens tester). Tredje siffran är 9,
    alltså aldrig ett personnummer."""
    assert 0 <= i < 100_000
    nio = f"5699{i:05d}"
    return next(nio + str(k) for k in range(10) if _luhn_stammer(nio + str(k)))


def _nsn(i: int) -> str:
    """Numret utan landskod och utan nolla: mobil, Stockholm, Göteborg, Malmö.

    Ur de serier PTS har avsatt för påhittade nummer (070-174 06 05 till 99,
    08-465 004 00 till 99, 031-390 06 00 till 99, 040-628 04 00 till 99), så att
    inget nummer i korpusen eller i de incheckade filerna är någons riktiga."""
    slag, n = i % 4, i // 4
    if slag == 0:
        return f"70174{605 + n % 95:04d}"
    if slag == 1:
        return f"8465004{n % 100:02d}"
    if slag == 2:
        return f"3139006{n % 100:02d}"
    return f"4062804{n % 100:02d}"


def sanning(antal: int, start: int = 0) -> list[dict[str, Any]]:
    """Facit: `antal` bolag med de värden API:t ska svara med."""
    ut = []
    for i in range(start, start + antal):
        efterled, form = _EFTERLED[i % len(_EFTERLED)]
        nr = orgnr(i)
        ut.append({
            "i": i,
            "external_id": f"K{i:05d}",
            "nsn": _nsn(i),
            "name": f"{_FORLED[i % len(_FORLED)]} {i} {efterled}",
            "org_number": f"{nr[:6]}-{nr[6:]}",
            "vat_number": f"SE{nr}01",
            "legal_form": form,
            "sni_code": _SNI[i % len(_SNI)],
            # Under example.se, som projektets övriga påhittade domäner.
            "domain": f"bolag{i}.example.se",
            "email": f"info@bolag{i}.example.se",
            "phone": "+46" + _nsn(i),
            "address.street": f"{_GATOR[i % len(_GATOR)]} {i % 90 + 1}{' B' if i % 4 == 0 else ''}",
            "address.postal_code": f"{100 + (i * 31) % 880:03d} {(i * 17) % 100:02d}",
            "address.city": _ORTER[i % len(_ORTER)],
            "address.country": "SE",
            "employees": 1 + (i * 37) % 480,
            "revenue_sek": 250_000 + (i * 104_729) % 90_000_000,
            "relation": _RELATIONER[i % len(_RELATIONER)],
            "customer_since": (date(2012, 1, 1) + timedelta(days=(i * 53) % 4700)).isoformat(),
            "contract_end": (date(2026, 1, 1) + timedelta(days=(i * 29) % 1400)).isoformat(),
            "owner": _ANSVARIGA[i % len(_ANSVARIGA)],
        })
    assert len({s["org_number"] for s in ut}) == len(ut)
    return ut


def personer(bolag: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """En kontaktperson per bolag, med bolagets nummer och kundnummer att länka på."""
    ut = []
    for s in bolag:
        i = s["i"]
        fornamn, efternamn = _FORNAMN[i % len(_FORNAMN)], _EFTERNAMN[(i // 3) % len(_EFTERNAMN)]
        ut.append({
            "i": i, "external_id": f"P{i:05d}", "first_name": fornamn, "last_name": efternamn,
            "title": _TITLAR[i % len(_TITLAR)], "email": f"person{i}@bolag{i}.example.se",
            "phone": "+46" + _nsn(i), "mobile": "+46" + _nsn(4 * (i * 7 % 95)),
            "nsn": _nsn(i), "mobil_nsn": _nsn(4 * (i * 7 % 95)),
            "company_org_number": s["org_number"], "company_external_id": s["external_id"],
        })
    return ut


# -- Värdenas former ---------------------------------------------------------


def _val(former: list[Any], i: int) -> Any:
    return former[i % len(former)]


def f_orgnr(s: dict, i: int, typer: str = "text") -> Any:
    n = s["org_number"].replace("-", "")
    former: list[Any] = [
        f"{n[:6]}-{n[6:]}", n, f"16{n[:6]}-{n[6:]}", f"SE{n}01", f"{n[:6]} {n[6:]}", f"{n[:6]}–{n[6:]}",
        f" {n[:6]}-{n[6:]} ", f"16{n}", f"{n[:6]}‑{n[6:]}", f"SE {n[:6]}-{n[6:]} 01",
    ]
    if typer == "egna":
        former.append(int(n))
    if typer == "pandas":
        return float(n)
    return _val(former, i)


def f_telefon(nsn: str, i: int, typer: str = "text") -> Any:
    rikt = 1 if nsn.startswith("8") else 2
    a, b = "0" + nsn[:rikt], nsn[rikt:]
    former: list[Any] = [
        f"{a}-{b}", f"{a}-{b[:3]} {b[3:5]} {b[5:]}", f"+46 {nsn[:rikt]} {b}", f"0046{nsn}",
        f"+46 (0){nsn[:rikt]}-{b}", f"46{nsn}", f"{a} {b}", f"({a}) {b}", f"{a}-{b} (växel)",
        # Excel har tappat nollan: bara ett mobilnummer går då att känna igen.
        nsn if nsn.startswith("7") else f"{a} {b}",
        f"Tel: {a}-{b}", f"{a}-{b} / 0771-123 456",
    ]
    if typer == "pandas" and nsn.startswith("7"):
        return float(nsn)
    return _val(former, i)


def f_postnr(s: dict, i: int, typer: str = "text") -> Any:
    p = s["address.postal_code"]
    tatt = p.replace(" ", "")
    former: list[Any] = [p, tatt, f"SE-{p}", f"S-{tatt}", f"{p[:3]} {p[4:]}", f"SE {tatt}"]
    if typer == "egna":
        former.append(int(tatt))
    if typer == "pandas":
        return float(tatt)
    return _val(former, i)


def f_datum(iso: str, i: int, typer: str = "text") -> Any:
    d = date.fromisoformat(iso)
    former: list[Any] = [
        iso, f"{iso} 00:00:00", d.strftime("%d/%m/%Y"), d.strftime("%d.%m.%Y"), d.strftime("%Y%m%d"),
        f"{iso}T00:00:00.000Z", d.strftime("%Y/%m/%d"), d.strftime("%d-%m-%Y"), f"{iso}T00:00:00",
        f"{d.day}/{d.month}/{d.year}", f"{d.day}.{d.month}.{d.year}", f"{iso} 00:00",
    ]
    if typer == "pandas":
        return f"{iso} 00:00:00"
    if typer == "egna":
        # Epoktid i millisekunder (HubSpot med flera) och Excels löpnummer.
        former += [int((d - date(1970, 1, 1)).total_seconds() * 1000), (d - date(1899, 12, 30)).days]
    return _val(former, i)


def f_anstallda(n: int, i: int, typer: str = "text") -> Any:
    if typer == "pandas":
        return float(n)
    former: list[Any] = [str(n), f"{n}.0", f"{n} st", f"{n},0", f" {n} "]
    if typer == "egna":
        former = [n, float(n), str(n)]
    return _val(former, i)


def _tusental(n: int, skilje: str) -> str:
    return f"{n:,}".replace(",", skilje)


def f_omsattning(n: int, i: int, typer: str = "text") -> Any:
    if typer == "pandas":
        return float(n)
    former: list[Any] = [
        str(n), _tusental(n, " "), f"{_tusental(n, ' ')} kr", f"{_tusental(n, ' ')},00", f"{_tusental(n, ',')}.00",
        _tusental(n, "."), f"{n}.0", f"{n} SEK", f"{_tusental(n, ' ')} kr",
    ]
    if typer == "egna":
        former = [n, float(n), str(n)]
    return _val(former, i)


_RELATIONSORD = {
    "customer": ["Kund", "customer", "Aktiv", "KUND", "Client", " kund "],
    "prospect": ["Prospekt", "Lead", "prospect"],
    "former_customer": ["Tidigare kund", "Former customer", "Avslutad", "churned"],
    "partner": ["Partner", "partner"],
    "supplier": ["Leverantör", "Supplier", "vendor", "leverantor"],
}


def f_relation(r: str, i: int) -> str:
    return _val(_RELATIONSORD[r], i // len(_RELATIONER))


def f_webb(doman: str, i: int) -> str:
    return _val([f"www.{doman}", f"https://{doman}", f"https://www.{doman}/", doman, f"HTTP://WWW.{doman.upper()}",
                 f"http://{doman}/om-oss", f" {doman} "], i)


def f_epost(adress: str, i: int) -> str:
    return _val([adress, adress.capitalize(), f"Bolaget <{adress}>", f"mailto:{adress}", f" {adress} ",
                 adress.upper(), f"{adress}; ekonomi@{adress.split('@')[1]}"], i)


def f_land(i: int) -> str:
    return _val(["SE", "Sverige", "Sweden", "se", "", "SVERIGE"], i)


def f_form(form: str, i: int) -> str:
    return _val({"AB": ["AB", "Aktiebolag", "aktiebolag", "49"], "HB": ["HB", "Handelsbolag", "31"],
                 "KB": ["KB", "Kommanditbolag"]}[form], i // len(_EFTERLED))


def f_sni(kod: str, i: int, typer: str = "text") -> Any:
    if typer == "pandas":
        return float(kod)
    former: list[Any] = [kod, f"{kod[:2]}.{kod[2:]}", f"{kod[:2]} {kod[2:]}"]
    if typer == "egna":
        former.append(int(kod))
    return _val(former, i // len(_SNI))


def f_moms(moms: str, i: int) -> str:
    return _val([moms, f"SE {moms[2:8]}-{moms[8:12]} 01", moms.lower(), f"SE{moms[2:12]} 01"], i)


def varden(s: dict, typer: str = "text") -> dict[str, Any]:
    """Bolagets värden som kundens system skrev dem, med fältens API-namn som nycklar."""
    i = s["i"]
    return {
        "external_id": s["external_id"],
        "name": _val([s["name"], f"  {s['name']} ", s["name"].replace(" ", "  ", 1)], i),
        "org_number": f_orgnr(s, i, typer),
        "vat_number": f_moms(s["vat_number"], i),
        "legal_form": f_form(s["legal_form"], i),
        "sni_code": f_sni(s["sni_code"], i, typer),
        "domain": f_webb(s["domain"], i),
        "email": f_epost(s["email"], i),
        # Formen väljs av var fjärde rad, så att varje form träffar varje sorts nummer.
        "phone": f_telefon(s["nsn"], i // 4, typer),
        "address.street": s["address.street"],
        "address.postal_code": f_postnr(s, i, typer),
        "address.city": _val([s["address.city"], f" {s['address.city']} "], i // len(_ORTER)),
        "address.country": f_land(i),
        "employees": f_anstallda(s["employees"], i, typer),
        "revenue_sek": f_omsattning(s["revenue_sek"], i, typer),
        "relation": f_relation(s["relation"], i),
        "customer_since": f_datum(s["customer_since"], i, typer),
        "contract_end": f_datum(s["contract_end"], i + 5, typer),
        "owner": s["owner"],
    }


# -- Rubrikernas former ------------------------------------------------------

#: Fältets API-namn till kundens rubrik. En punkt i värdet är ett nästlat objekt i JSON.
R_KANON = {
    "external_id": "external_id", "name": "name", "org_number": "org_number", "vat_number": "vat_number",
    "legal_form": "legal_form", "sni_code": "sni_code", "domain": "website", "email": "email", "phone": "phone",
    "address.street": "address.street", "address.postal_code": "address.postal_code", "address.city": "address.city",
    "address.country": "address.country", "employees": "employees", "revenue_sek": "revenue_sek",
    "relation": "relation", "customer_since": "customer_since", "contract_end": "contract_end", "owner": "owner",
}
R_SV_EXCEL = {
    "external_id": "Kundnummer", "name": "Företagsnamn", "org_number": "Org.nr", "vat_number": "Momsnr",
    "legal_form": "Bolagsform", "sni_code": "SNI-kod", "domain": "Hemsida", "email": "E-post", "phone": "Telefon",
    "address.street": "Adress", "address.postal_code": "Postnummer", "address.city": "Ort", "address.country": "Land",
    "employees": "Antal anställda", "revenue_sek": "Omsättning", "relation": "Kundstatus",
    "customer_since": "Kund sedan", "contract_end": "Avtalsslut", "owner": "Säljare",
}
R_EN_TITEL = {
    "external_id": "ID", "name": "Company Name", "org_number": "Organization Number", "vat_number": "VAT Number",
    "legal_form": "Legal Form", "sni_code": "SNI Code", "domain": "Website", "email": "Email", "phone": "Phone",
    "address.street": "Street", "address.postal_code": "Zip", "address.city": "City", "address.country": "Country",
    "employees": "Employees", "revenue_sek": "Revenue", "relation": "Type", "customer_since": "Customer Since",
    "contract_end": "Contract End", "owner": "Owner",
}
R_CAMEL = {
    "external_id": "customerNumber", "name": "companyName", "org_number": "orgNumber", "vat_number": "vatNumber",
    "legal_form": "legalForm", "sni_code": "sniCode", "domain": "website", "email": "email", "phone": "phone",
    "address.street": "address.street", "address.postal_code": "address.postalCode", "address.city": "address.city",
    "address.country": "address.country", "employees": "employees", "revenue_sek": "revenue", "relation": "type",
    "customer_since": "customerSince", "contract_end": "contractEnd", "owner": "owner",
}
#: Ett äldre affärssystem: versaler, understreck, inga å, ä eller ö.
R_VERSALER = {
    "external_id": "KUNDNR", "name": "FORETAGSNAMN", "org_number": "ORGNR", "vat_number": "MOMSREGNR",
    "legal_form": "BOLAGSFORM", "sni_code": "SNI", "domain": "HEMSIDA", "email": "EPOST", "phone": "TELEFON",
    "address.street": "GATUADRESS", "address.postal_code": "POSTNR", "address.city": "POSTORT", "address.country": "LAND",
    "employees": "ANTAL_ANSTALLDA", "revenue_sek": "OMSATTNING", "relation": "KUNDTYP",
    "customer_since": "KUND_SEDAN", "contract_end": "AVTAL_SLUTAR", "owner": "KUNDANSVARIG",
}
#: Andra vanliga skrivsätt i svenska kalkylblad.
R_SV_ANDRA = {
    "external_id": "Kundnr", "name": "Bolagsnamn", "org_number": "Organisationsnr", "vat_number": "VAT-nummer",
    "legal_form": "Juridisk form", "sni_code": "SNI kod", "domain": "Webbadress", "email": "E-postadress",
    "phone": "Telefonnr", "address.street": "Besöksadress", "address.postal_code": "Postnr", "address.city": "Postort",
    "address.country": "Land", "employees": "Anställda", "revenue_sek": "Omsättning (kr)", "relation": "Relation",
    "customer_since": "Kund sedan", "contract_end": "Avtal t.o.m.", "owner": "Ansvarig säljare",
}
R_PANDAS = {
    "external_id": "id", "name": "company", "org_number": "organisationsnummer", "vat_number": "vat",
    "legal_form": "bolagsform", "sni_code": "sni", "domain": "url", "email": "mejl", "phone": "tel",
    "address.street": "street", "address.postal_code": "zipcode", "address.city": "stad", "address.country": "country",
    "employees": "antal_anstallda", "revenue_sek": "omsattning", "relation": "status",
    "customer_since": "customer_since", "contract_end": "contract_end", "owner": "ansvarig",
}


def _post(s: dict, rubriker: dict[str, str], typer: str, nastlat: bool) -> dict[str, Any]:
    ut: dict[str, Any] = {}
    for falt_, varde in varden(s, typer).items():
        rubrik = rubriker[falt_]
        if nastlat and "." in rubrik:
            yttre, inre = rubrik.split(".", 1)
            ut.setdefault(yttre, {})[inre] = varde
        else:
            ut[rubrik] = varde
    return ut


def _csv(poster: list[dict[str, Any]], skilje: str, *, citera: int = csv.QUOTE_MINIMAL, forrad: str = "",
         radslut: str = "\r\n", svans: int = 0) -> str:
    ut = io.StringIO()
    skrivare = csv.writer(ut, delimiter=skilje, quoting=citera, lineterminator=radslut)
    rubriker = list(poster[0])
    skrivare.writerow(rubriker + [""] * svans)
    for nr, p in enumerate(poster):
        skrivare.writerow([p[r] for r in rubriker] + [""] * svans)
        if svans and nr % 40 == 7:
            skrivare.writerow([""] * (len(rubriker) + svans))        # tomma rader mitt i filen
    return forrad + ut.getvalue()


@dataclass
class Sats:
    """En kropp som kundens system skulle skicka den."""

    kropp: bytes
    typ: str
    #: Anslutningens egna mappning, när formen kräver en.
    mappning: dict[str, Any] | None = None


@dataclass
class Form:
    namn: str
    beskrivning: str
    bygg: Callable[[list[dict[str, Any]]], Sats]
    #: Fält som formen inte bär alls (mäts inte).
    saknar: tuple[str, ...] = ()


def _json(poster: Any) -> bytes:
    return json.dumps(poster, ensure_ascii=False).encode("utf-8")


def _json_pandas(sann: list[dict[str, Any]]) -> bytes:
    """pandas `to_json(orient="records")` på en tabell med luckor: tal blir flyttal och luckor NaN."""
    poster = [_post(s, R_PANDAS, "pandas", False) for s in sann]
    for nr, p in enumerate(poster):
        p["fax"] = float("nan")                 # en kolumn som alltid är tom
        p["Unnamed: 0"] = nr                    # radnumret pandas skriver ut
    return json.dumps(poster, ensure_ascii=False).encode("utf-8")       # NaN skrivs som NaN, som pandas gör


#: Ett eget system med egna namn och egen struktur. Går bara in med kundens egen mappning.
EGEN_MAPPNING = {"bolag": {
    "externt_id": "kund.nr", "namn": "kund.benamning", "orgnr": "kund.orgnr_utan_streck", "momsnr": "kund.moms",
    "bolagsform": "kund.form", "sni": "kund.bransch", "webbplats": "kontakt.www", "epost": "kontakt.mail",
    "telefon": "kontakt.vaxel", "gatuadress": "adr[typ=besok].gata", "postnr": "adr[typ=besok].pnr",
    "postort": "adr[typ=besok].ort", "land": "adr[typ=besok].land", "anstallda": "nyckeltal.ant_anst",
    "omsattning": {"fran": "nyckeltal.oms_tkr", "faktor": 1000},
    "relation": {"fran": "status_kod", "uppslag": {"1": "kund", "2": "prospekt", "3": "tidigare_kund",
                                                    "4": "partner", "5": "leverantor"}},
    "kund_sedan": "start", "avtalsslut": "bindning_tom", "ansvarig": "ks",
}}


def _eget_system(sann: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ut = []
    for s in sann:
        v = varden(s, "egna")
        ut.append({
            "kund": {"nr": s["external_id"], "benamning": v["name"], "orgnr_utan_streck": s["org_number"].replace("-", ""),
                     "moms": v["vat_number"], "form": v["legal_form"], "bransch": v["sni_code"]},
            "kontakt": {"www": v["domain"], "mail": v["email"], "vaxel": v["phone"]},
            "adr": [{"typ": "faktura", "gata": "Box 123", "pnr": "100 05", "ort": "Stockholm", "land": "SE"},
                    {"typ": "besok", "gata": v["address.street"], "pnr": v["address.postal_code"],
                     "ort": v["address.city"], "land": v["address.country"]}],
            # Omsättningen i tusental kronor, som i svenska årsredovisningar.
            "nyckeltal": {"ant_anst": v["employees"], "oms_tkr": s["revenue_sek"] / 1000},
            "status_kod": _RELATIONER.index(s["relation"]) + 1,
            "start": v["customer_since"], "bindning_tom": v["contract_end"], "ks": v["owner"],
        })
    return ut


FORMER: list[Form] = [
    Form("json_dokumenterad", "JSON med API:ts egna fältnamn och nästlad adress",
         lambda s: Sats(_json({"items": [_post(x, R_KANON, "egna", True) for x in s]}), "application/json")),
    Form("json_camelcase", "JSON ur ett eget system: camelCase, nästlad adress, tal som tal",
         lambda s: Sats(_json({"items": [_post(x, R_CAMEL, "egna", True) for x in s]}), "application/json")),
    Form("json_lista_versaler", "JSON-lista ur ett äldre affärssystem: VERSALER utan å, ä och ö",
         lambda s: Sats(_json([_post(x, R_VERSALER, "text", False) for x in s]), "application/json")),
    Form("json_pandas", "pandas to_json: flyttal, NaN i luckor, datum med klockslag",
         lambda s: Sats(_json_pandas(s), "application/json")),
    Form("json_eget_med_mappning", "JSON med egna namn och egen struktur, med kundens mappning på anslutningen",
         lambda s: Sats(_json({"items": _eget_system(s)}), "application/json", EGEN_MAPPNING)),
    Form("csv_excel_utf8_bom", "svensk Excel, CSV UTF-8: semikolon, BOM, svenska rubriker",
         lambda s: Sats(("﻿" + _csv([_post(x, R_SV_EXCEL, "text", False) for x in s], ";")).encode("utf-8"), "text/csv")),
    Form("csv_excel_windows1252", "svensk Excel, CSV (avgränsad): semikolon, Windows-1252",
         lambda s: Sats(_latin(_csv([_post(x, R_SV_EXCEL, "text", False) for x in s], ";")).encode("cp1252"),
                        "text/csv")),
    Form("csv_engelsk_citerad", "engelsk export: komma, allt inom citat, radslut LF",
         lambda s: Sats(_csv([_post(x, R_EN_TITEL, "text", False) for x in s], ",", citera=csv.QUOTE_ALL,
                             radslut="\n").encode("utf-8"), "text/csv; charset=utf-8")),
    Form("tsv_excel_utf16", "Excels Unicode-text: tabb, UTF-16 med BOM",
         lambda s: Sats(_csv([_post(x, R_SV_ANDRA, "text", False) for x in s], "\t").encode("utf-16"),
                        "text/csv")),
    Form("csv_sep_rad_tomma", "CSV med sep=; på första raden, tomma kolumner sist och tomma rader",
         lambda s: Sats(_csv([_post(x, R_SV_ANDRA, "text", False) for x in s], ";", forrad="sep=;\r\n", svans=3)
                        .encode("utf-8"), "text/csv")),
    Form("csv_mac_roman", "Excel för Mac, CSV: semikolon, Mac Roman, radslut CR",
         lambda s: Sats(_latin(_csv([_post(x, R_SV_EXCEL, "text", False) for x in s], ";", radslut="\r"))
                        .encode("mac_roman"), "text/csv")),
    Form("csv_excel_msdos", "Excel, CSV (MS-DOS): semikolon, DOS-kodningen CP850",
         lambda s: Sats(_dos(_csv([_post(x, R_SV_EXCEL, "text", False) for x in s], ";")).encode("cp850"), "text/csv")),
]


def _latin(text: str) -> str:
    """Tecknen som saknas i Windows-1252 och Mac Roman, så som de systemen själva hade skrivit dem."""
    return text.replace("‑", "-").replace(" ", " ")


def _dos(text: str) -> str:
    """DOS-kodningen har inget tankstreck: ett system som skriver CP850 skriver bindestreck."""
    return _latin(text).replace("\u2013", "-")


# -- Mätningen ---------------------------------------------------------------


@dataclass
class Matning:
    form: str
    rader: int
    status: int
    #: fält → [rätt, förklarat, tyst saknas, tyst fel]
    falt: dict[str, list[int]] = field(default_factory=dict)
    #: Poster som inte blev en rad alls, per skäl.
    hoppade: dict[str, int] = field(default_factory=dict)
    #: De första tysta bortfallen, för felsökning: (rad, fält, skickat, sparat, facit).
    tysta: list[tuple] = field(default_factory=list)
    svar: dict[str, Any] = field(default_factory=dict)

    @property
    def tyst(self) -> int:
        return sum(r[2] + r[3] for r in self.falt.values())

    @property
    def forklarat(self) -> int:
        return sum(r[1] for r in self.falt.values())

    @property
    def ratt(self) -> int:
        return sum(r[0] for r in self.falt.values())


def _platt(bolag: dict[str, Any]) -> dict[str, Any]:
    ut = {k: v for k, v in bolag.items() if not isinstance(v, (dict, list))}
    ut.update({f"address.{k}": v for k, v in (bolag.get("address") or {}).items()})
    return ut


_FALT_IN = {"domain": "website"}


async def alla(klient, vag: str) -> list[dict[str, Any]]:
    ut, markor = [], None
    while True:
        svar = (await klient.get(vag, params={"limit": 200, **({"cursor": markor} if markor else {})})).json()
        ut += svar["data"]
        markor = svar.get("next_cursor")
        if not markor:
            return ut


async def mat(klient, form: Form, sann: list[dict[str, Any]], *, anslutning: str | None = None) -> Matning:
    """Skickar formen som en sats och jämför det sparade med facit, fält för fält."""
    sats = form.bygg(sann)
    namn = anslutning or form.namn
    skapad = await klient.post(f"{V1}/connections", json={
        "name": namn, "system": "generisk", **({"mapping": sats.mappning} if sats.mappning else {})})
    if skapad.status_code not in (201, 409):
        # Anslutningen gick inte att skapa (mappningen avvisades): hela formen är bortfall.
        m = Matning(form.namn, len(sann), skapad.status_code, falt={f: [0, 0, len(sann), 0] for f in BOLAGSFALT})
        m.svar = skapad.json()
        return m
    svar = await klient.post(f"{V1}/sync/companies", params={"connection": namn}, content=sats.kropp,
                             headers={"content-type": sats.typ})
    m = Matning(form.namn, len(sann), svar.status_code, falt={f: [0, 0, 0, 0] for f in BOLAGSFALT if f not in form.saknar})
    if svar.status_code != 200:
        m.svar = svar.json()
        for f in m.falt:
            m.falt[f][2] = len(sann)
        m.tysta = [(0, "*", svar.status_code, json.dumps(m.svar, ensure_ascii=False)[:160], None)]
        return m
    kropp = svar.json()
    m.svar = {k: v for k, v in kropp.items() if k != "items"}
    sparade = {b["id"]: _platt(b) for b in await alla(klient, f"{V1}/companies")}
    omappade = {str(o.get("field")).casefold() for o in kropp.get("unmapped_fields") or []}
    skickat = [varden(s, "text") for s in sann]
    assert len(kropp["items"]) == len(sann), (len(kropp["items"]), len(sann))
    for s, post, ra in zip(sann, kropp["items"], skickat):
        faltfel = {_FALT_UT_TEST.get(f["falt"], f["falt"]) for f in post.get("field_errors") or []}
        bolag = sparade.get(post.get("id") or "")
        if bolag is None:
            m.hoppade[post.get("reason") or post["status"]] = m.hoppade.get(post.get("reason") or post["status"], 0) + 1
        for f in m.falt:
            fick = (bolag or {}).get(f)
            if fick == s[f]:
                m.falt[f][0] += 1
            elif (f in faltfel and fick is None) or (bolag is None and post.get("reason")):
                m.falt[f][1] += 1
            else:
                m.falt[f][3 if fick is not None else 2] += 1
                if len(m.tysta) < 12:
                    m.tysta.append((s["i"], f, ra.get(f), fick, s[f]))
    _ = omappade
    return m


#: Fältfelens svenska fältnamn till mätningens namn.
_FALT_UT_TEST = {
    "namn": "name", "orgnr": "org_number", "momsnr": "vat_number", "bolagsform": "legal_form", "sni": "sni_code",
    "webbplats": "domain", "epost": "email", "telefon": "phone", "gatuadress": "address.street",
    "postnr": "address.postal_code", "postort": "address.city", "land": "address.country", "anstallda": "employees",
    "omsattning": "revenue_sek", "relation": "relation", "kund_sedan": "customer_since", "avtalsslut": "contract_end",
    "ansvarig": "owner", "fornamn": "first_name", "efternamn": "last_name", "titel": "title", "mobil": "mobile",
}


def tabell(matningar: list[Matning]) -> str:
    """Bortfallet per form och fält, som Markdown."""
    rader = ["| Form | Rader | Rätt | Förklarat | Tyst bortfall | Fält med tyst bortfall |", "|---|---:|---:|---:|---:|---|"]
    for m in matningar:
        tysta = ", ".join(f"{f} ({r[2] + r[3]})" for f, r in m.falt.items() if r[2] + r[3])
        if m.status != 200:
            tysta = f"hela satsen avvisad: {m.status} {(m.svar.get('detail') or {}).get('code', '')}"
        rader.append(f"| `{m.form}` | {m.rader} | {m.ratt} | {m.forklarat} | {m.tyst} | {tysta or 'inga'} |")
    return "\n".join(rader)


async def _kor(antal: int = 120) -> list[Matning]:
    """Varje form mot en egen, tom kund, så att formerna inte påverkar varandra."""
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.api import crm, crm_v1
    from app.crm import nycklar, tillgang
    from app.storage.memory import MemoryStorage

    ut = []
    for form in FORMER:
        app = FastAPI()
        app.include_router(crm_v1.router)
        app.include_router(crm.router)
        app.state.storage = MemoryStorage()
        crm_v1.nollstall_tak()
        tillgang.nollstall()
        tenant = await app.state.storage.create_tenant(slug="prov", name="Prov AB", kraver_avtal=False)
        app.state.storage.__dict__.setdefault("_crm_tillgang", {})[tenant["id"]] = {"addons": ["crm"], "trial_slut": None}
        nyckel = (await nycklar.skapa(app.state.storage, tenant["id"], tenant_namn="Prov AB", namn="prov",
                                      omfang=["crm:las", "crm:skriv", "crm:synk", "crm:admin"]))["api_key"]
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                               headers={"X-API-Key": nyckel}) as k:
            ut.append(await mat(k, form, sanning(antal)))
    return ut


if __name__ == "__main__":
    import asyncio
    import sys

    matningar = asyncio.run(_kor(int(sys.argv[1]) if len(sys.argv) > 1 else 120))
    sys.stdout.reconfigure(encoding="utf-8")
    print(tabell(matningar))
    for m in matningar:
        if m.tysta:
            print(f"\n{m.form}:")
            for rad in m.tysta:
                print("  ", rad)
