"""Dirigenten (app/ka/dirigent.py, planen 2026-12-04 del L9) mot påhittade motparter.

Inget här talar med GitHub, Claude eller Railway, och ingen modell anropas: underlaget
skrivs av en påhittad modell. Varje väg genom flödet körs en runda i taget.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.ka import dirigent as d
from app.ka.motparter import Andring, Andringspaket, Granskning, Kodning, ihopslagningens_namn, publiceringens_namn
from app.ka.pahittade import BAS, PR_AVSNITT, pahittade
from app.storage.memory import MemoryStorage

PA = SimpleNamespace(ka_pa=True)
AV = SimpleNamespace(ka_pa=False)
NU = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Kim Berg",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000aa", "kund_tenant_slug": "exempel-ab",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara i kampanjen Vårutskick.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}

VYFIL = "components/crm/app/OversiktVy.tsx"
#: Vyn som VYFIL rör enligt `motparter.FIL_TILL_VY`: den som granskarens bilder ska täcka.
VY = "oversikt"


def diff_for(sokvag: str, *rader: str) -> str:
    """En enhetlig diff som lägger till raderna i filen, i git diffs egen form (styckets huvud
    räknar raderna)."""
    return (
        f"diff --git a/{sokvag} b/{sokvag}\n--- a/{sokvag}\n+++ b/{sokvag}\n@@ -1,1 +1,{1 + len(rader)} @@\n"
        " const a = 1;\n" + "".join(f"+{rad}\n" for rad in rader)
    )


def andring_for(version: str) -> str:
    """Den påhittade ändringsfilen för en version: en ren rättning i en vy."""
    return diff_for(VYFIL, f"const avstangd = sparar || !andrad; // {version}")


REN_DIFF = andring_for("v1")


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

    def koda_klart(self, nummer, v, version="v1", diff=None, commitrad=None, rubrik=None, text=None):
        """Varvets körning är klar och har lämnat ändringen `version` som fil hos köraren.
        Ingen ändringsbegäran finns: den öppnas först av publiceringen."""
        diff = andring_for(version) if diff is None else diff
        summa = hashlib.sha256(diff.encode("utf-8")).hexdigest()
        self.m.claude.kodningar[v["kodkorning"]] = Kodning("klar", andring_sha256=summa)
        self.m.claude.paket[v["kodkorning"]] = Andringspaket(
            diff=diff, commitrad=commitrad or f"fix(crm): knappen Spara ({nummer})",
            rubrik=rubrik or f"{nummer}: villkoret för knappen Spara",
            text=text or f"Ärende {nummer}. Rättar villkoret för knappen.{PR_AVSNITT}", vyer=("hittat_pa_av_agenten",), sha256=summa)

    def granska(self, v, beslut="ja", version="v1", bilder=("b",), vyer=(VY,)):
        """Varvets granskning ger sitt utslag för ändringen `version`."""
        self.m.claude.granskningar[v["granskorning"]] = Granskning(
            beslut, andring_sha256=sha(version), bilder=bilder, vyer=vyer)

    def publicerad(self, gren, pr=17, version="c1", kontroller="grona"):
        """Publiceringens arbetsflöde har öppnat ändringsbegäran `pr` på grenen."""
        self.m.github.grenar[gren] = pr
        self.m.github.andringar[pr] = Andring(version=version, kontroller=kontroller, vyer=(VY,))

    def publiceringar(self):
        return [k for namn, k in self.m.github.anrop if namn == "publicera"]


def sha(version: str) -> str:
    """Den påhittade ändringsfilens kontrollsumma för en version."""
    return hashlib.sha256(andring_for(version).encode("utf-8")).hexdigest()


def test_grinden_laddas_ur_skriptet():
    assert d.las_grind() is not None


async def _till_publiceras(p: Prov, a: dict, version="v1") -> dict:
    """Från ett nytt ärende till granskarens ja: varvet står i `publiceras`."""
    await p.kor()  # tar ärendet
    await p.kor()  # underlaget, startar kodningen
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], version=version)
    await p.kor()  # ändringen klar -> grind
    await p.kor()  # grinden prövar filen och godkänner -> granskas
    p.granska((await p.varv(a["id"]))[-1], version=version, bilder=("bild/1440.png", "bild/390.png"))
    await p.kor()  # granskaren ja -> publiceras, publiceringen startas
    return (await p.varv(a["id"]))[-1]


async def _ett_varv_till_kunden(p: Prov, a: dict, pr=17, version="v1") -> None:
    v = await _till_publiceras(p, a, version=version)
    p.publicerad(v["gren"], pr=pr, version=f"c-{version}")
    await p.kor()  # ändringsbegäran öppen och grön -> förhandsvisning
    p.m.railway.adresser[a["id"]] = "https://forhand-exempel.invalid"
    await p.kor()  # förhandsvisningen klar -> ihopslagningen startas
    p.m.github.andringar[pr] = Andring(version=f"c-{version}", kontroller="grona", oppen=False, ihopslagen=True,
                                       vyer=(VY,))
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
    # Grenen heter som publiceringens arbetsflöde pushar den (`ka/<ärende>-v<varv>`, kontraktet).
    assert v["gren"] == f"ka/{a['nummer']}-v1"
    anrop = json.dumps(p.m.claude.anrop + p.m.github.anrop + p.m.railway.anrop, ensure_ascii=False, default=str)
    for ord in ("Vårutskick", "Kim Berg", "exempel-ab", "Knappen blev grå"):
        assert ord not in anrop
    # Ändringen publicerades en gång, med exakt den kontrollsumma grinden prövade och
    # granskaren godkände, och ihopslagningen startades för den publicerade versionen.
    [publicering] = p.publiceringar()
    assert publicering == {
        "arendenummer": a["nummer"], "varv": 1, "bas": BAS, "kodkorning": v["kodkorning"],
        "andring_sha256": sha("v1"), "rubrik": f"{a['nummer']}: villkoret för knappen Spara",
        "text": f"Ärende {a['nummer']}. Rättar villkoret för knappen.{PR_AVSNITT}",
        "commitrad": f"fix(crm): knappen Spara ({a['nummer']})", "omvand": False,
    }
    assert v["grind_utslag"]["andring_sha256"] == v["granskare_utslag"]["andring_sha256"] == sha("v1")
    assert p.m.github.anrop[-1] == ("sla_ihop", {"nummer": 17, "version": "c-v1"})
    assert (v["andringsbegaran"], v["version"]) == (17, "c-v1")
    # Vyerna räknades av dirigenten ur ändringsfilens filer, inte ur paketets uppgift.
    assert v["grind_utslag"]["vyer"] == [VY]
    assert ("bygg_forhandsmiljo", {"arende_id": a["id"], "gren": v["gren"], "version": "c-v1"}) in p.m.railway.anrop
    # Körningarnas id skapades av dirigenten och skrevs på varvet; granskaren fick bara id:n,
    # basen och kontrollsumman (planen 2026-12-13, uppgift 1.3).
    [kodning] = [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"]
    assert (kodning["korning"], kodning["bas"], v["bas"]) == (v["kodkorning"], BAS, BAS)
    assert set(kodning) == {"korning", "arendenummer", "varv", "bas", "underlag", "granskarens_skal", "svarspaket"}
    # Svarspaketet följer bara med GRANSKARE_PA och KA_MASKNING_PA på (uppgift 3.4).
    assert kodning["svarspaket"] is None
    [granskning] = [k for namn, k in p.m.claude.anrop if namn == "starta_granskning"]
    assert granskning == {"korning": v["granskorning"], "bas": BAS, "kodkorning": v["kodkorning"],
                          "andring_sha256": sha("v1")}
    assert v["granskorning"] != v["kodkorning"] and v["andring_sha256"] == sha("v1")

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
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1],
                 diff=diff_for(VYFIL, "const avstangd = sparar || !andrad; // v1",
                               "// Kunden: Tryckte på Spara i kampanjen Vårutskick"))
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and v["eskalering"] == "grinden_fallde"
    assert {"regel": "kundens ord", "var": f"{VYFIL}:3"} in v["grind_utslag"]["brister"]
    assert p.aviseringar == [(a["nummer"], "grinden_fallde")]
    assert "Vårutskick" not in json.dumps(v["grind_utslag"], ensure_ascii=False)
    assert not any(x[0] == "starta_granskning" for x in p.m.claude.anrop)
    assert p.publiceringar() == []


@pytest.mark.anyio
async def test_grinden_laser_andringsfilen_hos_koraren_och_ingen_andringsbegaran():
    """Planen 2026-12-13, uppgift 1.4: ingen ändringsbegäran finns förrän granskaren sagt ja.
    Grinden prövar paketets diff och de tre fria texterna."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], text="Kunden skrev: tryckte på Spara i kampanjen.")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "grind" and p.m.github.grenar == {} and p.m.github.andringar == {}
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["eskalering"] == "grinden_fallde"
    assert {"regel": "kundens ord", "var": "ändringsbegäran"} in v["grind_utslag"]["brister"]
    # Grinden läste inget hos GitHub: den publika sidan rördes aldrig.
    assert p.m.github.anrop == []


