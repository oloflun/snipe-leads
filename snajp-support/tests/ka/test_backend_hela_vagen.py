"""Fas 5:s slutprov: ett påhittat backendfel från anmälan till ändringsbegäran (planen 2026-12-13).

Planens "Klart när" för fas 5: ett påhittat backendfel går från anmälan till en ändringsbegäran
med ett prov som fällde före och går efter. Här går det hela vägen i ett prov:

  1. kunden anmäler felet i hjälprutan (den riktiga vägen POST /api/plattformsarenden),
  2. granskaren besöker sidan och sorteringen lägger ärendet i backendspåret,
  3. den kodande agenten får uppdraget i backendens profil,
  4. grinden släpper ändringen i backendens profil, utan bilder,
  5. ändringens nya prov körs på riktigt: det faller mot basen och går mot ändringen,
  6. ändringsbegäran öppnas utan automatisk merge, och varvet står i `vantar_manniska`,
  7. en människas merge för varvet vidare till kunden, och kundens ja stänger det,
  8. kunskapsfilen går som en egen ändringsbegäran, som också väntar på en människa.

Samma väg med `KA_BACKEND_PA` av slutar hos en människa, som före fas 5.

Allt annat än provkörningen i steg 5 är påhittat: motparterna (`app/ka/pahittade.py`) svarar
som köraren, GitHub och Railway gör, och modellerna är påhittade. Provkörningen gör det köraren
gör i granskningen: lägger ändringen på basen med git i en tom mapp och kör det nya provet med
pytest, en gång på basen och en gång efter ändringen.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.api import plattformsarenden
from app.config import get_settings
from app.granskare import miljolage
from app.ka import dirigent as d
from app.ka import kunskap as kunskapen
from app.ka import overlamning, raknaren, tillstand
from app.ka.motparter import (
    Andring, Andringspaket, Granskning, Kodning, kunskapens_namn, publiceringens_namn,
)
from app.ka.pahittade import BAS, PR_AVSNITT, PahittadFangst, pahittade
from app.main import app
from tests.api.test_plattformsarenden import MASTER, _klient, hjalpnyckel
from tests.granskare.test_granskningens_start import instaellningar, modellens_svar
from tests.ka.test_dirigent import APPENS_BAS, APPFIL, backenddiff, backendmodell
from tests.ka.test_kunskapsfilen import CRM, CRM_BAS, kunskapsfil

#: Backendspåret och kunskapsfilen på, med granskaren (sorteringen) och miljön som i
#: granskarens prov: ingen riktig kunddata, så modellerna får vara påhittade. Slutkontrollen
#: (uppgift 8.1b) öppnar sidan i förhandsmiljön innan kunden får något att testa.
PREVIEW = "https://forhand-exempel.invalid"
BACKEND_PA = instaellningar(ka_backend_pa=True, ka_kunskap_pa=True, ka_slutkontroll_ursprung=PREVIEW)
BACKEND_AV = instaellningar(ka_backend_pa=False, ka_kunskap_pa=True, ka_slutkontroll_ursprung=PREVIEW)
#: Minneslagringen stämplar med den verkliga klockan: rundorna körs vid samma tid, så att inget
#: läge passerar sin tidsgräns medan provet går.
NU = datetime.now(timezone.utc)
REPO = "exempel-org/exempel-repo"
PR, KUNSKAPENS_PR = 23, 31
RAPPORTOR = "00000000-0000-4000-8000-0000000000c1"
SLUG = "provbolag-backend"

#: Kundens anmälan i hjälprutan. Inget av orden får nå en motpart.
ANMALAN = {
    "rapportor_user_id": RAPPORTOR, "rapportor_namn": "Greta Gustavsson",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000c2", "kund_tenant_slug": SLUG,
    "vy": "leads", "roll": "owner", "besok_av_admin": False, "sida": "/dashboard/leads",
    "gjorde": "Laddade upp kundlistan från mässan i Jönköping",
    "hande": "Räknaren visade fler kontakter än listan hade",
    "vantade": "Bara de ifyllda raderna i räknaren", "bild": None,
}
KUNDORD = ("Greta Gustavsson", SLUG, "mässan i Jönköping", "fler kontakter än listan", "de ifyllda raderna")

#: Varvets väg ur dirigentens logg (`F-XXXX v1: från --händelse--> till`).
_OVERGANG = re.compile(r"^(?P<nummer>\S+) v(?P<varv>\d+): (?P<fran>\w+) --(?P<handelse>\w+)--> (?P<till>\w+)$")
_FILHUVUD = re.compile(r"^diff --git a/(\S+) b/(\S+)$", re.MULTILINE)
_NYTT_PROV = re.compile(r"^snajp-support/tests/(?:[A-Za-z0-9_]+/)*test_[A-Za-z0-9_]+\.py$")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _utan_mejl_och_paus(monkeypatch):
    async def inget_mejl(**_kw):
        return True

    monkeypatch.setattr(plattformsarenden, "skicka_felrapport", inget_mejl)
    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)
    # Adminens länk till ändringsbegäran byggs ur KA_GITHUB_REPO (uppgift 5.3).
    monkeypatch.setattr(get_settings(), "ka_github_repo", REPO)


# -- Provkörningen: det köraren gör i granskningen (uppgift 5.2) --------------------------------


def _git(mapp: Path, *argv: str, indata: str | None = None) -> None:
    # Indata som byte: en text i Windows får \r\n på vägen, och då passar diffen inte basen.
    svar = subprocess.run(["git", *argv], cwd=mapp, input=indata.encode("utf-8") if indata else None,
                          capture_output=True, timeout=60)
    assert svar.returncode == 0, svar.stderr.decode("utf-8", "replace")


def _pytest(mapp: Path, prov: list[str]) -> str:
    """Kör proven i mappen, avskilt från repots egna inställningar: "gar", "faller" eller
    "ej_kort" (provet gick inte att samla in eller köra)."""
    (mapp / "snajp-support" / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    svar = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *prov],
        cwd=mapp / "snajp-support", capture_output=True, text=True, timeout=120)
    return {0: "gar", 1: "faller"}.get(svar.returncode, "ej_kort")


def kor_provet_forst(diff: str, bas: dict[str, str], mapp: Path) -> tuple[str, dict[str, str]]:
    """Ändringens nya prov mot basen och mot ändringen. Ändringen läggs på basen med git apply
    i en egen tom utcheckning; provet mot basen är ändringens provfiler på basens kod. Ger
    utfallet i kontraktets form (`utslag.prov_forst`) och vad varje körning gav."""
    filer = [m.group(2) for m in _FILHUVUD.finditer(diff)]
    prov = [f for f in filer if _NYTT_PROV.match(f)]
    if not prov:
        return "inga_nya_prov", {}
    efter, fore = mapp / "efter", mapp / "fore"
    for rot in (efter, fore):
        for sokvag, text in bas.items():
            (rot / sokvag).parent.mkdir(parents=True, exist_ok=True)
            (rot / sokvag).write_bytes(text.encode("utf-8"))
    _git(efter, "init", "-q")
    _git(efter, "apply", "--whitespace=nowarn", "-", indata=diff)
    for sokvag in prov:
        (fore / sokvag).parent.mkdir(parents=True, exist_ok=True)
        (fore / sokvag).write_bytes((efter / sokvag).read_bytes())
    relativa = [p.removeprefix("snajp-support/") for p in prov]
    utfall = {"bas": _pytest(fore, relativa), "andringen": _pytest(efter, relativa)}
    if "ej_kort" in utfall.values():
        return "ej_kort", utfall
    if utfall["bas"] != "faller":
        return "faller_inte_forst", utfall
    if utfall["andringen"] != "gar":
        return "gar_inte_efter", utfall
    return "faller_forst", utfall


# -- Världen: motparterna svarar på det dirigenten bett om ---------------------------------------


def _summa(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Varld:
    """Ett ärende, minneslagret bakom den riktiga appen och motparter som svarar på det
    dirigenten bett om, en runda i taget. Ingen motpart svarar i `vantar_manniska`: där
    väntar varvet på en människa, och provet gör hennes del själv."""

    def __init__(self, storage: Any, mapp: Path, *, settings: Any, diff: str | None = None) -> None:
        self.s = storage
        self.mapp = mapp
        self.settings = settings
        self.diff = diff or backenddiff()
        self.kunskap = kunskapsfil()
        self.fangst = PahittadFangst()
        self.m = pahittade(fangst=self.fangst)
        self.m.github.filer.update({APPFIL: APPENS_BAS, CRM: CRM_BAS})
        self.granskningsmodell = _Modell(modellens_svar("backend"))
        #: Slutkontrollens påhittade modell (uppgift 8.1b): det stämmer.
        self.slutmodell = _Modell(json.dumps({"visar_vantat": "ja", "visar_faktiskt": "nej",
                                              "granskaren_sag": "Listan visar raderna.", "visshet": "hog"}))
        self.arende: dict[str, Any] | None = None
        self.aviseringar: list[tuple[str, str]] = []
        self.logg: list[str] = []
        self.besvarade: set[str] = set()
        self.provkorningar: list[tuple[str, dict[str, str]]] = []

    async def avisera(self, arende: dict[str, Any], kod: str) -> None:
        self.aviseringar.append((arende["nummer"], kod))

    async def varv(self) -> dict[str, Any]:
        return tillstand.aktuellt(await self.s.list_ka_varv(arende_ids=[self.arende["id"]]))

    async def runda(self) -> None:
        await self._svara()
        self.logg += await d.kor(self.s, self.m, settings=self.settings, nu=NU, avisera=self.avisera,
                                 grind=d.las_grind(), modell=backendmodell,
                                 granskningsmodell=self.granskningsmodell,
                                 kunskapens_grind=d.las_kunskapens_grind(),
                                 slutkontrollmodell=self.slutmodell)

    async def tills(self, *lagen: str, hogst: int = 12) -> dict[str, Any]:
        for _ in range(hogst):
            await self.runda()
            v = await self.varv()
            if v and v["lage"] in lagen:
                return v
        raise AssertionError(f"varvet nådde inte {lagen}: {(await self.varv() or {}).get('lage')}, {self.logg}")

    async def _svara(self) -> None:
        v = await self.varv() if self.arende else None
        if v is None:
            return
        nummer, varv = self.arende["nummer"], int(v["varv"])
        if v["lage"] == "kodar" and v.get("kodkorning") and v["kodkorning"] not in self.besvarade:
            # Köraren: körningen är klar och har lämnat ändringen och kunskapsfilen som filer.
            self.besvarade.add(v["kodkorning"])
            self.m.claude.kodningar[v["kodkorning"]] = Kodning("klar", andring_sha256=_summa(self.diff),
                                                               kostnad_ore=4000)
            self.m.claude.paket[v["kodkorning"]] = Andringspaket(
                diff=self.diff, commitrad=f"fix(leads): räknaren hoppar över tomma rader ({nummer})",
                rubrik=f"{nummer}: räknaren", text=f"Ärende {nummer}. Räknaren hoppar över tomma rader.{PR_AVSNITT}",
                vyer=(), sha256=_summa(self.diff), kunskap=self.kunskap, kunskap_sha256=_summa(self.kunskap))
        elif v["lage"] == "granskas" and v.get("granskorning") and v["granskorning"] not in self.besvarade:
            # Köraren hämtar kodningens ändring, prövar summan och kör det nya provet två gånger.
            self.besvarade.add(v["granskorning"])
            paket = self.m.claude.paket[v["kodkorning"]]
            assert _summa(paket.diff) == v["andring_sha256"]
            prov_forst, utfall = kor_provet_forst(paket.diff, dict(self.m.github.filer),
                                                  self.mapp / v["granskorning"])
            self.provkorningar.append((prov_forst, utfall))
            self.m.claude.granskningar[v["granskorning"]] = Granskning(
                "ja", andring_sha256=v["andring_sha256"], vyer=("okand",), prov_forst=prov_forst)
        elif v["lage"] == "publiceras" and publiceringens_namn(nummer, varv) in self.m.github.publiceringar:
            # Publiceringens arbetsflöde har öppnat ändringsbegäran. Ingen automatisk merge: bara
            # dirigentens slaihop kan slå ihop, och den ska aldrig anropas här.
            self.m.github.grenar.setdefault(v["gren"], PR)
            self.m.github.andringar.setdefault(PR, Andring(version="c-b1", kontroller="grona"))
        elif v["lage"] == "forhandsvisning":
            self.m.railway.adresser[self.arende["id"]] = PREVIEW
        k = v.get("kunskap") or {}
        if k.get("lage") == "publiceras" and kunskapens_namn(nummer, varv) in self.m.github.publiceringar:
            self.m.github.grenar.setdefault(k["gren"], KUNSKAPENS_PR)
            self.m.github.andringar.setdefault(KUNSKAPENS_PR, Andring(version="k1", kontroller="grona"))

    def vag(self) -> list[str]:
        """Varvets lägen i ordning, ur dirigentens logg."""
        vag: list[str] = []
        for rad in self.logg:
            o = _OVERGANG.match(rad)
            if o and o["nummer"] == self.arende["nummer"]:
                vag = vag or [o["fran"]]
                assert vag[-1] == o["fran"], rad
                vag.append(o["till"])
        return vag

    def anrop(self, namn: str) -> list[dict[str, Any]]:
        return [k for n, k in self.m.claude.anrop + self.m.github.anrop + self.m.railway.anrop if n == namn]


class _Modell:
    """Granskarens påhittade modell för rapporten om kundens sida."""

    def __init__(self, svar: str) -> None:
        self.svar = svar
        self.anrop = 0

    async def __call__(self, _meddelanden):
        self.anrop += 1
        return self.svar


async def _anmal(c, w: Varld) -> dict[str, Any]:
    """Kunden anmäler felet i hjälprutan, den väg Next-lagret tar."""
    await w.s.create_tenant(slug=SLUG, name="Provbolag Backend AB")
    svar = await c.post("/api/plattformsarenden", headers=await hjalpnyckel(c), json=ANMALAN)
    assert svar.status_code == 201, svar.text
    w.arende = await w.s.hamta_plattformsarende(svar.json()["id"])
    assert (w.arende["status"], w.arende["kalla"], w.arende["ingang"]) == ("mottagen", "kund", "hjalpruta")
    return w.arende


async def _kundens_vy(c, hjalp: dict[str, str]) -> dict[str, Any]:
    [vy] = (await c.get(f"/api/plattformsarenden?rapportor={RAPPORTOR}", headers=hjalp)).json()["arenden"]
    return vy


async def _adminens_vy(c, arende_id: str) -> dict[str, Any]:
    svar = await c.get("/api/admin/plattformsarenden", headers=MASTER)
    [vy] = [a for a in svar.json()["arenden"] if a["id"] == arende_id]
    return vy


# -- Proven ------------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_ett_backendfel_fran_anmalan_till_en_andringsbegaran_som_en_manniska_slar_ihop(tmp_path):
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, tmp_path, settings=BACKEND_PA)
        a = await _anmal(c, w)
        hjalp = await hjalpnyckel(c)

        # Granskaren besöker kundens sida, och sorteringen lägger ärendet i backendspåret.
        v = await w.tills("kodar")
        assert [x["adress"] for x in w.fangst.anrop] == ["http://localhost:3000/dashboard/leads"]
        [granskning] = await w.s.list_granskningar(a["id"])
        assert granskning["utfall"] == "rapport" and granskning["rapport"]["kategori"] == "backend"
        assert f"{a['nummer']}: sorterad i backend" in w.logg

        # Den kodande agenten får uppdraget i backendens profil, med underlaget och utan kundens ord.
        [kodning] = w.anrop("starta_kodning")
        assert kodning["profil"] == "backend" and kodning["underlag"]["kategori"] == "backend"
        assert (kodning["korning"], kodning["bas"]) == (v["kodkorning"], BAS)

        # Grinden släpper ändringen i backendens profil, utan krav på bilder, och läste den ändrade
        # filen hel på varvets bas. Kunskapsfilen prövas i sin egen grind.
        v = await w.tills("granskas")
        g = v["grind_utslag"]
        assert (g["godkand"], g["profil"], g["utan_bilder"]) == (True, "backend", True), g
        assert (APPFIL, BAS) in w.m.github.lasta_filer
        assert v["kunskap"]["lage"] == "godkand" and v["kunskap"]["brister"] == []

        # Granskningen kör ändringens nya prov på riktigt: det faller mot basen och går mot ändringen.
        v = await w.tills("publiceras")
        assert w.provkorningar == [("faller_forst", {"bas": "faller", "andringen": "gar"})]
        assert v["granskare_utslag"]["beslut"] == "ja"
        assert v["granskare_utslag"]["prov_forst"] == "faller_forst"

        # Ändringsbegäran öppnas, förhandsmiljön byggs, och varvet väntar på en människa: dirigenten
        # slår aldrig ihop en backendändring.
        v = await w.tills("vantar_manniska")
        assert (v["andringsbegaran"], v["version"], v["forhandsvisning_url"]) == (PR, "c-b1", PREVIEW)
        rattning, kunskap = sorted(w.anrop("publicera"), key=lambda k: bool(k.get("kunskap")))
        assert rattning["omvand"] is False and not rattning.get("kunskap")
        assert rattning["andring_sha256"] == _summa(w.diff) == v["andring_sha256"]
        assert kunskap["kunskap"] is True and kunskap["kunskap_sha256"] == _summa(w.kunskap)
        for _ in range(3):
            await w.runda()
        v = await w.varv()
        assert v["lage"] == "vantar_manniska" and w.anrop("sla_ihop") == []
        assert w.aviseringar.count((a["nummer"], "vantar_manniska")) == 1

        # Kunskapsfilen är en egen ändringsbegäran, som också väntar på en människa.
        assert v["kunskap"]["lage"] == "vantar_manniska" and v["kunskap"]["andringsbegaran"] == KUNSKAPENS_PR
        assert v["kunskap"]["gren"] == kunskapens_namn(a["nummer"], 1) != v["gren"]
        assert w.aviseringar.count((a["nummer"], kunskapen.VANTAR)) == 1

        # Kunden ser Rättning pågår och ingen förhandsvisning; adminen ser raden med länken.
        kund = await _kundens_vy(c, hjalp)
        assert kund["status"] == "rattning_pagar" and not kund["testversion_url"]
        assert kund["ka"]["i_forhandsvisning"] is False
        admin = await _adminens_vy(c, a["id"])
        assert admin["ka_varv"][-1]["lage"] == "vantar_manniska"
        assert admin["ka_varv"][-1]["andringsbegaran_url"] == f"https://github.com/{REPO}/pull/{PR}"

        # En människa slår ihop ändringsbegäran som den är: varvet går vidare till kunden, efter
        # slutkontrollen i förhandsmiljön (uppgift 8.1b).
        w.m.github.andringar[PR] = Andring(version="c-b1", kontroller="grona", oppen=False, ihopslagen=True)
        v = await w.tills("hos_kunden")
        assert v["slutkontroll"]["utfall"] == "stammer" and w.slutmodell.anrop == 1
        assert w.fangst.anrop[-1]["adress"] == PREVIEW + "/dashboard/leads"
        kund = await _kundens_vy(c, hjalp)
        assert kund["status"] == "redo_att_testa" and kund["testversion_url"] == PREVIEW
        assert kund["ka"]["i_forhandsvisning"] is True
        # Och kunskapsfilens ändringsbegäran, för sig.
        w.m.github.andringar[KUNSKAPENS_PR] = Andring(version="k1", kontroller="grona", oppen=False, ihopslagen=True)
        await w.runda()
        varven = await w.s.list_ka_varv(arende_ids=[a["id"]])
        assert varven[-1]["kunskap"]["lage"] == "ihopslagen"
        # Räknaren (uppgift 5.4) ser båda: ihopslagna av en människa och orörda.
        assert raknaren.backendens_ihopslagningar(varven, sedan=NU.replace(day=1)) == {
            "ihopslagna": 1, "utan_andring": 1}
        assert raknaren.kunskapens_ihopslagningar(varven, sedan=NU.replace(day=1)) == {
            "ihopslagna": 1, "utan_andring": 1}

        # Kundens ja: rättningen är klar i development.
        await w.s.andra_plattformsarende(a["id"], status="kund_godkand", kraver_status=("redo_att_testa",),
                                         handelse={"typ": "utslag", "meddelande": None, "synlig_for_kund": True,
                                                   "aktor": "kund"})
        v = await w.tills("lost")
        assert (await w.s.hamta_plattformsarende(a["id"]))["status"] == "i_development"

        # Hela vägen, ett varv, och ingen ihopslagning startad av dirigenten.
        assert w.vag() == ["underlag", "kodar", "grind", "granskas", "publiceras", "forhandsvisning",
                           "vantar_manniska", "slutkontroll", "hos_kunden", "lost"]
        assert w.anrop("sla_ihop") == [] and len(w.anrop("starta_kodning")) == 1
        # Inget av kundens ord nådde köraren, GitHub eller Railway.
        anrop = json.dumps(w.m.claude.anrop + w.m.github.anrop + w.m.railway.anrop, ensure_ascii=False,
                           default=str)
        for ord in KUNDORD:
            assert ord not in anrop, ord


@pytest.mark.anyio
async def test_ett_nytt_prov_som_inte_faller_mot_basen_publiceras_aldrig(tmp_path):
    """Samma väg, men ändringens prov går redan på basen: provkörningen säger det, och dirigenten
    skickar ändringen tillbaka till agenten med granskarens skäl."""
    diff = backenddiff().replace("antal([1, None]) == 1", "antal([1, 2]) == 2")
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, tmp_path, settings=BACKEND_PA, diff=diff)
        a = await _anmal(c, w)
        await w.tills("granskas")
        await w.runda()  # provkörningen och utslaget, i samma runda
        v = await w.varv()
        assert w.provkorningar == [("faller_inte_forst", {"bas": "gar", "andringen": "gar"})]
        assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["prov_faller_inte_forst"]
        assert w.anrop("publicera") == [] and w.anrop("sla_ihop") == []
        assert w.anrop("starta_kodning")[-1]["granskarens_skal"] == ("prov_faller_inte_forst",)
        assert a["nummer"] not in {n for n, _ in w.aviseringar}


@pytest.mark.anyio
async def test_med_backendsparet_av_slutar_samma_arende_hos_en_manniska(tmp_path):
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, tmp_path, settings=BACKEND_AV)
        a = await _anmal(c, w)
        v = await w.tills("eskalerad")
        for _ in range(3):
            await w.runda()
        varven = await w.s.list_ka_varv(arende_ids=[a["id"]])
        assert len(varven) == 1 and (varven[0]["lage"], varven[0]["eskalering"]) == ("eskalerad", "kraver_backenden")
        # Granskaren såg sidan och sorteringen lämnade ärendet till en människa: ingen agent,
        # ingen fil läst, ingen ändringsbegäran och ingen förhandsmiljö.
        assert len(w.fangst.anrop) == 1
        assert w.m.claude.anrop == [] and w.m.github.anrop == [] and w.m.railway.anrop == []
        assert w.m.github.lasta_filer == []
        assert w.aviseringar == [(a["nummer"], "kraver_backenden")]
        arende = await w.s.hamta_plattformsarende(a["id"])
        assert arende["status"] == "undersoks" and not arende.get("testversion_url")
        kort = overlamning.kort(arende, varven, [], settings=SimpleNamespace(granskare_pa=True))
        assert kort is not None and kort["skal"] == "kraver_backenden"
