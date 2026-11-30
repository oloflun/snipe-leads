"""Hårdtestet av kundens väg in med egen data (Antons handoff 2026-11-30 § 5).

"Kontrollera att en kund verkligen kan använda vårt API för att lägga in sina
kundlistor och data från egna system (även egengjorda), att datan dyker upp
rätt hos oss, med så lite bortfall och så hög anpassning som möjligt."

Korpusen och mätningen står i `kunddata.py`: en påhittad kundstock med känt
facit, skriven i de former kunder har (svensk Excel i fem teckenkodningar, en
engelsk export, camelCase ur ett eget system, pandas med flyttal och NaN, ett
äldre affärssystem i versaler, ett helt eget format med kundens mappning), och
varje värde i de skrivsätt som förekommer.

Regeln testerna håller: **inget faller bort utan besked.** Ett värde som går att
tolka sparas rätt. Ett som inte går att tolka står som fältfel på sin rad, med
en kod, och resten av raden sparas. En kolumn som ingen regel läste står i
svarets `unmapped_fields`. Ett fel värde sparas aldrig tyst.

Uppmätt 2026-11-30 med 120 bolag per form (tolv former, 18 fält, 25 920 värden):
10 910 rätt före rättningarna (42,1 %), 25 920 efter. Se
docs/crm/HARDTEST-KUNDDATA-2026-11-30.md.

Minneslagret tar emot allt. Det en riktig databas inte tar emot (NUL, halva
tecken, tal större än kolumnen) prövas här på det som kommer ut ur tolkarna, och
mot Postgres i tests/db/test_crm_lagring.py.
"""

from __future__ import annotations

import csv
import io
import json
import time

import pytest

from app.leads.orgnr import _luhn_stammer

from . import kunddata as kd

V1 = kd.V1
pytestmark = pytest.mark.anyio


async def _anslutning(k, namn: str = "eget", **falt) -> None:
    svar = await k.post(f"{V1}/connections", json={"name": namn, "system": "generisk", **falt})
    assert svar.status_code == 201, svar.text


async def _synka(k, poster, namn: str = "eget", objekt: str = "companies"):
    svar = await k.post(f"{V1}/sync/{objekt}", json={"connection": namn, "items": poster})
    assert svar.status_code == 200, svar.text
    return svar.json()


async def _bolag(k) -> list[dict]:
    return await kd.alla(k, f"{V1}/companies")


# -- Varje form, utan bortfall ------------------------------------------------


@pytest.mark.parametrize("form", kd.FORMER, ids=lambda f: f.namn)
async def test_varje_form_gar_in_utan_bortfall(buddy, form):
    """120 bolag i kundens form: varje rad blir ett bolag och varje fält får facits värde."""
    sann = kd.sanning(120)
    async with buddy.klient() as k:
        m = await kd.mat(k, form, sann)
        assert m.status == 200, m.svar
        assert m.hoppade == {}, m.hoppade
        fel = {f: r for f, r in m.falt.items() if r != [len(sann), 0, 0, 0]}
        assert not fel, f"{form.namn}: [rätt, förklarat, tyst saknas, tyst fel] {fel}; de första: {m.tysta[:6]}"
        assert m.svar["counts"]["created"] == len(sann)
        assert len(await _bolag(k)) == len(sann)


async def test_korpusen_bar_de_former_den_sager():
    """Mätningen är bara värd något om formerna verkligen skiljer sig åt."""
    sann = kd.sanning(120)
    kroppar = {f.namn: f.bygg(sann).kropp for f in kd.FORMER}
    assert kroppar["csv_excel_utf8_bom"].startswith(b"\xef\xbb\xbf")
    assert kroppar["tsv_excel_utf16"][:2] in (b"\xff\xfe", b"\xfe\xff")
    assert b"\xe5" in kroppar["csv_excel_windows1252"] and b"\xc3\xa5" not in kroppar["csv_excel_windows1252"]
    assert b"\x8c" in kroppar["csv_mac_roman"] and b"\n" not in kroppar["csv_mac_roman"]
    assert b"\x86" in kroppar["csv_excel_msdos"] and b"\xe5" not in kroppar["csv_excel_msdos"]
    assert kroppar["csv_excel_msdos"].decode("cp850").startswith("Kundnummer;Företagsnamn;Org.nr")
    with pytest.raises(UnicodeDecodeError):
        kroppar["csv_excel_windows1252"].decode("utf-8")
    assert kroppar["csv_sep_rad_tomma"].startswith(b"sep=;")
    assert b"NaN" in kroppar["json_pandas"] and (kd.orgnr(0) + ".0").encode() in kroppar["json_pandas"]
    assert b'"companyName"' in kroppar["json_camelcase"] and b'"postalCode"' in kroppar["json_camelcase"]
    # Varje skrivsätt av organisationsnumret, telefonnumret och datumet förekommer i korpusen.
    skickat = [kd.varden(s, "egna") for s in sann]
    assert len({type(v["org_number"]).__name__ + str(v["org_number"])[:2] for v in skickat}) >= 5
    assert {type(v["customer_since"]) for v in skickat} == {str, int}
    assert any(str(v["phone"]).startswith("7") for v in skickat), "Excel har tappat nollan på en mobil"


# -- Värden som inte går att tolka: fältfel på raden, aldrig tyst --------------


def _personnummerlikt() -> str:
    """Tio siffror med rätt kontrollsiffra och tredje siffran 1: som en enskild firmas nummer."""
    nio = "811218987"
    return next(nio + str(k) for k in range(10) if _luhn_stammer(nio + str(k)))


OTOLKBARA = [
    ("org_number", "556036-0794", "orgnr_kontrollsiffra"),
    ("org_number", "55603607", "orgnr_fel_langd"),
    ("org_number", "5,56036E+09", "orgnr_ogiltigt"),         # Excel har skrivit talet i grundpotensform
    ("org_number", "se registret", "orgnr_ogiltigt"),
    ("vat_number", "SE123", "momsnr_ogiltigt"),
    ("sni_code", "IT-konsult", "sni_ogiltig"),
    ("domain", "ingen hemsida", "webbplats_ogiltig"),
    ("email", "info(at)bolaget.se", "epost_ogiltig"),
    ("email", "se hemsidan", "epost_ogiltig"),
    ("phone", "8123456", "telefon_saknar_riktnummer"),       # abonnentnummer utan riktnummer
    ("phone", "växeln", "telefon_ogiltig"),
    ("address.postal_code", "1234", "postnr_ogiltigt"),
    ("address.postal_code", "99999", "postnr_ogiltigt"),
    ("employees", "10-19", "tal_ogiltigt"),                  # registrens storleksklass är inget tal
    ("employees", "ca 50", "tal_ogiltigt"),
    ("revenue_sek", "okänt", "tal_ogiltigt"),
    ("customer_since", "2024-02-30", "datum_ogiltigt"),
    ("customer_since", "24-01-31", "datum_ogiltigt"),        # ÅÅ-MM-DD eller DD-MM-ÅÅ: ingen gissning
    ("customer_since", 5, "datum_ogiltigt"),                 # förut sparat som 1970-01-01
    ("contract_end", "tills vidare", "datum_ogiltigt"),
    ("customer_since", 5560360793, "datum_ogiltigt"),        # ett organisationsnummer i datumkolumnen blev år 2146
    ("employees", "0701234567", "utanfor_intervall"),        # ett telefonnummer: förut 701 miljoner anställda
    ("employees", 46701234567, "utanfor_intervall"),         # och med landskod ryms det inte ens i kolumnen
    ("employees", "-3", "utanfor_intervall"),
    ("revenue_sek", -(10**16), "utanfor_intervall"),
]


async def test_otolkbara_varden_blir_faltfel_och_resten_av_raden_sparas(buddy):
    sann = kd.sanning(len(OTOLKBARA))
    poster = []
    for s, (faltnamn, varde, _) in zip(sann, OTOLKBARA):
        post = kd._post(s, kd.R_KANON, "text", True)
        if faltnamn.startswith("address."):
            post["address"][faltnamn.split(".")[1]] = varde
        else:
            post[kd.R_KANON[faltnamn]] = varde
        poster.append(post)
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, poster)
        assert ut["counts"]["created"] == len(poster), ut["counts"]
        sparade = {b["id"]: kd._platt(b) for b in await _bolag(k)}
        for s, rad, (faltnamn, varde, kod) in zip(sann, ut["items"], OTOLKBARA):
            fel = rad.get("field_errors") or []
            assert [f["kod"] for f in fel] == [kod], f"{faltnamn}={varde!r}: {fel}"
            assert kd._FALT_UT_TEST[fel[0]["falt"]] == faltnamn
            b = sparade[rad["id"]]
            # Fältet står tomt, aldrig med ett gissat värde.
            assert b[faltnamn] is None, (faltnamn, varde, b[faltnamn])
            # Resten av raden är orörd.
            assert b["name"] == s["name"] and b["address.city"] == s["address.city"] and b["owner"] == s["owner"]
        # Körningen bär samma fel, så att de går att läsa efteråt.
        korning = (await k.get(f"{V1}/sync/runs/{ut['run']['id']}")).json()
        assert len(korning["errors"]) == len(OTOLKBARA)