@pytest.mark.anyio
@pytest.mark.parametrize("text", [
    "Ärende-teknik: villkoret för knappen rättat.",
    "Villkoret rättat." + PR_AVSNITT.replace("[x]", "[ ]"),
], ids=["utan_avsnitt", "utan_kryss"])
async def test_en_text_utan_sakerhets_och_ai_fragan_falls_av_grinden_fore_publiceringen(text):
    """Huvudrepots kontroll av säkerhets- och AI-frågan (INV-PROC-001) undantar aldrig agentens grenar.
    En text som den hade fällt fälls av grinden, innan granskningen och publiceringen."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], text=text)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "grinden_fallde")
    assert {b["regel"] for b in v["grind_utslag"]["brister"]} == {"ändringsbegärans avsnitt"}
    assert not any(x[0] == "starta_granskning" for x in p.m.claude.anrop) and p.publiceringar() == []


@pytest.mark.anyio
@pytest.mark.parametrize("fil, rad", [
    ("lib/auth.ts", "export const x = 1;"),                                         # inloggningen
    (VYFIL, 'fetch("https://samla.example.net/in", { method: "POST", body });'),    # en främmande värd
    (VYFIL, 'import leftPad from "left-pad";'),                                     # ett nytt beroende
    (VYFIL, "// Kunden: tryckte på Spara i kampanjen Vårutskick"),                   # ärendets text
])
async def test_planens_fyra_elaka_andringar_falls_av_grinden_i_flodet(fil, rad):
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], diff=diff_for(fil, rad))
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "grinden_fallde") and v["grind_utslag"]["brister"]
    assert not any(x[0] == "starta_granskning" for x in p.m.claude.anrop) and p.publiceringar() == []


@pytest.mark.anyio
async def test_en_andringsfil_som_inte_stammer_med_kontrollsumman_falls_av_grinden():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    p.koda_klart(a["nummer"], v)
    paket = p.m.claude.paket[v["kodkorning"]]
    # Filen byttes efter att kontrollsumman räknades; paketet uppger fortfarande den gamla.
    p.m.claude.paket[v["kodkorning"]] = Andringspaket(
        diff=andring_for("v1-utbytt"), commitrad=paket.commitrad, rubrik=paket.rubrik, text=paket.text,
        vyer=paket.vyer, sha256=paket.sha256)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["eskalering"] == "grinden_fallde"
    assert {"regel": "kontrollsumman", "var": "-"} in v["grind_utslag"]["brister"]
    assert not any(x[0] == "starta_granskning" for x in p.m.claude.anrop)


@pytest.mark.anyio
async def test_publicera_anropas_forst_efter_granskarens_ja():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and p.publiceringar() == []
    await p.kor()  # granskaren har inte svarat
    assert p.publiceringar() == []
    p.granska(v, version="v1")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "publiceras"
    assert [x["andring_sha256"] for x in p.publiceringar()] == [v["grind_utslag"]["andring_sha256"]]
    assert (await p.arende(a["id"]))["status"] == "rattning_pagar"


@pytest.mark.anyio
async def test_en_publicering_vars_anrop_foll_gors_om_med_samma_andring():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    p.m.github.fall_nasta_publicering = True
    v = await _till_publiceras(p, a)
    assert v["lage"] == "publiceras" and p.publiceringar() == []
    await p.kor()  # ingen körning av publiceringen finns: den startas, med samma ändring
    [publicering] = p.publiceringar()
    assert publicering["andring_sha256"] == v["andring_sha256"] and publicering["kodkorning"] == v["kodkorning"]
    await p.kor()  # körningen pågår och har ännu inte öppnat ändringsbegäran: ingen ny start
    await p.kor()
    assert p.publiceringar() == [publicering]
    p.publicerad(v["gren"])
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["lage"] == "forhandsvisning" and len(p.publiceringar()) == 1


@pytest.mark.anyio
async def test_dirigenten_laser_publiceringens_korning_innan_den_startar_nagot():
    """Pågår publiceringen väntar dirigenten, rundan efter rundan: ingen ny start."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_publiceras(p, a)
    assert len(p.publiceringar()) == 1
    for _ in range(4):
        await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "publiceras" and len(p.publiceringar()) == 1 and p.aviseringar == []


