"""Svarspaketet (den autonoma supportagenten, uppgift 3.4).

Planens två prov:

1. Inget värde ur inspelningen finns kvar i paketet.
2. Listor behåller sin längd, högst femtio rader.

Och det runt omkring: brytaren, att ett okänt fält blir ett tomt värde av rätt typ, att samma
id blir samma påhittade id i hela paketet (också i adresserna, så att en lista och en
detaljsida hänger ihop), att lägets koder står kvar så att sidan visar samma läge, att bara
appens anrop följer med och att bilderna, sidans text och konsolen aldrig gör det.

Det som står kvar är appens eget ordförråd, belagt i repot (`app/granskare/appens_ord.json`,
byggt av `scripts/ka_appens_ord.py`): en nyckel bara när den är ett av appens fältnamn, en
kod bara när den är en av appens koder för just det fältet, och en vägdel bara när den är en
del av appens vägar. Ett tal står kvar bara när det går att räkna fram ur paketets egen form.

Inspelningen är påhittad i fångsttjänstens form (granskare/src/fangst.js). Alla namn och
värden är påhittade, och de som provet letar efter är valda för att inte kunna uppstå av en
slump i det paketet hittar på.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.granskare import svarspaket as sp
from app.granskare.session import GranskareAv

VARD = "https://app.prov-vard.example"

ID_A = "3f2b8c1e-9d4a-4e6b-8a1f-2c3d4e5f6a7b"
ID_B = "7c6d5e4f-3a2b-4c1d-9e8f-0a1b2c3d4e5f"


def _pa(**extra) -> SimpleNamespace:
    return SimpleNamespace(**{"granskare_pa": True, **extra})


def _bolag(i: int, id_: str | int) -> dict:
    return {
        "id": id_,
        "name": f"Grönkvist Rörmokeri {i} AB",
        "org_number": f"55667788{i:02d}",
        "website": f"https://gronkvist{i}.se",
        "domain": f"gronkvist{i}.se",
        "email": f"lena.gronkvist{i}@gronkvist{i}.se",
        "phone": f"+46705551{i:03d}",
        "employees": 4737 + i,
        "revenue_sek": 4_812_345 + i,
        "relation": "customer",
        "registry_status": "active",
        "do_not_contact": i % 2 == 0,
        "contract_end": None,
        "customer_since": "2021-03-17",
        "updated_at": "2026-11-29T14:22:51.123456+00:00",
        "owner": "Lena Grönkvist",
        "notering": "Vill bli ringd efter lunch om fakturan",
        "address": {"street": f"Kvarnbäcksvägen {i}", "postal_code": "93231", "city": "Skelleftehamn",
                    "country": "SE"},
        "external_ids": [{"connection": "hubspot", "id": str(48113 + i)}],
        "taggar": ["stamkund", "Kvarnbäcken"],
    }


def _inspelning(antal: int = 3) -> dict:
    """En påhittad fångst: en lista, en detaljsida, ett fel, ett skript och en bild."""
    lista = [_bolag(i, ID_A if i == 0 else f"{i:08x}-0000-4000-8000-00000000abcd") for i in range(antal)]
    return {
        "adress": f"{VARD}/crm/bolag/{ID_A}?q=Gr%C3%B6nkvist&flik=alla",
        "bilder": {"bred": {"bredd": 1440, "hojd": 900, "kapad": False, "png": "aGVtbGln"},
                   "telefon": {"bredd": 390, "hojd": 844, "kapad": False, "png": "aGVtbGln"}},
        "text": "Grönkvist Rörmokeri 0 AB\nLena Grönkvist",
        "status": {"bred": 200, "telefon": 200},
        "konsolfel": [{"vy": "bred", "sort": "konsol", "text": "Lena Grönkvist saknas"}],
        "svar": [
            {"vy": "bred", "metod": "GET", "url": f"{VARD}/crm/bolag/{ID_A}", "typ": "document", "status": 200,
             "innehallstyp": "text/html"},
            {"vy": "bred", "metod": "GET", "url": f"{VARD}/_next/static/chunks/app.js", "typ": "script",
             "status": 200, "innehallstyp": "application/javascript"},
            {"vy": "bred", "metod": "GET",
             "url": f"{VARD}/api/snajp-support/crm/v1/companies?q=Gr%C3%B6nkvist&limit=50&relation=customer",
             "typ": "fetch", "status": 200, "innehallstyp": "application/json; charset=utf-8",
             "kropp": json.dumps({"data": lista, "next_cursor": None})},
            {"vy": "bred", "metod": "GET", "url": f"{VARD}/api/snajp-support/crm/v1/companies/{ID_A}",
             "typ": "fetch", "status": 200, "innehallstyp": "application/json",
             "kropp": json.dumps(lista[0])},
            {"vy": "bred", "metod": "GET", "url": f"{VARD}/api/snajp-support/crm/v1/companies/{ID_A}/history",
             "typ": "xhr", "status": 500, "innehallstyp": "application/json",
             "kropp": json.dumps({"detail": {"code": "company_not_found", "meddelande": "Grönkvist kunde inte läsas"}})},
            {"vy": "telefon", "metod": "GET", "url": f"{VARD}/api/snajp-support/crm/oversikt", "typ": "fetch",
             "status": 200, "innehallstyp": "application/json", "kropp_utelamnad": "storlek"},
            {"vy": "telefon", "metod": "GET", "url": f"{VARD}/api/snajp-support/crm/tillgang", "typ": "fetch",
             "status": 0, "fel": "natfel"},
            {"vy": "telefon", "metod": "GET", "url": f"{VARD}/api/snajp-support/kb/sida", "typ": "fetch",
             "status": 200, "innehallstyp": "text/plain", "kropp": "Grönkvist i klartext"},
            {"vy": "telefon", "metod": "GET", "url": f"{VARD}/bild.png", "typ": "image", "status": 200,
             "innehallstyp": "image/png", "vidare": "https://annan.example"},
        ],
        "nekade": [{"vy": "bred", "metod": "POST", "typ": "fetch", "ursprung": VARD, "skal": "skrivning"}],
    }


def _lov(varde, ut: list) -> list:
    """Alla löv i ett JSON-värde."""
    if isinstance(varde, dict):
        for v in varde.values():
            _lov(v, ut)
    elif isinstance(varde, list):
        for v in varde:
            _lov(v, ut)
    else:
        ut.append(varde)
    return ut


def _nycklar(varde, ut: set) -> set:
    """Alla nycklar i ett JSON-värde."""
    if isinstance(varde, dict):
        ut.update(varde)
        for v in varde.values():
            _nycklar(v, ut)
    elif isinstance(varde, list):
        for v in varde:
            _nycklar(v, ut)
    return ut


def _kropp(paket: dict, vag: str) -> object:
    post = next(p for p in paket["svar"] if p["url"].split("?")[0] == vag)
    return json.loads(post["kropp"])


# -- Brytaren ---------------------------------------------------------------------------


def test_av_som_standard_byggs_inget_paket():
    with pytest.raises(GranskareAv):
        sp.bygg_svarspaket(_inspelning(), settings=_pa(granskare_pa=False))


def test_en_fangst_som_foll_ger_inget_paket():
    assert sp.bygg_svarspaket({"fel": "tidsgrans"}, settings=_pa()) is None
    assert sp.bygg_svarspaket("inte en fångst", settings=_pa()) is None
    assert sp.bygg_svarspaket({"adress": "x", "svar": "inte en lista"}, settings=_pa()) is None


# -- Planens prov 1: inget värde ur inspelningen finns kvar -------------------------------


def test_inget_varde_ur_inspelningen_finns_kvar():
    inspelning = _inspelning()
    paket = sp.bygg_svarspaket(inspelning, settings=_pa())
    text = json.dumps(paket, ensure_ascii=False)
    kroppar = [json.loads(p["kropp"]) for p in inspelning["svar"]
               if "kropp" in p and p["innehallstyp"].startswith("application/json")]
    inspelade = _lov(kroppar, [])
    # Lägets koder och sanningsvärden är appens egna ord och står kvar (provet nedan). Allt
    # annat, varje text och varje tal ur svaren, får inte finnas någonstans i paketet.
    koder = {"customer", "active", "company_not_found"}
    letade = [v for v in inspelade if not isinstance(v, bool) and v not in (None, 0) and v not in koder]
    assert len(letade) > 40
    for varde in letade:
        assert str(varde) not in text, f"{varde!r} finns kvar i paketet"
    # Och varje nyckel som inte är ett av appens fältnamn.
    nycklar = _nycklar(kroppar, set())
    okanda = nycklar - sp.FALTNAMN
    assert {"notering", "taggar"} <= okanda
    for nyckel in okanda:
        assert f'"{nyckel}"' not in text and f'\\"{nyckel}\\"' not in text, f"nyckeln {nyckel!r} finns kvar"
    # Och det som står utanför svaren: värden, sökorden, id:t i adressen, sidans text, konsolen.
    for rest in ("prov-vard.example", "annan.example", "Gr%C3%B6nkvist", "Grönkvist", "Lena", "aGVtbGln",
                 ID_A, "48113", "Kvarnbäcken", "stamkund"):
        assert rest not in text, f"{rest!r} finns kvar i paketet"
    for falt in ("bilder", "text", "konsolfel", "nekade"):
        assert falt not in paket


def test_samma_varde_blir_samma_pahitt_men_aldrig_sig_sjalvt():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    lista = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"]
    detalj = _kropp(paket, f"/api/snajp-support/crm/v1/companies/{lista[0]['id']}")
    # Samma bolag i listan och på detaljsidan: samma påhittade id, namn och adress.
    assert detalj["id"] == lista[0]["id"] != ID_A
    assert detalj["name"] == lista[0]["name"]
    assert detalj["email"] == lista[0]["email"]
    assert detalj["employees"] == lista[0]["employees"]
    assert detalj["address"] == lista[0]["address"]
    # Två olika bolag får olika påhittade värden.
    assert len({b["id"] for b in lista}) == len({b["name"] for b in lista}) == len(lista)


# -- Planens prov 2: listor behåller sin längd, högst femtio rader ------------------------


@pytest.mark.parametrize(("antal", "vantat"), [(0, 0), (1, 1), (7, 7), (50, 50), (51, 50), (120, 50)])
def test_listor_behaller_sin_langd_hogst_femtio(antal, vantat):
    paket = sp.bygg_svarspaket(_inspelning(antal) if antal else _tom(), settings=_pa())
    lista = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"]
    assert len(lista) == vantat
    assert sp.TAK_RADER == 50


def _tom() -> dict:
    inspelning = _inspelning(1)
    inspelning["svar"] = [{**inspelning["svar"][2], "kropp": json.dumps({"data": [], "next_cursor": None})}]
    return inspelning


def test_listor_i_listor_kapas_ocksa():
    inspelning = _inspelning(1)
    inspelning["svar"] = [{**inspelning["svar"][2], "kropp": json.dumps({"rader": [list(range(100, 175))] * 60})}]
    rader = _kropp(sp.bygg_svarspaket(inspelning, settings=_pa()), "/api/snajp-support/crm/v1/companies")["rader"]
    assert len(rader) == 50
    assert all(len(r) == 50 for r in rader)


# -- Formen -------------------------------------------------------------------------------


def test_okant_falt_blir_tomt_varde_av_ratt_typ():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    bolag = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"][0]
    # Ett fält ingen regel känner, under en påhittad nyckel: tom text, tom text i en lista av text.
    original = _bolag(0, ID_A)
    okanda = [k for k in bolag if k not in original]
    assert len(okanda) == 2 and all(k.startswith("nyckel_") for k in okanda)
    assert sorted(bolag[k] for k in okanda if isinstance(bolag[k], str)) == [""]
    assert [bolag[k] for k in okanda if isinstance(bolag[k], list)] == [["", ""]]
    # Lika många nycklar och samma typer som inspelningen, hela vägen ner.
    assert len(bolag) == len(original)
    assert set(bolag["address"]) == set(original["address"])
    for nyckel, varde in original.items():
        if nyckel in bolag:
            assert type(bolag[nyckel]) is type(varde), nyckel


def test_kanda_falt_far_pahittade_varden_i_samma_form():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    bolag = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"][0]
    assert bolag["email"].endswith(".test") and "@" in bolag["email"]
    assert bolag["website"].startswith("https://") and ".test" in bolag["website"]
    assert bolag["domain"].endswith(".test")
    assert bolag["phone"].startswith("+46")
    assert bolag["name"] and bolag["owner"] and bolag["address"]["street"]
    # Ett namn i en mängd går före en ändelse: postal_code är ett postnummer, inte en kod.
    assert bolag["address"]["postal_code"] == "123 45"
    # Tider och id behåller sin form, så att sidan kan läsa dem.
    assert sp._DATUM.match(bolag["customer_since"])
    assert sp._TIDPUNKT.match(bolag["updated_at"]) and bolag["updated_at"].endswith("+00:00")
    assert sp._UUID.match(bolag["id"])
    assert bolag["external_ids"][0]["id"].isdigit()


def test_lagets_koder_sanningsvarden_null_och_noll_star_kvar():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    lista = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"]
    assert [b["relation"] for b in lista] == ["customer"] * 3
    assert lista[0]["registry_status"] == "active"
    # Landet har inga koder i appens källor: koden töms, som allt annat i ett lägesfält.
    assert lista[0]["address"]["country"] == ""
    assert [b["do_not_contact"] for b in lista] == [True, False, True]
    assert lista[0]["contract_end"] is None
    assert _kropp(paket, "/api/snajp-support/crm/v1/companies")["next_cursor"] is None
    # Ett tal byts mot ett påhittat med samma tecken och typ, noll står kvar.
    assert isinstance(lista[0]["employees"], int) and lista[0]["employees"] > 0


def test_en_kod_i_ett_lagesfalt_som_inte_ser_ut_som_en_kod_blir_tom():
    inspelning = _inspelning(1)
    inspelning["svar"] = [{**inspelning["svar"][2], "kropp": json.dumps(
        {"status": "Lena Grönkvist", "type": "lena.gronkvist@gronkvist.se", "kind": "queued", "antal": 0,
         "andel": -0.37, "lage_kod": "Vänta"})}]
    kropp = _kropp(sp.bygg_svarspaket(inspelning, settings=_pa()), "/api/snajp-support/crm/v1/companies")
    assert kropp["status"] == "" and kropp["type"] == ""
    # lage_kod är inget av appens fältnamn: nyckeln byts, och koden töms.
    assert "lage_kod" not in kropp and [v for k, v in kropp.items() if k.startswith("nyckel_")] == [""]
    assert kropp["kind"] == ""  # queued ser ut som en kod, men är ingen av appens koder för kind
    assert kropp["antal"] == 0
    assert isinstance(kropp["andel"], float) and kropp["andel"] < 0 and kropp["andel"] != -0.37


def test_nycklar_som_bar_data_byts_ut():
    inspelning = _inspelning(1)
    inspelning["svar"] = [{**inspelning["svar"][2], "kropp": json.dumps(
        {"per_bolag": {"Grönkvist Rörmokeri AB": 4, ID_B: 2, "lena@gronkvist.se": 1, "2026-11-30": 3},
         "relation": {"customer": 12}})}]
    kropp = _kropp(sp.bygg_svarspaket(inspelning, settings=_pa()), "/api/snajp-support/crm/v1/companies")
    # per_bolag är inget av appens fältnamn: också den byts.
    assert "per_bolag" not in kropp and len(kropp) == 2
    nycklar = list(next(v for k, v in kropp.items() if k != "relation"))
    assert len(nycklar) == 4
    assert not {"Grönkvist Rörmokeri AB", ID_B, "lena@gronkvist.se", "2026-11-30"} & set(nycklar)
    assert sp._UUID.match(nycklar[1]) and sp._DATUM.match(nycklar[3])
    assert list(kropp["relation"]) == ["customer"]


# -- Anropen och adresserna -----------------------------------------------------------------


def test_bara_appens_anrop_folj_med_utan_vard():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    assert paket["version"] == sp.VERSION
    assert paket["status"] == {"bred": 200, "telefon": 200}
    vagar = [p["url"].split("?")[0] for p in paket["svar"]]
    assert all(v.startswith("/api/") for v in vagar)
    assert "/_next/static/chunks/app.js" not in vagar and "/bild.png" not in vagar
    assert paket["adress"].startswith("/crm/bolag/")
    for post in paket["svar"]:
        assert set(post) <= {"vy", "metod", "url", "typ", "status", "innehallstyp", "kropp", "kropp_utelamnad", "fel"}


def test_felet_natfelet_och_det_utelamnade_star_kvar_som_lagen():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    poster = {p["url"].split("?")[0]: p for p in paket["svar"]}
    fel = poster[next(v for v in poster if v.endswith("/history"))]
    assert fel["status"] == 500
    detalj = json.loads(fel["kropp"])["detail"]
    assert detalj["code"] == "company_not_found"
    assert detalj["meddelande"] and "Grönkvist" not in detalj["meddelande"]
    assert poster["/api/snajp-support/crm/oversikt"]["kropp_utelamnad"] == "storlek"
    assert "kropp" not in poster["/api/snajp-support/crm/oversikt"]
    assert poster["/api/snajp-support/crm/tillgang"] == {
        "vy": "telefon", "metod": "GET", "url": "/api/snajp-support/crm/tillgang", "typ": "fetch", "status": 0,
        "fel": "natfel"}
    # Ett svar som inte är JSON följer med utan sin kropp. "sida" är ingen av appens vägdelar.
    assert "/api/snajp-support/kb/sida" not in poster
    kb = poster[next(v for v in poster if v.startswith("/api/snajp-support/kb/"))]
    assert "kropp" not in kb and kb["kropp_utelamnad"] == "inte_json"
    assert poster["/api/snajp-support/crm/v1/companies"]["innehallstyp"] == "application/json"


def test_adressens_id_och_frageled_maskas_men_vagens_ord_star_kvar():
    paket = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    lista = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"]
    nytt_id = lista[0]["id"]
    urls = [p["url"] for p in paket["svar"]]
    assert f"/api/snajp-support/crm/v1/companies/{nytt_id}" in urls
    assert f"/api/snajp-support/crm/v1/companies/{nytt_id}/history" in urls
    # alla är ingen av appens koder för flik: värdet töms.
    assert paket["adress"] == f"/crm/bolag/{nytt_id}?q=&flik="
    lista_url = next(u for u in urls if u.startswith("/api/snajp-support/crm/v1/companies?"))
    # Sökordet töms, lägets koder står kvar, ett tal utan känd mening töms.
    assert lista_url == "/api/snajp-support/crm/v1/companies?q=&limit=&relation=customer"


def test_ett_sokord_som_ser_ut_som_en_kod_toms_anda():
    # Ett sökord i gemener ser ut som appens eget ord, men står bara kvar i ett lägesfält.
    inspelning = _inspelning(1)
    inspelning["adress"] = f"{VARD}/crm/bolag?q=gronkvist&flik=alla"
    inspelning["svar"] = [{**inspelning["svar"][2],
                           "url": f"{VARD}/api/snajp-support/crm/v1/companies?q=gronkvist&sok=lena&relation=customer"}]
    paket = sp.bygg_svarspaket(inspelning, settings=_pa())
    assert paket["adress"] == "/crm/bolag?q=&flik="
    assert paket["svar"][0]["url"] == "/api/snajp-support/crm/v1/companies?q=&sok=&relation=customer"


def test_ett_vagord_som_ocksa_ar_data_maskas():
    inspelning = _inspelning(1)
    inspelning["svar"] = [
        {**inspelning["svar"][2], "kropp": json.dumps({"slug": "gronkvist-ror", "anteckning": "rormokare"})},
        {**inspelning["svar"][3], "url": f"{VARD}/api/snajp-support/crm/bolag/gronkvist-ror/rormokare"},
    ]
    paket = sp.bygg_svarspaket(inspelning, settings=_pa())
    url = paket["svar"][1]["url"]
    assert "gronkvist" not in url and "rormokare" not in url
    assert url.startswith("/api/snajp-support/crm/bolag/")
    assert _kropp(paket, "/api/snajp-support/crm/v1/companies")["slug"] in url


def test_paketet_ar_json_och_byggs_likadant_varje_gang():
    a = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    b = sp.bygg_svarspaket(_inspelning(), settings=_pa())
    assert json.loads(json.dumps(a)) == a == b


# -- Bara appens eget ordförråd står kvar (granskarens fynd i 3.4) ---------------------------


def _med_kropp(kropp, url: str = "/api/snajp-support/crm/v1/companies") -> dict:
    inspelning = _inspelning(1)
    inspelning["svar"] = [{**inspelning["svar"][2], "url": VARD + url, "kropp": json.dumps(kropp)}]
    return inspelning


def test_vitlistan_kommer_ur_appens_egna_kallor():
    import importlib.util
    from pathlib import Path

    rot = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location("ka_appens_ord", rot / "scripts" / "ka_appens_ord.py")
    skript = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(skript)
    data = json.loads(skript.FIL.read_bytes().decode("utf-8"))
    assert sp.FALTNAMN == frozenset(data["faltnamn"])
    assert sp.VAGDELAR == frozenset(data["vagdelar"])
    assert sp.KODER == {k: frozenset(v) for k, v in data["koder"].items()}


def test_en_nyckel_star_bara_kvar_om_den_ar_appens_faltnamn():
    kropp = {"per_kampanj": {"Sommarkampanj": 12, "andersson": 3, "ANDERSSON": 1, "Grön Kvist": 2},
             "data": [{"andersson": 1}, {"andersson": 2}], "next_cursor": None}
    paket = sp.bygg_svarspaket(_med_kropp(kropp), settings=_pa())
    text = json.dumps(paket, ensure_ascii=False)
    for rest in ("per_kampanj", "Sommarkampanj", "andersson", "ANDERSSON", "Grön"):
        assert rest not in text, rest
    ut = _kropp(paket, "/api/snajp-support/crm/v1/companies")
    # Fältnamnen står kvar, resten får påhittade nycklar av samma form.
    assert set(ut) - {"data", "next_cursor"} and {"data", "next_cursor"} <= set(ut)
    [kampanjer] = [v for k, v in ut.items() if k not in ("data", "next_cursor")]
    nycklar = list(kampanjer)
    assert nycklar[0].startswith("Nyckel_") and nycklar[1].startswith("nyckel_")
    assert nycklar[2].startswith("NYCKEL_") and nycklar[3].startswith("Nyckel ")
    # Lika för lika genom hela paketet: samma okända nyckel får samma påhitt överallt.
    assert {k for rad in ut["data"] for k in rad} == {nycklar[1]}


def test_en_kod_som_ar_appens_kod_far_sta_som_nyckel():
    kropp = {"relation": {"customer": 12, "kund": 3, "andersson": 1}}
    ut = _kropp(sp.bygg_svarspaket(_med_kropp(kropp), settings=_pa()), "/api/snajp-support/crm/v1/companies")
    assert {"customer", "kund"} <= set(ut["relation"]) and "andersson" not in ut["relation"]


def test_en_kod_star_bara_kvar_om_den_ar_appens_kod_for_just_det_faltet():
    kropp = {"agent": "erik", "code": "SOMMAR2026", "category": "restaurang", "source": "nyhetsbrev",
             "relation": "customer", "registry_status": "active", "sort": "-updated",
             # Appens egna koder, men för ett annat fält.
             "conflict_rule": "customer", "products": ["leads", "source_wins"],
             # Ett fält utan slag men med koder i källan.
             "lost_reason_code": "price"}
    ut = _kropp(sp.bygg_svarspaket(_med_kropp(kropp), settings=_pa()), "/api/snajp-support/crm/v1/companies")
    assert ut["agent"] == ut["code"] == ut["category"] == ut["source"] == ""
    assert ut["relation"] == "customer" and ut["registry_status"] == "active" and ut["sort"] == "-updated"
    assert ut["conflict_rule"] == "" and ut["products"] == ["leads", ""]
    assert ut["lost_reason_code"] == ("price" if "price" in sp.KODER.get("lost_reason_code", ()) else "")


def test_en_fraga_behaller_bara_appens_koder_for_sin_nyckel():
    inspelning = _med_kropp({"data": []}, "/api/snajp-support/crm/v1/companies?sort=-updated&relation=kund"
                                         "&relation2=customer&agent=erik&andersson=1")
    url = sp.bygg_svarspaket(inspelning, settings=_pa())["svar"][0]["url"]
    vag, fraga = url.split("?")
    par = [p.split("=") for p in fraga.split("&")]
    assert par[0] == ["sort", "-updated"] and par[1] == ["relation", "kund"]
    assert par[3] == ["agent", ""]
    # En nyckel som inte är appens: påhittad, och utan värde.
    assert "andersson" not in url and par[4][1] == ""


def test_en_vagdel_star_bara_kvar_om_den_ar_en_del_av_appens_vagar():
    inspelning = _inspelning(1)
    inspelning["adress"] = f"{VARD}/crm/sok/andersson"
    inspelning["svar"] = [{**inspelning["svar"][2], "url": f"{VARD}/api/snajp-support/crm/v1/companies/lena-ab/history"}]
    paket = sp.bygg_svarspaket(inspelning, settings=_pa())
    assert "andersson" not in paket["adress"] and paket["adress"].startswith("/crm/")
    url = paket["svar"][0]["url"]
    assert "lena" not in url
    delar = url.split("/")
    assert delar[:6] == ["", "api", "snajp-support", "crm", "v1", "companies"] and delar[7] == "history"


def test_ett_tal_som_hor_ihop_med_listan_ar_listans_langd():
    rader = [{"id": f"0000000{i}-0000-4000-8000-000000000000", "relation": r}
             for i, r in enumerate(["customer", "customer", "prospect", "partner"])]
    inspelning = _inspelning(1)
    inspelning["svar"] = [
        {**inspelning["svar"][2], "kropp": json.dumps({"data": rader, "total": 4321, "next_cursor": None})},
        {**inspelning["svar"][5], "kropp": json.dumps({"bolag": {"alla": 4, "kund": 2, "prospekt": 1, "partner": 1},
                                                        "personer": 4737, "anslutningar": 0}),
         "kropp_utelamnad": None, "innehallstyp": "application/json"},
    ]
    paket = sp.bygg_svarspaket(inspelning, settings=_pa())
    lista = _kropp(paket, "/api/snajp-support/crm/v1/companies")
    # Räknaren bredvid listan i samma svar är listans längd.
    assert lista["total"] == 4 == len(lista["data"])
    # Räknarna i översikten går att räkna fram ur listans form (längden och relationernas koder),
    # och står därför kvar. Ett tal som inte går det byts mot ett påhittat, noll står kvar.
    oversikt = _kropp(paket, "/api/snajp-support/crm/oversikt")
    assert oversikt["bolag"] == {"alla": 4, "kund": 2, "prospekt": 1, "partner": 1}
    assert oversikt["personer"] != 4737 and oversikt["personer"] > 0
    assert oversikt["anslutningar"] == 0


def test_ett_tal_som_inte_ar_en_raknare_star_aldrig_kvar_fast_det_ar_listans_langd():
    rader = [{"id": f"0000000{i}-0000-4000-8000-000000000000", "employees": 4} for i in range(4)]
    paket = sp.bygg_svarspaket(_med_kropp({"data": rader}), settings=_pa())
    data = _kropp(paket, "/api/snajp-support/crm/v1/companies")["data"]
    assert len(data) == 4
    # Samma tal får samma påhitt, men talet självt ur inspelningen står aldrig kvar.
    assert len({r["employees"] for r in data}) == 1 and data[0]["employees"] != 4


def test_en_ordbok_med_bara_heltal_ar_ingen_rakning_utan_listans_koder():
    # Bara heltal, men nycklarna är inte koder ur ett fält som listan i paketet bär: talen är data,
    # och står inte kvar fast de råkar vara lika med listans längd eller en kods antal.
    rader = [{"id": f"0000000{i}-0000-4000-8000-000000000000", "relation": "customer"} for i in range(3)]
    kropp = {"data": rader, "statistik": {"anstallda": 3, "agare": 3}, "bolag": {"alla": 3, "kund": 3}}
    ut = _kropp(sp.bygg_svarspaket(_med_kropp(kropp), settings=_pa()), "/api/snajp-support/crm/v1/companies")
    [statistik] = [v for k, v in ut.items() if k not in ("data", "bolag")]
    assert 3 not in statistik.values()
    # En räkning per kod för relationen som listan bär, och räknaren alla, står kvar.
    assert ut["bolag"] == {"alla": 3, "kund": 3}


def test_en_kod_star_som_nyckel_bara_nar_paketets_listrader_bar_faltet():
    # `closed` och `cancelled` är appens koder för `status` men inga fältnamn. Som nycklar står de
    # kvar bara när raderna i paketets listor bär en kod i `status`, annars byts de som all data.
    kodnycklar = ("closed", "cancelled")
    assert not set(kodnycklar) & sp.FALTNAMN and set(kodnycklar) <= sp.KODER["status"]
    utan = _kropp(sp.bygg_svarspaket(_med_kropp({"per": {"closed": 2, "cancelled": 1}}), settings=_pa()),
                  "/api/snajp-support/crm/v1/companies")
    assert not set(kodnycklar) & _nycklar(utan, set())
    rader = [{"id": f"0000000{i}-0000-4000-8000-000000000000", "status": "closed"} for i in range(2)]
    med = _kropp(sp.bygg_svarspaket(_med_kropp({"data": rader, "per": {"closed": 2, "cancelled": 1}}),
                                    settings=_pa()), "/api/snajp-support/crm/v1/companies")
    assert set(kodnycklar) <= _nycklar(med, set())


def test_en_raknare_i_en_listrad_star_inte_kvar_for_att_den_ar_en_listas_langd():
    # Tre rader, och varje rad bär en räknare som råkar vara 3: talet är radens data, inte paketets form.
    rader = [{"id": f"0000000{i}-0000-4000-8000-000000000000", "count": 3, "antal": 3,
              "per": {"alla": 3, "total": 3}} for i in range(3)]
    ut = _kropp(sp.bygg_svarspaket(_med_kropp({"data": rader}), settings=_pa()), "/api/snajp-support/crm/v1/companies")
    assert len(ut["data"]) == 3
    for rad in ut["data"]:
        assert 3 not in _lov(rad, []), rad
    # Utanför en listrad står räknaren kvar när den är en listas längd i paketet.
    ut = _kropp(sp.bygg_svarspaket(_med_kropp({"data": rader, "sammanfattning": {"count": 3, "alla": 3}}),
                                   settings=_pa()), "/api/snajp-support/crm/v1/companies")
    [sammanfattning] = [v for k, v in ut.items() if k != "data"]
    assert sorted(sammanfattning.values()) == [3, 3]