async def test_en_enskild_firmas_nummer_sparas_inte_men_bolaget_gor_det(buddy):
    """Numret är ägarens personnummer (docs/BESLUT.md 2026-11-23): raden går in, numret gör det inte."""
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, [{"name": "Annas Snickeri", "org_number": _personnummerlikt(), "email": "anna@snickeri.se"}])
        rad = ut["items"][0]
        assert rad["status"] == "created" and [f["kod"] for f in rad["field_errors"]] == ["orgnr_ar_personnummer"]
        b = (await _bolag(k))[0]
        assert b["org_number"] is None and b["sole_proprietor"] is True and b["email"] == "anna@snickeri.se"
        assert _personnummerlikt() not in json.dumps([ut, b])


PLATSHALLARE = ["", "   ", "-", "--", "N/A", "n/a", "#N/A", "#SAKNAS!", "NULL", "null", "None", "nan", "NaN", "(tom)", None,
                "?", "saknas", "Okänd", "unknown", "ej angivet", "NA"]


async def test_platshallare_och_luckor_ar_tomma_falt_inte_varden(buddy):
    """Det ett kalkylblad eller ett skript skriver i en tom cell. Förut blev `-` ett bolagsnamn
    och pandas `nan` en postort."""
    falt_ = ("org_number", "vat_number", "legal_form", "sni_code", "website", "email", "phone", "employees",
             "revenue_sek", "customer_since", "contract_end", "owner")
    poster = [{"name": f"Platshållare {nr} AB", **dict.fromkeys(falt_, p),
               "address": dict.fromkeys(("street", "postal_code", "city"), p)} for nr, p in enumerate(PLATSHALLARE)]
    # pandas skriver luckor som NaN, som inte är JSON men som exporten ändå innehåller.
    kropp = json.dumps({"connection": "eget", "items": poster + [
        {"name": "Lucka AB", "org_number": float("nan"), "phone": float("nan"), "employees": float("nan"),
         "customer_since": float("nan"), "address": {"city": float("nan")}}]})
    assert "NaN" in kropp
    async with buddy.klient() as k:
        await _anslutning(k)
        svar = await k.post(f"{V1}/sync/companies", content=kropp, headers={"content-type": "application/json"})
        assert svar.status_code == 200, svar.text
        ut = svar.json()
        assert ut["counts"]["created"] == len(PLATSHALLARE) + 1
        assert not [r for r in ut["items"] if r.get("field_errors")], "en tom cell är inget fel"
        for b in map(kd._platt, await _bolag(k)):
            for f in ("org_number", "vat_number", "legal_form", "sni_code", "website", "email", "phone", "employees",
                      "revenue_sek", "customer_since", "contract_end", "owner", "address.street",
                      "address.postal_code", "address.city"):
                assert b[f] is None, (b["name"], f, b[f])
        # Ett namn som bara är en platshållare är inget bolag: raden hoppas över med ett skäl.
        tomma = await _synka(k, [{"name": p, "email": f"info{nr}@exempel.se"} for nr, p in enumerate(["-", "N/A", "nan", " "])])
        assert [r["status"] for r in tomma["items"]] == ["skipped"] * 4
        assert {r["reason"] for r in tomma["items"]} == {"saknar_namn"}
        # Men ett bolag får heta något som innehåller ordet.
        riktigt = await _synka(k, [{"name": "Null & Intet AB"}, {"name": "N/A Konsult AB"}])
        assert [r["status"] for r in riktigt["items"]] == ["created", "created"]


async def test_varden_som_en_databas_inte_tar_emot_faller_aldrig_satsen(buddy):
    """NUL-tecken, halva emoji (ett avklippt surrogatpar), oändligt och tal större än kolumnen.
    Postgres tar inte emot NUL i text eller jsonb, ett halvt tecken går inte att koda som UTF-8,
    och kolumnen för antal anställda är 32 bitar. Förut fällde ett enda sådant värde hela satsen
    med ett serverfel. Nu rensas tecknen, och talen blir fältfel på sin rad."""
    inf = float("inf")
    poster = [
        {"id": "1", "name": "Nul\x00l AB", "city": "Ume\x00å",
         "custom": {"not\x00": "a\x00b", "halv": "ok \ud83d", "oandligt": inf, "stort": 10**30, "lucka": float("nan")}},
        {"id": "2", "name": "Halv emoji \ud83d AB", "owner": "Anna \udc00Berg", "relation": "VIP\x00"},
        {"id": "3", "name": "Telefon i fel kolumn AB", "employees": 46701234567, "revenue_sek": 10**30},
        {"id": "4", "name": "Oändligt AB", "employees": inf, "revenue_sek": -inf, "customer_since": inf, "contract_end": 1e30},
        {"id": "5", "name": "Negativt AB", "employees": -5, "revenue_sek": "999 999 999 999 999 999 tkr"},
        {"id\x00": "6", "name": "Rubrik med NUL AB", "rabatt\x00%": 5, "halv\ud83drubrik": "x"},
    ]
    kropp = json.dumps({"connection": "eget", "items": poster})
    assert "Infinity" in kropp and "\\u0000" in kropp and "\\ud83d" in kropp
    async with buddy.klient() as k:
        await _anslutning(k)
        svar = await k.post(f"{V1}/sync/companies", content=kropp, headers={"content-type": "application/json"})
        assert svar.status_code == 200, svar.text[:300]
        assert "\\u0000" not in svar.text and "\\ud83d" not in svar.text
        ut = svar.json()
        assert [r["status"] for r in ut["items"]] == ["created"] * 6
        koder = [sorted((kd._FALT_UT_TEST[f["falt"]], f["kod"]) for f in r.get("field_errors") or []) for r in ut["items"]]
        assert koder == [
            [],
            [],
            [("employees", "utanfor_intervall"), ("revenue_sek", "utanfor_intervall")],
            [("contract_end", "datum_ogiltigt"), ("customer_since", "datum_ogiltigt"), ("employees", "tal_ogiltigt"),
             ("revenue_sek", "tal_ogiltigt")],
            [("employees", "utanfor_intervall"), ("revenue_sek", "utanfor_intervall")],
            [],
        ], koder
        assert ut["unmapped_fields"] == [{"field": "halvrubrik", "count": 1}, {"field": "rabatt%", "count": 1}]
        assert ut["unrecognized_values"] == [{"field": "relation", "value": "VIP", "count": 1}]
        bolag = {b["name"]: {**kd._platt(b), "custom": b["custom"]} for b in await _bolag(k)}
        assert set(bolag) == {"Null AB", "Halv emoji AB", "Telefon i fel kolumn AB", "Oändligt AB", "Negativt AB",
                              "Rubrik med NUL AB"}
        assert bolag["Null AB"]["address.city"] == "Umeå"
        assert bolag["Null AB"]["custom"] == {"not": "ab", "halv": "ok ", "oandligt": "inf", "stort": str(10**30)}
        assert bolag["Halv emoji AB"]["owner"] == "Anna Berg" and bolag["Halv emoji AB"]["relation"] == "customer"
        for namn in ("Telefon i fel kolumn AB", "Oändligt AB", "Negativt AB"):
            assert bolag[namn]["employees"] is None and bolag[namn]["revenue_sek"] is None, namn
        assert bolag["Oändligt AB"]["customer_since"] is None and bolag["Oändligt AB"]["contract_end"] is None
        # Allt som sparats och allt som svaras går att koda: inget NUL, inget halvt tecken.
        allt = json.dumps([list(bolag.values()), (await k.get(f"{V1}/sync/runs/{ut['run']['id']}")).json()], ensure_ascii=False)
        assert "\x00" not in allt
        allt.encode("utf-8")
        # Ett rimligt stort tal går in: tre miljarder i omsättning och en halv miljon anställda.
        stort = await _synka(k, [{"name": "Stort AB", "employees": 500_000, "revenue_sek": 3_000_000_000}])
        assert not stort["items"][0].get("field_errors")
        b = next(b for b in await _bolag(k) if b["name"] == "Stort AB")
        assert (b["employees"], b["revenue_sek"]) == (500_000, 3_000_000_000)