@pytest.mark.anyio
async def test_en_publicering_som_slutat_med_fel_eskaleras_direkt():
    """Arbetsflödet föll (kontrollsumman, en gren med annat innehåll, ett nätfel hos GitHub):
    varvet eskaleras direkt med `publiceringen_foll`, inte först av tidsgränsen, och publiceringen
    startas inte igen."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_publiceras(p, a)
    p.m.github.publiceringar[publiceringens_namn(a["nummer"], 1)] = "fel"
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "publiceringen_foll")
    assert p.aviseringar == [(a["nummer"], "publiceringen_foll")] and len(p.publiceringar()) == 1
    await p.kor()
    assert p.aviseringar == [(a["nummer"], "publiceringen_foll")] and len(p.publiceringar()) == 1


@pytest.mark.anyio
async def test_en_publicering_som_lyckats_utan_oppen_andringsbegaran_gar_till_en_manniska():
    """Arbetsflödet slutar grönt utan att öppna en ny ändringsbegäran om en för grenen redan finns,
    även en stängd. Utan öppen ändringsbegäran kommer ingen: en människa tar över."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _till_publiceras(p, a)
    p.m.github.publiceringar[publiceringens_namn(a["nummer"], 1)] = "klar"
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "publiceringen_foll") and len(p.publiceringar()) == 1


