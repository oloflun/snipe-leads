"""Slutprovet (planen 2026-12-13, uppgift 8.9): ett påhittat gränssnittsfel från anmälan till "Ute i Snajp".

Ett prov går hela vägen i minneslagret, med de påhittade motparterna och alla byggets brytare på:

  1. kunden anmäler felet i hjälprutan (den riktiga vägen POST /api/plattformsarenden),
  2. granskaren ser kundens sida, och sorteringen lägger ärendet i den kodande agentens spår,
  3. maskningen släpper underlaget: modellen fick kundens namn maskade, och underlaget håller,
  4. den kodande agenten och kodgranskaren går sina varv: första granskningen säger nej, andra ja,
  5. grinden släpper ändringen, och ändringen publiceras,
  6. slutkontrollen i kundens vy stämmer, och kunden får "Redo att testa",
  7. kunden svarar ja (den riktiga vägen POST /api/plattformsarenden/{id}/utslag),
  8. ändringsbegäran mot main öppnas och väntar på en människa, som slår ihop den,
  9. kontrollen i main stämmer, och läget blir `i_main` ("Ute i Snajp").

Samma ärende går också med alla brytare av (som i dag: ingenting rörs) och i skuggläget (inget av
det kunden ser ändras, och ingenting publiceras).

Brytarna "på" är alla som släpper något längs vägen: KA_PA, GRANSKARE_PA, KA_MASKNING_PA,
KA_BACKEND_PA, KA_KUNSKAP_PA, KA_MAIN_PA, KA_MANNISKANS_VAG_PA, KA_KRASCHRAPPORTER_PA, PROAKTIVA_PA
och MEJLINGANG_PA. Två står av med flit: KA_SKUGGA (eget prov nedan, den stoppar publiceringen) och
KA_BARA_KRASCHRAPPORTER (den spärrar kundens ärenden, alltså motsatsen till att släppa något).

Inget här når nätet, GitHub, Railway eller en modell. Alla namn och värden är påhittade.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

import pytest

from app.api import plattformsarenden
from app.config import get_settings
from app.granskare import miljolage
from app.ka import dirigent as d
from app.ka import tillstand
from app.ka.motparter import (
    Andring, Andringspaket, Granskning, Kodning, kunskapens_namn, mains_namn, publiceringens_namn,
)
from app.ka.pahittade import BAS, PR_AVSNITT, PahittadFangst, pahittade
from app.main import app
from tests.api.test_plattformsarenden import MASTER, _klient, hjalpnyckel
from tests.granskare.test_granskningens_start import BAS_URL, instaellningar, modellens_svar
from tests.ka.test_dirigent import VY, VYFIL, diff_for
from tests.ka.test_kunskapsfilen import CRM, CRM_BAS, kunskapsfil

PREVIEW = "https://forhand-exempel.invalid"
REPO = "exempel-org/exempel-repo"
#: Ändringsbegärans nummer i development och mot main, och kunskapsfilens egen.
PR, MAIN_PR, KUNSKAPENS_PR = 41, 512, 43
#: Rättningens commit i development (ändringsbegärans version), ihopslagningen mot main och
#: versionen som körs i main-miljön (en senare commit som innehåller ihopslagningen).
UTV, IHOP, MILJON = "3" * 40, "1" * 40, "2" * 40
#: Minneslagringen stämplar med den verkliga klockan: rundorna körs vid samma tid, så att inget
#: läge passerar sin tidsgräns medan provet går.
NU = datetime.now(timezone.utc)

ALLA_PA = instaellningar(
    ka_maskning_pa=True, ka_backend_pa=True, ka_kunskap_pa=True, ka_main_pa=True, ka_manniskans_vag_pa=True,
    ka_kraschrapporter_pa=True, ka_bara_kraschrapporter=False, ka_skugga=False, proaktiva_pa=True,
    mejlingang_pa=True, ka_slutkontroll_ursprung=PREVIEW, railway_git_branch="main",
    railway_git_commit_sha=MILJON, ka_github_repo=REPO,
)
SKUGGA = instaellningar(**{**vars(ALLA_PA), "ka_skugga": True})
ALLA_AV = instaellningar(
    ka_pa=False, granskare_pa=False, ka_maskning_pa=False, ka_backend_pa=False, ka_kunskap_pa=False,
    ka_main_pa=False, ka_manniskans_vag_pa=False, ka_kraschrapporter_pa=False, ka_skugga=False,
    proaktiva_pa=False, mejlingang_pa=False, ka_slutkontroll_ursprung="",
)

RAPPORTOR = "00000000-0000-4000-8000-0000000000d1"
SLUG = "provbolag-granssnitt"
BOLAG = "Provbolag Gränssnitt AB"
SIDA = "/dashboard/leads/kampanjer"

#: Kundens anmälan i hjälprutan. Inget av orden får nå en motpart, och namnen når inte heller
#: underlagets modell: de står i kundens ordlista och maskas.
ANMALAN = {
    "rapportor_user_id": RAPPORTOR, "rapportor_namn": "Ebba Lindqvist",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000d2", "kund_tenant_slug": SLUG,
    "vy": "egen", "roll": "owner", "besok_av_admin": False, "sida": SIDA,
    "gjorde": "Ebba Lindqvist på Provbolag Gränssnitt tryckte Spara i kampanjen Höstutskick",
    "hande": "Knappen Spara blev grå och kampanjen Höstutskick sparades inte",
    "vantade": "Att kampanjen sparas", "bild": None,
}
KUNDORD = ("Ebba", "Lindqvist", SLUG, "Provbolag", "Höstutskick")
MASKADE = ("Ebba", "Lindqvist", "Provbolag")

#: Ändringen i en vy och dess kontrollsumma.
DIFF = diff_for(VYFIL, "const avstangd = sparar || !andrad;")
SUMMA = hashlib.sha256(DIFF.encode("utf-8")).hexdigest()

_OVERGANG = re.compile(r"^(?P<nummer>\S+) v(?P<varv>\d+): (?P<fran>\w+) --(?P<handelse>\w+)--> (?P<till>\w+)(?: \(skuggläget\))?$")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def mejlen(monkeypatch) -> list[str]:
    """Dagens mejl om en ny felrapport, fångat: ärendenumren i den ordning de skulle ha skickats."""
    skickade: list[str] = []

    async def inget_mejl(**kw):
        skickade.append(kw["nummer"])
        return True

    monkeypatch.setattr(plattformsarenden, "skicka_felrapport", inget_mejl)
    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)
    monkeypatch.setattr(get_settings(), "ka_github_repo", REPO)
    return skickade


# -- Världen: motparterna svarar på det dirigenten bett om ---------------------------------------


class Modell:
    """En påhittad modell. Svarar med nästa svar i listan, sedan med det sista, och minns vad den fick."""

    def __init__(self, *svar: str) -> None:
        self.svar = list(svar)
        self.anrop: list[Any] = []

    async def __call__(self, meddelanden):
        self.anrop.append(meddelanden)
        return self.svar[min(len(self.anrop), len(self.svar)) - 1]


def _underlagets_svar() -> str:
    return json.dumps({"steg": "1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "vantat": "Att det sparas.",
                       "faktiskt": "Knappen blir grå.", "kategori": "granssnitt"})


class Varld:
    """Ett ärende, minneslagret bakom den riktiga appen och motparter som svarar på det dirigenten
    bett om, en runda i taget. Där en människa ska trycka (ändringsbegäran mot main) gör provet
    hennes del själv."""

    def __init__(self, storage: Any, *, settings: Any, kunskap: str | None = None) -> None:
        self.s = storage
        self.settings = settings
        #: Kunskapsfilen agenten lämnar bredvid rättningen (uppgift 5.5), eller None.
        self.kunskap = kunskap
        self.fangst = PahittadFangst()
        self.m = pahittade(fangst=self.fangst)
        self.m.github.filer[CRM] = CRM_BAS
        self.underlagsmodell = Modell(_underlagets_svar())
        # Granskarens modell: vid första besöket stämmer kundens rapport (felet syns), vid besöket i
        # main syns det inte längre.
        self.granskningsmodell = Modell(modellens_svar(stammer_med_kunden="ja"),
                                        modellens_svar(stammer_med_kunden="nej",
                                                       granskaren_sag="Knappen Spara sparar kampanjen."))
        self.slutmodell = Modell(json.dumps({"visar_vantat": "ja", "visar_faktiskt": "nej",
                                             "granskaren_sag": "Knappen Spara sparar.", "visshet": "hog"}))
        #: Kodgranskarens utslag per granskning, i ordning: nej först, sedan ja.
        self.kodgranskarens = ["nej", "ja"]
        self.arende: dict[str, Any] | None = None
        self.aviseringar: list[tuple[str, str]] = []
        self.logg: list[str] = []
        self.besvarade: set[str] = set()
        self.main_ihopslagen = False

    async def avisera(self, arende: dict[str, Any], kod: str) -> None:
        self.aviseringar.append((arende["nummer"], kod))

    async def varv(self) -> dict[str, Any] | None:
        return tillstand.aktuellt(await self.s.list_ka_varv(arende_ids=[self.arende["id"]]))

    async def runda(self) -> None:
        await self._svara()
        self.logg += await d.kor(self.s, self.m, settings=self.settings, nu=NU, avisera=self.avisera,
                                 grind=d.las_grind(), modell=self.underlagsmodell,
                                 granskningsmodell=self.granskningsmodell,
                                 kunskapens_grind=d.las_kunskapens_grind(), slutkontrollmodell=self.slutmodell)

    async def tills(self, *lagen: str, hogst: int = 14) -> dict[str, Any]:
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
            # Köraren: kodningen är klar och har lämnat ändringen som fil.
            self.besvarade.add(v["kodkorning"])
            self.m.claude.kodningar[v["kodkorning"]] = Kodning("klar", andring_sha256=SUMMA, kostnad_ore=3000)
            self.m.claude.paket[v["kodkorning"]] = Andringspaket(
                diff=DIFF, commitrad=f"fix(crm): knappen Spara ({nummer})", rubrik=f"{nummer}: knappen Spara",
                text=f"Ärende {nummer}. Rättar villkoret för knappen.{PR_AVSNITT}", vyer=(VY,), sha256=SUMMA,
                kunskap=self.kunskap,
                kunskap_sha256=hashlib.sha256(self.kunskap.encode("utf-8")).hexdigest() if self.kunskap else None)
        elif v["lage"] == "granskas" and v.get("granskorning") and v["granskorning"] not in self.besvarade:
            # Kodgranskaren: bilder som täcker vyn, och nästa beslut i ordningen.
            self.besvarade.add(v["granskorning"])
            beslut = self.kodgranskarens.pop(0) if self.kodgranskarens else "ja"
            self.m.claude.granskningar[v["granskorning"]] = Granskning(
                beslut, andring_sha256=v["andring_sha256"], bilder=("bild/1440.png", "bild/390.png"), vyer=(VY,),
                skal=("fel_lage",) if beslut == "nej" else ())
        elif v["lage"] == "publiceras" and publiceringens_namn(nummer, varv) in self.m.github.publiceringar:
            # Publiceringens arbetsflöde har öppnat ändringsbegäran mot development.
            self.m.github.grenar.setdefault(v["gren"], PR)
            self.m.github.andringar.setdefault(PR, Andring(version=UTV, kontroller="grona", vyer=(VY,)))
        elif v["lage"] == "forhandsvisning":
            self.m.railway.adresser[self.arende["id"]] = PREVIEW
        elif v["lage"] == "merge" and ("sla_ihop", {"nummer": PR, "version": UTV}) in self.m.github.anrop:
            # Dirigentens ihopslagning med development har gått igenom.
            self.m.github.andringar[PR] = Andring(version=UTV, kontroller="grona", oppen=False, ihopslagen=True,
                                                  vyer=(VY,), ihopslagen_som=UTV)
        elif v["lage"] == "vantar_main" and mains_namn(nummer, varv) in self.m.github.publiceringar \
                and not self.main_ihopslagen:
            # Publiceringen i main-läget har öppnat ändringsbegäran mot main. Den väntar på en människa.
            self.m.github.mot_main.setdefault(mains_namn(nummer, varv), MAIN_PR)
            self.m.github.andringar.setdefault(MAIN_PR, Andring(version=UTV, kontroller="grona"))
        k = v.get("kunskap") or {}
        if k.get("lage") == "publiceras" and kunskapens_namn(nummer, varv) in self.m.github.publiceringar:
            # Kunskapsfilens egen ändringsbegäran är öppen. Den väntar på en människa.
            self.m.github.grenar.setdefault(k["gren"], KUNSKAPENS_PR)
            self.m.github.andringar.setdefault(KUNSKAPENS_PR, Andring(version="k1", kontroller="grona"))

    def manniskan_slar_ihop_kunskapen(self) -> None:
        self.m.github.andringar[KUNSKAPENS_PR] = Andring(version="k1", kontroller="grona", oppen=False,
                                                         ihopslagen=True)

    def manniskan_slar_ihop_mot_main(self) -> None:
        """En människa slår ihop ändringsbegäran mot main, och versionen driftsätts i main."""
        self.main_ihopslagen = True
        self.m.github.andringar[MAIN_PR] = Andring(version=UTV, kontroller="grona", oppen=False, ihopslagen=True,
                                                   ihopslagen_som=IHOP)
        self.m.github.innehall.add((MILJON, IHOP))

    def vag(self) -> list[str]:
        """Varvens lägen i ordning ur dirigentens logg, med varvets nummer framför när det byter."""
        vag: list[str] = []
        for rad in self.logg:
            o = _OVERGANG.match(rad)
            if o and o["nummer"] == self.arende["nummer"]:
                if not vag or vag[-1] != o["fran"]:
                    vag.append(o["fran"])
                vag.append(o["till"])
        return vag

    def anrop(self, namn: str) -> list[dict[str, Any]]:
        return [k for n, k in self.m.claude.anrop + self.m.github.anrop + self.m.railway.anrop if n == namn]

    def alla_anrop(self) -> str:
        return json.dumps(self.m.claude.anrop + self.m.github.anrop + self.m.railway.anrop
                          + self.m.github.fragor_om_innehall, ensure_ascii=False, default=str)


async def _anmal(c, w: Varld) -> dict[str, Any]:
    """Kunden anmäler felet i hjälprutan, den väg Next-lagret tar."""
    await w.s.create_tenant(slug=SLUG, name=BOLAG)
    svar = await c.post("/api/plattformsarenden", headers=await hjalpnyckel(c), json=ANMALAN)
    assert svar.status_code == 201, svar.text
    # Mejlet till Snajp går efter svaret: vänta in det, som provet för vägen gör.
    await asyncio.gather(*list(plattformsarenden._pagaende))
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


async def _kundens_ja(c, hjalp: dict[str, str], arende_id: str) -> dict[str, Any]:
    svar = await c.post(f"/api/plattformsarenden/{arende_id}/utslag", headers=hjalp,
                        json={"rapportor_user_id": RAPPORTOR, "fungerar": True})
    assert svar.status_code == 200, svar.text
    return svar.json()


# -- Proven ------------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_ett_granssnittsfel_fran_anmalan_till_ute_i_snajp():
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, settings=ALLA_PA, kunskap=kunskapsfil())
        a = await _anmal(c, w)
        hjalp = await hjalpnyckel(c)

        # Granskaren ser kundens sida, och sorteringen lägger ärendet hos den kodande agenten.
        v = await w.tills("kodar")
        assert [x["adress"] for x in w.fangst.anrop] == [BAS_URL + SIDA]
        [granskning] = await w.s.list_granskningar(a["id"])
        assert granskning["utfall"] == "rapport" and granskning["rapport"]["kategori"] == "granssnitt"

        # Maskningen släppte underlaget: modellen fick namnen maskade, och underlaget bär inga kundord.
        assert w.underlagsmodell.anrop, "underlagets modell anropades aldrig"
        till_modellen = json.dumps(w.underlagsmodell.anrop, ensure_ascii=False, default=str)
        for ord in MASKADE:
            assert ord not in till_modellen, ord
        assert v["underlag"] and v["underlag"]["kategori"] == "granssnitt"
        for ord in KUNDORD:
            assert ord not in json.dumps(v["underlag"], ensure_ascii=False), ord

        # Den kodande agenten får uppdraget i gränssnittets profil (ingen profil i uppdraget).
        [kodning] = w.anrop("starta_kodning")
        assert "profil" not in kodning and kodning["underlag"]["kategori"] == "granssnitt"
        assert (kodning["korning"], kodning["bas"]) == (v["kodkorning"], BAS)

        # Grinden släpper ändringen; kodgranskaren säger nej första gången, och agenten får ett
        # varv till med skälet. Andra gången ja.
        v = await w.tills("granskas")
        assert v["grind_utslag"]["godkand"] is True and v["grind_utslag"]["vyer"] == [VY]
        v = await w.tills("kodar")
        assert v["granskare_utslag"]["beslut"] == "nej" and int(v["granskarvarv"]) == 1
        assert w.anrop("starta_kodning")[-1]["granskarens_skal"] == ("fel_lage",)
        assert w.anrop("publicera") == []

        # Andra granskningen säger ja, ändringen publiceras och slås ihop med development, och
        # slutkontrollen i kundens vy stämmer innan kunden får något att testa.
        v = await w.tills("hos_kunden")
        assert v["slutkontroll"]["utfall"] == "stammer" and len(w.slutmodell.anrop) == 1
        assert w.fangst.anrop[-1]["adress"] == PREVIEW + SIDA
        [publicering] = [k for k in w.anrop("publicera") if not k.get("kunskap")]
        assert publicering["andring_sha256"] == SUMMA == v["andring_sha256"] and publicering["omvand"] is False
        assert ("sla_ihop", {"nummer": PR, "version": UTV}) in w.m.github.anrop
        kund = await _kundens_vy(c, hjalp)
        assert kund["status"] == "redo_att_testa" and kund["testversion_url"] == PREVIEW
        assert kund["ka"]["i_forhandsvisning"] is True
        # Kunskapsfilen gick som en egen ändringsbegäran och väntar på en människa, som slår ihop den.
        assert v["kunskap"]["lage"] == "vantar_manniska" and v["kunskap"]["andringsbegaran"] == KUNSKAPENS_PR
        w.manniskan_slar_ihop_kunskapen()
        await w.runda()
        assert (await w.varv())["kunskap"]["lage"] == "ihopslagen"

        # Kunden svarar ja i hjälprutan. Ändringsbegäran mot main öppnas och väntar på en människa.
        await _kundens_ja(c, hjalp, a["id"])
        v = await w.tills("vantar_main")
        await w.runda()  # publiceringen i main-läget startas
        await w.runda()  # och har öppnat ändringsbegäran mot main
        v = await w.varv()
        assert (v["lage"], v["main_andringsbegaran"]) == ("vantar_main", MAIN_PR)
        [start] = w.anrop("publicera_main")
        assert (start["commit"], start["nummer"], start["bas"]) == (UTV, PR, BAS)
        for _ in range(2):
            await w.runda()
        v = await w.varv()
        assert v["lage"] == "vantar_main"
        assert [x for x in w.anrop("sla_ihop") if x["nummer"] == MAIN_PR] == []
        assert (a["nummer"], "vantar_main") in w.aviseringar
        kund = await _kundens_vy(c, hjalp)
        assert kund["status"] == "i_development" and not kund["testversion_url"]
        assert kund["ka"]["main"] == "vantar"

        # En människa slår ihop den, versionen driftsätts i main, och kontrollen i main stämmer.
        w.manniskan_slar_ihop_mot_main()
        v = await w.tills("lost")
        assert v["main_kontroll"]["utfall"] == "ja", v["main_kontroll"]
        assert w.fangst.anrop[-1]["adress"] == BAS_URL + SIDA
        kund = await _kundens_vy(c, hjalp)
        assert kund["status"] == "i_main" and not kund["testversion_url"]
        admin = await _adminens_vy(c, a["id"])
        assert admin["status"] == "i_main" and admin["ka_varv"][-1]["lage"] == "lost"
        # Kunden ser varje steg en gång: inga två synliga statushändelser i rad med samma status.
        steg = [h.get("status") for h in kund["handelser"] if h.get("typ") == "status"]
        assert all(x != y for x, y in zip(steg, steg[1:])), steg

        # Hela vägen: två granskningar i samma varv, och ingen ihopslagning mot main av dirigenten.
        assert w.vag() == ["underlag", "kodar", "grind", "granskas", "kodar", "grind", "granskas", "publiceras",
                           "forhandsvisning", "merge", "slutkontroll", "hos_kunden", "vantar_main",
                           "kontroll_main", "lost"], w.vag()
        assert len(w.anrop("starta_kodning")) == 2 and len(w.anrop("starta_granskning")) == 2
        assert [x for x in w.anrop("sla_ihop") if x["nummer"] != PR] == []
        # Rättningen och kunskapsfilen publicerades en gång var.
        rattning, kunskap = sorted(w.anrop("publicera"), key=lambda k: bool(k.get("kunskap")))
        assert not rattning.get("kunskap") and kunskap["kunskap"] is True
        # Inget av kundens ord nådde köraren, GitHub eller Railway.
        anrop = w.alla_anrop()
        for ord in KUNDORD:
            assert ord not in anrop, ord


@pytest.mark.anyio
async def test_en_artikel_som_fortfarande_vantar_haller_tillbaka_ute_i_snajp():
    """Samma väg, men kunskapsfilens ändringsbegäran är inte ihopslagen när kontrollen i main görs:
    villkoret för artikeln håller inte, en människa tar ärendet, och kunden ser aldrig "Ute i Snajp"."""
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, settings=ALLA_PA, kunskap=kunskapsfil())
        w.kodgranskarens = ["ja"]
        a = await _anmal(c, w)
        hjalp = await hjalpnyckel(c)
        await w.tills("hos_kunden")
        await _kundens_ja(c, hjalp, a["id"])
        await w.tills("vantar_main")
        await w.runda()
        await w.runda()
        assert (await w.varv())["main_andringsbegaran"] == MAIN_PR
        w.manniskan_slar_ihop_mot_main()
        v = await w.tills("lost", "eskalerad")
        assert (v["lage"], v["eskalering"]) == ("eskalerad", "kontroll_main_foll")
        assert v["main_kontroll"]["kunskapen"] is False and v["main_kontroll"]["utfall"] == "nej"
        assert v["main_kontroll"]["driftsatt"] is True and v["main_kontroll"]["sett"] is True
        assert v["kunskap"]["lage"] == "vantar_manniska"
        kund = await _kundens_vy(c, hjalp)
        assert kund["status"] == "i_development"
        assert "i_main" not in {h["status"] for h in kund["handelser"]}
        assert (a["nummer"], "kontroll_main_foll") in w.aviseringar


@pytest.mark.anyio
async def test_med_alla_brytare_av_gar_samma_arende_som_i_dag(mejlen):
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, settings=ALLA_AV)
        a = await _anmal(c, w)
        # Som i dag: anmälan ger Snajp ett mejl om den nya felrapporten, och bara det.
        assert mejlen == [a["nummer"]]
        hjalp = await hjalpnyckel(c)
        fore = await _kundens_vy(c, hjalp)
        admin_fore = await _adminens_vy(c, a["id"])
        for _ in range(4):
            await w.runda()
        # Ingen runda gjorde något: inget varv, ingen granskning, ingen motpart, ingen avisering.
        assert w.logg == []
        assert await w.s.list_ka_varv(arende_ids=[a["id"]]) == []
        assert await w.s.list_granskningar(a["id"]) == []
        assert w.fangst.anrop == [] and w.m.claude.anrop == [] and w.m.github.anrop == [] and w.m.railway.anrop == []
        assert w.underlagsmodell.anrop == [] and w.granskningsmodell.anrop == [] and w.aviseringar == []
        # Kunden och adminen ser exakt samma ärende som efter anmälan.
        assert await _kundens_vy(c, hjalp) == fore
        assert fore["status"] == "mottagen" and fore["ka"] is None
        assert await _adminens_vy(c, a["id"]) == admin_fore
        assert admin_fore["ka_varv"] == []
        assert mejlen == [a["nummer"]]


@pytest.mark.anyio
async def test_i_skugglaget_andras_inget_kunden_ser(mejlen):
    async with app.router.lifespan_context(app), _klient() as c:
        w = Varld(app.state.storage, settings=SKUGGA)
        a = await _anmal(c, w)
        hjalp = await hjalpnyckel(c)
        fore = await _kundens_vy(c, hjalp)
        w.kodgranskarens = ["ja"]
        v = await w.tills("skuggad")
        for _ in range(3):
            await w.runda()
        # Varvet gick till kodgranskarens ja i skuggläget, och sedan inte längre.
        assert v["skugga"] is True and v["skuggans_utfall"]["utfall"] == "hade_publicerats"
        assert (await w.varv())["lage"] == "skuggad"
        assert len(await w.s.list_ka_varv(arende_ids=[a["id"]])) == 1
        assert w.vag() == ["underlag", "kodar", "grind", "granskas", "skuggad"], w.vag()
        # Ingenting publicerades, slogs ihop, byggdes eller öppnades mot main, och ingen aviserades.
        assert w.anrop("publicera") == [] and w.anrop("publicera_main") == [] and w.anrop("sla_ihop") == []
        assert w.m.railway.anrop == [] and w.slutmodell.anrop == [] and w.aviseringar == []
        # Kunden ser exakt samma ärende som efter anmälan.
        efter = await _kundens_vy(c, hjalp)
        assert efter == fore, (fore, efter)
        assert efter["status"] == "mottagen" and efter["ka"] is None
        # Dagens mejl om anmälan gick som vanligt, och inget mer.
        assert mejlen == [a["nummer"]]
        anrop = w.alla_anrop()
        for ord in KUNDORD:
            assert ord not in anrop, ord
