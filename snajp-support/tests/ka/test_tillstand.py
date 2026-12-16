"""Den kodande agentens tillståndsmaskin (app/ka/tillstand.py, planen 2026-12-04 del L4).

Varje övergång har ett test, och varvtaken (två hos granskaren, tre hos kunden,
sju dagar utan svar) prövas på gränsen.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.ka import tillstand as t


def varv(lage: str, **kw):
    return {"lage": lage, "varv": 1, "granskarvarv": 0, "slag": "rattning", **kw}


@pytest.mark.parametrize(
    ("lage", "handelse", "nytt", "eskalera"),
    [
        ("underlag", "underlag_klart", "kodar", None),
        ("underlag", "underlag_traff", "eskalerad", "underlaget_bar_personuppgifter"),
        ("kodar", "andring_klar", "grind", None),
        ("kodar", "kodning_fel", "eskalerad", "kodningen_foll"),
        ("grind", "grind_godkand", "granskas", None),
        ("grind", "grind_falld", "eskalerad", "grinden_fallde"),
        ("granskas", "granskare_ja", "publiceras", None),
        ("publiceras", "publicerad", "forhandsvisning", None),
        ("publiceras", "publicering_fel", "eskalerad", "publiceringen_foll"),
        ("publiceras", "merge_fel", "eskalerad", "mergen_foll"),
        ("forhandsvisning", "forhandsvisning_klar", "merge", None),
        ("forhandsvisning", "forhandsvisning_fel", "eskalerad", "forhandsvisningen_foll"),
        ("merge", "ihopslagen", "hos_kunden", None),
        ("merge", "merge_fel", "eskalerad", "mergen_foll"),
        # Backendspåret (uppgift 5.3): en människa slår ihop, eller stänger.
        ("forhandsvisning", "kraver_manniskans_merge", "vantar_manniska", None),
        ("vantar_manniska", "ihopslagen", "hos_kunden", None),
        ("vantar_manniska", "andringsbegaran_stangd", "eskalerad", "andringsbegaran_stangd"),
        ("hos_kunden", "kund_lost", "lost", None),
        ("hos_kunden", "tidsgrans", "utgangen", None),
    ],
)
def test_varje_enkel_overgang(lage, handelse, nytt, eskalera):
    o = t.overgang(varv(lage), handelse)
    assert o.lage == nytt and o.eskalera == eskalera and o.nytt_varv is None
    assert o.eskalera is None or o.eskalera in t.ESKALERINGSSKAL


def test_granskaren_far_underkanna_en_gang_och_eskalerar_vid_andra():
    forsta = t.overgang(varv("granskas"), "granskare_nej")
    assert forsta.lage == "kodar" and forsta.falt == {"granskarvarv": 1} and forsta.eskalera is None
    andra = t.overgang(varv("granskas", granskarvarv=1), "granskare_nej")
    assert andra.lage == "eskalerad" and andra.eskalera == "granskartaket" and andra.falt == {"granskarvarv": 2}
    assert t.GRANSKARTAK == 2


def test_kunden_far_tre_varv_och_eskalerar_efter_det():
    for nummer in (1, 2):
        o = t.overgang(varv("hos_kunden", varv=nummer), "kund_inte_riktigt")
        assert o.lage == "nytt_varv" and o.nytt_varv == (nummer + 1, "rattning") and o.eskalera is None
    o = t.overgang(varv("hos_kunden", varv=3), "kund_inte_riktigt")
    assert o.lage == "eskalerad" and o.eskalera == "kundtaket" and o.nytt_varv is None
    assert t.KUNDTAK == 3


def test_en_fallen_kodning_utan_kod_far_ett_forsok_till_och_en_kod_gar_till_manniska():
    """Planen 2026-12-13, uppgift 1.3: None betyder ett försök till med en ny körning."""
    assert t.KODNINGSFORSOK == 1
    assert t.skal_for_fallen_kodning(varv("kodar", forsok=0), None) is None
    assert t.skal_for_fallen_kodning(varv("kodar", forsok=1), None) == "kodningen_foll"
    assert t.skal_for_fallen_kodning(varv("kodar", forsok=0), "tak_kostnad") == "taket"
    assert t.skal_for_fallen_kodning(varv("kodar", forsok=0), "avbojde") == "kodningen_foll"
    # En kod utanför kontraktet är aldrig ett skäl att försöka igen.
    assert t.skal_for_fallen_kodning(varv("kodar", forsok=0), "hittepa") == "kodningen_foll"


def test_varje_kod_i_kontraktet_har_ett_skal():
    from app.ka.motparter import KODNINGENS_KODER

    assert set(t.KODENS_SKAL) == set(KODNINGENS_KODER)
    assert set(t.KODENS_SKAL.values()) <= set(t.ESKALERINGSSKAL)
    assert {"taket", "utanfor_uppdraget", "kunde_inte_aterskapa", "styrforsok"} <= set(t.ESKALERINGSSKAL)


def test_samre_ger_ett_aterstallningsvarv_som_slutar_hos_en_manniska():
    o = t.overgang(varv("hos_kunden", varv=2), "kund_samre")
    assert o.lage == "aterstalls" and o.nytt_varv == (3, "aterstallning")
    assert t.startlage("aterstallning") == "publiceras" and t.startlage("rattning") == "underlag"
    slut = t.overgang(varv("merge", slag="aterstallning"), "ihopslagen")
    assert slut.lage == "aterstalld" and slut.eskalera == "aterstalld"


@pytest.mark.parametrize("lage", t.AKTIVA)
def test_varje_aktivt_lage_kan_stoppas(lage):
    assert t.overgang(varv(lage), "stoppa").lage == "stoppad"


@pytest.mark.parametrize("lage", t.SLUTLAGEN)
def test_ett_slutlage_tar_inga_handelser(lage):
    for handelse in t.HANDELSER:
        with pytest.raises(t.OgiltigOvergang):
            t.overgang(varv(lage), handelse)


def test_en_handelse_som_inte_hor_till_laget_avvisas():
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("underlag"), "granskare_ja")  # granskaren kan inte hoppa över grinden
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("grind"), "ihopslagen")  # ingen merge förbi granskaren
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("grind"), "publicerad")  # ingen publicering förbi granskaren
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("kodar"), "publicerad")
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("kodar"), "forhandsvisning_klar")
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("okant"), "stoppa")
    with pytest.raises(t.OgiltigOvergang):
        t.overgang(varv("kodar"), "hitta_pa")


def test_vagen_till_merge_gar_alltid_genom_grinden_och_granskaren():
    """Från varje läge: ingen händelse leder till merge utan att gå via granskas och grind."""
    for lage in t.AKTIVA:
        for handelse in t.HANDELSER:
            try:
                o = t.overgang(varv(lage), handelse)
            except t.OgiltigOvergang:
                continue
            if o.lage in ("merge", "hos_kunden", "slutkontroll"):
                assert lage in ("forhandsvisning", "merge", "vantar_manniska", "slutkontroll"), (lage, handelse)
            # Slutkontrollen (uppgift 8.1b) nås bara ur en ihopslagning.
            if o.lage == "slutkontroll":
                assert (lage, handelse) in (("merge", "ihopslagen_kontroll"),
                                            ("vantar_manniska", "ihopslagen_kontroll")), (lage, handelse)
            # Människans merge nås bara från förhandsvisningen (uppgift 5.3).
            if o.lage == "vantar_manniska":
                assert (lage, handelse) == ("forhandsvisning", "kraver_manniskans_merge"), (lage, handelse)
            # Publiceringen nås bara med granskarens ja (planen 2026-12-13, uppgift 1.4).
            if o.lage == "publiceras":
                assert (lage, handelse) == ("granskas", "granskare_ja"), (lage, handelse)


def test_sju_dagar_utan_svar():
    nu = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    assert t.har_gatt_ut(varv("hos_kunden", updated_at=(nu - timedelta(days=7)).isoformat()), nu)
    assert not t.har_gatt_ut(varv("hos_kunden", updated_at=(nu - timedelta(days=6, hours=23)).isoformat()), nu)
    assert not t.har_gatt_ut(varv("merge", updated_at=(nu - timedelta(days=30)).isoformat()), nu)


NU = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("lage", ["underlag", "kodar", "grind", "granskas", "publiceras", "forhandsvisning", "merge"])
def test_varje_aktivt_lage_har_en_tidsgrans(lage):
    v = {"lage": lage, "varv": 1, "updated_at": NU - t.TIDSGRANSER[lage] - timedelta(seconds=1)}
    assert t.har_passerat_tidsgrans(v, NU)
    o = t.overgang(v, "lagets_tidsgrans")
    assert (o.lage, o.eskalera) == ("eskalerad", "tidsgransen")


def test_fore_gransen_hander_ingenting():
    v = {"lage": "kodar", "varv": 1, "updated_at": NU - timedelta(minutes=5)}
    assert not t.har_passerat_tidsgrans(v, NU)


def test_tidsgransernas_varden_och_att_inget_aktivt_lage_saknar_en():
    """Planen 2026-12-13, uppgift 1.2. Ett nytt aktivt läge utan gräns fäller provet."""
    minuter = {lage: int(g.total_seconds() // 60) for lage, g in t.TIDSGRANSER.items()}
    assert minuter == {"underlag": 15, "kodar": 90, "grind": 15, "granskas": 60, "publiceras": 45,
                       "forhandsvisning": 45, "merge": 60, "vantar_manniska": 7 * 24 * 60,
                       "vantar_main": 7 * 24 * 60, "kontroll_main": 45, "slutkontroll": 45}
    # hos_kunden behåller sina sju dagar (har_gatt_ut, händelsen tidsgrans).
    assert set(t.TIDSGRANSER) | {"hos_kunden"} == set(t.AKTIVA)
    assert "tidsgransen" in t.ESKALERINGSSKAL and "lagets_tidsgrans" in t.HANDELSER


def test_tidsgransen_pa_gransen_och_utan_tid():
    kodar = t.TIDSGRANSER["kodar"]
    assert t.har_passerat_tidsgrans({"lage": "kodar", "updated_at": (NU - kodar).isoformat()}, NU)
    assert not t.har_passerat_tidsgrans({"lage": "kodar", "updated_at": NU - kodar + timedelta(seconds=1)}, NU)
    # Utan tid går det inte att avgöra: ingenting händer.
    assert not t.har_passerat_tidsgrans({"lage": "kodar"}, NU)
    # Kundens sju dagar och slutlägena går aldrig den här vägen.
    for lage in ("hos_kunden", *t.SLUTLAGEN):
        assert not t.har_passerat_tidsgrans({"lage": lage, "updated_at": NU - timedelta(days=30)}, NU)
        with pytest.raises(t.OgiltigOvergang):
            t.overgang(varv(lage), "lagets_tidsgrans")


def test_vantar_manniska_har_sju_dagar_och_ett_eget_skal_som_inte_ar_sakringens():
    """Uppgift 5.3: en människa som inte hunnit slå ihop är inte en körning som dog. Skälet är
    eget, så att säkringen (som räknar `tidsgransen`) inte stannar agenten för det."""
    v = {"lage": "vantar_manniska", "varv": 1, "updated_at": NU - timedelta(days=7)}
    assert t.har_passerat_tidsgrans(v, NU)
    assert not t.har_passerat_tidsgrans({**v, "updated_at": NU - timedelta(days=6, hours=23)}, NU)
    o = t.overgang(v, "lagets_tidsgrans")
    assert (o.lage, o.eskalera) == ("eskalerad", "vantade_for_lange")
    assert {"vantade_for_lange", "andringsbegaran_stangd"} <= set(t.ESKALERINGSSKAL)
    from app.ka.dirigent import SAKRINGENS_SKAL

    assert "vantade_for_lange" not in SAKRINGENS_SKAL and "andringsbegaran_stangd" not in SAKRINGENS_SKAL


def test_vantar_manniska_ser_ut_som_rattning_pagar_for_kunden_och_tar_bara_sina_handelser():
    assert t.KUNDSTATUS["vantar_manniska"] == "rattning_pagar"
    assert "vantar_manniska" in t.AKTIVA
    # Ingen automatisk ihopslagning och ingen publicering härifrån.
    for handelse in ("forhandsvisning_klar", "publicerad", "merge_fel", "granskare_ja", "kund_lost"):
        with pytest.raises(t.OgiltigOvergang):
            t.overgang(varv("vantar_manniska"), handelse)
    # En återställning som en människa slagit ihop slutar som en vanlig återställning.
    slut = t.overgang(varv("vantar_manniska", slag="aterstallning"), "ihopslagen")
    assert slut.lage == "aterstalld" and slut.eskalera == "aterstalld"


def test_kundens_steg_finns_for_varje_lage_och_ar_befintliga_statusar():
    from app.storage.base import PLATTFORMSARENDE_STATUSAR

    assert set(t.KUNDSTATUS) == set(t.LAGEN)
    for status in t.KUNDSTATUS.values():
        assert status is None or status in PLATTFORMSARENDE_STATUSAR


def test_lagena_ar_desamma_som_migrationens():
    """Den senaste migrationen som sätter ka_varv_lage_check (183, sedan 211) bär samma lägen."""
    import re
    from pathlib import Path

    filer = sorted((Path(__file__).resolve().parents[3] / "db" / "migrations").glob("*.sql"))
    sql = [f.read_text(encoding="utf-8") for f in filer if "add constraint ka_varv_lage_check" in f.read_text(encoding="utf-8")][-1]
    lista = re.search(r"check \(lage in \((.*?)\)\)", sql, re.DOTALL).group(1)
    assert set(re.findall(r"'([a-z_]+)'", lista)) == set(t.LAGEN)


def test_aktuellt_varv_och_stoppat():
    varven = [varv("nytt_varv", varv=1), varv("kodar", varv=2)]
    assert t.aktuellt(varven)["varv"] == 2 and t.aktuellt([]) is None
    assert not t.ar_stoppat(varven) and t.ar_stoppat([*varven, varv("stoppad", varv=3)])


def test_webbens_listor_ar_desamma():
    """lib/admin/plattformsarenden.ts bär samma lägen och eskaleringskoder som maskinen."""
    import re
    from pathlib import Path

    ts = (Path(__file__).resolve().parents[3] / "lib" / "admin" / "plattformsarenden.ts").read_text(encoding="utf-8")

    def lista(namn: str) -> set[str]:
        traff = re.search(namn + r"\s*=\s*\[(.*?)\]", ts, re.DOTALL)
        assert traff, namn
        return set(re.findall(r'"([a-z_]+)"', traff.group(1)))

    assert lista("KA_LAGEN") == set(t.LAGEN)
    assert lista("KA_ESKALERINGAR") == set(t.ESKALERINGSSKAL)
    assert lista(r"KA_SLUTLAGEN: readonly KaLage\[\]") == set(t.SLUTLAGEN)