async def _till_merge(p: Prov, a: dict, pr: int = 17) -> dict:
    v = await _till_publiceras(p, a)
    p.publicerad(v["gren"], pr=pr, version="c-v1")
    await p.kor()  # ändringsbegäran öppen och grön -> förhandsvisning
    p.m.railway.adresser[a["id"]] = "https://forhand-exempel.invalid"
    await p.kor()  # förhandsvisningen klar -> merge, ihopslagningen startas
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "merge"
    return v


def _ihopslagningar(p: Prov) -> list[dict]:
    return [k for namn, k in p.m.github.anrop if namn == "sla_ihop"]


@pytest.mark.anyio
async def test_ihopslagningen_som_pagar_startas_inte_igen():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _till_merge(p, a)
    for _ in range(3):
        await p.kor()
    assert (await p.varv(a["id"]))[-1]["lage"] == "merge" and len(_ihopslagningar(p)) == 1


@pytest.mark.anyio
async def test_en_ihopslagning_som_slutat_med_fel_ger_mergen_foll_direkt():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _till_merge(p, a)
    p.m.github.ihopslagningar[ihopslagningens_namn(17, "c-v1")] = "fel"
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "mergen_foll")
    assert p.aviseringar == [(a["nummer"], "mergen_foll")] and len(_ihopslagningar(p)) == 1


@pytest.mark.anyio
async def test_en_ihopslagning_vars_start_foll_startas_en_gang_i_laget_merge():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_publiceras(p, a)
    p.publicerad(v["gren"], pr=17, version="c-v1")
    await p.kor()
    p.m.railway.adresser[a["id"]] = "https://forhand-exempel.invalid"
    p.m.github.fall_nasta_ihopslagning = True
    await p.kor()  # förhandsvisningen klar -> merge, men starten nådde aldrig GitHub
    assert (await p.varv(a["id"]))[-1]["lage"] == "merge" and _ihopslagningar(p) == []
    await p.kor()  # ingen körning finns: den startas
    await p.kor()  # den pågår: ingen ny start
    assert _ihopslagningar(p) == [{"nummer": 17, "version": "c-v1"}]
    p.m.github.andringar[17] = Andring(version="c-v1", kontroller="grona", oppen=False, ihopslagen=True, vyer=(VY,))
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"


