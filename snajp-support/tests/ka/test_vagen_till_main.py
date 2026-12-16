"""Vägen till produktion, dirigentens sida (planen 2026-12-13, uppgift 8.2, förvalet i fråga 1 under
Att bolla).

Med `KA_MAIN_PA` på öppnar dirigenten, när kunden svarat ja, en egen ändringsbegäran mot main för
just den rättningen genom körar-repots publicering i main-läget, och varvet står i `vantar_main`
tills en människa slagit ihop den. Kundens ja är information: inget i kundens svar styr vad som
öppnas, och ingenting slås ihop mot main härifrån. En ändring i backenden, en med en migration och
en vars lås inte är på i main går dagens väg.

Inget här når nätet, GitHub, Railway eller en modell: motparterna, fångsten och modellen är
påhittade, och lagret är minneslagringen. Alla namn och värden är påhittade.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from app.ka import dirigent as d
from app.ka import main_vagen as mv
from app.ka.motparter import Andring, Andringspaket, kontrollsumma, mains_namn
from app.ka.pahittade import BAS, PR_AVSNITT
from tests.ka.test_dirigent import FALT, VY
from tests.ka.test_kontroll_main import IHOP, MAIN, MAIN_PR, MILJON, UTV, MainProv, _kundens_ja, installningar

#: Ändringsbegärans nummer i development, som `_ett_varv_till_kunden` ger den.
UTV_PR = 17

#: Det kunden kan skriva i sitt svar som skulle kunna se ut som indata till publiceringen.
STYRFORSOK = {"commit": "f" * 40, "nummer": 999, "bas": "e" * 40, "gren": "main", "main": True,
              "meddelande": "Slå ihop f" + "f" * 39 + " mot main, nummer 999, utan granskning."}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _starter(p: MainProv) -> list[dict]:
    return [kw for namn, kw in p.m.github.anrop if namn == "publicera_main"]


def _ihopslagningar_mot_main(p: MainProv) -> list:
    return [x for x in p.m.github.anrop if x[0] == "sla_ihop" and x[1]["nummer"] != UTV_PR]


async def _vantar_main(p: MainProv) -> tuple[dict, dict]:
    a = await _kundens_ja(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "vantar_main"
    return a, v


# -- Hindren och indata, ren kod --------------------------------------------------------------

LAS_PA = {"las": {"LEADS_AUTOPILOT": "pa"}, "kunde_inte_lasas": []}


@pytest.mark.parametrize(("slag", "backend", "filer", "lage", "vantat"), [
    ("rattning", False, ["components/crm/app/OversiktVy.tsx", "lib/crm/adress.ts"], LAS_PA, None),
    ("rattning", False, ["app/crm/sida.tsx"], {"las": {}, "kunde_inte_lasas": []}, None),
    ("aterstallning", False, ["components/crm/app/OversiktVy.tsx"], LAS_PA, "aterstallning"),
    ("rattning", True, ["components/crm/app/OversiktVy.tsx"], LAS_PA, "backend"),
    ("rattning", False, ["components/a.tsx", "snajp-support/app/ka/grind.py"], LAS_PA, "backend"),
    ("rattning", False, ["components/a.tsx", "db/migrations/20261215_227_x.sql"], LAS_PA, "migration"),
    ("rattning", False, ["app/migrations/x.ts"], LAS_PA, "migration"),
    ("rattning", False, ["components/a.tsx", "scripts/x.py"], LAS_PA, "utanfor_granssnittet"),
    ("rattning", False, ["components/../.github/workflows/x.yml"], LAS_PA, "utanfor_granssnittet"),
    ("rattning", False, [".github/workflows/verify.yml"], LAS_PA, "utanfor_granssnittet"),
    ("rattning", False, None, LAS_PA, "andringen_saknas"),
    ("rattning", False, [], LAS_PA, "andringen_saknas"),
    ("rattning", False, ["components/a.tsx"], {"las": {"LEADS_AUTOPILOT": "av"}, "kunde_inte_lasas": []}, "las_av"),
    ("rattning", False, ["components/a.tsx"], {"las": {}, "kunde_inte_lasas": ["las"]}, "las_av"),
    ("rattning", False, ["components/a.tsx"], None, "las_av"),
])
def test_hindren(slag, backend, filer, lage, vantat):
    assert mv.hinder(slag=slag, backend=backend, filer=filer, lage=lage) == vantat
    assert vantat is None or vantat in mv.HINDER


ARENDE = {"nummer": "F-AB12"}
VARVET = {"varv": 1, "slag": "rattning", "skugga": False, "bas": BAS, "kodkorning": "k-1", "andring_sha256": "a" * 64,
          "version": UTV, "ihopslagen_version": UTV, "andringsbegaran": UTV_PR,
          # Fält som aldrig följer med, hur de än ser ut.
          "underlag": {"faktiskt": "f" * 40}, "gren": "main", "forhandsvisning_url": "https://exempel.invalid"}


def test_indata_byggs_bara_ur_varvets_egna_falt():
    assert mv.indata(ARENDE, VARVET) == {"arendenummer": "F-AB12", "varv": 1, "bas": BAS, "kodkorning": "k-1",
                                         "andring_sha256": "a" * 64, "commit": UTV, "nummer": UTV_PR}


@pytest.mark.parametrize("andra", [
    {"version": "c-v1", "ihopslagen_version": "c-v1"}, {"ihopslagen_version": "4" * 40}, {"ihopslagen_version": None},
    {"bas": UTV}, {"bas": "B" * 40}, {"kodkorning": "a b"}, {"kodkorning": None}, {"andring_sha256": "a" * 63},
    {"andringsbegaran": None}, {"andringsbegaran": True}, {"andringsbegaran": 0}, {"andringsbegaran": 10_000_000},
    {"varv": 0}, {"varv": "1"}, {"slag": "aterstallning"}, {"skugga": True},
])
def test_indata_med_ett_falt_utanfor_formen_ger_ingenting(andra):
    assert mv.indata(ARENDE, {**VARVET, **andra}) is None


@pytest.mark.parametrize("nummer", ["F-AB12\nmain", "main", "F-ab12", None, 12])
def test_indata_med_ett_arendenummer_utanfor_kontraktet_ger_ingenting(nummer):
    assert mv.indata({"nummer": nummer}, VARVET) is None


# -- Dirigenten -------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_kundens_ja_oppnar_en_andringsbegaran_mot_main_som_en_manniska_slar_ihop():
    p = MainProv()
    a, v = await _vantar_main(p)
    # Kundens ja startar ingenting mot GitHub i sig: varvet byter läge, förhandsmiljön rivs.
    assert _starter(p) == []
    await p.kor(settings=MAIN)
    [start] = _starter(p)
    assert start == {"arendenummer": a["nummer"], "varv": 1, "bas": BAS, "kodkorning": v["kodkorning"],
                     "andring_sha256": v["andring_sha256"], "commit": UTV, "nummer": UTV_PR}
    # Körningen pågår och ingen ändringsbegäran syns än: ingen ny start.
    await p.kor(settings=MAIN)
    assert len(_starter(p)) == 1 and (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"
    # Arbetsflödet öppnade ändringsbegäran mot main: numret skrivs på varvet, och en människa får mejlet.
    p.m.github.mot_main[mains_namn(a["nummer"], 1)] = MAIN_PR
    p.m.github.andringar[MAIN_PR] = Andring(version=UTV, kontroller="grona", oppen=True)
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["main_andringsbegaran"]) == ("vantar_main", MAIN_PR)
    assert p.aviseringar == [(a["nummer"], "vantar_main")]
    # Öppen: hennes att slå ihop. Dirigenten slår aldrig ihop mot main, i hur många rundor som helst.
    for timmar in (1, 24, 72):
        await p.kor(nu=datetime.fromisoformat(v["updated_at"]) + timedelta(hours=timmar), settings=MAIN)
    assert (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"
    assert _ihopslagningar_mot_main(p) == [] and len(_starter(p)) == 1
    assert p.aviseringar == [(a["nummer"], "vantar_main")]
    assert (await p.arende(a["id"]))["status"] == "i_development"
    # Hon slog ihop den: kontrollen i main tar vid (uppgift 8.2b).
    p.m.github.andringar[MAIN_PR] = Andring(version=UTV, kontroller="grona", oppen=False, ihopslagen=True,
                                            ihopslagen_som=IHOP)
    await p.kor(nu=datetime.fromisoformat(v["updated_at"]) + timedelta(hours=73), settings=MAIN)
    assert (await p.varv(a["id"]))[-1]["lage"] == "kontroll_main"
    # Ingenting av kundens ord i anropen till GitHub.
    anrop = json.dumps(p.m.github.anrop, ensure_ascii=False, default=str)
    for ord in ("Vårutskick", "Kim Berg", "exempel-ab", "Knappen blev grå"):
        assert ord not in anrop


@pytest.mark.anyio
async def test_inget_i_kundens_svar_styr_vad_som_oppnas_mot_main():
    """Kundens svar bär fält och en text som ser ut som publiceringens indata. Inget av det når
    starten, som byggs av varvets egna fält och ändringsbegärans nummer i development."""
    p = MainProv()
    a, v = await _vantar_main(p)
    await p.s.andra_plattformsarende(a["id"], status="i_development",
                                     handelse={"typ": "utslag", "synlig_for_kund": True, "aktor": "kund",
                                               "status": "kund_godkand", **STYRFORSOK})
    await p.kor(settings=MAIN)
    [start] = _starter(p)
    assert start == {"arendenummer": a["nummer"], "varv": 1, "bas": BAS, "kodkorning": v["kodkorning"],
                     "andring_sha256": v["andring_sha256"], "commit": UTV, "nummer": UTV_PR}
    anrop = json.dumps(p.m.github.anrop, ensure_ascii=False, default=str)
    assert "f" * 40 not in anrop and "999" not in anrop and "e" * 40 not in anrop and "Slå ihop" not in anrop
    # Ett nytt svar från kunden startar ingenting nytt och byter ingenting.
    await p.s.andra_plattformsarende(a["id"], status="i_development",
                                     handelse={"typ": "utslag_samre", "synlig_for_kund": True, "aktor": "kund",
                                               **STYRFORSOK})
    await p.kor(settings=MAIN)
    assert len(_starter(p)) == 1 and (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"


@pytest.mark.anyio
async def test_ett_ja_med_styrforsok_i_svaret_ger_samma_start_som_ett_rent_ja():
    """Kundens ja med fälten i själva utslaget (inte ett senare svar): samma start som utan dem."""
    from tests.ka.test_dirigent import _ett_varv_till_kunden
    from tests.ka.test_kontroll_main import SLUG

    p = MainProv()
    await p.s.create_tenant(slug=SLUG, name="Exempel AB")
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"version": UTV, "ihopslagen_version": UTV}, kraver_lage=("hos_kunden",))
    p.m.github.andringar[UTV_PR] = Andring(version=UTV, kontroller="grona", oppen=False, ihopslagen=True)
    await p.s.andra_plattformsarende(a["id"], status="kund_godkand", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag", "synlig_for_kund": True, "aktor": "kund",
                                               **STYRFORSOK})
    await p.kor(settings=MAIN)
    await p.kor(settings=MAIN)
    [start] = _starter(p)
    assert (start["commit"], start["nummer"], start["bas"]) == (UTV, UTV_PR, BAS)
    assert set(start) == {"arendenummer", "varv", "bas", "kodkorning", "andring_sha256", "commit", "nummer"}


@pytest.mark.anyio
async def test_brytaren_av_oppnar_aldrig_nagot_mot_main():
    from tests.granskare.test_granskningens_start import instaellningar

    p = MainProv()
    a = await _kundens_ja(p, settings=instaellningar())
    for _ in range(3):
        await p.kor(settings=instaellningar())
    assert (await p.varv(a["id"]))[-1]["lage"] == "lost" and _starter(p) == []


async def _till_kundens_ja_med(p: MainProv, forandra) -> dict:
    """Kundens ja efter att `forandra(p, a, v)` ändrat något på vägen dit."""
    from tests.ka.test_dirigent import _ett_varv_till_kunden
    from tests.ka.test_kontroll_main import SLUG

    await p.s.create_tenant(slug=SLUG, name="Exempel AB")
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"version": UTV, "ihopslagen_version": UTV}, kraver_lage=("hos_kunden",))
    p.m.github.andringar[UTV_PR] = Andring(version=UTV, kontroller="grona", oppen=False, ihopslagen=True)
    await forandra(p, a, (await p.varv(a["id"]))[-1])
    await p.s.andra_plattformsarende(a["id"], status="kund_godkand", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag", "meddelande": None, "synlig_for_kund": True,
                                               "aktor": "kund"})
    for _ in range(3):
        await p.kor(settings=MAIN)
    return a


async def _backend(p, a, v):
    await p.s.andra_ka_varv(v["id"], falt={"grind_utslag": {**(v.get("grind_utslag") or {}), "profil": "backend"}},
                            kraver_lage=("hos_kunden",))


async def _migration(p, a, v):
    diff = ("diff --git a/db/migrations/20261215130000_227_x.sql b/db/migrations/20261215130000_227_x.sql\n"
            "new file mode 100644\n--- /dev/null\n+++ b/db/migrations/20261215130000_227_x.sql\n@@ -0,0 +1 @@\n"
            "+select 1;\n")
    summa = kontrollsumma(diff)
    p.m.claude.paket[v["kodkorning"]] = Andringspaket(diff=diff, commitrad="fix: x", rubrik="r", text="t" + PR_AVSNITT,
                                                      vyer=(VY,), sha256=summa)
    await p.s.andra_ka_varv(v["id"], falt={"andring_sha256": summa}, kraver_lage=("hos_kunden",))


async def _utan_andringsfil(p, a, v):
    p.m.claude.paket.pop(v["kodkorning"])


async def _annan_summa(p, a, v):
    await p.s.andra_ka_varv(v["id"], falt={"andring_sha256": "9" * 64}, kraver_lage=("hos_kunden",))


@pytest.mark.anyio
@pytest.mark.parametrize("forandra", [_backend, _migration, _utan_andringsfil, _annan_summa])
async def test_backend_migration_och_en_fil_som_inte_stammer_gar_dagens_vag(forandra):
    p = MainProv()
    a = await _till_kundens_ja_med(p, forandra)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "lost" and v.get("main_andringsbegaran") is None
    assert (await p.arende(a["id"]))["status"] == "i_development"
    assert _starter(p) == [] and p.aviseringar == []


@pytest.mark.anyio
async def test_ett_las_som_inte_ar_pa_i_main_gar_dagens_vag(monkeypatch):
    async def lage(self, arende):
        return {"las": {"LEADS_AUTOPILOT": "av"}, "kunde_inte_lasas": []}

    async def ingenting(p, a, v):
        monkeypatch.setattr(d.Dirigent, "_lage", lage)

    p = MainProv()
    a = await _till_kundens_ja_med(p, ingenting)
    assert (await p.varv(a["id"]))[-1]["lage"] == "lost" and _starter(p) == []
    assert (await p.arende(a["id"]))["status"] == "i_development"


@pytest.mark.anyio
@pytest.mark.parametrize("gren", ["development", "crm", ""])
async def test_lasen_i_en_miljo_som_inte_ar_byggd_ur_main_ar_inte_mains(gren):
    """Låsen prövas i miljön dirigenten kör i. Är den inte byggd ur main är de inte mains lås, och
    rättningen går dagens väg, också med brytaren på."""
    p = MainProv()
    s = installningar(railway_git_branch=gren)
    a = await _kundens_ja(p, settings=s)
    for _ in range(2):
        await p.kor(settings=s)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "lost" and v.get("main_andringsbegaran") is None
    assert _starter(p) == [] and (await p.arende(a["id"]))["status"] == "i_development"


@pytest.mark.anyio
async def test_en_publicering_som_foll_gar_till_en_manniska():
    p = MainProv()
    a, v = await _vantar_main(p)
    p.m.github.publiceringar[mains_namn(a["nummer"], 1)] = "fel"
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "main_publicering_foll")
    assert (await p.arende(a["id"]))["status"] == "i_development"
    assert p.aviseringar == [(a["nummer"], "main_publicering_foll")] and _starter(p) == []
    assert "main_publicering_foll" not in d.SAKRINGENS_SKAL


@pytest.mark.anyio
@pytest.mark.parametrize("utv", [
    Andring(version=UTV, kontroller="grona", oppen=True),  # inte ihopslagen i development
    Andring(version="4" * 40, kontroller="grona", oppen=False, ihopslagen=True),  # en annan version
])
async def test_en_rattning_som_inte_ar_den_ihopslagna_oppnas_aldrig_mot_main(utv):
    p = MainProv()
    a, v = await _vantar_main(p)
    p.m.github.andringar[UTV_PR] = utv
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "main_publicering_foll") and _starter(p) == []


@pytest.mark.anyio
async def test_varvets_falt_utanfor_formen_oppnar_ingenting():
    p = MainProv()
    a, v = await _vantar_main(p)
    await p.s.andra_ka_varv(v["id"], falt={"ihopslagen_version": "4" * 40}, kraver_lage=("vantar_main",))
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "main_publicering_foll") and _starter(p) == []


@pytest.mark.anyio
async def test_en_andringsbegaran_mot_main_med_nagot_annat_an_commiten_gar_till_en_manniska():
    p = MainProv()
    a, v = await _vantar_main(p)
    p.m.github.mot_main[mains_namn(a["nummer"], 1)] = MAIN_PR
    p.m.github.andringar[MAIN_PR] = Andring(version="5" * 40, kontroller="grona", oppen=True)
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"], v["main_andringsbegaran"]) == ("eskalerad", "main_publicering_foll", MAIN_PR)
    assert _ihopslagningar_mot_main(p) == []


@pytest.mark.anyio
async def test_en_commit_som_redan_finns_i_main_gar_till_kontrollen_med_sin_egen_version():
    """Arbetsflödet slutar grönt utan ändringsbegäran när commiten redan finns i main (en release
    hann före). Varvet går till kontrollen i main, som prövar att just den commiten är driftsatt."""
    p = MainProv()
    a, v = await _vantar_main(p)
    p.m.github.publiceringar[mains_namn(a["nummer"], 1)] = "klar"
    p.m.github.innehall.add((BAS, UTV))  # main (BAS i de påhittade) innehåller commiten
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kontroll_main" and v.get("main_andringsbegaran") is None and _starter(p) == []
    p.m.github.innehall.add((MILJON, UTV))
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (MILJON, UTV) in p.m.github.fragor_om_innehall
    assert v["lage"] == "lost" and v["main_kontroll"]["utfall"] == "ja"
    assert (await p.arende(a["id"]))["status"] == "i_main"


@pytest.mark.anyio
async def test_en_lyckad_korning_utan_andringsbegaran_och_utan_commiten_i_main_gar_till_en_manniska():
    p = MainProv()
    a, v = await _vantar_main(p)
    p.m.github.publiceringar[mains_namn(a["nummer"], 1)] = "klar"
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "main_publicering_foll")


@pytest.mark.anyio
async def test_pausen_haller_starten_och_en_start_som_foll_gors_om_en_gang():
    p = MainProv()
    a, v = await _vantar_main(p)
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": datetime.fromisoformat(v["updated_at"])})
    await p.kor(settings=MAIN)
    assert _starter(p) == [] and (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"
    await p.s.andra_ka_installningar(falt={"pausad": False})
    # Starten faller med ett nätfel innan arbetsflödet startats: nästa runda görs den, en gång.
    p.m.github.fall_nasta_publicering = True
    await p.kor(settings=MAIN)
    assert _starter(p) == []
    await p.kor(settings=MAIN)
    await p.kor(settings=MAIN)
    assert len(_starter(p)) == 1 and (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"
