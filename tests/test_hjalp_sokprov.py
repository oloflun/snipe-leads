"""scripts/hjalp_sokprov.py: det lokala provet av hjälpens sökning.

Provet efterbildar sökningen i app/storage/postgres.py. Testet håller de två
sakerna som gör efterbildningen värd något: att den vägrar köra när källan har
ändrats, och att domen över en fråga (träff, miss, bräcklig) räknas rätt. Själva
sökningen prövas mot en riktig Postgres i CI-jobbet `databas`.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT / "scripts"))

import hjalp_sokprov  # noqa: E402

CRM, KLASSISK = hjalp_sokprov.snajp_hjalp.CRM, hjalp_sokprov.snajp_hjalp.KLASSISK
_UTKAST = "Snajp CRM: så godkänner du ett utkast"
_KOR = "Snajp CRM: så kör du Iris"
_LISTOR = "Snajp CRM: Listor, beställ, importera och er kundlista"
_SAMTAL = "Snajp CRM: Samtal, återkopplingen och ringlistan"


def test_efterbildningen_stammer_med_kallan_i_dag():
    assert hjalp_sokprov.kontrollera_kallan() == []
    assert hjalp_sokprov._tak() == (8, 3)


def test_en_andrad_sokning_falls_i_stallet_for_att_ge_ett_falskt_gront(monkeypatch):
    monkeypatch.setattr(hjalp_sokprov, "_KALLANS_DELAR", (*hjalp_sokprov._KALLANS_DELAR, "ts_rank_cd(k.search_tsv"))
    fel = hjalp_sokprov.kontrollera_kallan()
    assert len(fel) == 1 and "ts_rank_cd" in fel[0]


def test_sokfragan_far_sidans_namn_nar_det_pekar_ut_ett_amne():
    assert hjalp_sokprov.sokfraga("/dashboard/leads/utkast", "Hur godkänner jag det här?") == (CRM, "Hur godkänner jag det här? Utkast")
    # Namnet läggs inte till två gånger, och en översikt pekar inte ut något ämne.
    assert hjalp_sokprov.sokfraga("/dashboard/leads/utkast", "Var är mina utkast?") == (CRM, "Var är mina utkast?")
    assert hjalp_sokprov.sokfraga("/dashboard/leads", "Hur kör jag Iris?") == (CRM, "Hur kör jag Iris?")
    # De gamla /crm-adresserna ger samma sida; den äldre arbetsytan känns bara igen på /settings (steg 7).
    assert hjalp_sokprov.sokfraga("/crm/iris/utkast", "Var är mina utkast?") == (CRM, "Var är mina utkast?")
    assert hjalp_sokprov.sokfraga("/settings/leads", "Hur kör jag Iris?")[0] == KLASSISK


def test_domen_over_en_fraga():
    tak = {"urvalstak": 8, "soktak": 3}
    rader = [(_KOR, 0.09), ("Så kör du Iris", 0.08), (_UTKAST, 0.07), (_LISTOR, 0.06), (_SAMTAL, 0.05)]
    # Arbetsytans artikel räknas inte bland de tre i Snajp CRM.
    assert hjalp_sokprov.utfall(rader, CRM, _LISTOR, **tak) == ("ok", "plats 3")
    assert hjalp_sokprov.utfall(rader, CRM, _SAMTAL, **tak)[0] == "miss"
    # Utan känt gränssnitt döljs ingenting, och då är Listor den fjärde.
    assert hjalp_sokprov.utfall(rader, None, _LISTOR, **tak)[0] == "miss"
    # Delad rang med den första som föll utanför: träffen kan bli en miss i CI.
    delad = [(_KOR, 0.09), (_UTKAST, 0.07), (_LISTOR, 0.05), (_SAMTAL, 0.05)]
    dom, varfor = hjalp_sokprov.utfall(delad, CRM, _LISTOR, **tak)
    assert dom == "bracklig" and _SAMTAL in varfor
    # Och delad rang med den första som inte ens hämtades.
    manga = [(f"Egen artikel {i}", 0.09) for i in range(7)] + [(_LISTOR, 0.05), (_SAMTAL, 0.05)]
    assert hjalp_sokprov.utfall(manga, CRM, _LISTOR, urvalstak=8, soktak=8)[0] == "bracklig"
    # En artikel som föll utanför de hämtade är en miss, hur många som än döljs sedan.
    assert hjalp_sokprov.utfall(manga, CRM, _SAMTAL, urvalstak=8, soktak=8)[0] == "miss"


def test_vagprovet_haller_facit_och_artiklarna_utan_databas():
    """Fas 7: ett svar med en väg som inte står i funktionsgrafen fälls (VAGFACIT i sokfragor.py)."""
    assert hjalp_sokprov.vagprov() == []
    assert any(not h for _, h in hjalp_sokprov.VAGFACIT)


def test_vagprovet_faller_ett_svar_med_en_vag_ur_minnet(monkeypatch):
    monkeypatch.setattr(hjalp_sokprov, "VAGFACIT", [("Kundlistan står under Admin › Kunder.", True)])
    fel = hjalp_sokprov.vagprov()
    assert len(fel) == 1 and "Admin › Kunder" in fel[0]


# --- Samtalsfacit (fas 7: samtalsreglerna och svarets ordning) ----------------------------------
def test_samtalsprovet_haller_facit_utan_databas():
    assert hjalp_sokprov.samtalsprov() == []


def test_facit_tacker_varje_arende_med_fas_7_och_veckans_fyra_fragor():
    rader = hjalp_sokprov.SAMTALSFACIT
    assert {r["arende"] for r in rader} == set(hjalp_sokprov.FAS7_ARENDEN)
    assert {"google", "var_texten", "sidofaltet", "inkorgen"} <= {r.get("kontrollfraga") for r in rader}
    # Svarets ordning prövas åt båda hållen: frågan först, och klickvägen först när kunden häver stoppet.
    assert {kod for *_, kod in hjalp_sokprov.SAMTALSFACIT_FEL} >= {"fraga_inte_forst", "klickvag_inte_forst"}


def test_facits_rader_med_artikel_provas_ocksa_i_sokningen():
    for rad in hjalp_sokprov.SAMTALSFACIT:
        if rad.get("artikel") and rad["lage"].get("roll") != "plattformsadmin":
            assert (rad["sida"], rad["fraga"], rad["artikel"]) in hjalp_sokprov.HJALPFRAGOR


def _rad(arende: str, **byt) -> dict:
    return {**next(r for r in hjalp_sokprov.SAMTALSFACIT if r["arende"] == arende), **byt}


def test_samtalsprovet_faller_ett_svar_med_fragan_sist(monkeypatch):
    rad = _rad("Ä10")
    rad["svar"] = rad["svar"].replace("{fraga} ", "") + " {fraga}"
    monkeypatch.setattr(hjalp_sokprov, "SAMTALSFACIT", [rad])
    fel = hjalp_sokprov.samtalsprov()
    assert any("Ä10" in f and "fraga_inte_forst" in f for f in fel), fel


def test_samtalsprovet_faller_ett_belagg_som_agenten_inte_far(monkeypatch):
    rad = _rad("Ä12", belagg=("inom en timme",), svar="Ja, inom en timme byts signaturen i utkasten som står i kö.")
    monkeypatch.setattr(hjalp_sokprov, "SAMTALSFACIT", [rad])
    fel = hjalp_sokprov.samtalsprov()
    assert any("inom en timme" in f for f in fel), fel


def test_samtalsprovet_faller_en_artikel_som_kunden_inte_far_se(monkeypatch):
    rad = _rad("Ä1", lage={"roll": "agare", "vy": "kund"}, artikel="Snajp CRM: kundbesöket, att titta som kunden",
               belagg=(), svar="Ett kundbesök är skrivskyddat.")
    monkeypatch.setattr(hjalp_sokprov, "SAMTALSFACIT", [rad])
    fel = hjalp_sokprov.samtalsprov()
    assert any("urvalet" in f for f in fel), fel


def test_samtalsprovet_faller_ett_fel_svar_som_slapps(monkeypatch):
    monkeypatch.setattr(hjalp_sokprov, "SAMTALSFACIT_FEL", [("Ä13", "Det skyddas väl.", {}, "ursakt")])
    fel = hjalp_sokprov.samtalsprov()
    assert any("Ä13" in f and "ursakt" in f for f in fel), fel
