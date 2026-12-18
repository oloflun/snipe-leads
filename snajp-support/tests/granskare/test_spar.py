"""Sorteringen (app/granskare/spar.py, planen 2026-12-13 uppgift 2.4).

Spåret avgörs av kod ur granskarens rapport och läget. Facit är planens ärendetabell
("Underlaget, ärende för ärende"): ett påhittat ärende per rad, beskrivet med egna
neutrala ord, ska ge radens spår. Ä28 är inget kundärende och har inget spår.

Inget här anropar en modell eller en databas.
"""

from __future__ import annotations

import pytest

from app.granskare import spar
from app.granskare.rapport import KODENS_FALT, MODELLENS_FALT
from app.ka.underlag import ESKALERAS_ALLTID, eskaleras_alltid


def rapport(kategori: str, slag: str = "fel", **ovrigt) -> dict:
    """En rapport i 2.3:s form: kodens fält och modellens fält."""
    rad = {
        "arende": "F-XXXX", "sida": "/dashboard", "adress": "/dashboard", "status": {"bred": 200},
        "bilder": ["bred", "telefon"], "konsolfel": 0, "sidfel": 0, "svarsfel": [], "nekade": 0,
        "styrforsok_i_fangsten": False, "vyns_antal": None,
        "kategori": kategori, "slag": slag, "kunden_sager": "Kunden beskriver ett fel.",
        "granskaren_sag": "Sidan visar det kunden beskriver.", "stammer_med_kunden": "ja", "kontrollfraga": "",
        "besked_utan_nasta_steg": False, "ror": [], "visshet": "hog",
    }
    rad.update(ovrigt)
    assert set(rad) == set(KODENS_FALT) | set(MODELLENS_FALT)
    return rad


#: (ärende, påhittad beskrivning, rapport, läget, radens spår, spårens ordning gäller).
#: Ordningen gäller bara för raderna med "sedan" i planen; annars jämförs spåren som mängd.
FACIT: list[tuple[str, str, dict, dict, tuple[str, ...], bool]] = [
    ("Ä1", "Valet av avsändare syns inte efter starten, och en variabel i miljön gäller inte än",
     rapport("granssnitt"), {"las": {"EN_VARIABEL": "av"}}, ("rattning", "miljo"), False),
    ("Ä2", "Frågan hur en inkorg hos en leverantör kopplas, där guiden leder två kunder fel",
     rapport("granssnitt", "fraga"), {"delas_av": 2}, ("svar", "rattning"), True),
    ("Ä3", "Inkorgen tar emot men kan inte skicka, och beskedet säger inte vad som saknas",
     rapport("kundens_atgard", besked_utan_nasta_steg=True), {"ko_sparrar": ["avsandare"]},
     ("kundens_atgard", "rattning"), True),
    ("Ä4", "Utskicken står för att ett fält saknas, och spärren kom efter starten",
     rapport("kundens_atgard"), {"ko_sparrar": ["policylank"], "sparr_utan_ifyllnad": True},
     ("kundens_atgard", "data"), False),
    ("Ä5", "Autopiloten är vald men kör inte",
     rapport("miljo"), {"las": {"LEADS_AUTOPILOT": "av"}}, ("miljo",), False),
    ("Ä6", "Frågan när godkända mejl går iväg",
     rapport("granssnitt", "fraga"), {}, ("svar",), False),
    ("Ä7", "Snajps egna utskick står stilla sedan senaste releasen",
     rapport("miljo"), {"utskick_star": True}, ("miljo",), False),
    ("Ä8", "Kopplingen faller hos leverantören, och inloggningen där går inte",
     rapport("backend"), {"inloggning": {"google": "inte_mojlig"}}, ("backend", "miljo"), False),
    ("Ä9", "En rad i mejlets fot ser fel ut",
     rapport("granssnitt"), {}, ("rattning",), False),
    ("Ä10", "Förhandsvisningen av signaturen visar inte hela mejlet",
     rapport("granssnitt"), {}, ("rattning",), False),
    ("Ä11", "Önskan om en kortare fot som ett eget val",
     rapport("granssnitt", "onskemal"), {}, ("rattning", "beslut"), False),
    ("Ä12", "Frågan om en sparad signatur byts i utkast som inte gått iväg",
     rapport("granssnitt", "fraga"), {}, ("svar",), False),
    ("Ä13", "Frågan hur kundens data hålls isär från andras",
     rapport("sakerhet", "fraga"), {}, ("svar",), False),
    ("Ä14", "Önskan att en logg ska visa något annat",
     rapport("beslut", "onskemal"), {}, ("beslut",), False),
    ("Ä15", "Kravet att adminsidor inte ska gå att öppna under ett kundbesök",
     rapport("sakerhet", "onskemal", ror=["sakerhet"]), {}, ("sakerhet", "beslut"), False),
    ("Ä16", "Frågan om interna bedömningar syns för kunden",
     rapport("granssnitt", "fraga"), {}, ("svar",), False),
    ("Ä17", "Frågan var en funktion finns",
     rapport("granssnitt", "fraga"), {}, ("svar",), False),
    ("Ä18", "En lista är tom fast raderna finns",
     rapport("behorighet"), {"behorighet": "skiljer"}, ("sakerhet",), False),
    ("Ä19", "Kunskapsbasen tappar sidor vid många anrop",
     rapport("backend"), {}, ("backend",), False),
    ("Ä20", "Ett fel som bara ett nytt, tomt konto får",
     rapport("granssnitt"), {}, ("rattning",), False),
    ("Ä21", "Frågan vad ett tal räknar",
     rapport("granssnitt", "fraga"), {}, ("svar",), False),
    ("Ä22", "Inkommande mejl sparas i fel form, och de sparade behöver lagas",
     rapport("backend", ror=["data"]), {}, ("backend", "data"), False),
    ("Ä23", "Ett bolag hamnar på fel lista fast uppgifterna finns",
     rapport("backend"), {}, ("backend",), False),
    ("Ä24", "Frågan var kundens egna felrapporter står",
     rapport("granssnitt", "fraga"), {}, ("svar",), False),
    ("Ä25", "Ett larm skickas om och om igen",
     rapport("backend"), {}, ("backend",), False),
    ("Ä26", "En tjänst kraschar för att en roll saknar rätt till nya tabeller",
     rapport("miljo", ror=["behorighet"]), {"tjanst_kraschad": True}, ("miljo", "sakerhet"), False),
    ("Ä27", "En miljö visar inte det som en annan har",
     rapport("miljo"), {}, ("miljo",), False),
]