def test_tolkarna_kastar_bara_faltfel():
    """Varje tolk, med varje sorts skräp: svaret är ett värde, ingenting eller ett fältfel. Aldrig
    ett annat undantag, som hade blivit ett serverfel för hela satsen."""
    from app.crm import falt

    skrap = [None, "", " ", "-", 0, 1, -1, 5, 45322, 10**30, -(10**30), 0.0, 1.5, 1e30, -1e30, float("inf"),
             float("-inf"), float("nan"), True, False, "\x00", "a\x00b", "\ud83d", "\udc00x", "9" * 400, "1e999", "0x10",
             "١٢٣", "１２３", "²", "inf", "nan", "-inf", "2024-13-45", "99999999999999999999", "3/31/2024",
             "tills vidare", "🙂", "a" * 5000, "\t\n", b"bytes", ("tupel",), 3 + 4j]
    tolkar = [falt.text, falt.rensa, falt.orgnr, falt.momsnr, falt.bolagsform, falt.sni, falt.telefon, falt.epost,
              falt.webbplats, falt.postnr, falt.heltal, falt.decimaltal, falt.belopp, falt.datum, falt.tidpunkt,
              lambda v: falt.heltal(v, lagst=0, hogst=falt.STORSTA_ANTAL), lambda v: falt.postnr(v, land="NO"),
              lambda v: falt.telefon(v, land="NO")]
    for tolk in tolkar:
        for v in skrap:
            if tolk is falt.rensa and not isinstance(v, str):
                continue
            try:
                ut = tolk(v)
            except falt.FaltFel:
                continue
            # Det som kommer ut går att lagra: ingen NUL, inget halvt tecken, och tal som ryms.
            for del_ in (ut if isinstance(ut, tuple) else (ut,)):
                if isinstance(del_, str):
                    assert "\x00" not in del_, (tolk, v)
                    del_.encode("utf-8")
                elif isinstance(del_, float):
                    assert del_ == del_ and abs(del_) != float("inf"), (tolk, v)
    assert falt.rensa("a\x00b\x07c\td\ne") == "abc\td\ne", "tabb och radslut står kvar"
    assert falt.text("Nul\x00l  \ud83d AB") == "Null AB"
    for telefon in (46701234567, "0701234567", 701234567.0):
        with pytest.raises(falt.FaltFel) as fel:
            falt.heltal(telefon, lagst=0, hogst=falt.STORSTA_ANTAL)
        assert fel.value.kod == "utanfor_intervall", telefon
    assert falt.heltal("250 000 st", lagst=0, hogst=falt.STORSTA_ANTAL) == 250_000
    assert falt.belopp(10**15) == 10**15
    with pytest.raises(falt.FaltFel):
        falt.belopp(10**15 + 1)
    # En tidpunkt i UTC blir dagen i Sverige; en tidpunkt med egen tidszon behåller sin dag.
    assert falt.datum("2025-12-31T23:00:00Z") == "2026-01-01"
    assert falt.datum("2025-12-31T20:00:00-05:00") == "2025-12-31"
    assert falt.datum("2026-06-30T00:00:00+02:00") == "2026-06-30"
    assert falt.datum("9999-12-31") == "9999-12-31", "ett utskrivet datum sparas som det står"
    # Systemens "inget datum" är en tom cell, inte ett fel och inte ett datum år 1900.
    for inget in ("1900-01-01", "0001-01-01", "0000-00-00", "1899-12-30 00:00:00", "00/00/0000"):
        assert falt.datum(inget) is None, inget
    # Normaliseringens minne tar inte emot långa namn, så det kan inte fyllas med kundens data.
    from app.crm import adaptrar

    fore = adaptrar._slat_minne.cache_info().currsize, adaptrar._rubrik_minne.cache_info().currsize
    langt = "x" * 5000
    assert adaptrar._slat(langt) == langt and adaptrar._rubrik(langt + " Y") == langt + "_y"
    assert (adaptrar._slat_minne.cache_info().currsize, adaptrar._rubrik_minne.cache_info().currsize) == fore


async def test_en_status_som_uppslaget_inte_kanner_star_i_svaret_utan_att_vara_ett_fel(buddy):
    """Förut blev en okänd status tyst en kund. Nu räknas värdet upp i svaret, så att kunden kan
    lägga det i sitt uppslag. Det är inget fältfel: leverantörernas standardmappningar räknar med
    okända kategorier, och ett fel på varje rad hade gett en supportrapport per synk."""
    poster = ([{"name": f"Vip {i} AB", "Kundstatus": "VIP"} for i in range(3)]
              + [{"name": "Vilande AB", "status": " vilande "}, {"name": "Kund AB", "typ": "Kund"},
                 {"name": "Tom AB", "status": "-"}, {"name": "Tal AB", "status": 7.0}])
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, poster)
        assert ut["counts"]["created"] == 7 and not [r for r in ut["items"] if r.get("field_errors")]
        assert ut["unrecognized_values"] == [
            {"field": "relation", "value": "VIP", "count": 3},
            {"field": "relation", "value": "7.0", "count": 1},
            {"field": "relation", "value": "vilande", "count": 1},
        ]
        assert ut["run"]["errors"] == [] and ut["run"]["support"] is None, "inget fel, ingen supportrapport"
        relationer = {b["name"]: b["relation"] for b in await _bolag(k)}
        assert set(relationer.values()) == {"customer"}, relationer
        # Kunden lägger värdena i sitt uppslag, och då betyder de något.
        assert (await k.patch(f"{V1}/connections/eget", json={"mapping": {"bolag": {"relation": {
            "fran": ["kundstatus", "status", "typ"],
            "uppslag": {"vip": "kund", "vilande": "tidigare_kund", "7": "partner", "kund": "kund"}}}}})).status_code == 200
        igen = await _synka(k, poster)
        assert igen["unrecognized_values"] == []
        relationer = {b["name"]: b["relation"] for b in await _bolag(k)}
        assert (relationer["Vilande AB"], relationer["Tal AB"], relationer["Vip 0 AB"]) == ("former_customer", "partner", "customer")
        # Med ett eget standardvärde har kunden redan sagt vad det okända ska bli: inget besked.
        assert (await k.patch(f"{V1}/connections/eget", json={"mapping": {"bolag": {"relation": {
            "fran": "status", "uppslag": {"a": "kund"}, "standard": "prospekt"}}}})).status_code == 200
        assert (await _synka(k, [{"name": "Standard AB", "status": "okänt"}]))["unrecognized_values"] == []


async def test_leverantorernas_okanda_kategorier_ar_inga_fel(buddy):
    """Lime skickar relationen som ett tal ingen dokumenterat, Dynamics har kundtyper utan motsvarighet
    och Salesforce har typer som Competitor. Raden går in utan fel, och värdet står i svaret."""
    fall = [("lime", {"_id": 1, "name": "Lime AB", "buyingstatus": {"key": "onhold"}}, "onhold"),
            ("lime_go", {"id": 2, "name": "Lime Go AB", "relation": 3}, "3"),
            ("dynamics", {"accountid": "a1", "name": "Dynamics AB", "customertypecode": 1}, "1"),
            ("salesforce", {"Id": "001", "Name": "Salesforce AB", "Type": "Competitor"}, "Competitor"),
            ("hubspot", {"id": "9", "properties": {"name": "HubSpot AB", "lifecyclestage": "egen-fas"}}, "egen-fas")]
    async with buddy.klient() as k:
        for system, post, okant in fall:
            assert (await k.post(f"{V1}/connections", json={"name": system, "system": system})).status_code == 201
            ut = await _synka(k, [post], namn=system)
            assert ut["items"][0]["status"] == "created" and "field_errors" not in ut["items"][0], (system, ut["items"])
            assert ut["unrecognized_values"] == [{"field": "relation", "value": okant, "count": 1}], (system, ut)
            assert ut["run"]["errors"] == [] and ut["run"]["support"] is None, system


# -- Kolumner som ingen regel läser --------------------------------------------


