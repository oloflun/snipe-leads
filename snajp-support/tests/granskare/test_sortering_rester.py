"""Sorteringens och klassens rester (byggloggens K5 och K6, planen 2026-12-13 uppgift 2.4 och 2.5).

- Ett besked i produkten som inte namnger nästa steg blir ett systemärende till Snajp, ett
  per sida, och kunden ser ärendenumret som en händelse. Dirigenten läser sorteringens
  flagga `arende_till_snajp`. Samma läge hos två kunder ger kunden numret på samma sätt.
- En fråga i en känslig kategori (miljö, data, betalning, beslut), eller som rör en annan
  kunds data, får människans spår och inte bara svaret.
- Händelsen och aviseringen när sorteringen lämnar över säger att sorteringen lämnade
  över. Ett ärende som bara är ett svar aviseras inte per mejl.
- Första kontrollen: varje rad väljs av en regel, eller står bland raderna bara en
  människa kan välja.
- Klassen räknar bara hinder som rör ärendets sida.
- Ett ärende där kunden svarat på kontrollfrågan tas inte av dirigenten igen.

Påhittade motparter och minneslagringen: inget talar med GitHub, Claude, en modell eller
en mejlserver.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import timedelta

import pytest

from app.api.plattformsarenden import kundvy
from app.granskare import klass, spar
from app.ka import dirigent as d

from .test_miljolage import PA as PA_MILJO
from .test_miljolage import arende as arende_med_rapport
from .test_miljolage import kund
from .test_spar import rapport
from .test_spar_dirigent import FALT, NU, PA, UTAN_GRANSKARE, Prov


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def utan_paus(monkeypatch):
    from app.granskare import miljolage

    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)


async def _tva_rundor(p: Prov, settings=None):
    await p.kor(**({"settings": settings} if settings else {}))
    await p.kor(**({"settings": settings} if settings else {}))


async def _beskedets_arenden(p: Prov) -> list[dict]:
    return [a for a in await p.s.list_plattformsarenden(limit=50, kalla="system")
            if a["rapportor_user_id"] == klass.BESKEDRAPPORTOR]


def _till_snajp(arende: dict) -> list[dict]:
    return [h for h in arende["handelser"] if h["typ"] == klass.HANDELSE_TILL_SNAJP]


# -- 1. Ett besked utan nästa steg blir ett ärende till Snajp ------------------------


@pytest.mark.anyio
async def test_ett_besked_utan_nasta_steg_blir_ett_systemarende_och_kunden_ser_numret():
    p = Prov()
    a = await p.arende(rapport("granssnitt", besked_utan_nasta_steg=True))
    await _tva_rundor(p)

    [system] = await _beskedets_arenden(p)
    assert system["kalla"] == "system" and system["sida"] == FALT["sida"]
    assert all(not h["synlig_for_kund"] for h in system["handelser"])
    # Systemärendet bär inget av kundens namn eller ord.
    text = json.dumps(system, default=str)
    for kundens in ("Provbolag", "provbolag", "Test Person", "Knappen blev grå", "Tryckte på Spara"):
        assert kundens not in text, kundens

    arende = await p.s.hamta_plattformsarende(a["id"])
    [handelse] = _till_snajp(arende)
    # Kunden ser numret, och bara numret: texten runt det står på kundens språk i gränssnittet.
    assert handelse["synlig_for_kund"] is True and handelse["meddelande"] == system["nummer"]
    assert any(h["typ"] == klass.HANDELSE_TILL_SNAJP and h["meddelande"] == system["nummer"]
               for h in kundvy(arende)["handelser"])
    # Beskedet rättas i gränssnittet: kundens ärende går till den kodande agenten som förut.
    [v] = await p.varv(a["id"])
    assert v["lage"] == "kodar" and len(p.kodningar()) == 1


@pytest.mark.anyio
async def test_beskedets_systemarende_ar_ett_per_sida():
    p = Prov()
    a = await p.arende(rapport("granssnitt", besked_utan_nasta_steg=True))
    b = await p.s.skapa_plattformsarende({**FALT, "kund_workspace_id": "00000000-0000-4000-8000-0000000000cc",
                                          "kund_tenant_slug": "annat-bolag"})
    await p.s.spara_granskning(
        arende_id=b["id"], varv=None, utfall="rapport", skal=None,
        rapport=rapport("granssnitt", besked_utan_nasta_steg=True), modell="prov",
        bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
    annan = await p.s.skapa_plattformsarende({**FALT, "sida": "/dashboard/leads/utkast"})
    await p.s.spara_granskning(
        arende_id=annan["id"], varv=None, utfall="rapport", skal=None,
        rapport=rapport("granssnitt", besked_utan_nasta_steg=True), modell="prov",
        bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
    await _tva_rundor(p)

    system = await _beskedets_arenden(p)
    assert sorted(x["sida"] for x in system) == sorted([FALT["sida"], "/dashboard/leads/utkast"])
    per_sida = {x["sida"]: x["nummer"] for x in system}
    for x in (a, b, annan):
        arende = await p.s.hamta_plattformsarende(x["id"])
        # En gång per ärende, också efter två rundor.
        [handelse] = _till_snajp(arende)
        assert handelse["meddelande"] == per_sida[arende["sida"]]


@pytest.mark.anyio
async def test_utan_besked_blir_inget_arende_till_snajp():
    p = Prov()
    a = await p.arende(rapport("granssnitt"))
    await _tva_rundor(p)
    assert await _beskedets_arenden(p) == []
    assert _till_snajp(await p.s.hamta_plattformsarende(a["id"])) == []


@pytest.mark.anyio
async def test_dirigenten_laser_sorteringens_flagga(monkeypatch):
    """Det är sorteringens flagga som gör ärendet till Snajp, inte rapporten direkt."""
    riktig = spar.sortera

    def utan_flaggan(rapport_, lage=None):
        return dataclasses.replace(riktig(rapport_, lage), arende_till_snajp=False)

    monkeypatch.setattr(spar, "sortera", utan_flaggan)
    p = Prov()
    a = await p.arende(rapport("granssnitt", besked_utan_nasta_steg=True))
    await _tva_rundor(p)
    assert await _beskedets_arenden(p) == []
    assert _till_snajp(await p.s.hamta_plattformsarende(a["id"])) == []


@pytest.mark.anyio
async def test_brytaren_av_ger_inget_arende_till_snajp():
    p = Prov()
    a = await p.arende(rapport("granssnitt", besked_utan_nasta_steg=True))
    await _tva_rundor(p, settings=UTAN_GRANSKARE)
    assert await _beskedets_arenden(p) == []
    assert _till_snajp(await p.s.hamta_plattformsarende(a["id"])) == []


@pytest.mark.anyio
async def test_ett_besked_hos_ett_arende_till_en_manniska_far_ocksa_numret():
    """Autopilotens lås är av, och beskedet säger inte vad kunden ska göra: miljön går till en
    människa, och beskedet till Snajp med numret till kunden."""
    p = Prov()
    a = await p.arende(rapport("miljo", besked_utan_nasta_steg=True), lage={"las": {"LEADS_AUTOPILOT": "av"}})
    await _tva_rundor(p)
    [system] = await _beskedets_arenden(p)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and p.kodningar() == []
    assert v["bedomning"]["systemarende"] == system["nummer"]
    [handelse] = _till_snajp(await p.s.hamta_plattformsarende(a["id"]))
    assert handelse["meddelande"] == system["nummer"]


# -- 2. En fråga i en känslig kategori får människans spår ---------------------------


@pytest.mark.parametrize("kategori,sparet", [
    ("miljo", "miljo"), ("data", "data"), ("betalning", "beslut"), ("beslut", "beslut"),
    ("annan_kund", "sakerhet"),
])
def test_en_fraga_i_en_kanslig_kategori_far_manniskans_spar(kategori, sparet):
    s = spar.sortera(rapport(kategori, "fraga"), {})
    assert "svar" in s.spar and sparet in s.spar
    assert s.manniska and not s.kodande_agent and s.skal == f"spar_{sparet}"


def test_en_fraga_som_ror_en_annan_kunds_data_far_manniskans_spar():
    s = spar.sortera(rapport("granssnitt", "fraga", ror=["annan_kund"]), {})
    assert set(s.spar) == {"svar", "sakerhet"} and s.manniska and s.skal == "spar_sakerhet"


def test_en_fraga_om_sakerhet_eller_juridik_ar_fortfarande_bara_svar():
    for rad in (rapport("sakerhet", "fraga", ror=["sakerhet"]), rapport("juridik", "fraga"),
                rapport("granssnitt", "fraga")):
        s = spar.sortera(rad, {})
        assert s.spar == ("svar",) and not s.manniska


@pytest.mark.anyio
async def test_en_fraga_om_miljon_nar_en_manniska_i_dirigenten():
    p = Prov()
    a = await p.arende(rapport("miljo", "fraga"))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["eskalering"] == "spar_miljo" and p.kodningar() == []
    assert p.aviseringar == [(a["nummer"], "spar_miljo")]


# -- 3. Sorteringen lämnade över, och ett svar aviseras inte per mejl ----------------


@pytest.mark.anyio
async def test_handelsen_sager_att_sorteringen_lamnade_over():
    p = Prov()
    a = await p.arende(rapport("miljo"), lage={"las": {"LEADS_AUTOPILOT": "av"}})
    await _tva_rundor(p)
    sista = (await p.s.hamta_plattformsarende(a["id"]))["handelser"][-1]
    assert sista["meddelande"] == "Sorteringen lämnade över (spar_miljo)."
    assert "kodande agenten" not in sista["meddelande"] and sista["synlig_for_kund"] is False


@pytest.mark.anyio
async def test_ett_arende_som_bara_ar_ett_svar_aviseras_inte_per_mejl():
    p = Prov()
    a = await p.arende(rapport("granssnitt", "fraga"))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["eskalering"] == spar.SPAR_SVAR and p.aviseringar == []
    # Ärendet står ändå hos adminen, med händelsen.
    sista = (await p.s.hamta_plattformsarende(a["id"]))["handelser"][-1]
    assert sista["meddelande"] == f"Sorteringen lämnade över ({spar.SPAR_SVAR})."


@pytest.mark.anyio
async def test_aviseringen_sager_att_sorteringen_lamnade_over(monkeypatch):
    """Utan inskjuten avisering (som i drift) går sorteringens överlämning till sin egen
    avisering, och ett svar till ingen."""
    from app.notifications import prioriterat_mejl

    skickade: list[dict] = []

    async def skicka(rubrik, **falt):
        skickade.append({"rubrik": rubrik, **falt})
        return True

    monkeypatch.setattr(prioriterat_mejl, "skicka_prioriterat", skicka)
    p = Prov()
    miljo = await p.arende(rapport("miljo"), lage={"las": {"LEADS_AUTOPILOT": "av"}})
    await p.arende(rapport("granssnitt", "fraga"))
    await d.kor(p.s, p.m, settings=PA, nu=None, grind=d.las_grind(), modell=None)

    assert len(skickade) == 1, skickade
    [mejl] = skickade
    assert "Sorteringen" in mejl["rubrik"] and "kodande agenten eskalerade" not in mejl["rubrik"].lower()
    assert miljo["nummer"] in mejl["vad"] and "spar_miljo" in mejl["varfor"]
    # Mejlet bär numret och koden, aldrig kundens text.
    for kundens in ("Tryckte på Spara", "Knappen blev grå", "Test Person"):
        assert kundens not in json.dumps(mejl, ensure_ascii=False)


@pytest.mark.anyio
async def test_en_eskalering_fran_agenten_sager_fortfarande_agenten():
    """Utan sorteringen (brytaren av) eskalerar agentens eget flöde som förut."""
    p = Prov()
    a = await p.arende()
    v = await p.s.skapa_ka_varv(a["id"], varv=1)
    dirigent = d.Dirigent(p.s, p.m, nu=d.datetime.now(d.timezone.utc), avisera=p.avisera, grind=None, modell=None,
                          settings=UTAN_GRANSKARE)
    await dirigent.overga(a, v, "underlag_traff", eskalering="alltid_eskaleras")
    sista = (await p.s.hamta_plattformsarende(a["id"]))["handelser"][-1]
    assert sista["meddelande"] == "Den kodande agenten eskalerade (alltid_eskaleras)."
    assert p.aviseringar == [(a["nummer"], "alltid_eskaleras")]


# -- 4. Första kontrollen: varje rad väljs av en regel, eller bara av en människa ----


#: (rad, rapport, läget) för raderna som regler väljer ur rapporten och läget.
REGLERNA = [
    ("godkanda_ligger_kvar", rapport("granssnitt"), {"forsenade": 2}),
    ("var_hittar_jag", rapport("granssnitt", "fraga"), {}),
    ("ser_annorlunda_ut_i_mejlet",
     rapport("granssnitt", stammer_med_kunden="nej", sida="/dashboard/leads/utkast"), {}),
    ("felkoder", rapport("granssnitt", sidfel=1), {}),
    ("felkoder", rapport("backend", svarsfel=[{"metod": "GET", "vag": "/api/x", "status": 500}]), {}),
]


@pytest.mark.parametrize("slag,rad,lage", REGLERNA, ids=[r[0] for r in REGLERNA])
def test_de_tidigare_ovalda_raderna_valjs_ur_rapporten_och_laget(slag, rad, lage):
    s = spar.sortera(rad, lage)
    assert s.arendeslag == slag and s.las_forst == spar.FORSTA_KONTROLLEN[slag]


def test_varje_rad_valjs_av_en_regel_eller_bara_av_en_manniska():
    valda = {
        "mejlen_gar_inte", "gmail_nekar", "avsandare_saknas", "autopiloten", "listan_tom", "hur_skyddas_data",
        *(r[0] for r in REGLERNA),
    }
    assert valda | spar.VALJS_AV_MANNISKA == set(spar.FORSTA_KONTROLLEN)
    assert not valda & spar.VALJS_AV_MANNISKA
    assert spar.VALJS_AV_MANNISKA == {"bytt_konto_eller_doman", "tal_gar_inte_att_hitta"}


def test_en_sparr_gar_fore_de_forsenade():
    assert spar.sortera(rapport("granssnitt"), {"forsenade": 2, "ko_sparrar": ["policylank"]}).arendeslag \
        == "mejlen_gar_inte"


def test_bilden_som_stammer_ger_inte_mejlraden():
    assert spar.sortera(rapport("granssnitt", sida="/dashboard/leads/utkast"), {}).arendeslag is None


# -- 5. Klassen räknar bara hinder som rör sidan --------------------------------------


def test_hinder_som_inte_ror_sidan_ger_ingen_klass():
    lage = {"mejlval": "inget_val", "ko_sparrar": ["policylank"], "forsenade": 3,
            "inkorgar": [{"fel": True}], "las": {"LEADS_AUTOPILOT": "av"},
            "inloggning": {"google": "inte_mojlig"}}
    assert klass.nyckel("/dashboard/crm/kontakter", lage) is None
    assert klass.hinder(lage, sida="/dashboard/crm/kontakter") == ()
    # På en sida som skickar mejl rör samma hinder ärendet.
    assert klass.nyckel("/dashboard/leads/kampanjer", lage) is not None
    assert "mejlval:inget_val" in klass.hinder(lage, sida="/dashboard/leads/kampanjer")
    # Inloggningen hos leverantören rör bara mejlets, inkorgens och kalenderns sidor.
    assert "inloggning:google" not in klass.hinder(lage, sida="/dashboard/leads/kampanjer")
    assert "inloggning:google" in klass.hinder(lage, sida="/dashboard/installningar/mejl")
    # Supportåtkomstens lås rör bara säkerhetens sidor.
    sak = {"las": {"SUPPORTATKOMST_KRAVS": "av"}}
    assert klass.nyckel("/dashboard/leads", sak) is None
    assert klass.nyckel("/dashboard/installningar/sakerhet", sak) is not None
    # Databasen mot appen är sidans egen jämförelse och rör alltid sidan.
    assert klass.hinder({"behorighet": "skiljer"}, sida="/dashboard/crm") == ("behorighet",)


@pytest.mark.anyio
async def test_tva_kunder_med_olika_fel_pa_en_sida_utan_mejl_blir_ingen_klass():
    """Båda saknar mejlval, men felet är på en sida som inte skickar något: två fel, inte en klass."""
    p = Prov()
    sida = "/dashboard/crm/kontakter"
    a = await arende_med_rapport(p, {**kund(p.s, 1, mejlval=None), "sida": sida}, rapport("granssnitt"))
    b = await arende_med_rapport(p, {**kund(p.s, 2, mejlval=None), "sida": sida, "gjorde": "Sökte på ett namn."},
                                 rapport("granssnitt"))
    await p.kor(settings=PA_MILJO)
    await p.kor(settings=PA_MILJO)
    assert [x for x in await p.s.list_plattformsarenden(limit=50, kalla="system")
            if x["rapportor_user_id"] == klass.KLASSRAPPORTOR] == []
    for x in (a, b):
        [v] = await p.varv(x["id"])
        assert v["lage"] == "kodar"


@pytest.mark.anyio
async def test_samma_lage_ger_klassen_aven_nar_granskningen_blev_en_overlamning():
    """Klassen är lägets hinder, inte rapportens: blev granskningen en överlämning (ingen
    rapport, sorteringen oklar) är två kunder med samma läge fortfarande ett systemärende."""
    p = Prov()
    for nr in (1, 2):
        x = await p.s.skapa_plattformsarende(kund(p.s, nr, mejlval=None))
        await p.s.spara_granskning(
            arende_id=x["id"], varv=None, utfall="overlamning", skal="fangsten_foll", rapport={}, modell=None,
            bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
    await p.kor(settings=PA_MILJO)
    await p.kor(settings=PA_MILJO)
    system = [x for x in await p.s.list_plattformsarenden(limit=50, kalla="system")
              if x["rapportor_user_id"] == klass.KLASSRAPPORTOR]
    assert len(system) == 1 and p.kodningar() == []


# -- 6. Kundens svar på kontrollfrågan tas inte av dirigenten igen -------------------


@pytest.mark.anyio
async def test_ett_arende_dar_kunden_svarat_pa_kontrollfragan_gar_till_en_manniska():
    fraga = "Var såg du texten: i mejlet du fick, i utkastet eller i ett testmejl?"
    p = Prov()
    a = await p.arende(rapport("granssnitt", stammer_med_kunden="nej", kontrollfraga=fraga))
    await p.kor()
    # Kundens svar, som vägen /svar skriver det: tillbaka till undersoks.
    await p.s.andra_plattformsarende(
        a["id"], status="undersoks", kraver_status=("behover_mer",),
        handelse={"typ": "kundsvar", "meddelande": "I utkastet.", "synlig_for_kund": True, "aktor": "kund"})
    await _tva_rundor(p)
    assert await p.varv(a["id"]) == [] and p.kodningar() == []
    assert (await p.s.hamta_plattformsarende(a["id"]))["status"] == "undersoks"


def test_klassens_systemarende_tas_aldrig_av_dirigenten():
    assert "system" not in d.KUNDINGANGAR


# -- 7. Samma läge hos två kunder: kunden får också systemärendets nummer ------------
# Dirigentens beslut 2026-12-14 (byggloggens K5, planens rad om överlämningen): i klassfallet
# får kunden numret som samma kundsynliga händelse som för beskedet, `till_snajp` med bara
# numret. Klassens interna händelse står kvar för adminen.


@pytest.mark.anyio
async def test_samma_lage_hos_tva_kunder_ger_varje_kund_systemarendets_nummer():
    p = Prov()
    a = await arende_med_rapport(p, kund(p.s, 1, mejlval=None), rapport("granssnitt"))
    b = await arende_med_rapport(p, kund(p.s, 2, mejlval=None), rapport("granssnitt"))
    await p.kor(settings=PA_MILJO)
    await p.kor(settings=PA_MILJO)
    [system] = [x for x in await p.s.list_plattformsarenden(limit=50, kalla="system")
                if x["rapportor_user_id"] == klass.KLASSRAPPORTOR]
    for x in (a, b):
        arende = await p.s.hamta_plattformsarende(x["id"])
        # En gång, också efter två rundor, och bara numret.
        [handelse] = _till_snajp(arende)
        assert handelse["synlig_for_kund"] is True and handelse["meddelande"] == system["nummer"]
        assert any(h["typ"] == klass.HANDELSE_TILL_SNAJP and h["meddelande"] == system["nummer"]
                   for h in kundvy(arende)["handelser"])
        # Klassens interna händelse finns kvar och syns inte för kunden.
        [intern] = [h for h in arende["handelser"] if h["typ"] == klass.HANDELSE]
        assert intern["synlig_for_kund"] is False
        assert not any(h["typ"] == klass.HANDELSE for h in kundvy(arende)["handelser"])


@pytest.mark.anyio
async def test_samma_lage_och_ett_besked_ger_kunden_bada_numren():
    p = Prov()
    rad = rapport("granssnitt", besked_utan_nasta_steg=True)
    a = await arende_med_rapport(p, kund(p.s, 1, mejlval=None), rad)
    await arende_med_rapport(p, kund(p.s, 2, mejlval=None), rad)
    await p.kor(settings=PA_MILJO)
    await p.kor(settings=PA_MILJO)
    system = {x["rapportor_user_id"]: x["nummer"] for x in await p.s.list_plattformsarenden(limit=50, kalla="system")}
    numren = sorted(h["meddelande"] for h in _till_snajp(await p.s.hamta_plattformsarende(a["id"])))
    assert numren == sorted([system[klass.KLASSRAPPORTOR], system[klass.BESKEDRAPPORTOR]])


def test_beskedets_nyckel_ar_sidan_med_skalet_dar_nyckeln_byggs():
    """Ett systemärende per sida (dirigentens beslut 2026-12-14): skälet står vid nyckeln."""
    import inspect

    kallan = inspect.getsource(klass.beskedets_nyckel)
    assert "ett per sida" in kallan.lower() and "#" in kallan
    assert klass.beskedets_nyckel("/a") == klass.beskedets_nyckel("/a") != klass.beskedets_nyckel("/b")