@pytest.mark.anyio
async def test_en_andringsfil_som_bytts_efter_granskningen_publiceras_aldrig():
    """Review Focus 3: kontrollsumman prövas i varje steg, även när publiceringen startas."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    p.koda_klart(a["nummer"], v)
    await p.kor()
    await p.kor()
    paket = p.m.claude.paket[v["kodkorning"]]
    p.m.claude.paket[v["kodkorning"]] = Andringspaket(
        diff=andring_for("v1-utbytt"), commitrad=paket.commitrad, rubrik=paket.rubrik, text=paket.text,
        vyer=paket.vyer, sha256=paket.sha256)
    p.granska((await p.varv(a["id"]))[-1], version="v1")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "publiceringen_foll")
    assert p.publiceringar() == [] and p.aviseringar == [(a["nummer"], "publiceringen_foll")]


@pytest.mark.anyio
async def test_en_rod_kontroll_efter_publiceringen_ger_en_manniska():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_publiceras(p, a)
    p.publicerad(v["gren"], kontroller="vantar")
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["lage"] == "publiceras"
    p.publicerad(v["gren"], kontroller="roda")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"], v["andringsbegaran"]) == ("eskalerad", "publiceringen_foll", 17)
    assert not any(x[0] == "bygg_forhandsmiljo" for x in p.m.railway.anrop)
    assert not any(x[0] == "sla_ihop" for x in p.m.github.anrop)


@pytest.mark.anyio
async def test_en_konflikt_med_development_efter_publiceringen_ger_mergen_foll():
    """Planen 2026-12-13, uppgift 1.4: grenen utgår från main, och en konflikt med development
    ger `mergen_foll` och en människa. CI körs aldrig på en ändringsbegäran med konflikt, så
    kontrollerna står i `vantar`: konflikten prövas före dem."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_publiceras(p, a)
    p.publicerad(v["gren"], kontroller="vantar")
    p.m.github.andringar[17] = Andring(version="c1", kontroller="vantar", konflikt=True, vyer=(VY,))
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"], v["andringsbegaran"]) == ("eskalerad", "mergen_foll", 17)
    assert p.aviseringar == [(a["nummer"], "mergen_foll")]
    assert not any(x[0] == "bygg_forhandsmiljo" for x in p.m.railway.anrop)
    assert not any(x[0] == "sla_ihop" for x in p.m.github.anrop)