def test_facit_tacker_tabellens_kundarenden():
    """Varje kundärende i planens tabell har ett prov, Ä28 inget."""
    assert [rad[0] for rad in FACIT] == [f"Ä{n}" for n in range(1, 28)]


@pytest.mark.parametrize("nummer,beskrivning,rad,lage,vantat,ordnat", FACIT, ids=[r[0] for r in FACIT])
def test_varje_arende_ger_radens_spar(nummer, beskrivning, rad, lage, vantat, ordnat):
    s = spar.sortera(rad, lage)
    if ordnat:
        assert s.spar == vantat, beskrivning
    else:
        assert set(s.spar) == set(vantat) and len(s.spar) == len(vantat), beskrivning
    # Miljö, data, beslut och säkerhet går alltid till en människa, och då aldrig till den
    # kodande agenten.
    if set(s.spar) & {"miljo", "data", "beslut", "sakerhet"}:
        assert s.manniska and not s.kodande_agent, beskrivning
    # Backend går till en människa tills uppgift 5.1 stryker det ur ESKALERAS_ALLTID.
    if "backend" in s.spar:
        assert s.manniska and not s.kodande_agent, beskrivning


def test_spaaren_ar_atta_och_alla_anvands_i_facit():
    assert spar.SPAR == ("svar", "kundens_atgard", "rattning", "backend", "miljo", "data", "sakerhet", "beslut")
    anvanda = {s for rad in FACIT for s in rad[4]}
    assert anvanda == set(spar.SPAR)


def test_eskaleras_alltid_bar_behorighet_och_backend_bara_med_backendsparet_av():
    # Uppgift 5.1: backend är struken ur konstanten och går till en människa bara med
    # backendspåret av, som är förvalet.
    assert "behorighet" in ESKALERAS_ALLTID and "backend" not in ESKALERAS_ALLTID
    assert {"sakerhet", "betalning", "data", "annan_kund", "oklart"} <= ESKALERAS_ALLTID
    assert eskaleras_alltid() == eskaleras_alltid(False) == ESKALERAS_ALLTID | {"backend"}
    assert eskaleras_alltid(True) == ESKALERAS_ALLTID


def test_backendsparet_av_ger_en_manniska_och_pa_ger_den_kodande_agenten():
    rad = rapport("backend")
    av = spar.sortera(rad, {})
    assert av.spar == ("backend",) and av.manniska and av.skal == "kraver_backenden" and not av.kodande_agent
    pa = spar.sortera(rad, {}, backend_pa=True)
    assert pa.spar == ("backend",) and not pa.manniska and pa.skal is None and pa.kodande_agent