async def test_kolumner_som_inte_anvands_star_i_svaret(buddy):
    """En kolumn faller aldrig bort utan besked, och beskedet bär namnet, aldrig värdena."""
    rader = "Företagsnamn;Org.nr;Rabatt %;Intern kommentar;Fax;Telefon\r\n" + "\r\n".join(
        f"Bolag {i} AB;{kd.orgnr(i)};{10 + i};{'Ring efter lunch' if i % 2 else ''};;08-123 45 6{i}" for i in range(6))
    async with buddy.klient() as k:
        await _anslutning(k)
        svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=rader.encode("cp1252"),
                            headers={"content-type": "text/csv"})
        assert svar.status_code == 200, svar.text
        ut = svar.json()
        assert ut["unmapped_fields"] == [{"field": "rabatt_%", "count": 6}, {"field": "intern_kommentar", "count": 3}]
        assert "Ring efter lunch" not in svar.text
        # Samma besked i förhandsvisningen, som inte skriver något.
        prov = await k.post(f"{V1}/connections/eget/preview", json={"object": "company", "items": [
            {"name": "Prov AB", "nyckeltal": {"vinst_tkr": 12, "ant_anst": 3}, "taggar": ["a", "b"], "custom": {"x": 1}}]})
        assert prov.status_code == 200, prov.text
        assert {o["field"] for o in prov.json()["unmapped_fields"]} == {"nyckeltal.vinst_tkr", "nyckeltal.ant_anst", "taggar"}
        # Kunden pekar ut kolumnerna, och då följer de med: en som eget fält, en som antal anställda.
        andrad = await k.patch(f"{V1}/connections/eget", json={"mapping": {"bolag": {
            "anstallda": "nyckeltal.ant_anst", "extra": {"rabatt": "rabatt_%", "vinst_tkr": "nyckeltal.vinst_tkr"}}}})
        assert andrad.status_code == 200, andrad.text
        igen = await _synka(k, [{"name": "Prov AB", "nyckeltal": {"vinst_tkr": 12, "ant_anst": 3}, "Rabatt %": 15}])
        assert igen["unmapped_fields"] == []
        b = next(b for b in await _bolag(k) if b["name"] == "Prov AB")
        assert b["employees"] == 3 and b["custom"] == {"rabatt": 15, "vinst_tkr": 12}


async def test_omsattning_i_tusental_kronor(buddy):
    """Svenska bokslut och register skriver tkr. Rubriken, värdets enhet eller kundens faktor avgör."""
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, [
            {"name": "Rubrik AB", "Omsättning (tkr)": "1 234"},
            {"name": "Enhet AB", "Omsättning": "1 234 tkr"},
            {"name": "Miljoner AB", "omsättning": "1,5 mkr"},
            {"name": "Kronor AB", "Omsättning (kr)": "1 234 000 kr"},
            {"name": "Decimal AB", "oms_tkr": 1234.5},
        ])
        assert not [r for r in ut["items"] if r.get("field_errors")] and ut["unmapped_fields"] == []
        fick = {b["name"]: b["revenue_sek"] for b in await _bolag(k)}
        assert fick == {"Rubrik AB": 1_234_000, "Enhet AB": 1_234_000, "Miljoner AB": 1_500_000,
                        "Kronor AB": 1_234_000, "Decimal AB": 1_234_500}
        # Kundens egen faktor på ett eget fält, och fel form på faktorn avvisas med besked.
        assert (await k.patch(f"{V1}/connections/eget", json={"mapping": {"bolag": {
            "omsattning": {"fran": "oms_msek", "faktor": 1_000_000}}}})).status_code == 200
        await _synka(k, [{"name": "Egen AB", "oms_msek": "2,25"}])
        assert next(b for b in await _bolag(k) if b["name"] == "Egen AB")["revenue_sek"] == 2_250_000
        for fel in (0, "tusen", True):
            svar = await k.patch(f"{V1}/connections/eget", json={"mapping": {"bolag": {
                "omsattning": {"fran": "oms", "faktor": fel}}}})
            assert svar.status_code == 422 and svar.json()["detail"]["code"] == "invalid_mapping", (fel, svar.text)


async def test_datum_ur_excel_och_ur_system_med_tidszon(buddy):
    """Ett löpnummer ur Excel är ett datum, inte 1970. Midnatt i Sverige skriven som UTC är rätt dag."""
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, [
            {"name": "Löpnummer AB", "customer_since": 45322, "contract_end": "46022"},
            {"name": "Löpnummer med decimal AB", "customer_since": 45322.0, "contract_end": "46022,0"},
            {"name": "UTC AB", "customer_since": "2023-12-31T23:00:00Z", "contract_end": "2026-06-30T22:00:00.000Z"},
            {"name": "Epok AB", "customer_since": 1706659200000, "contract_end": 1782856800},
        ])
        assert not [r for r in ut["items"] if r.get("field_errors")]
        fick = {b["name"]: (b["customer_since"], b["contract_end"]) for b in await _bolag(k)}
        assert fick == {
            "Löpnummer AB": ("2024-01-31", "2025-12-31"),
            "Löpnummer med decimal AB": ("2024-01-31", "2025-12-31"),
            "UTC AB": ("2024-01-01", "2026-07-01"),
            "Epok AB": ("2024-01-31", "2026-07-01"),
        }


def _gemensamma_datum() -> dict:
    """Fallen som webbens listimport och API:t ska läsa lika (lib/leads/fixtures/kunddata/datum.json).
    Webbens test (lib/leads/importkunddata.test.ts) läser samma fil."""
    from .kunddata_fixturer import MAPP

    return json.loads((MAPP / "datum.json").read_text(encoding="utf-8"))


def _datum_eller_inget(text, **kw):
    from app.crm import falt

    try:
        return falt.datum(text, **kw)
    except falt.FaltFel:
        return None


def test_datum_lases_som_webbens_listimport_laser_dem():
    """Samma fil ska ge samma datum under Leads, Listor och genom API:t. Före 2026-11-30 läste
    API:t varken månadens namn, en månad utan dag, tvåsiffriga år eller amerikansk ordning."""
    fall = _gemensamma_datum()
    assert len(fall["lika"]) > 45
    fel = [(text, _datum_eller_inget(text), vantat) for text, vantat in fall["lika"] if _datum_eller_inget(text) != vantat]
    assert not fel, fel
    fel = [(text, _datum_eller_inget(text, ordning="md"), vantat) for text, vantat in fall["manadforst"]
           if _datum_eller_inget(text, ordning="md") != vantat]
    assert not fel, fel
    # De kända skillnaderna står i filen med skäl. Ändras en av dem ska filen ändras med den.
    for olik in fall["olika"]:
        assert _datum_eller_inget(olik["text"]) == olik["api"], olik
        assert olik["webben"] != olik["api"] and len(olik["skal"]) > 40, olik


def test_platshallarna_ar_webbens_utom_krysset():
    """Det webbens listimport räknar som en tom cell räknar API:t också som tom, så att samma fil
    ger samma utfall. Undantaget är `x`: i en ja/nej-kolumn är det ett kryss, och betyder ja."""
    import re
    from pathlib import Path

    from app.crm import adaptrar

    kalla = (Path(__file__).resolve().parents[3] / "lib" / "leads" / "importvarden.ts").read_text(encoding="utf-8")
    monster = re.search(r"export const TOMT =\s*/\^\((.+)\)\$/i;", kalla)
    assert monster, "TOMT hittades inte i importvarden.ts"
    webbens = re.compile(f"^({monster.group(1)})$", re.I)
    for ord_ in ["-", "--", "–", "—", "?", "??", "n/a", "na", "null", "none", "nil", "nan", "undefined", "saknas", "ingen",
                 "inget", "okänd", "okant", "unknown", "ej angivet", "ej angiven", "(tom)", "(blank)", "#n/a", "#saknas!",
                 "#värdefel!", "#value!", "#ref!", "#referens!", "#namn?", "#name?", "#div/0!", "#division/0!"]:
        assert webbens.match(ord_), f"webben räknar inte {ord_!r} som tomt"
        assert adaptrar._tomt(ord_) and adaptrar._tomt(ord_.upper()) and adaptrar._tomt(f"  {ord_} "), ord_
    assert webbens.match("x") and not adaptrar._tomt("x")
    # Ett kryss i en ja/nej-kolumn betyder ja, och ett streck betyder inget.
    regler = adaptrar.gallande_mappning("generisk", None)
    assert adaptrar.mappa({"name": "Kryss AB", "kontakta_inte": "x"}, "bolag", regler).falt["kontakta_inte"] is True
    assert "kontakta_inte" not in adaptrar.mappa({"name": "Streck AB", "kontakta_inte": "-"}, "bolag", regler).falt
    for namn in ("Nan AB", "Null & Intet AB", "X", "Saknas Ej AB"):
        assert not adaptrar._tomt(namn), namn