@pytest.mark.anyio
@pytest.mark.parametrize("diff, granskade_vyer", [
    (andring_for("v1"), ("kampanjer",)),                                      # bilder, men på en annan vy
    (andring_for("v1") + diff_for("components/crm/app/Ny.tsx", "const b = 2;"), (VY, "okand")),  # okänd fil
])
async def test_bilder_som_inte_tacker_vyerna_ur_andringsfilen_ar_ett_nej(diff, granskade_vyer):
    """Vyerna räknas av dirigenten ur ändringsfilens filer, och granskarens bilder ska täcka
    varje vy. En fil utanför tabellen ger vyn `okand`, som ingen granskning kan täcka."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], diff=diff)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas"
    p.m.claude.granskningar[v["granskorning"]] = Granskning(
        "ja", andring_sha256=v["andring_sha256"], bilder=("bild/1440.png",), vyer=granskade_vyer)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["bilder_saknas"]
    assert p.publiceringar() == []


@pytest.mark.anyio
async def test_granskaren_nej_tva_ganger_eskalerar_och_ny_version_eller_saknade_bilder_ar_ett_nej():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    forsta = (await p.varv(a["id"]))[-1]
    p.koda_klart(a["nummer"], forsta)
    await p.kor()
    await p.kor()
    # Ett ja utan bilder räknas som nej.
    p.granska((await p.varv(a["id"]))[-1], bilder=(), vyer=())
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["granskarvarv"] == 1 and "bilder_saknas" in v["granskare_utslag"]["skal"]
    assert p.m.claude.anrop[-1][1]["granskarens_skal"] == ("bilder_saknas",)
    # Den nya kodningen är en ny körning, skriven på varvet före starten.
    assert v["kodkorning"] != forsta["kodkorning"] and p.m.claude.anrop[-1][1]["korning"] == v["kodkorning"]
    # Den nya kodningen (v2) går tillbaka genom grinden, och ett ja för en annan ändringsfil
    # än den grinden prövade är ett nej med skälet ny_version.
    p.koda_klart(a["nummer"], v, version="v2")
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and v["grind_utslag"]["andring_sha256"] == sha("v2")
    p.granska(v, version="v3")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and v["eskalering"] == "granskartaket" and "ny_version" in v["granskare_utslag"]["skal"]
    assert p.m.github.anrop == []  # ingenting publicerat


@pytest.mark.anyio
async def test_ett_ja_for_en_annan_kontrollsumma_ar_ett_nej_med_ny_version():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    await p.kor()
    await p.kor()
    p.granska((await p.varv(a["id"]))[-1], version="v1-annan")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["granskarvarv"]) == ("kodar", 1)
    assert v["granskare_utslag"]["skal"] == ["ny_version"] and p.publiceringar() == []


@pytest.mark.anyio
async def test_inte_riktigt_ger_nytt_varv_och_tredje_eskalerar():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    for nummer in (1, 2, 3):
        if nummer == 1:
            await _ett_varv_till_kunden(p, a, pr=10 + nummer, version=f"v{nummer}")
        else:
            await p.kor()  # underlaget för nästa varv
            pr, version = 10 + nummer, f"v{nummer}"
            v = (await p.varv(a["id"]))[-1]
            p.koda_klart(a["nummer"], v, version=version)
            await p.kor()
            await p.kor()
            p.granska((await p.varv(a["id"]))[-1], version=version)
            await p.kor()
            p.publicerad(v["gren"], pr=pr, version=f"c-{version}")
            await p.kor()
            await p.kor()
            p.m.github.andringar[pr] = Andring(version=f"c-{version}", kontroller="grona", oppen=False,
                                               ihopslagen=True, vyer=(VY,))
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
    kodningar_fore = [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"]
    await p.kor()  # kundens "det blev sämre": ett återställningsvarv i publiceras
    varven = await p.varv(a["id"])
    assert varven[0]["lage"] == "aterstalls"
    assert (varven[1]["slag"], varven[1]["lage"]) == ("aterstallning", "publiceras")
    await p.kor()  # återställningen publicerar förra varvets fil baklänges, utan agent
    forsta = varven[0]
    assert p.publiceringar()[-1] == {
        "arendenummer": a["nummer"], "varv": 2, "bas": BAS, "kodkorning": forsta["kodkorning"],
        "andring_sha256": forsta["andring_sha256"], "rubrik": f"{a['nummer']}: återställer varv 1",
        "text": d.aterstallningens_text(a["nummer"], 1),
        "commitrad": f"revert(ka): {a['nummer']} varv 1 återställs", "omvand": True,
    }
    assert [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"] == kodningar_fore
    # Samma väg som en rättning: förhandsvisning, ihopslagning, och sist en människa.
    gren = d.gren_for(a["nummer"], 2)
    p.publicerad(gren, pr=18, version="c-aterstall")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["gren"], v["andringsbegaran"]) == ("forhandsvisning", gren, 18)
    await p.kor()
    p.m.github.andringar[18] = Andring(version="c-aterstall", kontroller="grona", oppen=False, ihopslagen=True)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("aterstalld", "aterstalld")
    assert p.m.github.anrop[-1] == ("sla_ihop", {"nummer": 18, "version": "c-aterstall"})
    assert not any(namn == "starta_kodning" for namn, _ in p.m.claude.anrop[len(kodningar_fore):])


@pytest.mark.anyio
async def test_en_aterstallning_utan_publicerad_andring_gar_till_en_manniska():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    await p.s.skapa_ka_varv(a["id"], varv=2, slag="aterstallning", lage="publiceras")
    await p.s.andra_ka_varv(v["id"], falt={"lage": "aterstalls"})
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "publiceringen_foll") and p.publiceringar() == []


@pytest.mark.anyio
async def test_en_aterstallning_vars_artefakt_lopt_ut_gar_till_en_manniska():
    """Artefakten med förra varvets ändringsfil sparas i 90 dagar. Har den löpt ut kan flödet inte
    återställa: varvet eskaleras med `publiceringen_foll` och inget publiceras."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    forsta = (await p.varv(a["id"]))[-1]
    p.m.claude.utgangna.add(forsta["kodkorning"])
    publiceringar_fore = len(p.publiceringar())
    await p.s.andra_plattformsarende(a["id"], status="rattning_pagar", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag_samre", "meddelande": None, "synlig_for_kund": True,
                                               "aktor": "kund"})
    await p.kor()  # ett återställningsvarv i publiceras
    await p.kor()  # förra varvets artefakt har löpt ut
    v = (await p.varv(a["id"]))[-1]
    assert (v["slag"], v["lage"], v["eskalering"]) == ("aterstallning", "eskalerad", "publiceringen_foll")
    assert len(p.publiceringar()) == publiceringar_fore and p.aviseringar == [(a["nummer"], "publiceringen_foll")]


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
    """Ett varv i publiceras vars publicering aldrig når fram får sin gräns, och gränsen prövas
    innan hanteraren gör ett nytt anrop."""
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
    assert p.m.claude.anrop == [] and p.m.github.anrop == []


@pytest.mark.anyio
async def test_en_start_som_faller_gors_om_nasta_runda_med_samma_korning():
    """Planen 2026-12-13, uppgift 1.3: samma start två gånger är en körning, och en start
    som föll lämnar körningens id på varvet så att nästa runda gör om exakt den."""
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    p.m.claude.fall_nasta_start = True
    await p.kor(); await p.kor()                       # tagen, underlaget klart, starten faller
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["kodkorning"] and v["forsok"] == 0
    await p.kor()                                      # nästa runda startar om
    startade = [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"]
    assert len(startade) == 1 and startade[0]["korning"] == v["kodkorning"]


@pytest.mark.anyio
async def test_en_fallen_kodning_far_ett_forsok_till_sedan_manniska():
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(); await p.kor()
    forsta = (await p.varv(a["id"]))[-1]["kodkorning"]
    p.m.claude.kodningar[forsta] = Kodning("fel")            # maskinen dog, ingen kod
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["forsok"] == 1 and v["kodkorning"] != forsta
    p.m.claude.kodningar[v["kodkorning"]] = Kodning("fel")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "kodningen_foll")


