"""Tio påhittade ärenden från anmälan till granskad ändring (planen 2026-12-13, uppgift 1.10).

Ett prov, en databas (minneslagret) och en klocka som provet flyttar. Alla tio ärenden går
mot samma påhittade motparter (`app/ka/pahittade.py`), och varje motpart svarar enligt
ärendets manus: inget talar med GitHub, Claude eller Railway, och ingen modell anropas.

Ärendena är olika slags fel och går tillsammans igenom planens svåra vägar:

  1. går rakt igenom, men anmäls medan säkringen har gått och tas först när agenten återupptas
  2. kodningen dör och görs om (dessutom medan pausen gäller, så att omstarten väntar in den)
  3. granskaren säger nej och sedan ja, och anmäls när månadstaket är nått: tas först nästa månad
  4. grinden fäller ändringen, som bär kundens ord
  5. publiceringen faller
  6. ändringen har en konflikt med development
  7. pausen kommer mitt i: kodningen läses färdigt, granskningen väntar och startas efter
     återupptagandet med samma körning
  8. agenten avböjer
  9. kodningen dör två gånger
 10. kodningen svarar aldrig: lägets tidsgräns tar den, och säkringen går (8, 9 och 10 i rad)

Månadstaket nås när ärende 1 får sin kostnad: alla varv i månaden räknas, även de döda med
körningens hela tak.

Efter varje runda prövas planens "Klart när": inget varv står i ett aktivt läge längre än
lägets tidsgräns (`tillstand.TIDSGRANSER`). Ett varv vars start pausen hoppade över räknas
inte medan pausen gäller, och räknar efter pausen från dess slut. Pausens perioder förs av provet
självt, så att kontrollen inte upprepar dirigentens egen räkning.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Awaitable, Callable

import pytest

from app.ka import dirigent as d
from app.ka import tillstand
from app.ka.motparter import Andring, Andringspaket, Granskning, Kodning, kontrollsumma, publiceringens_namn
from app.ka.pahittade import pahittade
from app.storage.memory import MemoryStorage

#: En påslagen miljö med planens förval för taken (config.py, uppgift 1.9).
TAK = SimpleNamespace(ka_pa=True, ka_tak_ore_korning=15000, ka_tak_ore_manad=150000, ka_sakring_fel_i_rad=3)
#: Provets första dag: några dagar före ett månadsskifte, så att månadstaket går att se släppa.
START = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)
NASTA_MANAD = datetime(2027, 1, 1, 8, 0, tzinfo=timezone.utc)

VYFIL = "components/crm/app/OversiktVy.tsx"
VY = "oversikt"
BILDER = ("bild/1440.png", "bild/390.png")
#: Kostnaden för en kodning som lämnat sitt resultat, i öre.
KOSTNAD = 14000

RAKA_VAGEN = ["underlag", "kodar", "grind", "granskas", "publiceras", "forhandsvisning", "merge", "hos_kunden",
              "lost"]
_OVERGANG = re.compile(r"^(?P<nummer>\S+) v(?P<varv>\d+): (?P<fran>\w+) --(?P<handelse>\w+)--> (?P<till>\w+)$")


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Klocka:
    """Provets klocka. Dirigenten får `tid` som sitt nu, och minneslagret stämplar med samma
    klocka (aldrig samma stämpel två gånger, som appens egen klocka)."""

    def __init__(self, start: datetime) -> None:
        self.tid = start
        self._sista = start - timedelta(microseconds=1)

    def stampel(self) -> str:
        t = max(self.tid, self._sista + timedelta(microseconds=1))
        self._sista = t
        return t.isoformat()

    def fram(self, **langd: float) -> None:
        self.tid += timedelta(**langd)


async def _modell(_meddelanden: list[dict[str, str]]) -> str:
    """Underlaget skrivs av en påhittad modell: samma tvättade underlag för varje ärende."""
    return json.dumps({"steg": "1. Öppna sidan. 2. Tryck på Spara.", "vantat": "Att ändringen sparas.",
                       "faktiskt": "Ingenting händer.", "kategori": "granssnitt"})


@dataclass
class Manus:
    """Ett ärende och hur motparterna svarar i varje läge. Svaren läggs hos de påhittade
    motparterna före varje runda; dirigenten läser dem som den läser de riktiga."""

    nummer_i_provet: int
    namn: str
    gjorde: str
    hande: str
    vantade: str
    vag: list[str]
    slut: tuple[str, str | None]
    #: Kodningens svar: "klar", "dor_forst", "dor_alltid", "svarar_inte", "avbojer" eller
    #: "vantar_pa_klartecken".
    kodning: str = "klar"
    granskaren_nej_forst: bool = False
    publiceringen_faller: bool = False
    konflikt: bool = False
    #: En fras ur kundens text som agenten (felaktigt) skriver in i ändringen.
    kundens_ord: str | None = None
    klartecken: bool = False
    arende: dict[str, Any] | None = None
    besvarade: set[str] = field(default_factory=set)
    kodningar: int = 0

    @property
    def pr(self) -> int:
        return 100 + self.nummer_i_provet

    def falt(self) -> dict[str, Any]:
        i = self.nummer_i_provet
        return {
            "rapportor_user_id": f"00000000-0000-4000-8000-{i:012d}", "rapportor_namn": f"Provare {chr(64 + i)}",
            "kund_workspace_id": f"00000000-0000-4000-8000-{100 + i:012d}", "kund_tenant_slug": f"provbolag-{i}",
            "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
            "gjorde": self.gjorde, "hande": self.hande, "vantade": self.vantade,
        }

    def kundord(self) -> list[str]:
        f = self.falt()
        return [f["rapportor_namn"], f["kund_tenant_slug"], self.gjorde, self.hande, self.vantade]

    def kodningens_svar(self, v: dict[str, Any]) -> Kodning | str | None:
        if self.kodning == "dor_forst":
            return Kodning("fel") if int(v.get("forsok") or 0) == 0 else "klar"
        if self.kodning == "dor_alltid":
            return Kodning("fel")  # maskinen dog: inget resultat.json, ingen kod
        if self.kodning == "svarar_inte":
            return None
        if self.kodning == "avbojer":
            return Kodning("fel", kostnad_ore=9000, kod="avbojde")
        if self.kodning == "vantar_pa_klartecken":
            return "klar" if self.klartecken else None
        return "klar"

    async def svara(self, w: "Varld") -> None:
        if self.arende is None:
            return
        v = tillstand.aktuellt(await w.s.list_ka_varv(arende_ids=[self.arende["id"]]))
        if v is None:
            return
        lage, nummer = v["lage"], self.arende["nummer"]
        if lage == "kodar" and v.get("kodkorning") and v["kodkorning"] not in self.besvarade:
            svar = self.kodningens_svar(v)
            if svar is None:
                return
            self.besvarade.add(v["kodkorning"])
            if svar == "klar":
                self._koda_klart(w, v)
            else:
                w.m.claude.kodningar[v["kodkorning"]] = svar
        elif lage == "granskas" and v.get("granskorning") and v["granskorning"] not in self.besvarade:
            self.besvarade.add(v["granskorning"])
            nej = self.granskaren_nej_forst and int(v.get("granskarvarv") or 0) == 0
            w.m.claude.granskningar[v["granskorning"]] = Granskning(
                "nej" if nej else "ja", andring_sha256=v["andring_sha256"], bilder=BILDER, vyer=(VY,),
                skal=("bild_visar_fel",) if nej else ())
        elif lage == "publiceras":
            if self.publiceringen_faller:
                w.m.github.publiceringar[publiceringens_namn(nummer, int(v["varv"]))] = "fel"
            elif self.pr not in w.m.github.andringar:
                # Publiceringens arbetsflöde har öppnat ändringsbegäran på grenen.
                w.m.github.grenar[v["gren"]] = self.pr
                w.m.github.andringar[self.pr] = Andring(version=f"c-{self.pr}", kontroller="grona",
                                                        konflikt=self.konflikt, vyer=(VY,))
        elif lage == "forhandsvisning":
            w.m.railway.adresser[self.arende["id"]] = f"https://forhand-{self.pr}.invalid"
        elif lage == "merge" and ("sla_ihop", {"nummer": self.pr, "version": f"c-{self.pr}"}) in w.m.github.anrop:
            w.m.github.andringar[self.pr] = Andring(version=f"c-{self.pr}", kontroller="grona", oppen=False,
                                                    ihopslagen=True, vyer=(VY,))

    def _koda_klart(self, w: "Varld", v: dict[str, Any]) -> None:
        """Körningen är klar och har lämnat sin ändring som fil hos köraren."""
        self.kodningar += 1
        nummer = self.arende["nummer"]
        diff = (f"diff --git a/{VYFIL} b/{VYFIL}\n--- a/{VYFIL}\n+++ b/{VYFIL}\n@@ -1,1 +1,2 @@\n"
                f" const a = 1;\n+const avstangd = sparar || !andrad; // {self.namn} r{self.kodningar}\n")
        if self.kundens_ord:
            diff += f"+// {self.kundens_ord}\n"
        summa = kontrollsumma(diff)
        w.m.claude.kodningar[v["kodkorning"]] = Kodning("klar", andring_sha256=summa, kostnad_ore=KOSTNAD)
        w.m.claude.paket[v["kodkorning"]] = Andringspaket(
            diff=diff, commitrad=f"fix(crm): villkoret för knappen ({nummer})",
            rubrik=f"{nummer}: villkoret för knappen", text=f"Ärende {nummer}. Rättar villkoret för knappen.",
            vyer=(VY,), sha256=summa)


def manusen() -> dict[int, Manus]:
    granskad_men_fallen = ["underlag", "kodar", "grind", "granskas", "publiceras", "eskalerad"]
    alla = [
        Manus(1, "rakt_igenom", "Öppnade översikten och sorterade kolumnen efter datum.",
              "Raderna hoppade tillbaka.", "Att sorteringen ligger kvar.", RAKA_VAGEN, ("lost", None)),
        Manus(2, "kodningen_dor", "Filtrerade listan på vecka och laddade om sidan.", "Filtret försvann.",
              "Att filtret står kvar.", RAKA_VAGEN, ("lost", None), kodning="dor_forst"),
        Manus(3, "granskaren_nej_sedan_ja", "Drog ett kort mellan två kolumner i tavlan.",
              "Kortet studsade tillbaka.", "Att kortet flyttas.",
              ["underlag", "kodar", "grind", "granskas", "kodar", "grind", "granskas", "publiceras",
               "forhandsvisning", "merge", "hos_kunden", "lost"], ("lost", None), granskaren_nej_forst=True),
        Manus(4, "grinden_faller", "Bytte färg på etiketten i översikten och sparade.", "Färgen blev som förut.",
              "Att färgen sparas.", ["underlag", "kodar", "grind", "eskalerad"], ("eskalerad", "grinden_fallde"),
              kundens_ord="Bytte färg på etiketten i översikten"),
        Manus(5, "publiceringen_faller", "Tryckte på Exportera i rapportvyn.", "Ingen fil kom.",
              "En fil att spara.", granskad_men_fallen, ("eskalerad", "publiceringen_foll"),
              publiceringen_faller=True),
        Manus(6, "konflikt", "Ändrade rubriken på en anteckning.", "Rubriken klipptes av.", "Hela rubriken.",
              granskad_men_fallen, ("eskalerad", "mergen_foll"), konflikt=True),
        Manus(7, "paus_mitt_i", "Öppnade kalendern i mobilen och bytte månad.",
              "Pilarna hamnade utanför skärmen.", "Att pilarna syns.", RAKA_VAGEN, ("lost", None),
              kodning="vantar_pa_klartecken"),
        Manus(8, "agenten_avbojer", "Bad om att få hela listan som utskrift.", "Det fanns ingen knapp för det.",
              "En utskriftsknapp.", ["underlag", "kodar", "eskalerad"], ("eskalerad", "kodningen_foll"),
              kodning="avbojer"),
        Manus(9, "dor_tva_ganger", "Öppnade inställningarna för aviseringar.", "Sidan blev tom.",
              "Att inställningarna visas.", ["underlag", "kodar", "eskalerad"], ("eskalerad", "kodningen_foll"),
              kodning="dor_alltid"),
        Manus(10, "svarar_aldrig", "Sökte på ett ord i sökrutan.", "Sökningen snurrade.", "Träffar.",
              ["underlag", "kodar", "eskalerad"], ("eskalerad", "tidsgransen"), kodning="svarar_inte"),
    ]
    return {m.nummer_i_provet: m for m in alla}


class Varld:
    def __init__(self, klocka: Klocka, manus: dict[int, Manus]) -> None:
        self.k = klocka
        self.manus = manus
        self.s = MemoryStorage()
        self.m = pahittade()
        self.grind = d.las_grind()
        self.aviseringar: list[tuple[str, str]] = []
        self.sparrar: list[str] = []
        self.logg: list[str] = []
        self.rundor = 0
        self.provade = 0
        #: Pausens verkliga perioder, [början, slut], som provet själv för. Kontrollen "Klart
        #: när" räknar mot dem och inte mot dirigentens fält, så att den prövar dirigenten och
        #: inte upprepar den.
        self.pauser: list[list[datetime | None]] = []

    async def avisera(self, arende: dict[str, Any], kod: str) -> None:
        self.aviseringar.append((arende["nummer"], kod))

    async def avisera_sparr(self, kod: str) -> None:
        self.sparrar.append(kod)

    async def anmal(self, *nummer: int) -> None:
        for i in nummer:
            self.manus[i].arende = await self.s.skapa_plattformsarende(self.manus[i].falt())

    async def varv(self, i: int) -> dict[str, Any] | None:
        a = self.manus[i].arende
        return tillstand.aktuellt(await self.s.list_ka_varv(arende_ids=[a["id"]])) if a else None

    async def lage(self, i: int) -> str | None:
        v = await self.varv(i)
        return v["lage"] if v else None

    async def runda(self, minuter: float = 1) -> None:
        """Klockan flyttas, motparterna svarar enligt manusen, dirigenten går en runda, och
        planens "Klart när" prövas."""
        self.k.fram(minutes=minuter)
        for m in self.manus.values():
            await m.svara(self)
        self.logg += await d.kor(self.s, self.m, settings=TAK, nu=self.k.tid, avisera=self.avisera,
                                 grind=self.grind, modell=_modell, avisera_sparr=self.avisera_sparr)
        self.rundor += 1
        await self.inget_varv_over_sin_grans()

    async def tills(self, villkor: Callable[[], Awaitable[bool]], *, hogst: int = 30) -> None:
        for _ in range(hogst):
            if await villkor():
                return
            await self.runda()
        raise AssertionError(f"villkoret nåddes inte på {hogst} rundor")

    async def pausa(self) -> None:
        """Som "Pausa agenten" i Felrapporter (`admin_plattformsarenden.pausa_kodande_agenten`)."""
        self.k.fram(seconds=1)
        self.pauser.append([self.k.tid, None])
        await self.s.andra_ka_installningar(falt={"pausad": True, "pausad_av": "plattformsadmin",
                                                  "pausad_at": self.k.tid})

    async def ateruppta(self) -> None:
        """Som att återuppta agenten i Felrapporter: säkringens spärr tas bort direkt."""
        self.k.fram(seconds=1)
        if self.pauser and self.pauser[-1][1] is None:
            self.pauser[-1][1] = self.k.tid
        falt: dict[str, Any] = {"pausad": False, "aterupptagen_at": self.k.tid}
        if (await self.s.hamta_ka_installningar()).get("sparr") == "sakringen":
            falt.update({"sparr": None, "sparr_at": None})
        await self.s.andra_ka_installningar(falt=falt)

    async def kund_godkanner(self, *nummer: int) -> None:
        """Kundens ja i hjälprutan."""
        for i in nummer:
            await self.s.andra_plattformsarende(
                self.manus[i].arende["id"], status="kund_godkand", kraver_status=("redo_att_testa",),
                handelse={"typ": "utslag", "meddelande": None, "synlig_for_kund": True, "aktor": "kund"})

    async def manadens_kostnad(self) -> int:
        return d.manadens_kostnad(await self.s.list_ka_varv_sedan(sedan=d.manadens_start(self.k.tid)),
                                  nu=self.k.tid)

    async def inget_varv_over_sin_grans(self) -> None:
        """Planens "Klart när" för uppgift 1.10: inget varv står i ett aktivt läge längre än
        lägets tidsgräns. Pausen håller bara ett varv vars start den hoppade över (i `kodar`
        och `granskas`: varvet stämplades medan pausen gällde; i `underlag`: pausen gällde
        någon gång medan varvet stod där), och det varvet räknar sin gräns från pausens slut.
        Pausens perioder är provets egna (`self.pauser`), inte dirigentens fält."""
        self.provade += 1
        ider = [m.arende["id"] for m in self.manus.values() if m.arende]
        namn = {m.arende["id"]: m.namn for m in self.manus.values() if m.arende}
        for v in await self.s.list_ka_varv(arende_ids=ider):
            grans = tillstand.TIDSGRANSER.get(v["lage"])
            if grans is None:
                continue
            sedan = tillstand._tid(v["updated_at"])
            if v["lage"] in d.PAUSHALLNA:
                if v["lage"] == "underlag":
                    hallande = [(p, r) for p, r in self.pauser if r is None or r > sedan]
                else:
                    hallande = [(p, r) for p, r in self.pauser if p <= sedan and (r is None or sedan < r)]
                if any(r is None for _, r in hallande):
                    continue
                sedan = max([sedan, *(r for _, r in hallande)])
            stod = self.k.tid - sedan
            assert stod < grans, (
                f"{namn[v['arende_id']]} v{v['varv']} har stått i {v['lage']} i {stod}, gränsen är {grans}")

    def vagar(self) -> dict[str, list[str]]:
        """Varje ärendes lägen i ordning, ur dirigentens logg."""
        ut: dict[str, list[str]] = {}
        for rad in self.logg:
            o = _OVERGANG.match(rad)
            if o:
                vag = ut.setdefault(o["nummer"], [o["fran"]])
                assert vag[-1] == o["fran"], rad
                vag.append(o["till"])
        return ut

    def handelser(self, i: int) -> list[str]:
        nummer = self.manus[i].arende["nummer"]
        return [o["handelse"] for o in map(_OVERGANG.match, self.logg) if o and o["nummer"] == nummer]

    def kodningar(self, i: int) -> list[dict[str, Any]]:
        nummer = self.manus[i].arende["nummer"]
        return [k for n, k in self.m.claude.anrop if n == "starta_kodning" and k["arendenummer"] == nummer]

    def granskningar(self, korning: str) -> list[dict[str, Any]]:
        return [k for n, k in self.m.claude.anrop if n == "starta_granskning" and k["korning"] == korning]

    def publiceringar(self, i: int) -> list[dict[str, Any]]:
        nummer = self.manus[i].arende["nummer"]
        return [k for n, k in self.m.github.anrop if n == "publicera" and k["arendenummer"] == nummer]


@pytest.mark.anyio
async def test_tio_arenden_fran_anmalan_till_granskad_andring(monkeypatch):
    klocka = Klocka(START)
    monkeypatch.setattr("app.storage.memory._now", klocka.stampel)
    w = Varld(klocka, manusen())

    # -- Del 1: fem ärenden samtidigt, och pausen mitt i -----------------------------------
    await w.anmal(2, 4, 5, 6, 7)
    await w.runda()  # tas
    await w.runda()  # underlaget, kodningarna startas
    assert {await w.lage(i) for i in (2, 4, 5, 6, 7)} == {"kodar"}
    sju_kodar = await w.varv(7)

    await w.pausa()
    await w.runda()  # 2 dör (omstarten väntar på pausen), 4, 5 och 6 klara; 7 pågår
    await w.runda()  # grinden: 4 fälls, 5 och 6 godkänns men granskningen startas inte
    w.manus[7].klartecken = True  # kodningen som startade före pausen läses färdigt under den
    await w.runda()
    await w.runda()
    assert await w.lage(4) == "eskalerad"
    assert [await w.lage(i) for i in (2, 5, 6, 7)] == ["kodar", "granskas", "granskas", "granskas"]
    sju = await w.varv(7)
    assert sju["kodkorning"] == sju_kodar["kodkorning"] and sju["granskorning"]
    tva = await w.varv(2)
    assert tva["forsok"] == 1 and tva["kodkorning"] != sju_kodar["kodkorning"]
    # Två timmar med pausen på: varven pausen håller eskaleras inte, och inget startas.
    await w.runda(minuter=120)
    assert [await w.lage(i) for i in (2, 5, 6, 7)] == ["kodar", "granskas", "granskas", "granskas"]
    assert not [n for n, _ in w.m.claude.anrop if n == "starta_granskning"]
    assert len(w.kodningar(2)) == 1

    await w.ateruppta()
    await w.tills(lambda: _alla(w, {4: "eskalerad", 5: "eskalerad", 6: "eskalerad", 2: "hos_kunden",
                                    7: "hos_kunden"}))
    # Granskningen som pausen höll startades en gång, med körningen som skrevs under pausen.
    assert len(w.granskningar(sju["granskorning"])) == 1
    assert (await w.varv(7))["granskorning"] == sju["granskorning"]
    # Kodningen som dog gjordes om en gång, med körningen som skrevs när den dog.
    assert [k["korning"] for k in w.kodningar(2)][1:] == [tva["kodkorning"]]

    # -- Del 2: tre fallna varv i rad, och säkringen går -------------------------------------
    await w.anmal(8, 9, 10)
    await w.tills(lambda: _alla(w, {8: "eskalerad", 9: "eskalerad"}))
    assert await w.lage(10) == "kodar" and w.sparrar == []
    await w.runda(minuter=90)  # kodningen har aldrig svarat: lägets tidsgräns
    assert await w.lage(10) == "eskalerad"
    assert await w.manadens_kostnad() == 139000
    await w.runda()
    assert w.sparrar == ["sakringen"]

    # -- Del 3: anmält under säkringen, tas först när agenten återupptas ---------------------
    await w.anmal(1)
    await w.runda()
    await w.runda()
    assert await w.varv(1) is None
    await w.ateruppta()
    await w.tills(lambda: _alla(w, {1: "hos_kunden"}))
    # Ärende 1 fick sin kostnad: månadens summa har nått taket.
    assert await w.manadens_kostnad() == 153000
    assert w.sparrar == ["sakringen", "manadstaket"]
    await w.kund_godkanner(1, 2, 7)
    await w.runda()
    assert [await w.lage(i) for i in (1, 2, 7)] == ["lost", "lost", "lost"]

    # -- Del 4: anmält när månadstaket är nått, tas nästa månad ------------------------------
    await w.anmal(3)
    await w.runda()
    await w.runda(minuter=60 * 6)
    assert await w.varv(3) is None
    klocka.tid = NASTA_MANAD - timedelta(minutes=1)
    await w.runda()
    assert await w.lage(3) == "underlag"
    assert (await w.s.hamta_ka_installningar())["sparr"] is None
    await w.tills(lambda: _alla(w, {3: "hos_kunden"}))
    await w.kund_godkanner(3)
    await w.runda()

    # -- Utfallet ------------------------------------------------------------------------
    vagar = w.vagar()
    for i, m in w.manus.items():
        v = await w.varv(i)
        assert (v["lage"], v["eskalering"]) == m.slut, m.namn
        assert vagar[m.arende["nummer"]] == m.vag, m.namn
        assert int(v["varv"]) == 1, m.namn

    # Varje eskalering aviserades en gång, med sin kod; spärrarna en gång var.
    assert sorted(w.aviseringar) == sorted(
        (m.arende["nummer"], m.slut[1]) for m in w.manus.values() if m.slut[0] == "eskalerad")
    assert w.sparrar == ["sakringen", "manadstaket"]

    # 2 och 9: en ny körning när kodningen dog utan kod; 9 eskaleras efter den andra.
    assert len({k["korning"] for k in w.kodningar(2)}) == 2
    assert len({k["korning"] for k in w.kodningar(9)}) == 2
    # 3: den nya kodningen efter granskarens nej fick granskarens skäl, inget annat.
    forsta, andra = w.kodningar(3)
    assert (forsta["granskarens_skal"], andra["granskarens_skal"]) == ((), ("bild_visar_fel",))
    assert (await w.varv(3))["granskarvarv"] == 1
    # 8 och 10: agenten och den tysta körningen fick ingen ny körning.
    assert len(w.kodningar(8)) == len(w.kodningar(10)) == 1
    assert w.handelser(10)[-1] == "lagets_tidsgrans"
    # Inget som fallit före granskarens ja publicerades; det som publicerades gjorde det en gång,
    # med exakt den kontrollsumma grinden prövade och granskaren godkände.
    for i in (4, 8, 9, 10):
        assert w.publiceringar(i) == [], w.manus[i].namn
    for i in (1, 2, 3, 5, 6, 7):
        v = await w.varv(i)
        [publicering] = w.publiceringar(i)
        assert publicering["andring_sha256"] == v["andring_sha256"] == v["grind_utslag"]["andring_sha256"] \
            == v["granskare_utslag"]["andring_sha256"], w.manus[i].namn
    # Publiceringen som föll och konflikten slogs aldrig ihop.
    for i in (5, 6):
        assert not [k for n, k in w.m.github.anrop if n == "sla_ihop" and k["nummer"] == w.manus[i].pr]
    assert w.handelser(5)[-1] == "publicering_fel" and w.handelser(6)[-1] == "merge_fel"
    # Grinden fällde ändringen med kundens ord, och inget av dem står i utslaget.
    fyra = await w.varv(4)
    assert {b["regel"] for b in fyra["grind_utslag"]["brister"]} == {"kundens ord"}
    assert "etiketten" not in json.dumps(fyra["grind_utslag"], ensure_ascii=False)

    # Inget av kundens ord nådde någon motpart: köraren, GitHub eller Railway.
    anrop = json.dumps(w.m.claude.anrop + w.m.github.anrop + w.m.railway.anrop, ensure_ascii=False, default=str)
    for m in w.manus.values():
        for ord in m.kundord():
            assert ord not in anrop, (m.namn, ord)

    # Ingen väg lämnar ett ärende stående: en vecka senare händer ingenting mer.
    fore = len(w.logg)
    await w.runda(minuter=60 * 24 * 8)
    assert len(w.logg) == fore
    for i in w.manus:
        assert await w.lage(i) in tillstand.SLUTLAGEN
    assert w.provade == w.rundor and w.rundor > 40


async def _alla(w: Varld, lagen: dict[int, str]) -> bool:
    return all([await w.lage(i) == lage for i, lage in lagen.items()])


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "Dirigenten minns bara den senaste pausens början och det senaste återupptagandet. Ett "
    "återupptagande efter säkringen, utan paus, ger därför en kodning som startade efter en "
    "tidigare paus ny tid (Dirigent._tidsgransens_varv). Rättas i dirigenten; då går provet och "
    "markeringen tas bort."))
@pytest.mark.anyio
async def test_aterupptagandet_efter_sakringen_ger_ingen_pagaende_kodning_ny_tid(monkeypatch):
    klocka = Klocka(START)
    monkeypatch.setattr("app.storage.memory._now", klocka.stampel)
    w = Varld(klocka, manusen())
    await w.pausa()
    await w.runda()
    await w.ateruppta()
    await w.anmal(10)
    await w.runda()
    await w.runda()
    assert await w.lage(10) == "kodar"
    klocka.fram(seconds=1)
    await w.s.andra_ka_installningar(falt={"sparr": "sakringen", "sparr_at": klocka.tid})
    await w.runda(minuter=80)
    await w.ateruppta()
    await w.runda(minuter=20)  # kontrollen "Klart när" fäller: kodar i 1:40, gränsen är 1:30