async def test_amerikansk_datumordning_avgors_av_hela_satsen(buddy):
    """`4/5/2027` är den 4 maj i en svensk fil och den 5 april i en amerikansk. Kolumnen avgör:
    står månaden först någonstans i satsen (`3/25/2027`) läses alla datum i fältet så."""
    amerikansk = [{"name": "A AB", "contract_end": "4/5/2027", "customer_since": "1/2/2020"},
                  {"name": "B AB", "contract_end": "3/25/2027", "customer_since": "13/2/2020"},
                  {"name": "C AB", "contract_end": "12/1/2026", "customer_since": "2020-03-04"}]
    svensk = [{"name": "D AB", "contract_end": "4/5/2027"}, {"name": "E AB", "contract_end": "25/3/2027"},
              {"name": "F AB", "contract_end": "5/6/2027"}]
    async with buddy.klient() as k:
        await _anslutning(k)
        for sats in (amerikansk, svensk):
            ut = await _synka(k, sats)
            assert not [r for r in ut["items"] if r.get("field_errors")], ut["items"]
        fick = {b["name"]: (b["contract_end"], b["customer_since"]) for b in await _bolag(k)}
        assert fick == {
            # Avtalsslutet är månad först, kund sedan är dag först: varje fält avgörs för sig.
            "A AB": ("2027-04-05", "2020-02-01"), "B AB": ("2027-03-25", "2020-02-13"), "C AB": ("2026-12-01", "2020-03-04"),
            "D AB": ("2027-05-04", None), "E AB": ("2027-03-25", None), "F AB": ("2027-06-05", None),
        }
        # Förhandsvisningen läser som synken.
        prov = await k.post(f"{V1}/connections/eget/preview", json={"object": "company", "items": amerikansk})
        assert [p["interpreted"]["avtalsslut"] for p in prov.json()["items"]] == ["2027-04-05", "2027-03-25", "2026-12-01"]


# -- Efter den oberoende granskningen 2026-11-30 --------------------------------


async def test_en_webbadress_med_hakparentes_faller_inte_satsen(buddy):
    """`http://[bolaget.se` läser urlparse som en trasig IPv6-adress och kastar ValueError. Det
    gick rakt genom mappa, och hela satsen föll med ett serverfel för ett enda värde."""
    rader = "Namn;Hemsida;Telefon\r\nHake AB;http://[hake.example.se;08-465 004 01\r\nBra AB;www.bra.example.se;08-465 004 02\r\n"
    async with buddy.klient() as k:
        await _anslutning(k)
        svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=rader.encode("utf-8"),
                            headers={"content-type": "text/csv"})
        assert svar.status_code == 200, svar.text[:200]
        ut = svar.json()
        assert [r["status"] for r in ut["items"]] == ["created", "created"]
        assert ut["items"][0]["field_errors"] == [{"falt": "webbplats", "kod": "webbplats_ogiltig", "varde": "http://[hake.example.se"}]
        fick = {b["name"]: (b["domain"], b["phone"]) for b in await _bolag(k)}
        assert fick == {"Hake AB": (None, "+46846500401"), "Bra AB": ("bra.example.se", "+46846500402")}
        for skrap in ("www.x.example.se]", "[1]", "http://[::1", "//[", "http://[fe80::1%25eth0]/x y"):
            ett = await _synka(k, [{"name": f"Skräp {skrap} AB", "website": skrap}])
            assert ett["items"][0]["status"] == "created", (skrap, ett["items"])


def test_mappa_kastar_aldrig_vad_tolkarna_an_gor(monkeypatch):
    """Löftet i mappa: ett värde får aldrig fälla hela satsen. En tolk som ändå kastar något
    oväntat ger ett fältfel på sitt fält, och resten av raden tolkas."""
    from app.crm import adaptrar, falt

    regler = adaptrar.gallande_mappning("generisk", None)

    def trasig(*_a, **_k):
        raise RuntimeError("en tolk som går sönder")

    for tolk in ("telefon", "webbplats", "orgnr", "epost", "postnr", "datum", "belopp", "heltal", "sni", "momsnr", "bolagsform"):
        with monkeypatch.context() as mp:
            mp.setattr(falt, tolk, trasig)
            m = adaptrar.mappa({"name": "Tålig AB", "phone": "08-465 004 01", "website": "www.talig.example.se",
                                "org_number": "569900-0005", "email": "info@talig.example.se", "postal_code": "111 22",
                                "customer_since": "2020-01-01", "revenue": "100", "employees": "5", "sni": "62010",
                                "vat": "SE569900000501", "legal_form": "AB", "city": "Umeå"}, "bolag", regler)
        assert m.falt["namn"] == "Tålig AB" and m.falt["postort"] == "Umeå", tolk
        # heltal tolkar både antalet anställda och omsättningen: två fält, samma kod.
        assert m.fel and {f["kod"] for f in m.fel} == {"varde_ogiltigt"}, (tolk, m.fel)
        assert not [f for f in m.fel if "varde" in f], "ett oväntat fel bär aldrig värdet"


def test_sni_koder_med_nollor_efter_punkten_ar_hela_koden():
    """SCB skriver koden `36.000`. Nollorna är kodens siffror, inte decimaler: en första version
    av flyttalsrättningen kortade `36.000` till `36`, en annan nivå i SNI."""
    from app.crm import falt

    for skrivet, kod in [("36.000", "36000"), ("75.000", "75000"), ("47.00", "4700"), ("62.010", "62010"), ("62010", "62010"),
                         ("62 010", "62010"), ("62010.0", "62010"), ("62010,0", "62010"), (62010.0, "62010"), (62010, "62010"),
                         ("36", "36"), ("62.010, 43.210", "62010,43210")]:
        assert falt.sni(skrivet) == kod, skrivet


def test_snedstrecket_efter_riktnumret_delar_inte_numret():
    from app.crm import falt

    assert falt.telefon("08/465 004 01") == "+46846500401"
    assert falt.telefon("08-465 004 01/070-174 06 05") == "+46846500401"
    assert falt.telefon("08-465 004 01 / 0771-123 456") == "+46846500401"
    assert falt.telefon("070-174 06 05 eller 08-465 004 01") == "+46701740605"
    assert falt.telefon("08-465 004 01 ext. 12") == "+46846500401"


def test_en_rubrik_som_ar_en_fraga_ar_aldrig_ett_namn():
    """`Kund?` och `Företag?` är ja/nej-kolumner. Den lösa rubrikjämförelsen läste dem som
    bolagsnamn, så att bolaget hette "Ja". Nu räknas de upp som oanvända i stället."""
    from app.crm import adaptrar

    regler = adaptrar.gallande_mappning("generisk", None)
    for rubrik in ("Kund?", "Företag?", "Namn?", "E-post?", "Telefon ?"):
        m = adaptrar.mappa({rubrik: "Ja", "Ort": "Umeå"}, "bolag", regler)
        assert "namn" not in m.falt and "epost" not in m.falt and "telefon" not in m.falt, (rubrik, m.falt)
        assert m.oanvanda == [rubrik], (rubrik, m.oanvanda)
    # Utan frågetecknet är det rubriken det ser ut som.
    assert adaptrar.mappa({"Kund": "Kalle AB"}, "bolag", regler).falt["namn"] == "Kalle AB"
    assert adaptrar.mappa({"Företagsnamn:": "Kalle AB"}, "bolag", regler).falt["namn"] == "Kalle AB"