@pytest.mark.anyio
@pytest.mark.parametrize("kod, skal", [
    ("tak_steg", "taket"), ("tak_kostnad", "taket"), ("utanfor_uppdraget", "utanfor_uppdraget"),
    ("kraver_backenden", "kraver_backenden"), ("kunde_inte_aterskapa", "kunde_inte_aterskapa"),
    ("avbojde", "kodningen_foll"), ("styrforsok", "styrforsok"),
])
async def test_en_kod_fran_agenten_gar_direkt_till_manniska_utan_nytt_forsok(kod, skal):
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(); await p.kor()
    v = (await p.varv(a["id"]))[-1]
    p.m.claude.kodningar[v["kodkorning"]] = Kodning("fel", kod=kod)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"], v["forsok"]) == ("eskalerad", skal, 0)


@pytest.mark.anyio
async def test_en_granskning_vars_start_foll_gors_om_med_samma_korning():
    """Granskningens id skrivs också på varvet före starten och görs om på samma sätt."""
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(); await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    await p.kor()                                      # ändringen klar -> grind
    p.m.claude.fall_nasta_start = True
    await p.kor()                                      # grinden godkänner, granskningens start faller
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and v["granskorning"]
    await p.kor()
    startade = [k for namn, k in p.m.claude.anrop if namn == "starta_granskning"]
    assert len(startade) == 1 and startade[0]["korning"] == v["granskorning"]
    assert (await p.varv(a["id"]))[-1]["lage"] == "granskas"


@pytest.mark.anyio
async def test_en_granskning_som_foll_eskaleras_direkt_och_inte_av_tidsgransen():
    """Granskningens körning föll, eller lyckades utan ett utslag i fast form (`Granskning("fel")`):
    varvet eskaleras i samma runda med `granskningen_foll`, och ingenting publiceras."""
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(); await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    await p.kor(); await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas"
    p.m.claude.granskningar[v["granskorning"]] = Granskning("fel")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "granskningen_foll")
    assert p.publiceringar() == []
    assert "granskningen_foll" in d.SAKRINGENS_SKAL


@pytest.mark.anyio
@pytest.mark.parametrize("status", [401, 404, 422])
async def test_en_avvisad_kodningsstart_eskaleras_direkt_utan_korningens_tak(status):
    """GitHub avvisade starten: ingen körning finns att vänta på. Varvet eskaleras i samma runda med
    `starten_avvisad`, och ingen kostnad bokförs för en kodning som aldrig kördes."""
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    p.m.claude.avvisa_starter = status
    await p.kor(); await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "starten_avvisad")
    assert int(v.get("kostnad_ore") or 0) == 0
    assert (await p.arende(a["id"]))["status"] == "undersoks"


@pytest.mark.anyio
async def test_en_avvisad_granskningsstart_och_publicering_eskaleras_direkt():
    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(); await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    await p.kor()                                      # ändringen klar -> grind
    p.m.claude.avvisa_starter = 403
    await p.kor()                                      # grinden godkänner, granskningens start avvisas
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "starten_avvisad")

    p = Prov(); a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_publiceras(p, a)
    assert v["lage"] == "publiceras"
    p.m.github.avvisa_starter = 422
    p.m.github.publiceringar.clear()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "starten_avvisad")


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


# -- Backendspåret (planen 2026-12-13, uppgift 5.1) -------------------------------------------

BACKEND_PA = SimpleNamespace(ka_pa=True, ka_backend_pa=True)
APPFIL = "snajp-support/app/leads/rakna.py"
APPENS_BAS = "def antal(rader):\n    return len(rader)\n"
NYTT_PROV = "from app.leads.rakna import antal\n\n\ndef test_tomma_rader():\n    assert antal([1, None]) == 1\n"


async def backendmodell(_):
    return json.dumps({"steg": "1. Öppna Leads. 2. Räkna raderna.", "vantat": "Att tomma rader inte räknas.",
                       "faktiskt": "Tomma rader räknas.", "kategori": "backend"})