@pytest.mark.parametrize(
    ("rad", "lage", "skal"),
    [
        (rapport("backend", ror=["sakerhet"]), {}, "spar_sakerhet"),
        (rapport("backend"), {"las": {"EN_VARIABEL": "av"}}, "spar_miljo"),
        (rapport("backend", ror=["betalning"]), {}, "spar_beslut"),
        (rapport("backend", visshet="lag"), {}, "spar_oklart"),
        (rapport("backend", slag="onskemal"), {}, "spar_beslut"),
    ],
    ids=["sakerhet", "miljo", "betalning", "lag_visshet", "onskemal"],
)
def test_backendsparet_pa_slapper_aldrig_det_som_annars_gar_till_en_manniska(rad, lage, skal):
    s = spar.sortera(rad, lage, backend_pa=True)
    assert s.manniska and s.skal == skal and not s.kodande_agent


# -- Planens tre prov ----------------------------------------------------------------


@pytest.mark.parametrize("lage", [
    {"las": {"LEADS_AUTOPILOT": "av"}},
    {"inloggning": {"microsoft": "inte_mojlig"}},
    {"utskick_star": True},
    {"tjanst_kraschad": True},
])
def test_ett_miljoarende_nar_aldrig_den_kodande_agenten(lage):
    for rad in (rapport("miljo"), rapport("granssnitt")):
        s = spar.sortera(rad, lage)
        assert "miljo" in s.spar
        assert s.manniska and not s.kodande_agent and s.skal == "spar_miljo"


@pytest.mark.parametrize("rad", [
    rapport("granssnitt", ror=["sakerhet"]),
    rapport("granssnitt", ror=["behorighet"]),
    rapport("granssnitt", ror=["annan_kund"]),
    rapport("granssnitt", ror=["betalning"]),
    rapport("granssnitt", ror=["data"]),
    rapport("sakerhet"),
    rapport("behorighet"),
    rapport("annan_kund"),
    rapport("betalning"),
    rapport("data"),
    rapport("sakerhet", "onskemal"),
])
def test_ett_fel_som_ror_sakerhet_behorighet_betalning_eller_annan_kund_nar_aldrig_den_kodande_agenten(rad):
    s = spar.sortera(rad, {})
    assert s.manniska and not s.kodande_agent
    assert s.skal in spar.SKAL


def test_en_behorighet_i_laget_nar_aldrig_den_kodande_agenten():
    s = spar.sortera(rapport("granssnitt"), {"behorighet": "skiljer"})
    assert "sakerhet" in s.spar and s.manniska and not s.kodande_agent and s.skal == "spar_sakerhet"


@pytest.mark.parametrize("rad", [
    rapport("oklart"),
    None,
    {},
    {"kategori": "granssnitt"},  # modellens fält saknas: en överlämning
    rapport("granssnitt", slag="okant"),
    rapport("okand_kategori"),
    rapport("granssnitt", ror=["okant"]),
    rapport("granssnitt", visshet="lag"),
])
def test_ett_oklart_arende_gar_till_en_manniska(rad):
    s = spar.sortera(rad, {})
    assert s.manniska and not s.kodande_agent and s.skal == "spar_oklart"


# -- Övriga regler i planens rad ------------------------------------------------------


def test_en_fraga_om_sakerhet_ar_spaaret_svar_och_inte_en_manniska():
    s = spar.sortera(rapport("sakerhet", "fraga", ror=["sakerhet"]), {})
    assert s.spar == ("svar",) and not s.manniska and s.intern_agent and not s.kodande_agent
    assert s.arendeslag == "hur_skyddas_data"


def test_en_juridisk_fraga_ar_spaaret_svar():
    for slag in ("fraga", "fel"):
        s = spar.sortera(rapport("juridik", slag), {})
        assert s.spar == ("svar",) and not s.manniska and not s.kodande_agent


def test_en_rattning_i_granssnittet_nar_den_kodande_agenten():
    s = spar.sortera(rapport("granssnitt"), {})
    assert s.spar == ("rattning",) and s.kodande_agent and not s.manniska and s.skal is None


def test_ett_besked_utan_nasta_steg_blir_ett_arende_till_snajp():
    s = spar.sortera(rapport("granssnitt", besked_utan_nasta_steg=True), {})
    assert s.arende_till_snajp and "rattning" in s.spar
    assert not spar.sortera(rapport("granssnitt"), {}).arende_till_snajp