async def test_forhandsvisningen_sager_det_synken_gor(buddy):
    """Två rader för samma bolag: synken skapar ett och uppdaterar det med den andra raden.
    Förhandsvisningen sa "skapad" om båda, eftersom den aldrig mindes raden som skulle skapas."""
    a = kd.orgnr(1)
    sats = [{"id": "1", "name": "Bara Namn HB"}, {"id": "2", "name": "bara  namn hb", "phone": "08-465 004 01"},
            {"id": "3", "name": "Webb AB", "website": "webb.example.se"},
            {"id": "4", "name": "Webb Sverige", "website": "www.webb.example.se", "city": "Umeå"},
            {"id": "5", "name": "Nummer AB", "org_number": a}, {"id": "6", "name": "Nummer AB", "org_number": f"SE{a}01"},
            {"id": "7", "name": "Ensam AB"}]
    async with buddy.klient() as k:
        await _anslutning(k)
        prov = await k.post(f"{V1}/connections/eget/preview", json={"object": "company", "items": sats})
        assert prov.status_code == 200, prov.text
        forhand = [p["status"] for p in prov.json()["items"]]
        assert await _bolag(k) == [], "förhandsvisningen skriver ingenting"
        riktig = [p["status"] for p in (await _synka(k, sats))["items"]]
        assert forhand == riktig == ["created", "updated", "created", "updated", "created", "unchanged", "created"], (forhand, riktig)
        assert len(await _bolag(k)) == 4
        # Och när bolagen finns: förhandsvisningen av samma sats säger att inget ändras.
        igen = await k.post(f"{V1}/connections/eget/preview", json={"object": "company", "items": sats})
        assert {p["status"] for p in igen.json()["items"]} <= {"unchanged", "updated"}
        assert [p["status"] for p in (await _synka(k, sats))["items"]] == [p["status"] for p in igen.json()["items"]]


def test_ett_tal_i_ett_datumfalt():
    """Löpnummer i samma intervall som webben (20 000 till 80 000), ÅÅÅÅMMDD som tal, epoktid.
    Stockholms postnummer (10 000 till 19 999) lästes förut som datum på 1930-talet."""
    from app.crm import falt

    assert falt.datum(45322) == falt.datum("45322") == falt.datum("45322.0") == "2024-01-31"
    assert falt.datum(20240131) == falt.datum("20240131") == "2024-01-31"
    assert falt.datum(1706659200) == falt.datum("1706659200") == falt.datum(1706659200000) == "2024-01-31"
    for inget in (11122, "11122", 15000, 19999, 80001, 99999, 20241341, 5, 0, -1, 12345678):
        with pytest.raises(falt.FaltFel):
            falt.datum(inget)
    with pytest.raises(falt.FaltFel):
        falt.datum("2024-W05-3")            # veckodatum läser webben inte, och då inte API:t heller


def test_webbimportens_filer_ar_korpusens_filer():
    """Filerna webbens test läser (lib/leads/fixtures/kunddata) är de korpusen ger i dag. Ändras
    korpusen utan att filerna skrivs om mäter de två sviterna inte längre samma sak."""
    from . import kunddata_fixturer as fx

    for namn, innehall in fx.filer().items():
        fil = fx.MAPP / namn
        assert fil.exists() and fil.read_bytes() == innehall, (
            f"{namn} är inaktuell. Kör: python -m tests.crm.kunddata_fixturer (från snajp-support/)")
    assert {f.name for f in fx.MAPP.iterdir()} == set(fx.filer()) | {"datum.json"}


# -- Dubbletter ----------------------------------------------------------------


async def test_samma_register_tva_ganger_och_ur_tva_system_ger_inga_dubbletter(buddy):
    sann = kd.sanning(60)
    excel, eget = kd.FORMER[5], kd.FORMER[1]
    assert (excel.namn, eget.namn) == ("csv_excel_utf8_bom", "json_camelcase")
    async with buddy.klient() as k:
        forsta = await kd.mat(k, excel, sann)
        assert forsta.svar["counts"]["created"] == 60
        # Samma fil igen: ingenting ändras.
        igen = await kd.mat(k, excel, sann)
        assert igen.svar["counts"] == {"total": 60, "created": 0, "updated": 0, "unchanged": 60, "skipped": 0,
                                       "conflicts": 0, "removed": 0}
        # Samma bolag ur ett annat system, med andra id:n och andra skrivsätt: matchas på organisationsnumret.
        annat = await kd.mat(k, eget, [{**s, "external_id": f"X-{s['i']}"} for s in sann])
        assert annat.svar["counts"]["created"] == 0 and annat.svar["counts"]["conflicts"] == 0, annat.svar["counts"]
        assert annat.tyst == 0 and annat.ratt == 60 * len(kd.BOLAGSFALT)
        bolag = await _bolag(k)
        assert len(bolag) == 60
        assert all(len(b["external_ids"]) == 2 for b in bolag), "bolaget bär båda systemens id"


async def test_dubbletter_i_samma_fil(buddy):
    """Två rader för samma bolag blir en post, hur numret än är skrivet. Två bolag som heter lika
    men har olika nummer är två bolag."""
    a, b = kd.orgnr(1), kd.orgnr(2)
    poster = [
        {"id": "1", "name": "Dubbel AB", "org_number": f"{a[:6]}-{a[6:]}", "phone": "08-123 45 67"},
        {"id": "2", "name": "DUBBEL AKTIEBOLAG", "org_number": float(a), "city": "Umeå"},
        {"id": "3", "name": "Dubbel AB (faktura)", "org_number": f"SE{a}01"},
        {"id": "4", "name": "Namne AB", "org_number": b},
        {"id": "5", "name": "Namne AB", "org_number": f"16{kd.orgnr(3)}"},
        # Utan nummer: samma domän eller samma namn är samma bolag.
        {"id": "6", "name": "Utan Nummer AB", "website": "www.utannummer.se"},
        {"id": "7", "name": "Utan Nummer Sverige", "website": "https://utannummer.se/kontakt"},
        {"id": "8", "name": "Bara Namn HB"},
        {"id": "9", "name": "bara  namn hb", "email": "info@baranamn.se"},
    ]
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, poster)
        assert ut["counts"]["conflicts"] == 0 and ut["counts"]["skipped"] == 0, ut["counts"]
        id_ = [r["id"] for r in ut["items"]]
        assert id_[0] == id_[1] == id_[2], "samma nummer i tre skrivsätt"
        assert id_[3] != id_[4], "samma namn, olika nummer"
        assert id_[5] == id_[6] and id_[7] == id_[8]
        bolag = {b["id"]: kd._platt(b) for b in await _bolag(k)}
        assert len(bolag) == 5
        # Raderna har slagits ihop: det senare fyller på, inget av det tidigare försvinner.
        dubbel = bolag[id_[0]]
        assert dubbel["phone"] == "+4681234567" and dubbel["address.city"] == "Umeå"
        assert bolag[id_[7]]["email"] == "info@baranamn.se"


# -- Stora mängder -------------------------------------------------------------


async def test_fem_tusen_bolag_i_satser_om_fem_hundra(buddy):
    """En hel kundstock genom en körning, som svensk Excel skriver den, och sedan en gång till."""
    sann = kd.sanning(5000)
    rubriker = kd.R_SV_EXCEL
    start = time.perf_counter()
    async with buddy.klient() as k:
        await _anslutning(k)
        for varv in ("forsta", "andra"):
            korning = (await k.post(f"{V1}/sync/runs", json={"connection": "eget", "mode": "full"})).json()
            summa = {"created": 0, "unchanged": 0, "updated": 0, "skipped": 0, "conflicts": 0}
            for i in range(0, len(sann), 500):
                kropp = kd._latin(kd._csv([kd._post(s, rubriker, "text", False) for s in sann[i:i + 500]], ";"))
                svar = await k.post(f"{V1}/sync/runs/{korning['id']}/companies", content=kropp.encode("cp1252"),
                                    headers={"content-type": "text/csv"})
                assert svar.status_code == 200, svar.text[:300]
                ut = svar.json()
                assert not [r for r in ut["items"] if r.get("field_errors")], [r for r in ut["items"] if r.get("field_errors")][:3]
                assert ut["unmapped_fields"] == []
                for nyckel in summa:
                    summa[nyckel] += ut["counts"][nyckel]
            klar = (await k.post(f"{V1}/sync/runs/{korning['id']}/complete")).json()
            assert klar["status"] == "completed" and klar["counts"]["total"] == 5000 and klar["errors"] == []
            assert summa == ({"created": 5000, "unchanged": 0, "updated": 0, "skipped": 0, "conflicts": 0}
                             if varv == "forsta" else
                             {"created": 0, "unchanged": 5000, "updated": 0, "skipped": 0, "conflicts": 0}), (varv, summa)
        bolag = {b["org_number"]: kd._platt(b) for b in await _bolag(k)}
        assert len(bolag) == 5000
        fel = [(s["i"], f, bolag[s["org_number"]][f], s[f]) for s in sann for f in kd.BOLAGSFALT
               if bolag[s["org_number"]][f] != s[f]]
        assert not fel, fel[:5]
    # Inget tak på tiden i ett test som körs på olika maskiner, men ett golv mot en kvadratisk väg in.
    assert time.perf_counter() - start < 240