def backenddiff(rad: str = "    return sum(1 for r in rader if r is not None)") -> str:
    """En ändrad fil i backenden och ett nytt prov, som git skriver dem."""
    provfil = "snajp-support/tests/leads/test_rakna.py"
    prov = "".join(f"+{r}\n" for r in NYTT_PROV.splitlines())
    return (
        f"diff --git a/{APPFIL} b/{APPFIL}\nindex 1111111..2222222 100644\n--- a/{APPFIL}\n+++ b/{APPFIL}\n"
        f"@@ -1,2 +1,2 @@\n def antal(rader):\n-    return len(rader)\n+{rad}\n"
        f"diff --git a/{provfil} b/{provfil}\nnew file mode 100644\n--- /dev/null\n+++ b/{provfil}\n"
        f"@@ -0,0 +1,{len(NYTT_PROV.splitlines())} @@\n{prov}"
    )


async def _backend_till_grinden(p: Prov, a: dict, settings, diff: str) -> dict:
    """Från ett nytt backendärende genom kodningen till grindens utslag."""
    for _ in range(2):  # tar ärendet, skriver underlaget och startar kodningen
        await d.kor(p.s, p.m, settings=settings, nu=NU, avisera=p.avisera, grind=d.las_grind(), modell=backendmodell)
    v = (await p.varv(a["id"]))[-1]
    if v["lage"] != "kodar":
        return v
    p.koda_klart(a["nummer"], v, diff=diff, commitrad=f"fix(leads): tomma rader räknas inte ({a['nummer']})",
                 rubrik=f"{a['nummer']}: räknaren", text=f"Ärende {a['nummer']}. Räknaren hoppar över tomma rader.{PR_AVSNITT}")
    for _ in range(2):  # ändringen klar -> grind, grindens utslag
        await d.kor(p.s, p.m, settings=settings, nu=NU, avisera=p.avisera, grind=d.las_grind(), modell=backendmodell)
    return (await p.varv(a["id"]))[-1]


@pytest.mark.anyio
async def test_backend_av_som_standard_gar_till_en_manniska():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, PA, backenddiff())
    assert v["lage"] == "eskalerad" and v["eskalering"] == "kraver_backenden"
    assert not [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"]
    assert p.m.github.lasta_filer == []


@pytest.mark.anyio
async def test_backend_pa_nar_den_kodande_agenten_och_grinden_provar_med_backendprofilen():
    p = Prov()
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, backenddiff())
    [kodning] = [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"]
    assert kodning["profil"] == "backend" and kodning["underlag"]["kategori"] == "backend"
    assert v["grind_utslag"]["godkand"] is True and v["lage"] == "granskas", v["grind_utslag"]
    # Den ändrade filen lästes hel på varvets bas; det nya provet finns inte där och lästes förgäves.
    assert (APPFIL, BAS) in p.m.github.lasta_filer
    assert all(ref == BAS for _, ref in p.m.github.lasta_filer)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("rad", "regel"),
    [('    return len(__import__("os").environ)', "förbjuden konstruktion"),
     ('    return len(rader)  # "https://samla.example.net"', None)],
    ids=["miljon_dynamiskt", "kommentar_med_adress"],
)
async def test_backend_pa_grinden_faller_en_elak_backendandring(rad, regel):
    p = Prov()
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, backenddiff(rad))
    if regel is None:
        # En kommentar är inte kod: syntaxträdet bär den inte, så den fäller inget.
        assert v["lage"] == "granskas", v["grind_utslag"]
        return
    assert v["lage"] == "eskalerad" and v["eskalering"] == "grinden_fallde"
    assert regel in {b["regel"] for b in v["grind_utslag"]["brister"]}


@pytest.mark.anyio
async def test_backend_pa_en_fil_som_inte_gar_att_lasa_pa_bas_faller():
    p = Prov()  # inga filer på bas
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, backenddiff())
    assert v["lage"] == "eskalerad"
    assert {b["regel"] for b in v["grind_utslag"]["brister"]} == {"hela filen saknas"}


@pytest.mark.anyio
async def test_backend_slagen_av_mitt_i_varvet_faller_backendandringen_i_grinden():
    p = Prov()
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    for _ in range(2):
        await d.kor(p.s, p.m, settings=BACKEND_PA, nu=NU, avisera=p.avisera, grind=d.las_grind(),
                    modell=backendmodell)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar"
    p.koda_klart(a["nummer"], v, diff=backenddiff())
    for _ in range(2):  # brytaren är av när grinden prövar: gränssnittets profil
        await d.kor(p.s, p.m, settings=PA, nu=NU, avisera=p.avisera, grind=d.las_grind(), modell=backendmodell)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and "spärrad fil" in {b["regel"] for b in v["grind_utslag"]["brister"]}
    assert p.m.github.lasta_filer == []
