"""Dirigenten (app/ka/dirigent.py, planen 2026-12-04 del L9) mot påhittade motparter.

Inget här talar med GitHub, Claude eller Railway, och ingen modell anropas: underlaget
skrivs av en påhittad modell. Varje väg genom flödet körs en runda i taget.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.ka import dirigent as d
from app.ka.motparter import Andring, Granskning, Kodning
from app.ka.pahittade import pahittade
from app.storage.memory import MemoryStorage

PA = SimpleNamespace(ka_pa=True)
AV = SimpleNamespace(ka_pa=False)
NU = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Kim Berg",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000aa", "kund_tenant_slug": "buddy-ab",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara i kampanjen Vårutskick.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}

REN_DIFF = (
    "diff --git a/components/crm/app/X.tsx b/components/crm/app/X.tsx\n--- a/components/crm/app/X.tsx\n"
    "+++ b/components/crm/app/X.tsx\n@@ -1,1 +1,2 @@\n const a = 1;\n+const avstangd = sparar || !andrad;\n"
)


async def modell(_):
    return json.dumps({"steg": "1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "vantat": "Att det sparas.",
                       "faktiskt": "Knappen blir grå.", "kategori": "granssnitt"})


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Prov:
    def __init__(self):
        self.s = MemoryStorage()
        self.m = pahittade()
        self.aviseringar: list[tuple[str, str]] = []

    async def avisera(self, arende, kod):
        self.aviseringar.append((arende["nummer"], kod))

    async def kor(self, nu=NU, settings=PA):
        return await d.kor(self.s, self.m, settings=settings, nu=nu, avisera=self.avisera, grind=d.las_grind(),
                           modell=modell)

    async def varv(self, arende_id):
        return await self.s.list_ka_varv(arende_ids=[arende_id])

    async def arende(self, arende_id):
        return await self.s.hamta_plattformsarende(arende_id)

    def koda_klart(self, nummer, gren, pr=17, version="v1", vyer=("leads/kampanjer",)):
        self.m.claude.kodningar[gren] = Kodning("klar", andringsbegaran=pr)
        self.m.github.andringar[pr] = Andring(version=version, kontroller="grona", vyer=vyer)
        self.m.github.diffar[pr] = REN_DIFF
        self.m.github.commits[pr] = f"fix(crm): knappen Spara ({nummer})"
        self.m.github.texter[pr] = f"Ärende {nummer}. Rättar villkoret för knappen."


def test_grinden_laddas_ur_skriptet():
    assert d.las_grind() is not None


async def _ett_varv_till_kunden(p: Prov, a: dict, pr=17, version="v1") -> None:
    await p.kor()  # tar ärendet
    await p.kor()  # underlaget, startar kodningen
    gren = (await p.varv(a["id"]))[-1]["gren"]
    p.koda_klart(a["nummer"], gren, pr=pr, version=version)
    await p.kor()  # ändringen klar -> grind
    await p.kor()  # grinden godkänner -> granskas
    p.m.claude.granskningar[pr] = Granskning("ja", version=version, bilder=("bild/1440.png", "bild/390.png"),
                                             vyer=("leads/kampanjer",))
    await p.kor()  # granskaren ja -> förhandsvisning
    p.m.railway.adresser[a["id"]] = "https://forhand-exempel.invalid"
    await p.kor()  # förhandsvisningen klar -> merge påslagen
    p.m.github.andringar[pr] = Andring(version=version, kontroller="grona", oppen=False, ihopslagen=True,
                                       vyer=("leads/kampanjer",))
    await p.kor()  # ihopslagen -> hos kunden


@pytest.mark.anyio
async def test_av_som_standard_och_utan_motparter_gors_ingenting():
    from app.config import Settings

    assert Settings().ka_pa is False
    p = Prov()
    await p.s.skapa_plattformsarende(FALT)
    assert await d.kor(p.s, p.m, settings=AV, nu=NU) == []
    assert await d.kor(p.s, None, settings=PA, nu=NU) == []
    assert p.s.__dict__.get("ka_varv_lager", {}) == {}


@pytest.mark.anyio
async def test_hela_vagen_fran_anmalan_till_kundens_ja_utan_manniska():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "hos_kunden" and v["forhandsvisning_url"] and v["bilder"]
    arende = await p.arende(a["id"])
    assert arende["status"] == "redo_att_testa" and arende["testversion_url"] == "https://forhand-exempel.invalid"
    # Grenen och anropen bär bara ärendenumret: inget av kundens ord.
    assert v["gren"] == f"ka/{a['nummer'].lower()}-v1"
    anrop = json.dumps(p.m.claude.anrop + p.m.github.anrop + p.m.railway.anrop, ensure_ascii=False, default=str)
    for ord in ("Vårutskick", "Kim Berg", "buddy-ab", "Knappen blev grå"):
        assert ord not in anrop
    # Mergen slogs på för exakt den version som granskats.
    assert p.m.github.anrop == [("automatisk_merge", {"nummer": 17, "version": "v1"})]

    # Kundens ja (samma väg som hjälprutan): klart i development, förhandsmiljön rivs.
    await p.s.andra_plattformsarende(a["id"], status="kund_godkand", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag", "meddelande": None, "synlig_for_kund": True,
                                               "aktor": "kund"})
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["lage"] == "lost"
    assert (await p.arende(a["id"]))["status"] == "i_development"
    assert ("riv_forhandsmiljo", {"arende_id": a["id"]}) in p.m.railway.anrop
    assert p.aviseringar == []


@pytest.mark.anyio
async def test_bara_kundens_egna_arenden_tas():
    p = Prov()
    await p.s.skapa_plattformsarende(FALT, aktor="system", synlig_for_kund=False)
    await p.s.skapa_plattformsarende({**FALT, "besok_av_admin": True})
    demo = {**FALT, "rapportor_user_id": "ee0374f1-32ce-5f2b-b818-00075599199f"}
    await p.s.skapa_plattformsarende(demo)
    await p.kor()
    assert p.s.__dict__.get("ka_varv_lager", {}) == {}


@pytest.mark.anyio
async def test_taket_per_kund_och_dygn():
    p = Prov()
    for _ in range(d.TAK_PER_KUND_DYGN + 1):
        await p.s.skapa_plattformsarende(FALT)
    logg = await p.kor()
    assert len(p.s.__dict__["ka_varv_lager"]) == d.TAK_PER_KUND_DYGN
    assert any("tak" in rad for rad in logg)


@pytest.mark.anyio
async def test_grinden_faller_en_andring_som_bar_kundens_ord_och_eskalerar_utan_kundtext():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    gren = (await p.varv(a["id"]))[-1]["gren"]
    p.koda_klart(a["nummer"], gren)
    p.m.github.diffar[17] = REN_DIFF + "+// Kunden: Tryckte på Spara i kampanjen Vårutskick\n"
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and v["eskalering"] == "grinden_fallde"
    assert {"regel": "kundens ord", "var": "components/crm/app/X.tsx:3"} in v["grind_utslag"]["brister"]
    assert p.aviseringar == [(a["nummer"], "grinden_fallde")]
    assert "Vårutskick" not in json.dumps(v["grind_utslag"], ensure_ascii=False)
    assert not any(x[0] == "starta_granskning" for x in p.m.claude.anrop)


@pytest.mark.anyio
async def test_roda_kontroller_faller_grinden():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    gren = (await p.varv(a["id"]))[-1]["gren"]
    p.koda_klart(a["nummer"], gren)
    p.m.github.andringar[17] = Andring(version="v1", kontroller="roda")
    await p.kor()
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["eskalering"] == "grinden_fallde"


@pytest.mark.anyio
async def test_granskaren_nej_tva_ganger_eskalerar_och_ny_version_eller_saknade_bilder_ar_ett_nej():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    gren = (await p.varv(a["id"]))[-1]["gren"]
    p.koda_klart(a["nummer"], gren)
    await p.kor()
    await p.kor()
    # Ett ja utan bilder räknas som nej.
    p.m.claude.granskningar[17] = Granskning("ja", version="v1", bilder=(), vyer=())
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["granskarvarv"] == 1 and "bilder_saknas" in v["granskare_utslag"]["skal"]
    assert p.m.claude.anrop[-1][1]["granskarens_skal"] == ("bilder_saknas",)
    # Ny push (v2) efter grinden: tillbaka genom grinden, och ett ja för fel version är ett nej.
    p.koda_klart(a["nummer"], gren, version="v2")
    await p.kor()
    await p.kor()
    p.m.github.andringar[17] = Andring(version="v3", kontroller="grona", vyer=("leads/kampanjer",))
    p.m.claude.granskningar[17] = Granskning("ja", version="v2", bilder=("b",), vyer=("leads/kampanjer",))
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and v["eskalering"] == "granskartaket" and "ny_version" in v["granskare_utslag"]["skal"]
    assert p.m.github.anrop == []  # ingen merge


@pytest.mark.anyio
async def test_inte_riktigt_ger_nytt_varv_och_tredje_eskalerar():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    for nummer in (1, 2, 3):
        if nummer == 1:
            await _ett_varv_till_kunden(p, a, pr=10 + nummer, version=f"v{nummer}")
        else:
            await p.kor()  # underlaget för nästa varv
            gren = (await p.varv(a["id"]))[-1]["gren"]
            pr, version = 10 + nummer, f"v{nummer}"
            p.koda_klart(a["nummer"], gren, pr=pr, version=version)
            await p.kor()
            await p.kor()
            p.m.claude.granskningar[pr] = Granskning("ja", version=version, bilder=("b",), vyer=("leads/kampanjer",))
            await p.kor()
            await p.kor()
            p.m.github.andringar[pr] = Andring(version=version, kontroller="grona", oppen=False, ihopslagen=True,
                                               vyer=("leads/kampanjer",))
            await p.kor()
        assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"
        await p.s.andra_plattformsarende(a["id"], status="rattning_pagar", kraver_status=("redo_att_testa",),
                                         handelse={"typ": "utslag", "meddelande": "Fortfarande grå.",
                                                   "synlig_for_kund": True, "aktor": "kund"})
        await p.kor()
    varven = await p.varv(a["id"])
    assert [v["lage"] for v in varven] == ["nytt_varv", "nytt_varv", "eskalerad"]
    assert varven[-1]["eskalering"] == "kundtaket"
    assert p.aviseringar == [(a["nummer"], "kundtaket")]


@pytest.mark.anyio
async def test_samre_ger_en_aterstallning_som_gar_samma_vag_och_slutar_hos_en_manniska():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    await p.s.andra_plattformsarende(a["id"], status="rattning_pagar", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag_samre", "meddelande": None, "synlig_for_kund": True,
                                               "aktor": "kund"})
    await p.kor()
    await p.kor()  # återställningsvarvet startar sin kodning utan kundtext
    varven = await p.varv(a["id"])
    assert varven[0]["lage"] == "aterstalls" and varven[1]["slag"] == "aterstallning"
    start = p.m.claude.anrop[-1][1]
    assert start["underlag"] is None and start["aterstall"] == 17


@pytest.mark.anyio
async def test_sju_dagar_utan_svar_river_och_stanger():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    sedan = datetime.fromisoformat(v["updated_at"])
    await p.kor(nu=sedan + timedelta(days=6))
    assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"
    await p.kor(nu=sedan + timedelta(days=7, minutes=1))
    assert (await p.varv(a["id"]))[-1]["lage"] == "utgangen"
    arende = await p.arende(a["id"])
    assert arende["status"] == "stangd" and arende["testversion_url"] is None


@pytest.mark.anyio
async def test_en_kodning_som_aldrig_svarar_eskaleras_efter_lagets_tidsgrans():
    """Planen 2026-12-13, uppgift 1.2: en körning som dör tyst lämnar aldrig ärendet stående."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()  # tar ärendet
    await p.kor()  # underlaget, startar kodningen som aldrig svarar
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar"
    sedan = datetime.fromisoformat(v["updated_at"])
    await p.kor(nu=sedan + timedelta(minutes=89))
    assert (await p.varv(a["id"]))[-1]["lage"] == "kodar" and p.aviseringar == []
    await p.kor(nu=sedan + timedelta(minutes=91))
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "tidsgransen")
    assert (await p.arende(a["id"]))["status"] == "undersoks"
    # Fler rundor efteråt rör inte ärendet: plattformsadmin aviseras en gång.
    await p.kor(nu=sedan + timedelta(minutes=120))
    await p.kor(nu=sedan + timedelta(days=2))
    assert p.aviseringar == [(a["nummer"], "tidsgransen")]