async def test_granserna_sager_vad_som_ska_goras(buddy):
    sann = kd.sanning(501)
    async with buddy.klient() as k:
        await _anslutning(k)
        csv_ = kd._csv([kd._post(s, kd.R_SV_EXCEL, "text", False) for s in sann], ";").encode("utf-8")
        for kropp, typ in ((csv_, "text/csv"), (json.dumps([{"name": s["name"]} for s in sann]).encode(), "application/json")):
            svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=kropp,
                                headers={"content-type": typ})
            assert svar.status_code == 422 and svar.json()["detail"]["code"] == "too_many_items", svar.text[:200]
            assert "500" in svar.json()["detail"]["meddelande"]
        stor = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=b"x" * (8 * 1024 * 1024 + 1),
                            headers={"content-type": "text/csv"})
        assert stor.status_code == 413 and stor.json()["detail"]["code"] == "body_too_large"
        assert await _bolag(k) == [], "en avvisad sats skriver ingenting"


# -- Filer som inte är vad de säger --------------------------------------------


def _xlsx() -> bytes:
    """En riktig, minimal .xlsx: ett zip-arkiv med ett blad."""
    import zipfile

    ut = io.BytesIO()
    with zipfile.ZipFile(ut, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData/></worksheet>")
    return ut.getvalue()


async def test_trasiga_och_felmarkta_kroppar_ger_ett_besked_aldrig_ett_serverfel(buddy):
    xlsx = _xlsx()
    fall = [
        # (kropp, innehållstyp, status, kod)
        (xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 415, "unsupported_format"),
        (xlsx, "text/csv", 415, "unsupported_format"),                # filen döptes om till .csv
        (xlsx, "application/json", 415, "unsupported_format"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64, "application/vnd.ms-excel", 415, "unsupported_format"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64, "text/csv", 415, "unsupported_format"),
        (b"Namn;Org.nr\r\nBolag AB;556036-0793\r\n", "application/json", 422, "invalid_json"),   # CSV med fel typ
        (b"", "text/csv", 422, "empty_batch"),
        (b"F\xf6retagsnamn;Telefon\r\n", "text/csv", 422, "empty_batch"),                     # bara rubrikraden
        (b"\r\n\r\n;;;\r\n", "text/csv", 422, "empty_batch"),
        (b'{"items": "inte en lista"}', "application/json", 422, "invalid_body"),
        (b'{"connection": "eget"}', "application/json", 422, "invalid_body"),
    ]
    async with buddy.klient() as k:
        await _anslutning(k)
        for kropp, typ, status, kod in fall:
            svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=kropp,
                                headers={"content-type": typ})
            assert (svar.status_code, svar.json()["detail"]["code"]) == (status, kod), (kropp[:30], typ, svar.text[:200])
            detalj = svar.json()["detail"]
            assert detalj["message"] and detalj["meddelande"] and detalj["message"] != detalj["meddelande"]
        assert "CSV" in (await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=xlsx,
                                      headers={"content-type": "text/csv"})).json()["detail"]["meddelande"]
        # Windows med Excel installerat skickar en vanlig CSV-fil som application/vnd.ms-excel:
        # det är filens innehåll som avgör, inte innehållstypen.
        for nr, typ in enumerate(("application/vnd.ms-excel", "text/tab-separated-values", "application/csv",
                                  "text/plain; charset=windows-1252")):
            skilje = "\t" if "tab" in typ else ";"
            fil = f"Företagsnamn{skilje}Telefon\r\nÖrebro Bygg {nr} AB{skilje}019-12 34 56\r\n".encode("cp1252")
            svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=fil,
                                headers={"content-type": typ})
            assert svar.status_code == 200 and svar.json()["counts"]["created"] == 1, (typ, svar.text[:200])
        orebro = [b for b in await _bolag(k) if b["name"].startswith("Örebro Bygg ")]
        assert len(orebro) == 4 and all(b["phone"] == "+4619123456" for b in orebro)
        # Slumpmässiga byte, ett ostängt citat, en rad med fler celler än rubriker, poster som inte är objekt:
        # aldrig ett 500, och det som går att läsa går in.
        skrap = [
            (bytes(range(256)) * 4, "text/csv"),
            ('Namn;Telefon\r\n"Ostängt AB;08-123 45 67\r\nNästa AB;08-765 43 21\r\n'.encode(), "text/csv"),
            ("Namn;Telefon\r\nFör Många AB;08-123 45 67;extra;celler;här\r\nFör Få AB\r\n".encode(), "text/csv"),
            (json.dumps({"connection": "eget", "items": ["text", 5, None, ["lista"], {"name": "Objekt AB"}]}).encode(),
             "application/json"),
        ]
        for kropp, typ in skrap:
            svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=kropp,
                                headers={"content-type": typ})
            assert svar.status_code in (200, 422), (kropp[:40], svar.status_code, svar.text[:200])
        namn = {b["name"] for b in await _bolag(k)}
        assert {"För Många AB", "För Få AB", "Objekt AB"} <= namn, namn
        assert not [n for n in namn if "\x00" in n], "inget NUL i det som sparats ur skräpet"
        sist = await _synka(k, ["text", {"name": "Efter AB"}])
        assert [r["status"] for r in sist["items"]] == ["skipped", "created"]
        assert sist["items"][0]["field_errors"] == [{"falt": "*", "kod": "post_inte_objekt"}]


async def test_dubbla_rubriker_och_rubriker_med_skrap(buddy):
    """Två kolumner med samma rubrik: den som har ett värde gäller. Rubriker med blanksteg,
    radbrytning och kolon träffar ändå."""
    rader = ("  Företagsnamn ;Telefon;Telefon;E-post:;\"Org.\nnr\";ORT \r\n"
             "Första AB;;08-111 22 33;info@forsta.se;" + kd.orgnr(1) + ";Åre\r\n"
             "Andra AB;08-444 55 66;08-999 99 99;info@andra.se;" + kd.orgnr(2) + ";Umeå\r\n")
    async with buddy.klient() as k:
        await _anslutning(k)
        svar = await k.post(f"{V1}/sync/companies", params={"connection": "eget"}, content=rader.encode("utf-16"),
                            headers={"content-type": "text/csv"})
        assert svar.status_code == 200, svar.text
        assert svar.json()["unmapped_fields"] == [] and svar.json()["counts"]["created"] == 2
        fick = {b["name"]: kd._platt(b) for b in await _bolag(k)}
        assert fick["Första AB"]["phone"] == "+468111223" + "3" and fick["Andra AB"]["phone"] == "+4684445566"
        assert fick["Första AB"]["email"] == "info@forsta.se" and fick["Första AB"]["address.city"] == "Åre"
        assert fick["Andra AB"]["org_number"] == f"{kd.orgnr(2)[:6]}-{kd.orgnr(2)[6:]}"


# -- Personer ------------------------------------------------------------------

P_SV = {"external_id": "Kontakt-ID", "first_name": "Förnamn", "last_name": "Efternamn", "title": "Titel",
        "email": "E-postadress", "phone": "Telefon", "mobile": "Mobilnr", "company": "Org.nr"}
P_CAMEL = {"external_id": "id", "first_name": "firstName", "last_name": "lastName", "title": "jobTitle",
           "email": "email", "phone": "phoneNumber", "mobile": "mobilePhone", "company": "companyId"}


def _personpost(p: dict, rubriker: dict[str, str], *, lank: str, namn: str = "delat") -> dict:
    i = p["i"]
    ut = {
        rubriker["external_id"]: p["external_id"], rubriker["title"]: p["title"],
        rubriker["email"]: kd.f_epost(p["email"], i if i % 7 != 6 else 0),
        rubriker["phone"]: kd.f_telefon(p["nsn"], i), rubriker["mobile"]: kd.f_telefon(p["mobil_nsn"], i + 3),
        rubriker["company"]: (kd.f_orgnr({"org_number": p["company_org_number"]}, i) if lank == "orgnr"
                              else p["company_external_id"]),
    }
    if namn == "delat":
        ut[rubriker["first_name"]], ut[rubriker["last_name"]] = p["first_name"], p["last_name"]
    elif namn == "ett":
        ut["Kontaktperson"] = f"{p['first_name']} {p['last_name']}"
    else:
        ut["Kontaktperson"] = f"{p['last_name']}, {p['first_name']}"
    return ut


