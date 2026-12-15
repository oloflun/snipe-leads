"""Målgruppsgrinden, nyckeltalssignalerna och behovsraden (Sebbe 2026-12-15).

Riktiga bolagssidor hos allabolag, hämtade 2026-12-15 och kapade till bolagsnivå
(tests/leads/fixtures/allabolag_bolagssidor_2026-12-15.json): SR Energy AB (fallet som
startade arbetet), Account i Mölndal AB (litet bolag med ägarens holdingbolag) och
Stena Adactum AB (SR Energys ägare). SNI-koderna i de syntetiska fallen är sedda i
allabolags data samma dag. Inga nät, inga modellanrop.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest

from app.leads import malgruppsgrind as g
from app.leads import nyckeltal as n
from app.leads.bedomning import bedom, behovsmotivering
from app.leads.profil import PRODUKTMATCH, kundval
from app.leads.rangpoang import FLAGGTAK, rangpoang
from app.leads.sources import allabolag
from app.leads.sources.allabolag import tolka_bolagssida_data

FIXTUR = Path(__file__).parent / "fixtures" / "allabolag_bolagssidor_2026-12-15.json"
SIDOR = {k: tolka_bolagssida_data(v) for k, v in json.loads(FIXTUR.read_text(encoding="utf-8")).items()}
SR_ENERGY, ACCOUNT, STENA_ADACTUM = SIDOR["5567119549"], SIDOR["5564777083"], SIDOR["5566278155"]
KONFIG = g.normalisera({"aktiv": True})


def _bolag(sni: list[str], *, anstallda: int | None = 8, koncern: dict | None = None, **extra) -> dict:
    return {
        "orgnr": "559000-0000", "namn": "Exempel AB", "anstallda": anstallda, "anstallda_intervall": None,
        "sni": [{"kod": k, "titel": ""} for k in sni], "koncern": koncern, "agare_bolag": [],
        "registrerad": None, "handelser": [], "bokslut": [], **extra,
    }


# -- Grinden ----------------------------------------------------------------------


def test_sr_energy_falls_pa_bransch_koncern_och_agare():
    utslag = g.prova(SR_ENERGY, KONFIG, agare=[{**STENA_ADACTUM, "namn": "Stena Adactum AB"}])
    assert utslag.fallt
    text = utslag.text()
    assert "SNI 35.120" in text
    assert "ingår i koncern (17 bolag)" in text
    assert "ägs av Stena Adactum AB" in text
    # 29 anställda är under 50: det är inte storleken som fäller SR Energy.
    assert "anställda" not in text


def test_sr_energy_falls_aven_utan_agaruppslaget():
    """Ägarlistan är ofullständig och kan saknas: bransch och koncern räcker."""
    assert g.prova(SR_ENERGY, KONFIG).fallt


def test_litet_bolag_med_agarens_holdingbolag_slapps():
    """Account i Mölndal AB: 4 anställda, koncern på 2 bolag under ägarens holding."""
    utslag = g.prova(ACCOUNT, KONFIG)
    assert not utslag.fallt and utslag.flaggor == []


@pytest.mark.parametrize(
    "bransch, sni",
    [
        ("reklambyrå", "73.111"),
        ("IT-konsult", "62.201"),
        ("installatör (el)", "43.210"),
        ("e-handel", "47.123"),
        ("SaaS / programvara", "62.100"),
        ("hantverk (måleri)", "43.341"),
        ("tjänsteföretag (lokalvård)", "81.210"),
        ("redovisningsbyrå", "69.201"),
        ("försäkringsmäklare (säljdriven, 66.2)", "66.220"),
    ],
)
def test_saljdrivna_branscher_slapps(bransch, sni):
    utslag = g.prova(_bolag([sni]), KONFIG)
    assert not utslag.fallt, (bransch, utslag.text())


@pytest.mark.parametrize(
    "sni",
    ["35.110", "35.140", "35.300", "64.212", "64.994", "65.120", "65.300", "66.190", "66.301",
     "68.204", "70.100", "93.120", "94.112", "94.990"],
)
def test_icke_saljdrivna_huvudbranscher_falls(sni):
    utslag = g.prova(_bolag([sni]), KONFIG)
    assert utslag.fallt and f"SNI {sni}" in utslag.text()


def test_bara_huvudbranschen_raknas():
    """Enermont AB (elinstallationer) har 64.994 som andra kod."""
    assert not g.prova(_bolag(["43.210", "64.994"]), KONFIG).fallt


def test_storlek():
    assert "över 50 anställda (51)" in g.prova(_bolag(["43.210"], anstallda=51), KONFIG).text()
    assert not g.prova(_bolag(["43.210"], anstallda=50), KONFIG).fallt
    stort = _bolag(["43.210"], anstallda=None, anstallda_intervall=(200, 499))
    assert "över 50 anställda (200–499)" in g.prova(stort, KONFIG).text()
    litet = _bolag(["43.210"], anstallda=None, anstallda_intervall=(1, 4))
    assert g.prova(litet, KONFIG).flaggor == []
    oklart = _bolag(["43.210"], anstallda=None, anstallda_intervall=(50, 99))
    utslag = g.prova(oklart, KONFIG)
    assert not utslag.fallt and utslag.flaggor == [g.OKAND_STORLEK]


def test_koncern_och_utlandskt_moderbolag():
    tre = {"antal_bolag": 3, "moderbolag": "Ägarens Holding AB", "moderbolag_land": "SE"}
    assert not g.prova(_bolag(["62.201"], koncern=tre), KONFIG).fallt
    sex = {"antal_bolag": 6, "moderbolag": "X AB", "moderbolag_land": "SE"}
    assert "ingår i koncern (6 bolag)" in g.prova(_bolag(["62.201"], koncern=sex), KONFIG).text()
    utland = {"antal_bolag": 2, "moderbolag": "Parent GmbH", "moderbolag_land": "DE"}
    assert "utländskt moderbolag (Parent GmbH)" in g.prova(_bolag(["62.201"], koncern=utland), KONFIG).text()


def test_agarens_holdingbolag_faller_inte_men_fondagare_gor():
    holding = _bolag(["64.212"], koncern={"antal_bolag": 2})
    assert not g.prova(_bolag(["43.210"]), KONFIG, agare=[{**holding, "namn": "Ägarens Holding AB"}]).fallt
    fond = _bolag(["66.301"])
    assert "ägs av Fonden AB (fondförvaltare" in g.prova(
        _bolag(["43.210"]), KONFIG, agare=[{**fond, "namn": "Fonden AB"}]
    ).text()


def test_okand_data_flaggas_och_faller_inte():
    utslag = g.prova(None, KONFIG, kandidat={"anstallda": 7})
    assert not utslag.fallt and utslag.flaggor == [g.OKANT_AGANDE]
    utslag = g.prova(None, KONFIG, kandidat={})
    assert utslag.flaggor == [g.OKAND_STORLEK, g.OKANT_AGANDE]


def test_konfigurerbara_granser():
    konf = g.normalisera({"aktiv": True, "anstallda_max": 30, "koncern_max_bolag": 20})
    assert "över 30 anställda (31)" in g.prova(_bolag(["43.210"], anstallda=31), konf).text()
    assert not g.prova(_bolag(["43.210"], koncern={"antal_bolag": 17}), konf).fallt


def test_grinden_ar_av_som_standard_och_per_kund():
    """Multi-tenant: en kund utan kundvalet får varken grind eller signaler."""
    assert g.normalisera(None) is None and g.normalisera({"aktiv": False}) is None
    assert "malgruppsgrind" not in kundval({}) and "nyckeltalssignaler" not in kundval({})
    val = kundval({"malgruppsgrind": {"aktiv": True}, "nyckeltalssignaler": True})
    assert val["malgruppsgrind"]["anstallda_max"] == 50 and val["nyckeltalssignaler"] is True


def test_prova_bolag_slar_upp_agaren(monkeypatch):
    async def sida(orgnr):
        return SIDOR.get("".join(t for t in str(orgnr) if t.isdigit()))

    monkeypatch.setattr(allabolag, "bolagssida", sida)
    utslag, fakta = asyncio.run(g.prova_bolag("556711-9549", KONFIG))
    assert fakta["namn"] == "SR Energy AB"
    assert "ägs av Stena Adactum AB" in utslag.text()


def test_bolagssidan_bar_aldrig_personer():
    c = {
        "orgnr": "5590000000", "name": "Exempel AB", "numberOfEmployees": "3",
        "roles": {"roleGroups": [{"roles": [{"name": "Anna Person", "role": "Ledamot"}]}]},
        "shareholders": [{"name": "Anna Person", "companyId": "19800101-1234"},
                         {"name": "Holding AB", "companyId": "5591111111"}],
    }
    ut = tolka_bolagssida_data(c)
    assert "Anna Person" not in json.dumps(ut, ensure_ascii=False)
    assert ut["agare_bolag"] == [{"namn": "Holding AB", "orgnr": "5591111111"}]


# -- Nyckeltalen --------------------------------------------------------------------


def _bokslut(slut: str, **v) -> dict:
    return {"period_slut": slut, "langd": 12, **v}


def test_minskad_omsattning_och_pressad_ekonomi_ar_signaler():
    fakta = _bolag(["43.210"], bokslut=[
        _bokslut("2025-12-31", omsattning_tkr=4200, anstallda=6, arets_resultat_tkr=-150, vinstmarginal=-3.0,
                 kassalikviditet=80, resultat_efn_tkr=-140),
        _bokslut("2024-12-31", omsattning_tkr=5000, anstallda=6, arets_resultat_tkr=200, vinstmarginal=4.5,
                 kassalikviditet=120, resultat_efn_tkr=210),
    ])
    sig = {s.typ: s.text for s in n.signaler(fakta, idag=date(2026, 12, 15))}
    assert sig["omsattning_minskar"] == "Omsättningen minskade 16 % till 4,2 Mkr (bokslut 2025-12 mot 2024-12)."
    assert "förlust på 150 tkr" in sig["forlust"]
    assert "från 4,5 % till -3,0 %" in sig["vinstmarginal_sjunker"]
    assert "80 %" in sig["anstrangd_likviditet"]


def test_tillvaxt_utan_nyanstallning_och_okade_anstallda():
    utan = _bolag(["62.201"], bokslut=[
        _bokslut("2025-12-31", omsattning_tkr=6600, anstallda=5),
        _bokslut("2024-12-31", omsattning_tkr=5500, anstallda=5),
    ])
    assert [s.typ for s in n.signaler(utan, idag=date(2026, 12, 15))] == ["tillvaxt_utan_nyanstallning"]
    med = _bolag(["62.201"], bokslut=[
        _bokslut("2025-12-31", omsattning_tkr=6600, anstallda=8),
        _bokslut("2024-12-31", omsattning_tkr=5500, anstallda=5),
    ])
    assert {s.typ for s in n.signaler(med, idag=date(2026, 12, 15))} == {"omsattning_okar", "anstallda_okar"}


def test_ny_adress_ar_en_signal_om_nya_lokaler():
    """Telecom Buddy: nya lokaler betyder nya abonnemang."""
    fakta = _bolag(["43.210"], handelser=[{"typ": "CONTACT_ADDRESS", "datum": "2026-09-01"},
                                         {"typ": "CONTACT_PHONE", "datum": "2026-10-01"}])
    sig = n.signaler(fakta, idag=date(2026, 12, 15))
    assert [s.typ for s in sig] == ["adressandring"] and "nya lokaler" in sig[0].text
    gammal = _bolag(["43.210"], handelser=[{"typ": "DOMICILE", "datum": "2024-01-01"}])
    assert n.signaler(gammal, idag=date(2026, 12, 15)) == []


def test_bara_tolvmanadersbokslut_jamfors():
    fakta = _bolag(["43.210"], bokslut=[
        {"period_slut": "2025-12-31", "langd": 6, "omsattning_tkr": 1000},
        _bokslut("2025-06-30", omsattning_tkr=3000),
    ])
    assert n.signaler(fakta, idag=date(2026, 12, 15)) == []


def test_sr_energys_riktiga_bokslut():
    sig = {s.typ for s in n.signaler(SR_ENERGY, idag=date(2026, 12, 15))}
    assert sig == {"forlust", "vinstmarginal_sjunker", "anstrangd_likviditet"}
    assert n.signaler(ACCOUNT, idag=date(2026, 12, 15)) == []


# -- Bedömningen under grinden --------------------------------------------------------

PROFIL = {"malgruppsgrind": KONFIG, "behov": "Säljer till nya kunder eller har kundärenden"}
KORPUS = "Vi är en elfirma i Mölndal som tar nya uppdrag varje vecka. Ring oss för offert."
KALLA = "https://www.elfirman.se/om-oss"


def _fynd(**kp) -> dict:
    return {"bedomningar": [{"kriterie_id": PRODUKTMATCH, "utslag": "ja", "resonemang": "Elfirman lever på nya uppdrag.",
                             "belagg": [{"url": KALLA, "citat": "tar nya uppdrag varje vecka"}], **kp}],
            "motivering": "Modellens text."}


def test_behovssignal_ger_motivering_med_behov_signal_och_kalla():
    ut = bedom(PROFIL, _fynd(behov_typ="forsaljning"), korpus=KORPUS)
    assert ut["qualified"] is True
    assert ut["motivering"] == (
        "Försäljning: Elfirman lever på nya uppdrag. Signal: ”tar nya uppdrag varje vecka” (elfirman.se/om-oss)."
    )
    assert behovsmotivering(next(r for r in ut["score_breakdown"] if r["nyckel"] == PRODUKTMATCH))


def test_utan_behovstyp_och_utan_behov_i_texten_kvalificeras_inte():
    fynd = _fynd(resonemang="Bolaget är verksamt.", belagg=[{"url": KALLA, "citat": "Vi är en elfirma i Mölndal"}])
    ut = bedom(PROFIL, fynd, korpus=KORPUS)
    assert ut["qualified"] is False and ut["niva"] == "C"
    assert any("ingen behovssignal" in d for d in ut["disqualifiers"])


# Första hela körningen med grinden (development 2026-12-15): 17 av 29 bolag med
# ett belagt "ja" fälldes för att typen inte stod exakt "forsaljning".
@pytest.mark.parametrize("kp", [
    {"behov_typ": "försäljning"},
    {"behov_typ": "Försäljning/kundtillväxt"},
    {"behovstyp": "forsaljning"},
    {},  # utan typ: "lever på nya uppdrag" i modellens mening räcker
])
def test_behovstypen_lases_som_modellen_skriver_den(kp):
    ut = bedom(PROFIL, _fynd(**kp), korpus=KORPUS)
    assert ut["qualified"] is True
    assert ut["motivering"].startswith("Försäljning: ")


def test_kundhantering_laggs_ur_ordet_och_ur_meningen():
    from app.leads.bedomning import behovstyp_ur

    assert behovstyp_ur({"behov_typ": "Kundtjänst och support"}) == "kundhantering"
    assert behovstyp_ur({"resonemang": "Har ett stort ärendeflöde med bokningar."}) == "kundhantering"
    assert behovstyp_ur({"resonemang": "Bolaget är verksamt."}) is None


def test_obelagd_behovssignal_kvalificeras_inte():
    fynd = _fynd(behov_typ="kundhantering", belagg=[{"url": KALLA, "citat": "står inte i materialet"}])
    ut = bedom(PROFIL, fynd, korpus=KORPUS)
    assert ut["qualified"] is False and any("ingen behovssignal" in d for d in ut["disqualifiers"])


def test_grindens_utslag_faller_utan_modellens_svar():
    utslag = g.prova(SR_ENERGY, KONFIG)
    ut = bedom(PROFIL, {}, korpus=KORPUS, malgrupp=utslag)
    assert ut["niva"] == "C" and ut["motivering"].startswith("Målgrupp: SNI 35.120")


def test_okand_storlek_ger_flagga_hogst_b_och_lag_rang():
    utslag = g.prova(None, KONFIG, kandidat={})
    profil = {**PROFIL, "kriterier": [{"id": "k1", "text": "Tar uppdrag", "krav": "maste", "vikt": 3}]}
    fynd = _fynd(behov_typ="forsaljning")
    fynd["bedomningar"].append({"kriterie_id": "k1", "utslag": "ja", "resonemang": "ok",
                                "belagg": [{"url": KALLA, "citat": "Ring oss för offert"}]})
    utan = bedom(profil, fynd, korpus=KORPUS)
    med = bedom(profil, fynd, korpus=KORPUS, malgrupp=utslag)
    assert utan["niva"] == "A" and med["niva"] == "B" and med["qualified"] is True
    rad = next(r for r in med["score_breakdown"] if r.get("flagga"))
    assert rad["flagga"] == "okand_storlek_agande" and rad["utfall"] == "okänd"
    assert "Flagga: okänd storlek/okänt ägande." in med["motivering"]
    stark = {"jev": {"triage": {"fit": 3}}, "contact_email": "info@x.se", "signaler": ["a", "b"],
             "score_breakdown": med["score_breakdown"]}
    assert rangpoang(stark) <= FLAGGTAK < rangpoang({**stark, "score_breakdown": utan["score_breakdown"]})


def test_utan_grind_ar_bedomningen_som_forut():
    """Andra kunder: produktmatchningen skriver som förut och behovstypen krävs inte."""
    ut = bedom({"behov": "x"}, _fynd(), korpus=KORPUS)
    assert ut["qualified"] is True and not ut["motivering"].startswith("Försäljning")
    nej = bedom({}, {"bedomningar": []}, korpus=KORPUS)
    assert any("Ingen belagd koppling" in d for d in nej["disqualifiers"])


def test_modellens_omskrivna_signaler_stryks():
    matta = [
        "Antalet anställda ökade från 5 till 8 (bokslut 2026-08 mot 2025-08).",
        "Bolaget registrerade en ny adress 2026-09-14, vilket kan betyda nya lokaler.",
    ]
    modellens = [
        "Antalet anställda ökade från 5 till 8 enligt bokslutet för augusti 2026.",
        "Bolaget registrerade en ny adress 2026-09-14.",
        "Aktiv marknadsföring av ställningslösningar på webben",
        "Vann ett ramavtal med 3 kommuner 2026",
    ]
    assert n.utan_dubbletter(matta, modellens) == [
        *matta, "Aktiv marknadsföring av ställningslösningar på webben", "Vann ett ramavtal med 3 kommuner 2026",
    ]


def test_orimlig_okning_skrivs_som_fran_till_och_minusresultat_som_forlust():
    # Andra hela körningen med grinden (development 2026-12-15): "ökade 19326 %"
    # och "minskade 101 % till -9 tkr".
    fakta = _bolag(["43.210"], bokslut=[
        _bokslut("2025-12-31", omsattning_tkr=15500, anstallda=29, resultat_efn_tkr=-9),
        _bokslut("2024-12-31", omsattning_tkr=80, anstallda=20, resultat_efn_tkr=900),
    ])
    text = [s.text for s in n.signaler(fakta, idag=date(2026, 12, 15))]
    assert "Omsättningen ökade från 80 tkr till 15,5 Mkr (bokslut 2025-12 mot 2024-12)." in text
    assert ("Resultatet efter finansnetto gick från 900 tkr till en förlust på 9 tkr "
            "(bokslut 2025-12 mot 2024-12).") in text
    assert not any("%" in t and "Omsättningen" in t for t in text)