@pytest.mark.anyio
async def test_tidsgransen_provas_fore_lagets_hanterare():
    """Ett varv i publiceras har ännu ingen hanterare (uppgift 1.4) men får ändå sin gräns."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"lage": "publiceras"})
    v = (await p.varv(a["id"]))[-1]
    sedan = datetime.fromisoformat(v["updated_at"])
    await p.kor(nu=sedan + timedelta(minutes=46))
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "tidsgransen")
    assert p.aviseringar == [(a["nummer"], "tidsgransen")]
    assert p.m.claude.anrop == []


@pytest.mark.anyio
async def test_underlaget_med_personuppgifter_eskaleras_innan_nagon_agent_startar():
    p = Prov()

    async def lackande(meddelanden):
        return json.dumps({"steg": "Ring Kim på 070-123 45 67", "vantat": "", "faktiskt": "", "kategori": "granssnitt"})

    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await d.kor(p.s, p.m, settings=PA, nu=NU, avisera=p.avisera, grind=None, modell=lackande)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and v["underlag"] is None
    assert p.m.claude.anrop == []


@pytest.mark.anyio
async def test_stoppa_ar_slutet_for_arendet():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await d.stoppa(p.s, a["id"], av="plattformsadmin")
    assert (await p.varv(a["id"]))[-1]["lage"] == "stoppad"
    await p.kor()
    await p.kor()
    assert [v["lage"] for v in await p.varv(a["id"])] == ["stoppad"]
    assert p.m.claude.anrop == []
    # Ett ärende utan varv stoppas också, innan dirigenten tagit det.
    b = await p.s.skapa_plattformsarende(FALT)
    await d.stoppa(p.s, b["id"], av="plattformsadmin")
    await p.kor()
    assert [v["lage"] for v in await p.varv(b["id"])] == ["stoppad"]
    assert await d.stoppa(p.s, "00000000-0000-4000-8000-00000000ffff", av="x") is None