@pytest.mark.parametrize("form", ["csv_svensk_orgnr", "json_camel_kundnummer", "csv_ett_namnfalt", "csv_efternamn_forst"])
async def test_personer_gar_in_och_hamnar_pa_ratt_bolag(buddy, form):
    sann = kd.sanning(80)
    folk = kd.personer(sann)
    async with buddy.klient() as k:
        m = await kd.mat(k, kd.FORMER[1], sann, anslutning="eget")       # bolagen först, ur samma system
        assert m.tyst == 0
        bolag = {b["org_number"]: b["id"] for b in await _bolag(k)}
        if form == "json_camel_kundnummer":
            svar = await k.post(f"{V1}/sync/people", json={"connection": "eget", "items": [
                _personpost(p, P_CAMEL, lank="id") for p in folk]})
        else:
            namn = {"csv_svensk_orgnr": "delat", "csv_ett_namnfalt": "ett", "csv_efternamn_forst": "efternamn"}[form]
            poster = [_personpost(p, P_SV, lank="orgnr", namn=namn) for p in folk]
            kropp = kd._latin(kd._csv(poster, ";"))
            svar = await k.post(f"{V1}/sync/people", params={"connection": "eget"}, content=kropp.encode("cp1252"),
                                headers={"content-type": "text/csv"})
        assert svar.status_code == 200, svar.text[:300]
        ut = svar.json()
        assert ut["counts"]["created"] == len(folk) and ut["unmapped_fields"] == [], (ut["counts"], ut["unmapped_fields"])
        assert not [r for r in ut["items"] if r.get("field_errors")], [r for r in ut["items"] if r.get("field_errors")][:3]
        sparade = {p["email"]: p for p in await kd.alla(k, f"{V1}/people")}
        assert len(sparade) == len(folk)
        for p in folk:
            fick = sparade[p["email"]]
            for f in ("first_name", "last_name", "title", "phone", "mobile"):
                assert fick[f] == p[f], (form, p["i"], f, fick[f], p[f])
            assert fick["company_id"] == bolag[p["company_org_number"]], (form, p["i"])


async def test_namnfaltets_former(buddy):
    """Ett enda namnfält skrivs på många sätt. Efternamnet först känns igen på att det står
    ett enda ord (eller ett efternamn med von, af, de) före kommat. Annars är det efter kommat titeln."""
    fall = [
        ("Anna Berg", ("Anna", "Berg", None)),
        ("Berg, Anna", ("Anna", "Berg", None)),
        ("von Essen, Carl Gustaf", ("Carl Gustaf", "von Essen", None)),
        ("De la Gardie, Magnus", ("Magnus", "De la Gardie", None)),
        ("Anna Berg, VD", ("Anna", "Berg", "VD")),
        ("Karl-Johan af Ugglas, Inköpschef", ("Karl-Johan", "af Ugglas", "Inköpschef")),
        ("Madonna", ("Madonna", None, None)),
        ("  Örjan   Åström  ", ("Örjan", "Åström", None)),
        ("Berg,", ("Berg", None, None)),
    ]
    async with buddy.klient() as k:
        await _anslutning(k)
        ut = await _synka(k, [{"Kontaktperson": namn, "E-post": f"person{nr}@exempel.se"} for nr, (namn, _) in enumerate(fall)],
                          objekt="people")
        assert ut["counts"]["created"] == len(fall) and ut["unmapped_fields"] == []
        sparade = {p["email"]: p for p in await kd.alla(k, f"{V1}/people")}
        for nr, (namn, (fornamn, efternamn, titel)) in enumerate(fall):
            p = sparade[f"person{nr}@exempel.se"]
            assert (p["first_name"], p["last_name"], p["title"]) == (fornamn, efternamn, titel), (namn, p["first_name"], p["last_name"], p["title"])
        # En titel i källans eget fält går före den i namnet.
        egen = await _synka(k, [{"Kontaktperson": "Li Nyström, konsult", "Titel": "VD", "E-post": "li@exempel.se"}], objekt="people")
        assert egen["counts"]["created"] == 1
        li = next(p for p in await kd.alla(k, f"{V1}/people") if p["email"] == "li@exempel.se")
        assert (li["first_name"], li["last_name"], li["title"]) == ("Li", "Nyström", "VD")


# -- En post i taget, med den dokumenterade formen -----------------------------


async def test_post_companies_tar_samma_skrivsatt_som_synken(buddy):
    """`POST /companies` går genom samma tolkar: samma värde ger samma sparade värde, och ett
    värde som inte går att tolka avvisar hela posten med fältets kod (ingen halv post)."""
    sann = kd.sanning(40)
    async with buddy.klient() as k:
        for s in sann:
            v = kd.varden(s, "text")
            kropp = {
                "name": v["name"], "org_number": v["org_number"], "vat_number": v["vat_number"],
                "legal_form": v["legal_form"], "sni_code": v["sni_code"], "website": v["domain"], "email": v["email"],
                "phone": v["phone"], "relation": s["relation"], "owner": v["owner"],
                "address": {"street": v["address.street"], "postal_code": v["address.postal_code"],
                            "city": v["address.city"], "country": v["address.country"] or None},
            }
            svar = await k.post(f"{V1}/companies", json=kropp)
            assert svar.status_code == 201, (s["i"], svar.text)
            fick = kd._platt(svar.json())
            for f in ("name", "org_number", "vat_number", "legal_form", "sni_code", "domain", "email", "phone",
                      "address.street", "address.postal_code", "address.city", "address.country", "relation", "owner"):
                assert fick[f] == s[f], (s["i"], f, kropp, fick[f], s[f])
        assert len(await _bolag(k)) == 40
        for faltnamn, varde, kod in [("org_number", "556036-0794", "orgnr_kontrollsiffra"), ("phone", "växeln", "telefon_ogiltig"),
                                     ("email", "se hemsidan", "epost_ogiltig")]:
            svar = await k.post(f"{V1}/companies", json={"name": "Fel AB", faltnamn: varde})
            assert svar.status_code == 422 and svar.json()["detail"]["code"] == "invalid_fields", svar.text
            assert kod in svar.text
        assert len(await _bolag(k)) == 40


def test_csv_lasaren_ensam():
    """Avgränsare, radslut och citat, utan API:t omkring."""
    from app.crm import adaptrar

    for skilje in (";", ",", "\t"):
        for radslut in ("\n", "\r\n", "\r"):
            ut = io.StringIO()
            skrivare = csv.writer(ut, delimiter=skilje, lineterminator=radslut)
            skrivare.writerows([["Namn", "Adress", "Notering"], ["A, B; C\tD AB", "Gatan 1\nBox 2", 'Säger "hej"'],
                                ["", "", ""], ["Sist AB", "", ""]])
            poster = adaptrar.tolka_csv(ut.getvalue())
            assert poster == [{"namn": "A, B; C\tD AB", "adress": "Gatan 1\nBox 2", "notering": 'Säger "hej"'},
                              {"namn": "Sist AB", "adress": "", "notering": ""}], (skilje, radslut, poster)
    text = "Företag;Ort\r\nÅkes Bygg AB;Örebro\r\n"
    for kodning in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "cp1252", "mac_roman", "cp850", "cp437"):
        assert adaptrar.tolka_csv(adaptrar.avkoda(text.encode(kodning))) == [{"företag": "Åkes Bygg AB", "ort": "Örebro"}], kodning
    # En fil som är UTF-8 läses som UTF-8, vad avsändaren än påstår: annars blev å till "Ã¥".
    for pastadd in ("iso-8859-1", "windows-1252", "cp850", "finns-inte", "zip", "rot13", "idna", "utf-16"):
        assert adaptrar.avkoda("Åre".encode("utf-8"), pastadd) == "Åre", pastadd
    # Är filen inte UTF-8 gäller avsändarens kodning när filen går att läsa i den, annars byten.
    assert adaptrar.avkoda("Åre".encode("iso-8859-15"), "iso-8859-15") == "Åre"
    assert adaptrar.avkoda("Åre æ".encode("cp865"), "cp865") == "Åre æ"       # norsk och dansk DOS
    assert adaptrar.avkoda("Åre".encode("cp1252"), "utf-8") == "Åre"
    assert adaptrar.avkoda("Åre".encode("cp1252"), "zip") == "Åre"
    # Windows citattecken och tankstreck utan å, ä och ö är Windows-1252, inte DOS.
    assert adaptrar.avkoda("”Kalle“ – AB".encode("cp1252")) == "”Kalle“ – AB"
    assert adaptrar.avkoda("Åkes ” Bygg".encode("cp1252")) == "Åkes ” Bygg"
    assert adaptrar.avkoda(bytes(range(256))) and adaptrar.avkoda(b"") == ""