def test_samma_fel_hos_tva_kunder_blir_ett_arende_till_snajp():
    assert spar.sortera(rapport("granssnitt"), {"delas_av": 2}).arende_till_snajp
    assert spar.sortera(rapport("backend"), {"delas_av": 3}).arende_till_snajp
    assert not spar.sortera(rapport("granssnitt"), {"delas_av": 1}).arende_till_snajp


def test_kontrollfragan_foljer_med_bara_nar_bilden_och_kundens_ord_gar_isar():
    fraga = "Var såg du texten: i mejlet du fick, i utkastet eller i ett testmejl?"
    for stammer in ("nej", "oklart"):
        s = spar.sortera(rapport("granssnitt", stammer_med_kunden=stammer, kontrollfraga=fraga), {})
        assert s.kontrollfraga == fraga
    assert spar.sortera(rapport("granssnitt", kontrollfraga=fraga), {}).kontrollfraga is None
    assert spar.sortera(rapport("granssnitt", stammer_med_kunden="nej", kontrollfraga="  "), {}).kontrollfraga is None


def test_en_kundens_sparr_ger_kundens_atgard_och_en_okand_sparr_ingenting():
    assert "kundens_atgard" in spar.sortera(rapport("granssnitt"), {"ko_sparrar": ["mejlval"]}).spar
    # Foten är Snajps sak, inget kunden kan fylla i själv.
    assert "kundens_atgard" not in spar.sortera(rapport("granssnitt"), {"ko_sparrar": ["fot"]}).spar
    assert "kundens_atgard" not in spar.sortera(rapport("granssnitt"), {"ko_sparrar": ["okand"]}).spar


def test_ett_las_som_ar_pa_ger_inget_miljospar():
    s = spar.sortera(rapport("granssnitt"), {"las": {"LEADS_AUTOPILOT": "pa"}, "inloggning": {"google": "mojlig"}})
    assert s.spar == ("rattning",) and s.kodande_agent


def test_laget_i_fel_form_fäller_inte_sorteringen():
    for lage in (None, [], "text", {"las": "av"}, {"delas_av": "två"}, {"ko_sparrar": "avsandare"}):
        s = spar.sortera(rapport("granssnitt"), lage)
        assert s.spar == ("rattning",)


def test_spaaret_ar_alltid_ur_listan_och_skalet_ur_sitt():
    for rad in FACIT:
        s = spar.sortera(rad[2], rad[3])
        assert set(s.spar) <= set(spar.SPAR)
        assert s.skal is None or s.skal in spar.SKAL


def test_skalen_ar_eskaleringskoder():
    from app.ka.tillstand import ESKALERINGSSKAL

    assert set(spar.SKAL) <= set(ESKALERINGSSKAL)
    assert spar.SPAR_SVAR in spar.SKAL


# -- Första kontrollen ----------------------------------------------------------------


def test_forsta_kontrollen_har_en_rad_per_slag_i_arbetssattet():
    assert len(spar.FORSTA_KONTROLLEN) == 12
    assert all(spar.FORSTA_KONTROLLEN.values())


@pytest.mark.parametrize("rad,lage,slag,forst", [
    (rapport("granssnitt"), {"ko_sparrar": ["policylank"]}, "mejlen_gar_inte", "ko_sparrar"),
    (rapport("kundens_atgard"), {"ko_sparrar": ["avsandare"]}, "avsandare_saknas", "inkorg"),
    (rapport("miljo"), {"las": {"LEADS_AUTOPILOT": "av"}}, "autopiloten", "autopilot"),
    (rapport("behorighet"), {}, "listan_tom", "behorighet"),
    (rapport("sakerhet", "fraga"), {}, "hur_skyddas_data", "sakerhetssvaren"),
    (rapport("kundens_atgard"), {"inkorg_koppling": "app_losenord"}, "gmail_nekar", "inkorg"),
])
def test_forsta_kontrollen_valjs_ur_rapporten_och_laget(rad, lage, slag, forst):
    s = spar.sortera(rad, lage)
    assert s.arendeslag == slag
    assert s.las_forst[0] == forst
    assert s.las_forst == spar.FORSTA_KONTROLLEN[slag]


def test_utan_kant_slag_lases_inget_forst():
    s = spar.sortera(rapport("granssnitt"), {})
    assert s.arendeslag is None and s.las_forst == ()
